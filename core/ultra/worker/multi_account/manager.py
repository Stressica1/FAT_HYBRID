"""
Multi-Account Manager - Minimal Implementation
Coordinates multiple IsolatedAccountWorker instances for live trading.
"""

import asyncio
import logging
from typing import List, Dict, Any
from .config import WorkerConfig, AccountConfig
from .isolated_worker_minimal import IsolatedAccountWorker
from .constants import SUPPORTED_WORKER_TYPES
from .logging_utils import _log

logger = logging.getLogger(__name__)


class MultiAccountManager:
    """
    Minimal Multi-Account Manager to coordinate trading workers.

    Essential functionality only - no complex features that could break.
    """

    def __init__(self, config: WorkerConfig):
        """Initialize manager with configuration."""
        self.config = config
        self.accounts: Dict[str, IsolatedAccountWorker] = {}
        self.running = False

    def add_account(self, account_config: AccountConfig):
        """Add an account to the manager."""
        try:
            worker_type = getattr(account_config, "worker_type", "TradingWorker")
            if worker_type not in SUPPORTED_WORKER_TYPES:
                raise ValueError(
                    f"Unsupported worker_type={worker_type!r} for account={account_config.account_name!r}. "
                    f"Supported: {SUPPORTED_WORKER_TYPES}"
                )

            # Current production mapping: both supported types use the hardened
            # IsolatedAccountWorker implementation.
            # (If/when a distinct MCPWorker class exists, map it here.)
            worker_cls = IsolatedAccountWorker
            worker = worker_cls(account_config, self.config)
            self.accounts[account_config.account_name] = worker
            _log(
                "info",
                f"Added account: {account_config.account_name} (worker_type={worker_type})",
            )
        except Exception as e:
            _log("error", f"Failed to add account {account_config.account_name}: {e}")
            raise

    async def initialize_all_accounts(self):
        """Initialize all managed accounts."""
        _log("info", f"Initializing {len(self.accounts)} accounts...")

        for account_name, worker in self.accounts.items():
            try:
                await worker.initialize()
                _log("info", f"Account {account_name} initialized")
            except Exception as e:
                _log("error", f"Failed to initialize {account_name}: {e}")
                raise

        _log("info", "All accounts initialized successfully")

    async def run_all_accounts(self):
        """Start trading on all accounts."""
        if not self.accounts:
            raise ValueError("No accounts configured")

        _log("info", f"Starting trading on {len(self.accounts)} accounts...")
        self.running = True

        tasks: Dict[str, asyncio.Task] = {}
        restart_backoff_seconds = 5

        def _start_worker_task(
            account_name: str, worker: IsolatedAccountWorker
        ) -> None:
            tasks[account_name] = asyncio.create_task(worker.run())
            _log("info", f"Started trading worker: {account_name}")

        for account_name, worker in self.accounts.items():
            _start_worker_task(account_name, worker)

        while self.running:
            done, _pending = await asyncio.wait(
                list(tasks.values()), return_when=asyncio.FIRST_COMPLETED
            )

            for finished in done:
                finished_account = None
                for account_name, task in list(tasks.items()):
                    if task is finished:
                        finished_account = account_name
                        break

                if finished_account is None:
                    continue

                err = None
                try:
                    finished.result()
                except Exception as e:
                    err = e

                if err is None:
                    _log(
                        "warning",
                        f"Worker exited unexpectedly (returned): {finished_account} - restarting in {restart_backoff_seconds}s",
                    )
                else:
                    _log(
                        "error",
                        f"Worker crashed: {finished_account} - {err} - restarting in {restart_backoff_seconds}s",
                    )

                try:
                    tasks.pop(finished_account, None)
                except Exception:
                    pass

                if not self.running:
                    break

                await asyncio.sleep(restart_backoff_seconds)

                worker = self.accounts.get(finished_account)
                if worker is not None and self.running:
                    _start_worker_task(finished_account, worker)

        for task in list(tasks.values()):
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)

    async def stop_all_accounts(self):
        """Stop all trading accounts gracefully."""
        _log("info", "Stopping all accounts...")
        self.running = False

        for account_name, worker in self.accounts.items():
            try:
                await worker.stop()
                _log("info", f"Stopped account: {account_name}")
            except Exception as e:
                _log("error", f"Error stopping {account_name}: {e}")

        _log("info", "All accounts stopped")

    def get_status(self) -> Dict[str, Any]:
        """Get status of all managed accounts."""
        return {
            "total_accounts": len(self.accounts),
            "running": self.running,
            "accounts": list(self.accounts.keys()),
        }
