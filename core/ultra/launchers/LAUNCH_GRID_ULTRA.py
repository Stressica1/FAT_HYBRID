#!/usr/bin/env python3
"""
FATDOG Ultra Grid Trading - 15 High-Impact Improvements
Maximum profit and accuracy configuration
"""
import logging


import asyncio
import os
import sys
import signal
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(
    __file__
).parent.parent.parent.parent  # Go up from launchers/ultra/src to project root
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

    # Use absolute path to actual project root (where .env.local is located)
    actual_project_root = Path(
        __file__
    ).parent.parent.parent.parent  # Go up 4 levels to FATDOG_TRADING_SYSTEM

    env_files = [".env.local", ".env", ".env.production"]
    for env_file in env_files:
        env_path = actual_project_root / env_file
        if env_path.exists():
            load_dotenv(env_path)
            logger.info(f"✅ Loaded {env_file} from {actual_project_root}")
            return True

    logger.info(f"❌ No .env file found in {actual_project_root}")
    logger.info(f"   Checked: {[str(actual_project_root / f) for f in env_files]}")
    return False


async def run_ultra_grid():
    """Run the ultra-enhanced grid trader"""
    from src.ultra.worker.ultra_trader_modular import UltraTrader

    # Ultra-optimized configuration with all 15 improvements
    config = {
        # Core settings
        "symbol": None,  # Will be dynamically selected based on volatility and leverage
        "use_websocket": False,
        "leverage": 75,
        "leverage_min": 50,
        "max_coin_price": 50.0,
        "grid_mode": True,
        "grid_enabled": True,  # Enable actual grid trading
        # INSTITUTIONAL: Dynamic volatility-based grid
        "grid_spacing_atr": True,
        "grid_spacing_multiplier": 0.2,  # 0.2 ATR between levels
        "min_grid_spacing": 0.1,  # Minimum 0.1% spacing
        "max_grid_spacing": 1.0,  # Maximum 1.0% spacing
        "adaptive_grid_levels": True,  # Dynamic level count based on volatility
        "grid_order_size_pct": 0.6,  # 0.6% of balance per level (15% total for 5 levels)
        "grid_exponential_sizing": True,  # Use exponential sizing for better entries
        "grid_trailing_stop": True,  # Enable trailing stops on filled positions
        "grid_trailing_distance": 0.5,  # 0.5% trailing stop distance
        "grid_rebalance_threshold": 1.0,  # Rebalance if price moves 1%
        "scan_interval": 15,  # Faster scanning
        # Signal analysis settings
        "signal_analysis": True,  # Enable signal accuracy tracking
        "analysis_interval": 100,  # Analyze every 100 signals
        # L2 Orderbook Analysis Features (Institutional-Grade)
        "spoofing_detection": True,  # Detect fake walls
        "toxic_flow_analysis": True,  # Detect aggressive institutional flow
        "spread_dynamics": True,  # Monitor spread for volatility signals
        "orderbook_imbalance": True,  # Filter based on buy/sell pressure
        "liquidity_vacuum": True,  # Detect thin liquidity zones
        # INSTITUTIONAL: Kelly Criterion position sizing
        "use_kelly_sizing": True,
        "kelly_lookback": 500,  # Last 500 trades for Kelly calc
        "kelly_fraction": 0.25,  # Conservative 25% of full Kelly
        "max_kelly_multiplier": 3.0,  # Cap position at 3x Kelly
        # INSTITUTIONAL: Funding Rate Arbitrage
        "funding_arbitrage": True,
        "extreme_funding_threshold": 0.01,  # 1% funding = extreme
        "fade_extreme_funding": True,  # Short when funding > 1%
        "collect_funding": True,  # Hold positions to collect funding
        # INSTITUTIONAL: Inventory Risk Management
        "inventory_skew": True,
        "max_inventory_usd": 10000,  # Max net position
        "skew_intensity": 0.5,  # How aggressively to skew quotes
        "inventory_half_life": 300,  # 5 min inventory decay
        # INSTITUTIONAL: Tick-level execution
        "trade_at_spread_edges": True,
        "join_best_bid": True,  # Place limit orders at best bid
        "join_best_ask": True,  # Place limit orders at best ask
        "spread_capture_pct": 0.3,  # Capture 30% of spread
        # INSTITUTIONAL: Maker Rebate Optimization
        "prefer_maker_orders": True,
        "maker_fee_capture": True,
        "min_rebate_threshold": 0.0001,  # Only make if rebate > 0.01%
        "post_only_mode": True,  # Never cross the spread
        # IMPROVEMENT 11: Liquidity vacuum detection
        "detect_liquidity_vacuum": True,
        "vacuum_threshold": 0.3,
        # IMPROVEMENT 12: Dynamic leverage
        "dynamic_leverage": True,
        "min_leverage": 25,
        "max_leverage": 75,
        # INSTITUTIONAL: Order Flow Toxicity (VPIN/Kyle's Lambda)
        "vpin_calculation": True,
        "vpin_buckets": 50,  # 50 buckets for VPIN
        "vpin_threshold": 0.3,  # Trade when VPIN > 0.3
        "kyles_lambda": True,  # Calculate Kyle's Lambda
        # Existing settings
        # INSTITUTIONAL: Volatility-normalized targets (ATR-based)
        "atr_multiplier_tp": 0.5,  # 0.5 ATR take profit
        "atr_multiplier_sl": 1.5,  # 1.5 ATR stop loss
        "atr_lookback": 100,  # 100-period ATR
        "dynamic_atr": True,  # Update ATR in real-time
        "volatility_gap": 0.15,
        "max_capital_pct": 50.0,
        "position_size_pct": 10.0,
        "use_entry_optimizer": True,
        "aggressive_entries": True,
    }

    logger.info("🚀 Starting INSTITUTIONAL Grid Trader - ALPHA MAXIMIZATION MODE...")
    logger.info("\n📊 INSTITUTIONAL FEATURES:")
    logger.info("  🔥 Volatility-normalized targets (ATR-based, not fixed %)")
    logger.info("  💰 Kelly Criterion position sizing (mathematically optimal)")
    logger.info("  📈 Tick-level execution (bid/ask spread capture)")
    logger.info("  🧠 Order Flow Toxicity (VPIN/Kyle's Lambda)")
    logger.info("  💸 Funding Rate Arbitrage (fade extreme funding)")
    logger.info("  ⚖️  Inventory Risk Management (position-aware quoting)")
    logger.info("  🎯 Dynamic grid spacing (ATR-adjusted)")
    logger.info("  💸 Maker rebate optimization (post-only mode)")
    logger.info("  ⚡ Sub-second stagnation detection")
    logger.info("  🌊 L2 microstructure analysis")
    logger.info("  📊 Real-time volatility tracking")
    logger.info("  🎪 Market regime adaptation")
    logger.info("  🔄 Correlation filtering")
    logger.info("  ⏱️  Entry cooldown optimization")
    logger.info("  🛡️  Dynamic risk management")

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
            except Exception as e:
                # Log exchange close error but don't fail shutdown
                from ..core.error_handler import error_handler, ErrorSeverity

                error_handler.log_error(
                    e,
                    ErrorSeverity.WARNING,
                    {"action": "exchange_close", "trader": str(trader)},
                )


def main():
    """Main entry point"""
    if not load_env():
        sys.exit(1)

    logger.info("\n" + "╔" + "═" * 70 + "╗")
    logger.info("║" + " FATDOG ULTRA GRID - 15 HIGH-IMPACT IMPROVEMENTS ".center(70) + "║")
    logger.info("╚" + "═" * 70 + "╝")
    logger.info("\n⚡ MAXIMUM PROFIT & ACCURACY CONFIGURATION\n")

    asyncio.run(run_ultra_grid())


if __name__ == "__main__":
    main()
