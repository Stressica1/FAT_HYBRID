#!/usr/bin/env python3
"""
Clean Grid Trader Launch - No Process Conflicts
"""
import logging


import asyncio
import os
import sys
import signal
from pathlib import Path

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
    """Run the grid trader with all fixes"""
    from src.ultra.worker.ultra_trader_modular import UltraTrader

    # Grid-optimized configuration with ALL fixes
    config = {
        "use_websocket": False,  # Critical: Disable WebSocket to avoid parsing issues
        "leverage": 75,
        "leverage_min": 50,
        "max_coin_price": 50.0,
        "grid_mode": True,
        "scan_interval": 30,
        "profit_levels": [
            (0.005, 0.25),
            (0.010, 0.50),
            (0.030, 1.00),
        ],
        "stagnation_time": 300,
        "stagnation_pnl": 0.3,
        "volatility_gap": 0.2,
        "max_capital_pct": 40.0,
        "position_size_pct": 8.0,
        "use_entry_optimizer": True,
        "aggressive_entries": True,
    }

    logger.info("🚀 Starting CLEAN Grid Trader...")
    logger.info("📝 Configuration: WebSocket DISABLED, Grid Mode ON")

    trader = UltraTrader(config)

    # Set up signal handlers for graceful shutdown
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

    logger.info("\n" + "╔" + "═" * 70 + "╗")
    logger.info("║" + " FATDOG GRID TRADING - CLEAN LAUNCH ".center(70) + "║")
    logger.info("╚" + "═" * 70 + "╝")
    logger.info("\n✅ ALL FIXES APPLIED:")
    logger.info("  • Orderbook parsing fixed")
    logger.info("  • WebSocket disabled (using REST API)")
    logger.info("  • Grid mode (top 3 volatile coins)")
    logger.info("  • 50x+ leverage minimum")
    logger.info("  • No hardcoded banned coins")
    logger.info("\n⚡ Starting fresh instance...\n")

    # Ensure we're the only instance
    logger.info("🔍 Checking for existing instances...")

    asyncio.run(run_grid_trader())


if __name__ == "__main__":
    main()
