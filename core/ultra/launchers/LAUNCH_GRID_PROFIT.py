#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                    FATDOG GRID TRADING SYSTEM - MAX PROFIT
                     High-Frequency Grid Reversals on Top Coins
═══════════════════════════════════════════════════════════════════════════════

GRID MODE CONFIGURATION:
- Trade ONLY top 3 most volatile coins (50x+ leverage, price ≤$50)
- Ultra-fast position switching (5min stagnation detection)
- Aggressive profit taking (0.5%/1%/3% levels)
- Maximum leverage utilization (50-75x)

USAGE:
  python LAUNCH_GRID_PROFIT.py
"""
import logging


import asyncio
import os
import sys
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

    # Try multiple .env files
    env_files = [".env.local", ".env", ".env.production"]
    for env_file in env_files:
        env_path = PROJECT_ROOT / env_file
        if env_path.exists():
            load_dotenv(env_path)
            logger.info(f"✅ Loaded {env_file}")
            return True

    logger.info("❌ No .env file found")
    return False


def print_banner():
    """Print grid trading banner"""
    logger.info("\n" + "╔" + "═" * 70 + "╗")
    logger.info("║" + " FATDOG GRID TRADING - MAX PROFIT MODE ".center(70) + "║")
    logger.info("╚" + "═" * 70 + "╝")
    logger.info("\n🔥 GRID CONFIGURATION:")
    logger.info("  • Top 3 most volatile coins ONLY")
    logger.info("  • 50x+ leverage requirement")
    logger.info("  • Price ≤ $50 filter")
    logger.info("  • 5-minute stagnation detection")
    logger.info("  • Aggressive profit scaling")
    logger.info("  • Real-time orderbook analysis")
    logger.info("\n⚡ READY FOR LIVE TRADING\n")


async def run_grid_trader():
    """Run the optimized grid trader"""
    from src.ultra.worker.ultra_trader_modular import UltraTrader

    # Grid-optimized configuration
    config = {
        # Core settings
        "use_websocket": True,  # Real-time orderbook
        "leverage": 75,  # Maximum leverage for grid profits
        # Grid-specific filters
        "leverage_min": 50,  # Strict 50x minimum
        "max_coin_price": 50.0,  # $50 price cap
        "grid_mode": True,  # Enable grid mode (top 3 coins)
        # Aggressive profit settings
        "profit_levels": [
            (0.005, 0.25),  # 0.5% -> take 25%
            (0.010, 0.50),  # 1.0% -> take 50%
            (0.030, 1.00),  # 3.0% -> take ALL
        ],
        # Fast switching
        "stagnation_time": 300,  # 5 minutes
        "stagnation_pnl": 0.3,  # 0.3% threshold
        "volatility_gap": 0.2,  # 20% gap for switching
        # High-frequency settings
        "scan_interval": 30,  # Scan every 30 seconds
        "order_check_interval": 5,  # Check orders every 5 seconds
        # Risk management
        "max_capital_pct": 40.0,  # 40% max deployed (keep buffer)
        "position_size_pct": 8.0,  # 8% per position (5 positions max)
        # Entry optimization
        "use_entry_optimizer": True,
        "aggressive_entries": True,  # More aggressive for grid
    }

    logger.info("🚀 Starting Grid Trader with MAX PROFIT configuration...")

    trader = UltraTrader(config)

    # Override top_coins to use only top 3 for grid mode
    if hasattr(trader, "top_coins"):
        trader.top_coins = trader.top_coins[:3]
        logger.info(f"📊 Grid Mode: Trading top {len(trader.top_coins)} coins only")

    await trader.start()


def main():
    """Main entry point"""
    if not load_env():
        sys.exit(1)

    print_banner()

    # Run grid trader
    asyncio.run(run_grid_trader())


if __name__ == "__main__":
    main()
