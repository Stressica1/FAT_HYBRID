#!/usr/bin/env python3
"""
Synthetic Market Data Generator for Advanced Orderbook Testing

Generates realistic market data across different regimes for comprehensive
testing of the advanced orderbook analysis components.

Features:
- 7 distinct market regimes (normal, high_volatility, low_liquidity, stress, crash, bull_market, bear_market)
- Realistic orderbook generation with depth and spread dynamics
- Trade generation with market impact
- L3 order event simulation with pattern detection
- Configurable parameters for each regime

Author: FATDOG Institutional Trading System
Date: December 2025
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any, Union
from dataclasses import dataclass, field
from enum import Enum
import logging
import random

# Import proper L3 types
from ..strategies.advanced_l3_order_processor import OrderEvent, OrderSide, EventType
import logging
import random
import math
from collections import defaultdict, deque
import warnings

warnings.filterwarnings("ignore")

logger = logging.getLogger(__name__)


class MarketRegime(Enum):
    """Market regime types for simulation"""

    NORMAL = "normal"
    HIGH_VOLATILITY = "high_volatility"
    LOW_LIQUIDITY = "low_liquidity"
    STRESS = "stress"
    CRASH = "crash"
    BULL_MARKET = "bull_market"
    BEAR_MARKET = "bear_market"


class OrderType(Enum):
    """Order types for L3 simulation"""

    LIMIT = "limit"
    MARKET = "market"
    ICEBERG = "iceberg"
    HIDDEN = "hidden"
    SPOOF = "spoof"


class OrderSide(Enum):
    """Order sides"""

    BUY = "buy"
    SELL = "sell"


@dataclass
class SyntheticDataConfig:
    """Configuration for synthetic data generation"""

    base_price: float = 50000.0  # BTC base price
    base_volume: float = 1000.0  # Base volume in BTC
    spread_bps: float = 5.0  # Base spread in basis points
    depth_levels: int = 200  # Number of orderbook levels
    volatility: float = 0.02  # Daily volatility
    liquidity_profile: str = "normal"  # normal, thin, thick
    regime: MarketRegime = MarketRegime.NORMAL
    time_interval: float = 0.1  # Seconds between updates
    anomaly_injection: bool = True
    correlation_persistence: float = 0.8


@dataclass
class SyntheticOrderEvent:
    """Synthetic L3 order event"""

    timestamp: datetime
    order_id: str
    side: OrderSide
    order_type: OrderType
    price: float
    size: float
    action: str  # "add", "modify", "cancel"
    hidden_size: float = 0.0


@dataclass
class SyntheticOrderbook:
    """Synthetic orderbook data"""

    symbol: str
    timestamp: datetime
    bids: List[Tuple[float, float]]
    asks: List[Tuple[float, float]]
    mid_price: float
    spread: float
    spread_bps: float
    total_bid_depth: float
    total_ask_depth: float


@dataclass
class SyntheticTrade:
    """Synthetic trade data"""

    timestamp: datetime
    price: float
    size: float
    side: OrderSide
    trade_id: str
    aggressor: bool


class SyntheticDataGenerator:
    """
    Synthetic Data Generator

    Generates realistic market data for testing:
    - Orderbooks with proper depth profiles
    - L3 order events with patterns
    - Trades with market impact
    - Various market regimes
    - Microstructure anomalies
    """

    def __init__(self, config: SyntheticDataConfig = None):
        self.config = config or SyntheticDataConfig()

        # Market state
        self.current_price = self.config.base_price
        self.price_history = deque(maxlen=1000)
        self.volume_history = deque(maxlen=1000)
        self.spread_history = deque(maxlen=1000)

        # Orderbook state
        self.orderbook_state = {}
        self.active_orders = {}
        self.order_counter = 0

        # Market microstructure parameters
        self.impact_coefficient = 0.001
        self.decay_rate = 0.1
        self.noise_level = 0.0001

        # Regime-specific parameters
        self.regime_params = self._init_regime_params()

        # Anomaly generators
        self.anomaly_generators = {
            "spoofing": self._generate_spoofing_events,
            "iceberg": self._generate_iceberg_orders,
            "flash_crash": self._generate_flash_crash,
            "liquidity_vacuum": self._generate_liquidity_vacuum,
        }

        logger.info(
            f"Synthetic Data Generator initialized for {self.config.regime.value} regime"
        )

    def _init_regime_params(self) -> Dict[MarketRegime, Dict[str, float]]:
        """Initialize regime-specific parameters"""
        return {
            MarketRegime.NORMAL: {
                "volatility": 0.02,
                "spread_bps": 5.0,
                "depth_multiplier": 1.0,
                "volume_multiplier": 1.0,
                "impact_multiplier": 1.0,
            },
            MarketRegime.HIGH_VOLATILITY: {
                "volatility": 0.08,
                "spread_bps": 20.0,
                "depth_multiplier": 0.7,
                "volume_multiplier": 2.0,
                "impact_multiplier": 1.5,
            },
            MarketRegime.LOW_LIQUIDITY: {
                "volatility": 0.03,
                "spread_bps": 50.0,
                "depth_multiplier": 0.3,
                "volume_multiplier": 0.5,
                "impact_multiplier": 2.0,
            },
            MarketRegime.STRESS: {
                "volatility": 0.10,
                "spread_bps": 100.0,
                "depth_multiplier": 0.2,
                "volume_multiplier": 3.0,
                "impact_multiplier": 3.0,
            },
            MarketRegime.CRASH: {
                "volatility": 0.20,
                "spread_bps": 200.0,
                "depth_multiplier": 0.1,
                "volume_multiplier": 5.0,
                "impact_multiplier": 5.0,
            },
            MarketRegime.BULL_MARKET: {
                "volatility": 0.015,
                "spread_bps": 3.0,
                "depth_multiplier": 1.5,
                "volume_multiplier": 1.2,
                "impact_multiplier": 0.8,
            },
            MarketRegime.BEAR_MARKET: {
                "volatility": 0.04,
                "spread_bps": 15.0,
                "depth_multiplier": 0.8,
                "volume_multiplier": 1.5,
                "impact_multiplier": 1.3,
            },
        }

    def generate_orderbook(
        self, symbol: str = "BTCUSDT", timestamp: datetime = None
    ) -> SyntheticOrderbook:
        """Generate realistic synthetic orderbook"""
        try:
            if timestamp is None:
                timestamp = datetime.now()

            # Get regime parameters
            params = self.regime_params[self.config.regime]

            # Update price with regime-specific volatility
            price_change = np.random.normal(
                0, params["volatility"] * self.config.base_price * 0.001
            )
            self.current_price = max(1.0, self.current_price + price_change)

            # Calculate spread
            spread_bps = params["spread_bps"] * (1 + np.random.normal(0, 0.2))
            spread = self.current_price * spread_bps / 10000

            # Generate bid side
            bids = self._generate_book_side(
                is_bid=True,
                mid_price=self.current_price,
                spread=spread,
                depth_multiplier=params["depth_multiplier"],
            )

            # Generate ask side
            asks = self._generate_book_side(
                is_bid=False,
                mid_price=self.current_price,
                spread=spread,
                depth_multiplier=params["depth_multiplier"],
            )

            # Calculate metrics
            mid_price = (
                (bids[0][0] + asks[0][0]) / 2 if bids and asks else self.current_price
            )
            total_bid_depth = sum(size for _, size in bids)
            total_ask_depth = sum(size for _, size in asks)

            orderbook = SyntheticOrderbook(
                symbol=symbol,
                timestamp=timestamp,
                bids=bids,
                asks=asks,
                mid_price=mid_price,
                spread=spread,
                spread_bps=spread_bps,
                total_bid_depth=total_bid_depth,
                total_ask_depth=total_ask_depth,
            )

            # Update history
            self.price_history.append(mid_price)
            self.spread_history.append(spread_bps)

            return orderbook

        except Exception as e:
            logger.error(f"Orderbook generation failed: {e}")
            return self._create_empty_orderbook(symbol, timestamp)

    def _generate_book_side(
        self, is_bid: bool, mid_price: float, spread: float, depth_multiplier: float
    ) -> List[Tuple[float, float]]:
        """Generate one side of the orderbook"""
        side = []
        base_price = mid_price - spread / 2 if is_bid else mid_price + spread / 2

        # Price levels
        price_step = spread * 0.1  # 10% of spread per level

        for i in range(self.config.depth_levels):
            price_offset = i * price_step
            price = base_price - price_offset if is_bid else base_price + price_offset

            # Size follows exponential decay with regime adjustment
            base_size = self.config.base_volume * depth_multiplier * 0.1
            size_decay = np.exp(-i * 0.05)
            size_variation = np.random.lognormal(0, 0.3)

            size = base_size * size_decay * size_variation

            # Add some size clustering (market maker behavior)
            if i < 20 and np.random.random() < 0.3:
                size *= np.random.choice([1.5, 2.0, 3.0])

            side.append((price, size))

        return side

    def generate_trades(
        self, orderbook: SyntheticOrderbook, num_trades: int = 10
    ) -> List[SyntheticTrade]:
        """Generate realistic trades based on orderbook"""
        try:
            trades = []
            params = self.regime_params[self.config.regime]

            for i in range(num_trades):
                # Trade timing
                trade_time = orderbook.timestamp + timedelta(
                    seconds=i * self.config.time_interval
                )

                # Determine side based on orderbook imbalance
                if orderbook.bids and orderbook.asks:
                    bid_pressure = sum(size for _, size in orderbook.bids[:5])
                    ask_pressure = sum(size for _, size in orderbook.asks[:5])

                    buy_probability = bid_pressure / (bid_pressure + ask_pressure)
                    side = (
                        OrderSide.BUY
                        if np.random.random() < buy_probability
                        else OrderSide.SELL
                    )
                else:
                    side = np.random.choice([OrderSide.BUY, OrderSide.SELL])

                # Price with market impact
                if side == OrderSide.BUY and orderbook.asks:
                    base_price = orderbook.asks[0][0]
                elif side == OrderSide.SELL and orderbook.bids:
                    base_price = orderbook.bids[0][0]
                else:
                    base_price = orderbook.mid_price

                # Apply market impact
                trade_size = np.random.lognormal(
                    np.log(
                        self.config.base_volume * 0.01 * params["volume_multiplier"]
                    ),
                    0.5,
                )

                impact = (
                    self.impact_coefficient * trade_size * params["impact_multiplier"]
                )
                price_offset = impact if side == OrderSide.BUY else -impact

                trade_price = (
                    base_price
                    + price_offset
                    + np.random.normal(0, self.noise_level * base_price)
                )

                trade = SyntheticTrade(
                    timestamp=trade_time,
                    price=trade_price,
                    size=trade_size,
                    side=side,
                    trade_id=f"trade_{i}_{int(trade_time.timestamp())}",
                    aggressor=True,
                )

                trades.append(trade)

                # Update orderbook state (simplified)
                self._update_orderbook_after_trade(orderbook, trade)

            return trades

        except Exception as e:
            logger.error(f"Trade generation failed: {e}")
            return []

    def generate_l3_events(
        self, orderbook: SyntheticOrderbook, num_events: int = 50
    ) -> List[SyntheticOrderEvent]:
        """Generate L3 order events with realistic patterns"""
        try:
            events = []
            event_time = orderbook.timestamp

            # Base order events
            for i in range(num_events):
                event_time += timedelta(
                    seconds=np.random.exponential(self.config.time_interval)
                )

                # Random order characteristics
                side = np.random.choice([OrderSide.BUY, OrderSide.SELL])
                order_type = np.random.choice(
                    [
                        OrderType.LIMIT,
                        OrderType.LIMIT,
                        OrderType.LIMIT,
                        OrderType.MARKET,
                        OrderType.ICEBERG,
                        OrderType.HIDDEN,
                    ],
                    p=[0.6, 0.15, 0.1, 0.05, 0.07, 0.03],
                )

                # Price near market
                if side == OrderSide.BUY:
                    base_price = (
                        orderbook.bids[0][0] if orderbook.bids else orderbook.mid_price
                    )
                    price_offset = -np.random.exponential(orderbook.spread * 0.5)
                else:
                    base_price = (
                        orderbook.asks[0][0] if orderbook.asks else orderbook.mid_price
                    )
                    price_offset = np.random.exponential(orderbook.spread * 0.5)

                price = base_price + price_offset

                # Size distribution
                if order_type == OrderType.ICEBERG:
                    visible_size = np.random.lognormal(np.log(10), 0.5)
                    hidden_size = visible_size * np.random.randint(2, 10)
                elif order_type == OrderType.HIDDEN:
                    visible_size = 0.1  # Minimum visible
                    hidden_size = np.random.lognormal(np.log(50), 1.0)
                else:
                    visible_size = np.random.lognormal(np.log(20), 1.0)
                    hidden_size = 0.0

                # Action sequence (add -> possibly modify/cancel)
                action = "add"
                if (
                    i > 10 and np.random.random() < 0.3
                ):  # 30% chance to modify/cancel existing orders
                    action = np.random.choice(["modify", "cancel"])

                event = SyntheticOrderEvent(
                    timestamp=event_time,
                    order_id=f"order_{self.order_counter}",
                    side=side,
                    order_type=order_type,
                    price=price,
                    size=visible_size,
                    action=action,
                    hidden_size=hidden_size,
                )

                events.append(event)
                self.order_counter += 1

            # Add anomaly events if enabled
            if self.config.anomaly_injection:
                anomaly_events = self._inject_anomaly_events(orderbook, event_time)
                events.extend(anomaly_events)

            return sorted(events, key=lambda e: e.timestamp)

        except Exception as e:
            logger.error(f"L3 event generation failed: {e}")
            return []

    def _inject_anomaly_events(
        self, orderbook: SyntheticOrderbook, base_time: datetime
    ) -> List[SyntheticOrderEvent]:
        """Inject anomaly events for testing"""
        anomalies = []

        # Randomly select anomaly types
        if np.random.random() < 0.3:  # 30% chance of spoofing
            anomalies.extend(self._generate_spoofing_events(base_time))

        if np.random.random() < 0.2:  # 20% chance of large iceberg
            anomalies.extend(self._generate_iceberg_orders(base_time))

        if np.random.random() < 0.1:  # 10% chance of flash crash conditions
            anomalies.extend(self._generate_flash_crash(base_time))

        return anomalies

    def _generate_spoofing_events(
        self, base_time: datetime
    ) -> List[SyntheticOrderEvent]:
        """Generate spoofing order events"""
        events = []

        # Create large spoof orders
        for i in range(5):
            event_time = base_time + timedelta(seconds=i * 0.01)

            # Large order at best price
            price = self.current_price * (1 - 0.001 if i % 2 == 0 else 1 + 0.001)
            size = np.random.lognormal(np.log(100), 0.3)  # Large size

            # Add spoof order
            add_event = SyntheticOrderEvent(
                timestamp=event_time,
                order_id=f"spoof_add_{i}",
                side=OrderSide.BUY if i % 2 == 0 else OrderSide.SELL,
                order_type=OrderType.SPOOF,
                price=price,
                size=size,
                action="add",
            )
            events.append(add_event)

            # Cancel quickly (spoofing pattern)
            cancel_time = event_time + timedelta(seconds=np.random.uniform(0.05, 0.2))
            cancel_event = SyntheticOrderEvent(
                timestamp=cancel_time,
                order_id=f"spoof_add_{i}",
                side=add_event.side,
                order_type=OrderType.SPOOF,
                price=price,
                size=size,
                action="cancel",
            )
            events.append(cancel_event)

        return events

    def _generate_iceberg_orders(
        self, base_time: datetime
    ) -> List[SyntheticOrderEvent]:
        """Generate iceberg order events"""
        events = []

        # Large iceberg order
        total_size = np.random.lognormal(np.log(500), 0.5)
        visible_size = 10.0
        num_slices = int(total_size / visible_size)

        for i in range(num_slices):
            event_time = base_time + timedelta(seconds=i * 0.5)

            event = SyntheticOrderEvent(
                timestamp=event_time,
                order_id=f"iceberg_{int(base_time.timestamp())}",
                side=np.random.choice([OrderSide.BUY, OrderSide.SELL]),
                order_type=OrderType.ICEBERG,
                price=self.current_price * (1 - 0.002 if i % 2 == 0 else 1 + 0.002),
                size=visible_size,
                action="add",
                hidden_size=visible_size * (num_slices - i - 1),
            )
            events.append(event)

        return events

    def _generate_flash_crash(self, base_time: datetime) -> List[SyntheticOrderEvent]:
        """Generate flash crash conditions"""
        events = []

        # Sudden large sell orders
        for i in range(10):
            event_time = base_time + timedelta(seconds=i * 0.01)

            # Aggressively priced sell orders
            price = self.current_price * (1 - 0.01 * (i + 1))
            size = np.random.lognormal(np.log(50), 0.3)

            event = SyntheticOrderEvent(
                timestamp=event_time,
                order_id=f"crash_sell_{i}",
                side=OrderSide.SELL,
                order_type=OrderType.MARKET,
                price=price,
                size=size,
                action="add",
            )
            events.append(event)

        return events

    def _generate_liquidity_vacuum(
        self, base_time: datetime
    ) -> List[SyntheticOrderEvent]:
        """Generate liquidity vacuum conditions"""
        events = []

        # Cancel large amounts of liquidity
        for i in range(20):
            event_time = base_time + timedelta(seconds=i * 0.001)

            # Cancel events across the book
            price = self.current_price * (1 + np.random.uniform(-0.01, 0.01))
            size = np.random.lognormal(np.log(30), 0.4)

            event = SyntheticOrderEvent(
                timestamp=event_time,
                order_id=f"vacuum_cancel_{i}",
                side=np.random.choice([OrderSide.BUY, OrderSide.SELL]),
                order_type=OrderType.LIMIT,
                price=price,
                size=size,
                action="cancel",
            )
            events.append(event)

        return events

    def _update_orderbook_after_trade(
        self, orderbook: SyntheticOrderbook, trade: SyntheticTrade
    ):
        """Update orderbook after trade (simplified)"""
        try:
            if trade.side == OrderSide.BUY and orderbook.asks:
                # Remove from ask side
                remaining_size = trade.size
                for i, (price, size) in enumerate(orderbook.asks):
                    if remaining_size <= 0:
                        break
                    if size > 0:
                        consumed = min(remaining_size, size)
                        orderbook.asks[i] = (price, size - consumed)
                        remaining_size -= consumed

            elif trade.side == OrderSide.SELL and orderbook.bids:
                # Remove from bid side
                remaining_size = trade.size
                for i, (price, size) in enumerate(orderbook.bids):
                    if remaining_size <= 0:
                        break
                    if size > 0:
                        consumed = min(remaining_size, size)
                        orderbook.bids[i] = (price, size - consumed)
                        remaining_size -= consumed

        except Exception as e:
            logger.warning(f"Orderbook update error: {e}")

    def _create_empty_orderbook(
        self, symbol: str, timestamp: datetime
    ) -> SyntheticOrderbook:
        """Create empty orderbook for error cases"""
        return SyntheticOrderbook(
            symbol=symbol,
            timestamp=timestamp or datetime.now(),
            bids=[],
            asks=[],
            mid_price=self.config.base_price,
            spread=0.0,
            spread_bps=0.0,
            total_bid_depth=0.0,
            total_ask_depth=0.0,
        )

    def generate_market_data(self, symbol: str = "BTCUSDT") -> Dict[str, Any]:
        """Generate comprehensive market data"""
        try:
            orderbook = self.generate_orderbook(symbol)
            trades = self.generate_trades(orderbook)
            l3_events = self.generate_l3_events(orderbook)

            # Calculate derived metrics
            volatility = (
                np.std(list(self.price_history))
                if len(self.price_history) > 1
                else self.config.volatility
            )
            avg_volume = (
                np.mean(list(self.volume_history))
                if self.volume_history
                else self.config.base_volume
            )
            avg_spread = (
                np.mean(list(self.spread_history))
                if self.spread_history
                else self.config.spread_bps
            )

            market_data = {
                "symbol": symbol,
                "timestamp": orderbook.timestamp,
                "price": orderbook.mid_price,
                "volatility": volatility,
                "volume": avg_volume,
                "spread_bps": avg_spread,
                "liquidity_score": min(
                    1.0,
                    (orderbook.total_bid_depth + orderbook.total_ask_depth) / 100000,
                ),
                "market_regime": self.config.regime.value,
                "orderbook": {"bids": orderbook.bids, "asks": orderbook.asks},
                "trades": [
                    {
                        "timestamp": trade.timestamp.isoformat(),
                        "price": trade.price,
                        "amount": trade.size,
                        "side": trade.side.value,
                    }
                    for trade in trades
                ],
                "l3_events": [
                    {
                        "timestamp": event.timestamp.isoformat(),
                        "order_id": event.order_id,
                        "side": event.side.value,
                        "type": event.order_type.value,
                        "price": event.price,
                        "size": event.size,
                        "action": event.action,
                        "hidden_size": event.hidden_size,
                    }
                    for event in l3_events
                ],
            }

            return market_data

        except Exception as e:
            logger.error(f"Market data generation failed: {e}")
            return {}

    def generate_time_series(
        self, symbol: str = "BTCUSDT", num_points: int = 1000
    ) -> pd.DataFrame:
        """Generate time series of market data"""
        try:
            data_points = []
            current_time = datetime.now() - timedelta(
                seconds=num_points * self.config.time_interval
            )

            for i in range(num_points):
                # Update timestamp
                current_time += timedelta(seconds=self.config.time_interval)

                # Generate data point
                market_data = self.generate_market_data(symbol)
                market_data["timestamp"] = current_time

                data_points.append(market_data)

            return pd.DataFrame(data_points)

        except Exception as e:
            logger.error(f"Time series generation failed: {e}")
            return pd.DataFrame()

    def set_regime(self, new_regime: MarketRegime):
        """Update market regime"""
        logger.info(
            f"Changing regime from {self.config.regime.value} to {new_regime.value}"
        )
        self.config.regime = new_regime

    def get_generator_status(self) -> Dict[str, Any]:
        """Get generator status"""
        return {
            "current_regime": self.config.regime.value,
            "current_price": self.current_price,
            "base_price": self.config.base_price,
            "price_history_size": len(self.price_history),
            "orders_generated": self.order_counter,
            "config": {
                "volatility": self.config.volatility,
                "spread_bps": self.config.spread_bps,
                "depth_levels": self.config.depth_levels,
                "anomaly_injection": self.config.anomaly_injection,
            },
        }
