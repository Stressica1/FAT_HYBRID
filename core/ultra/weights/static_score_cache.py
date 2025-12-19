"""
Static score caching system for pre-computed scores that don't change frequently.
Optimizes performance by caching leverage, fundamental, and other static scores.
"""

import time
import logging
from typing import Dict, Any, Optional
from decimal import Decimal
from dataclasses import dataclass
import asyncio

logger = logging.getLogger(__name__)

@dataclass
class StaticScores:
    """Container for static scores that don't change frequently"""
    leverage_score: float
    fundamental_score: float
    max_leverage: float
    market_cap_rank: int
    sector: str
    last_updated: float

class StaticScoreCache:
    """
    High-performance cache for static trading scores.

    Static scores only need to be updated once every 24 hours or when
    exchange information changes, not every scoring cycle.
    """

    def __init__(self, ttl: int = 86400):  # 24 hours default
        self.ttl = ttl
        self._cache: Dict[str, StaticScores] = {}
        self._last_refresh = 0

        # Pre-defined static data for common symbols
        self._static_data = {
            'BTCUSDT': {
                'max_leverage': 50,
                'market_cap_rank': 1,
                'sector': 'large_cap',
                'fundamental_score': 0.9
            },
            'ETHUSDT': {
                'max_leverage': 50,
                'market_cap_rank': 2,
                'sector': 'large_cap',
                'fundamental_score': 0.85
            },
            'SOLUSDT': {
                'max_leverage': 30,
                'market_cap_rank': 5,
                'sector': 'defi',
                'fundamental_score': 0.8
            },
            'AVAXUSDT': {
                'max_leverage': 25,
                'market_cap_rank': 10,
                'sector': 'layer1',
                'fundamental_score': 0.75
            },
            'DOTUSDT': {
                'max_leverage': 25,
                'market_cap_rank': 12,
                'sector': 'layer1',
                'fundamental_score': 0.72
            },
            'LINKUSDT': {
                'max_leverage': 20,
                'market_cap_rank': 15,
                'sector': 'oracle',
                'fundamental_score': 0.7
            },
            'MATICUSDT': {
                'max_leverage': 20,
                'market_cap_rank': 18,
                'sector': 'layer2',
                'fundamental_score': 0.68
            },
            'UNIUSDT': {
                'max_leverage': 20,
                'market_cap_rank': 20,
                'sector': 'defi',
                'fundamental_score': 0.65
            },
            'ATOMUSDT': {
                'max_leverage': 25,
                'market_cap_rank': 25,
                'sector': 'layer1',
                'fundamental_score': 0.63
            },
            'NEARUSDT': {
                'max_leverage': 20,
                'market_cap_rank': 30,
                'sector': 'layer1',
                'fundamental_score': 0.6
            }
        }

    async def get_static_scores(self, symbol: str) -> Optional[StaticScores]:
        """
        Get static scores for a symbol, updating cache if needed.

        Args:
            symbol: Trading symbol

        Returns:
            StaticScores object or None if symbol not found
        """
        current_time = time.time()

        # Check if cache needs refresh
        if current_time - self._last_refresh > self.ttl:
            await self.refresh_cache()
            self._last_refresh = current_time

        # Return cached value if exists and not expired
        if symbol in self._cache:
            cached = self._cache[symbol]
            if current_time - cached.last_updated < self.ttl:
                return cached

        # Calculate and cache new scores
        static_scores = await self._calculate_static_scores(symbol)
        if static_scores:
            self._cache[symbol] = static_scores

        return static_scores

    async def _calculate_static_scores(self, symbol: str) -> Optional[StaticScores]:
        """Calculate static scores for a symbol"""
        try:
            # Get static data or use defaults
            data = self._static_data.get(symbol, {
                'max_leverage': 15,  # Default leverage
                'market_cap_rank': 999,  # Unknown rank
                'sector': 'other',
                'fundamental_score': 0.5  # Neutral score
            })

            # Calculate leverage score based on max leverage
            max_leverage = data['max_leverage']
            if max_leverage >= 50:
                leverage_score = 1.0
            elif max_leverage >= 25:
                leverage_score = 0.7
            elif max_leverage >= 10:
                leverage_score = 0.4
            else:
                leverage_score = 0.2

            return StaticScores(
                leverage_score=leverage_score,
                fundamental_score=data['fundamental_score'],
                max_leverage=max_leverage,
                market_cap_rank=data['market_cap_rank'],
                sector=data['sector'],
                last_updated=time.time()
            )

        except Exception as e:
            logger.error(f"Error calculating static scores for {symbol}: {e}")
            return None

    async def refresh_cache(self):
        """Refresh the entire static score cache"""
        logger.info("Refreshing static score cache...")

        # In production, this would fetch from exchange APIs
        # For now, we'll just update the timestamp
        current_time = time.time()

        # Update existing entries with new timestamp
        for symbol in self._cache:
            self._cache[symbol].last_updated = current_time

        logger.info(f"Static score cache refreshed for {len(self._cache)} symbols")

    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics"""
        return {
            'cached_symbols': len(self._cache),
            'ttl_hours': self.ttl / 3600,
            'last_refresh': self._last_refresh,
            'cache_age_hours': (time.time() - self._last_refresh) / 3600
        }

    def clear_cache(self):
        """Clear the static score cache"""
        self._cache.clear()
        logger.info("Static score cache cleared")

    async def preload_symbols(self, symbols: list[str]):
        """Preload static scores for a list of symbols"""
        logger.info(f"Preloading static scores for {len(symbols)} symbols...")

        tasks = []
        for symbol in symbols:
            task = self.get_static_scores(symbol)
            tasks.append(task)

        # Load all symbols in parallel
        await asyncio.gather(*tasks, return_exceptions=True)

        logger.info(f"Preloaded {len(self._cache)} static scores")

# Global instance for reuse
_static_cache: Optional[StaticScoreCache] = None

def get_static_score_cache() -> StaticScoreCache:
    """Get or create the global static score cache instance"""
    global _static_cache
    if _static_cache is None:
        _static_cache = StaticScoreCache()
    return _static_cache
