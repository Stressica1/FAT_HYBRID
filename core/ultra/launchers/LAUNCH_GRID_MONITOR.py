#!/usr/bin/env python3
"""
Launch Real-Time Grid Monitor
"""
import logging


import asyncio
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "src"))


async def main():
    from src.monitoring.realtime_grid_monitor import RealTimeGridMonitor

    # Get symbol from command line or use None for dynamic selection
    symbol = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] != "--summary" else None

    if symbol:
        logger.info(f"🚀 Starting Real-Time Grid Monitor for {symbol}...")
    else:
        logger.info("🚀 Starting Real-Time Grid Monitor with dynamic symbol selection...")

    logger.info("   Press Ctrl+C to stop monitoring")
    logger.info("   Use --summary for detailed report instead of live view\n")

    monitor = RealTimeGridMonitor(symbol or "")

    # Check command line args
    if len(sys.argv) > 1 and sys.argv[1] == "--summary":
        await monitor._load_latest_data()
        monitor.print_summary_report()
    else:
        await monitor.start_monitoring()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\n✅ Monitor stopped")
