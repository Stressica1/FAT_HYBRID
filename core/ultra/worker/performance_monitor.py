#!/usr/bin/env python3
"""
Performance Monitor Module
==========================

Handles performance monitoring, metrics collection, and reporting for trading workers.
"""

import time
import psutil
from typing import Dict, List, Optional, Any, Tuple
from collections import defaultdict

from ..utils.lightweight_debug_suite import DebugSuite

# Initialize debug suite for performance monitor
debug = DebugSuite(
    log_file="performance_monitor_debug.log",
    log_level="INFO",
    enable_console=False,
    enable_file=True,
)
debug.start_logging()


class PerformanceMonitor:
    """Monitors system performance and trading metrics"""

    def __init__(self):
        # Performance metrics
        self.performance_metrics = {
            "api_calls": 0,
            "successful_trades": 0,
            "failed_trades": 0,
            "analysis_time": 0,
            "last_reset": time.time(),
        }

        # Timing metrics
        self.api_call_times: List[float] = []
        self.analysis_times: List[float] = []
        self.websocket_latencies: List[float] = []

        # System resource monitoring
        self.system_metrics = {
            "cpu_percent": [],
            "memory_percent": [],
            "disk_usage": [],
            "network_io": [],
        }

        # Trading performance
        self.trade_performance = {
            "win_rate": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
            "profit_factor": 0.0,
            "max_drawdown": 0.0,
            "sharpe_ratio": 0.0,
        }

        # Symbol-specific metrics
        self.symbol_metrics: Dict[str, Dict[str, Any]] = defaultdict(dict)

        # Timing
        self.cycle_count = 0
        self.start_time = time.time()

    def record_api_call(
        self, success: bool = True, response_time: Optional[float] = None
    ):
        """Record an API call"""
        self.performance_metrics["api_calls"] += 1
        if response_time:
            self.api_call_times.append(response_time)

        # Keep only last 1000 measurements
        if len(self.api_call_times) > 1000:
            self.api_call_times = self.api_call_times[-1000:]

    def record_trade(
        self, success: bool, pnl: Optional[float] = None, symbol: Optional[str] = None
    ):
        """Record a trade execution"""
        if success:
            self.performance_metrics["successful_trades"] += 1
        else:
            self.performance_metrics["failed_trades"] += 1

        # Record symbol-specific metrics
        if symbol:
            if symbol not in self.symbol_metrics:
                self.symbol_metrics[symbol] = {
                    "trades": 0,
                    "successful_trades": 0,
                    "total_pnl": 0.0,
                    "wins": 0,
                    "losses": 0,
                    "win_pnl": 0.0,
                    "loss_pnl": 0.0,
                }

            metrics = self.symbol_metrics[symbol]
            metrics["trades"] += 1

            if success:
                metrics["successful_trades"] += 1
                if pnl and pnl > 0:
                    metrics["wins"] += 1
                    metrics["win_pnl"] += pnl
                elif pnl and pnl < 0:
                    metrics["losses"] += 1
                    metrics["loss_pnl"] += pnl

            metrics["total_pnl"] += pnl or 0

    def record_analysis_time(self, duration: float):
        """Record analysis execution time"""
        self.performance_metrics["analysis_time"] += duration
        self.analysis_times.append(duration)

        # Keep only last 500 measurements
        if len(self.analysis_times) > 500:
            self.analysis_times = self.analysis_times[-500:]

    def record_websocket_latency(self, latency: float):
        """Record WebSocket message latency"""
        self.websocket_latencies.append(latency)

        # Keep only last 200 measurements
        if len(self.websocket_latencies) > 200:
            self.websocket_latencies = self.websocket_latencies[-200:]

    def collect_system_metrics(self):
        """Collect current system resource usage"""
        try:
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=0.1)
            self.system_metrics["cpu_percent"].append(cpu_percent)

            # Memory usage
            memory = psutil.virtual_memory()
            self.system_metrics["memory_percent"].append(memory.percent)

            # Disk usage
            disk = psutil.disk_usage("/")
            self.system_metrics["disk_usage"].append(disk.percent)

            # Network I/O (simplified)
            net = psutil.net_io_counters()
            if net:
                self.system_metrics["network_io"].append(
                    net.bytes_sent + net.bytes_recv
                )

            # Keep only last 100 measurements for each metric
            for key in self.system_metrics:
                if len(self.system_metrics[key]) > 100:
                    self.system_metrics[key] = self.system_metrics[key][-100:]

        except Exception as e:
            debug.warning(f"System metrics collection failed: {e}")

    def calculate_trade_performance(self) -> Dict[str, float]:
        """Calculate trading performance metrics"""
        try:
            total_trades = self.performance_metrics["successful_trades"]
            if total_trades == 0:
                return self.trade_performance

            # Calculate basic metrics
            wins = sum(
                metrics.get("wins", 0) for metrics in self.symbol_metrics.values()
            )
            losses = sum(
                metrics.get("losses", 0) for metrics in self.symbol_metrics.values()
            )

            total_win_pnl = sum(
                metrics.get("win_pnl", 0) for metrics in self.symbol_metrics.values()
            )
            total_loss_pnl = abs(
                sum(
                    metrics.get("loss_pnl", 0)
                    for metrics in self.symbol_metrics.values()
                )
            )

            # Win rate
            win_rate = wins / total_trades if total_trades > 0 else 0

            # Average win/loss
            avg_win = total_win_pnl / wins if wins > 0 else 0
            avg_loss = total_loss_pnl / losses if losses > 0 else 0

            # Profit factor
            profit_factor = (
                total_win_pnl / total_loss_pnl if total_loss_pnl > 0 else float("inf")
            )

            # Sharpe ratio (simplified - would need returns over time)
            # This is a placeholder calculation
            sharpe_ratio = 0.0

            # Max drawdown (simplified - would need equity curve)
            max_drawdown = 0.05  # Placeholder

            self.trade_performance.update(
                {
                    "win_rate": win_rate,
                    "avg_win": avg_win,
                    "avg_loss": avg_loss,
                    "profit_factor": profit_factor,
                    "max_drawdown": max_drawdown,
                    "sharpe_ratio": sharpe_ratio,
                }
            )

            return self.trade_performance

        except Exception as e:
            debug.error(f"Trade performance calculation failed: {e}")
            return self.trade_performance

    def get_performance_report(self) -> Dict[str, Any]:
        """Generate comprehensive performance report"""
        try:
            self.calculate_trade_performance()
            self.collect_system_metrics()

            # Calculate uptime
            uptime = time.time() - self.start_time

            # Calculate API call statistics
            api_stats = {}
            if self.api_call_times:
                api_stats = {
                    "avg_response_time": sum(self.api_call_times)
                    / len(self.api_call_times),
                    "min_response_time": min(self.api_call_times),
                    "max_response_time": max(self.api_call_times),
                    "total_calls": len(self.api_call_times),
                }

            # Calculate analysis time statistics
            analysis_stats = {}
            if self.analysis_times:
                analysis_stats = {
                    "avg_analysis_time": sum(self.analysis_times)
                    / len(self.analysis_times),
                    "min_analysis_time": min(self.analysis_times),
                    "max_analysis_time": max(self.analysis_times),
                    "total_analyses": len(self.analysis_times),
                }

            # System resource averages
            system_averages = {}
            for key, values in self.system_metrics.items():
                if values:
                    system_averages[f"avg_{key}"] = sum(values) / len(values)
                    system_averages[f"max_{key}"] = max(values)

            report = {
                "uptime_seconds": uptime,
                "cycle_count": self.cycle_count,
                "performance_metrics": self.performance_metrics.copy(),
                "trade_performance": self.trade_performance.copy(),
                "api_statistics": api_stats,
                "analysis_statistics": analysis_stats,
                "system_resources": system_averages,
                "symbol_performance": dict(self.symbol_metrics),
                "timestamp": time.time(),
            }

            return report

        except Exception as e:
            debug.error(f"Performance report generation failed: {e}")
            return {"error": str(e)}

    def log_performance_summary(self):
        """Log a summary of current performance"""
        try:
            report = self.get_performance_report()

            debug.info("📊 Performance Summary:")
            debug.info(f"   Uptime: {report['uptime_seconds']/3600:.1f} hours")
            debug.info(f"   Cycles: {report['cycle_count']}")
            debug.info(f"   API Calls: {report['performance_metrics']['api_calls']}")
            debug.info(
                f"   Successful Trades: {report['performance_metrics']['successful_trades']}"
            )
            debug.info(
                f"   Failed Trades: {report['performance_metrics']['failed_trades']}"
            )

            if report["trade_performance"]["win_rate"] > 0:
                debug.info(
                    f"   Win Rate: {report['trade_performance']['win_rate']:.1%}"
                )
                debug.info(
                    f"   Profit Factor: {report['trade_performance']['profit_factor']:.2f}"
                )

            if report["api_statistics"]:
                debug.info(
                    f"   Avg API Response: {report['api_statistics']['avg_response_time']*1000:.1f}ms"
                )

            if report["analysis_statistics"]:
                debug.info(
                    f"   Avg Analysis Time: {report['analysis_statistics']['avg_analysis_time']*1000:.1f}ms"
                )

        except Exception as e:
            debug.error(f"Performance summary logging failed: {e}")

    def reset_metrics(self):
        """Reset performance metrics"""
        try:
            self.performance_metrics = {
                "api_calls": 0,
                "successful_trades": 0,
                "failed_trades": 0,
                "analysis_time": 0,
                "last_reset": time.time(),
            }

            self.api_call_times.clear()
            self.analysis_times.clear()
            self.websocket_latencies.clear()

            # Keep system metrics but reset performance
            for key in self.system_metrics:
                self.system_metrics[key].clear()

            debug.info("🔄 Performance metrics reset")

        except Exception as e:
            debug.error(f"Metrics reset failed: {e}")

    def increment_cycle_count(self):
        """Increment the cycle counter"""
        self.cycle_count += 1

    def get_uptime(self) -> float:
        """Get system uptime in seconds"""
        return time.time() - self.start_time

    def get_cycle_count(self) -> int:
        """Get total cycle count"""
        return self.cycle_count

    def get_memory_usage(self) -> float:
        """Get current memory usage percentage"""
        try:
            return psutil.virtual_memory().percent
        except Exception as e:
            logger.warning(f"Failed to get memory usage: {e}")
            return 0.0

    def get_cpu_usage(self) -> float:
        """Get current CPU usage percentage"""
        try:
            return psutil.cpu_percent(interval=0.1)
        except Exception as e:
            logger.warning(f"Failed to get CPU usage: {e}")
            return 0.0
