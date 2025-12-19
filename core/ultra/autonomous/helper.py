#!/usr/bin/env python3
"""
AUTONOMOUS HELPER
=================

General-purpose helper component that:
- Performs maintenance tasks
- Cleans up temporary files
- Manages logs and archives
- Handles routine operations
- Assists other components
- Provides utility services

Operates 24/7 as a support system.
"""

import os
import sys
import asyncio
import traceback
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta

# UTF-8 encoding
os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except OSError:
        pass  # Windows console doesn't support reconfigure
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except OSError:
        pass  # Windows console doesn't support reconfigure

project_root = Path(__file__).parent.parent.parent.parent

# Use simple logger to avoid import conflicts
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
            fh.setFormatter(
                logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
            )
            self.logger.addHandler(fh)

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


class AutonomousHelper:
    """
    Autonomous helper that performs routine maintenance and support tasks.
    """

    def __init__(self, name: str, orchestrator: Any):
        """Initialize the autonomous helper"""
        self.name = name
        self.orchestrator = orchestrator
        self.running = False

        # Initialize logging
        self.debug = DebugSuite(
            log_file=f"autonomous_helper_{name}.log",
            log_level="INFO",
            enable_console=True,
            enable_file=True,
        )
        self.debug.start_logging()

        # Maintenance tracking
        self.tasks_completed = 0
        self.files_cleaned = 0
        self.archives_created = 0

        # Maintenance config
        self.temp_directories = [
            project_root / "tmp",
            project_root / "__pycache__",
        ]
        self.log_directory = project_root
        self.max_log_age_days = 7
        self.max_log_size_mb = 100

        self.debug.info(f"🔧 Autonomous Helper {name} initialized")

    async def run(self):
        """Main helper loop"""
        try:
            self.running = True
            self.debug.info(f"🚀 Autonomous Helper {self.name} starting main loop")

            while self.running:
                try:
                    # Update heartbeat
                    self.orchestrator.update_heartbeat(self.name)

                    # Clean temporary files
                    await self._clean_temp_files()

                    # Manage log files
                    await self._manage_log_files()

                    # Archive old data
                    await self._archive_old_data()

                    # Perform health checks
                    await self._perform_health_checks()

                    # Update metrics
                    self.orchestrator.update_metrics(
                        self.name,
                        {
                            "tasks_completed": self.tasks_completed,
                            "files_cleaned": self.files_cleaned,
                            "archives_created": self.archives_created,
                        },
                    )

                    # Wait before next iteration
                    await asyncio.sleep(3600)  # Run hourly

                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    self.debug.error(f"❌ Helper loop error: {e}")
                    self.debug.error(traceback.format_exc())
                    await asyncio.sleep(300)

        except asyncio.CancelledError:
            self.debug.info(f"🛑 Autonomous Helper {self.name} cancelled")
        except Exception as e:
            self.debug.error(f"❌ Autonomous Helper {self.name} fatal error: {e}")
            self.debug.error(traceback.format_exc())
            raise
        finally:
            self.running = False
            self.debug.info(f"✅ Autonomous Helper {self.name} stopped")

    async def _clean_temp_files(self):
        """Clean temporary files and directories"""
        try:
            self.debug.debug("🧹 Cleaning temporary files...")

            for temp_dir in self.temp_directories:
                if not temp_dir.exists():
                    continue

                # Clean __pycache__ directories
                if temp_dir.name == "__pycache__":
                    for pycache in temp_dir.rglob("__pycache__"):
                        try:
                            shutil.rmtree(pycache)
                            self.files_cleaned += 1
                            self.debug.debug(f"Cleaned: {pycache}")
                        except Exception as e:
                            self.debug.warning(f"Could not clean {pycache}: {e}")

                # Clean tmp directory
                elif temp_dir.name == "tmp":
                    cutoff_time = datetime.now() - timedelta(days=1)
                    for item in temp_dir.iterdir():
                        try:
                            if item.stat().st_mtime < cutoff_time.timestamp():
                                if item.is_file():
                                    item.unlink()
                                elif item.is_dir():
                                    shutil.rmtree(item)
                                self.files_cleaned += 1
                                self.debug.debug(f"Cleaned: {item}")
                        except Exception as e:
                            self.debug.warning(f"Could not clean {item}: {e}")

            self.tasks_completed += 1

        except Exception as e:
            self.debug.error(f"❌ Temp file cleanup error: {e}")

    async def _manage_log_files(self):
        """Manage log files (rotate, archive, clean)"""
        try:
            self.debug.debug("📝 Managing log files...")

            # Find all log files
            log_files = list(self.log_directory.glob("*.log"))

            cutoff_time = datetime.now() - timedelta(days=self.max_log_age_days)
            max_size_bytes = self.max_log_size_mb * 1024 * 1024

            for log_file in log_files:
                try:
                    if not log_file.exists():
                        continue

                    stat = log_file.stat()

                    # Archive old logs
                    if stat.st_mtime < cutoff_time.timestamp():
                        await self._archive_log_file(log_file)

                    # Rotate large logs
                    elif stat.st_size > max_size_bytes:
                        await self._rotate_log_file(log_file)

                except Exception as e:
                    self.debug.warning(f"Could not manage {log_file}: {e}")

            self.tasks_completed += 1

        except Exception as e:
            self.debug.error(f"❌ Log file management error: {e}")

    async def _archive_log_file(self, log_file: Path):
        """Archive an old log file"""
        try:
            archive_dir = self.log_directory / "logs" / "archive"
            archive_dir.mkdir(parents=True, exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            archive_name = f"{log_file.stem}_{timestamp}{log_file.suffix}"
            archive_path = archive_dir / archive_name

            shutil.move(str(log_file), str(archive_path))
            self.archives_created += 1
            self.debug.debug(f"Archived: {log_file} -> {archive_path}")

        except Exception as e:
            self.debug.error(f"❌ Log archive error for {log_file}: {e}")

    async def _rotate_log_file(self, log_file: Path):
        """Rotate a large log file"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            rotated_name = f"{log_file.stem}_{timestamp}{log_file.suffix}"
            rotated_path = log_file.parent / rotated_name

            shutil.move(str(log_file), str(rotated_path))

            # Create new empty log file
            log_file.touch()

            self.debug.debug(f"Rotated: {log_file} -> {rotated_path}")

        except Exception as e:
            self.debug.error(f"❌ Log rotation error for {log_file}: {e}")

    async def _archive_old_data(self):
        """Archive old data files"""
        try:
            self.debug.debug("📦 Archiving old data...")

            data_dir = project_root / "data"
            if not data_dir.exists():
                return

            # Archive files older than 30 days
            cutoff_time = datetime.now() - timedelta(days=30)

            for data_file in data_dir.glob("*.json"):
                try:
                    if not data_file.exists():
                        continue

                    stat = data_file.stat()

                    if stat.st_mtime < cutoff_time.timestamp():
                        archive_dir = data_dir / "archive"
                        archive_dir.mkdir(parents=True, exist_ok=True)

                        archive_path = archive_dir / data_file.name
                        shutil.move(str(data_file), str(archive_path))
                        self.archives_created += 1
                        self.debug.debug(
                            f"Archived data: {data_file} -> {archive_path}"
                        )

                except Exception as e:
                    self.debug.warning(f"Could not archive {data_file}: {e}")

            self.tasks_completed += 1

        except Exception as e:
            self.debug.error(f"❌ Data archive error: {e}")

    async def _perform_health_checks(self):
        """Perform system health checks"""
        try:
            self.debug.debug("🏥 Performing health checks...")

            # Check disk space
            disk_usage = shutil.disk_usage(project_root)
            disk_percent = (disk_usage.used / disk_usage.total) * 100

            if disk_percent > 90:
                self.debug.warning(f"⚠️ Disk usage high: {disk_percent:.1f}%")

            # Check critical directories exist
            critical_dirs = [
                project_root / "src",
                project_root / "data",
            ]

            for dir_path in critical_dirs:
                if not dir_path.exists():
                    self.debug.warning(f"⚠️ Critical directory missing: {dir_path}")
                    dir_path.mkdir(parents=True, exist_ok=True)
                    self.debug.info(f"✅ Created directory: {dir_path}")

            self.tasks_completed += 1

        except Exception as e:
            self.debug.error(f"❌ Health check error: {e}")

    def stop(self):
        """Stop the helper"""
        self.running = False
        self.debug.info(f"🛑 Stopping Autonomous Helper {self.name}")
