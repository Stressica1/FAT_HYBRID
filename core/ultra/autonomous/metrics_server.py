#!/usr/bin/env python3
"""
METRICS SERVER - Prometheus Integration
Zero-latency metrics collection for autonomous trading system
"""

import asyncio
import time
import json
from typing import Dict, Any, Optional
from datetime import datetime
from dataclasses import dataclass

try:
    from prometheus_client import (
        Counter,
        Gauge,
        Histogram,
        Info,
        start_http_server,
        CollectorRegistry,
        REGISTRY,
    )

    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False
    logger.info("⚠️  prometheus_client not available - metrics disabled")

from aiohttp import web, ClientSession
import logging

logger = logging.getLogger(__name__)


@dataclass
class TradingMetrics:
    """Trading performance metrics"""

    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    total_pnl: float = 0.0
    daily_pnl: float = 0.0
    open_positions: int = 0
    total_exposure: float = 0.0
    win_rate: float = 0.0
    avg_trade_pnl: float = 0.0
    max_drawdown: float = 0.0
    sharpe_ratio: float = 0.0


class MetricsCollector:
    """High-performance metrics collector with Prometheus integration"""

    def __init__(self, port: int = 9090):
        self.port = port
        self.registry = CollectorRegistry() if PROMETHEUS_AVAILABLE else None
        self.trading_metrics = TradingMetrics()
        self.metrics_buffer: Dict[str, Any] = {}
        self.last_flush = time.time()
        self.http_app = None
        self.http_server = None

        if PROMETHEUS_AVAILABLE:
            self._setup_prometheus_metrics()

    def _setup_prometheus_metrics(self):
        """Initialize Prometheus metrics"""
        # System metrics
        self.system_cpu_gauge = Gauge(
            "autonomous_os_cpu_percent",
            "System CPU usage percentage",
            registry=self.registry,
        )

        self.system_memory_gauge = Gauge(
            "autonomous_os_memory_percent",
            "System memory usage percentage",
            registry=self.registry,
        )

        self.system_disk_gauge = Gauge(
            "autonomous_os_disk_percent",
            "System disk usage percentage",
            registry=self.registry,
        )

        self.uptime_gauge = Gauge(
            "autonomous_os_uptime_seconds",
            "System uptime in seconds",
            registry=self.registry,
        )

        # Trading metrics
        self.total_trades_counter = Counter(
            "trading_total_trades",
            "Total number of trades executed",
            registry=self.registry,
        )

        self.winning_trades_counter = Counter(
            "trading_winning_trades", "Number of winning trades", registry=self.registry
        )

        self.losing_trades_counter = Counter(
            "trading_losing_trades", "Number of losing trades", registry=self.registry
        )

        self.pnl_gauge = Gauge(
            "trading_total_pnl_usd",
            "Total profit and loss in USD",
            registry=self.registry,
        )

        self.daily_pnl_gauge = Gauge(
            "trading_daily_pnl_usd",
            "Daily profit and loss in USD",
            registry=self.registry,
        )

        self.open_positions_gauge = Gauge(
            "trading_open_positions", "Number of open positions", registry=self.registry
        )

        self.exposure_gauge = Gauge(
            "trading_total_exposure_usd",
            "Total trading exposure in USD",
            registry=self.registry,
        )

        self.win_rate_gauge = Gauge(
            "trading_win_rate", "Trading win rate (0-1)", registry=self.registry
        )

        # API metrics
        self.api_requests_counter = Counter(
            "api_requests_total",
            "Total API requests",
            ["endpoint", "method", "status"],
            registry=self.registry,
        )

        self.api_latency_histogram = Histogram(
            "api_request_duration_seconds",
            "API request latency",
            ["endpoint"],
            registry=self.registry,
        )

        # Error metrics
        self.errors_counter = Counter(
            "autonomous_os_errors_total",
            "Total errors",
            ["component", "error_type"],
            registry=self.registry,
        )

        # Recovery metrics
        self.recovery_actions_counter = Counter(
            "autonomous_os_recovery_actions_total",
            "Total recovery actions performed",
            ["action_type"],
            registry=self.registry,
        )

        # System info
        self.system_info = Info(
            "autonomous_os_info", "System information", registry=self.registry
        )

    async def start_server(self):
        """Start the metrics HTTP server"""
        if not PROMETHEUS_AVAILABLE:
            logger.warning("Prometheus not available - skipping metrics server")
            return

        try:
            # Start Prometheus HTTP server
            start_http_server(self.port, registry=self.registry)
            logger.info(f"Prometheus metrics server started on port {self.port}")

            # Start additional health endpoints
            await self._start_health_endpoints()

        except Exception as e:
            logger.error(f"Failed to start metrics server: {e}")

    async def _start_health_endpoints(self):
        """Start health check endpoints"""
        self.http_app = web.Application()

        # Health endpoint
        async def health_check(request):
            return web.json_response(
                {
                    "status": "healthy",
                    "timestamp": datetime.now().isoformat(),
                    "uptime": (
                        time.time() - self.start_time
                        if hasattr(self, "start_time")
                        else 0
                    ),
                }
            )

        # Ready endpoint
        async def ready_check(request):
            return web.json_response(
                {
                    "status": "ready",
                    "components": {
                        "metrics": "healthy",
                        "prometheus": "healthy" if PROMETHEUS_AVAILABLE else "disabled",
                    },
                }
            )

        # Metrics endpoint (custom format)
        async def custom_metrics(request):
            return web.json_response(
                {
                    "trading": asdict(self.trading_metrics),
                    "system": self.metrics_buffer.get("system", {}),
                    "timestamp": datetime.now().isoformat(),
                }
            )

        # Register routes
        self.http_app.router.add_get("/health", health_check)
        self.http_app.router.add_get("/ready", ready_check)
        self.http_app.router.add_get("/metrics/custom", custom_metrics)

        # Start HTTP server
        runner = web.AppRunner(self.http_app)
        await runner.setup()
        site = web.TCPSite(runner, "localhost", 8080)
        await site.start()

        logger.info("Health endpoints started on http://localhost:8080")

    def update_system_metrics(
        self,
        cpu_percent: float,
        memory_percent: float,
        disk_percent: float,
        uptime: float,
    ):
        """Update system performance metrics"""
        if not PROMETHEUS_AVAILABLE:
            return

        self.system_cpu_gauge.set(cpu_percent)
        self.system_memory_gauge.set(memory_percent)
        self.system_disk_gauge.set(disk_percent)
        self.uptime_gauge.set(uptime)

        # Buffer for custom endpoint
        self.metrics_buffer["system"] = {
            "cpu_percent": cpu_percent,
            "memory_percent": memory_percent,
            "disk_percent": disk_percent,
            "uptime": uptime,
            "timestamp": time.time(),
        }

    def record_trade(self, pnl: float, is_win: bool):
        """Record a completed trade"""
        if not PROMETHEUS_AVAILABLE:
            return

        self.total_trades_counter.inc()

        if is_win:
            self.winning_trades_counter.inc()
        else:
            self.losing_trades_counter.inc()

        self.pnl_gauge.inc(pnl)

        # Update trading metrics
        self.trading_metrics.total_trades += 1
        if is_win:
            self.trading_metrics.winning_trades += 1
        else:
            self.trading_metrics.losing_trades += 1
        self.trading_metrics.total_pnl += pnl

        # Calculate win rate
        if self.trading_metrics.total_trades > 0:
            self.trading_metrics.win_rate = (
                self.trading_metrics.winning_trades / self.trading_metrics.total_trades
            )
            self.win_rate_gauge.set(self.trading_metrics.win_rate)

        # Calculate average trade PnL
        if self.trading_metrics.total_trades > 0:
            self.trading_metrics.avg_trade_pnl = (
                self.trading_metrics.total_pnl / self.trading_metrics.total_trades
            )

    def update_position_metrics(self, open_positions: int, total_exposure: float):
        """Update position-related metrics"""
        if not PROMETHEUS_AVAILABLE:
            return

        self.open_positions_gauge.set(open_positions)
        self.exposure_gauge.set(total_exposure)

        self.trading_metrics.open_positions = open_positions
        self.trading_metrics.total_exposure = total_exposure

    def update_daily_pnl(self, daily_pnl: float):
        """Update daily PnL"""
        if not PROMETHEUS_AVAILABLE:
            return

        self.daily_pnl_gauge.set(daily_pnl)
        self.trading_metrics.daily_pnl = daily_pnl

    def record_api_request(
        self, endpoint: str, method: str, status: str, duration: float
    ):
        """Record an API request"""
        if not PROMETHEUS_AVAILABLE:
            return

        self.api_requests_counter.labels(
            endpoint=endpoint, method=method, status=status
        ).inc()
        self.api_latency_histogram.labels(endpoint=endpoint).observe(duration)

    def record_error(self, component: str, error_type: str):
        """Record an error occurrence"""
        if not PROMETHEUS_AVAILABLE:
            return

        self.errors_counter.labels(component=component, error_type=error_type).inc()

    def record_recovery_action(self, action_type: str):
        """Record a recovery action"""
        if not PROMETHEUS_AVAILABLE:
            return

        self.recovery_actions_counter.labels(action_type=action_type).inc()

    def set_system_info(self, version: str, build: str, environment: str):
        """Set system information"""
        if not PROMETHEUS_AVAILABLE:
            return

        self.system_info.info(
            {
                "version": version,
                "build": build,
                "environment": environment,
                "start_time": datetime.now().isoformat(),
            }
        )

    def get_trading_metrics(self) -> TradingMetrics:
        """Get current trading metrics"""
        return self.trading_metrics

    def reset_daily_metrics(self):
        """Reset daily metrics (called at start of each day)"""
        if not PROMETHEUS_AVAILABLE:
            return

        self.trading_metrics.daily_pnl = 0.0
        self.daily_pnl_gauge.set(0.0)

        logger.info("Daily metrics reset")


# ============================================================================
# GRAFANA DASHBOARD CONFIGURATION
# ============================================================================


def get_grafana_dashboard_config() -> Dict[str, Any]:
    """Generate Grafana dashboard configuration for autonomous OS metrics"""

    dashboard = {
        "dashboard": {
            "id": None,
            "title": "FATDOG Autonomous OS - Trading Metrics",
            "tags": ["fatdog", "trading", "autonomous"],
            "timezone": "browser",
            "panels": [
                {
                    "id": 1,
                    "title": "System Overview",
                    "type": "stat",
                    "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0},
                    "targets": [
                        {"expr": "autonomous_os_cpu_percent", "legendFormat": "CPU %"},
                        {
                            "expr": "autonomous_os_memory_percent",
                            "legendFormat": "Memory %",
                        },
                        {
                            "expr": "autonomous_os_disk_percent",
                            "legendFormat": "Disk %",
                        },
                    ],
                    "fieldConfig": {
                        "defaults": {
                            "unit": "percent",
                            "thresholds": {
                                "steps": [
                                    {"color": "green", "value": None},
                                    {"color": "yellow", "value": 70},
                                    {"color": "red", "value": 90},
                                ]
                            },
                        }
                    },
                },
                {
                    "id": 2,
                    "title": "Trading Performance",
                    "type": "stat",
                    "gridPos": {"h": 8, "w": 12, "x": 12, "y": 0},
                    "targets": [
                        {"expr": "trading_total_pnl_usd", "legendFormat": "Total PnL"},
                        {"expr": "trading_daily_pnl_usd", "legendFormat": "Daily PnL"},
                        {"expr": "trading_win_rate", "legendFormat": "Win Rate"},
                    ],
                    "fieldConfig": {
                        "defaults": {
                            "unit": "short",
                            "thresholds": {
                                "steps": [
                                    {"color": "red", "value": None},
                                    {"color": "yellow", "value": 0},
                                    {"color": "green", "value": 100},
                                ]
                            },
                        }
                    },
                },
                {
                    "id": 3,
                    "title": "Trade Counters",
                    "type": "graph",
                    "gridPos": {"h": 8, "w": 12, "x": 0, "y": 8},
                    "targets": [
                        {
                            "expr": "rate(trading_total_trades_total[5m])",
                            "legendFormat": "Trades/sec",
                        },
                        {
                            "expr": "rate(trading_winning_trades_total[5m])",
                            "legendFormat": "Wins/sec",
                        },
                        {
                            "expr": "rate(trading_losing_trades_total[5m])",
                            "legendFormat": "Losses/sec",
                        },
                    ],
                    "yAxes": [{"label": "Rate per second"}],
                },
                {
                    "id": 4,
                    "title": "Positions & Exposure",
                    "type": "graph",
                    "gridPos": {"h": 8, "w": 12, "x": 12, "y": 8},
                    "targets": [
                        {
                            "expr": "trading_open_positions",
                            "legendFormat": "Open Positions",
                        },
                        {
                            "expr": "trading_total_exposure_usd",
                            "legendFormat": "Total Exposure ($)",
                        },
                    ],
                    "yAxes": [{"label": "Count / USD"}],
                },
                {
                    "id": 5,
                    "title": "API Performance",
                    "type": "graph",
                    "gridPos": {"h": 8, "w": 12, "x": 0, "y": 16},
                    "targets": [
                        {
                            "expr": "rate(api_requests_total[5m])",
                            "legendFormat": "{{endpoint}} - {{method}}",
                        }
                    ],
                    "yAxes": [{"label": "Requests/sec"}],
                },
                {
                    "id": 6,
                    "title": "Error Rate",
                    "type": "graph",
                    "gridPos": {"h": 8, "w": 12, "x": 12, "y": 16},
                    "targets": [
                        {
                            "expr": "rate(autonomous_os_errors_total[5m])",
                            "legendFormat": "{{component}} - {{error_type}}",
                        }
                    ],
                    "yAxes": [{"label": "Errors/sec"}],
                },
                {
                    "id": 7,
                    "title": "Recovery Actions",
                    "type": "stat",
                    "gridPos": {"h": 4, "w": 24, "x": 0, "y": 24},
                    "targets": [
                        {
                            "expr": "increase(autonomous_os_recovery_actions_total[1h])",
                            "legendFormat": "{{action_type}}",
                        }
                    ],
                },
            ],
            "time": {"from": "now-1h", "to": "now"},
            "refresh": "5s",
        }
    }

    return dashboard


def install_prometheus_client():
    """Install prometheus_client if not available"""
    import subprocess
    import sys

    try:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "prometheus_client"]
        )
        return True
    except subprocess.CalledProcessError:
        return False


# Export for easy import
__all__ = [
    "MetricsCollector",
    "TradingMetrics",
    "get_grafana_dashboard_config",
    "install_prometheus_client",
    "PROMETHEUS_AVAILABLE",
]
