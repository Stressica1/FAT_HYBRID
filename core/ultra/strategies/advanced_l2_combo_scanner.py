#!/usr/bin/env python3
"""
ADVANCED L2 COMBO SCANNER - ADAPTER TO COMPREHENSIVE SCANNER
============================================================

This file acts as an adapter to maintain backward compatibility
while using the new ComprehensiveL2Scanner under the hood.

The old AdvancedL2ComboScanner has been replaced with the more
powerful ComprehensiveL2Scanner that includes all metrics.
"""

import logging
from typing import Dict, List, Optional, Any
import asyncio
import time

# Comprehensive scanner deleted - use unified L2 scanner instead
from .l2_scanner import L2Scanner, L2Signal as ComprehensiveSignal

logger = logging.getLogger(__name__)


class L2ComboMetrics:
    """
    Data class for L2/L3 market metrics.

    This class provides compatibility with existing code that expects
    the old L2ComboMetrics structure.
    """

    def __init__(
        self,
        symbol: str,
        timestamp: float = None,
        bid_ask_spread: float = 0.0,
        order_flow_imbalance: float = 0.0,
        market_depth: float = 0.0,
        volume_weighted_price: float = 0.0,
        trade_intensity: float = 0.0,
        price_impact: float = 0.0,
        volatility: float = 0.0,
        momentum: float = 0.0,
        **kwargs,
    ):
        self.symbol = symbol
        self.timestamp = timestamp or time.time()
        self.bid_ask_spread = bid_ask_spread
        self.order_flow_imbalance = order_flow_imbalance
        self.market_depth = market_depth
        self.volume_weighted_price = volume_weighted_price
        self.trade_intensity = trade_intensity
        self.price_impact = price_impact
        self.volatility = volatility
        self.momentum = momentum

        # Add any additional attributes
        for key, value in kwargs.items():
            setattr(self, key, value)


class AdvancedL2ComboScanner(L2Scanner):
    """
    Adapter class that maintains the old interface while using
    the new ComprehensiveL2Scanner implementation.

    This ensures backward compatibility with existing code.
    """

    def __init__(self, config: Dict = None):
        """Initialize the scanner with configuration"""
        super().__init__(config)
        logger.info(
            "AdvancedL2ComboScanner initialized (using ComprehensiveL2Scanner backend)"
        )

    async def analyze_symbol(
        self,
        symbol: str,
        market_data: Dict,
        orderbook: Dict = None,
        trade_history: List[Dict] = None,
    ) -> Dict:
        """
        Analyze a symbol and return signal data.

        This method provides backward compatibility for code that expects
        the old analyze_symbol method signature.
        """
        # Use the new scan_symbol method
        signal = await self.scan_symbol(symbol, market_data, orderbook, trade_history)

        # Convert to old format if needed
        return {
            "symbol": signal.symbol,
            "signal_strength": signal.final_score,
            "direction": signal.direction,
            "confidence": signal.confidence,
            "timestamp": signal.timestamp,
            "is_valid": signal.is_valid,
            "metrics": {
                "institutional": signal.institutional_score,
                "order_flow": signal.order_flow_score,
                "microstructure": signal.microstructure_score,
                "volatility": signal.volatility_score,
                "momentum": signal.momentum_score,
                "risk": signal.risk_score,
                "execution": signal.execution_score,
                "alpha_decay": signal.alpha_decay_score,
            },
            "raw_signal": signal,  # Include full signal object for advanced usage
        }

    async def scan(
        self,
        symbols: List[str],
        market_data_dict: Dict[str, Dict],
        orderbook_dict: Dict[str, Dict] = None,
        trade_history_dict: Dict[str, List[Dict]] = None,
    ) -> List[Dict]:
        """
        Scan multiple symbols in parallel.

        Provides backward compatibility for batch scanning.
        """
        results = []

        # Create semaphore for concurrency control
        semaphore = asyncio.Semaphore(10)

        async def scan_single(symbol):
            async with semaphore:
                market_data = market_data_dict.get(symbol, {})
                orderbook = orderbook_dict.get(symbol) if orderbook_dict else None
                trade_history = (
                    trade_history_dict.get(symbol) if trade_history_dict else None
                )

                return await self.analyze_symbol(
                    symbol, market_data, orderbook, trade_history
                )

        # Run scans in parallel
        tasks = [scan_single(symbol) for symbol in symbols]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Filter out exceptions
        valid_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Error scanning {symbols[i]}: {result}")
                valid_results.append(
                    {
                        "symbol": symbols[i],
                        "signal_strength": 0,
                        "direction": "ERROR",
                        "confidence": 0,
                        "error": str(result),
                    }
                )
            else:
                valid_results.append(result)

        return valid_results

    def get_performance_stats(self) -> Dict:
        """Get performance statistics"""
        return super().get_performance_stats()

    def calculate_l2_metrics(
        self,
        symbol: str,
        market_data: Dict,
        orderbook: Dict = None,
        trade_history: List[Dict] = None,
    ) -> L2ComboMetrics:
        """
        Calculate L2 metrics in the old format for compatibility.

        This method extracts relevant metrics from the comprehensive scanner
        and returns them in the L2ComboMetrics format expected by legacy code.
        """
        # Extract basic metrics
        price = market_data.get("price", 0)
        volume = market_data.get("volume_24h", 0)
        change_24h = market_data.get("change_24h", 0)

        # Calculate order book metrics
        bid_ask_spread = 0.0
        market_depth = 0.0
        if orderbook:
            bids = orderbook.get("bids", [])
            asks = orderbook.get("asks", [])
            if bids and asks:
                bid_price = bids[0][0] if bids else 0
                ask_price = asks[0][0] if asks else 0
                if bid_price > 0 and ask_price > 0:
                    bid_ask_spread = (ask_price - bid_price) / bid_price
                    # Calculate depth (sum of top 10 levels)
                market_depth = sum(b[1] for b in bids[:10]) + sum(
                    a[1] for a in asks[:10]
                )

        # Calculate order flow imbalance
        order_flow_imbalance = 0.0
        if trade_history:
            buy_volume = sum(
                t.get("size", 0) for t in trade_history if t.get("side") == "buy"
            )
            sell_volume = sum(
                t.get("size", 0) for t in trade_history if t.get("side") == "sell"
            )
            total_volume = buy_volume + sell_volume
            if total_volume > 0:
                order_flow_imbalance = (buy_volume - sell_volume) / total_volume

        # Calculate other metrics
        trade_intensity = volume / 86400 if volume > 0 else 0  # Average per second
        price_impact = self._calculate_price_impact(market_data, orderbook or {}) / 100
        volatility = market_data.get("volatility", 0.02)
        momentum = change_24h

        # Create and return L2ComboMetrics object
        return L2ComboMetrics(
            symbol=symbol,
            bid_ask_spread=bid_ask_spread,
            order_flow_imbalance=order_flow_imbalance,
            market_depth=market_depth,
            volume_weighted_price=price,
            trade_intensity=trade_intensity,
            price_impact=price_impact,
            volatility=volatility,
            momentum=momentum,
        )


# For backward compatibility, also provide the old class name as an alias
L2ComboScanner = AdvancedL2ComboScanner


# Test function
async def test_adapter():
    """Test the adapter functionality"""
    scanner = AdvancedL2ComboScanner()

    # Sample data
    market_data = {
        "symbol": "BTC/USDT:USDT",
        "price": 50000,
        "volume_24h": 1000000000,
        "change_24h": 0.02,
        "price_history": [50000 * (1 + 0.001 * i) for i in range(100)],
        "returns_history": [0.001] * 99,
    }

    # Test analysis
    result = await scanner.analyze_symbol("BTC/USDT:USDT", market_data)

    logger.info("Adapter Test Results:")
    logger.info(f"Symbol: {result['symbol']}")
    logger.info(f"Signal Strength: {result['signal_strength']:.2f}")
    logger.info(f"Direction: {result['direction']}")
    logger.info(f"Confidence: {result['confidence']:.2f}")

    return result


if __name__ == "__main__":
    asyncio.run(test_adapter())
