# -*- coding: utf-8 -*-
#!/usr/bin/env python3
"""
Ultra-FATDOG High-Performance Trading Launcher
===============================================

Maximum performance trading system utilizing all available optimizations:
- uvloop for 2-4x event loop speedup
- Connection pooling for API efficiency
- Batch WebSocket subscriptions
- Numba JIT for scoring calculations
- Async operations throughout
"""

import asyncio
import logging
import sys
import os
from pathlib import Path
from typing import Dict, List, Optional, Any
import time
import json

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

# Import optimized components
from ultra.utils.ultra_fast_event_loop import get_ultra_fast_loop, run_ultra_fast
from ultra.utils.optimized_http_client import get_bitget_client, BitgetAPIClient
from ultra.utils.batch_websocket_manager import get_batch_websocket_manager
from ultra.scoring.numba_scoring_engine import get_numba_engine
from ultra.strategies.hedge_trading_with_leverage import HedgeTradingManagerWithLeverage
from ultra.strategies.realtime_pnl_tracker import RealtimePnLTracker
from ultra.utils.leverage_manager import LeverageManager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("ultra_fatdog_performance.log")
    ]
)
logger = logging.getLogger(__name__)

class UltraFATDOGLauncher:
    """
    Ultra-high performance FATDOG trading launcher
    """

    def __init__(self, config_path: str = "config/ultra_fatdog_config.json"):
        """
        Initialize ultra-FATDOG launcher

        Args:
            config_path: Path to configuration file
        """
        self.config = self._load_config(config_path)
        self.performance_mode = self.config.get("performance_mode", "maximum")

        # Performance tracking
        self.start_time = time.time()
        self.performance_metrics = {
            "symbols_processed": 0,
            "scores_calculated": 0,
            "trades_executed": 0,
            "api_calls": 0,
            "websocket_messages": 0
        }

        # Component instances
        self.http_client: Optional[BitgetAPIClient] = None
        self.ws_manager = None
        self.scoring_engine = None
        self.hedge_manager = None
        self.pnl_tracker = None
        self.leverage_manager = None

        logger.info("🚀 Ultra-FATDOG Launcher initialized")
        logger.info(f"⚡ Performance mode: {self.performance_mode}")

    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """Load configuration from file"""
        default_config = {
            "performance_mode": "maximum",  # maximum, high, balanced
            "event_loop_policy": "auto",    # uvloop, asyncio, auto
            "max_connections": 100,
            "symbols_per_connection": 100,
            "numba_enabled": True,
            "batch_size": 50,
            "update_throttle_ms": 50,
            "leverage": {
                "min_required_leverage": 25,
                "use_dynamic_leverage": True,
                "confidence_threshold": 0.6,
                "max_leverage_cap": 125
            },
            "trading": {
                "hedge_enabled": True,
                "pullback_size_increase": 0.25,
                "max_hedge_ratio": 0.8,
                "default_position_size": 1000
            },
            "api": {
                "base_url": "https://api.bitget.com",
                "api_key": "",
                "secret_key": "",
                "passphrase": ""
            }
        }

        # Try to load from file
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r') as f:
                    file_config = json.load(f)
                    default_config.update(file_config)
            except Exception as e:
                logger.warning(f"⚠️ Failed to load config from {config_path}: {e}")
        else:
            # Create default config file
            os.makedirs(os.path.dirname(config_path), exist_ok=True)
            with open(config_path, 'w') as f:
                json.dump(default_config, f, indent=2)
            logger.info(f"📄 Created default config at {config_path}")

        return default_config

    async def initialize(self):
        """Initialize all optimized components"""
        logger.info("🔄 Initializing Ultra-FATDOG components...")

        # 1. Initialize ultra-fast event loop
        loop_manager = get_ultra_fast_loop(self.config["event_loop_policy"])
        logger.info(f"✅ Event loop: {loop_manager.policy}")

        # 2. Initialize optimized HTTP client with connection pooling
        self.http_client = await get_bitget_client({
            **self.config["api"],
            "max_connections": self.config["max_connections"],
            "max_per_host": 30,
            "connect_timeout": 5.0,
            "total_timeout": 30.0
        })
        logger.info(f"✅ HTTP client: {self.config['max_connections']} connections pooled")

        # 3. Initialize batch WebSocket manager
        self.ws_manager = await get_batch_websocket_manager({
            "max_connections": 5,
            "symbols_per_connection": self.config["symbols_per_connection"],
            "ping_interval": 20
        })
        logger.info(f"✅ WebSocket manager: {self.config['symbols_per_connection']} symbols/connection")

        # 4. Initialize Numba scoring engine
        if self.config["numba_enabled"]:
            self.scoring_engine = get_numba_engine()
            logger.info("✅ Numba scoring engine: JIT compiled")
        else:
            logger.info("⚠️ Numba disabled")

        # 5. Initialize leverage manager
        self.leverage_manager = LeverageManager(self.config["leverage"])
        await self.leverage_manager.fetch_leverage_limits()
        logger.info(f"✅ Leverage manager: {len(self.leverage_manager.get_filtered_symbols())} eligible symbols")

        # 6. Initialize hedge trading manager
        self.hedge_manager = HedgeTradingManagerWithLeverage(self.config)
        await self.hedge_manager.initialize()
        self.hedge_manager.set_websocket_manager(self.ws_manager)
        logger.info("✅ Hedge trading manager initialized")

        # 7. Initialize real-time P&L tracker
        self.pnl_tracker = RealtimePnLTracker({
            "update_throttle_ms": self.config["update_throttle_ms"],
            "max_history_size": 1000
        })
        logger.info(f"✅ P&L tracker: {self.config['update_throttle_ms']}ms throttle")

        # Setup WebSocket callbacks
        self.ws_manager.add_callback("ticker", self._on_ticker_update)

        logger.info("🎉 All Ultra-FATDOG components initialized!")

    async def _on_ticker_update(self, symbol: str, ticker_data: Dict[str, Any]):
        """Handle real-time ticker updates"""
        self.performance_metrics["websocket_messages"] += 1

        # Update P&L tracker
        if symbol in self.hedge_manager.active_hedges:
            await self.pnl_tracker.update_price(symbol, ticker_data["last_price"])

    async def scan_symbols(self, symbol_list: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """
        Scan symbols with maximum performance

        Args:
            symbol_list: List of symbols to scan (optional)

        Returns:
            List of scored symbols
        """
        logger.info("🔍 Starting high-performance symbol scan...")

        # Get symbols to scan
        if symbol_list is None:
            symbol_list = self.leverage_manager.get_filtered_symbols()[:150]

        logger.info(f"📊 Scanning {len(symbol_list)} symbols")

        # Batch API calls for efficiency
        batch_size = self.config["batch_size"]
        batches = [symbol_list[i:i + batch_size] for i in range(0, len(symbol_list), batch_size)]

        all_scores = []

        for batch in batches:
            # Batch fetch market data
            market_data_tasks = [
                self.http_client.get_ticker(symbol) for symbol in batch
            ]

            batch_results = await asyncio.gather(*market_data_tasks, return_exceptions=True)

            # Process batch
            for i, result in enumerate(batch_results):
                if isinstance(result, Exception):
                    logger.error(f"❌ Failed to fetch {batch[i]}: {result}")
                    continue

                self.performance_metrics["api_calls"] += 1

                # Extract data
                ticker = result.get("data", {})
                if not ticker:
                    continue

                # Calculate score using Numba if available
                if self.scoring_engine and self.config["numba_enabled"]:
                    score = await self._calculate_score_numba(ticker)
                else:
                    score = await self._calculate_score_standard(ticker)

                all_scores.append({
                    "symbol": batch[i],
                    "score": score,
                    "price": float(ticker.get("lastPr", 0)),
                    "volume": float(ticker.get("baseVol24h", 0)),
                    "change": float(ticker.get("change24h", 0))
                })

                self.performance_metrics["symbols_processed"] += 1

        # Sort by score
        all_scores.sort(key=lambda x: x["score"], reverse=True)

        logger.info(f"✅ Scan complete: {len(all_scores)} symbols scored")
        return all_scores

    async def _calculate_score_numba(self, ticker: Dict[str, Any]) -> float:
        """Calculate score using Numba optimization"""
        # Extract metrics
        max_leverage = 100.0  # Default
        volume = float(ticker.get("baseVol24h", 0))
        price = float(ticker.get("lastPr", 0))
        change = float(ticker.get("change24h", 0))

        # Calculate individual scores with Numba
        leverage_score = self.scoring_engine.calculate_leverage_score(max_leverage)
        volume_score = self.scoring_engine.calculate_volume_score(volume)
        volatility_score = self.scoring_engine.calculate_volatility_score([price * (1 + change/100), price])
        momentum_score = self.scoring_engine.calculate_momentum_score([price], [volume])

        # Composite score
        total_score, risk_adj = self.scoring_engine.calculate_composite_score({
            "leverage": leverage_score,
            "volume": volume_score,
            "volatility": volatility_score,
            "momentum": momentum_score,
            "liquidity": 0.7,
            "funding_rate": 0.6,
            "risk_reward": 0.5,
            "sentiment": 0.6,
            "technical": 0.5,
            "fundamental": 0.5
        })

        self.performance_metrics["scores_calculated"] += 1
        return float(risk_adj)

    async def _calculate_score_standard(self, ticker: Dict[str, Any]) -> float:
        """Calculate score using standard method"""
        # Simplified scoring for fallback
        volume = float(ticker.get("baseVol24h", 0))
        change = abs(float(ticker.get("change24h", 0)))

        # Simple score based on volume and price movement
        volume_score = min(1.0, volume / 10_000_000)  # $10M = 1.0
        momentum_score = min(1.0, change / 5.0)  # 5% = 1.0

        score = 0.6 * volume_score + 0.4 * momentum_score
        return score

    async def execute_trading_cycle(self, top_symbols: List[Dict[str, Any]]):
        """
        Execute trading cycle with top scored symbols

        Args:
            top_symbols: Top scored symbols from scan
        """
        logger.info("🔄 Executing high-performance trading cycle...")

        # Subscribe to top symbols for real-time data
        top_symbols_list = [s["symbol"] for s in top_symbols[:20]]
        await self.ws_manager.subscribe_batch(top_symbols_list, "ticker")

        # Analyze and trade
        for symbol_data in top_symbols[:10]:  # Top 10
            symbol = symbol_data["symbol"]
            score = symbol_data["score"]

            if score > 0.7:  # High confidence threshold
                # Simulate market data
                market_data = {
                    "price": symbol_data["price"],
                    "volume": symbol_data["volume"],
                    "rsi": 50  # Placeholder
                }

                # Execute hedge if eligible
                if self.leverage_manager.is_symbol_eligible(symbol):
                    result = await self.hedge_manager.analyze_and_execute_with_leverage(
                        symbol, market_data, 30, score
                    )

                    if result["action"] == "hedge_executed":
                        self.performance_metrics["trades_executed"] += 1
                        logger.info(f"🎯 Hedge executed: {symbol} @ {result['leverage']:.2f}x")

        logger.info(f"✅ Trading cycle complete: {self.performance_metrics['trades_executed']} trades")

    async def run_performance_test(self, duration: int = 60):
        """
        Run performance test

        Args:
            duration: Test duration in seconds
        """
        logger.info(f"🧪 Running performance test for {duration}s...")

        start_time = time.time()
        cycle_count = 0

        while time.time() - start_time < duration:
            # Scan symbols
            scored_symbols = await self.scan_symbols()

            # Execute trades
            await self.execute_trading_cycle(scored_symbols)

            cycle_count += 1

            # Brief pause
            await asyncio.sleep(1)

        # Calculate performance metrics
        elapsed = time.time() - start_time
        metrics = {
            "duration": elapsed,
            "cycles": cycle_count,
            "symbols_per_second": self.performance_metrics["symbols_processed"] / elapsed,
            "scores_per_second": self.performance_metrics["scores_calculated"] / elapsed,
            "api_calls_per_second": self.performance_metrics["api_calls"] / elapsed,
            "messages_per_second": self.performance_metrics["websocket_messages"] / elapsed,
            "trades_per_second": self.performance_metrics["trades_executed"] / elapsed
        }

        logger.info("📊 Performance Test Results:")
        for key, value in metrics.items():
            logger.info(f"   {key}: {value:.2f}")

        return metrics

    async def shutdown(self):
        """Shutdown all components"""
        logger.info("🔄 Shutting down Ultra-FATDOG...")

        if self.ws_manager:
            await self.ws_manager.shutdown()

        if self.http_client:
            await self.http_client.close()

        logger.info("✅ Ultra-FATDOG shutdown complete")

    def get_performance_summary(self) -> Dict[str, Any]:
        """Get performance summary"""
        uptime = time.time() - self.start_time

        summary = {
            "uptime": uptime,
            "performance_mode": self.performance_mode,
            "metrics": self.performance_metrics.copy(),
            "rates": {
                "symbols_per_second": self.performance_metrics["symbols_processed"] / uptime,
                "scores_per_second": self.performance_metrics["scores_calculated"] / uptime,
                "trades_per_second": self.performance_metrics["trades_executed"] / uptime
            }
        }

        # Add component metrics
        if self.http_client:
            summary["http_metrics"] = self.http_client.get_metrics()

        if self.ws_manager:
            summary["ws_metrics"] = self.ws_manager.get_metrics()

        return summary


async def main():
    """Main entry point"""
    logger.info("🚀 Starting Ultra-FATDOG High-Performance Trading System")

    # Create launcher
    launcher = UltraFATDOGLauncher()

    try:
        # Initialize
        await launcher.initialize()

        # Run performance test
        await launcher.run_performance_test(duration=60)

        # Print summary
        summary = launcher.get_performance_summary()
        logger.info("📊 Final Performance Summary:")
        logger.info(json.dumps(summary, indent=2))

    except KeyboardInterrupt:
        logger.info("⚠️ Interrupted by user")
    except Exception as e:
        logger.error(f"❌ Fatal error: {e}")
        raise
    finally:
        await launcher.shutdown()


if __name__ == "__main__":
    # Run with ultra-fast event loop
    run_ultra_fast(main(), policy="auto")
