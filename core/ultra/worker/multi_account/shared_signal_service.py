"""
Shared Signal Service - Clean rewrite
Provides signal scanning and sharing across accounts.
"""

import asyncio
import time
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from src.ultra.core.trading_errors import (
    CredentialError,
    OrderExecutionError,
    MarketDataError,
    PositionError,
    ConfigurationError,
    ValidationError,
    ConnectionError,
    handle_error,
    trading_safe,
)
from src.ultra.worker.multi_account.logging_utils import setup_account_logging

logger = logging.getLogger(__name__)


@dataclass
class SharedSignal:
    """Trading signal shared across accounts."""

    symbol: str
    direction: str  # "LONG" or "SHORT"
    confidence: float  # 0-100
    l2_score: float
    institutional_score: float
    price: float = 0.0
    momentum_pct: float = 0.0
    volatility_pct: float = 0.0
    l2_metrics: Dict[str, Any] = field(default_factory=dict)
    inst_metrics: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    @property
    def age_seconds(self) -> float:
        """Get signal age in seconds."""
        return time.time() - self.timestamp

    def is_fresh(self, max_age: float = 60.0) -> bool:
        """Check if signal is still fresh."""
        return self.age_seconds < max_age


class SharedSignalService:
    """
    Singleton service for sharing signals across accounts.
    Scans markets and provides signals to all workers.
    """

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._signals: Dict[str, SharedSignal] = {}
        self._lock = asyncio.Lock()
        self._scanning = False
        self._last_scan = 0.0
        self._scan_interval = 30.0  # seconds
        self._initialized = True

        # Scanner references (set externally)
        self.l2_scanner = None
        self.institutional_scorer = None
        self.executor = None

    @classmethod
    def get_instance(cls) -> "SharedSignalService":
        """Get singleton instance."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def add_signal(self, signal: SharedSignal):
        """Add or update a signal."""
        async with self._lock:
            self._signals[signal.symbol] = signal
            logger.debug(
                f"Signal added: {signal.symbol} {signal.direction} @ {signal.confidence:.1f}%"
            )

    async def get_signals(self, max_age: float = 60.0) -> List[SharedSignal]:
        """Get all fresh signals."""
        async with self._lock:
            return [s for s in self._signals.values() if s.is_fresh(max_age)]

    async def get_signal(self, symbol: str) -> Optional[SharedSignal]:
        """Get signal for specific symbol."""
        async with self._lock:
            signal = self._signals.get(symbol)
            if signal and signal.is_fresh():
                return signal
            return None

    async def clear_stale(self, max_age: float = 300.0):
        """Remove stale signals."""
        async with self._lock:
            stale = [k for k, v in self._signals.items() if v.age_seconds > max_age]
            for k in stale:
                del self._signals[k]
            if stale:
                logger.debug(f"Cleared {len(stale)} stale signals")

    async def scan_markets(self, symbols: List[str] = None) -> List[SharedSignal]:
        """
        Scan markets for trading signals.
        Uses L2 scanner and institutional scorer if available.
        """
        if self._scanning:
            logger.debug("Scan already in progress, skipping")
            return []

        self._scanning = True
        signals = []

        try:
            # Get symbols to scan
            if not symbols:
                symbols = await self._get_tradeable_symbols()

            if not symbols:
                logger.warning("No symbols to scan")
                return []

            logger.info(f"Scanning {len(symbols)} symbols...")

            for symbol in symbols[:50]:  # Limit to top 50
                try:
                    signal = await self._scan_single(symbol)
                    if signal and signal.confidence >= 60.0:
                        await self.add_signal(signal)
                        signals.append(signal)
                except Exception as e:
                    logger.debug(f"Error scanning {symbol}: {e}")
                    continue

            self._last_scan = time.time()
            logger.info(f"Scan complete: {len(signals)} signals found")

        except Exception as e:
            logger.error(f"Market scan failed: {e}")
        finally:
            self._scanning = False

        return signals

    async def _get_tradeable_symbols(self) -> List[str]:
        """Get list of tradeable symbols."""
        if self.executor:
            try:
                markets = await self.executor.fetch_markets()
                return [m["symbol"] for m in markets if m.get("active", True)][:100]
            except Exception as e:
                logger.warning(f"Failed to fetch markets: {e}")

        # Fallback to common symbols
        return [
            "BTCUSDT",
            "ETHUSDT",
            "SOLUSDT",
            "BNBUSDT",
            "XRPUSDT",
            "DOGEUSDT",
            "ADAUSDT",
            "AVAXUSDT",
            "DOTUSDT",
            "MATICUSDT",
        ]

    async def _scan_single(self, symbol: str) -> Optional[SharedSignal]:
        """Scan a single symbol for signals."""
        l2_score = 0.0
        inst_score = 0.0
        direction = "LONG"
        price = 0.0
        l2_metrics = {}
        inst_metrics = {}

        # Get L2 score if scanner available
        if self.l2_scanner:
            try:
                result = await self.l2_scanner.scan_symbol(symbol)
                if result:
                    l2_score = result.get("score", 0.0)
                    l2_metrics = result.get("metrics", {})
                    if result.get("direction_bias") == "bearish":
                        direction = "SHORT"
            except Exception as e:
                logger.debug(f"L2 scan failed for {symbol}: {e}")

        # Get institutional score if scorer available
        if self.institutional_scorer:
            try:
                result = await self.institutional_scorer.calculate_composite_score(
                    symbol
                )
                if result:
                    inst_score = result.get("composite_score", 0.0)
                    inst_metrics = result.get("components", {})
            except Exception as e:
                logger.debug(f"Institutional score failed for {symbol}: {e}")

        # Get current price
        if self.executor:
            try:
                ticker = await self.executor.fetch_ticker(symbol)
                if ticker:
                    price = float(ticker.get("last", 0) or ticker.get("lastPr", 0))
            except Exception:
                pass

        # Calculate composite confidence
        if l2_score > 0 and inst_score > 0:
            confidence = l2_score * 0.4 + inst_score * 0.6
        elif l2_score > 0:
            confidence = l2_score
        elif inst_score > 0:
            confidence = inst_score
        else:
            return None

        if confidence < 50.0:
            return None

        return SharedSignal(
            symbol=symbol,
            direction=direction,
            confidence=confidence,
            l2_score=l2_score,
            institutional_score=inst_score,
            price=price,
            l2_metrics=l2_metrics,
            inst_metrics=inst_metrics,
        )


def get_shared_signal_service() -> SharedSignalService:
    """Get the shared signal service singleton."""
    return SharedSignalService.get_instance()
