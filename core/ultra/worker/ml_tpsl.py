#!/usr/bin/env python3
"""
FATDOG ML TP/SL Module
═══════════════════════════════════════════════════════════════════════════════
Institutional-grade dynamic TP/SL using:
1. VPIN (Volume-Synchronized Probability of Informed Trading) - Order flow toxicity
2. PPO-based RL model for adaptive exit optimization
3. Volatility-adjusted dynamic levels

This module integrates with UltraTrader to provide intelligent exit management.
═══════════════════════════════════════════════════════════════════════════════
"""

import logging
import math
import os
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
# VPIN - ORDER FLOW TOXICITY
# ═══════════════════════════════════════════════════════════════════════════════


class VPINCalculator:
    """
    Volume-Synchronized Probability of Informed Trading (VPIN)

    Measures order flow toxicity - high VPIN indicates informed traders
    are active, suggesting tighter stop-losses are needed.

    Reference: Easley, López de Prado, O'Hara (2012)
    """

    def __init__(self, bucket_size: float = 1000.0, num_buckets: int = 50):
        """
        Args:
            bucket_size: Volume per bucket (in base currency units)
            num_buckets: Number of buckets for VPIN calculation (typically 50)
        """
        self.bucket_size = bucket_size
        self.num_buckets = num_buckets

        # Buckets store (buy_volume, sell_volume) tuples
        self.buckets: deque = deque(maxlen=num_buckets)
        self.current_bucket_buy = 0.0
        self.current_bucket_sell = 0.0
        self.current_bucket_volume = 0.0

        # Price tracking for trade classification
        self.last_price: Optional[float] = None
        self.last_mid: Optional[float] = None

    def classify_trade(
        self, price: float, bid: float, ask: float, volume: float
    ) -> Tuple[float, float]:
        """
        Classify trade as buy or sell using tick rule + quote rule hybrid.

        Returns:
            (buy_volume, sell_volume)
        """
        mid = (bid + ask) / 2

        # Quote rule: trade above mid = buy, below = sell
        if price > mid:
            return (volume, 0.0)
        elif price < mid:
            return (0.0, volume)

        # At mid: use tick rule (compare to last price)
        if self.last_price is not None:
            if price > self.last_price:
                return (volume, 0.0)
            elif price < self.last_price:
                return (0.0, volume)

        # Can't classify: split 50/50
        return (volume / 2, volume / 2)

    def update(
        self, price: float, bid: float, ask: float, volume: float
    ) -> Optional[float]:
        """
        Update VPIN with new trade data.

        Args:
            price: Trade price
            bid: Best bid at time of trade
            ask: Best ask at time of trade
            volume: Trade volume

        Returns:
            Current VPIN value (0-1) or None if not enough data
        """
        buy_vol, sell_vol = self.classify_trade(price, bid, ask, volume)

        self.current_bucket_buy += buy_vol
        self.current_bucket_sell += sell_vol
        self.current_bucket_volume += volume

        # Check if bucket is full
        while self.current_bucket_volume >= self.bucket_size:
            # Calculate proportion to fill current bucket
            overflow = self.current_bucket_volume - self.bucket_size
            fill_ratio = (
                (self.bucket_size - (self.current_bucket_volume - volume)) / volume
                if volume > 0
                else 1.0
            )
            fill_ratio = max(0.0, min(1.0, fill_ratio))

            # Finalize bucket
            bucket_buy = self.current_bucket_buy - (buy_vol * (1 - fill_ratio))
            bucket_sell = self.current_bucket_sell - (sell_vol * (1 - fill_ratio))
            self.buckets.append((bucket_buy, bucket_sell))

            # Start new bucket with overflow
            self.current_bucket_buy = buy_vol * (1 - fill_ratio)
            self.current_bucket_sell = sell_vol * (1 - fill_ratio)
            self.current_bucket_volume = overflow

        self.last_price = price
        self.last_mid = (bid + ask) / 2

        return self.get_vpin()

    def get_vpin(self) -> Optional[float]:
        """
        Calculate current VPIN value.

        Returns:
            VPIN value between 0 and 1, or None if insufficient data
        """
        if len(self.buckets) < self.num_buckets:
            return None

        total_imbalance = 0.0
        total_volume = 0.0

        for buy_vol, sell_vol in self.buckets:
            total_imbalance += abs(buy_vol - sell_vol)
            total_volume += buy_vol + sell_vol

        if total_volume == 0:
            return None

        return total_imbalance / total_volume

    def get_toxicity_level(self) -> str:
        """Get human-readable toxicity level."""
        vpin = self.get_vpin()
        if vpin is None:
            return "UNKNOWN"
        elif vpin < 0.3:
            return "LOW"
        elif vpin < 0.5:
            return "MODERATE"
        elif vpin < 0.7:
            return "HIGH"
        else:
            return "EXTREME"


# ═══════════════════════════════════════════════════════════════════════════════
# PPO-BASED TP/SL MODEL
# ═══════════════════════════════════════════════════════════════════════════════


class TPSLNetwork(nn.Module):
    """
    Neural network for predicting optimal TP/SL levels.

    Input features (10):
        - volatility (ATR-based)
        - vpin (order flow toxicity)
        - imbalance (orderbook)
        - spread_pct
        - position_pnl (current unrealized)
        - hold_time (normalized)
        - wall_score
        - depth_gradient
        - leverage
        - trend_strength

    Output (2):
        - take_profit_pct (0.5% - 10%)
        - stop_loss_pct (0.5% - 5%)
    """

    def __init__(self, input_size: int = 10, hidden_size: int = 64):
        super().__init__()

        self.network = nn.Sequential(
            nn.Linear(input_size, hidden_size),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(hidden_size, hidden_size),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(hidden_size, 2),
            nn.Sigmoid(),  # Output 0-1, scaled later
        )

        # Output scaling
        self.tp_min = 0.005  # 0.5%
        self.tp_max = 0.10  # 10%
        self.sl_min = 0.005  # 0.5%
        self.sl_max = 0.05  # 5%

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Forward pass.

        Returns:
            (take_profit_pct, stop_loss_pct)
        """
        out = self.network(x)
        tp = out[:, 0] * (self.tp_max - self.tp_min) + self.tp_min
        sl = out[:, 1] * (self.sl_max - self.sl_min) + self.sl_min
        return tp, sl


@dataclass
class TPSLPrediction:
    """TP/SL prediction result."""

    take_profit_pct: float
    stop_loss_pct: float
    confidence: float
    vpin: Optional[float]
    toxicity_level: str
    method: str  # "ml", "vpin_adjusted", "fallback"


class MLTPSLManager:
    """
    Machine Learning TP/SL Manager

    Combines VPIN toxicity analysis with neural network predictions
    for optimal exit levels.
    """

    def __init__(
        self,
        model_path: Optional[str] = None,
        leverage: int = 35,
        base_tp: float = 0.03,  # 3% base TP
        base_sl: float = 0.01,  # 1% base SL
    ):
        self.leverage = leverage
        self.base_tp = base_tp
        self.base_sl = base_sl

        # VPIN calculator
        self.vpin = VPINCalculator(bucket_size=500.0, num_buckets=50)

        # Volatility tracking
        self.price_history: deque = deque(maxlen=100)
        self.atr_period = 14

        # ML model
        self.model: Optional[TPSLNetwork] = None
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        # Try to load pretrained model
        if model_path and os.path.exists(model_path):
            self._load_model(model_path)
        else:
            # Check default paths
            default_paths = [
                Path(__file__).parent.parent.parent.parent
                / "models"
                / "ai"
                / "stop_loss_model_vvalidated_1.0.0.pth",
                Path(__file__).parent.parent.parent.parent
                / "models"
                / "ai"
                / "ppo_model_vvalidated_1.0.0.pth",
            ]
            for path in default_paths:
                if path.exists():
                    self._load_model(str(path))
                    break

        logger.info(
            f"MLTPSLManager initialized (model={'loaded' if self.model else 'fallback'})"
        )

    def _load_model(self, path: str) -> bool:
        """Load pretrained model."""
        try:
            self.model = TPSLNetwork()
            state_dict = torch.load(path, map_location=self.device, weights_only=True)

            # Handle different state dict formats
            if "model_state_dict" in state_dict:
                self.model.load_state_dict(state_dict["model_state_dict"])
            else:
                # Try direct load, may fail if architecture differs
                try:
                    self.model.load_state_dict(state_dict)
                except Exception as e:
                    logger.warning(f"Model architecture mismatch: {str(e)[:100]}")
                    # Create fresh model and try to load compatible layers
                    self.model = TPSLNetwork()
                    fresh_dict = self.model.state_dict()

                    # Load compatible layers only
                    for key in state_dict:
                        if (
                            key in fresh_dict
                            and fresh_dict[key].shape == state_dict[key].shape
                        ):
                            fresh_dict[key] = state_dict[key]

                    self.model.load_state_dict(fresh_dict)
                    logger.warning("Loaded compatible layers only - using hybrid model")

            self.model.to(self.device)
            self.model.eval()
            logger.info(f"Loaded TP/SL model from {path}")
            return True
        except Exception as e:
            logger.warning(f"Failed to load model from {path}: {e}")
            self.model = None
            return False

    def update_price(self, price: float, high: float, low: float) -> None:
        """Update price history for volatility calculation."""
        self.price_history.append({"price": price, "high": high, "low": low})

    def update_trade(
        self, price: float, bid: float, ask: float, volume: float
    ) -> Optional[float]:
        """Update VPIN with trade data."""
        return self.vpin.update(price, bid, ask, volume)

    def calculate_atr(self) -> float:
        """Calculate Average True Range."""
        if len(self.price_history) < 2:
            return 0.02  # Default 2%

        trs = []
        prices = list(self.price_history)

        for i in range(1, min(len(prices), self.atr_period + 1)):
            high = prices[i]["high"]
            low = prices[i]["low"]
            prev_close = prices[i - 1]["price"]

            tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
            trs.append(tr / prev_close if prev_close > 0 else 0)

        return sum(trs) / len(trs) if trs else 0.02

    def predict(
        self,
        volatility: Optional[float] = None,
        imbalance: float = 0.0,
        spread_pct: float = 0.1,
        position_pnl: float = 0.0,
        hold_time_seconds: float = 0.0,
        wall_score: float = 0.0,
        depth_gradient: float = 0.0,
        trend_strength: float = 0.0,
    ) -> TPSLPrediction:
        """
        Predict optimal TP/SL levels.

        Args:
            volatility: Current volatility (ATR-based), auto-calculated if None
            imbalance: Orderbook imbalance (-100 to +100)
            spread_pct: Bid-ask spread percentage
            position_pnl: Current unrealized PnL percentage
            hold_time_seconds: How long position has been held
            wall_score: Support/resistance wall score (-1 to +1)
            depth_gradient: Depth pressure gradient
            trend_strength: Trend strength indicator

        Returns:
            TPSLPrediction with recommended levels
        """
        # Get VPIN
        vpin_value = self.vpin.get_vpin()
        toxicity = self.vpin.get_toxicity_level()

        # Calculate volatility if not provided
        if volatility is None:
            volatility = self.calculate_atr()

        # Normalize inputs
        norm_volatility = min(1.0, volatility / 0.1)  # 10% = max
        norm_vpin = vpin_value if vpin_value is not None else 0.5
        norm_imbalance = (imbalance + 100) / 200  # -100 to +100 -> 0 to 1
        norm_spread = min(1.0, spread_pct / 1.0)  # 1% = max
        norm_pnl = (position_pnl + 0.5) / 1.0  # -50% to +50% -> 0 to 1
        norm_hold = min(1.0, hold_time_seconds / 3600)  # 1 hour = max
        norm_wall = (wall_score + 1) / 2  # -1 to +1 -> 0 to 1
        norm_gradient = (depth_gradient + 2) / 4  # -2 to +2 -> 0 to 1
        norm_leverage = min(1.0, self.leverage / 100)  # 100x = max
        norm_trend = (trend_strength + 1) / 2  # -1 to +1 -> 0 to 1

        # Try ML prediction
        if self.model is not None:
            try:
                features = torch.tensor(
                    [
                        [
                            norm_volatility,
                            norm_vpin,
                            norm_imbalance,
                            norm_spread,
                            norm_pnl,
                            norm_hold,
                            norm_wall,
                            norm_gradient,
                            norm_leverage,
                            norm_trend,
                        ]
                    ],
                    dtype=torch.float32,
                    device=self.device,
                )

                with torch.no_grad():
                    tp, sl = self.model(features)
                    tp_pct = tp.item()
                    sl_pct = sl.item()

                return TPSLPrediction(
                    take_profit_pct=tp_pct,
                    stop_loss_pct=sl_pct,
                    confidence=0.8,
                    vpin=vpin_value,
                    toxicity_level=toxicity,
                    method="ml",
                )
            except Exception as e:
                logger.warning(f"ML prediction failed: {e}")

        # Fallback: VPIN-adjusted static levels
        tp_pct = self.base_tp
        sl_pct = self.base_sl

        # Adjust based on VPIN toxicity
        if vpin_value is not None:
            if vpin_value > 0.7:  # EXTREME toxicity
                tp_pct *= 0.5  # Tighten TP
                sl_pct *= 0.5  # Tighten SL
            elif vpin_value > 0.5:  # HIGH toxicity
                tp_pct *= 0.7
                sl_pct *= 0.7
            elif vpin_value > 0.3:  # MODERATE toxicity
                tp_pct *= 0.85
                sl_pct *= 0.85

        # Adjust based on volatility
        # TP: Higher volatility = wider TP (let winners run in volatile markets)
        # SL: Higher volatility = TIGHTER SL (protect capital, cut losses fast)
        vol_multiplier = 1.0 + (volatility - 0.02) * 5  # Scale around 2% baseline
        vol_multiplier = max(0.5, min(2.0, vol_multiplier))
        tp_pct *= vol_multiplier
        # SL gets INVERSE multiplier - high vol = tighter SL
        sl_vol_multiplier = max(0.5, min(1.0, 2.0 - vol_multiplier))
        sl_pct *= sl_vol_multiplier

        # Adjust based on imbalance (favorable = wider TP)
        if abs(imbalance) > 20:
            tp_pct *= 1.2

        # Clamp to reasonable ranges
        tp_pct = max(0.005, min(0.15, tp_pct))
        sl_pct = max(0.005, min(0.08, sl_pct))

        return TPSLPrediction(
            take_profit_pct=tp_pct,
            stop_loss_pct=sl_pct,
            confidence=0.6 if vpin_value is not None else 0.4,
            vpin=vpin_value,
            toxicity_level=toxicity,
            method="vpin_adjusted" if vpin_value is not None else "fallback",
        )

    def get_tiered_exits(
        self,
        prediction: TPSLPrediction,
    ) -> List[Tuple[float, float]]:
        """
        Convert prediction to tiered exit levels.
        OPTIMIZED for scalping: Take profits early and often.

        Returns:
            List of (profit_threshold, exit_percentage) tuples
        """
        tp = prediction.take_profit_pct

        # Create 4 tiers based on predicted TP - more aggressive profit taking
        return [
            (tp * 0.20, 0.20),  # 20% of TP -> take 20% (lock in early)
            (tp * 0.40, 0.30),  # 40% of TP -> take 30%
            (tp * 0.70, 0.40),  # 70% of TP -> take 40%
            (tp * 1.00, 1.00),  # 100% of TP -> take all remaining
        ]


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════


def create_ml_tpsl_manager(
    leverage: int = 35,
    base_tp: float = 0.03,
    base_sl: float = 0.01,
) -> MLTPSLManager:
    """Factory function to create MLTPSLManager with default settings."""
    return MLTPSLManager(
        leverage=leverage,
        base_tp=base_tp,
        base_sl=base_sl,
    )


# ═══════════════════════════════════════════════════════════════════════════════
# TESTING
# ═══════════════════════════════════════════════════════════════════════════════


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    # Test VPIN
    logger.info("Testing VPIN Calculator...")
    vpin_calc = VPINCalculator(bucket_size=100, num_buckets=10)

    # Simulate trades
    import random

    for i in range(200):
        price = 100 + random.gauss(0, 1)
        bid = price - 0.05
        ask = price + 0.05
        volume = random.uniform(10, 50)

        vpin_val = vpin_calc.update(price, bid, ask, volume)
        if vpin_val is not None and i % 20 == 0:
            print(
                f"  Trade {i}: VPIN={vpin_val:.3f} ({vpin_calc.get_toxicity_level()})"
            )

    # Test ML Manager
    logger.info("\nTesting ML TP/SL Manager...")
    manager = create_ml_tpsl_manager(leverage=35)

    prediction = manager.predict(
        volatility=0.025,
        imbalance=15.0,
        spread_pct=0.1,
        position_pnl=0.02,
        hold_time_seconds=300,
        wall_score=0.3,
        depth_gradient=0.5,
        trend_strength=0.2,
    )

    logger.info(f"  Method: {prediction.method}")
    logger.info(f"  TP: {prediction.take_profit_pct*100:.2f}%")
    logger.info(f"  SL: {prediction.stop_loss_pct*100:.2f}%")
    logger.info(f"  VPIN: {prediction.vpin}")
    logger.info(f"  Toxicity: {prediction.toxicity_level}")
    logger.info(f"  Confidence: {prediction.confidence:.2f}")

    tiers = manager.get_tiered_exits(prediction)
    print(
        f"  Tiered exits: {[(f'{t[0]*100:.2f}%', f'{t[1]*100:.0f}%') for t in tiers]}"
    )

    logger.info("\n✅ ML TP/SL Module ready!")
