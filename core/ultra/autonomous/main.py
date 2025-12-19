#!/usr/bin/env python3
"""
AUTONOMOUS TRADING SYSTEM - MAIN ENTRY POINT
=============================================

Start the complete autonomous trading ecosystem with:
- Central orchestrator managing all components
- Autonomous trader for 24/7 trading
- Real-time debugger monitoring all logs and files
- Continuous researcher analyzing markets and improving strategies
- Optimizer continuously improving system performance
- System monitor tracking health and resources
- Helper performing maintenance and support tasks

This system runs continuously, self-heals, self-improves, and operates autonomously.

USAGE:
    python src/ultra/autonomous/main.py [--config path/to/config.json]

FEATURES:
    - 24/7 operation with automatic restarts
    - Real-time error detection and recovery
    - Live debugging of all new files and code changes
    - Continuous market research and strategy improvement
    - Automatic performance optimization
    - System health monitoring and alerts
    - Self-healing capabilities
"""

import os
import sys
import asyncio
import signal
import argparse
import json
from pathlib import Path

# UTF-8 encoding enforcement
os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

project_root = Path(__file__).parent.parent.parent.parent

# Import from local autonomous package - use relative import to avoid loading src.ultra.__init__
import sys

sys.path.insert(0, str(project_root / "src" / "ultra" / "autonomous"))

from orchestrator import AutonomousOrchestrator, ComponentConfig, ComponentType

# Simple logger
import logging


class DebugSuite:
    """Simple logger wrapper"""

    def __init__(self, log_file, log_level="INFO", **kwargs):
        self.log_file = Path(project_root) / log_file
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger(log_file)
        self.logger.setLevel(getattr(logging, log_level))
        if not self.logger.handlers:
            fh = logging.FileHandler(str(self.log_file))
            ch = logging.StreamHandler()
            formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
            fh.setFormatter(formatter)
            ch.setFormatter(formatter)
            self.logger.addHandler(fh)
            self.logger.addHandler(ch)

    def start_logging(self):
        pass

    def info(self, msg):
        self.logger.info(msg)

    def warning(self, msg):
        self.logger.warning(msg)

    def error(self, msg):
        self.logger.error(msg)

    def debug(self, msg):
        self.logger.debug(msg)


# Initialize logging
debug = DebugSuite(log_file="autonomous_system.log", log_level="INFO")
debug.start_logging()


def load_config(config_path: Path) -> dict:
    """Load configuration from file with proper validation"""
    try:
        if not config_path:
            debug.warning("⚠️ No config path provided")
            return {}

        if not config_path.exists():
            debug.error(f"❌ Config file does not exist: {config_path}")
            return {}

        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)

        # Validate config structure
        if not isinstance(config, dict):
            debug.error(
                f"❌ Invalid config format in {config_path} - expected dict, got {type(config)}"
            )
            return {}

        debug.info(f"✅ Configuration loaded from {config_path}")
        return config

    except json.JSONDecodeError as e:
        debug.error(f"❌ Invalid JSON in config file {config_path}: {e}")
        return {}
    except Exception as e:
        debug.error(
            f"❌ Failed to load config from {config_path}: {type(e).__name__}: {e}"
        )
        return {}


def create_default_config() -> dict:
    """Create default system configuration"""
    return {
        "orchestrator": {
            "max_restarts": 5,
            "health_check_interval": 30,
        },
        "components": {
            "trader": {
                "enabled": True,
                "priority": 5,
                "auto_restart": True,
            },
            "debugger": {
                "enabled": True,
                "priority": 5,
                "auto_restart": True,
            },
            "monitor": {
                "enabled": True,
                "priority": 4,
                "auto_restart": True,
            },
            "researcher": {
                "enabled": True,
                "priority": 3,
                "auto_restart": True,
            },
            "optimizer": {
                "enabled": True,
                "priority": 3,
                "auto_restart": True,
            },
            "helper": {
                "enabled": True,
                "priority": 2,
                "auto_restart": True,
            },
        },
    }


async def main():
    """Main entry point for the autonomous trading system"""

    try:
        # Parse command line arguments
        parser = argparse.ArgumentParser(
            description="Autonomous Trading System - Complete 24/7 Trading Ecosystem",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="""
EXAMPLES:
  python src/ultra/autonomous/main.py                    # Start with default config
  python src/ultra/autonomous/main.py --config custom.json  # Start with custom config

SYSTEM COMPONENTS:
  - Orchestrator: Central coordinator managing all components
  - Trader:       24/7 automated trading with institutional signals
  - Debugger:     Real-time error detection and live debugging
  - Monitor:      System health and performance tracking
  - Researcher:   Market analysis and strategy improvement
  - Optimizer:    Continuous performance optimization
  - Helper:       Maintenance and support tasks

The system operates continuously, self-heals on errors, and improves over time.
""",
        )

        parser.add_argument(
            "--config", type=Path, help="Path to configuration file (JSON)"
        )

        parser.add_argument(
            "--disable",
            nargs="+",
            choices=[
                "trader",
                "debugger",
                "monitor",
                "researcher",
                "optimizer",
                "helper",
            ],
            help="Disable specific components",
        )

        args = parser.parse_args()

        # Load configuration
        if args.config:
            config = load_config(args.config)
            if not config:
                debug.warning(
                    f"⚠️ Failed to load config from {args.config}, using defaults"
                )
                config = create_default_config()
        else:
            config = create_default_config()

        # Create orchestrator
        debug.info("=" * 80)
        debug.info("🚀 AUTONOMOUS TRADING SYSTEM STARTING")
        debug.info("=" * 80)
    except Exception as e:
        debug.error(f"❌ Failed to initialize system: {e}")
        import traceback

        debug.error(traceback.format_exc())
        return

    orchestrator = AutonomousOrchestrator(config=config)

    # Register components based on configuration
    component_config = config.get("components", {})

    # Register Trader
    if component_config.get("trader", {}).get("enabled", True):
        if not args.disable or "trader" not in args.disable:
            orchestrator.register_component(
                ComponentConfig(
                    name="trader_main",
                    type=ComponentType.TRADER,
                    priority=component_config.get("trader", {}).get("priority", 5),
                    enabled=True,
                    auto_restart=component_config.get("trader", {}).get(
                        "auto_restart", True
                    ),
                )
            )
            debug.info("✅ Registered: Trader")

    # Register Debugger
    if component_config.get("debugger", {}).get("enabled", True):
        if not args.disable or "debugger" not in args.disable:
            orchestrator.register_component(
                ComponentConfig(
                    name="debugger_main",
                    type=ComponentType.DEBUGGER,
                    priority=component_config.get("debugger", {}).get("priority", 5),
                    enabled=True,
                    auto_restart=component_config.get("debugger", {}).get(
                        "auto_restart", True
                    ),
                )
            )
            debug.info("✅ Registered: Debugger")

    # Register Monitor
    if component_config.get("monitor", {}).get("enabled", True):
        if not args.disable or "monitor" not in args.disable:
            orchestrator.register_component(
                ComponentConfig(
                    name="monitor_main",
                    type=ComponentType.MONITOR,
                    priority=component_config.get("monitor", {}).get("priority", 4),
                    enabled=True,
                    auto_restart=component_config.get("monitor", {}).get(
                        "auto_restart", True
                    ),
                )
            )
            debug.info("✅ Registered: Monitor")

    # Register Researcher
    if component_config.get("researcher", {}).get("enabled", True):
        if not args.disable or "researcher" not in args.disable:
            orchestrator.register_component(
                ComponentConfig(
                    name="researcher_main",
                    type=ComponentType.RESEARCHER,
                    priority=component_config.get("researcher", {}).get("priority", 3),
                    enabled=True,
                    auto_restart=component_config.get("researcher", {}).get(
                        "auto_restart", True
                    ),
                )
            )
            debug.info("✅ Registered: Researcher")

    # Register Optimizer
    if component_config.get("optimizer", {}).get("enabled", True):
        if not args.disable or "optimizer" not in args.disable:
            orchestrator.register_component(
                ComponentConfig(
                    name="optimizer_main",
                    type=ComponentType.OPTIMIZER,
                    priority=component_config.get("optimizer", {}).get("priority", 3),
                    enabled=True,
                    auto_restart=component_config.get("optimizer", {}).get(
                        "auto_restart", True
                    ),
                )
            )
            debug.info("✅ Registered: Optimizer")

    # Register Helper
    if component_config.get("helper", {}).get("enabled", True):
        if not args.disable or "helper" not in args.disable:
            orchestrator.register_component(
                ComponentConfig(
                    name="helper_main",
                    type=ComponentType.HELPER,
                    priority=component_config.get("helper", {}).get("priority", 2),
                    enabled=True,
                    auto_restart=component_config.get("helper", {}).get(
                        "auto_restart", True
                    ),
                )
            )
            debug.info("✅ Registered: Helper")

    debug.info("=" * 80)

    # Setup signal handlers for graceful shutdown
    shutdown_event = asyncio.Event()

    def signal_handler(sig, frame):
        """Handle shutdown signals"""
        debug.info("\n🛑 Shutdown signal received, stopping system gracefully...")
        shutdown_event.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Start the orchestrator
    orchestrator_task = None
    try:
        # Start orchestrator in background
        orchestrator_task = asyncio.create_task(orchestrator.start())
        debug.info("[OK] Orchestrator started successfully")

        # Wait for shutdown signal
        debug.info("[RUNNING] System running - Press Ctrl+C to stop")
        await shutdown_event.wait()

        debug.info("[STOP] Shutdown signal received - stopping components...")

        # Stop orchestrator gracefully
        await orchestrator.stop()

        # Wait for orchestrator task to complete
        if orchestrator_task and not orchestrator_task.done():
            try:
                await asyncio.wait_for(orchestrator_task, timeout=30.0)
            except asyncio.TimeoutError:
                debug.warning(
                    "[WARNING] Orchestrator shutdown timeout - forcing cancellation"
                )
                orchestrator_task.cancel()
                try:
                    await orchestrator_task
                except asyncio.CancelledError:
                    pass
            except asyncio.CancelledError:
                pass

        debug.info("[OK] Autonomous Trading System stopped successfully")

    except KeyboardInterrupt:
        debug.info("\n[STOP] Keyboard interrupt received")
        if orchestrator_task and not orchestrator_task.done():
            orchestrator_task.cancel()
        await orchestrator.stop()
    except Exception as e:
        debug.error(f"[ERROR] Fatal error during system operation: {e}")
        import traceback

        debug.error(traceback.format_exc())
        if orchestrator_task and not orchestrator_task.done():
            orchestrator_task.cancel()
        try:
            await orchestrator.stop()
        except Exception as stop_error:
            debug.error(f"[ERROR] Error during emergency shutdown: {stop_error}")
    finally:
        debug.info("=" * 80)
        debug.info("[BYE] Autonomous Trading System shutdown complete")
        debug.info("=" * 80)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\n[BYE] Goodbye!")
    except Exception as e:
        logger.error(f"[ERROR] Fatal error: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)
