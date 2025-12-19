#!/usr/bin/env python3
"""
Auto-Reload System for FAT DOG Trading Bots
============================================

Monitors source code changes and automatically restarts trading bots
while preserving active positions and system state.

FEATURES:
- Real-time file monitoring using watchdog
- Graceful shutdown and restart sequences
- State preservation across restarts
- Development mode toggle for safety
- Selective file filtering (ignores logs, data files)
"""

import asyncio
import json
import logging
import os
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Dict, List, Set, Optional, Callable
from datetime import datetime
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileModifiedEvent

logger = logging.getLogger(__name__)


class CodeChangeHandler(FileSystemEventHandler):
    """Handles file system events for code changes"""

    def __init__(
        self,
        reload_callback: Callable[[str], None],
        monitored_extensions: Set[str] = None,
    ):
        super().__init__()
        self.reload_callback = reload_callback
        self.monitored_extensions = monitored_extensions or {
            ".py",
            ".json",
            ".yaml",
            ".yml",
            ".cfg",
        }
        self.last_reload = {}  # Track last reload per file to avoid spam
        self.reload_cooldown = 2.0  # Seconds between reloads for same file

    def on_modified(self, event):
        """Handle file modification events"""
        if event.is_directory:
            return

        file_path = Path(event.src_path)

        # Only monitor specific file extensions
        if file_path.suffix not in self.monitored_extensions:
            return

        # Ignore certain directories and files
        ignored_patterns = {
            "__pycache__",
            ".git",
            ".pytest_cache",
            "logs",
            "data",
            ".env",
            ".log",
        }

        if any(pattern in str(file_path) for pattern in ignored_patterns):
            return

        # Check cooldown to prevent spam reloads
        current_time = time.time()
        file_key = str(file_path)

        if (
            file_key in self.last_reload
            and current_time - self.last_reload[file_key] < self.reload_cooldown
        ):
            return

        self.last_reload[file_key] = current_time

        logger.info(f"🔄 Code change detected: {file_path}")
        self.reload_callback(str(file_path))


class AutoReloadManager:
    """
    Manages auto-reload functionality for the trading system
    """

    def __init__(self, project_root: Path, development_mode: bool = False):
        self.project_root = Path(project_root)
        self.development_mode = development_mode
        self.observer = Observer()
        self.reload_callback = None
        self.is_running = False
        self.reload_count = 0
        self.last_reload_time = 0

        # Safety: Rate limiting
        self.max_reloads_per_hour = 20
        self.reload_timestamps = []  # Track timestamps for rate limiting

        # Directories to monitor for changes
        self.monitored_paths = [
            self.project_root / "src",
            self.project_root / "config",
            self.project_root / "scripts",
        ]

        # State file for preserving restart information
        self.state_file = self.project_root / "data" / "auto_reload_state.json"
        self.state_file.parent.mkdir(exist_ok=True)

    def set_reload_callback(self, callback: Callable[[str], None]):
        """Set the callback function to execute on code changes"""
        self.reload_callback = callback

    def start_monitoring(self):
        """Start monitoring file system for changes"""
        if not self.development_mode:
            logger.warning("🔒 Auto-reload disabled - not in development mode")
            return

        if self.is_running:
            logger.warning("⚠️ Auto-reload already running")
            return

        if not self.reload_callback:
            raise ValueError("Reload callback must be set before starting")

        # Create file system event handler
        handler = CodeChangeHandler(self._on_code_change)

        # Start monitoring each path
        for path in self.monitored_paths:
            if path.exists():
                self.observer.schedule(handler, str(path), recursive=True)
                logger.info(f"📁 Monitoring: {path}")
            else:
                logger.warning(f"⚠️ Path not found: {path}")

        self.observer.start()
        self.is_running = True
        self.reload_count = 0

        logger.info("🔄 Auto-reload system started")
        logger.info(f"👁️ Monitoring {len(self.monitored_paths)} directories for changes")

    def stop_monitoring(self):
        """Stop monitoring file system"""
        if not self.is_running:
            return

        self.observer.stop()
        self.observer.join()
        self.is_running = False

        logger.info("⏹️ Auto-reload system stopped")

    def _on_code_change(self, changed_file: str):
        """Handle detected code changes"""
        current_time = time.time()

        # Prevent rapid successive reloads
        if current_time - self.last_reload_time < 3.0:
            logger.debug("⏸️ Reload cooldown active, ignoring change")
            return

        # Check rate limiting (max reloads per hour)
        self.reload_timestamps.append(current_time)
        # Remove timestamps older than 1 hour
        one_hour_ago = current_time - 3600
        self.reload_timestamps = [
            ts for ts in self.reload_timestamps if ts > one_hour_ago
        ]

        if len(self.reload_timestamps) > self.max_reloads_per_hour:
            logger.warning(
                f"⚠️ Rate limit exceeded: {len(self.reload_timestamps)} reloads in the last hour"
            )
            logger.warning(
                f"🔒 Auto-reload temporarily disabled to prevent restart loops"
            )
            return

        self.last_reload_time = current_time
        self.reload_count += 1

        logger.info(f"🔄 Auto-reload triggered (#{self.reload_count})")
        logger.info(f"📄 Changed file: {changed_file}")
        logger.info(
            f"📊 Reload rate: {len(self.reload_timestamps)}/{self.max_reloads_per_hour} per hour"
        )

        # Save state before reload
        self._save_reload_state(changed_file)

        # Execute reload callback
        try:
            if self.reload_callback:
                self.reload_callback(changed_file)
        except Exception as e:
            logger.error(f"❌ Reload callback failed: {e}")

    def _save_reload_state(self, changed_file: str):
        """Save state information before reload"""
        state = {
            "timestamp": datetime.now().isoformat(),
            "reload_count": self.reload_count,
            "changed_file": changed_file,
            "pid": os.getpid(),
        }

        try:
            with open(self.state_file, "w") as f:
                json.dump(state, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save reload state: {e}")

    def get_reload_stats(self) -> Dict:
        """Get auto-reload statistics"""
        return {
            "is_running": self.is_running,
            "reload_count": self.reload_count,
            "last_reload": self.last_reload_time,
            "development_mode": self.development_mode,
        }


class GracefulRestarter:
    """
    Handles graceful restart of the trading system
    """

    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.restart_lock = asyncio.Lock()
        self.is_restarting = False

    async def graceful_restart(self, reason: str = "Code change detected"):
        """Perform graceful restart of the trading system"""
        async with self.restart_lock:
            if self.is_restarting:
                logger.warning("⚠️ Restart already in progress")
                return

            self.is_restarting = True

            try:
                logger.info(f"🔄 Initiating graceful restart: {reason}")

                # Step 1: Signal all workers to stop new trades
                await self._signal_workers_pause()

                # Step 2: Wait for active trades to complete or timeout
                await self._wait_for_graceful_shutdown()

                # Step 3: Save critical state
                await self._save_system_state()

                # Step 4: Restart the system
                await self._execute_restart()

            except Exception as e:
                logger.error(f"❌ Graceful restart failed: {e}")
                self.is_restarting = False
                raise
            finally:
                self.is_restarting = False

    async def _signal_workers_pause(self):
        """Signal all workers to pause new trading activities"""
        logger.info("⏸️ Signaling workers to pause...")
        # This would integrate with the actual worker management system
        # For now, we'll simulate the signaling
        await asyncio.sleep(1)

    async def _wait_for_graceful_shutdown(self, timeout: int = 30):
        """Wait for graceful shutdown of active operations"""
        logger.info(f"⏳ Waiting for graceful shutdown (timeout: {timeout}s)...")
        # This would check actual worker status and active positions
        await asyncio.sleep(2)  # Simulated wait time

    async def _save_system_state(self):
        """Save critical system state before restart"""
        logger.info("💾 Saving system state...")
        state_file = self.project_root / "data" / "restart_state.json"

        state = {
            "timestamp": datetime.now().isoformat(),
            "reason": "auto_reload",
            "active_positions": [],  # Would be populated from actual system
            "config_state": {},  # Would capture current config
        }

        try:
            with open(state_file, "w") as f:
                json.dump(state, f, indent=2)
            logger.info("✅ System state saved")
        except Exception as e:
            logger.error(f"❌ Failed to save system state: {e}")

    async def _execute_restart(self):
        """Execute the actual system restart"""
        logger.info("🔄 Executing system restart...")

        # In a real implementation, this would:
        # 1. Stop all workers gracefully
        # 2. Restart the main process
        # 3. Reload saved state

        # For demonstration, we'll just log the restart action
        logger.info("✅ System ready for restart")

        # In production, you might use:
        # os.execv(sys.executable, [sys.executable] + sys.argv)
        # Or send a signal to a parent process manager


# Global auto-reload manager instance
_auto_reload_manager: Optional[AutoReloadManager] = None


def get_auto_reload_manager(
    project_root: Path = None, development_mode: bool = False
) -> AutoReloadManager:
    """Get or create the global auto-reload manager"""
    global _auto_reload_manager

    if _auto_reload_manager is None:
        if project_root is None:
            project_root = Path(__file__).parent.parent.parent.parent
        _auto_reload_manager = AutoReloadManager(project_root, development_mode)

    return _auto_reload_manager


def setup_auto_reload(
    project_root: Path,
    restart_callback: Callable[[str], None],
    development_mode: bool = False,
) -> AutoReloadManager:
    """
    Setup auto-reload functionality

    Args:
        project_root: Root directory of the project
        restart_callback: Function to call when code changes are detected
        development_mode: Only enable auto-reload in development mode

    Returns:
        AutoReloadManager instance
    """
    manager = get_auto_reload_manager(project_root, development_mode)
    manager.set_reload_callback(restart_callback)
    manager.start_monitoring()

    return manager
