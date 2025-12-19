#!/usr/bin/env python3
"""
SYSTEM STATUS DASHBOARD - REAL-TIME SYSTEM HEALTH VISUALIZATION
================================================================
COMPLETE SYSTEM VISIBILITY WITH ZERO BLIND SPOTS
"""
import logging


import asyncio
import os
import sys
import time
import json
import psutil
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

# Add project root to path
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

try:
    from src.ultra.debugging.autonomous_debug_master import get_autonomous_debug_master

    AUTONOMOUS_DEBUG_AVAILABLE = True
except ImportError:
    AUTONOMOUS_DEBUG_AVAILABLE = False


@dataclass
class SystemStatusSnapshot:
    """Complete system status snapshot"""

    timestamp: float = field(default_factory=time.time)
    uptime: float = 0.0
    cpu_percent: float = 0.0
    memory_percent: float = 0.0
    memory_mb: float = 0.0
    disk_usage_percent: float = 0.0
    network_io: Dict[str, float] = field(default_factory=dict)
    process_count: int = 0
    thread_count: int = 0
    active_connections: int = 0
    file_descriptors: int = 0
    trading_processes: int = 0
    python_processes: int = 0
    zombie_processes: int = 0
    system_load: List[float] = field(default_factory=list)
    alerts_count: int = 0
    critical_alerts: int = 0
    recovery_actions: int = 0
    performance_score: float = 100.0
    error_rate: float = 0.0
    trading_status: str = "UNKNOWN"
    last_trade_time: float = 0.0
    active_orders: int = 0
    total_pnl: float = 0.0


class SystemStatusDashboard:
    """Real-time system status dashboard with comprehensive monitoring"""

    def __init__(self):
        self.start_time = time.time()
        self.process = psutil.Process()
        self.status_history = []
        self.max_history = 100

        # Get autonomous debug master if available
        self.debug_master = None
        if AUTONOMOUS_DEBUG_AVAILABLE:
            self.debug_master = get_autonomous_debug_master()

    def collect_system_status(self) -> SystemStatusSnapshot:
        """Collect complete system status"""
        snapshot = SystemStatusSnapshot()

        # Basic system metrics
        snapshot.uptime = time.time() - self.start_time
        snapshot.cpu_percent = psutil.cpu_percent(interval=0.1)

        # Memory metrics
        memory = psutil.virtual_memory()
        snapshot.memory_percent = memory.percent
        snapshot.memory_mb = memory.used / 1024 / 1024

        # Disk metrics
        disk = psutil.disk_usage("/")
        snapshot.disk_usage_percent = disk.percent

        # Network I/O
        network = psutil.net_io_counters()
        snapshot.network_io = {
            "bytes_sent": network.bytes_sent,
            "bytes_recv": network.bytes_recv,
            "packets_sent": network.packets_sent,
            "packets_recv": network.packets_recv,
        }

        # Process and thread counts
        snapshot.process_count = len(psutil.pids())
        snapshot.thread_count = 0  # Would need to iterate all processes

        # Network connections
        try:
            snapshot.active_connections = len(psutil.net_connections())
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            snapshot.active_connections = 0

        # File descriptors
        try:
            snapshot.file_descriptors = self.process.num_fds()
        except (AttributeError, psutil.AccessDenied):
            snapshot.file_descriptors = 0

        # Process analysis
        trading_processes = 0
        python_processes = 0
        zombie_processes = 0

        try:
            for proc in psutil.process_iter(["pid", "name", "status", "cmdline"]):
                try:
                    pinfo = proc.info

                    # Count Python processes
                    if "python" in str(pinfo.get("name", "")).lower():
                        python_processes += 1

                    # Count trading-related processes
                    cmdline = pinfo.get("cmdline", [])
                    if cmdline and any(
                        "trading" in str(cmd).lower() for cmd in cmdline
                    ):
                        trading_processes += 1

                    # Count zombie processes
                    if pinfo.get("status") == "zombie":
                        zombie_processes += 1

                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception:
            pass

        snapshot.trading_processes = trading_processes
        snapshot.python_processes = python_processes
        snapshot.zombie_processes = zombie_processes

        # System load
        try:
            snapshot.system_load = list(psutil.getloadavg())
        except (AttributeError, OSError):
            # Windows doesn't have load average
            snapshot.system_load = [0.0, 0.0, 0.0]

        # Get debug master status if available
        if self.debug_master:
            debug_status = self.debug_master.get_system_status()
            snapshot.alerts_count = debug_status.get("total_alerts", 0)
            snapshot.critical_alerts = debug_status.get("critical_alerts", 0)
            snapshot.recovery_actions = debug_status.get("auto_recovery_actions", 0)
            snapshot.performance_score = debug_status.get("performance_score", 100.0)

        return snapshot

    def format_status_display(self, snapshot: SystemStatusSnapshot) -> str:
        """Format system status for display"""
        uptime_hours = snapshot.uptime / 3600

        # Status indicators
        cpu_status = (
            "🟢"
            if snapshot.cpu_percent < 70
            else "🟡" if snapshot.cpu_percent < 90 else "🔴"
        )
        mem_status = (
            "🟢"
            if snapshot.memory_percent < 80
            else "🟡" if snapshot.memory_percent < 95 else "🔴"
        )
        disk_status = (
            "🟢"
            if snapshot.disk_usage_percent < 80
            else "🟡" if snapshot.disk_usage_percent < 95 else "🔴"
        )
        perf_status = (
            "🟢"
            if snapshot.performance_score > 80
            else "🟡" if snapshot.performance_score > 60 else "🔴"
        )

        display = f"""
╔══════════════════════════════════════════════════════════════════════════════╗
║                    SYSTEM STATUS DASHBOARD - REALTIME                        ║
╠══════════════════════════════════════════════════════════════════════════════╣
║ Uptime: {uptime_hours:6.1f}h | Time: {datetime.now().strftime('%H:%M:%S')}                          ║
║                                                                                ║
║ SYSTEM RESOURCES:                                                             ║
║ CPU: {cpu_status} {snapshot.cpu_percent:5.1f}% | Memory: {mem_status} {snapshot.memory_percent:5.1f}% ({snapshot.memory_mb:6.0f}MB)                ║
║ Disk: {disk_status} {snapshot.disk_usage_percent:5.1f}% | Performance: {perf_status} {snapshot.performance_score:5.1f}%                     ║
║                                                                                ║
║ PROCESSES & THREADS:                                                         ║
║ Total: {snapshot.process_count:4d} | Python: {snapshot.python_processes:4d} | Trading: {snapshot.trading_processes:4d} | Zombie: {snapshot.zombie_processes:4d}         ║
║ Connections: {snapshot.active_connections:4d} | File Descriptors: {snapshot.file_descriptors:4d}                           ║
║                                                                                ║
║ SYSTEM ALERTS & HEALTH:                                                       ║
║ Total Alerts: {snapshot.alerts_count:4d} | Critical: {snapshot.critical_alerts:4d} | Recovery Actions: {snapshot.recovery_actions:4d}           ║
║ Load Avg: {snapshot.system_load[0]:4.1f} {snapshot.system_load[1]:4.1f} {snapshot.system_load[2]:4.1f} (1m 5m 15m)                                    ║
║                                                                                ║
║ NETWORK I/O:                                                                  ║
║ Sent: {snapshot.network_io.get('bytes_sent', 0)/1024/1024:6.1f}MB | Recv: {snapshot.network_io.get('bytes_recv', 0)/1024/1024:6.1f}MB                     ║
║ Packets: {snapshot.network_io.get('packets_sent', 0):6d} sent | {snapshot.network_io.get('packets_recv', 0):6d} recv                          ║
╚══════════════════════════════════════════════════════════════════════════════╝"""

        return display

    def get_json_status(self, snapshot: SystemStatusSnapshot) -> Dict[str, Any]:
        """Get system status as JSON"""
        return {
            "timestamp": snapshot.timestamp,
            "uptime_seconds": snapshot.uptime,
            "system_resources": {
                "cpu_percent": snapshot.cpu_percent,
                "memory_percent": snapshot.memory_percent,
                "memory_mb": snapshot.memory_mb,
                "disk_usage_percent": snapshot.disk_usage_percent,
                "performance_score": snapshot.performance_score,
            },
            "processes": {
                "total": snapshot.process_count,
                "python": snapshot.python_processes,
                "trading": snapshot.trading_processes,
                "zombie": snapshot.zombie_processes,
                "active_connections": snapshot.active_connections,
                "file_descriptors": snapshot.file_descriptors,
            },
            "alerts": {
                "total": snapshot.alerts_count,
                "critical": snapshot.critical_alerts,
                "recovery_actions": snapshot.recovery_actions,
            },
            "system_load": snapshot.system_load,
            "network_io": snapshot.network_io,
        }

    async def start_monitoring(self, update_interval: float = 5.0):
        """Start real-time monitoring"""
        logger.info("🚀 Starting System Status Dashboard...")
        logger.info("Press Ctrl+C to stop monitoring\n")

        try:
            while True:
                # Collect system status
                snapshot = self.collect_system_status()

                # Add to history
                self.status_history.append(snapshot)
                if len(self.status_history) > self.max_history:
                    self.status_history.pop(0)

                # Clear screen and display status
                os.system("cls" if os.name == "nt" else "clear")
                logger.info(self.format_status_display(snapshot))

                # Sleep until next update
                await asyncio.sleep(update_interval)

        except KeyboardInterrupt:
            logger.info("\n🛑 System status monitoring stopped")

    def get_current_status(self) -> Dict[str, Any]:
        """Get current system status"""
        snapshot = self.collect_system_status()
        return self.get_json_status(snapshot)

    def generate_report(self) -> str:
        """Generate comprehensive system report"""
        if not self.status_history:
            return "No status history available"

        # Calculate statistics
        avg_cpu = sum(s.cpu_percent for s in self.status_history) / len(
            self.status_history
        )
        avg_memory = sum(s.memory_percent for s in self.status_history) / len(
            self.status_history
        )
        max_cpu = max(s.cpu_percent for s in self.status_history)
        max_memory = max(s.memory_percent for s in self.status_history)

        latest = self.status_history[-1]

        report = f"""
╔══════════════════════════════════════════════════════════════════════════════╗
║                    COMPREHENSIVE SYSTEM REPORT                                 ║
╠══════════════════════════════════════════════════════════════════════════════╣
║ Monitoring Period: {len(self.status_history)} samples ({self.status_history[-1].timestamp - self.status_history[0].timestamp:.1f}s)     ║
║                                                                                ║
║ CPU USAGE:                                                                     ║
║   Average: {avg_cpu:5.1f}% | Peak: {max_cpu:5.1f}% | Current: {latest.cpu_percent:5.1f}%                     ║
║                                                                                ║
║ MEMORY USAGE:                                                                  ║
║   Average: {avg_memory:5.1f}% | Peak: {max_memory:5.1f}% | Current: {latest.memory_percent:5.1f}%                     ║
║   Current Usage: {latest.memory_mb:6.0f}MB                                                 ║
║                                                                                ║
║ PROCESS SUMMARY:                                                               ║
║   Current Processes: {latest.process_count}                                        ║
║   Python Processes: {latest.python_processes}                                        ║
║   Trading Processes: {latest.trading_processes}                                      ║
║   Zombie Processes: {latest.zombie_processes}                                         ║
║   Network Connections: {latest.active_connections}                                   ║
║   File Descriptors: {latest.file_descriptors}                                       ║
║                                                                                ║
║ SYSTEM HEALTH:                                                                  ║
║   Total Alerts: {latest.alerts_count}                                           ║
║   Critical Alerts: {latest.critical_alerts}                                       ║
║   Recovery Actions: {latest.recovery_actions}                                     ║
║   Performance Score: {latest.performance_score:.1f}%                                 ║
║                                                                                ║
║ SYSTEM LOAD: {latest.system_load[0]:.2f} {latest.system_load[1]:.2f} {latest.system_load[2]:.2f} (1m 5m 15m)                                          ║
╚══════════════════════════════════════════════════════════════════════════════╝"""

        return report


# Global instance
_global_dashboard: Optional[SystemStatusDashboard] = None


def get_system_dashboard() -> SystemStatusDashboard:
    """Get or create global system dashboard"""
    global _global_dashboard
    if _global_dashboard is None:
        _global_dashboard = SystemStatusDashboard()
    return _global_dashboard


async def start_system_monitoring(update_interval: float = 5.0):
    """Start system monitoring"""
    dashboard = get_system_dashboard()
    await dashboard.start_monitoring(update_interval)


def get_current_system_status() -> Dict[str, Any]:
    """Get current system status"""
    dashboard = get_system_dashboard()
    return dashboard.get_current_status()


def generate_system_report() -> str:
    """Generate system report"""
    dashboard = get_system_dashboard()
    return dashboard.generate_report()


if __name__ == "__main__":
    # Standalone execution
    asyncio.run(start_system_monitoring())
