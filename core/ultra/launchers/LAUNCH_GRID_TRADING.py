#!/usr/bin/env python3
"""
FATDOG Grid Trading - Actual Grid Implementation
Places multiple buy/sell orders at different price levels
"""

import asyncio
import os
import sys
import signal
import logging
from pathlib import Path

# Suppress CCXT aiohttp warnings (they're internal to the library)
logging.getLogger("aiohttp").setLevel(logging.CRITICAL)
logging.getLogger("aiohttp.access").setLevel(logging.CRITICAL)

# Add project root to path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))

# Fix encoding on Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    os.environ["PYTHONIOENCODING"] = "utf-8"


def load_env() -> bool:
    """Load environment variables"""
    from dotenv import load_dotenv

    env_files = [".env.local", ".env", ".env.production"]
    for env_file in env_files:
        env_path = PROJECT_ROOT / env_file
        if env_path.exists():
            load_dotenv(env_path)
            logger.info(f"✅ Loaded {env_file}")
            return True

    logger.info("❌ No .env file found")
    return False


async def run_grid_trader():
    """Run the actual grid trader"""
    from src.ultra.worker.ultra_trader_modular import UltraTrader

    # Grid trading configuration
    config = {
        # Core settings
        "use_websocket": True,  # Enable WebSocket for real-time grid trading
        "leverage": 50,
        "leverage_min": 50,
        "max_coin_price": 50.0,
        "grid_mode": True,
        # ACTUAL GRID TRADING SETTINGS
        "grid_enabled": True,
        "grid_levels": 5,  # 5 levels above and below
        "grid_spacing_pct": 0.5,  # 0.5% spacing
        "grid_order_size_pct": 2.0,  # 2% per level
        "grid_rebalance_threshold": 1.0,  # Rebalance at 1% move
        # Scanner settings
        "scan_interval": 30,
        # Position management
        "position_size_pct": 10.0,
        "max_capital_pct": 50.0,
        "min_notional": 15.0,
        # Entry filters
        "min_imbalance": 8.0,  # Lower for grid
        "max_spread_pct": 0.5,
        # Risk management
        "stop_loss": -0.02,
        "use_ml_tpsl": True,
        # Performance
        "cache_ttl": 30.0,
        "max_concurrent_requests": 2,
    }

    logger.info("\n" + "╔" + "═" * 70 + "╗")
    logger.info("║" + " FATDOG ACTUAL GRID TRADING SYSTEM ".center(70) + "║")
    logger.info("╚" + "═" * 70 + "╝")
    logger.info("\n🎯 GRID TRADING FEATURES:")
    logger.info("  ✓ Multiple buy orders below current price")
    logger.info("  ✓ Multiple sell orders above current price")
    logger.info("  ✓ Automatic order replacement on fills")
    logger.info("  ✓ Dynamic grid rebalancing")
    logger.info("  ✓ 5 levels at 0.5% intervals")
    logger.info("  ✓ 2% position size per level")
    logger.info("\n⚡ GRID CONFIGURATION:")
    logger.info(f"  • Grid Levels: {config['grid_levels']} above/below")
    logger.info(f"  • Spacing: {config['grid_spacing_pct']}%")
    logger.info(f"  • Order Size: {config['grid_order_size_pct']}% per level")
    logger.info(f"  • Rebalance: {config['grid_rebalance_threshold']}% price move")
    logger.info()

    trader = UltraTrader(config)

    # Set up signal handlers
    def signal_handler(sig, frame):
        logger.info("\n⚠️ Shutdown signal received, stopping trader...")
        trader.running = False

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        await trader.start()
    except KeyboardInterrupt:
        logger.info("\n⚠️ Keyboard interrupt, shutting down...")
        trader.running = False
    finally:
        if hasattr(trader, "exchange") and trader.exchange:
            try:
                await trader.exchange.close()
            except:
                pass


def main():
    """Main entry point"""
    if not load_env():
        sys.exit(1)

    asyncio.run(run_grid_trader())


if __name__ == "__main__":
    main()
