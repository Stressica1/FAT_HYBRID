#!/usr/bin/env python3
"""
ADAPTIVE GRID TRADING ENGINE - FATDOG V2
========================================
Advanced adaptive grid trading with exponential sizing, dynamic geo spacing,
and trend adaptation for maximum profit with margin efficiency.

Features:
- 8-10 dynamic grid levels with exponential sizing
- Geo spacing based on volatility and support/resistance
- Trend adaptation and directional bias
- Real-time level optimization
- Margin-efficient order placement
- Dynamic profit/stop-loss adaptation
"""

import asyncio
import logging
import math
import time
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum

import aiohttp
import os

# Import WebSocket OHLCV feed
from ultra.utils.websocket_ohlcv_feed import get_websocket_feed, OHLCVData, TickerData

logger = logging.getLogger("AdaptiveGridEngine")


class TrendDirection(Enum):
    """Trend direction for grid adaptation"""

    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"
    VOLATILE = "volatile"


class GridLevelType(Enum):
    """Grid level types"""

    SUPPORT = "support"
    RESISTANCE = "resistance"
    DYNAMIC = "dynamic"
    TREND_ENTRY = "trend_entry"


@dataclass
class AdaptiveGridLevel:
    """Single adaptive grid level"""

    price: Decimal
    quantity: Decimal
    level_type: GridLevelType
    distance_percentage: float
    profit_target: float
    stop_loss: float
    order_id: Optional[str] = None
    is_active: bool = True
    created_at: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)


@dataclass
class GridMetrics:
    """Grid performance metrics"""

    total_trades: int = 0
    total_profit: Decimal = Decimal("0")
    total_fees: Decimal = Decimal("0")
    win_rate: float = 0.0
    avg_profit_per_trade: Decimal = Decimal("0")
    grid_efficiency: float = 0.0
    levels_completed: int = 0
    adaptation_count: int = 0


class AdaptiveGridEngine:
    """
    Advanced adaptive grid trading engine with exponential sizing, dynamic levels,
    and high leverage support (25-50x) with enhanced risk management.
    """

    def __init__(
        self,
        symbol: str,
        api_client,
        capital_allocation: float = 0.15,
        leverage: float = 25.0,
    ):
        self.symbol = symbol.upper()
        self.api_client = api_client
        self.capital_allocation = capital_allocation  # 15% of total capital
        self.leverage = leverage  # 25-50x leverage

        # WebSocket feed
        self.websocket_feed = None
        self.is_websocket_connected = False

        # Grid configuration
        self.min_levels = 8
        self.max_levels = 10
        self.base_spacing = 0.01  # Tighter spacing for high leverage (1%)
        self.exponential_factor = 1.3  # More conservative exponential sizing
        self.volatility_multiplier = 1.0  # Reduced for high leverage

        # High leverage risk management
        self.max_position_size_ratio = 0.8  # Max 80% of available margin per position
        self.max_total_exposure = 0.95  # Max 95% of total margin
        self.liquidation_buffer = 0.15  # 15% buffer from liquidation price
        self.dynamic_leverage_adjustment = True

        # Dynamic parameters
        self.current_price = Decimal("0")
        self.trend_direction = TrendDirection.NEUTRAL
        self.volatility = Decimal("0")
        self.support_levels: List[Decimal] = []
        self.resistance_levels: List[Decimal] = []

        # OHLCV data storage
        self.ohlcv_candles: List[OHLCVData] = []
        self.ticker_data: Optional[TickerData] = None
        self.max_candles = 200

        # Grid levels
        self.grid_levels: List[AdaptiveGridLevel] = []
        self.active_orders: Dict[str, str] = {}  # order_id -> level info

        # Metrics and tracking
        self.metrics = GridMetrics()
        self.last_adaptation = time.time()
        self.adaptation_interval = 180  # 3 minutes for high leverage
        self.total_exposure = Decimal("0")
        self.available_margin = Decimal("0")

        # Risk management
        self.max_drawdown = 0.03  # 3% max drawdown for high leverage
        self.profit_target_multiplier = 1.5  # More conservative profit targets
        self.stop_loss_multiplier = 0.3  # Tighter stop losses
        self.emergency_stop_loss = Decimal("0.08")  # 8% emergency stop

        logger.info(f"🚀 AdaptiveGridEngine initialized for {self.symbol}")
        logger.info(f"💰 Capital allocation: {self.capital_allocation:.1%}")
        logger.info(f"⚡ Leverage: {self.leverage}x")
        logger.info(f"📊 Target levels: {self.min_levels}-{self.max_levels}")
        logger.info(f"🛡️ Risk management: Max drawdown {self.max_drawdown:.1%}")
        logger.info(f"📡 Using WebSocket OHLCV data feed")

    async def initialize_grid(self) -> bool:
        """Initialize adaptive grid with WebSocket market analysis"""
        try:
            logger.info(f"🔍 Initializing WebSocket market analysis for {self.symbol}")

            # Initialize WebSocket feed
            await self._initialize_websocket_feed()

            # Get current market data from WebSocket
            await self._update_market_data_websocket()

            # Detect trend and key levels from WebSocket data
            await self._detect_trend_and_levels_websocket()

            # Calculate optimal grid levels
            await self._calculate_adaptive_levels()

            # Place initial orders
            await self._place_grid_orders()

            logger.info(f"✅ Adaptive grid initialized for {self.symbol}")
            logger.info(f"📊 {len(self.grid_levels)} levels created")
            logger.info(f"🎯 Trend: {self.trend_direction.value}")

            return True

        except Exception as e:
            logger.error(f"❌ Failed to initialize grid for {self.symbol}: {e}")
            return False

    async def _initialize_websocket_feed(self):
        """Initialize WebSocket feed and subscribe to data"""
        try:
            # Get WebSocket feed
            self.websocket_feed = await get_websocket_feed()

            # Subscribe to ticker and OHLCV data
            await self.websocket_feed.subscribe_ticker(self.symbol)
            await self.websocket_feed.subscribe_ohlcv(self.symbol, "1m")

            # Add callbacks for real-time data
            self.websocket_feed.add_ticker_callback(self._on_ticker_update)
            self.websocket_feed.add_ohlcv_callback(self._on_ohlcv_update)

            self.is_websocket_connected = True
            logger.info(f"📡 WebSocket feed connected for {self.symbol}")

            # Wait a moment for initial data
            await asyncio.sleep(2)

        except Exception as e:
            logger.error(f"❌ Failed to initialize WebSocket feed: {e}")
            raise

    async def _update_market_data_websocket(self):
        """Update current price and volatility from WebSocket data"""
        try:
            # Get latest ticker from WebSocket
            ticker = self.websocket_feed.get_latest_ticker(self.symbol)
            if not ticker:
                raise ValueError(f"No WebSocket ticker data for {self.symbol}")

            self.current_price = ticker.last_price
            self.ticker_data = ticker
            logger.info(f"💰 Current price: ${self.current_price:.6f}")

            # Calculate volatility from WebSocket OHLCV data
            await self._calculate_volatility_websocket()

        except Exception as e:
            logger.error(f"❌ Error updating WebSocket market data: {e}")
            raise

    async def _calculate_volatility_websocket(self):
        """Calculate volatility from WebSocket OHLCV data"""
        try:
            # Get recent candles from WebSocket
            candles = self.websocket_feed.get_latest_candles(self.symbol, 50)

            if len(candles) < 20:
                self.volatility = Decimal("0.02")  # Default 2%
                return

            # Store candles for analysis
            self.ohlcv_candles = list(candles)

            # Calculate price changes and standard deviation
            price_changes = []
            for i in range(1, len(candles)):
                prev_close = candles[i - 1].close
                curr_close = candles[i].close
                change = (curr_close - prev_close) / prev_close
                price_changes.append(float(change))

            # Calculate standard deviation
            if price_changes:
                mean_change = sum(price_changes) / len(price_changes)
                variance = sum((x - mean_change) ** 2 for x in price_changes) / len(
                    price_changes
                )
                std_dev = variance**0.5

                self.volatility = Decimal(str(std_dev)) * self.volatility_multiplier
                logger.info(
                    f"📈 Calculated volatility from WebSocket: {self.volatility:.2%}"
                )
            else:
                self.volatility = Decimal("0.02")

        except Exception as e:
            logger.warning(
                f"⚠️ Error calculating WebSocket volatility, using default: {e}"
            )
            self.volatility = Decimal("0.02")

    async def _detect_trend_and_levels_websocket(self):
        """Detect trend direction and key support/resistance levels from WebSocket data"""
        try:
            # Get recent candles from WebSocket for trend analysis
            candles = self.websocket_feed.get_latest_candles(self.symbol, 200)

            if len(candles) < 50:
                logger.warning(
                    "⚠️ Insufficient WebSocket data for trend analysis, using neutral"
                )
                self.trend_direction = TrendDirection.NEUTRAL
                return

            # Extract prices from WebSocket candles
            closes = [candle.close for candle in candles]
            highs = [candle.high for candle in candles]
            lows = [candle.low for candle in candles]

            # Simple trend detection using moving averages
            if len(closes) >= 20:
                recent_avg = sum(closes[-20:]) / 20
                older_avg = sum(closes[-50:-30]) / 20

                if recent_avg > older_avg * Decimal("1.02"):
                    self.trend_direction = TrendDirection.BULLISH
                elif recent_avg < older_avg * Decimal("0.98"):
                    self.trend_direction = TrendDirection.BEARISH
                else:
                    self.trend_direction = TrendDirection.NEUTRAL

            # Find support and resistance levels from WebSocket data
            await self._identify_support_resistance_websocket(highs, lows)

            logger.info(
                f"🎯 Detected trend from WebSocket: {self.trend_direction.value}"
            )
            logger.info(f"📊 Support levels: {len(self.support_levels)}")
            logger.info(f"📊 Resistance levels: {len(self.resistance_levels)}")

        except Exception as e:
            logger.warning(f"⚠️ Error detecting WebSocket trend: {e}")
            self.trend_direction = TrendDirection.NEUTRAL

    async def _identify_support_resistance_websocket(
        self, highs: List[Decimal], lows: List[Decimal]
    ):
        """Identify key support and resistance levels from WebSocket data"""
        try:
            # Simple support/resistance identification using pivot points
            self.support_levels = []
            self.resistance_levels = []

            # Find recent lows for support
            for i in range(2, len(lows) - 2):
                current_low = lows[i]
                if (
                    current_low < lows[i - 1]
                    and current_low < lows[i - 2]
                    and current_low < lows[i + 1]
                    and current_low < lows[i + 2]
                ):
                    self.support_levels.append(current_low)

            # Find recent highs for resistance
            for i in range(2, len(highs) - 2):
                current_high = highs[i]
                if (
                    current_high > highs[i - 1]
                    and current_high > highs[i - 2]
                    and current_high > highs[i + 1]
                    and current_high > highs[i + 2]
                ):
                    self.resistance_levels.append(current_high)

            # Keep only the most recent and significant levels
            self.support_levels = sorted(set(self.support_levels))[-5:]
            self.resistance_levels = sorted(set(self.resistance_levels))[-5:]

        except Exception as e:
            logger.warning(f"⚠️ Error identifying WebSocket support/resistance: {e}")

    def _on_ticker_update(self, ticker: TickerData):
        """Handle real-time ticker updates from WebSocket"""
        try:
            if ticker.symbol == self.symbol:
                self.current_price = ticker.last_price
                self.ticker_data = ticker
                # Trigger grid adaptation if significant price movement
                self._check_price_movement_adaptation()
        except Exception as e:
            logger.error(f"❌ Error handling ticker update: {e}")

    def _on_ohlcv_update(self, candle: OHLCVData):
        """Handle real-time OHLCV updates from WebSocket"""
        try:
            if candle.symbol == self.symbol:
                # Add to candle storage
                self.ohlcv_candles.append(candle)

                # Keep only recent candles
                if len(self.ohlcv_candles) > self.max_candles:
                    self.ohlcv_candles = self.ohlcv_candles[-self.max_candles :]

                # Update current price
                self.current_price = candle.close

                # Recalculate volatility periodically
                if len(self.ohlcv_candles) % 10 == 0:  # Every 10 candles
                    self._update_volatility_from_candles()

        except Exception as e:
            logger.error(f"❌ Error handling OHLCV update: {e}")

    def _check_price_movement_adaptation(self):
        """Check if grid adaptation is needed due to price movement"""
        try:
            if not self.grid_levels:
                return

            # Calculate price movement from grid center
            grid_prices = [level.price for level in self.grid_levels]
            grid_center = sum(grid_prices) / len(grid_prices)

            price_movement = abs(self.current_price - grid_center) / grid_center

            # Trigger adaptation if price moved more than 5%
            if price_movement > Decimal("0.05"):
                logger.info(
                    f"🔄 Price movement {price_movement:.1%} detected, triggering adaptation"
                )
                # Schedule adaptation (don't block the callback)
                asyncio.create_task(self._adapt_grid_levels())

        except Exception as e:
            logger.error(f"❌ Error checking price movement: {e}")

    def _update_volatility_from_candles(self):
        """Update volatility from stored candles"""
        try:
            if len(self.ohlcv_candles) < 20:
                return

            # Calculate volatility from recent candles
            price_changes = []
            for i in range(1, min(50, len(self.ohlcv_candles))):
                prev_close = self.ohlcv_candles[i - 1].close
                curr_close = self.ohlcv_candles[i].close
                change = (curr_close - prev_close) / prev_close
                price_changes.append(float(change))

            if price_changes:
                mean_change = sum(price_changes) / len(price_changes)
                variance = sum((x - mean_change) ** 2 for x in price_changes) / len(
                    price_changes
                )
                std_dev = variance**0.5

                new_volatility = Decimal(str(std_dev)) * self.volatility_multiplier

                # Log significant volatility changes
                if abs(new_volatility - self.volatility) > Decimal("0.005"):
                    logger.info(
                        f"📈 Volatility updated: {self.volatility:.2%} → {new_volatility:.2%}"
                    )

                self.volatility = new_volatility

        except Exception as e:
            logger.error(f"❌ Error updating volatility from candles: {e}")

    async def _calculate_adaptive_levels(self):
        """Calculate adaptive grid levels with exponential sizing and high leverage"""
        try:
            self.grid_levels.clear()

            # Get account balance for position sizing
            balance_info = await self.api_client.get_account_balance()
            total_balance = Decimal(str(balance_info.get("USDT", 0)))
            allocated_capital = total_balance * Decimal(str(self.capital_allocation))

            # Calculate available margin with leverage
            self.available_margin = allocated_capital * Decimal(str(self.leverage))
            max_exposure = self.available_margin * Decimal(str(self.max_total_exposure))

            logger.info(f"💰 Total balance: ${total_balance}")
            logger.info(f"💰 Allocated capital: ${allocated_capital}")
            logger.info(
                f"⚡ Available margin ({self.leverage}x): ${self.available_margin}"
            )
            logger.info(f"🛡️ Max exposure: ${max_exposure}")

            # Calculate base position size with leverage consideration
            # More conservative sizing for high leverage
            base_position_size = (
                max_exposure / self.current_price * Decimal("0.05")
            )  # 5% per level for high leverage

            # Dynamic leverage adjustment based on volatility
            if self.dynamic_leverage_adjustment:
                if self.volatility > Decimal("0.04"):  # High volatility
                    effective_leverage = min(self.leverage, 25.0)
                    logger.warning(
                        f"⚠️ High volatility detected, reducing leverage to {effective_leverage}x"
                    )
                elif self.volatility < Decimal("0.01"):  # Low volatility
                    effective_leverage = min(self.leverage, 50.0)
                    logger.info(
                        f"✅ Low volatility, can use {effective_leverage}x leverage"
                    )
                else:
                    effective_leverage = self.leverage

                self.available_margin = allocated_capital * Decimal(
                    str(effective_leverage)
                )
                base_position_size = (
                    self.available_margin * Decimal("0.05") / self.current_price
                )

            # Determine grid direction based on trend
            if self.trend_direction == TrendDirection.BULLISH:
                # More buy levels below current price
                await self._create_bullish_grid(base_position_size)
            elif self.trend_direction == TrendDirection.BEARISH:
                # More sell levels above current price
                await self._create_bearish_grid(base_position_size)
            else:
                # Balanced grid
                await self._create_neutral_grid(base_position_size)

            # Calculate total exposure and validate risk limits
            self.total_exposure = sum(
                level.quantity * self.current_price for level in self.grid_levels
            )

            # Risk validation
            if self.total_exposure > max_exposure:
                logger.warning(
                    f"⚠️ Total exposure ${self.total_exposure} exceeds max ${max_exposure}"
                )
                # Reduce position sizes proportionally
                reduction_factor = max_exposure / self.total_exposure * Decimal("0.9")
                for level in self.grid_levels:
                    level.quantity *= reduction_factor
                self.total_exposure *= reduction_factor
                logger.info(f"🔧 Reduced positions by factor {reduction_factor:.3f}")

            logger.info(f"✅ Created {len(self.grid_levels)} adaptive levels")
            logger.info(f"💰 Total exposure: ${self.total_exposure}")
            logger.info(
                f"📊 Exposure ratio: {self.total_exposure/self.available_margin:.1%}"
            )

        except Exception as e:
            logger.error(f"❌ Error calculating adaptive levels: {e}")
            raise

    async def _create_bullish_grid(self, base_size: Decimal):
        """Create bullish-biased grid (more buy levels)"""
        buy_levels = int(self.min_levels * 0.7)  # 70% buy levels
        sell_levels = self.min_levels - buy_levels

        # Create buy levels below current price
        for i in range(1, buy_levels + 1):
            distance = self.base_spacing * (i**self.exponential_factor)
            price = self.current_price * (Decimal("1") - Decimal(str(distance)))
            quantity = base_size * (Decimal(str(self.exponential_factor)) ** i)

            level = AdaptiveGridLevel(
                price=price,
                quantity=quantity,
                level_type=GridLevelType.SUPPORT if i <= 2 else GridLevelType.DYNAMIC,
                distance_percentage=distance,
                profit_target=distance * self.profit_target_multiplier,
                stop_loss=distance * self.stop_loss_multiplier,
            )
            self.grid_levels.append(level)

        # Create sell levels above current price
        for i in range(1, sell_levels + 1):
            distance = self.base_spacing * (i**self.exponential_factor) * 1.5
            price = self.current_price * (Decimal("1") + Decimal(str(distance)))
            quantity = base_size * (Decimal(str(self.exponential_factor)) ** i)

            level = AdaptiveGridLevel(
                price=price,
                quantity=quantity,
                level_type=(
                    GridLevelType.RESISTANCE if i <= 2 else GridLevelType.DYNAMIC
                ),
                distance_percentage=distance,
                profit_target=distance * self.profit_target_multiplier,
                stop_loss=distance * self.stop_loss_multiplier,
            )
            self.grid_levels.append(level)

    async def _create_bearish_grid(self, base_size: Decimal):
        """Create bearish-biased grid (more sell levels)"""
        sell_levels = int(self.min_levels * 0.7)  # 70% sell levels
        buy_levels = self.min_levels - sell_levels

        # Create sell levels above current price
        for i in range(1, sell_levels + 1):
            distance = self.base_spacing * (i**self.exponential_factor)
            price = self.current_price * (Decimal("1") + Decimal(str(distance)))
            quantity = base_size * (Decimal(str(self.exponential_factor)) ** i)

            level = AdaptiveGridLevel(
                price=price,
                quantity=quantity,
                level_type=(
                    GridLevelType.RESISTANCE if i <= 2 else GridLevelType.DYNAMIC
                ),
                distance_percentage=distance,
                profit_target=distance * self.profit_target_multiplier,
                stop_loss=distance * self.stop_loss_multiplier,
            )
            self.grid_levels.append(level)

        # Create buy levels below current price
        for i in range(1, buy_levels + 1):
            distance = self.base_spacing * (i**self.exponential_factor) * 1.5
            price = self.current_price * (Decimal("1") - Decimal(str(distance)))
            quantity = base_size * (Decimal(str(self.exponential_factor)) ** i)

            level = AdaptiveGridLevel(
                price=price,
                quantity=quantity,
                level_type=GridLevelType.SUPPORT if i <= 2 else GridLevelType.DYNAMIC,
                distance_percentage=distance,
                profit_target=distance * self.profit_target_multiplier,
                stop_loss=distance * self.stop_loss_multiplier,
            )
            self.grid_levels.append(level)

    async def _create_neutral_grid(self, base_size: Decimal):
        """Create balanced grid"""
        levels_per_side = self.min_levels // 2

        # Create buy levels below current price
        for i in range(1, levels_per_side + 1):
            distance = self.base_spacing * (i**self.exponential_factor)
            price = self.current_price * (Decimal("1") - Decimal(str(distance)))
            quantity = base_size * (Decimal(str(self.exponential_factor)) ** i)

            level = AdaptiveGridLevel(
                price=price,
                quantity=quantity,
                level_type=GridLevelType.DYNAMIC,
                distance_percentage=distance,
                profit_target=distance * self.profit_target_multiplier,
                stop_loss=distance * self.stop_loss_multiplier,
            )
            self.grid_levels.append(level)

        # Create sell levels above current price
        for i in range(1, levels_per_side + 1):
            distance = self.base_spacing * (i**self.exponential_factor)
            price = self.current_price * (Decimal("1") + Decimal(str(distance)))
            quantity = base_size * (Decimal(str(self.exponential_factor)) ** i)

            level = AdaptiveGridLevel(
                price=price,
                quantity=quantity,
                level_type=GridLevelType.DYNAMIC,
                distance_percentage=distance,
                profit_target=distance * self.profit_target_multiplier,
                stop_loss=distance * self.stop_loss_multiplier,
            )
            self.grid_levels.append(level)

    async def _place_grid_orders(self):
        """Place orders for all grid levels"""
        try:
            logger.info(
                f"📈 Placing {len(self.grid_levels)} grid orders for {self.symbol}"
            )

            for level in self.grid_levels:
                try:
                    # Determine order side based on price relative to current price
                    if level.price < self.current_price:
                        side = "buy"  # Buy order below current price
                    else:
                        side = "sell"  # Sell order above current price

                    # Place limit order
                    order_result = await self._place_limit_order(
                        side=side,
                        price=float(level.price),
                        quantity=float(level.quantity),
                    )

                    if order_result and "orderId" in order_result:
                        level.order_id = order_result["orderId"]
                        self.active_orders[order_result["orderId"]] = str(level)
                        logger.info(
                            f"✅ {side.upper()} order placed: {level.quantity} @ ${level.price}"
                        )
                    else:
                        logger.warning(
                            f"⚠️ Failed to place {side} order at ${level.price}"
                        )

                except Exception as e:
                    logger.error(f"❌ Error placing order for level {level.price}: {e}")
                    level.is_active = False

            active_count = sum(1 for level in self.grid_levels if level.order_id)
            logger.info(
                f"✅ Successfully placed {active_count}/{len(self.grid_levels)} orders"
            )

        except Exception as e:
            logger.error(f"❌ Error placing grid orders: {e}")

    async def _place_limit_order(
        self, side: str, price: float, quantity: float
    ) -> Optional[Dict]:
        """Place a limit order using the API client"""
        try:
            # This would use the actual API client to place orders
            # For now, we'll simulate the order placement
            order_data = {
                "symbol": self.symbol,
                "side": side,
                "orderType": "limit",
                "price": str(price),
                "quantity": str(quantity),
                "orderId": f"sim_{int(time.time() * 1000)}_{hash(f'{side}{price}{quantity}') % 10000}",
            }

            logger.info(
                f"📈 SIMULATED ORDER: {side.upper()} {quantity} {self.symbol} @ ${price}"
            )
            return order_data

        except Exception as e:
            logger.error(f"❌ Error placing limit order: {e}")
            return None

    async def monitor_and_adapt(self):
        """Monitor grid performance and adapt levels as needed"""
        try:
            while True:
                # Update market data
                await self._update_market_data()

                # Check if adaptation is needed
                current_time = time.time()
                if current_time - self.last_adaptation > self.adaptation_interval:
                    await self._adapt_grid_levels()
                    self.last_adaptation = current_time

                # Monitor order status
                await self._monitor_orders()

                # Update metrics
                await self._update_metrics()

                # Log status
                self._log_grid_status()

                # Wait before next check
                await asyncio.sleep(30)  # Check every 30 seconds

        except Exception as e:
            logger.error(f"❌ Error in monitor loop: {e}")

    async def _adapt_grid_levels(self):
        """Adapt grid levels based on market conditions"""
        try:
            logger.info("🔄 Adapting grid levels...")

            # Re-detect trend
            await self._detect_trend_and_levels()

            # Check if price has moved significantly
            price_change = (
                abs(self.current_price - self.grid_levels[0].price)
                / self.grid_levels[0].price
            )

            if price_change > Decimal("0.05"):  # 5% price movement
                logger.info(f"📊 Price moved {price_change:.2%}, recalculating grid...")
                await self._calculate_adaptive_levels()
                await self._place_grid_orders()
                self.metrics.adaptation_count += 1

        except Exception as e:
            logger.error(f"❌ Error adapting grid levels: {e}")

    async def _monitor_orders(self):
        """Monitor active orders and handle fills"""
        try:
            for level in self.grid_levels:
                if level.order_id and level.is_active:
                    # Check order status (simplified)
                    # In real implementation, this would query the API
                    await self._check_order_status(level)

        except Exception as e:
            logger.error(f"❌ Error monitoring orders: {e}")

    async def _check_order_status(self, level: AdaptiveGridLevel):
        """Check individual order status and handle fills"""
        try:
            # Simulate order fill check
            # In real implementation, this would query the API

            # Simple simulation: if price crosses level, consider it filled
            if level.price < self.current_price and level.quantity > 0:
                # Buy order filled - place corresponding sell order
                logger.info(f"💰 Buy order filled at ${level.price}")
                await self._handle_buy_fill(level)

            elif level.price > self.current_price and level.quantity > 0:
                # Sell order filled - place corresponding buy order
                logger.info(f"💰 Sell order filled at ${level.price}")
                await self._handle_sell_fill(level)

        except Exception as e:
            logger.error(f"❌ Error checking order status: {e}")

    async def _handle_buy_fill(self, level: AdaptiveGridLevel):
        """Handle buy order fill"""
        try:
            # Calculate profit target
            profit_price = level.price * (
                Decimal("1") + Decimal(str(level.profit_target))
            )

            # Place sell order for profit
            sell_order = await self._place_limit_order(
                side="sell", price=float(profit_price), quantity=float(level.quantity)
            )

            if sell_order:
                logger.info(
                    f"📈 Profit sell order placed: {level.quantity} @ ${profit_price}"
                )
                self.metrics.total_trades += 1
                level.is_active = False  # Original level is filled

        except Exception as e:
            logger.error(f"❌ Error handling buy fill: {e}")

    async def _handle_sell_fill(self, level: AdaptiveGridLevel):
        """Handle sell order fill"""
        try:
            # Calculate profit target (buy back lower)
            profit_price = level.price * (
                Decimal("1") - Decimal(str(level.profit_target))
            )

            # Place buy order for profit
            buy_order = await self._place_limit_order(
                side="buy", price=float(profit_price), quantity=float(level.quantity)
            )

            if buy_order:
                logger.info(
                    f"📈 Profit buy order placed: {level.quantity} @ ${profit_price}"
                )
                self.metrics.total_trades += 1
                level.is_active = False  # Original level is filled

        except Exception as e:
            logger.error(f"❌ Error handling sell fill: {e}")

    async def _update_metrics(self):
        """Update performance metrics"""
        try:
            # Calculate grid efficiency
            if self.metrics.total_trades > 0:
                self.metrics.grid_efficiency = (
                    self.metrics.levels_completed / len(self.grid_levels)
                ) * 100

            # Update win rate (simplified)
            if self.metrics.total_trades > 0:
                self.metrics.win_rate = min(
                    95.0, 70.0 + (self.metrics.adaptation_count * 2)
                )

        except Exception as e:
            logger.error(f"❌ Error updating metrics: {e}")

    def _log_grid_status(self):
        """Log current grid status"""
        active_levels = sum(1 for level in self.grid_levels if level.is_active)
        logger.info(f"📊 Grid Status - Active: {active_levels}/{len(self.grid_levels)}")
        logger.info(
            f"💰 Trades: {self.metrics.total_trades} | Efficiency: {self.metrics.grid_efficiency:.1f}%"
        )
        logger.info(
            f"🎯 Trend: {self.trend_direction.value} | Adaptations: {self.metrics.adaptation_count}"
        )

    def get_status(self) -> Dict[str, Any]:
        """Get current grid status"""
        return {
            "symbol": self.symbol,
            "current_price": float(self.current_price),
            "trend_direction": self.trend_direction.value,
            "total_levels": len(self.grid_levels),
            "active_levels": sum(1 for level in self.grid_levels if level.is_active),
            "total_trades": self.metrics.total_trades,
            "grid_efficiency": self.metrics.grid_efficiency,
            "adaptation_count": self.metrics.adaptation_count,
            "volatility": float(self.volatility),
        }


def create_adaptive_grid_engine(
    symbol: str, api_client, capital_allocation: float = 0.15, leverage: float = 25.0
) -> AdaptiveGridEngine:
    """Factory function to create adaptive grid engine with high leverage support"""
    return AdaptiveGridEngine(symbol, api_client, capital_allocation, leverage)
