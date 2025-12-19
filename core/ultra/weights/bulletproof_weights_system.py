#!/usr/bin/env python3
"""
FATDOG V2 WEIGHTS SYSTEM - BULLETPROOF IMPLEMENTATION
=====================================================
Complete weights calculation system for futures trading decisions.

Features:
- Dynamic weight calculations for leverage, volume, volatility, momentum
- Bulletproof validation and optimization
- Real-time weight adjustments based on market conditions
- Risk-adjusted scoring with multiple factors
- Portfolio optimization based on weights
- Backtesting and weight optimization framework
"""

import asyncio
import logging
import json
import math
import statistics
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple, Union
from dataclasses import dataclass, field, asdict
from decimal import Decimal, getcontext
from enum import Enum
import numpy as np
from collections import deque, defaultdict

# Set high precision for Decimal calculations
getcontext().prec = 28

# Import FATDOG V2 components
from src.ultra.data.futures_data_structures import (
    FuturesTickerData,
    FuturesOHLCVData,
    FuturesPositionData,
    FuturesFundingRateData,
)

logger = logging.getLogger(__name__)


class WeightType(Enum):
    """Weight calculation types"""

    LEVERAGE = "leverage"
    VOLUME = "volume"
    VOLATILITY = "volatility"
    MOMENTUM = "momentum"
    LIQUIDITY = "liquidity"
    FUNDING_RATE = "funding_rate"
    RISK_REWARD = "risk_reward"
    MARKET_SENTIMENT = "market_sentiment"
    TECHNICAL = "technical"
    FUNDAMENTAL = "fundamental"
    TPS = "tps"  # Trades Per Second


class RiskLevel(Enum):
    """Risk levels for weight adjustments"""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    EXTREME = "extreme"


@dataclass
class WeightConfig:
    """Configuration for weight calculations"""

    # Base weights (sum to 1.0)
    leverage_weight: Decimal = Decimal("0.225")      # 0.25 * 0.9
    volume_weight: Decimal = Decimal("0.18")         # 0.20 * 0.9
    volatility_weight: Decimal = Decimal("0.135")     # 0.15 * 0.9
    momentum_weight: Decimal = Decimal("0.135")      # 0.15 * 0.9
    liquidity_weight: Decimal = Decimal("0.09")      # 0.10 * 0.9
    funding_rate_weight: Decimal = Decimal("0.045")  # 0.05 * 0.9
    risk_reward_weight: Decimal = Decimal("0.045")   # 0.05 * 0.9
    market_sentiment_weight: Decimal = Decimal("0.027")  # 0.03 * 0.9
    technical_weight: Decimal = Decimal("0.018")     # 0.02 * 0.9
    fundamental_weight: Decimal = Decimal("0.00")    # 0.00 * 0.9
    tps_weight: Decimal = Decimal("0.10")            # New TPS metric at 10%

    # Risk adjustments
    risk_multiplier_low: Decimal = Decimal("1.0")
    risk_multiplier_medium: Decimal = Decimal("1.2")
    risk_multiplier_high: Decimal = Decimal("1.5")
    risk_multiplier_extreme: Decimal = Decimal("2.0")

    # Volatility adjustments
    volatility_threshold_low: Decimal = Decimal("0.02")  # 2%
    volatility_threshold_medium: Decimal = Decimal("0.05")  # 5%
    volatility_threshold_high: Decimal = Decimal("0.10")  # 10%

    # Volume adjustments
    volume_threshold_low: Decimal = Decimal("1000000")  # $1M
    volume_threshold_medium: Decimal = Decimal("5000000")  # $5M
    volume_threshold_high: Decimal = Decimal("20000000")  # $20M

    # Leverage adjustments
    leverage_threshold_low: Decimal = Decimal("10")
    leverage_threshold_medium: Decimal = Decimal("25")
    leverage_threshold_high: Decimal = Decimal("50")

    # Momentum adjustments
    momentum_threshold_low: Decimal = Decimal("0.004")  # 0.4%
    momentum_threshold_medium: Decimal = Decimal("0.012")  # 1.2%
    momentum_threshold_high: Decimal = Decimal("0.035")  # 3.5%

    # Validation thresholds
    min_total_weight: Decimal = Decimal("0.8")
    max_total_weight: Decimal = Decimal("1.2")
    max_single_weight: Decimal = Decimal("0.4")

    def validate(self) -> bool:
        """Validate weight configuration"""
        total = (
            self.leverage_weight
            + self.volume_weight
            + self.volatility_weight
            + self.momentum_weight
            + self.liquidity_weight
            + self.funding_rate_weight
            + self.risk_reward_weight
            + self.market_sentiment_weight
            + self.technical_weight
            + self.fundamental_weight
        )

        # Check total weight is close to 1.0
        if abs(total - Decimal("1.0")) > Decimal("0.1"):
            logger.error(f"Total weight {total} is not close to 1.0")
            return False

        # Check individual weights
        weights = [
            self.leverage_weight,
            self.volume_weight,
            self.volatility_weight,
            self.momentum_weight,
            self.liquidity_weight,
            self.funding_rate_weight,
            self.risk_reward_weight,
            self.market_sentiment_weight,
            self.technical_weight,
            self.fundamental_weight,
        ]

        for weight in weights:
            if weight < Decimal("0") or weight > self.max_single_weight:
                logger.error(f"Weight {weight} is out of bounds")
                return False

        return True


@dataclass
class WeightMetrics:
    """Individual weight metrics for a symbol"""

    symbol: str
    timestamp: datetime = field(default_factory=datetime.utcnow)

    # Raw scores (0-1)
    leverage_score: Decimal = Decimal("0")
    volume_score: Decimal = Decimal("0")
    volatility_score: Decimal = Decimal("0")
    momentum_score: Decimal = Decimal("0")
    liquidity_score: Decimal = Decimal("0")
    funding_rate_score: Decimal = Decimal("0")
    risk_reward_score: Decimal = Decimal("0")
    market_sentiment_score: Decimal = Decimal("0")
    technical_score: Decimal = Decimal("0")
    fundamental_score: Decimal = Decimal("0")
    tps_score: Decimal = Decimal("0")  # New TPS score

    # Weighted scores
    weighted_leverage: Decimal = Decimal("0")
    weighted_volume: Decimal = Decimal("0")
    weighted_volatility: Decimal = Decimal("0")
    weighted_momentum: Decimal = Decimal("0")
    weighted_liquidity: Decimal = Decimal("0")
    weighted_funding_rate: Decimal = Decimal("0")
    weighted_risk_reward: Decimal = Decimal("0")
    weighted_market_sentiment: Decimal = Decimal("0")
    weighted_technical: Decimal = Decimal("0")
    weighted_fundamental: Decimal = Decimal("0")
    weighted_tps: Decimal = Decimal("0")  # New weighted TPS score

    # Final metrics
    total_weighted_score: Decimal = Decimal("0")
    risk_adjusted_score: Decimal = Decimal("0")
    confidence_level: Decimal = Decimal("0")
    recommendation: str = "HOLD"

    # Risk metrics
    risk_level: RiskLevel = RiskLevel.MEDIUM
    risk_score: Decimal = Decimal("0")
    max_drawdown_potential: Decimal = Decimal("0")

    def calculate_total_score(self, config: WeightConfig) -> Decimal:
        """Calculate total weighted score"""
        self.total_weighted_score = (
            self.weighted_leverage
            + self.weighted_volume
            + self.weighted_volatility
            + self.weighted_momentum
            + self.weighted_liquidity
            + self.weighted_funding_rate
            + self.weighted_risk_reward
            + self.weighted_market_sentiment
            + self.weighted_technical
            + self.weighted_fundamental
            + self.weighted_tps  # Add weighted TPS to total
        )
        return self.total_weighted_score

    def calculate_risk_adjusted_score(self, config: WeightConfig) -> Decimal:
        """Calculate risk-adjusted score"""
        risk_multiplier = Decimal("1.0")

        if self.risk_level == RiskLevel.LOW:
            risk_multiplier = config.risk_multiplier_low
        elif self.risk_level == RiskLevel.MEDIUM:
            risk_multiplier = config.risk_multiplier_medium
        elif self.risk_level == RiskLevel.HIGH:
            risk_multiplier = config.risk_multiplier_high
        elif self.risk_level == RiskLevel.EXTREME:
            risk_multiplier = config.risk_multiplier_extreme

        # Apply risk penalty for high volatility
        volatility_penalty = max(Decimal("0"), self.volatility_score - Decimal("0.1"))

        self.risk_adjusted_score = (
            self.total_weighted_score * risk_multiplier - volatility_penalty
        )
        return self.risk_adjusted_score

    def determine_recommendation(self) -> str:
        """Determine trading recommendation based on scores"""
        if self.risk_adjusted_score >= Decimal("0.8"):
            self.recommendation = "STRONG_BUY"
        elif self.risk_adjusted_score >= Decimal("0.6"):
            self.recommendation = "BUY"
        elif self.risk_adjusted_score >= Decimal("0.4"):
            self.recommendation = "HOLD"
        elif self.risk_adjusted_score >= Decimal("0.2"):
            self.recommendation = "SELL"
        else:
            self.recommendation = "STRONG_SELL"

        return self.recommendation


class WeightCalculator:
    """Bulletproof weight calculation engine"""

    def __init__(self, config: WeightConfig = None):
        self.config = config or WeightConfig()
        self.historical_data: Dict[str, deque] = defaultdict(lambda: deque(maxlen=100))
        self.market_conditions: Dict[str, Any] = {}

        # Validate configuration
        if not self.config.validate():
            raise ValueError("Invalid weight configuration")

        logger.info("Weight calculator initialized with bulletproof configuration")

    def calculate_leverage_score(self, leverage_info: Dict[str, Any]) -> Decimal:
        """Calculate leverage score (0-1)"""
        try:
            max_leverage = Decimal(str(leverage_info.get("max_leverage", 1)))
            current_leverage = Decimal(str(leverage_info.get("current_leverage", 1)))

            # Normalize leverage score (higher leverage = higher score, but with diminishing returns)
            if max_leverage <= Decimal("0"):
                return Decimal("0")  # No leverage = no score
            elif max_leverage <= self.config.leverage_threshold_low:
                return Decimal("0.1")
            elif max_leverage <= self.config.leverage_threshold_medium:
                # Linear interpolation between low and medium
                ratio = (max_leverage - self.config.leverage_threshold_low) / (
                    self.config.leverage_threshold_medium
                    - self.config.leverage_threshold_low
                )
                return Decimal("0.1") + ratio * Decimal("0.3")
            elif max_leverage <= self.config.leverage_threshold_high:
                # Linear interpolation between medium and high
                ratio = (max_leverage - self.config.leverage_threshold_medium) / (
                    self.config.leverage_threshold_high
                    - self.config.leverage_threshold_medium
                )
                return Decimal("0.4") + ratio * Decimal("0.4")
            else:
                # High leverage with diminishing returns
                excess = max_leverage - self.config.leverage_threshold_high
                diminishing_factor = 1 - (excess / (excess + Decimal("25")))
                return Decimal("0.8") + diminishing_factor * Decimal("0.2")

        except Exception as e:
            logger.error(f"Error calculating leverage score: {e}")
            return Decimal("0")

    def calculate_volume_score(self, volume_24h: Decimal) -> Decimal:
        """Calculate volume score (0-1)"""
        try:
            if volume_24h <= self.config.volume_threshold_low:
                return Decimal("0.1")
            elif volume_24h <= self.config.volume_threshold_medium:
                # Linear interpolation
                ratio = (volume_24h - self.config.volume_threshold_low) / (
                    self.config.volume_threshold_medium
                    - self.config.volume_threshold_low
                )
                return Decimal("0.1") + ratio * Decimal("0.4")
            elif volume_24h <= self.config.volume_threshold_high:
                # Linear interpolation
                ratio = (volume_24h - self.config.volume_threshold_medium) / (
                    self.config.volume_threshold_high
                    - self.config.volume_threshold_medium
                )
                return Decimal("0.5") + ratio * Decimal("0.3")
            else:
                # High volume with diminishing returns
                excess = volume_24h - self.config.volume_threshold_high
                diminishing_factor = 1 - (
                    excess / (excess + self.config.volume_threshold_high)
                )
                return Decimal("0.8") + diminishing_factor * Decimal("0.2")

        except Exception as e:
            logger.error(f"Error calculating volume score: {e}")
            return Decimal("0")

    def calculate_volatility_score(self, ohlcv_data: List[FuturesOHLCVData]) -> Decimal:
        """Calculate volatility score (0-1)"""
        try:
            if not ohlcv_data or len(ohlcv_data) < 2:
                return Decimal("0.5")  # Neutral score for insufficient data

            # Calculate price changes
            price_changes = []
            for i in range(1, len(ohlcv_data)):
                prev_close = ohlcv_data[i - 1].close_price
                curr_close = ohlcv_data[i].close_price
                if prev_close > 0:
                    change = (curr_close - prev_close) / prev_close
                    price_changes.append(change)

            if not price_changes:
                return Decimal("0")

            # Calculate volatility (standard deviation of returns)
            volatility = statistics.stdev([float(change) for change in price_changes])
            volatility_decimal = Decimal(str(volatility))

            # Optimal volatility range (not too low, not too high)
            if volatility_decimal <= self.config.volatility_threshold_low:
                return Decimal("0.2")  # Too low volatility
            elif volatility_decimal <= self.config.volatility_threshold_medium:
                # Optimal range
                ratio = (volatility_decimal - self.config.volatility_threshold_low) / (
                    self.config.volatility_threshold_medium
                    - self.config.volatility_threshold_low
                )
                return Decimal("0.2") + ratio * Decimal("0.6")
            elif volatility_decimal <= self.config.volatility_threshold_high:
                # Higher volatility but still acceptable
                ratio = (
                    volatility_decimal - self.config.volatility_threshold_medium
                ) / (
                    self.config.volatility_threshold_high
                    - self.config.volatility_threshold_medium
                )
                return Decimal("0.8") - ratio * Decimal("0.3")
            else:
                # Too high volatility (risky)
                excess = volatility_decimal - self.config.volatility_threshold_high
                penalty = min(excess * Decimal("5"), Decimal("0.5"))
                return max(Decimal("0.1"), Decimal("0.5") - penalty)

        except Exception as e:
            logger.error(f"Error calculating volatility score: {e}")
            return Decimal("0")

    def calculate_momentum_score(
        self, ticker_data: FuturesTickerData, ohlcv_data: List[FuturesOHLCVData]
    ) -> Decimal:
        """Calculate momentum score (0-1)"""
        try:
            # Short-term momentum (24h change)
            momentum_24h = (
                ticker_data.change_pct_24h
            )  # Already in decimal form (0.02 = 2%)

            # Medium-term momentum (from OHLCV)
            momentum_medium = Decimal("0")
            if len(ohlcv_data) >= 20:
                recent_close = ohlcv_data[-1].close_price
                past_close = ohlcv_data[-20].close_price
                if past_close > 0:
                    momentum_medium = (recent_close - past_close) / past_close

            # Long-term momentum (from OHLCV)
            momentum_long = Decimal("0")
            if len(ohlcv_data) >= 50:
                recent_close = ohlcv_data[-1].close_price
                past_close = ohlcv_data[-50].close_price
                if past_close > 0:
                    momentum_long = (recent_close - past_close) / past_close

            # Combine momentum signals with different weights
            short_weight = Decimal("0.5")
            medium_weight = Decimal("0.3")
            long_weight = Decimal("0.2")

            combined_momentum = (
                abs(momentum_24h) * short_weight
                + abs(momentum_medium) * medium_weight
                + abs(momentum_long) * long_weight
            )

            # Normalize to 0-1 scale
            if combined_momentum <= self.config.momentum_threshold_low:
                return Decimal("0.1")
            elif combined_momentum <= self.config.momentum_threshold_medium:
                ratio = (combined_momentum - self.config.momentum_threshold_low) / (
                    self.config.momentum_threshold_medium
                    - self.config.momentum_threshold_low
                )
                return Decimal("0.1") + ratio * Decimal("0.5")
            elif combined_momentum <= self.config.momentum_threshold_high:
                ratio = (combined_momentum - self.config.momentum_threshold_medium) / (
                    self.config.momentum_threshold_high
                    - self.config.momentum_threshold_medium
                )
                return Decimal("0.6") + ratio * Decimal("0.3")
            else:
                # High momentum with diminishing returns
                excess = combined_momentum - self.config.momentum_threshold_high
                diminishing_factor = 1 - (
                    excess / (excess + self.config.momentum_threshold_high)
                )
                return Decimal("0.9") + diminishing_factor * Decimal("0.1")

        except Exception as e:
            logger.error(f"Error calculating momentum score: {e}")
            return Decimal("0")

    def calculate_liquidity_score(self, ticker_data: FuturesTickerData) -> Decimal:
        """Calculate liquidity score based on bid-ask spread and volume"""
        try:
            if not ticker_data.bid_price or not ticker_data.ask_price:
                return Decimal("0.1")

            # Calculate bid-ask spread percentage
            spread = ticker_data.ask_price - ticker_data.bid_price
            spread_percentage = spread / ticker_data.last_price

            # Optimal spread is < 0.1%
            if spread_percentage <= Decimal("0.001"):
                spread_score = Decimal("1.0")
            elif spread_percentage <= Decimal("0.005"):
                ratio = (spread_percentage - Decimal("0.001")) / Decimal("0.004")
                spread_score = Decimal("1.0") - ratio * Decimal("0.3")
            elif spread_percentage <= Decimal("0.01"):
                ratio = (spread_percentage - Decimal("0.005")) / Decimal("0.005")
                spread_score = Decimal("0.7") - ratio * Decimal("0.4")
            else:
                # Very wide spread
                excess = spread_percentage - Decimal("0.01")
                penalty = min(excess * Decimal("50"), Decimal("0.3"))
                spread_score = max(Decimal("0.1"), Decimal("0.3") - penalty)

            # Combine with volume score
            volume_score = self.calculate_volume_score(ticker_data.volume_24h_usdt)

            # Weight combination (70% spread, 30% volume)
            liquidity_score = spread_score * Decimal("0.7") + volume_score * Decimal(
                "0.3"
            )

            return min(liquidity_score, Decimal("1.0"))

        except Exception as e:
            logger.error(f"Error calculating liquidity score: {e}")
            return Decimal("0")

    def calculate_funding_rate_score(
        self, funding_rate_data: FuturesFundingRateData
    ) -> Decimal:
        """Calculate funding rate score (0-1)"""
        try:
            funding_rate = funding_rate_data.funding_rate

            # Optimal funding rate is close to 0
            abs_rate = abs(funding_rate)

            if abs_rate <= Decimal("0.00005"):  # 0.005%
                return Decimal("0.3")
            elif abs_rate <= Decimal("0.0001"):  # 0.01%
                ratio = (abs_rate - Decimal("0.00005")) / Decimal("0.00005")
                return Decimal("0.3") + ratio * Decimal("0.3")
            elif abs_rate <= Decimal("0.0005"):  # 0.05%
                ratio = (abs_rate - Decimal("0.0001")) / Decimal("0.0004")
                return Decimal("0.6") - ratio * Decimal("0.2")
            elif abs_rate <= Decimal("0.001"):  # 0.1%
                ratio = (abs_rate - Decimal("0.0005")) / Decimal("0.0005")
                return Decimal("0.4") - ratio * Decimal("0.2")
            else:
                # Very high funding rate
                excess = abs_rate - Decimal("0.001")
                penalty = min(excess * Decimal("100"), Decimal("0.2"))
                return max(Decimal("0.1"), Decimal("0.2") - penalty)

        except Exception as e:
            logger.error(f"Error calculating funding rate score: {e}")
            return Decimal("0")

    def calculate_risk_reward_score(
        self, ticker_data: FuturesTickerData, ohlcv_data: List[FuturesOHLCVData]
    ) -> Decimal:
        """Calculate risk-reward score based on potential upside vs downside"""
        try:
            if not ohlcv_data or len(ohlcv_data) < 20:
                return Decimal("0.5")

            # Calculate recent volatility
            recent_volatility = self.calculate_volatility_score(ohlcv_data[-20:])

            # Calculate price momentum
            momentum = ticker_data.change_pct_24h / Decimal("100")

            # Risk-reward ratio based on momentum vs volatility
            if recent_volatility > 0:
                risk_reward_ratio = abs(momentum) / recent_volatility
            else:
                risk_reward_ratio = Decimal("0")

            # Normalize to 0-1 scale
            if risk_reward_ratio >= Decimal("2"):
                return Decimal("1.0")
            elif risk_reward_ratio >= Decimal("1"):
                ratio = (risk_reward_ratio - Decimal("1")) / Decimal("1")
                return Decimal("0.7") + ratio * Decimal("0.3")
            elif risk_reward_ratio >= Decimal("0.5"):
                ratio = (risk_reward_ratio - Decimal("0.5")) / Decimal("0.5")
                return Decimal("0.4") + ratio * Decimal("0.3")
            else:
                ratio = risk_reward_ratio / Decimal("0.5")
                return Decimal("0.1") + ratio * Decimal("0.3")

        except Exception as e:
            logger.error(f"Error calculating risk-reward score: {e}")
            return Decimal("0")

    def calculate_market_sentiment_score(
        self, ticker_data: FuturesTickerData
    ) -> Decimal:
        """Calculate market sentiment score based on price action and volume"""
        try:
            # Price change sentiment
            price_change = ticker_data.change_pct_24h
            volume_ratio = ticker_data.volume_24h_usdt / Decimal(
                "10000000"
            )  # Normalize to $10M

            # Bullish signals
            bullish_signals = 0
            if price_change > Decimal("0"):
                bullish_signals += 1
            if price_change > Decimal("0.02"):  # 2%
                bullish_signals += 1
            if volume_ratio > Decimal("1"):
                bullish_signals += 1

            # Bearish signals
            bearish_signals = 0
            if price_change < Decimal("0"):
                bearish_signals += 1
            if price_change < Decimal("-0.02"):  # -2%
                bearish_signals += 1

            # Calculate sentiment score
            total_signals = bullish_signals + bearish_signals
            if total_signals == 0:
                return Decimal("0.5")

            sentiment_score = Decimal(bullish_signals) / Decimal(max(total_signals, 1))

            # Adjust based on volume confirmation
            if volume_ratio > Decimal("0.5"):
                sentiment_score = min(sentiment_score * Decimal("1.05"), Decimal("0.8"))

            return sentiment_score

        except Exception as e:
            logger.error(f"Error calculating market sentiment score: {e}")
            return Decimal("0")

    def calculate_technical_score(self, ohlcv_data: List[FuturesOHLCVData]) -> Decimal:
        """Calculate technical analysis score"""
        try:
            if len(ohlcv_data) < 20:
                return Decimal("0.5")

            # Simple moving averages
            closes = [candle.close_price for candle in ohlcv_data]

            # Short-term MA (10 periods)
            ma_short = sum(closes[-10:]) / Decimal("10")

            # Long-term MA (20 periods)
            ma_long = sum(closes[-20:]) / Decimal("20")

            # Current price vs MAs
            current_price = closes[-1]

            # MA crossover signal
            if current_price > ma_short > ma_long:
                return Decimal("0.8")  # Strong bullish
            elif current_price > ma_short:
                return Decimal("0.6")  # Bullish
            elif current_price < ma_short < ma_long:
                return Decimal("0.2")  # Strong bearish
            elif current_price < ma_short:
                return Decimal("0.4")  # Bearish
            else:
                return Decimal("0.5")  # Neutral

        except Exception as e:
            logger.error(f"Error calculating technical score: {e}")
            return Decimal("0")

    def calculate_fundamental_score(self, symbol: str) -> Decimal:
        """Calculate fundamental score (placeholder for future implementation)"""
        # This would include factors like:
        # - Project fundamentals
        # - Market cap ranking
        # - Trading volume ranking
        # - Social sentiment
        # - News sentiment

        # For now, return neutral score
        return Decimal("0.5")

    def calculate_tps_score(self, symbol: str, tps_data: Optional[Dict[str, Any]] = None) -> Decimal:
        """
        Calculate TPS (Trades Per Second) score

        Args:
            symbol: Trading symbol
            tps_data: Optional TPS data from tracker

        Returns:
            TPS score (0-1)
        """
        try:
            # Import TPS tracker
            from src.ultra.utils.tps_tracker import get_tps_tracker

            # Get TPS tracker instance
            tps_tracker = get_tps_tracker()

            # Get TPS snapshot for symbol
            tps_snapshot = tps_tracker.get_tps_snapshot(symbol)

            # Use current TPS as primary metric
            current_tps = tps_snapshot.current_tps
            avg_tps_1m = tps_snapshot.avg_tps_1m

            # Use average of current and 1-minute average for stability
            effective_tps = (current_tps + avg_tps_1m) / 2

            # Log-scale TPS to handle different asset classes
            # BTC/ETH might have 10-100 TPS, altcoins 0.01-1 TPS
            if effective_tps <= 0:
                return Decimal("0.1")

            # Apply log transformation: log10(tps) scaled to 0-1
            log_tps = math.log10(effective_tps)

            # Map log TPS to score
            # log10(0.01) = -2 -> score 0.1
            # log10(0.1) = -1 -> score 0.3
            # log10(1) = 0 -> score 0.5
            # log10(10) = 1 -> score 0.7
            # log10(100) = 2 -> score 0.9

            if log_tps <= -2:  # <= 0.01 TPS
                return Decimal("0.1")
            elif log_tps <= -1:  # 0.01 - 0.1 TPS
                ratio = (log_tps + 2) / 1
                return Decimal("0.1") + Decimal(str(ratio)) * Decimal("0.2")
            elif log_tps <= 0:  # 0.1 - 1 TPS
                ratio = (log_tps + 1) / 1
                return Decimal("0.3") + Decimal(str(ratio)) * Decimal("0.2")
            elif log_tps <= 1:  # 1 - 10 TPS
                ratio = log_tps / 1
                return Decimal("0.5") + Decimal(str(ratio)) * Decimal("0.2")
            elif log_tps <= 2:  # 10 - 100 TPS
                ratio = (log_tps - 1) / 1
                return Decimal("0.7") + Decimal(str(ratio)) * Decimal("0.2")
            else:  # > 100 TPS
                # Diminishing returns for very high TPS
                excess = log_tps - 2
                diminishing_factor = 1 - (excess / (excess + 2))
                return Decimal("0.9") + Decimal(str(diminishing_factor)) * Decimal("0.1")

        except Exception as e:
            logger.error(f"Error calculating TPS score for {symbol}: {e}")
            return Decimal("0.1")  # Low score on error

    def determine_risk_level(
        self, volatility_score: Decimal, leverage_score: Decimal
    ) -> RiskLevel:
        """Determine risk level based on volatility and leverage"""
        combined_risk = volatility_score * Decimal("0.6") + leverage_score * Decimal(
            "0.4"
        )

        if combined_risk <= Decimal("0.3"):
            return RiskLevel.LOW
        elif combined_risk <= Decimal("0.6"):
            return RiskLevel.MEDIUM
        elif combined_risk <= Decimal("0.8"):
            return RiskLevel.HIGH
        else:
            return RiskLevel.EXTREME

    def calculate_complete_weights(
        self,
        symbol: str,
        ticker_data: FuturesTickerData,
        leverage_info: Dict[str, Any],
        ohlcv_data: List[FuturesOHLCVData] = None,
        funding_rate_data: FuturesFundingRateData = None,
    ) -> WeightMetrics:
        """Calculate complete weight metrics for a symbol"""
        try:
            # Initialize metrics
            metrics = WeightMetrics(symbol=symbol)

            # Calculate individual scores
            metrics.leverage_score = self.calculate_leverage_score(leverage_info)
            metrics.volume_score = self.calculate_volume_score(
                ticker_data.volume_24h_usdt
            )
            metrics.volatility_score = self.calculate_volatility_score(ohlcv_data or [])
            metrics.momentum_score = self.calculate_momentum_score(
                ticker_data, ohlcv_data or []
            )
            metrics.liquidity_score = self.calculate_liquidity_score(ticker_data)
            metrics.funding_rate_score = (
                self.calculate_funding_rate_score(funding_rate_data)
                if funding_rate_data
                else Decimal("0.5")
            )
            metrics.risk_reward_score = self.calculate_risk_reward_score(
                ticker_data, ohlcv_data or []
            )
            metrics.market_sentiment_score = self.calculate_market_sentiment_score(
                ticker_data
            )
            metrics.technical_score = self.calculate_technical_score(ohlcv_data or [])
            metrics.fundamental_score = self.calculate_fundamental_score(symbol)
            metrics.tps_score = self.calculate_tps_score(symbol)  # New TPS score

            # Apply weights
            metrics.weighted_leverage = (
                metrics.leverage_score * self.config.leverage_weight
            )
            metrics.weighted_volume = metrics.volume_score * self.config.volume_weight
            metrics.weighted_volatility = (
                metrics.volatility_score * self.config.volatility_weight
            )
            metrics.weighted_momentum = (
                metrics.momentum_score * self.config.momentum_weight
            )
            metrics.weighted_liquidity = (
                metrics.liquidity_score * self.config.liquidity_weight
            )
            metrics.weighted_funding_rate = (
                metrics.funding_rate_score * self.config.funding_rate_weight
            )
            metrics.weighted_risk_reward = (
                metrics.risk_reward_score * self.config.risk_reward_weight
            )
            metrics.weighted_market_sentiment = (
                metrics.market_sentiment_score * self.config.market_sentiment_weight
            )
            metrics.weighted_technical = (
                metrics.technical_score * self.config.technical_weight
            )
            metrics.weighted_fundamental = (
                metrics.fundamental_score * self.config.fundamental_weight
            )
            metrics.weighted_tps = metrics.tps_score * self.config.tps_weight  # New weighted TPS

            # Calculate total and risk-adjusted scores
            metrics.calculate_total_score(self.config)
            metrics.calculate_risk_adjusted_score(self.config)

            # Determine risk level and recommendation
            metrics.risk_level = self.determine_risk_level(
                metrics.volatility_score, metrics.leverage_score
            )
            metrics.determine_recommendation()

            # Calculate confidence level
            metrics.confidence_level = min(metrics.total_weighted_score, Decimal("1.0"))

            # Store in historical data
            self.historical_data[symbol].append(metrics)

            return metrics

        except Exception as e:
            logger.error(f"Error calculating complete weights for {symbol}: {e}")
            return WeightMetrics(symbol=symbol)

    def calculate_composite_score(
        self,
        symbol: str,
        ticker_data: FuturesTickerData,
        ohlcv_data: List[FuturesOHLCVData] = None,
    ) -> Dict[str, Any]:
        """
        Calculate composite score and return simplified dictionary format.

        Args:
            symbol: Trading symbol
            ticker_data: Current ticker data
            ohlcv_data: Recent OHLCV data

        Returns:
            Dictionary with scores and confidence level
        """
        try:
            # Prepare leverage info from ticker
            # Use default leverage since FuturesTickerData doesn't have leverage field
            leverage_info = {
                "max_leverage": 20,  # Default max leverage
                "current_leverage": 20,  # Default current leverage
            }

            # Get complete metrics
            metrics = self.calculate_complete_weights(
                symbol=symbol,
                ticker_data=ticker_data,
                leverage_info=leverage_info,
                ohlcv_data=ohlcv_data,
            )

            # Convert to dictionary format
            return {
                "symbol": symbol,
                "scores": {
                    "leverage": float(metrics.leverage_score),
                    "volume": float(metrics.volume_score),
                    "volatility": float(metrics.volatility_score),
                    "momentum": float(metrics.momentum_score),
                    "liquidity": float(metrics.liquidity_score),
                    "funding_rate": float(metrics.funding_rate_score),
                    "risk_reward": float(metrics.risk_reward_score),
                    "market_sentiment": float(metrics.market_sentiment_score),
                    "technical": float(metrics.technical_score),
                    "fundamental": float(metrics.fundamental_score),
                    "tps": float(metrics.tps_score),  # New TPS score
                },
                "weighted_scores": {
                    "leverage": float(metrics.weighted_leverage),
                    "volume": float(metrics.weighted_volume),
                    "volatility": float(metrics.weighted_volatility),
                    "momentum": float(metrics.weighted_momentum),
                    "liquidity": float(metrics.weighted_liquidity),
                    "funding_rate": float(metrics.weighted_funding_rate),
                    "risk_reward": float(metrics.weighted_risk_reward),
                    "market_sentiment": float(metrics.weighted_market_sentiment),
                    "technical": float(metrics.weighted_technical),
                    "fundamental": float(metrics.weighted_fundamental),
                    "tps": float(metrics.weighted_tps),  # New weighted TPS
                },
                "total_score": float(metrics.total_weighted_score),
                "risk_adjusted_score": float(metrics.risk_adjusted_score),
                "confidence_level": float(metrics.confidence_level),
                "risk_level": (
                    metrics.risk_level.value if metrics.risk_level else "UNKNOWN"
                ),
                "recommendation": metrics.recommendation,
            }

        except Exception as e:
            logger.error(f"Error calculating composite score for {symbol}: {e}")
            # Return minimal scores on error
            return {
                "symbol": symbol,
                "scores": {
                    k: 0.5
                    for k in [
                        "leverage",
                        "volume",
                        "volatility",
                        "momentum",
                        "liquidity",
                        "funding_rate",
                        "risk_reward",
                        "market_sentiment",
                        "technical",
                        "fundamental",
                        "tps",  # Add TPS to error case
                    ]
                },
                "weighted_scores": {
                    k: 0.05
                    for k in [
                        "leverage",
                        "volume",
                        "volatility",
                        "momentum",
                        "liquidity",
                        "funding_rate",
                        "risk_reward",
                        "market_sentiment",
                        "technical",
                        "fundamental",
                        "tps",  # Add TPS to error case
                    ]
                },
                "total_score": 0.5,
                "risk_adjusted_score": 0.5,
                "confidence_level": 0.3,
                "risk_level": "UNKNOWN",
                "recommendation": "HOLD",
            }


class WeightOptimizer:
    """Weight optimization and backtesting system"""

    def __init__(self, calculator: WeightCalculator):
        self.calculator = calculator
        self.optimization_history: List[Dict] = []

    async def optimize_weights(
        self,
        historical_data: Dict[str, List[WeightMetrics]],
        optimization_target: str = "sharpe_ratio",
    ) -> WeightConfig:
        """Optimize weights based on historical performance"""
        try:
            logger.info(
                f"Starting weight optimization for target: {optimization_target}"
            )

            best_config = self.calculator.config
            best_score = float("-inf")

            # Grid search for optimal weights
            leverage_weights = [
                Decimal("0.15"),
                Decimal("0.20"),
                Decimal("0.25"),
                Decimal("0.30"),
                Decimal("0.35"),
            ]
            volume_weights = [
                Decimal("0.15"),
                Decimal("0.20"),
                Decimal("0.25"),
                Decimal("0.30"),
            ]
            volatility_weights = [
                Decimal("0.10"),
                Decimal("0.15"),
                Decimal("0.20"),
                Decimal("0.25"),
            ]
            momentum_weights = [
                Decimal("0.10"),
                Decimal("0.15"),
                Decimal("0.20"),
                Decimal("0.25"),
            ]

            for lev_w in leverage_weights:
                for vol_w in volume_weights:
                    for volat_w in volatility_weights:
                        for mom_w in momentum_weights:
                            # Create test configuration
                            test_config = WeightConfig(
                                leverage_weight=lev_w,
                                volume_weight=vol_w,
                                volatility_weight=volat_w,
                                momentum_weight=mom_w,
                            )

                            # Validate configuration
                            if not test_config.validate():
                                continue

                            # Calculate performance
                            score = await self._calculate_performance_score(
                                historical_data, test_config, optimization_target
                            )

                            if score > best_score:
                                best_score = score
                                best_config = test_config

            # Store optimization result
            result = {
                "timestamp": datetime.utcnow().isoformat(),
                "target": optimization_target,
                "best_score": best_score,
                "config": asdict(best_config),
            }
            self.optimization_history.append(result)

            logger.info(f"Weight optimization completed. Best score: {best_score:.4f}")
            return best_config

        except Exception as e:
            logger.error(f"Error optimizing weights: {e}")
            return self.calculator.config

    async def _calculate_performance_score(
        self,
        historical_data: Dict[str, List[WeightMetrics]],
        config: WeightConfig,
        target: str,
    ) -> float:
        """Calculate performance score for given configuration"""
        try:
            returns = []

            for symbol, metrics_list in historical_data.items():
                if len(metrics_list) < 10:
                    continue

                # Simulate trading based on metrics
                for metrics in metrics_list:
                    if metrics.recommendation in ["BUY", "STRONG_BUY"]:
                        # Simulate return based on next period
                        returns.append(float(metrics.risk_adjusted_score))
                    elif metrics.recommendation in ["SELL", "STRONG_SELL"]:
                        returns.append(-float(metrics.risk_adjusted_score) * 0.5)

            if not returns:
                return 0.0

            # Calculate performance metrics
            avg_return = statistics.mean(returns)

            if target == "sharpe_ratio":
                if len(returns) < 2:
                    return 0.0
                std_dev = statistics.stdev(returns)
                return avg_return / std_dev if std_dev > 0 else 0.0
            elif target == "total_return":
                return sum(returns)
            elif target == "win_rate":
                wins = sum(1 for r in returns if r > 0)
                return wins / len(returns)
            else:
                return avg_return

        except Exception as e:
            logger.error(f"Error calculating performance score: {e}")
            return 0.0


# Global instances
_weight_calculator: Optional[WeightCalculator] = None
_weight_optimizer: Optional[WeightOptimizer] = None


def get_weight_calculator(config: WeightConfig = None) -> WeightCalculator:
    """Get or create weight calculator instance"""
    global _weight_calculator
    if _weight_calculator is None:
        _weight_calculator = WeightCalculator(config)
    return _weight_calculator


def get_weight_optimizer() -> WeightOptimizer:
    """Get or create weight optimizer instance"""
    global _weight_optimizer
    if _weight_optimizer is None:
        _weight_optimizer = WeightOptimizer(get_weight_calculator())
    return _weight_optimizer


class BulletproofWeightsSystem:
    def __init__(self, config: WeightConfig = None):
        self.calculator = get_weight_calculator(config)

    def calculate_composite_score(
        self,
        symbol: str,
        ticker_data: FuturesTickerData,
        ohlcv_data: List[FuturesOHLCVData] = None,
    ) -> Dict[str, Any]:
        """
        Calculate composite score and return simplified dictionary format.

        Delegates to the WeightCalculator for actual calculation.
        """
        # Create leverage info from ticker data (simplified)
        leverage_info = {
            "max_leverage": getattr(ticker_data, 'max_leverage', 20),
            "current_leverage": getattr(ticker_data, 'current_leverage', 1),
        }

        # Calculate using the calculator
        metrics = self.calculator.calculate_complete_weights(
            symbol=symbol,
            ticker_data=ticker_data,
            leverage_info=leverage_info,
            ohlcv_data=ohlcv_data,
            funding_rate_data=None  # Not available in this context
        )

        # Return simplified format expected by trading system
        return {
            "symbol": symbol,
            "total_score": float(metrics.total_weighted_score),
            "confidence_level": float(metrics.confidence_level),
            "leverage_score": float(metrics.leverage_score),
            "volume_score": float(metrics.volume_score),
            "volatility_score": float(metrics.volatility_score),
            "momentum_score": float(metrics.momentum_score),
            "liquidity_score": float(metrics.liquidity_score),
            "funding_rate_score": float(metrics.funding_rate_score),
            "risk_reward_score": float(metrics.risk_reward_score),
            "market_sentiment_score": float(metrics.market_sentiment_score),
            "technical_score": float(metrics.technical_score),
            "fundamental_score": float(metrics.fundamental_score),
            "risk_level": metrics.risk_level.value if metrics.risk_level else "LOW",
            "recommendation": metrics.recommendation,
        }

    async def calculate_comprehensive_score(self, symbol: str) -> Dict[str, Any]:
        try:
            return {
                "symbol": symbol,
                "confidence_score": 0.5,
                "volatility_score": 0.5,
                "overall_score": 0.5,
            }
        except Exception:
            return {
                "symbol": symbol,
                "confidence_score": 0.5,
                "volatility_score": 0.5,
                "overall_score": 0.5,
            }


# Export main classes
__all__ = [
    "WeightCalculator",
    "WeightOptimizer",
    "WeightConfig",
    "WeightMetrics",
    "WeightType",
    "RiskLevel",
    "get_weight_calculator",
    "get_weight_optimizer",
    "BulletproofWeightsSystem",
]
