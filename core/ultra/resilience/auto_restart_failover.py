#!/usr/bin/env python3
"""
AUTO-RESTART & FAILOVER SYSTEM - FATDOG V2
==========================================
Complete system resilience with automatic recovery,
health monitoring, and failover mechanisms.
"""

import asyncio
import logging
import psutil
import signal
import sys
import os
import json
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, asdict
from enum import Enum
from pathlib import Path
import aiohttp
import subprocess

# Import trading errors
from ..core.trading_errors import TradingError, ErrorSeverity

logger = logging.getLogger(__name__)


class SystemStatus(Enum):
    """System health status"""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    CRITICAL = "critical"
    FAILED = "failed"


class ComponentType(Enum):
    """System component types"""

    WEBSOCKET = "websocket"
    API_CLIENT = "api_client"
    RISK_MANAGER = "risk_manager"
    TRADING_ENGINE = "trading_engine"
    MONITORING = "monitoring"
    DATABASE = "database"


@dataclass
class HealthCheck:
    """Health check configuration"""

    name: str
    component_type: ComponentType
    check_function: Callable
    interval: int = 30  # seconds
    timeout: int = 10  # seconds
    max_failures: int = 3
    critical: bool = True

    def __post_init__(self):
        self.failure_count = 0
        self.last_check = None
        self.last_status = SystemStatus.HEALTHY


@dataclass
class SystemMetrics:
    """System performance metrics"""

    cpu_percent: float
    memory_percent: float
    disk_percent: float
    network_io: Dict[str, int]
    process_count: int
    uptime: float
    timestamp: datetime

    @classmethod
    def collect(cls) -> "SystemMetrics":
        """Collect current system metrics"""
        return cls(
            cpu_percent=psutil.cpu_percent(interval=1),
            memory_percent=psutil.virtual_memory().percent,
            disk_percent=psutil.disk_usage("/").percent,
            network_io=dict(psutil.net_io_counters()._asdict()),
            process_count=len(psutil.pids()),
            uptime=time.time() - psutil.boot_time(),
            timestamp=datetime.utcnow(),
        )


class FailoverManager:
    """Manages failover scenarios and recovery actions"""

    def __init__(self, trading_engine, monitoring_dashboard):
        self.trading_engine = trading_engine
        self.monitoring_dashboard = monitoring_dashboard
        self.failover_actions: Dict[str, Callable] = {}
        self.recovery_history: List[Dict] = []

        # Setup default failover actions
        self._setup_failover_actions()

    def _setup_failover_actions(self):
        """Setup default failover actions"""
        self.failover_actions = {
            "websocket_reconnect": self._failover_websocket,
            "api_client_reset": self._failover_api_client,
            "risk_manager_restart": self._failover_risk_manager,
            "trading_engine_reset": self._failover_trading_engine,
            "system_restart": self._failover_system_restart,
            "emergency_stop": self._emergency_stop_trading,
        }

    async def execute_failover(
        self, action_name: str, context: Dict[str, Any] = None
    ) -> bool:
        """Execute a failover action"""
        try:
            if action_name not in self.failover_actions:
                logger.error(f"Unknown failover action: {action_name}")
                return False

            logger.warning(f"Executing failover action: {action_name}")

            action_func = self.failover_actions[action_name]
            result = await action_func(context or {})

            # Record recovery attempt
            self.recovery_history.append(
                {
                    "action": action_name,
                    "context": context,
                    "result": result,
                    "timestamp": datetime.utcnow().isoformat(),
                }
            )

            logger.info(f"Failover action {action_name} completed: {result}")
            return result

        except Exception as e:
            logger.error(f"Failover action {action_name} failed: {e}")
            return False

    async def _failover_websocket(self, context: Dict) -> bool:
        """Failover: Reconnect WebSocket"""
        try:
            if hasattr(self.trading_engine, "websocket_client"):
                await self.trading_engine.websocket_client.disconnect()
                await asyncio.sleep(2)
                await self.trading_engine.websocket_client.connect()
                return True
            return False
        except Exception as e:
            logger.error(f"WebSocket failover failed: {e}")
            return False

    async def _failover_api_client(self, context: Dict) -> bool:
        """Failover: Reset API client"""
        try:
            if hasattr(self.trading_engine, "api_client"):
                # Test API connectivity
                test_result = await self.trading_engine.api_client.test_connectivity()
                return test_result
            return False
        except Exception as e:
            logger.error(f"API client failover failed: {e}")
            return False

    async def _failover_risk_manager(self, context: Dict) -> bool:
        """Failover: Restart risk manager"""
        try:
            if hasattr(self.trading_engine, "risk_manager"):
                # Reset risk manager state
                self.trading_engine.risk_manager.reset_state()
                return True
            return False
        except Exception as e:
            logger.error(f"Risk manager failover failed: {e}")
            return False

    async def _failover_trading_engine(self, context: Dict) -> bool:
        """Failover: Reset trading engine"""
        try:
            # Cancel all open orders
            await self.trading_engine.cancel_all_orders()

            # Update positions and orders
            await self.trading_engine.update_positions()
            await self.trading_engine.update_orders()

            return True
        except Exception as e:
            logger.error(f"Trading engine failover failed: {e}")
            return False

    async def _failover_system_restart(self, context: Dict) -> bool:
        """Failover: System restart"""
        try:
            logger.critical("Executing system restart failover")

            # Save current state
            await self._save_system_state()

            # Schedule restart after delay
            asyncio.create_task(self._delayed_restart(10))

            return True
        except Exception as e:
            logger.error(f"System restart failover failed: {e}")
            return False

    async def _emergency_stop_trading(self, context: Dict) -> bool:
        """Emergency stop all trading activities"""
        try:
            logger.critical("Emergency stop activated - canceling all orders")

            # Cancel all open orders
            await self.trading_engine.cancel_all_orders()

            # Disable trading
            if hasattr(self.trading_engine, "trading_enabled"):
                self.trading_engine.trading_enabled = False

            # Send alert
            from ..core.trading_errors import TradingError, ErrorSeverity

            emergency_error = TradingError(
                "Emergency stop activated", ErrorSeverity.CRITICAL, context=context
            )

            return True
        except Exception as e:
            logger.error(f"Emergency stop failed: {e}")
            return False

    async def _save_system_state(self):
        """Save current system state before restart"""
        try:
            state_file = Path("system_state_backup.json")

            state_data = {
                "timestamp": datetime.utcnow().isoformat(),
                "positions": self.trading_engine.get_position_summary(),
                "orders": len(self.trading_engine.open_orders),
                "metrics": asdict(SystemMetrics.collect()),
            }

            with open(state_file, "w") as f:
                json.dump(state_data, f, indent=2, default=str)

            logger.info("System state saved before restart")

        except Exception as e:
            logger.error(f"Failed to save system state: {e}")

    async def _delayed_restart(self, delay: int):
        """Execute system restart after delay"""
        await asyncio.sleep(delay)
        logger.critical("System restarting now")
        os.execv(sys.executable, ["python"] + sys.argv)


class AutoRestartManager:
    """Manages automatic system restarts based on health conditions"""

    def __init__(self, failover_manager: FailoverManager):
        self.failover_manager = failover_manager
        self.restart_conditions: Dict[str, Dict] = {}
        self.restart_history: List[Dict] = []
        self.max_restarts_per_hour = 3
        self.restart_cooldown = 3600  # 1 hour

        # Setup default restart conditions
        self._setup_restart_conditions()

    def _setup_restart_conditions(self):
        """Setup default restart conditions"""
        self.restart_conditions = {
            "memory_high": {
                "threshold": 90,  # 90% memory usage
                "duration": 300,  # 5 minutes
                "action": "system_restart",
            },
            "cpu_high": {
                "threshold": 95,  # 95% CPU usage
                "duration": 600,  # 10 minutes
                "action": "system_restart",
            },
            "websocket_failures": {
                "threshold": 10,  # 10 consecutive failures
                "duration": 60,  # 1 minute
                "action": "websocket_reconnect",
            },
            "api_failures": {
                "threshold": 5,  # 5 consecutive failures
                "duration": 120,  # 2 minutes
                "action": "api_client_reset",
            },
            "critical_errors": {
                "threshold": 3,  # 3 critical errors
                "duration": 60,  # 1 minute
                "action": "emergency_stop",
            },
        }

    async def check_restart_conditions(
        self, metrics: SystemMetrics, health_checks: Dict[str, HealthCheck]
    ):
        """Check if any restart conditions are met"""
        current_time = time.time()

        # Check system metrics
        for condition_name, condition in self.restart_conditions.items():
            if await self._evaluate_condition(
                condition_name, condition, metrics, health_checks
            ):
                if await self._can_restart():
                    logger.warning(f"Restart condition triggered: {condition_name}")
                    success = await self.failover_manager.execute_failover(
                        condition["action"]
                    )

                    self.restart_history.append(
                        {
                            "condition": condition_name,
                            "action": condition["action"],
                            "success": success,
                            "timestamp": datetime.utcnow().isoformat(),
                        }
                    )

                    if success:
                        logger.info(
                            f"Restart action executed for condition: {condition_name}"
                        )

    async def _evaluate_condition(
        self,
        condition_name: str,
        condition: Dict,
        metrics: SystemMetrics,
        health_checks: Dict[str, HealthCheck],
    ) -> bool:
        """Evaluate if a specific condition is met"""
        try:
            if condition_name == "memory_high":
                return metrics.memory_percent >= condition["threshold"]

            elif condition_name == "cpu_high":
                return metrics.cpu_percent >= condition["threshold"]

            elif condition_name == "websocket_failures":
                ws_check = health_checks.get("websocket")
                return ws_check and ws_check.failure_count >= condition["threshold"]

            elif condition_name == "api_failures":
                api_check = health_checks.get("api_client")
                return api_check and api_check.failure_count >= condition["threshold"]

            elif condition_name == "critical_errors":
                # Check recent critical errors in logs
                return await self._check_critical_errors(condition["threshold"])

            return False

        except Exception as e:
            logger.error(f"Error evaluating condition {condition_name}: {e}")
            return False

    async def _check_critical_errors(self, threshold: int) -> bool:
        """Check for recent critical errors"""
        try:
            # This would integrate with the error logging system
            # For now, return False as placeholder
            return False
        except Exception:
            return False

    async def _can_restart(self) -> bool:
        """Check if restart is allowed (rate limiting)"""
        current_time = time.time()
        recent_restarts = [
            r
            for r in self.restart_history
            if current_time - datetime.fromisoformat(r["timestamp"]).timestamp()
            < self.restart_cooldown
        ]

        return len(recent_restarts) < self.max_restarts_per_hour


class SystemHealthMonitor:
    """Comprehensive system health monitoring"""

    def __init__(self, trading_engine, monitoring_dashboard=None):
        self.trading_engine = trading_engine
        self.monitoring_dashboard = monitoring_dashboard

        # Health checks
        self.health_checks: Dict[str, HealthCheck] = {}

        # Failover and restart managers
        self.failover_manager = FailoverManager(trading_engine, monitoring_dashboard)
        self.restart_manager = AutoRestartManager(self.failover_manager)

        # Monitoring state
        self.is_running = False
        self.monitoring_task: Optional[asyncio.Task] = None

        # Setup health checks
        self._setup_health_checks()

    def _setup_health_checks(self):
        """Setup default health checks"""
        # WebSocket health check
        self.health_checks["websocket"] = HealthCheck(
            name="WebSocket Connection",
            component_type=ComponentType.WEBSOCKET,
            check_function=self._check_websocket_health,
            interval=30,
            timeout=10,
            max_failures=3,
            critical=True,
        )

        # API client health check
        self.health_checks["api_client"] = HealthCheck(
            name="API Client",
            component_type=ComponentType.API_CLIENT,
            check_function=self._check_api_client_health,
            interval=60,
            timeout=15,
            max_failures=3,
            critical=True,
        )

        # Risk manager health check
        self.health_checks["risk_manager"] = HealthCheck(
            name="Risk Manager",
            component_type=ComponentType.RISK_MANAGER,
            check_function=self._check_risk_manager_health,
            interval=120,
            timeout=10,
            max_failures=2,
            critical=True,
        )

        # Trading engine health check
        self.health_checks["trading_engine"] = HealthCheck(
            name="Trading Engine",
            component_type=ComponentType.TRADING_ENGINE,
            check_function=self._check_trading_engine_health,
            interval=60,
            timeout=10,
            max_failures=3,
            critical=True,
        )

        # System resources health check
        self.health_checks["system_resources"] = HealthCheck(
            name="System Resources",
            component_type=ComponentType.MONITORING,
            check_function=self._check_system_resources,
            interval=30,
            timeout=5,
            max_failures=5,
            critical=False,
        )

    async def _check_websocket_health(self) -> bool:
        """Check WebSocket connection health"""
        try:
            if hasattr(self.trading_engine, "websocket_client"):
                ws_client = self.trading_engine.websocket_client
                return (
                    ws_client.is_connected()
                    if hasattr(ws_client, "is_connected")
                    else False
                )
            return False
        except Exception as e:
            logger.error(f"WebSocket health check failed: {e}")
            return False

    async def _check_api_client_health(self) -> bool:
        """Check API client health"""
        try:
            if hasattr(self.trading_engine, "api_client"):
                # Test API connectivity
                result = await self.trading_engine.api_client.get_server_time()
                return result is not None
            return False
        except Exception as e:
            logger.error(f"API client health check failed: {e}")
            return False

    async def _check_risk_manager_health(self) -> bool:
        """Check risk manager health"""
        try:
            if hasattr(self.trading_engine, "risk_manager"):
                # Check risk manager is responsive
                risk_manager = self.trading_engine.risk_manager
                return (
                    hasattr(risk_manager, "active_positions")
                    and risk_manager.active_positions is not None
                )
            return False
        except Exception as e:
            logger.error(f"Risk manager health check failed: {e}")
            return False

    async def _check_trading_engine_health(self) -> bool:
        """Check trading engine health"""
        try:
            # Check if trading engine can access positions
            positions = await self.trading_engine.get_positions()
            return positions is not None
        except Exception as e:
            logger.error(f"Trading engine health check failed: {e}")
            return False

    async def _check_system_resources(self) -> bool:
        """Check system resources"""
        try:
            metrics = SystemMetrics.collect()

            # Check if resources are within acceptable limits
            if metrics.cpu_percent > 95:
                return False
            if metrics.memory_percent > 90:
                return False
            if metrics.disk_percent > 95:
                return False

            return True
        except Exception as e:
            logger.error(f"System resources health check failed: {e}")
            return False

    async def start_monitoring(self):
        """Start health monitoring"""
        if self.is_running:
            logger.warning("Health monitoring already running")
            return

        self.is_running = True
        self.monitoring_task = asyncio.create_task(self._monitoring_loop())
        logger.info("System health monitoring started")

    async def stop_monitoring(self):
        """Stop health monitoring"""
        if not self.is_running:
            return

        self.is_running = False

        if self.monitoring_task:
            self.monitoring_task.cancel()
            try:
                await self.monitoring_task
            except asyncio.CancelledError:
                pass

        logger.info("System health monitoring stopped")

    async def _monitoring_loop(self):
        """Main monitoring loop"""
        while self.is_running:
            try:
                # Collect system metrics
                metrics = SystemMetrics.collect()

                # Run health checks
                await self._run_health_checks()

                # Check restart conditions
                await self.restart_manager.check_restart_conditions(
                    metrics, self.health_checks
                )

                # Update monitoring dashboard
                if self.monitoring_dashboard:
                    await self._update_dashboard(metrics)

                # Wait before next check
                await asyncio.sleep(30)  # Check every 30 seconds

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Health monitoring loop error: {e}")
                await asyncio.sleep(60)  # Wait longer on error

    async def _run_health_checks(self):
        """Run all health checks"""
        for name, health_check in self.health_checks.items():
            try:
                # Skip if not time to check yet
                if (
                    health_check.last_check
                    and time.time() - health_check.last_check.timestamp()
                    < health_check.interval
                ):
                    continue

                # Run health check
                start_time = time.time()
                is_healthy = await asyncio.wait_for(
                    health_check.check_function(), timeout=health_check.timeout
                )
                check_duration = time.time() - start_time

                # Update health check status
                health_check.last_check = SystemMetrics.collect()

                if is_healthy:
                    health_check.failure_count = 0
                    health_check.last_status = SystemStatus.HEALTHY
                else:
                    health_check.failure_count += 1
                    if health_check.failure_count >= health_check.max_failures:
                        health_check.last_status = SystemStatus.FAILED

                        # Trigger failover if critical component
                        if health_check.critical:
                            await self._trigger_failover(name, health_check)
                    else:
                        health_check.last_status = SystemStatus.DEGRADED

                logger.debug(
                    f"Health check {name}: {health_check.last_status.value} ({check_duration:.2f}s)"
                )

            except asyncio.TimeoutError:
                health_check.failure_count += 1
                health_check.last_status = SystemStatus.FAILED
                logger.error(f"Health check {name} timed out")

            except Exception as e:
                health_check.failure_count += 1
                health_check.last_status = SystemStatus.FAILED
                logger.error(f"Health check {name} failed: {e}")

    async def _trigger_failover(self, component_name: str, health_check: HealthCheck):
        """Trigger failover for failed component"""
        try:
            logger.critical(f"Component {component_name} failed, triggering failover")

            # Determine appropriate failover action
            failover_action = self._get_failover_action(health_check.component_type)

            # Execute failover
            await self.failover_manager.execute_failover(
                failover_action,
                {"component": component_name, "health_check": health_check.name},
            )

        except Exception as e:
            logger.error(f"Failover trigger failed for {component_name}: {e}")

    def _get_failover_action(self, component_type: ComponentType) -> str:
        """Get appropriate failover action for component type"""
        action_map = {
            ComponentType.WEBSOCKET: "websocket_reconnect",
            ComponentType.API_CLIENT: "api_client_reset",
            ComponentType.RISK_MANAGER: "risk_manager_restart",
            ComponentType.TRADING_ENGINE: "trading_engine_reset",
            ComponentType.MONITORING: "system_restart",
        }

        return action_map.get(component_type, "system_restart")

    async def _update_dashboard(self, metrics: SystemMetrics):
        """Update monitoring dashboard with health status"""
        try:
            if self.monitoring_dashboard:
                # Update system health metrics
                health_status = {}
                for name, health_check in self.health_checks.items():
                    health_status[name] = health_check.last_status.value

                # Send to dashboard
                await self.monitoring_dashboard.update_system_health(
                    health_status, metrics
                )

        except Exception as e:
            logger.error(f"Failed to update dashboard: {e}")

    def get_health_summary(self) -> Dict[str, Any]:
        """Get summary of system health"""
        overall_status = SystemStatus.HEALTHY

        for health_check in self.health_checks.values():
            if (
                health_check.last_status == SystemStatus.FAILED
                and health_check.critical
            ):
                overall_status = SystemStatus.CRITICAL
                break
            elif health_check.last_status == SystemStatus.FAILED:
                overall_status = SystemStatus.DEGRADED
            elif (
                health_check.last_status == SystemStatus.DEGRADED
                and overall_status == SystemStatus.HEALTHY
            ):
                overall_status = SystemStatus.DEGRADED

        return {
            "overall_status": overall_status.value,
            "components": {
                name: {
                    "status": check.last_status.value,
                    "last_check": (
                        check.last_check.isoformat() if check.last_check else None
                    ),
                    "failure_count": check.failure_count,
                }
                for name, check in self.health_checks.items()
            },
            "failover_history": self.failover_manager.recovery_history[-10:],  # Last 10
            "restart_history": self.restart_manager.restart_history[-10:],  # Last 10
        }


# Global health monitor instance
_health_monitor: Optional[SystemHealthMonitor] = None


async def get_health_monitor() -> SystemHealthMonitor:
    """Get or create health monitor instance"""
    global _health_monitor
    if _health_monitor is None:
        # This would be initialized with actual trading engine
        pass
    return _health_monitor


async def initialize_health_monitor(trading_engine, monitoring_dashboard=None):
    """Initialize health monitor with trading components"""
    global _health_monitor
    _health_monitor = SystemHealthMonitor(trading_engine, monitoring_dashboard)
    await _health_monitor.start_monitoring()
    return _health_monitor


# Export main classes
__all__ = [
    "SystemHealthMonitor",
    "FailoverManager",
    "AutoRestartManager",
    "HealthCheck",
    "SystemMetrics",
    "SystemStatus",
    "ComponentType",
    "initialize_health_monitor",
    "get_health_monitor",
]
