#!/usr/bin/env python3
"""
Market Data Manager Module
==========================

Handles all market data fetching, caching, and management for trading workers.
"""

import time
import asyncio
from typing import Dict, List, Optional, Any, Tuple
from decimal import Decimal

from src.ultra.utils.lightweight_debug_suite import DebugSuite

# Initialize debug suite for market data manager
debug = DebugSuite(
    log_file="market_data_manager_debug.log",
    log_level="INFO",
    enable_console=False,
    enable_file=True
)
debug.start_logging()
from src.ultra.strategies.citadel_ultra_scorer import MarketData


class MarketDataManager:
    """Manages market data fetching and caching"""

    def __init__(self, ccxt_exchange=None):
        self.ccxt_exchange = ccxt_exchange
        self.market_data: Dict[str, MarketData] = {}
        self.market_data_cache: Dict[str, Dict] = {}
        self.market_data_cache_ttl = 2.0  # 2 seconds cache

        # API caching
        self.api_cache: Dict[str, Dict] = {}
        self.cache_ttl = 30  # 30 second cache TTL

    def _get_cached_api_response(self, cache_key: str, symbol: str = None) -> Optional[Any]:
        """Get cached API response if available and not expired.

        Uses dynamic TTL based on symbol volatility for better cache efficiency.
        """
        if not self.api_cache.get(cache_key):
            return None

        cached_data = self.api_cache[cache_key]
        ttl = self._calculate_dynamic_ttl(cache_key, symbol)
        if time.time() - cached_data['timestamp'] > ttl:
            # Cache expired
            return None

        return cached_data['data']

    def _set_cached_api_response(self, cache_key: str, data: Any, symbol: str = None):
        """Cache API response with timestamp and dynamic TTL."""
        self.api_cache[cache_key] = {
            'data': data,
            'timestamp': time.time(),
            'symbol': symbol
        }

        # Prevent cache from growing too large (increased cache size)
        if len(self.api_cache) > 200:
            # Remove oldest entries (simple FIFO)
            oldest_key = min(self.api_cache.keys(),
                           key=lambda k: self.api_cache[k]['timestamp'])
            del self.api_cache[oldest_key]

    def _calculate_dynamic_ttl(self, cache_key: str, symbol: str = None) -> float:
        """Calculate dynamic TTL based on symbol volatility and data type.

        Returns:
            TTL in seconds (60-300 seconds based on volatility)
        """
        base_ttl = 60.0  # Base 60 seconds

        if not symbol:
            return base_ttl

        # Extract data type from cache key
        if 'ticker' in cache_key:
            data_type = 'ticker'
        elif 'orderbook' in cache_key:
            data_type = 'orderbook'
        elif 'ohlcv' in cache_key:
            data_type = 'ohlcv'
        elif 'trades' in cache_key:
            data_type = 'trades'
        else:
            data_type = 'other'

        # Get market data to assess volatility
        market_data = self.market_data.get(symbol)
        if not market_data or not hasattr(market_data, 'price_history') or not market_data.price_history:
            # No volatility data available, use conservative TTL
            return base_ttl

        # Calculate recent volatility - optimized with numpy
        try:
            import numpy as np
            
            prices = np.array(market_data.price_history[-50:])  # Last 50 candles
            if len(prices) < 10:
                return base_ttl

            # Vectorized calculation of returns
            prev_prices = prices[:-1]
            curr_prices = prices[1:]
            
            # Filter out zero prices
            valid_mask = prev_prices > 0
            if not np.any(valid_mask):
                return base_ttl
                
            returns = np.abs((curr_prices[valid_mask] - prev_prices[valid_mask]) / prev_prices[valid_mask])

            if len(returns) == 0:
                return base_ttl

            # Calculate volatility (standard deviation of returns)
            volatility = float(np.std(returns)) if len(returns) > 1 else 0

            # Dynamic TTL based on volatility and data type
            # Higher volatility = shorter TTL (more frequent updates needed)
            # Critical data (ticker/orderbook) gets shorter TTL than historical data

            if data_type in ['ticker', 'orderbook']:
                # Real-time data: 30-120 seconds based on volatility
                if volatility > 0.05:  # Very high volatility (>5%)
                    ttl = 30.0
                elif volatility > 0.02:  # High volatility (>2%)
                    ttl = 45.0
                elif volatility > 0.01:  # Moderate volatility (>1%)
                    ttl = 60.0
                else:  # Low volatility (≤1%)
                    ttl = 90.0
            elif data_type == 'ohlcv':
                # Historical data: 120-300 seconds
                if volatility > 0.05:
                    ttl = 120.0
                elif volatility > 0.02:
                    ttl = 180.0
                else:
                    ttl = 300.0  # 5 minutes for stable assets
            else:
                # Other data: 60-180 seconds
                if volatility > 0.05:
                    ttl = 60.0
                else:
                    ttl = 120.0

            return min(ttl, 300.0)  # Cap at 5 minutes

        except Exception as e:
            debug.debug(f"Volatility calculation failed for {symbol}: {e}, using base TTL")
            return base_ttl

    async def fetch_ohlcv_with_cache(self, symbol: str, timeframe: str = '1m', limit: int = 100) -> Optional[List]:
        """Fetch OHLCV data with caching"""
        cache_key = f"ohlcv_{symbol}_{timeframe}_{limit}"

        # Check cache first
        cached = self._get_cached_api_response(cache_key, symbol)
        if cached:
            return cached

        try:
            ohlcv = await self.ccxt_exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)

            # Cache the result
            if symbol not in self.market_data_cache:
                self.market_data_cache[symbol] = {}
            self.market_data_cache[symbol]['ohlcv'] = ohlcv
            self.market_data_cache[symbol]['timestamp'] = time.time()

            self._set_cached_api_response(cache_key, ohlcv, symbol)
            return ohlcv

        except Exception as e:
            debug.warning(f"Failed to fetch OHLCV for {symbol}: {e}")
            return None

    async def fetch_recent_trades_with_cache(self, symbol: str, limit: int = 100) -> Optional[List]:
        """Fetch recent trades with caching"""
        cache_key = f"trades_{symbol}_{limit}"

        # Check cache first
        cached = self._get_cached_api_response(cache_key, symbol)
        if cached:
            return cached

        try:
            trades = await self.ccxt_exchange.fetch_trades(symbol, limit=limit)

            # Cache the result
            if symbol not in self.market_data_cache:
                self.market_data_cache[symbol] = {}
            self.market_data_cache[symbol]['trades'] = trades
            self.market_data_cache[symbol]['timestamp'] = time.time()

            self._set_cached_api_response(cache_key, trades, symbol)
            return trades

        except Exception as e:
            debug.warning(f"Failed to fetch trades for {symbol}: {e}")
            return None

    async def fetch_ticker_with_cache(self, symbol: str) -> Optional[Dict]:
        """Fetch ticker data with caching"""
        cache_key = f"ticker_{symbol}"

        # Check cache first
        cached = self._get_cached_api_response(cache_key, symbol)
        if cached:
            return cached

        try:
            ticker = await self.ccxt_exchange.fetch_ticker(symbol)
            self._set_cached_api_response(cache_key, ticker, symbol)
            return ticker

        except Exception as e:
            debug.warning(f"Failed to fetch ticker for {symbol}: {e}")
            return None

    async def fetch_order_book_with_cache(self, symbol: str, limit: int = 200) -> Optional[Dict]:
        """Fetch order book with caching - defaults to 200 levels for institutional depth analysis"""
        cache_key = f"orderbook_{symbol}_{limit}"

        # Check cache first
        cached = self._get_cached_api_response(cache_key, symbol)
        if cached:
            return cached

        try:
            orderbook = await self.ccxt_exchange.fetch_order_book(symbol, limit=limit)
            self._set_cached_api_response(cache_key, orderbook, symbol)
            return orderbook

        except Exception as e:
            debug.warning(f"Failed to fetch orderbook for {symbol}: {e}")
            return None

    def get_market_data(self, symbol: str) -> Optional[MarketData]:
        """Get market data for a symbol"""
        return self.market_data.get(symbol)

    def set_market_data(self, symbol: str, market_data: MarketData):
        """Set market data for a symbol"""
        self.market_data[symbol] = market_data

    def get_all_symbols(self) -> List[str]:
        """Get all symbols with market data"""
        return list(self.market_data.keys())

    def clear_old_cache(self):
        """Clear expired cache entries"""
        current_time = time.time()
        expired_keys = []

        for cache_key, cached_data in self.api_cache.items():
            if current_time - cached_data['timestamp'] > self.cache_ttl:
                expired_keys.append(cache_key)

        for key in expired_keys:
            del self.api_cache[key]

        # Also clear market data cache
        expired_symbols = []
        for symbol, cache_data in self.market_data_cache.items():
            if current_time - cache_data.get('timestamp', 0) > self.market_data_cache_ttl:
                expired_symbols.append(symbol)

        for symbol in expired_symbols:
            del self.market_data_cache[symbol]

    async def update_market_data_batch(self, symbols: List[str], batch_size: int = 20) -> Tuple[int, int]:
        """Update market data for a batch of symbols in parallel batches"""
        update_count = 0
        failed_count = 0

        # Process symbols in batches to avoid overwhelming the API
        for i in range(0, len(symbols), batch_size):
            batch_symbols = symbols[i:i + batch_size]
            debug.debug(f"Processing batch {i//batch_size + 1} with {len(batch_symbols)} symbols")

            # Create parallel tasks for this batch
            async def update_symbol(symbol: str):
                try:
                    # Fetch ticker and orderbook in parallel for this symbol
                    ticker_task = self.fetch_ticker_with_cache(symbol)
                    orderbook_task = self.fetch_order_book_with_cache(symbol, limit=200)

                    ticker, orderbook = await asyncio.gather(ticker_task, orderbook_task)

                    if not ticker or not orderbook:
                        return False

                    # Update or create market data
                    if symbol in self.market_data:
                        market_data = self.market_data[symbol]
                        market_data.last_price = float(ticker.get('last', 0))
                        market_data.volume_24h = float(ticker.get('quoteVolume', 0))
                        market_data.price_change_pct = float(ticker.get('percentage', 0))
                        market_data.orderbook = {
                            'bids': orderbook.get('bids', []),
                            'asks': orderbook.get('asks', [])
                        }
                    else:
                        # Create new market data
                        self.market_data[symbol] = MarketData(
                            symbol=symbol,
                            price=float(ticker.get('last', 0)),
                            volume_24h=float(ticker.get('quoteVolume', 0)),
                            price_change_pct=float(ticker.get('percentage', 0)),
                            orderbook={
                                'bids': orderbook.get('bids', []),
                                'asks': orderbook.get('asks', [])
                            }
                        )

                    return True

                except Exception as e:
                    debug.warning(f"Failed to update market data for {symbol}: {e}")
                    return False

            # Execute batch in parallel
            batch_tasks = [update_symbol(symbol) for symbol in batch_symbols]
            batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)

            # Count successes and failures
            for result in batch_results:
                if result is True:
                    update_count += 1
                else:
                    failed_count += 1

            # Small delay between batches to be respectful to the API
            if i + batch_size < len(symbols):
                await asyncio.sleep(0.1)

        return update_count, failed_count
