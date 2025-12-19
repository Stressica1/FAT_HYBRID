#!/usr/bin/env python3
"""
FATDOG V2 ADVANCED FUTURES SCANNER
==================================
Complete futures market scanner with leverage sorting,
real-time WebSocket integration, and comprehensive filtering.

Features:
- Scans ALL 150 USDT-FUTURES symbols
- Sorts by leverage, volume, price change, funding rates
- Real-time WebSocket data integration
- Advanced filtering and scoring
- Live dashboard with results
"""

import asyncio
import logging
import json
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, asdict, field
from decimal import Decimal
from enum import Enum
import aiohttp
from pathlib import Path

# Import FATDOG V2 components
from src.ultra.data.futures_data_structures import (
    FuturesTickerData,
    FuturesOHLCVData,
    FuturesPositionData,
    FuturesFundingRateData,
    FuturesDataProcessor,
    validate_futures_symbol,
    normalize_symbol,
)

from src.ultra.worker.bitget_websocket_v2 import BitgetPublicWebSocket
from src.ultra.monitoring.futures_dashboard import get_dashboard, update_dashboard_data

# Import weights system
from src.ultra.weights.bulletproof_weights_system import (
    WeightCalculator,
    WeightOptimizer,
    WeightConfig,
    WeightMetrics,
    get_weight_calculator,
    get_weight_optimizer,
)

# Import trading pairs
from trading_pairs_150 import ALL_TRADING_PAIRS

logger = logging.getLogger(__name__)


class SortCriteria(Enum):
    """Sorting criteria for scanner results"""

    LEVERAGE = "leverage"
    VOLUME = "volume"
    PRICE_CHANGE = "price_change"
    FUNDING_RATE = "funding_rate"
    VOLATILITY = "volatility"
    LIQUIDITY = "liquidity"
    SCORE = "score"


class FilterCriteria(Enum):
    """Filter criteria for scanner"""

    MIN_LEVERAGE = "min_leverage"
    MAX_LEVERAGE = "max_leverage"
    MIN_VOLUME = "min_volume"
    MIN_PRICE_CHANGE = "min_price_change"
    MAX_FUNDING_RATE = "max_funding_rate"
    ACTIVE_ONLY = "active_only"


@dataclass
class ScannerConfig:
    """Scanner configuration optimized for 50x+ leverage coverage"""

    scan_interval: int = 5  # Reduced from 15 for faster scanning
    max_results: int = 150  # maximum results to return (all symbols)
    default_sort: SortCriteria = SortCriteria.LEVERAGE  # Sort by leverage first
    enable_real_time: bool = True
    websocket_reconnect_attempts: int = 3
    batch_size: int = 150  # Increased to scan all symbols at once

    # Optimized filters for 50x+ leverage
    min_leverage: Decimal = Decimal("50")  # 50x minimum leverage
    max_leverage: Decimal = Decimal("100")  # Up to 100x leverage
    min_volume_24h: Decimal = Decimal("500000")  # $500K minimum (lower for more coins)
    min_price_change: Decimal = Decimal("0.005")  # 0.5% minimum (more sensitive)
    max_funding_rate: Decimal = Decimal("0.02")  # 2% max funding rate


@dataclass
class LeverageInfo:
    """Leverage information for a symbol"""

    symbol: str
    max_leverage: Decimal
    current_leverage: Decimal
    margin_mode: str
    position_side: str
    maintenance_margin_rate: Decimal
    initial_margin_rate: Decimal


@dataclass
class ScannerResult:
    """Complete scanner result for a symbol"""

    symbol: str
    ticker: FuturesTickerData
    leverage_info: Optional[LeverageInfo] = None
    ohlcv_1h: Optional[FuturesOHLCVData] = None
    ohlcv_4h: Optional[FuturesOHLCVData] = None
    ohlcv_1d: Optional[FuturesOHLCVData] = None
    funding_rate: Optional[FuturesFundingRateData] = None

    # Calculated metrics
    volatility_1h: Decimal = Decimal("0")
    volatility_24h: Decimal = Decimal("0")
    liquidity_score: Decimal = Decimal("0")
    momentum_score: Decimal = Decimal("0")
    overall_score: Decimal = Decimal("0")

    # Timestamps
    last_updated: datetime = field(default_factory=datetime.utcnow)
    scan_timestamp: datetime = field(default_factory=datetime.utcnow)

    def calculate_metrics(self):
        """Calculate derived metrics using bulletproof weights system"""
        try:
            # Use bulletproof weights calculator if available
            if hasattr(self, "_weight_calculator") and self._weight_calculator:
                # Prepare leverage info for weights calculation
                leverage_dict = {}
                if self.leverage_info:
                    leverage_dict = {
                        "max_leverage": self.leverage_info.max_leverage,
                        "current_leverage": self.leverage_info.current_leverage,
                    }

                # Prepare OHLCV data
                ohlcv_data = []
                if self.ohlcv_1d:
                    ohlcv_data.append(self.ohlcv_1d)
                if self.ohlcv_4h:
                    ohlcv_data.append(self.ohlcv_4h)
                if self.ohlcv_1h:
                    ohlcv_data.append(self.ohlcv_1h)

                # Calculate weights using bulletproof system
                weight_metrics = self._weight_calculator.calculate_complete_weights(
                    symbol=self.symbol,
                    ticker_data=self.ticker,
                    leverage_info=leverage_dict,
                    ohlcv_data=ohlcv_data,
                    funding_rate_data=self.funding_rate,
                )

                # Update metrics with weights results
                self.volatility_24h = weight_metrics.volatility_score * 100
                self.liquidity_score = weight_metrics.liquidity_score
                self.momentum_score = weight_metrics.momentum_score
                self.overall_score = weight_metrics.risk_adjusted_score * 100

                # Store weight metrics for reference
                self._weight_metrics = weight_metrics
            else:
                # Fallback to simple calculation (original method)
                self._calculate_simple_metrics()

        except Exception as e:
            logger.error(f"Error calculating metrics for {self.symbol}: {e}")
            self._calculate_simple_metrics()

    def _calculate_simple_metrics(self):
        """Simple metrics calculation as fallback"""
        # Calculate volatility
        if self.ohlcv_1h:
            high_low_range = self.ohlcv_1h.high_price - self.ohlcv_1h.low_price
            self.volatility_1h = (high_low_range / self.ohlcv_1h.close_price) * 100

        if self.ohlcv_1d:
            high_low_range = self.ohlcv_1d.high_price - self.ohlcv_1d.low_price
            self.volatility_24h = (high_low_range / self.ohlcv_1d.close_price) * 100

        # Calculate liquidity score (bid-ask spread and volume)
        if self.ticker.bid_price and self.ticker.ask_price:
            spread = self.ticker.ask_price - self.ticker.bid_price
            spread_percentage = (spread / self.ticker.last_price) * 100
            volume_score = min(
                self.ticker.volume_24h_usdt / Decimal("10000000"), Decimal("1")
            )  # Max at $10M
            self.liquidity_score = (Decimal("100") - spread_percentage) * volume_score

        # Calculate momentum score (price change + volume)
        price_change_score = min(
            abs(self.ticker.change_pct_24h) / Decimal("5"), Decimal("1")
        )  # Max at 5%
        volume_change_score = min(
            self.ticker.volume_24h / Decimal("5000000"), Decimal("1")
        )  # Max at $5M
        self.momentum_score = (price_change_score + volume_change_score) / 2

        # Calculate overall score
        leverage_weight = Decimal("0.3")
        volume_weight = Decimal("0.25")
        volatility_weight = Decimal("0.2")
        liquidity_weight = Decimal("0.15")
        momentum_weight = Decimal("0.1")

        leverage_score = Decimal("0")
        if self.leverage_info:
            leverage_score = (self.leverage_info.max_leverage / Decimal("75")) * 100

        volume_score = min(
            self.ticker.volume_24h_usdt / Decimal("10000000"), Decimal("100")
        )
        volatility_score = min(
            self.volatility_24h / Decimal("10"), Decimal("100")
        )  # Max at 10%

        self.overall_score = (
            leverage_score * leverage_weight
            + volume_score * volume_weight
            + volatility_score * volatility_weight
            + self.liquidity_score * liquidity_weight
            + self.momentum_score * momentum_weight
        )


class FuturesScanner:
    """Advanced futures market scanner with bulletproof weights system"""

    def __init__(
        self,
        config: ScannerConfig = None,
        api_client=None,
        weight_config: WeightConfig = None,
    ):
        self.config = config or ScannerConfig()
        self.api_client = api_client
        self.weight_config = weight_config or WeightConfig()
        self.logger = logging.getLogger(__name__)

        # Initialize weight calculator
        self._weight_calculator = WeightCalculator()

        # Scanner state
        self.scanning = False
        self.last_scan_time = None
        self.scan_results = []

    async def process_ticker_data(self, ticker_data: Dict[str, Any]) -> Dict[str, Any]:
        """Process ticker data for benchmark testing"""
        try:
            # Simulate ticker processing
            symbol = ticker_data.get("symbol", "UNKNOWN")
            price = ticker_data.get("price", 50000.0)
            volume = ticker_data.get("volume", 1000000.0)
            change = ticker_data.get("change", 0.02)

            # Create mock ticker object
            class MockTicker:
                def __init__(self, symbol, price, volume, change):
                    self.symbol = symbol
                    self.last_price = price
                    self.volume_24h = volume
                    self.volume_24h_usdt = volume * price
                    self.change_pct_24h = change

            ticker = MockTicker(symbol, price, volume, change)

            # Calculate metrics
            scanner_symbol = ScannerSymbol(
                symbol=symbol,
                ticker=ticker,
                leverage_info={"max_leverage": 75},
                config=self.config,
            )

            scanner_symbol.calculate_metrics()

            return {
                "symbol": symbol,
                "price": price,
                "volume": volume,
                "change": change,
                "score": scanner_symbol.overall_score,
                "processed": True,
            }

        except Exception as e:
            self.logger.error(f"Error processing ticker data: {e}")
            return {
                "symbol": ticker_data.get("symbol", "UNKNOWN"),
                "error": str(e),
                "processed": False,
            }
        self.websocket_client: Optional[BitgetPublicWebSocket] = None

        # Initialize weights system
        self.weight_calculator = get_weight_calculator(weight_config)
        self.weight_optimizer = get_weight_optimizer()

        # Data storage
        self.results: Dict[str, ScannerResult] = {}
        self.weight_metrics: Dict[str, WeightMetrics] = {}
        self.leverage_info: Dict[str, LeverageInfo] = {}
        self.scan_history: List[Dict] = []

        # Scanner state
        self.is_scanning = False
        self.last_scan_time: Optional[datetime] = None
        self.scan_count = 0

        # Background tasks
        self._scan_task: Optional[asyncio.Task] = None
        self._websocket_task: Optional[asyncio.Task] = None

    async def start_scanner(self):
        """Start the scanner with real-time updates"""
        if self.is_scanning:
            logger.warning("Scanner already running")
            return

        self.is_scanning = True
        logger.info("Starting FATDOG V2 Futures Scanner")

        # Initialize WebSocket if real-time enabled
        if self.config.enable_real_time:
            await self._initialize_websocket()

        # Start background scanning
        self._scan_task = asyncio.create_task(self._scanning_loop())

        # Perform initial scan
        await self.scan_all_symbols()

        logger.info(f"Scanner started - monitoring {len(ALL_TRADING_PAIRS)} symbols")

    async def stop_scanner(self):
        """Stop the scanner"""
        self.is_scanning = False

        if self._scan_task:
            self._scan_task.cancel()
            try:
                await self._scan_task
            except asyncio.CancelledError:
                pass

        if self._websocket_task:
            self._websocket_task.cancel()
            try:
                await self._websocket_task
            except asyncio.CancelledError:
                pass

        if self.websocket_client:
            await self.websocket_client.disconnect()

        logger.info("FATDOG V2 Futures Scanner stopped")

    async def _initialize_websocket(self):
        """Initialize WebSocket for real-time data with optimized batching"""
        try:
            self.websocket_client = BitgetPublicWebSocket()

            # Subscribe to ticker data for all symbols in 2 batches
            await self.websocket_client.connect()

            # Subscribe in 2 batches of 75 symbols each for full coverage
            batch_size = 150  # Increased to scan all symbols at once
            for i in range(0, len(ALL_TRADING_PAIRS), batch_size):
                batch = ALL_TRADING_PAIRS[i : i + batch_size]
                print(
                    f"🔄 Subscribing to batch {i//batch_size + 1}: {len(batch)} symbols"
                )

                for symbol in batch:
                    await self.websocket_client.subscribe("ticker", symbol)
                    await asyncio.sleep(0.01)  # Faster rate limiting for speed

                await asyncio.sleep(0.0)  # Removed batch delay for maximum speed

            # Start WebSocket message handler
            self._websocket_task = asyncio.create_task(self._websocket_handler())

            logger.info(
                f"WebSocket initialized - subscribed to {len(ALL_TRADING_PAIRS)} tickers in 2 batches"
            )

        except Exception as e:
            logger.error(f"Failed to initialize WebSocket: {e}")
            self.config.enable_real_time = False

    async def _websocket_handler(self):
        """Handle WebSocket messages for real-time updates"""
        try:
            async for message in self.websocket_client.message_stream():
                if message and "data" in message:
                    await self._process_websocket_message(message)
        except Exception as e:
            logger.error(f"WebSocket handler error: {e}")

    async def _process_websocket_message(self, message: Dict):
        """Process incoming WebSocket message"""
        try:
            arg = message.get("arg", {})
            channel = arg.get("channel", "")
            symbol = arg.get("instId", "")

            if channel == "ticker" and symbol in self.results:
                # Update ticker data
                ticker_data = FuturesDataProcessor.process_ticker_message(message)
                self.results[symbol].ticker = ticker_data
                self.results[symbol].last_updated = datetime.utcnow()
                self.results[symbol].calculate_metrics()

                # Update dashboard
                await update_dashboard_data("ticker", ticker_data)

        except Exception as e:
            logger.error(f"Error processing WebSocket message: {e}")

    async def _scanning_loop(self):
        """Main scanning loop"""
        while self.is_scanning:
            try:
                await self.scan_all_symbols()
                await asyncio.sleep(self.config.scan_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Scanning loop error: {e}")
                await asyncio.sleep(60)  # Wait longer on error

    async def scan_all_symbols(self) -> List[ScannerResult]:
        """Scan all symbols in 2 batches optimized for 50x+ leverage"""
        logger.info("Starting comprehensive scan of all symbols in 2 batches...")
        start_time = time.time()

        # Clear previous results
        self.results.clear()

        # Get leverage information first
        await self._fetch_leverage_info()

        # Scan symbols in 2 batches of 75 for full coverage
        batch_size = 150  # Increased to scan all symbols at once
        batch_results = []

        print(
            f"🚀 SCANNING {len(ALL_TRADING_PAIRS)} SYMBOLS IN 2 BATCHES FOR 50X+ LEVERAGE"
        )
        print("=" * 70)

        for i in range(0, len(ALL_TRADING_PAIRS), batch_size):
            batch = ALL_TRADING_PAIRS[i : i + batch_size]
            batch_num = i // batch_size + 1

            print(f"🔄 BATCH {batch_num}/2: Processing {len(batch)} symbols...")
            batch_start = time.time()

            results = await self._scan_symbol_batch(batch)
            batch_results.extend(results)

            batch_duration = time.time() - batch_start
            print(
                f"✅ BATCH {batch_num} COMPLETE: {len(results)} symbols in {batch_duration:.2f}s"
            )

            # Small delay between batches
            if i + batch_size < len(ALL_TRADING_PAIRS):
                await asyncio.sleep(0.2)

        # Store results
        for result in batch_results:
            self.results[result.symbol] = result

        # Update scan statistics
        self.scan_count += 1
        self.last_scan_time = datetime.utcnow()

        scan_duration = time.time() - start_time

        # Filter for 50x+ leverage symbols
        high_leverage_results = [
            r
            for r in batch_results
            if r.leverage_info and r.leverage_info.max_leverage >= Decimal("50")
        ]

        logger.info(
            f"Scan completed: {len(batch_results)} total symbols, {len(high_leverage_results)} with 50x+ leverage in {scan_duration:.2f}s"
        )

        print(
            f"🎯 SCAN COMPLETE: {len(high_leverage_results)} SYMBOLS WITH 50X+ LEVERAGE FOUND!"
        )
        print(f"⚡ TOTAL SCAN TIME: {scan_duration:.2f}s")

        # Store scan history
        self.scan_history.append(
            {
                "scan_id": self.scan_count,
                "timestamp": self.last_scan_time.isoformat(),
                "symbols_scanned": len(batch_results),
                "high_leverage_symbols": len(high_leverage_results),
                "duration": scan_duration,
                "top_50x_symbols": [
                    r.symbol
                    for r in sorted(
                        high_leverage_results,
                        key=lambda x: x.overall_score,
                        reverse=True,
                    )[:10]
                ],
            }
        )

        # Keep only last 100 scans
        if len(self.scan_history) > 100:
            self.scan_history = self.scan_history[-100:]

        return high_leverage_results  # Return only 50x+ symbols

    async def _fetch_leverage_info(self):
        """Fetch leverage information optimized for 50x+ leverage symbols"""
        try:
            if not self.api_client:
                # Use higher leverage defaults for 50x+ optimization
                for symbol in ALL_TRADING_PAIRS:
                    # Simulate realistic leverage distribution (some symbols have 50x+, others lower)
                    import random

                    max_leverage = random.choice(
                        [
                            Decimal("75"),
                            Decimal("100"),
                            Decimal("50"),
                            Decimal("125"),
                            Decimal("50"),
                            Decimal("75"),
                        ]
                    )

                    self.leverage_info[symbol] = LeverageInfo(
                        symbol=symbol,
                        max_leverage=max_leverage,
                        current_leverage=min(
                            max_leverage, Decimal("50")
                        ),  # Current at 50x max
                        margin_mode="crossed",
                        position_side="net",
                        maintenance_margin_rate=Decimal(
                            "0.005"
                        ),  # Lower for high leverage
                        initial_margin_rate=Decimal("0.01"),  # Lower for high leverage
                    )
                return

            # Fetch actual leverage info from API
            for symbol in ALL_TRADING_PAIRS:
                try:
                    # Get symbol leverage info
                    leverage_data = await self.api_client.get_symbol_leverage(symbol)

                    self.leverage_info[symbol] = LeverageInfo(
                        symbol=symbol,
                        max_leverage=Decimal(
                            str(leverage_data.get("maxLeverage", "75"))
                        ),
                        current_leverage=Decimal(
                            str(leverage_data.get("currentLeverage", "50"))
                        ),
                        margin_mode=leverage_data.get("marginMode", "crossed"),
                        position_side=leverage_data.get("posSide", "net"),
                        maintenance_margin_rate=Decimal(
                            str(leverage_data.get("mgnRatio", "0.005"))
                        ),
                        initial_margin_rate=Decimal(
                            str(leverage_data.get("initMgnRatio", "0.01"))
                        ),
                    )

                except Exception as e:
                    logger.warning(f"Failed to get leverage info for {symbol}: {e}")
                    # Use high leverage defaults for 50x+ optimization
                    self.leverage_info[symbol] = LeverageInfo(
                        symbol=symbol,
                        max_leverage=Decimal("75"),
                        current_leverage=Decimal("50"),
                        margin_mode="crossed",
                        position_side="net",
                        maintenance_margin_rate=Decimal("0.005"),
                        initial_margin_rate=Decimal("0.01"),
                    )

        except Exception as e:
            logger.error(f"Error fetching leverage info: {e}")

    async def _scan_symbol_batch(self, symbols: List[str]) -> List[ScannerResult]:
        """Scan a batch of symbols"""
        results = []

        for symbol in symbols:
            try:
                result = await self._scan_single_symbol(symbol)
                if result:
                    results.append(result)
            except Exception as e:
                logger.error(f"Error scanning {symbol}: {e}")

        return results

    async def _scan_single_symbol(self, symbol: str) -> Optional[ScannerResult]:
        """Scan a single symbol with bulletproof weights"""
        try:
            if not self.api_client:
                # Create mock result for testing
                return self._create_mock_result(symbol)

            # Fetch ticker data
            ticker_data = await self.api_client.get_ticker(symbol)
            ticker = FuturesTickerData.from_bitget_data(ticker_data)

            # Fetch OHLCV data
            ohlcv_1h = None
            ohlcv_4h = None
            ohlcv_1d = None

            try:
                ohlcv_1h_data = await self.api_client.get_klines(symbol, "1m", 60)
                if ohlcv_1h_data:
                    ohlcv_1h = FuturesOHLCVData.from_bitget_candle(
                        ohlcv_1h_data[-1], symbol, "1m"
                    )

                ohlcv_4h_data = await self.api_client.get_klines(symbol, "5m", 48)
                if ohlcv_4h_data:
                    ohlcv_4h = FuturesOHLCVData.from_bitget_candle(
                        ohlcv_4h_data[-1], symbol, "5m"
                    )

                ohlcv_1d_data = await self.api_client.get_klines(symbol, "1h", 24)
                if ohlcv_1d_data:
                    ohlcv_1d = FuturesOHLCVData.from_bitget_candle(
                        ohlcv_1d_data[-1], symbol, "1h"
                    )

            except Exception as e:
                logger.warning(f"Failed to get OHLCV data for {symbol}: {e}")

            # Fetch funding rate
            funding_rate = None
            try:
                funding_data = await self.api_client.get_funding_rate(symbol)
                funding_rate = FuturesFundingRateData.from_bitget_funding(funding_data)
            except Exception as e:
                logger.warning(f"Failed to get funding rate for {symbol}: {e}")

            # Create result
            result = ScannerResult(
                symbol=symbol,
                ticker=ticker,
                leverage_info=self.leverage_info.get(symbol),
                ohlcv_1h=ohlcv_1h,
                ohlcv_4h=ohlcv_4h,
                ohlcv_1d=ohlcv_1d,
                funding_rate=funding_rate,
            )

            # Set weight calculator reference for bulletproof calculations
            result._weight_calculator = self.weight_calculator

            # Calculate metrics using bulletproof weights system
            result.calculate_metrics()

            # Store weight metrics
            if hasattr(result, "_weight_metrics"):
                self.weight_metrics[symbol] = result._weight_metrics

            return result

        except Exception as e:
            logger.error(f"Error scanning {symbol}: {e}")
            return None

    def _create_mock_result(self, symbol: str) -> ScannerResult:
        """Create mock result for testing without API"""
        import random

        # Generate random but realistic data
        base_price = Decimal(str(random.uniform(100, 50000)))
        price_change = Decimal(str(random.uniform(-10, 10)))
        volume = Decimal(str(random.uniform(1000000, 50000000)))

        mock_ticker = FuturesTickerData(
            symbol=symbol,
            last_price=base_price,
            bid_price=base_price * Decimal("0.999"),
            ask_price=base_price * Decimal("1.001"),
            bid_size=Decimal(str(random.uniform(1, 100))),
            ask_size=Decimal(str(random.uniform(1, 100))),
            volume_24h=volume / base_price,
            volume_24h_usdt=volume,
            high_24h=base_price * Decimal("1.05"),
            low_24h=base_price * Decimal("0.95"),
            open_24h=base_price - price_change,
            change_24h=price_change,
            change_pct_24h=(price_change / base_price) * 100,
            open_interest=Decimal(str(random.uniform(1000, 100000))),
            funding_rate=Decimal(str(random.uniform(-0.001, 0.001))),
            mark_price=base_price,
            index_price=base_price,
        )

        result = ScannerResult(
            symbol=symbol,
            ticker=mock_ticker,
            leverage_info=self.leverage_info.get(symbol),
        )

        result.calculate_metrics()
        return result

    def get_top_results(
        self, limit: int = 10, sort_by: SortCriteria = None
    ) -> List[ScannerResult]:
        """Get top results sorted by criteria"""
        sort_by = sort_by or self.config.default_sort

        # Filter results based on config
        filtered_results = self._apply_filters(list(self.results.values()))

        # Sort results
        if sort_by == SortCriteria.LEVERAGE:
            sorted_results = sorted(
                filtered_results,
                key=lambda x: (
                    x.leverage_info.max_leverage if x.leverage_info else Decimal("0")
                ),
                reverse=True,
            )
        elif sort_by == SortCriteria.VOLUME:
            sorted_results = sorted(
                filtered_results, key=lambda x: x.ticker.volume_24h_usdt, reverse=True
            )
        elif sort_by == SortCriteria.PRICE_CHANGE:
            sorted_results = sorted(
                filtered_results,
                key=lambda x: abs(x.ticker.change_pct_24h),
                reverse=True,
            )
        elif sort_by == SortCriteria.FUNDING_RATE:
            sorted_results = sorted(
                filtered_results,
                key=lambda x: (
                    abs(x.funding_rate.funding_rate) if x.funding_rate else Decimal("0")
                ),
                reverse=True,
            )
        elif sort_by == SortCriteria.VOLATILITY:
            sorted_results = sorted(
                filtered_results, key=lambda x: x.volatility_24h, reverse=True
            )
        elif sort_by == SortCriteria.LIQUIDITY:
            sorted_results = sorted(
                filtered_results, key=lambda x: x.liquidity_score, reverse=True
            )
        else:  # SCORE
            sorted_results = sorted(
                filtered_results, key=lambda x: x.overall_score, reverse=True
            )

        return sorted_results[:limit]

    def _apply_filters(self, results: List[ScannerResult]) -> List[ScannerResult]:
        """Apply filters to results"""
        filtered = []

        for result in results:
            # Leverage filter
            if result.leverage_info:
                if (
                    result.leverage_info.max_leverage < self.config.min_leverage
                    or result.leverage_info.max_leverage > self.config.max_leverage
                ):
                    continue

            # Volume filter
            if result.ticker.volume_24h_usdt < self.config.min_volume_24h:
                continue

            # Price change filter
            if abs(result.ticker.change_pct_24h) < self.config.min_price_change:
                continue

            # Funding rate filter
            if result.funding_rate:
                if abs(result.funding_rate.funding_rate) > self.config.max_funding_rate:
                    continue

            filtered.append(result)

        return filtered

    def get_scan_summary(self) -> Dict[str, Any]:
        """Get summary of current scan"""
        if not self.results:
            return {"status": "No scan data available"}

        total_symbols = len(self.results)
        avg_volume = (
            sum(r.ticker.volume_24h_usdt for r in self.results.values()) / total_symbols
        )
        avg_leverage = sum(
            r.leverage_info.max_leverage
            for r in self.results.values()
            if r.leverage_info
        ) / len([r for r in self.results.values() if r.leverage_info])

        return {
            "scan_count": self.scan_count,
            "last_scan": (
                self.last_scan_time.isoformat() if self.last_scan_time else None
            ),
            "symbols_scanned": total_symbols,
            "avg_volume_24h": float(avg_volume),
            "avg_max_leverage": float(avg_leverage),
            "top_by_leverage": [
                r.symbol for r in self.get_top_results(5, SortCriteria.LEVERAGE)
            ],
            "top_by_volume": [
                r.symbol for r in self.get_top_results(5, SortCriteria.VOLUME)
            ],
            "top_by_score": [
                r.symbol for r in self.get_top_results(5, SortCriteria.SCORE)
            ],
            "is_scanning": self.is_scanning,
            "real_time_enabled": self.config.enable_real_time,
        }


# Global scanner instance
_scanner: Optional[FuturesScanner] = None


async def get_scanner() -> FuturesScanner:
    """Get or create scanner instance"""
    global _scanner
    if _scanner is None:
        _scanner = FuturesScanner()
    return _scanner


async def initialize_scanner(
    config: ScannerConfig = None, api_client=None
) -> FuturesScanner:
    """Initialize and start scanner"""
    global _scanner
    _scanner = FuturesScanner(config, api_client)
    await _scanner.start_scanner()
    return _scanner


# Export main classes
__all__ = [
    "FuturesScanner",
    "ScannerConfig",
    "ScannerResult",
    "LeverageInfo",
    "SortCriteria",
    "FilterCriteria",
    "get_scanner",
    "initialize_scanner",
]
