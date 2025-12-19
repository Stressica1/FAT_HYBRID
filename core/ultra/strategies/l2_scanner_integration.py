#!/usr/bin/env python3
"""
L2 SCANNER INTEGRATION LAYER
============================

Integrates the comprehensive L2 scanner with the existing FATDOG trading system.
Provides backward compatibility while adding all new metrics.

Author: FATDOG Trading System
Version: 1.0.0
"""

import asyncio
import logging
from typing import Dict, List, Optional, Any, Union
from datetime import datetime
import os
import sys
import aiohttp

# UTF-8 encoding enforcement
os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

logger = logging.getLogger(__name__)


class IntegratedL2Scanner:
    """
    Integration layer using the UNIFIED L2 scanner.
    Replaces all other scanners - only uses the optimized analyzer.
    """

    def __init__(
        self,
        config: Dict = None,
        use_comprehensive: bool = False,  # Deprecated - always false
        use_optimized: bool = True,  # Always use optimized
        websocket_manager=None,
    ):
        """
        Initialize the integrated scanner

        Args:
            config: Configuration dictionary
            use_comprehensive: Deprecated - always False now
            use_optimized: Always True - uses optimized analyzer
            websocket_manager: Optional BitgetWebSocketManager for real-time data
        """
        self.config = config or {}
        self.websocket_manager = websocket_manager

        # Initialize ONLY the unified L2 scanner
        from .l2_scanner import L2Scanner

        self.unified_scanner = L2Scanner(config)

        # Performance tracking
        self.scan_count = 0
        self.signal_count = 0

        logger.info(
            f"Integrated L2 Scanner initialized - using UNIFIED optimized scanner (websocket={websocket_manager is not None})"
        )

    def _init_scanners(self):
        """Initialize unified scanner only - others deleted"""
        # Only unified scanner is used now
        pass

    async def scan_symbol(
        self,
        symbol: str,
        market_data: Dict,
        orderbook: Dict = None,
        trade_history: List[Dict] = None,
        scan_mode: str = "unified",
    ) -> Dict[str, Any]:
        """
        Scan a symbol using the unified L2 scanner

        Args:
            symbol: Trading symbol
            market_data: Market data dictionary
            orderbook: Optional orderbook data (REQUIRED)
            trade_history: Optional trade history
            scan_mode: Always "unified" - other modes deprecated

        Returns:
            Dictionary containing scan results
        """
        self.scan_count += 1

        try:
            # Use ONLY the unified scanner
            logger.debug(f"Running unified L2 scanner for {symbol}")
            signal = await self.unified_scanner.scan_symbol(
                symbol, market_data, orderbook, trade_history
            )

            self.signal_count += 1

            # Return in expected format
            return {
                "symbol": symbol,
                "timestamp": datetime.now().isoformat(),
                "scan_mode": "unified",
                "unified_result": signal,
                "final_score": signal.final_score,
                "direction": signal.direction,
                "confidence": signal.confidence,
                "analysis_time_ms": signal.analysis_time_ms,
                "metrics": signal.metrics,
            }

        except Exception as e:
            logger.error(f"Scan failed for {symbol}: {e}")
            return {
                "symbol": symbol,
                "timestamp": datetime.now().isoformat(),
                "scan_mode": "unified",
                "error": str(e),
            }

    def _combine_signals(
        self, original_result: Dict, comprehensive_result: Any
    ) -> Dict[str, Any]:
        """
        Combine signals from both scanners

        Args:
            original_result: Result from original scanner
            comprehensive_result: Result from comprehensive scanner

        Returns:
            Combined signal dictionary
        """
        try:
            # Extract scores
            original_score = original_result.get("composite_score", 50)
            comprehensive_score = comprehensive_result.final_score

            # Weighted combination (can be adjusted)
            combined_score = original_score * 0.4 + comprehensive_score * 0.6

            # Determine direction (use comprehensive as it's more advanced)
            direction = comprehensive_result.direction

            # Calculate combined confidence
            original_confidence = original_result.get("confidence", 0.5)
            comprehensive_confidence = comprehensive_result.confidence
            combined_confidence = (original_confidence + comprehensive_confidence) / 2

            return {
                "combined_score": combined_score,
                "direction": direction,
                "confidence": combined_confidence,
                "original_score": original_score,
                "comprehensive_score": comprehensive_score,
                "recommendation": self._get_recommendation(
                    combined_score, direction, combined_confidence
                ),
            }

        except Exception as e:
            logger.error(f"Error combining signals: {e}")
            return {
                "combined_score": 50,
                "direction": "NEUTRAL",
                "confidence": 0,
                "error": str(e),
            }

    def _get_recommendation(
        self, score: float, direction: str, confidence: float
    ) -> str:
        """Get trading recommendation based on combined signal"""
        if confidence < 0.6:
            return "HOLD - Low confidence"

        if direction == "LONG" and score > 65:
            return "STRONG BUY"
        elif direction == "LONG" and score > 55:
            return "BUY"
        elif direction == "SHORT" and score < 35:
            return "STRONG SELL"
        elif direction == "SHORT" and score < 45:
            return "SELL"
        else:
            return "HOLD"

    async def scan_multiple_symbols(
        self, symbols: List[str], market_data_dict: Dict = None, scan_mode: str = "both"
    ) -> List[Dict]:
        """
        Scan multiple symbols using both scanners - PARALLEL processing

        Args:
            symbols: List of symbols to scan
            market_data_dict: Market data for each symbol
            scan_mode: "original", "comprehensive", or "both"

        Returns:
            List of scan results
        """
        import random

        # CRITICAL: Randomize symbol order so we don't always scan alphabetically
        symbols = list(symbols)  # Make a copy
        random.shuffle(symbols)

        results = []

        # PARALLEL SCANNING with batches
        # Reduced batch size since we now fetch orderbooks (rate limit friendly)
        batch_size = 10  # Scan 10 symbols at once to avoid rate limits

        async def scan_single_symbol(symbol: str) -> Dict:
            """Scan a single symbol and return result"""
            try:
                orderbook = None
                ticker = None
                recent_trades = None

                # Check websocket first for orderbook data
                if self.websocket_manager:
                    orderbook = self.websocket_manager.get_orderbook(symbol)
                    ticker = self.websocket_manager.get_ticker(symbol)
                    recent_trades = self.websocket_manager.get_recent_trades(
                        symbol, limit=50
                    )

                    # ONLY use websocket if we have BOTH orderbook AND ticker
                    if orderbook and ticker:
                        ws_market_data = {
                            "symbol": symbol,
                            "ticker": ticker,
                            "recent_trades": recent_trades,
                            "price": float(ticker.get("lastPr", 0)) if ticker else 0,
                            "volume_24h": (
                                float(ticker.get("baseVol24h", 0)) if ticker else 0
                            ),
                            "change_24h": (
                                float(ticker.get("changeUtc8", 0)) if ticker else 0
                            ),
                        }

                        result = await self.unified_scanner.scan_symbol(
                            symbol,
                            market_data=ws_market_data,
                            orderbook=orderbook,
                            trade_history=recent_trades,
                        )
                        return {
                            "symbol": symbol,
                            "comprehensive_result": result,
                            "data_source": "websocket",
                        }

                # Fall back to REST API - ALWAYS fetch orderbook since L2Scanner requires it
                market_data = (
                    market_data_dict.get(symbol, {}) if market_data_dict else {}
                )

                # Fetch ticker via REST if needed
                if not market_data.get("price"):
                    try:
                        # Use Bitget public API for ticker data (no auth needed)
                        url = f"https://api.bitget.com/api/v2/mix/market/tickers?productType=USDT-FUTURES"

                        async with aiohttp.ClientSession() as session:
                            async with session.get(url, timeout=5) as response:
                                if response.status == 200:
                                    data = await response.json()
                                    # Find the symbol in the response
                                    for ticker_data in data.get("data", []):
                                        if ticker_data.get("symbol") == symbol:
                                            market_data.update(
                                                {
                                                    "price": float(
                                                        ticker_data.get("lastPr", 0)
                                                    ),
                                                    "volume_24h": float(
                                                        ticker_data.get("baseVol24h", 0)
                                                    ),
                                                    "change_24h": float(
                                                        ticker_data.get("changeUtc8", 0)
                                                    ),
                                                    "change_1h": float(
                                                        ticker_data.get("changeUtc8", 0)
                                                    )
                                                    * 0.5,  # Estimate 1h change
                                                    "data_source": "rest_api",
                                                }
                                            )
                                            logger.debug(
                                                f"Fetched REST data for {symbol}: price={market_data['price']}"
                                            )
                                            break
                    except Exception as e:
                        logger.debug(f"REST API fallback failed for {symbol}: {e}")

                # Use unified scanner for REST fallback - MUST fetch orderbook
                if market_data:
                    # CRITICAL: L2Scanner REQUIRES orderbook data with bids/asks
                    orderbook_data = None
                    try:
                        # Fetch orderbook from Bitget REST API
                        ob_url = f"https://api.bitget.com/api/v2/mix/market/merge-depth?symbol={symbol}&productType=USDT-FUTURES&limit=20"
                        async with aiohttp.ClientSession() as session:
                            async with session.get(ob_url, timeout=5) as response:
                                if response.status == 200:
                                    ob_data = await response.json()
                                    if ob_data.get("code") == "00000" and ob_data.get("data"):
                                        raw_ob = ob_data["data"]
                                        # Convert to expected format
                                        orderbook_data = {
                                            "bids": [[float(b[0]), float(b[1])] for b in raw_ob.get("bids", [])[:20]],
                                            "asks": [[float(a[0]), float(a[1])] for a in raw_ob.get("asks", [])[:20]],
                                        }
                                        logger.debug(f"Fetched orderbook for {symbol}: {len(orderbook_data['bids'])} bids, {len(orderbook_data['asks'])} asks")
                    except Exception as e:
                        logger.debug(f"Orderbook fetch failed for {symbol}: {e}")

                    if orderbook_data and len(orderbook_data.get("bids", [])) >= 5:
                        result = await self.unified_scanner.scan_symbol(
                            symbol, market_data, orderbook=orderbook_data
                        )
                        return {
                            "symbol": symbol,
                            "comprehensive_result": result,
                            "data_source": "rest_with_orderbook",
                        }
                    else:
                        return {"symbol": symbol, "error": "no orderbook data available"}

                return {"symbol": symbol, "error": "no market data available"}

            except Exception as e:
                return {"symbol": symbol, "error": str(e)}

        # Process in parallel batches with rate limiting
        errors_count = 0
        success_count = 0
        for i in range(0, len(symbols), batch_size):
            batch = symbols[i : i + batch_size]
            batch_tasks = [scan_single_symbol(s) for s in batch]
            batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)

            for result in batch_results:
                if isinstance(result, Exception):
                    errors_count += 1
                    if errors_count <= 3:
                        print(f"[L2SCAN] Exception: {result}")
                elif isinstance(result, dict):
                    if "error" in result:
                        errors_count += 1
                        if errors_count <= 5:
                            print(
                                f"[L2SCAN] Error for {result.get('symbol', '?')}: {result.get('error', 'unknown')}"
                            )
                    else:
                        success_count += 1
                        results.append(result)

            # Log progress every 50 symbols
            if (i + batch_size) % 50 == 0:
                print(
                    f"[L2SCAN] Progress: {i + batch_size}/{len(symbols)} | Success: {success_count} | Errors: {errors_count}"
                )

            # Rate limit: small delay between batches to avoid API throttling
            if i + batch_size < len(symbols):
                await asyncio.sleep(0.1)  # 100ms between batches

        self.scan_count += len(results)
        logger.info(f"Parallel scan complete: {len(results)}/{len(symbols)} symbols")
        return results

    def get_top_signals(self, scan_results: List[Dict], top_n: int = 10) -> List[Dict]:
        """
        Get top N signals from scan results

        Args:
            scan_results: List of scan results
            top_n: Number of top signals to return

        Returns:
            List of top signals sorted by score
        """
        valid_results = []

        for result in scan_results:
            if "error" in result:
                continue

            # Use combined signal if available, otherwise comprehensive, then original
            if result.get("combined_signal"):
                score = result["combined_signal"]["combined_score"]
                direction = result["combined_signal"]["direction"]
                confidence = result["combined_signal"]["confidence"]
            elif result.get("comprehensive_result"):
                score = result["comprehensive_result"].final_score
                direction = result["comprehensive_result"].direction
                confidence = result["comprehensive_result"].confidence
            elif result.get("original_result"):
                score = result["original_result"].get("composite_score", 50)
                direction = result["original_result"].get("direction", "NEUTRAL")
                confidence = result["original_result"].get("confidence", 0.5)
            else:
                continue

            valid_results.append(
                {
                    "symbol": result["symbol"],
                    "score": score,
                    "direction": direction,
                    "confidence": confidence,
                    "timestamp": result["timestamp"],
                }
            )

        # Sort by score (descending) and confidence
        valid_results.sort(key=lambda x: (x["score"], x["confidence"]), reverse=True)

        return valid_results[:top_n]

    def get_performance_stats(self) -> Dict[str, Any]:
        """Get scanner performance statistics"""
        stats = {
            "scan_count": self.scan_count,
            "signal_count": self.signal_count,
            "scanners_loaded": {
                "original": self.original_scanner is not None,
                "comprehensive": self.comprehensive_scanner is not None,
            },
        }

        # Add comprehensive scanner stats if available
        if self.comprehensive_scanner:
            stats.update(self.comprehensive_scanner.get_performance_stats())

        return stats

    def update_config(self, new_config: Dict):
        """Update scanner configuration"""
        self.config.update(new_config)

        # Reinitialize scanners with new config
        self._init_scanners()

        logger.info("Scanner configuration updated")


# Backward compatibility wrapper
class AdvancedL2ComboScanner:
    """
    Backward compatibility wrapper that uses the integrated scanner
    but maintains the original interface
    """

    def __init__(self, config: Dict = None):
        """Initialize with backward compatibility"""
        self.integrated_scanner = IntegratedL2Scanner(
            config=config, use_comprehensive=True
        )

    async def scan_symbol(
        self,
        symbol: str,
        market_data: Dict,
        orderbook: Dict = None,
        trade_history: List[Dict] = None,
    ) -> Dict[str, Any]:
        """
        Scan symbol using integrated approach, return original format
        """
        # Use comprehensive mode for best results
        result = await self.integrated_scanner.scan_symbol(
            symbol, market_data, orderbook, trade_history, scan_mode="comprehensive"
        )

        # Convert to original format for backward compatibility
        if result.get("comprehensive_result"):
            comp = result["comprehensive_result"]

            return {
                "symbol": symbol,
                "composite_score": comp.final_score,
                "direction": comp.direction,
                "confidence": comp.confidence,
                "timestamp": result["timestamp"],
                "metrics": {
                    "institutional": comp.institutional_score,
                    "order_flow": comp.order_flow_score,
                    "microstructure": comp.microstructure_score,
                    "volatility": comp.volatility_score,
                    "momentum": comp.momentum_score,
                    "risk": comp.risk_score,
                    "execution": comp.execution_score,
                    "alpha_decay": comp.alpha_decay_score,
                },
                "detailed_metrics": [
                    {
                        "name": m.name,
                        "score": m.score,
                        "category": m.category.value,
                        "confidence": m.confidence,
                        "weight": m.weight,
                    }
                    for m in comp.metrics
                ],
            }
        else:
            # Return error result
            return {
                "symbol": symbol,
                "composite_score": 50,
                "direction": "NEUTRAL",
                "confidence": 0,
                "error": result.get("error", "Unknown error"),
            }


# Factory function for easy instantiation
def create_l2_scanner(
    config: Dict = None, mode: str = "integrated"
) -> Union[IntegratedL2Scanner, AdvancedL2ComboScanner]:
    """
    Factory function to create the appropriate L2 scanner

    Args:
        config: Configuration dictionary
        mode: "integrated", "comprehensive", or "backward"

    Returns:
        Appropriate scanner instance
    """
    if mode == "integrated":
        return IntegratedL2Scanner(config=config, use_comprehensive=True)
    elif mode == "comprehensive":
        # Comprehensive scanner deleted - use unified instead
        from .l2_scanner import L2Scanner

        return L2Scanner(config)
    elif mode == "backward":
        return AdvancedL2ComboScanner(config)
    else:
        raise ValueError(f"Unknown mode: {mode}")


# Test function
async def test_integration():
    """Test the integrated scanner"""
    # Create integrated scanner
    scanner = IntegratedL2Scanner(use_comprehensive=True)

    # Sample data
    market_data = {
        "symbol": "BTC/USDT:USDT",
        "price": 50000,
        "volume_24h": 1000000000,
        "change_24h": 0.02,
        "funding_velocity": 0.0001,
        "oi_delta_1h": 0.05,
        "cascade_probability": 0.3,
    }

    orderbook = {
        "bids": [[49990, 100], [49980, 200]],
        "asks": [[50010, 100], [50020, 200]],
    }

    # Test single scan
    logger.info("Testing single symbol scan...")
    result = await scanner.scan_symbol(
        "BTC/USDT:USDT", market_data, orderbook, scan_mode="comprehensive"
    )

    if result.get("comprehensive_result"):
        comp = result["comprehensive_result"]
        logger.info(f"Symbol: {comp.symbol}")
        logger.info(f"Score: {comp.final_score:.2f}")
        logger.info(f"Direction: {comp.direction}")
        logger.info(f"Confidence: {comp.confidence:.2f}")

    # Test multiple symbols
    logger.info("\nTesting multiple symbols...")
    symbols = ["BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT"]
    market_data_dict = {s: market_data for s in symbols}

    results = await scanner.scan_multiple_symbols(symbols, market_data_dict)

    # Get top signals
    top_signals = scanner.get_top_signals(results, top_n=3)

    logger.info("\nTop 3 Signals:")
    for i, signal in enumerate(top_signals, 1):
        logger.info(
            f"{i}. {signal['symbol']}: {signal['score']:.2f} ({signal['direction']})"
        )

    # Performance stats
    logger.info("\nPerformance Stats:")
    stats = scanner.get_performance_stats()
    for k, v in stats.items():
        logger.info(f"  {k}: {v}")


if __name__ == "__main__":
    asyncio.run(test_integration())
