#!/usr/bin/env python3
"""
Institutional-Grade L2/L3 Reversal Detector
============================================

Detects market reversals using pure orderbook microstructure:
- L2 imbalance ratio monitoring with sudden flips
- L3 order flow aggression tracking
- Spoofing detection (large orders appearing/vanishing)
- Failed breakout signature detection
- Liquidity vacuum detection

NO retail indicators - only institutional L2/L3 analysis.
"""

import asyncio
import logging
import time
from collections import deque, defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple, Any
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class ReversalSignal:
    """Reversal signal with confidence and evidence"""

    direction: str  # "BUY" or "SELL"
    confidence: float  # 0.0 to 1.0
    evidence: Dict[str, Any]  # Supporting evidence
    timestamp: float
    imbalance_ratio: float
    aggression_score: float
    spoofing_detected: bool
    vacuum_detected: bool


class ReversalDetector:
    """
    Institutional-grade reversal detector using L2/L3 orderbook data.

    Core Principles:
    1. Imbalance flips indicate momentum shift
    2. Failed breakouts show exhaustion
    3. Spoofing reveals false pressure
    4. Liquidity vacuums trigger sharp reversals
    """

    def __init__(self, symbol: str, config: Optional[Dict] = None):
        self.symbol = symbol
        self.config = config or {}

        # Rolling windows (using deque for O(1) operations)
        self.imbalance_window_500ms = deque(maxlen=50)  # 500ms at 10ms intervals
        self.imbalance_window_1s = deque(maxlen=100)  # 1s at 10ms intervals
        self.imbalance_window_5s = deque(maxlen=500)  # 5s at 10ms intervals

        # L3 order flow tracking
        self.market_orders = deque(maxlen=1000)  # Last 1000 market orders
        self.large_orders = deque(maxlen=500)  # Track large limit orders
        self.canceled_orders = deque(maxlen=500)  # Track cancellations

        # Liquidity tracking
        self.bid_levels = defaultdict(lambda: deque(maxlen=100))
        self.ask_levels = defaultdict(lambda: deque(maxlen=100))

        # Detection thresholds
        self.imbalance_flip_threshold = self.config.get("imbalance_flip_threshold", 0.5)
        self.large_order_size = self.config.get("large_order_size", 10000)
        self.spoof_time_window = self.config.get("spoof_time_window", 1.0)  # seconds
        self.vacuum_threshold = self.config.get(
            "vacuum_threshold", 0.7
        )  # 70% liquidity loss

        # State tracking
        self.last_imbalance = 1.0
        self.last_direction = "NEUTRAL"
        self.detection_history = deque(maxlen=100)

        logger.info(f"🔍 ReversalDetector initialized for {symbol}")

    async def process_l2_data(self, orderbook: Dict) -> Optional[ReversalSignal]:
        """
        Process L2 orderbook data for reversal signals.

        Args:
            orderbook: {'bids': [[price, size], ...], 'asks': [[price, size], ...]}

        Returns:
            ReversalSignal if detected, None otherwise
        """
        try:
            if not orderbook or "bids" not in orderbook or "asks" not in orderbook:
                return None

            # Calculate imbalance ratio
            imbalance = self._calculate_imbalance_ratio(orderbook)
            current_time = time.time()

            # Store in rolling windows
            self.imbalance_window_500ms.append((current_time, imbalance))
            self.imbalance_window_1s.append((current_time, imbalance))
            self.imbalance_window_5s.append((current_time, imbalance))

            # Detect sudden imbalance flip
            flip_signal = self._detect_imbalance_flip(imbalance, current_time)

            # Detect liquidity vacuum
            vacuum_signal = self._detect_liquidity_vacuum(orderbook, current_time)

            # Combine signals
            if flip_signal or vacuum_signal:
                return self._generate_reversal_signal(
                    direction=(
                        flip_signal.direction
                        if flip_signal
                        else vacuum_signal.direction
                    ),
                    confidence=max(
                        flip_signal.confidence if flip_signal else 0,
                        vacuum_signal.confidence if vacuum_signal else 0,
                    ),
                    evidence={
                        "imbalance_flip": flip_signal.evidence if flip_signal else None,
                        "liquidity_vacuum": (
                            vacuum_signal.evidence if vacuum_signal else None
                        ),
                        "current_imbalance": imbalance,
                        "imbalance_history": list(self.imbalance_window_1s)[-10:],
                    },
                    imbalance_ratio=imbalance,
                    aggression_score=self._calculate_aggression_score(),
                    spoofing_detected=self._detect_spoofing(current_time),
                    vacuum_detected=bool(vacuum_signal),
                )

            return None

        except Exception as e:
            logger.error(f"❌ L2 processing error: {e}")
            return None

    async def process_l3_data(self, trade_data: Dict) -> Optional[ReversalSignal]:
        """
        Process L3 order flow data for reversal signals.

        Args:
            trade_data: Trade information including side, size, and aggressor
        """
        try:
            current_time = time.time()

            # Store market order
            if trade_data.get("is_market", False):
                self.market_orders.append(
                    {
                        "time": current_time,
                        "side": trade_data["side"],
                        "size": trade_data["size"],
                        "price": trade_data["price"],
                    }
                )

            # Check for failed breakout pattern
            breakout_signal = self._detect_failed_breakout(current_time)

            if breakout_signal:
                return self._generate_reversal_signal(
                    direction=breakout_signal.direction,
                    confidence=breakout_signal.confidence,
                    evidence={"failed_breakout": breakout_signal.evidence},
                    imbalance_ratio=self._get_current_imbalance(),
                    aggression_score=self._calculate_aggression_score(),
                    spoofing_detected=self._detect_spoofing(current_time),
                    vacuum_detected=False,
                )

            return None

        except Exception as e:
            logger.error(f"❌ L3 processing error: {e}")
            return None

    def _calculate_imbalance_ratio(self, orderbook: Dict) -> float:
        """Calculate bid/ask imbalance ratio: total_bid_vol / total_ask_vol"""
        try:
            # Sum top 10 levels
            bid_vol = sum(float(bid[1]) for bid in orderbook["bids"][:10])
            ask_vol = sum(float(ask[1]) for ask in orderbook["asks"][:10])

            if ask_vol == 0:
                return float("inf")

            return bid_vol / ask_vol

        except Exception as e:
            logger.warning(f"Imbalance calculation error: {e}")
            return 1.0

    def _detect_imbalance_flip(
        self, current_imbalance: float, current_time: float
    ) -> Optional[ReversalSignal]:
        """Detect sudden imbalance flips indicating momentum shift"""
        try:
            # Check recent imbalance history
            if len(self.imbalance_window_1s) < 10:
                return None

            # Get average imbalance over last 1s
            recent_imbalances = [imb for _, imb in list(self.imbalance_window_1s)[-10:]]
            avg_recent = np.mean(recent_imbalances)

            # Detect flip from bullish to bearish
            if (self.last_imbalance > 2.0 and current_imbalance < 0.5) or (
                avg_recent > 2.0 and current_imbalance < 0.5
            ):
                return ReversalSignal(
                    direction="SELL",
                    confidence=min(0.8, (2.0 - current_imbalance) / 1.5),
                    evidence={
                        "type": "imbalance_flip_bearish",
                        "previous_imbalance": self.last_imbalance,
                        "current_imbalance": current_imbalance,
                        "flip_magnitude": self.last_imbalance - current_imbalance,
                    },
                    timestamp=current_time,
                    imbalance_ratio=current_imbalance,
                    aggression_score=0,
                    spoofing_detected=False,
                    vacuum_detected=False,
                )

            # Detect flip from bearish to bullish
            elif (self.last_imbalance < 0.5 and current_imbalance > 2.0) or (
                avg_recent < 0.5 and current_imbalance > 2.0
            ):
                return ReversalSignal(
                    direction="BUY",
                    confidence=min(0.8, (current_imbalance - 0.5) / 1.5),
                    evidence={
                        "type": "imbalance_flip_bullish",
                        "previous_imbalance": self.last_imbalance,
                        "current_imbalance": current_imbalance,
                        "flip_magnitude": current_imbalance - self.last_imbalance,
                    },
                    timestamp=current_time,
                    imbalance_ratio=current_imbalance,
                    aggression_score=0,
                    spoofing_detected=False,
                    vacuum_detected=False,
                )

            self.last_imbalance = current_imbalance
            return None

        except Exception as e:
            logger.warning(f"Imbalance flip detection error: {e}")
            return None

    def _detect_liquidity_vacuum(
        self, orderbook: Dict, current_time: float
    ) -> Optional[ReversalSignal]:
        """Detect sudden liquidity withdrawal on one side"""
        try:

            def _extract_price_size(
                level: Any,
            ) -> Tuple[Optional[float], Optional[float]]:
                """Bitget orderbook levels may be [price, size] or [price, size, ...]."""
                try:
                    if not isinstance(level, (list, tuple)) or len(level) < 2:
                        return None, None
                    return float(level[0]), float(level[1])
                except Exception:
                    return None, None

            # Track liquidity at each level
            for i, level in enumerate(orderbook["bids"][:5]):
                _, size = _extract_price_size(level)
                if size is not None:
                    self.bid_levels[i].append((current_time, float(size)))

            for i, level in enumerate(orderbook["asks"][:5]):
                _, size = _extract_price_size(level)
                if size is not None:
                    self.ask_levels[i].append((current_time, float(size)))

            # Check for vacuum in bid liquidity (bearish signal)
            if len(self.bid_levels[0]) >= 10:
                recent_bid_sizes = [size for _, size in list(self.bid_levels[0])[-10:]]
                avg_bid = np.mean(recent_bid_sizes[:-1])  # Exclude current
                current_bid = recent_bid_sizes[-1]

                if avg_bid > 0 and (current_bid / avg_bid) < (
                    1 - self.vacuum_threshold
                ):
                    return ReversalSignal(
                        direction="SELL",
                        confidence=min(0.7, self.vacuum_threshold),
                        evidence={
                            "type": "bid_liquidity_vacuum",
                            "previous_size": avg_bid,
                            "current_size": current_bid,
                            "vacuum_percentage": (avg_bid - current_bid) / avg_bid,
                        },
                        timestamp=current_time,
                        imbalance_ratio=self._get_current_imbalance(),
                        aggression_score=0,
                        spoofing_detected=False,
                        vacuum_detected=True,
                    )

            # Check for vacuum in ask liquidity (bullish signal)
            if len(self.ask_levels[0]) >= 10:
                recent_ask_sizes = [size for _, size in list(self.ask_levels[0])[-10:]]
                avg_ask = np.mean(recent_ask_sizes[:-1])  # Exclude current
                current_ask = recent_ask_sizes[-1]

                if avg_ask > 0 and (current_ask / avg_ask) < (
                    1 - self.vacuum_threshold
                ):
                    return ReversalSignal(
                        direction="BUY",
                        confidence=min(0.7, self.vacuum_threshold),
                        evidence={
                            "type": "ask_liquidity_vacuum",
                            "previous_size": avg_ask,
                            "current_size": current_ask,
                            "vacuum_percentage": (avg_ask - current_ask) / avg_ask,
                        },
                        timestamp=current_time,
                        imbalance_ratio=self._get_current_imbalance(),
                        aggression_score=0,
                        spoofing_detected=False,
                        vacuum_detected=True,
                    )

            return None

        except Exception as e:
            logger.warning(f"Liquidity vacuum detection error: {e}")
            return None

    def _detect_failed_breakout(self, current_time: float) -> Optional[ReversalSignal]:
        """Detect failed breakout when aggressive buying fails to move price"""
        try:
            if len(self.market_orders) < 50:
                return None

            # Get recent aggressive buys
            recent_buys = [
                order
                for order in list(self.market_orders)[-50:]
                if order["side"] == "buy" and order["size"] > self.large_order_size / 10
            ]

            if len(recent_buys) < 10:
                return None

            # Check if price failed to increase despite heavy buying
            buy_prices = [order["price"] for order in recent_buys]
            price_change = (
                (buy_prices[-1] - buy_prices[0]) / buy_prices[0]
                if buy_prices[0] > 0
                else 0
            )

            total_buy_volume = sum(order["size"] for order in recent_buys)

            # Failed breakout: heavy buying but price went down or stayed flat
            if total_buy_volume > self.large_order_size and price_change < 0.001:
                return ReversalSignal(
                    direction="SELL",
                    confidence=min(0.6, total_buy_volume / (self.large_order_size * 2)),
                    evidence={
                        "type": "failed_breakout_bearish",
                        "buy_volume": total_buy_volume,
                        "price_change": price_change,
                        "order_count": len(recent_buys),
                    },
                    timestamp=current_time,
                    imbalance_ratio=self._get_current_imbalance(),
                    aggression_score=total_buy_volume / 1000,
                    spoofing_detected=False,
                    vacuum_detected=False,
                )

            # Check for failed breakdown (heavy selling but price stable)
            recent_sells = [
                order
                for order in list(self.market_orders)[-50:]
                if order["side"] == "sell"
                and order["size"] > self.large_order_size / 10
            ]

            if len(recent_sells) < 10:
                return None

            sell_prices = [order["price"] for order in recent_sells]
            price_change_sell = (
                (sell_prices[0] - sell_prices[-1]) / sell_prices[0]
                if sell_prices[0] > 0
                else 0
            )

            total_sell_volume = sum(order["size"] for order in recent_sells)

            if total_sell_volume > self.large_order_size and price_change_sell < 0.001:
                return ReversalSignal(
                    direction="BUY",
                    confidence=min(
                        0.6, total_sell_volume / (self.large_order_size * 2)
                    ),
                    evidence={
                        "type": "failed_breakout_bullish",
                        "sell_volume": total_sell_volume,
                        "price_change": -price_change_sell,
                        "order_count": len(recent_sells),
                    },
                    timestamp=current_time,
                    imbalance_ratio=self._get_current_imbalance(),
                    aggression_score=total_sell_volume / 1000,
                    spoofing_detected=False,
                    vacuum_detected=False,
                )

            return None

        except Exception as e:
            logger.warning(f"Failed breakout detection error: {e}")
            return None

    def _detect_spoofing(self, current_time: float) -> bool:
        """Detect spoofing: large orders that appear and vanish quickly"""
        try:
            # Clean old orders
            self.large_orders = deque(
                [
                    order
                    for order in self.large_orders
                    if current_time - order["time"] < self.spoof_time_window * 2
                ],
                maxlen=500,
            )

            self.canceled_orders = deque(
                [
                    order
                    for order in self.canceled_orders
                    if current_time - order["time"] < self.spoof_time_window * 2
                ],
                maxlen=500,
            )

            # Check for large orders that were canceled within 1s
            spoof_detected = False
            for canceled in self.canceled_orders:
                if canceled["size"] > self.large_order_size:
                    # Check if this order existed recently
                    for large in self.large_orders:
                        if (
                            abs(large["price"] - canceled["price"]) < 0.0001
                            and large["side"] == canceled["side"]
                            and abs(large["time"] - canceled["time"])
                            < self.spoof_time_window
                        ):
                            spoof_detected = True
                            break

            return spoof_detected

        except Exception as e:
            logger.warning(f"Spoofing detection error: {e}")
            return False

    def _calculate_aggression_score(self) -> float:
        """Calculate market order aggression score (0-1)"""
        try:
            if len(self.market_orders) < 20:
                return 0

            recent_orders = list(self.market_orders)[-20:]
            market_order_ratio = len(recent_orders) / 20  # Ratio of market orders

            # Size-weighted aggression
            avg_size = np.mean([order["size"] for order in recent_orders])
            size_score = min(1.0, avg_size / self.large_order_size)

            return (market_order_ratio + size_score) / 2

        except Exception:
            return 0

    def _get_current_imbalance(self) -> float:
        """Get most recent imbalance ratio"""
        if self.imbalance_window_500ms:
            return self.imbalance_window_500ms[-1][1]
        return 1.0

    def _generate_reversal_signal(
        self,
        direction: str,
        confidence: float,
        evidence: Dict,
        imbalance_ratio: float,
        aggression_score: float,
        spoofing_detected: bool,
        vacuum_detected: bool,
    ) -> ReversalSignal:
        """Generate a reversal signal with all evidence"""
        signal = ReversalSignal(
            direction=direction,
            confidence=confidence,
            evidence=evidence,
            timestamp=time.time(),
            imbalance_ratio=imbalance_ratio,
            aggression_score=aggression_score,
            spoofing_detected=spoofing_detected,
            vacuum_detected=vacuum_detected,
        )

        # Store in history
        self.detection_history.append(signal)
        self.last_direction = direction

        logger.info(
            f"🔄 REVERSAL DETECTED: {direction} | Confidence: {confidence:.2f} | "
            f"Imbalance: {imbalance_ratio:.2f} | Evidence: {list(evidence.keys())}"
        )

        return signal

    def add_large_order(self, side: str, price: float, size: float):
        """Track large limit orders for spoofing detection"""
        if size > self.large_order_size:
            self.large_orders.append(
                {"time": time.time(), "side": side, "price": price, "size": size}
            )

    def add_cancellation(self, side: str, price: float, size: float):
        """Track order cancellations for spoofing detection"""
        self.canceled_orders.append(
            {"time": time.time(), "side": side, "price": price, "size": size}
        )

    def get_reversal_confirmation(self, signal: ReversalSignal) -> bool:
        """
        Confirm reversal signal meets institutional criteria.

        Returns True if signal should be acted upon.
        """
        try:
            # Minimum confidence threshold
            if signal.confidence < 0.5:
                return False

            # Check for multiple confirming factors
            confirmations = 0
            if signal.imbalance_ratio < 0.3 or signal.imbalance_ratio > 3.0:
                confirmations += 1
            if signal.aggression_score > 0.7:
                confirmations += 1
            if signal.vacuum_detected:
                confirmations += 1
            if signal.spoofing_detected:
                confirmations += 1

            # Require at least 2 confirmations
            return confirmations >= 2

        except Exception as e:
            logger.error(f"Reversal confirmation error: {e}")
            return False

    def get_audit_trail(self, minutes: int = 5) -> List[Dict]:
        """Get audit trail of recent detections"""
        try:
            cutoff_time = time.time() - (minutes * 60)
            trail = []

            for signal in self.detection_history:
                if signal.timestamp > cutoff_time:
                    trail.append(
                        {
                            "timestamp": signal.timestamp,
                            "direction": signal.direction,
                            "confidence": signal.confidence,
                            "evidence": signal.evidence,
                            "imbalance_ratio": signal.imbalance_ratio,
                            "aggression_score": signal.aggression_score,
                            "spoofing_detected": signal.spoofing_detected,
                            "vacuum_detected": signal.vacuum_detected,
                        }
                    )

            return trail

        except Exception as e:
            logger.error(f"Audit trail error: {e}")
            return []
