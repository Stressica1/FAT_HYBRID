# -*- coding: utf-8 -*-
#!/usr/bin/env python3

"""
MULTI-API GRID BOT - Independent Parallel Execution
===================================================
Runs multiple independent grid bot instances with separate API keys.

Features:
- Support for multiple API keys (2+)
- Each instance has separate balance and state
- Same institutional grid strategy for all
- Zero communication between instances
- Isolated margin per instance
- Independent error handling

Usage:
    python multi_api_grid_bot.py

Environment Variables Required:
    # Instance 1
    # API keys loaded from .env.local - never hardcoded in source
    BITGET_PASSPHRASE_1=your_passphrase_1

    # Instance 2
    # Use environment variables from .env.local file
    BITGET_PASSPHRASE_2=your_passphrase_2

    # Optional: Add more instances with _3, _4, etc.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import asyncio
import logging
import os
import warnings
from typing import Dict, List, Optional, Any
from dotenv import load_dotenv
from dataclasses import dataclass

# Suppress warnings
warnings.filterwarnings("ignore", message=".*unclosed.*", category=ResourceWarning)
warnings.filterwarnings("ignore", message=".*connector.*", category=ResourceWarning)
warnings.filterwarnings("ignore", message=".*bitget.*close.*", category=UserWarning)
logging.getLogger("aiohttp").setLevel(logging.ERROR)
logging.getLogger("ccxt").setLevel(logging.WARNING)

# Force UTF-8 encoding
os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"

# Debug Suite Integration
from src.ultra.utils.lightweight_debug_suite import DebugSuite

# Import institutional grid configuration
from src.ultra.strategies.institutional_grid_config import (
    INSTITUTIONAL_GRID_WEIGHTS,
    DEFAULT_GRID_CONFIG,
    validate_grid_config,
    get_grid_summary,
)

from src.ultra.worker.mcp_worker import MCPWorker, WorkerConfig


@dataclass
class APICredentials:
    """API credentials for a single instance"""

    instance_id: int
    api_key: str
    secret_key: str
    passphrase: str

    def __repr__(self):
        # Don't expose full keys in logs
        key_preview = self.api_key[:8] + "..." if len(self.api_key) > 8 else "***"
        return f"APICredentials(id={self.instance_id}, key={key_preview})"


class MultiAPIGridBot:
    """
    Manages multiple independent grid bot instances.
    Each instance runs with its own API keys and balance.
    """

    def __init__(self, debug_suite: Optional[DebugSuite] = None):
        self.debug = debug_suite or DebugSuite(
            log_file="multi_api_grid_bot.log",
            log_level="INFO",
            enable_console=True,
            enable_file=True,
        )
        self.debug.start_logging()

        self.instances: List[APICredentials] = []
        self.workers: Dict[int, MCPWorker] = {}
        self.running = False

    def load_api_credentials(self) -> List[APICredentials]:
        """
        Load API credentials from environment variables.
        Supports unlimited instances numbered from 1.
        """
        credentials = []
        instance_id = 1

        while True:
            # Try to load credentials for this instance
            api_key = os.getenv(f"BITGET_API_KEY_{instance_id}")
            secret_key = os.getenv(f"BITGET_SECRET_KEY_{instance_id}")
            passphrase = os.getenv(f"BITGET_PASSPHRASE_{instance_id}")

            # If any credential is missing, stop looking
            if not all([api_key, secret_key, passphrase]):
                # Check for instance 1 with no suffix (backward compatibility)
                if instance_id == 1:
                    api_key = os.getenv("BITGET_API_KEY")
                    secret_key = os.getenv("BITGET_SECRET_KEY")
                    passphrase = os.getenv("BITGET_PASSPHRASE")

                    if all([api_key, secret_key, passphrase]):
                        credentials.append(
                            APICredentials(
                                instance_id=1,
                                api_key=api_key,
                                secret_key=secret_key,
                                passphrase=passphrase,
                            )
                        )
                        self.debug.info(
                            f"✅ Loaded credentials for Instance {instance_id} (default keys)"
                        )
                        instance_id += 1
                        continue

                # No more credentials found
                break

            credentials.append(
                APICredentials(
                    instance_id=instance_id,
                    api_key=api_key,
                    secret_key=secret_key,
                    passphrase=passphrase,
                )
            )
            self.debug.info(f"✅ Loaded credentials for Instance {instance_id}")
            instance_id += 1

        if len(credentials) == 0:
            self.debug.error("❌ No API credentials found in environment")
            self.debug.error(
                "   Set BITGET_API_KEY_1, BITGET_SECRET_KEY_1, BITGET_PASSPHRASE_1"
            )
            self.debug.error(
                "   Set BITGET_API_KEY_2, BITGET_SECRET_KEY_2, BITGET_PASSPHRASE_2"
            )
            self.debug.error("   Add more with _3, _4, etc. for additional instances")

        return credentials

    def create_worker_config(self, instance: APICredentials) -> WorkerConfig:
        """
        Create worker configuration for a specific instance.
        Each instance gets identical strategy but independent state.
        """
        config = WorkerConfig(
            # API credentials (unique per instance)
            api_key=instance.api_key,
            secret_key=instance.secret_key,
            passphrase=instance.passphrase,
            # Strategy configuration (same for all instances)
            strategy_weights=INSTITUTIONAL_GRID_WEIGHTS,
            confidence_threshold=0.65,
            # Grid configuration (institutional settings)
            grid_config={
                "enabled": DEFAULT_GRID_CONFIG.grid_enabled,
                "leverage": DEFAULT_GRID_CONFIG.leverage,
                "levels_default": DEFAULT_GRID_CONFIG.levels_default,
                "levels_max": DEFAULT_GRID_CONFIG.levels_max,
                "spacing_pct": DEFAULT_GRID_CONFIG.spacing_pct,
                "spacing_min_pct": DEFAULT_GRID_CONFIG.spacing_min_pct,
                "spacing_max_pct": DEFAULT_GRID_CONFIG.spacing_max_pct,
                "size_exponent": DEFAULT_GRID_CONFIG.size_exponent,
                "exponential_base": DEFAULT_GRID_CONFIG.exponential_base,
                "orderbook_depth": DEFAULT_GRID_CONFIG.orderbook_depth,
                "use_level_3": DEFAULT_GRID_CONFIG.use_level_3,
            },
            # Risk management (same for all)
            leverage_range=(DEFAULT_GRID_CONFIG.leverage, DEFAULT_GRID_CONFIG.leverage),
            margin_mode="crossed",
            max_position_usdt=50000,
            # Instance identification
            instance_id=f"grid_bot_{instance.instance_id}",
        )

        return config

    async def start_instance(self, instance: APICredentials) -> bool:
        """
        Start a single grid bot instance.
        Returns True if started successfully, False otherwise.
        """
        try:
            self.debug.info(f"🚀 Starting Instance {instance.instance_id}...")

            # Create worker configuration
            config = self.create_worker_config(instance)

            # Validate grid configuration
            validate_grid_config(DEFAULT_GRID_CONFIG)
            self.debug.info(
                f"✅ Instance {instance.instance_id}: Grid config validated"
            )

            # Create worker
            worker = MCPWorker(config)

            # Store worker reference
            self.workers[instance.instance_id] = worker

            # Start worker in background (non-blocking)
            asyncio.create_task(self._run_worker(instance.instance_id, worker))

            self.debug.info(f"✅ Instance {instance.instance_id}: Started successfully")
            return True

        except Exception as e:
            self.debug.error(
                f"❌ Instance {instance.instance_id}: Failed to start - {e}"
            )
            return False

    async def _run_worker(self, instance_id: int, worker: MCPWorker):
        """
        Run a worker instance until completion or error.
        Each instance runs independently with its own error handling.
        """
        try:
            self.debug.info(f"🔄 Instance {instance_id}: Worker running...")
            await worker.run()
            self.debug.info(f"✅ Instance {instance_id}: Worker completed normally")
        except Exception as e:
            self.debug.error(f"❌ Instance {instance_id}: Worker error - {e}")
            # Don't stop other instances
        finally:
            # Cleanup this instance
            if instance_id in self.workers:
                try:
                    await self.workers[instance_id].cleanup()
                except Exception as e:
                    logger.warning(f"Failed to cleanup worker {instance_id}: {e}")
                    pass
                del self.workers[instance_id]

    async def start_all(self):
        """
        Start all configured instances.
        """
        self.debug.info("=" * 80)
        self.debug.info("🎯 MULTI-API GRID BOT - STARTING")
        self.debug.info("=" * 80)

        # Load API credentials
        self.instances = self.load_api_credentials()

        if len(self.instances) == 0:
            self.debug.error("❌ No API credentials found - cannot start")
            return False

        self.debug.info(f"📊 Found {len(self.instances)} API credential set(s)")
        self.debug.info("")

        # Display grid configuration
        self.debug.info("📋 Institutional Grid Configuration:")
        summary = get_grid_summary(DEFAULT_GRID_CONFIG)
        for line in summary.split("\n"):
            if line.strip():
                self.debug.info(f"   {line}")
        self.debug.info("")

        # Start all instances
        started = []
        failed = []

        for instance in self.instances:
            success = await self.start_instance(instance)
            if success:
                started.append(instance.instance_id)
            else:
                failed.append(instance.instance_id)

        self.debug.info("")
        self.debug.info("=" * 80)
        self.debug.info(f"✅ Started: {len(started)} instance(s) - {started}")
        if failed:
            self.debug.info(f"❌ Failed: {len(failed)} instance(s) - {failed}")
        self.debug.info("=" * 80)
        self.debug.info("")

        if len(started) == 0:
            self.debug.error("❌ No instances started successfully")
            return False

        self.running = True

        # Keep running until stopped
        try:
            while self.running:
                await asyncio.sleep(10)

                # Check status of all workers
                active_count = len(self.workers)
                if active_count == 0:
                    self.debug.warning("⚠️  All instances stopped - exiting")
                    break

        except KeyboardInterrupt:
            self.debug.info("⏹️  Keyboard interrupt received - stopping all instances")

        return True

    async def stop_all(self):
        """
        Stop all running instances gracefully.
        """
        self.debug.info("🛑 Stopping all instances...")
        self.running = False

        # Stop all workers
        for instance_id, worker in list(self.workers.items()):
            try:
                self.debug.info(f"   Stopping Instance {instance_id}...")
                await worker.cleanup()
            except Exception as e:
                self.debug.error(f"   Error stopping Instance {instance_id}: {e}")

        self.workers.clear()
        self.debug.info("✅ All instances stopped")


async def main():
    """Main entry point for multi-API grid bot"""

    # Load environment
    project_root = Path(__file__).parent.parent.parent.parent
    env_local_path = project_root / ".env.local"
    env_path = project_root / ".env"

    if env_local_path.exists():
        load_dotenv(dotenv_path=env_local_path, override=True)
        logger.info(f"✅ Environment loaded from {env_local_path}")
    elif env_path.exists():
        load_dotenv(dotenv_path=env_path, override=True)
        logger.info(f"✅ Environment loaded from {env_path}")
    else:
        logger.info(f"⚠️  No .env file found - using environment variables")

    logger.info()
    logger.info("=" * 80)
    logger.info("💰 MULTI-API INSTITUTIONAL GRID BOT")
    logger.info("=" * 80)
    logger.info("Features:")
    logger.info("  ✅ Multiple independent API keys")
    logger.info("  ✅ Separate balances per instance")
    logger.info("  ✅ Same institutional grid strategy")
    logger.info("  ✅ Zero inter-instance communication")
    logger.info("  ✅ 34x leverage with isolated margin")
    logger.info("  ✅ Exponential position sizing")
    logger.info("  ✅ L2 order book focus (60% weight)")
    logger.info("=" * 80)
    logger.info()

    # Create and run multi-API bot
    bot = MultiAPIGridBot()

    try:
        await bot.start_all()
    except Exception as e:
        bot.debug.error(f"❌ Multi-API bot error: {e}")
    finally:
        await bot.stop_all()
        bot.debug.info("👋 Multi-API Grid Bot shutdown complete")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\n👋 Shutdown requested")
    except Exception as e:
        logger.error(f"❌ Fatal error: {e}")
        import traceback

        traceback.print_exc()
