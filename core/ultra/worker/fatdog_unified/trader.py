#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                 UNIFIED TRADING ORCHESTRATOR
      Main Trading Controller Combining Both Platforms
═══════════════════════════════════════════════════════════════════════════════

This module provides the main trading orchestrator that combines the best
features from both FATDOG and ultra_simple_trader platforms in a clean,
maintainable architecture.
"""

import asyncio
import logging
import time
from enum import Enum
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

from .models import Signal, Position, RegimeDetector, OrderBook
from .analysis import OrderbookAnalyzer, InstitutionalSignalAnalyzer
from .execution import BitgetExecutor
from .scanner import FuturesScanner, ScannerConfig
from .websocket import WebSocketManager, WebSocketConfig
from ...risk.position_sizer import PositionSizer

logger = logging.getLogger(__name__)


class TradingMode(Enum):
    """Trading mode enumeration."""

    SINGLE_COIN = "single_coin"
    MULTI_COIN_GRID = "multi_coin_grid"


@dataclass
class TradingConfig:
    """Unified trading configuration."""

    # Core settings
    mode: TradingMode = TradingMode.SINGLE_COIN
    symbol: str = "BTCUSDT_UMCBL"

    # Account settings
    api_key: str = ""
    secret_key: str = ""
    passphrase: str = ""
    leverage: int = 20

    # Position sizing
    position_size_pct: float = 25.0
    base_position_pct: float = 5.0
    max_position_pct: float = 15.0
    risk_per_trade: float = 0.02

    # TP/SL settings
    take_profit_pct: float = 2.0
    stop_loss_pct: float = 0.8
    auto_attach_tpsl: bool = True

    # Scanner settings (for multi-coin mode)
    max_symbols: int = 10
    min_leverage: int = 10
    min_volume_24h: float = 1000000

    # WebSocket settings
    use_websocket: bool = True

    # Analysis settings
    entry_threshold: float = 70.0
    imbalance_threshold: float = 0.12


class UnifiedTrader:
    """
    Unified trading orchestrator combining both platforms.

    Delegates to specialized modules for clean separation of concerns.
    """

    def __init__(self, config: TradingConfig):
        self.config = config
        self.running = False

        # Core components
        self.executor = None
        self.scanner = None
        self.ws_manager = None
        self.orderbook_analyzer = None
        self.institutional_analyzer = None
        self.regime_detector = None
        self.position_sizer = None

        # State tracking
        self.positions: Dict[str, Position] = {}
        self.current_symbol = config.symbol
        self.last_scan_time = 0
        self.last_analysis_time = 0

        # Performance metrics
        self.trade_count = 0
        self.successful_trades = 0
        self.total_pnl = 0.0

        # Efficiency caches (avoid hammering REST endpoints)
        self._balance_cache_value = None
        self._balance_cache_time = 0.0
        self._balance_cache_ttl = 30.0

        self._positions_cache_time = 0.0
        self._positions_cache_ttl = 5.0

        self._orderbook_rest_cache: Dict[str, Dict[str, Any]] = {}
        self._orderbook_rest_cache_time: Dict[str, float] = {}
        self._orderbook_rest_cache_ttl = 2.0
        self._orderbook_rest_disabled_until: Dict[str, float] = {}
        self._orderbook_rest_backoff_seconds = 60.0

    async def start(self) -> None:
        """Start the trading orchestrator."""
        try:
            logger.info("Starting unified trading system...")

            # Initialize components
            await self._initialize_components()

            # Start main loop
            self.running = True
            await self._main_loop()

        except Exception as e:
            logger.error(f"Failed to start trading: {e}")
            raise
        finally:
            await self.stop()

    async def stop(self) -> None:
        """Stop the trading orchestrator."""
        logger.info("Stopping unified trading system...")
        self.running = False

        # Close all positions
        if self.positions:
            logger.info(f"Closing {len(self.positions)} open positions...")
            close_tasks = [
                self.executor.close_position(key) for key in self.positions.keys()
            ]
            await asyncio.gather(*close_tasks, return_exceptions=True)

        # Close components
        if self.ws_manager:
            await self.ws_manager.disconnect()
        if self.executor:
            await self.executor.__aexit__(None, None, None)
        if self.scanner:
            await self.scanner.__aexit__(None, None, None)

        logger.info("Trading system stopped")

    async def _initialize_components(self) -> None:
        """Initialize all trading components."""
        # Convert config to dict for components
        config_dict = {
            "api_key": self.config.api_key,
            "secret": self.config.secret_key,
            "password": self.config.passphrase,
            "leverage": self.config.leverage,
            "symbol": self.config.symbol,
            "position_size_pct": self.config.position_size_pct,
            "base_position_pct": self.config.base_position_pct,
            "max_position_pct": self.config.max_position_pct,
            "risk_per_trade": self.config.risk_per_trade,
            "take_profit_pct": self.config.take_profit_pct,
            "stop_loss_pct": self.config.stop_loss_pct,
            "auto_attach_tpsl": self.config.auto_attach_tpsl,
            "entry_threshold": self.config.entry_threshold,
            "imbalance_threshold": self.config.imbalance_threshold,
            "use_websocket": self.config.use_websocket,
        }

        # Initialize executor
        self.executor = BitgetExecutor(config_dict)
        await self.executor.__aenter__()

        # Initialize position sizer
        self.position_sizer = PositionSizer(config_dict)

        # Initialize regime detector
        self.regime_detector = RegimeDetector()

        # Initialize orderbook analyzer
        self.orderbook_analyzer = OrderbookAnalyzer(config_dict)

        # Initialize institutional analyzer
        self.institutional_analyzer = InstitutionalSignalAnalyzer(self.executor)

        # Initialize scanner for multi-coin mode
        if self.config.mode == TradingMode.MULTI_COIN_GRID:
            scanner_config = ScannerConfig(
                max_symbols=self.config.max_symbols,
                min_leverage=self.config.min_leverage,
                min_volume_24h=self.config.min_volume_24h,
            )
            self.scanner = FuturesScanner(scanner_config)
            await self.scanner.__aenter__()

        # Initialize WebSocket
        if self.config.use_websocket:
            ws_config = WebSocketConfig()
            self.ws_manager = WebSocketManager(ws_config)
            self.ws_manager.running = True

            if await self.ws_manager.connect():
                # Add handlers
                self.ws_manager.add_handler("orderbook", self._on_orderbook_update)
                self.ws_manager.add_handler("ticker", self._on_ticker_update)

                # Subscribe to initial symbol
                await self.ws_manager.subscribe("orderbook", [self.config.symbol])
                await self.ws_manager.subscribe("ticker", [self.config.symbol])

        logger.info("All components initialized successfully")

    async def _main_loop(self) -> None:
        """Main trading loop."""
        logger.info(f"Starting main loop in {self.config.mode.value} mode")

        while self.running:
            try:
                if self.config.mode == TradingMode.SINGLE_COIN:
                    await self._single_coin_loop()
                else:
                    await self._multi_coin_loop()

                # Update positions
                await self._update_positions()

                # Small delay
                await asyncio.sleep(1)

            except Exception as e:
                logger.error(f"Main loop error: {e}")
                await asyncio.sleep(5)

    async def _single_coin_loop(self) -> None:
        """Single coin trading loop."""
        # Get orderbook
        orderbook = await self._get_orderbook()
        if not orderbook:
            # Avoid busy-looping when WS cache hasn't populated yet
            await asyncio.sleep(0.25)
            return

        # Analyze for signal
        metrics = self.orderbook_analyzer.analyze_orderbook(
            self.config.symbol, orderbook
        )

        # Check if we should trade
        if metrics.composite_score > self.config.entry_threshold:
            # Get institutional confirmation
            inst_signals = await self.institutional_analyzer.get_institutional_signals(
                self.config.symbol
            )

            # Create signal
            signal = await self._create_signal(metrics, inst_signals)

            if signal and self._should_enter_position(signal):
                # Execute signal
                success = await self.executor.execute_signal(signal)
                if success:
                    self.trade_count += 1
                    logger.info(f"Trade executed: {signal.symbol} {signal.side}")

    async def _multi_coin_loop(self) -> None:
        """Multi-coin grid trading loop."""
        # Scan for opportunities
        top_symbols = await self.scanner.scan_symbols()

        if not top_symbols:
            return

        # Process each symbol
        for symbol_data in top_symbols[: self.config.max_symbols]:
            if not self.running:
                break

            self.current_symbol = symbol_data.symbol

            # Get orderbook
            orderbook = await self._get_orderbook(symbol_data.symbol)
            if not orderbook:
                await asyncio.sleep(0.05)
                continue

            # Analyze
            metrics = self.orderbook_analyzer.analyze_orderbook(
                symbol_data.symbol, orderbook
            )

            # Check entry criteria
            if metrics.composite_score > self.config.entry_threshold:
                # Create signal with position sizing
                signal = await self._create_multi_coin_signal(metrics, symbol_data)

                if signal and self._should_enter_position(signal):
                    # Execute
                    success = await self.executor.execute_signal(signal)
                    if success:
                        self.trade_count += 1

    async def _get_orderbook(
        self, symbol: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Get orderbook for a symbol."""
        symbol = symbol or self.config.symbol

        # WS instId expects BTCUSDT (no suffix), but REST generally expects futures symbol with suffix.
        ws_symbol = (
            symbol.replace("_UMCBL", "").replace("_CMCBL", "").replace("_DMCBL", "")
        )
        rest_symbol = symbol if symbol.endswith("_UMCBL") else f"{ws_symbol}_UMCBL"

        # Try WebSocket cache first
        if self.ws_manager:
            cached = self.ws_manager.get_orderbook(ws_symbol)
            if cached:
                # Convert to dict format
                return {
                    # Keep numeric types to avoid repeated float casting in analyzer
                    "bids": [[p, s] for p, s in cached.bids],
                    "asks": [[p, s] for p, s in cached.asks],
                }

        # If WS is enabled, do not hammer REST fallback. Wait for cache.
        if self.ws_manager and getattr(self.ws_manager, "connected", False):
            return None

        # Fallback to REST API
        try:
            now = time.time()

            # If REST is in backoff for this symbol, skip to avoid spamming
            disabled_until = self._orderbook_rest_disabled_until.get(rest_symbol, 0.0)
            if now < disabled_until:
                return None

            # Cache hot path
            cached = self._orderbook_rest_cache.get(rest_symbol)
            cached_ts = self._orderbook_rest_cache_time.get(rest_symbol, 0.0)
            if cached and (now - cached_ts) < self._orderbook_rest_cache_ttl:
                return cached

            # Use executor's session to fetch orderbook
            if not self.executor or not self.executor.session:
                logger.error("Executor not initialized for REST API fallback")
                return None

            url = f"{self.executor.BASE_URL}/api/v2/mix/market/books"
            params = {"symbol": rest_symbol, "limit": "20"}

            async with self.executor.session.get(url, params=params) as response:
                result = await response.json()

                if result.get("code") == "0" and result.get("data"):
                    book_data = result["data"]
                    ob = {
                        "bids": book_data.get("bids", []),
                        "asks": book_data.get("asks", []),
                    }
                    self._orderbook_rest_cache[rest_symbol] = ob
                    self._orderbook_rest_cache_time[rest_symbol] = now
                    return ob
                else:
                    # Enter backoff to avoid repeated errors/log spam
                    self._orderbook_rest_disabled_until[rest_symbol] = (
                        now + self._orderbook_rest_backoff_seconds
                    )
                    logger.error(f"Orderbook API error: {result.get('msg')}")
                    return None

        except Exception as e:
            logger.error(f"Failed to get orderbook: {e}")
            return None

    async def _create_signal(
        self, metrics, inst_signals: Optional[Dict]
    ) -> Optional[Signal]:
        """Create trading signal from analysis."""
        try:
            # Determine side
            side = "BUY" if metrics.signal == "LONG" else "SELL"

            # Get price from orderbook
            price = 0.0
            if hasattr(metrics, "mid_price") and metrics.mid_price > 0:
                price = metrics.mid_price
            else:
                # Fallback to current market price
                price = 50000.0  # Will be updated by executor

            # Get real account balance (cached)
            now = time.time()
            if (
                self._balance_cache_value is None
                or (now - self._balance_cache_time) > self._balance_cache_ttl
            ):
                if self.executor:
                    self._balance_cache_value = (
                        await self.executor.get_account_balance()
                    )
                    self._balance_cache_time = now

            balance = self._balance_cache_value
            if not isinstance(balance, (int, float)):
                # Some clients return a dict of assets; prefer USDT-like value
                balance = (
                    float(balance.get("USDT", 0.0))
                    if isinstance(balance, dict)
                    else 0.0
                )

            if balance <= 0:
                logger.warning(f"Insufficient balance: {balance}")
                return None
            quantity = self.position_sizer.calculate_position_size(
                balance=balance,
                price=price,
                leverage=self.config.leverage,
                stop_loss_pct=self.config.stop_loss_pct / 100,
                confidence=metrics.confidence,
            )

            # Create signal
            signal = Signal(
                symbol=self.config.symbol,
                side=side,
                strength=metrics.composite_score,
                price=price,
                quantity=quantity,
                reason=f"Composite score: {metrics.composite_score:.2f}",
                imbalance_score=metrics.imbalance_score,
                wall_score=metrics.wall_score,
                spread_toxicity=metrics.spread_toxicity,
                depth_gradient=metrics.depth_gradient,
                vacuum_risk=metrics.vacuum_risk,
                composite_score=metrics.composite_score,
                confidence=metrics.confidence,
            )

            return signal

        except Exception as e:
            logger.error(f"Failed to create signal: {e}")
            return None

    async def _create_multi_coin_signal(self, metrics, symbol_data) -> Optional[Signal]:
        """Create signal for multi-coin mode."""
        # Similar to _create_signal but with multi-coin position sizing
        return await self._create_signal(metrics, None)

    def _should_enter_position(self, signal: Signal) -> bool:
        """Check if we should enter a position."""
        # Check if we already have a position
        for pos in self.positions.values():
            if pos.symbol == signal.symbol:
                return False

        # Check regime
        if self.regime_detector:
            multipliers = self.regime_detector.get_regime_multipliers()
            if (
                signal.strength
                < self.config.entry_threshold * multipliers["entry_threshold"]
            ):
                return False

        return True

    async def _update_positions(self) -> None:
        """Update position tracking."""
        try:
            now = time.time()
            if (now - self._positions_cache_time) < self._positions_cache_ttl:
                return

            await self.executor.update_positions()
            self._positions_cache_time = now
            self.positions = self.executor.positions.copy()

            # Update regime detector
            if self.positions and self.regime_detector:
                # Would use real price data
                self.regime_detector.update(50000, 0.1, 0.001)

        except Exception as e:
            logger.error(f"Position update error: {e}")

    async def _on_orderbook_update(self, data: Dict[str, Any]) -> None:
        """Handle orderbook updates from WebSocket."""
        # Cache is handled by WebSocketManager
        pass

    async def _on_ticker_update(self, data: Dict[str, Any]) -> None:
        """Handle ticker updates from WebSocket."""
        # Update scanner if in multi-coin mode
        if self.scanner:
            await self.scanner._on_ticker_update(data)

    def get_status(self) -> Dict[str, Any]:
        """Get current trading status."""
        return {
            "running": self.running,
            "mode": self.config.mode.value,
            "current_symbol": self.current_symbol,
            "open_positions": len(self.positions),
            "trade_count": self.trade_count,
            "successful_trades": self.successful_trades,
            "total_pnl": self.total_pnl,
            "last_scan_time": self.last_scan_time,
            "websocket_connected": (
                self.ws_manager.connected if self.ws_manager else False
            ),
        }


# Export main classes
__all__ = ["UnifiedTrader", "TradingConfig", "TradingMode"]
