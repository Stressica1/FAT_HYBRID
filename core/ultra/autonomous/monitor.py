#!/usr/bin/env python3
"""
AUTONOMOUS MONITOR
==================

System monitoring component that:
- Monitors system health and performance
- Tracks resource usage (CPU, memory, disk)
- Monitors trading performance metrics
- Detects anomalies and degradation
- Alerts on critical issues
- Reports comprehensive status

Operates 24/7 with intelligent monitoring.
"""

import os
import sys
import asyncio
import traceback
import psutil
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field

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


@dataclass
class SystemMetrics:
    """System resource metrics"""

    timestamp: datetime
    cpu_percent: float
    memory_percent: float
    disk_percent: float
    network_sent_mb: float
    network_recv_mb: float
    process_count: int


@dataclass
class PerformanceMetrics:
    """Trading performance metrics"""

    timestamp: datetime
    total_trades: int = 0
    successful_trades: int = 0
    failed_trades: int = 0
    total_pnl: float = 0.0
    win_rate: float = 0.0
    avg_trade_duration: float = 0.0


class AutonomousMonitor:
    """
    Autonomous monitor that tracks system and trading health 24/7.
    """

    def __init__(self, name: str, orchestrator: Any):
        """Initialize the autonomous monitor"""
        self.name = name
        self.orchestrator = orchestrator
        self.running = False

        # Initialize logging
        self.debug = DebugSuite(
            log_file=f"autonomous_monitor_{name}.log",
            log_level="INFO",
            enable_console=True,
            enable_file=True,
        )
        self.debug.start_logging()

        # Metrics tracking
        self.system_metrics: List[SystemMetrics] = []
        self.performance_metrics: List[PerformanceMetrics] = []
        self.max_history = 1440  # 24 hours at 1-minute intervals

        # Alert thresholds
        self.cpu_alert_threshold = 85.0
        self.memory_alert_threshold = 85.0
        self.disk_alert_threshold = 90.0

        # Alert tracking
        self.alerts_sent = 0
        self.last_alert_time = None
        self.alert_cooldown = 300  # 5 minutes

        self.debug.info(f"📊 Autonomous Monitor {name} initialized")

    async def run(self):
        """Main monitoring loop"""
        try:
            self.running = True
            self.debug.info(f"🚀 Autonomous Monitor {self.name} starting main loop")

            while self.running:
                try:
                    # Update heartbeat
                    self.orchestrator.update_heartbeat(self.name)

                    # Collect system metrics
                    await self._collect_system_metrics()

                    # Collect performance metrics
                    await self._collect_performance_metrics()

                    # Check for anomalies
                    await self._check_anomalies()

                    # Generate status report
                    await self._generate_status_report()

                    # Update orchestrator metrics
                    self.orchestrator.update_metrics(
                        self.name,
                        {
                            "alerts_sent": self.alerts_sent,
                            "system_health": self._calculate_health_score(),
                        },
                    )

                    # Wait before next iteration
                    await asyncio.sleep(60)  # Monitor every minute

                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    self.debug.error(f"❌ Monitor loop error: {e}")
                    self.debug.error(traceback.format_exc())
                    await asyncio.sleep(30)

        except asyncio.CancelledError:
            self.debug.info(f"🛑 Autonomous Monitor {self.name} cancelled")
        except Exception as e:
            self.debug.error(f"❌ Autonomous Monitor {self.name} fatal error: {e}")
            self.debug.error(traceback.format_exc())
            raise
        finally:
            self.running = False
            self.debug.info(f"✅ Autonomous Monitor {self.name} stopped")

    async def _collect_system_metrics(self):
        """Collect system resource metrics"""
        try:
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=1)

            # Memory usage
            memory = psutil.virtual_memory()
            memory_percent = memory.percent

            # Disk usage
            disk = psutil.disk_usage("/")
            disk_percent = disk.percent

            # Network stats
            net_io = psutil.net_io_counters()
            network_sent_mb = net_io.bytes_sent / (1024 * 1024)
            network_recv_mb = net_io.bytes_recv / (1024 * 1024)

            # Process count
            process_count = len(psutil.pids())

            # Create metrics object
            metrics = SystemMetrics(
                timestamp=datetime.now(),
                cpu_percent=cpu_percent,
                memory_percent=memory_percent,
                disk_percent=disk_percent,
                network_sent_mb=network_sent_mb,
                network_recv_mb=network_recv_mb,
                process_count=process_count,
            )

            # Add to history
            self.system_metrics.append(metrics)

            # Trim history
            if len(self.system_metrics) > self.max_history:
                self.system_metrics = self.system_metrics[-self.max_history :]

            self.debug.debug(
                f"📊 System: CPU={cpu_percent:.1f}% MEM={memory_percent:.1f}% DISK={disk_percent:.1f}%"
            )

        except Exception as e:
            self.debug.error(f"❌ System metrics collection error: {e}")

    async def _collect_performance_metrics(self):
        """Collect trading performance metrics"""
        try:
            # Placeholder for performance metrics
            # In production, this would collect from trading components
            metrics = PerformanceMetrics(timestamp=datetime.now())

            self.performance_metrics.append(metrics)

            # Trim history
            if len(self.performance_metrics) > self.max_history:
                self.performance_metrics = self.performance_metrics[-self.max_history :]

        except Exception as e:
            self.debug.error(f"❌ Performance metrics collection error: {e}")

    async def _check_anomalies(self):
        """Check for system anomalies"""
        try:
            if not self.system_metrics:
                return

            latest = self.system_metrics[-1]

            # Check CPU
            if latest.cpu_percent > self.cpu_alert_threshold:
                await self._send_alert(
                    "high_cpu", f"CPU usage high: {latest.cpu_percent:.1f}%"
                )

            # Check memory
            if latest.memory_percent > self.memory_alert_threshold:
                await self._send_alert(
                    "high_memory", f"Memory usage high: {latest.memory_percent:.1f}%"
                )

            # Check disk
            if latest.disk_percent > self.disk_alert_threshold:
                await self._send_alert(
                    "high_disk", f"Disk usage high: {latest.disk_percent:.1f}%"
                )

        except Exception as e:
            self.debug.error(f"❌ Anomaly check error: {e}")

    async def _send_alert(self, alert_type: str, message: str):
        """Send an alert if cooldown period has passed"""
        try:
            now = datetime.now()

            # Check cooldown
            if self.last_alert_time:
                time_since_last = (now - self.last_alert_time).total_seconds()
                if time_since_last < self.alert_cooldown:
                    return

            # Send alert
            self.debug.warning(f"🚨 ALERT [{alert_type}]: {message}")
            self.alerts_sent += 1
            self.last_alert_time = now

        except Exception as e:
            self.debug.error(f"❌ Alert sending error: {e}")

    async def _generate_status_report(self):
        """Generate periodic status report"""
        try:
            if len(self.system_metrics) < 10:
                return

            # Calculate averages over last 10 minutes
            recent = self.system_metrics[-10:]

            avg_cpu = sum(m.cpu_percent for m in recent) / len(recent)
            avg_memory = sum(m.memory_percent for m in recent) / len(recent)
            avg_disk = sum(m.disk_percent for m in recent) / len(recent)

            self.debug.debug(
                f"📈 10-min avg: CPU={avg_cpu:.1f}% MEM={avg_memory:.1f}% DISK={avg_disk:.1f}%"
            )

        except Exception as e:
            self.debug.error(f"❌ Status report error: {e}")

    def _calculate_health_score(self) -> float:
        """Calculate overall system health score"""
        try:
            if not self.system_metrics:
                return 100.0

            latest = self.system_metrics[-1]

            # Start with perfect score
            score = 100.0

            # Deduct for high CPU
            if latest.cpu_percent > 70:
                score -= (latest.cpu_percent - 70) * 0.5

            # Deduct for high memory
            if latest.memory_percent > 70:
                score -= (latest.memory_percent - 70) * 0.5

            # Deduct for high disk
            if latest.disk_percent > 80:
                score -= (latest.disk_percent - 80) * 1.0

            return max(0.0, min(100.0, score))

        except Exception as e:
            self.debug.error(f"❌ Health score calculation error: {e}")
            return 50.0

    def stop(self):
        """Stop the monitor"""
        self.running = False
        self.debug.info(f"🛑 Stopping Autonomous Monitor {self.name}")
