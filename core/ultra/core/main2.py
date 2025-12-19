#!/usr/bin/env python3
"""

# Load environment variables from root directory
try:
    from dotenv import load_dotenv
    from pathlib import Path
    project_root = Path(__file__).parent
    while not (project_root / '.env.local').exists() and not (project_root / '.env').exists() and project_root != project_root.parent:
        project_root = project_root.parent

    env_local_path = project_root / '.env.local'
    env_path = project_root / '.env'

    if env_local_path.exists():
        load_dotenv(dotenv_path=env_local_path, override=True)
    elif env_path.exists():
        load_dotenv(dotenv_path=env_path, override=True)
except ImportError:
    pass  # dotenv not available, continue with system env vars

🎯 MAIN2 INSTITUTIONAL TRADING SYSTEM - ENTRY POINT
==================================================

Unified entry point for the MAIN2 Institutional Trading System.
Routes to appropriate orchestrator based on command line arguments.

ARCHITECTURE:
- Orchestrator: Manages service lifecycle and coordination
- Worker: Executes real-time trading and analysis
- MCP Servers: Handle communication and monitoring

# USAGE:
#     python main2.py [command] [options]
#
# COMMANDS:
#     orchestrate    Start MCP orchestrator (default)
#     worker         Start trading worker directly
#     status         Show system status
#     validate       Validate directory structure
#     test           Run system tests
#
# EXAMPLES:
#     python main2.py              # Start orchestrator
#     python main2.py --paper      # Start with paper trading
#     python main2.py status       # Show system status
#     python main2.py validate     # Validate structure
#     python main2.py test         # Run system tests
#     python main2.py worker       # Start worker directly
"""

from __future__ import annotations

import os

os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"

import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import asyncio
import logging
from pathlib import Path

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - 🎯 MAIN2 - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def main():
    """Main entry point - route to appropriate component"""
    import argparse

    parser = argparse.ArgumentParser(
        description="MAIN2 Institutional Trading System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
EXAMPLES:
  python main2.py              # Start MCP orchestrator
  python main2.py --paper      # Start with paper trading
  python main2.py status       # Show system status
  python main2.py validate     # Validate directory structure
  python main2.py test         # Run system tests
  python main2.py worker       # Start worker directly
""",
    )

    parser.add_argument(
        "command",
        nargs="?",
        default="orchestrate",
        choices=["orchestrate", "worker", "status", "validate", "test", "live-ultra"],
        help="Command to execute (default: orchestrate)",
    )

    parser.add_argument(
        "--paper",
        action="store_true",
        help="Enable paper trading mode (safe testing)",
    )

    parser.add_argument(
        "--no-execute",
        action="store_true",
        help="Disable real trade execution (signal generation only)",
    )

    parser.add_argument(
        "--symbols",
        nargs="+",
        help="Trading symbols to monitor (defaults to watchlist)",
    )

    args = parser.parse_args()

    # Route to appropriate component
    if args.command == "orchestrate":
        # Import and run orchestrator
        try:
            from orchestrator.mcp_orchestrator import main as orchestrator_main

            sys.argv = ["mcp_orchestrator.py"] + (
                ["--start-services"]
                if not any(x in sys.argv for x in ["--status", "--validate", "--test"])
                else sys.argv[1:]
            )
            orchestrator_main()
        except ImportError as e:
            logger.error(f"❌ Cannot import orchestrator: {e}")
            logger.error("Please ensure orchestrator/ directory structure is correct")
            sys.exit(1)

    elif args.command == "worker":
        # Import and run worker
        try:
            from worker.multi_account_worker import main as worker_main

            # Pass worker-specific arguments
            import sys

            worker_args = ["multi_account_worker.py"]
            if args.paper:
                worker_args.extend(["--paper-trading"])
            if not args.no_execute:
                worker_args.extend(["--execute-trades", "false"])
            sys.argv = worker_args
            asyncio.run(worker_main())
        except ImportError as e:
            logger.error(f"❌ Cannot import worker: {e}")
            logger.error("Please ensure worker/ directory structure is correct")
            sys.exit(1)

    elif args.command == "status":
        # Show system status via orchestrator
        try:
            from orchestrator.mcp_orchestrator import main as orchestrator_main
            import sys

            sys.argv = ["mcp_orchestrator.py", "--status"]
            orchestrator_main()
        except ImportError as e:
            logger.error(f"❌ Cannot import orchestrator: {e}")
            logger.error("Please ensure orchestrator/ directory structure is correct")
            sys.exit(1)

    elif args.command == "validate":
        # Validate directory structure
        try:
            from orchestrator.mcp_orchestrator import main as orchestrator_main
            import sys

            sys.argv = ["mcp_orchestrator.py", "--validate"]
            orchestrator_main()
        except ImportError as e:
            logger.error(f"❌ Cannot import orchestrator: {e}")
            logger.error("Please ensure orchestrator/ directory structure is correct")
            sys.exit(1)

    elif args.command == "test":
        # Run system tests
        try:
            from orchestrator.mcp_orchestrator import main as orchestrator_main
            import sys

            sys.argv = ["mcp_orchestrator.py", "--test"]
            orchestrator_main()
        except ImportError as e:
            logger.error(f"❌ Cannot import orchestrator: {e}")
            logger.error("Please ensure orchestrator/ directory structure is correct")
            sys.exit(1)

    elif args.command == "live-ultra":
        # Run live ultra regular bot with REAL TRADING
        try:
            # Add current directory to path for imports
            import os

            sys.path.insert(0, os.getcwd())
            from src.ultra.core.run_citadel_ultra_bot import run_main

            run_main()
        except ImportError as e:
            logger.error(f"❌ Cannot import live ultra bot: {e}")
            logger.error("Please ensure run_citadel_ultra_bot.py is available")
            sys.exit(1)


if __name__ == "__main__":
    main()
