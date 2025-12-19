#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                 UNIFIED FUTURES SCANNER
      High-Performance Symbol Scanner from FATDOG Platform
═══════════════════════════════════════════════════════════════════════════════

This module provides the unified futures scanner for discovering high-potential
trading opportunities across multiple symbols with real-time scoring.
"""

import asyncio
import logging
import time
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
import aiohttp
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class FuturesSymbol:
    """Futures symbol data with metrics."""

    symbol: str
    base_currency: str
    quote_currency: str
    contract_type: str
    leverage: int
    volume_24h: float
    price: float
    change_24h: float
    high_24h: float
    low_24h: float
    open_interest: float
    funding_rate: float
    mark_price: float
    timestamp: float

    # Calculated metrics
    volatility: float = 0.0
    liquidity_score: float = 0.0
    momentum_score: float = 0.0
    composite_score: float = 0.0


@dataclass
class ScannerConfig:
    """Scanner configuration."""

    min_leverage: int = 10
    max_leverage: int = 200
    min_volume_24h: float = 1000000  # $1M
    max_price: float = 50.0
    max_symbols: int = 150
    batch_size: int = 50
    scan_interval: int = 60  # seconds
    volatility_threshold: float = 0.02
    liquidity_threshold: float = 0.5


class FuturesScanner:
    """
    High-performance futures scanner for discovering trading opportunities.

    Features:
    - Real-time symbol scanning
    - Multi-metric scoring system
    - Batch processing for efficiency
    - WebSocket integration for live updates
    """

    def __init__(self, config: ScannerConfig):
        self.config = config
        self.session = None
        self.base_url = "https://api.bitget.com"

        # Symbol cache
        self.all_symbols: Dict[str, FuturesSymbol] = {}
        self.top_symbols: List[FuturesSymbol] = []
        self.last_scan_time = 0

        # Scoring weights
        self.weights = {
            "leverage": 0.25,
            "volume": 0.20,
            "volatility": 0.20,
            "liquidity": 0.15,
            "momentum": 0.10,
            "funding": 0.10,
        }

        # WebSocket integration
        self.ws_manager = None
        self.ws_subscribed = False

    async def __aenter__(self):
        """Async context manager entry."""
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.session:
            await self.session.close()

    async def scan_symbols(self, force: bool = False) -> List[FuturesSymbol]:
        """
        Scan all available futures symbols and return top candidates.

        Args:
            force: Force scan even if recent scan exists

        Returns:
            List of top symbols sorted by composite score
        """
        now = time.time()

        # Check if we need to scan
        if not force and (now - self.last_scan_time) < self.config.scan_interval:
            logger.debug("Using cached scan results")
            return self.top_symbols

        try:
            logger.info("Starting futures symbol scan...")

            # 1. Get all USDT futures symbols
            symbols = await self._get_futures_symbols()

            # 2. Filter symbols based on criteria
            filtered_symbols = self._filter_symbols(symbols)

            # 3. Get market data for filtered symbols
            await self._populate_market_data(filtered_symbols)

            # 4. Calculate scores
            self._calculate_scores(filtered_symbols)

            # 5. Sort and select top symbols
            self.top_symbols = sorted(
                filtered_symbols, key=lambda s: s.composite_score, reverse=True
            )[: self.config.max_symbols]

            self.last_scan_time = now

            logger.info(
                f"Scan complete: {len(self.top_symbols)} top symbols identified"
            )

            # Log top 10 symbols
            for i, symbol in enumerate(self.top_symbols[:10]):
                logger.info(
                    f"{i+1}. {symbol.symbol}: Score={symbol.composite_score:.2f}, "
                    f"Leverage={symbol.leverage}x, Volume=${symbol.volume_24h/1000000:.1f}M"
                )

            return self.top_symbols

        except Exception as e:
            logger.error(f"Symbol scan error: {e}")
            return self.top_symbols

    async def _get_futures_symbols(self) -> List[Dict[str, Any]]:
        """Get all USDT futures symbols from exchange."""
        try:
            url = f"{self.base_url}/api/v2/mix/market/instruments"
            params = {"productType": "USDT-FUTURES"}

            async with self.session.get(url, params=params) as response:
                result = await response.json()

                if result.get("code") == "0":
                    return result.get("data", [])
                else:
                    raise Exception(f"API error: {result.get('msg')}")

        except Exception as e:
            logger.error(f"Failed to get symbols: {e}")
            return []

    def _filter_symbols(self, symbols: List[Dict[str, Any]]) -> List[FuturesSymbol]:
        """Filter symbols based on scanner criteria."""
        filtered = []

        for symbol_data in symbols:
            try:
                # Extract basic info
                symbol = symbol_data.get("symbol", "")
                base_currency = symbol_data.get("baseCoin", "")
                quote_currency = symbol_data.get("quoteCoin", "")

                # Only USDT margined futures
                if quote_currency != "USDT":
                    continue

                # Get leverage info
                leverage = int(symbol_data.get("maxLeverage", 1))
                if (
                    leverage < self.config.min_leverage
                    or leverage > self.config.max_leverage
                ):
                    continue

                # Create FuturesSymbol object
                futures_symbol = FuturesSymbol(
                    symbol=symbol,
                    base_currency=base_currency,
                    quote_currency=quote_currency,
                    contract_type=symbol_data.get("contractType", ""),
                    leverage=leverage,
                    volume_24h=0.0,  # Will be populated later
                    price=0.0,
                    change_24h=0.0,
                    high_24h=0.0,
                    low_24h=0.0,
                    open_interest=0.0,
                    funding_rate=0.0,
                    mark_price=0.0,
                    timestamp=time.time(),
                )

                filtered.append(futures_symbol)

            except Exception as e:
                logger.debug(f"Error filtering symbol {symbol_data}: {e}")
                continue

        logger.info(f"Filtered to {len(filtered)} symbols")
        return filtered

    async def _populate_market_data(self, symbols: List[FuturesSymbol]) -> None:
        """Populate market data for symbols in batches."""
        batch_size = self.config.batch_size

        for i in range(0, len(symbols), batch_size):
            batch = symbols[i : i + batch_size]

            # Get ticker data for batch
            ticker_tasks = [self._get_ticker_data(symbol.symbol) for symbol in batch]

            ticker_results = await asyncio.gather(*ticker_tasks, return_exceptions=True)

            # Update symbols with ticker data
            for symbol, ticker_data in zip(batch, ticker_results):
                if isinstance(ticker_data, dict):
                    symbol.volume_24h = ticker_data.get("volume_24h", 0)
                    symbol.price = ticker_data.get("price", 0)
                    symbol.change_24h = ticker_data.get("change_24h", 0)
                    symbol.high_24h = ticker_data.get("high_24h", 0)
                    symbol.low_24h = ticker_data.get("low_24h", 0)
                    symbol.open_interest = ticker_data.get("open_interest", 0)
                    symbol.funding_rate = ticker_data.get("funding_rate", 0)
                    symbol.mark_price = ticker_data.get("mark_price", symbol.price)

            # Small delay between batches
            if i + batch_size < len(symbols):
                await asyncio.sleep(0.1)

    async def _get_ticker_data(self, symbol: str) -> Dict[str, Any]:
        """Get ticker data for a symbol."""
        try:
            url = f"{self.base_url}/api/v2/mix/market/ticker"
            params = {"symbol": symbol}

            async with self.session.get(url, params=params) as response:
                result = await response.json()

                if result.get("code") == "0" and result.get("data"):
                    ticker = result["data"]
                    return {
                        "volume_24h": float(ticker.get("baseVolume24h", 0)),
                        "price": float(ticker.get("lastPr", 0)),
                        "change_24h": float(ticker.get("changeUtc", 0)),
                        "high_24h": float(ticker.get("high24h", 0)),
                        "low_24h": float(ticker.get("low24h", 0)),
                        "open_interest": float(ticker.get("openInt", 0)),
                        "funding_rate": float(ticker.get("fundingRate", 0)),
                        "mark_price": float(ticker.get("markPr", 0)),
                    }
                else:
                    return {}

        except Exception as e:
            logger.debug(f"Failed to get ticker for {symbol}: {e}")
            return {}

    def _calculate_scores(self, symbols: List[FuturesSymbol]) -> None:
        """Calculate composite scores for symbols."""
        for symbol in symbols:
            try:
                # 1. Leverage score (0-1)
                leverage_score = min(1.0, symbol.leverage / 100.0)

                # 2. Volume score (0-1)
                volume_score = min(1.0, symbol.volume_24h / 10000000.0)  # $10M max

                # 3. Volatility score (0-1)
                if symbol.high_24h > 0 and symbol.low_24h > 0:
                    symbol.volatility = (
                        symbol.high_24h - symbol.low_24h
                    ) / symbol.price
                    volatility_score = min(1.0, symbol.volatility / 0.1)  # 10% max
                else:
                    volatility_score = 0.0

                # 4. Liquidity score (0-1)
                if symbol.price > 0:
                    liquidity_score = min(
                        1.0, (symbol.volume_24h * symbol.price) / 100000000.0
                    )  # $100M max
                else:
                    liquidity_score = 0.0

                # 5. Momentum score (0-1)
                momentum_score = min(1.0, abs(symbol.change_24h) / 0.1)  # 10% max

                # 6. Funding rate score (0-1, neutral is better)
                funding_score = max(
                    0.0, 1.0 - abs(symbol.funding_rate) * 100
                )  # 1% = 0 score

                # Calculate weighted composite score
                symbol.composite_score = (
                    leverage_score * self.weights["leverage"]
                    + volume_score * self.weights["volume"]
                    + volatility_score * self.weights["volatility"]
                    + liquidity_score * self.weights["liquidity"]
                    + momentum_score * self.weights["momentum"]
                    + funding_score * self.weights["funding"]
                ) * 100

                # Store individual scores
                symbol.liquidity_score = liquidity_score
                symbol.momentum_score = momentum_score

            except Exception as e:
                logger.debug(f"Error calculating score for {symbol.symbol}: {e}")
                symbol.composite_score = 0.0

    def get_top_symbols(self, count: int = 10) -> List[FuturesSymbol]:
        """Get top N symbols by composite score."""
        return self.top_symbols[:count]

    def get_symbol_by_name(self, symbol_name: str) -> Optional[FuturesSymbol]:
        """Get symbol data by name."""
        for symbol in self.top_symbols:
            if symbol.symbol == symbol_name:
                return symbol
        return None

    def update_weights(self, weights: Dict[str, float]) -> None:
        """Update scoring weights."""
        # Validate weights sum to 1.0
        total = sum(weights.values())
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"Weights must sum to 1.0, got {total}")

        self.weights.update(weights)
        logger.info(f"Updated scoring weights: {self.weights}")

    async def start_websocket_updates(self, ws_manager) -> None:
        """Start real-time updates via WebSocket."""
        self.ws_manager = ws_manager

        # Add handlers
        ws_manager.add_handler("ticker", self._on_ticker_update)

        # Subscribe to top symbols
        if self.top_symbols:
            symbols = [s.symbol for s in self.top_symbols]
            await ws_manager.subscribe("ticker", symbols)
            self.ws_subscribed = True

            logger.info(f"WebSocket updates started for {len(symbols)} symbols")

    async def _on_ticker_update(self, data: Dict[str, Any]) -> None:
        """Handle ticker updates from WebSocket."""
        try:
            symbol_name = data.get("symbol")
            if not symbol_name:
                return

            # Find symbol in our list
            for symbol in self.top_symbols:
                if symbol.symbol == symbol_name:
                    # Update data
                    symbol.price = data.get("price", symbol.price)
                    symbol.change_24h = data.get("change_24h", symbol.change_24h)
                    symbol.volume_24h = data.get("volume_24h", symbol.volume_24h)
                    symbol.mark_price = data.get("mark_price", symbol.mark_price)
                    symbol.timestamp = data.get("timestamp", time.time())

                    # Recalculate score
                    self._calculate_scores([symbol])
                    break

        except Exception as e:
            logger.debug(f"Error handling ticker update: {e}")


# Export main classes
__all__ = ["FuturesScanner", "FuturesSymbol", "ScannerConfig"]
