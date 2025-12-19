"""
FATDOG Trading System - Health Monitoring and Circuit Breaker
CRITICAL: Prevent cascading failures in real money trading
"""

import asyncio
import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from enum import Enum
import json
import traceback
from collections import deque

logger = logging.getLogger(__name__)


class HealthStatus(Enum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    CRITICAL = "CRITICAL"
    CIRCUIT_OPEN = "CIRCUIT_OPEN"


class CircuitState(Enum):
    CLOSED = "CLOSED"  # Normal operation
    OPEN = "OPEN"  # Circuit is open, blocking calls
    HALF_OPEN = "HALF_OPEN"  # Testing if service has recovered


@dataclass
class HealthMetric:
    """Individual health metric"""

    name: str
    value: float
    threshold: float
    is_critical: bool = False
    last_updated: datetime = field(default_factory=datetime.utcnow)


@dataclass
class ServiceHealth:
    """Health status for a service"""

    name: str
    status: HealthStatus
    metrics: Dict[str, HealthMetric] = field(default_factory=dict)
    error_count: int = 0
    last_error: Optional[str] = None
    last_check: datetime = field(default_factory=datetime.utcnow)
    consecutive_failures: int = 0


class CircuitBreaker:
    """
    Circuit breaker to prevent cascading failures
    """

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 60.0,
        expected_exception: type = Exception,
    ):
        """
        Args:
            failure_threshold: Number of failures before opening circuit
            recovery_timeout: Seconds to wait before trying again
            expected_exception: Exception type that counts as failure
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.expected_exception = expected_exception

        self.failure_count = 0
        self.last_failure_time: Optional[float] = None
        self.state = CircuitState.CLOSED

        # Track statistics
        self.total_calls = 0
        self.successful_calls = 0
        self.failed_calls = 0

    def __call__(self, func):
        """Decorator to wrap functions with circuit breaker"""
        if asyncio.iscoroutinefunction(func):
            return self._async_wrapper(func)
        else:
            return self._sync_wrapper(func)

    async def _async_wrapper(self, func):
        async def wrapper(*args, **kwargs):
            return await self.call_async(func, *args, **kwargs)

        return wrapper

    def _sync_wrapper(self, func):
        def wrapper(*args, **kwargs):
            return self.call_sync(func, *args, **kwargs)

        return wrapper

    async def call_async(self, func: Callable, *args, **kwargs):
        """Call async function with circuit breaker protection"""
        self.total_calls += 1

        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitState.HALF_OPEN
                logger.info("🔄 Circuit breaker attempting reset")
            else:
                raise ConnectionError("Circuit breaker is OPEN")

        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except self.expected_exception as e:
            self._on_failure()
            raise e

    def call_sync(self, func: Callable, *args, **kwargs):
        """Call sync function with circuit breaker protection"""
        self.total_calls += 1

        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitState.HALF_OPEN
                logger.info("🔄 Circuit breaker attempting reset")
            else:
                raise ConnectionError("Circuit breaker is OPEN")

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except self.expected_exception as e:
            self._on_failure()
            raise e

    def _should_attempt_reset(self) -> bool:
        """Check if circuit should attempt reset"""
        if self.last_failure_time is None:
            return False
        return time.time() - self.last_failure_time >= self.recovery_timeout

    def _on_success(self):
        """Handle successful call"""
        self.successful_calls += 1
        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            logger.info("✅ Circuit breaker reset to CLOSED")

    def _on_failure(self):
        """Handle failed call"""
        self.failed_calls += 1
        self.failure_count += 1
        self.last_failure_time = time.time()

        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            logger.error(
                f"🚨 Circuit breaker OPENED after {self.failure_count} failures"
            )

    def get_stats(self) -> Dict[str, Any]:
        """Get circuit breaker statistics"""
        return {
            "state": self.state.value,
            "failure_count": self.failure_count,
            "failure_threshold": self.failure_threshold,
            "total_calls": self.total_calls,
            "successful_calls": self.successful_calls,
            "failed_calls": self.failed_calls,
            "success_rate": self.successful_calls / max(self.total_calls, 1) * 100,
        }


class HealthMonitor:
    """
    Central health monitoring for the FATDOG trading system
    """

    def __init__(self):
        self.services: Dict[str, ServiceHealth] = {}
        self.circuit_breakers: Dict[str, CircuitBreaker] = {}
        self.global_metrics: Dict[str, HealthMetric] = {}
        self.health_history: deque = deque(maxlen=1000)
        self.monitoring = False
        self.monitor_task: Optional[asyncio.Task] = None

        # Global statistics
        self.successful_calls = 0
        self.total_operations = 0

        # Critical thresholds
        self.CRITICAL_ERROR_RATE = 0.1  # 10% error rate
        self.CRITICAL_LATENCY = 5.0  # 5 seconds
        self.MAX_CONSECUTIVE_FAILURES = 5

        # Initialize global metrics
        self._init_global_metrics()

    def _init_global_metrics(self):
        """Initialize global health metrics"""
        self.global_metrics["system_uptime"] = HealthMetric(
            "system_uptime", 0.0, float("inf"), False
        )
        self.global_metrics["total_errors"] = HealthMetric(
            "total_errors", 0.0, float("inf"), True
        )
        self.global_metrics["error_rate"] = HealthMetric(
            "error_rate", 0.0, self.CRITICAL_ERROR_RATE, True
        )

    def register_service(self, name: str, critical: bool = True) -> None:
        """Register a service for monitoring"""
        self.services[name] = ServiceHealth(name=name, status=HealthStatus.HEALTHY)

        if critical:
            self.circuit_breakers[name] = CircuitBreaker(
                failure_threshold=self.MAX_CONSECUTIVE_FAILURES, recovery_timeout=60.0
            )

        logger.info(f"📊 Registered service for monitoring: {name}")

    def update_metric(
        self,
        service_name: str,
        metric_name: str,
        value: float,
        threshold: Optional[float] = None,
        is_critical: bool = False,
    ) -> None:
        """Update a health metric for a service"""
        if service_name not in self.services:
            self.register_service(service_name)

        service = self.services[service_name]
        service.metrics[metric_name] = HealthMetric(
            name=metric_name,
            value=value,
            threshold=threshold or float("inf"),
            is_critical=is_critical,
        )
        service.last_check = datetime.utcnow()

        # Check if metric breaches threshold
        if is_critical and value > threshold:
            self._handle_critical_metric(service_name, metric_name, value, threshold)

    def report_error(
        self,
        service_name: str,
        error: Exception,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Report an error for a service"""
        if service_name not in self.services:
            self.register_service(service_name)

        service = self.services[service_name]
        service.error_count += 1
        service.consecutive_failures += 1
        service.last_error = str(error)
        service.last_check = datetime.utcnow()

        # Update global error metrics
        self.global_metrics["total_errors"].value += 1

        # Check circuit breaker
        if service_name in self.circuit_breakers:
            self.circuit_breakers[service_name]._on_failure()
            if self.circuit_breakers[service_name].state == CircuitState.OPEN:
                service.status = HealthStatus.CIRCUIT_OPEN
                logger.critical(f"🚨 Circuit breaker OPENED for {service_name}")

        # Log error with context
        error_info = {
            "service": service_name,
            "error": str(error),
            "type": type(error).__name__,
            "timestamp": datetime.utcnow().isoformat(),
            "context": context or {},
        }

        self.health_history.append(error_info)
        logger.error(f"❌ Service error [{service_name}]: {error}")

        # Check if service status should be degraded
        self._evaluate_service_health(service_name)

    def report_success(self, service_name: str) -> None:
        """Report a successful operation for a service"""
        if service_name not in self.services:
            self.register_service(service_name)

        service = self.services[service_name]
        service.consecutive_failures = 0
        service.last_check = datetime.utcnow()

        # Update circuit breaker
        if service_name in self.circuit_breakers:
            self.circuit_breakers[service_name]._on_success()
            if service.status == HealthStatus.CIRCUIT_OPEN:
                service.status = HealthStatus.HEALTHY
                logger.info(f"✅ Service {service_name} recovered")

    def _handle_critical_metric(
        self, service_name: str, metric_name: str, value: float, threshold: float
    ) -> None:
        """Handle critical metric breach"""
        service = self.services[service_name]

        if service.status != HealthStatus.CRITICAL:
            service.status = HealthStatus.CRITICAL
            logger.critical(
                f"🚨 CRITICAL: {service_name} metric {metric_name} = {value} "
                f"(threshold: {threshold})"
            )

    def _evaluate_service_health(self, service_name: str) -> None:
        """Evaluate overall service health"""
        if service_name not in self.services:
            return

        service = self.services[service_name]

        # Check consecutive failures
        if service.consecutive_failures >= self.MAX_CONSECUTIVE_FAILURES:
            if service.status != HealthStatus.CRITICAL:
                service.status = HealthStatus.CRITICAL
                logger.error(f"❌ Service {service_name} in CRITICAL state")

        # Check error rate
        total_operations = service.error_count + self.successful_calls
        if total_operations > 0:
            error_rate = service.error_count / total_operations
            if error_rate > self.CRITICAL_ERROR_RATE:
                if service.status != HealthStatus.DEGRADED:
                    service.status = HealthStatus.DEGRADED
                    logger.warning(
                        f"⚠️ Service {service_name} DEGRADED (error rate: {error_rate:.1%})"
                    )

    async def start_monitoring(self, check_interval: float = 30.0) -> None:
        """Start continuous health monitoring"""
        if self.monitoring:
            return

        self.monitoring = True
        self.monitor_task = asyncio.create_task(self._monitor_loop(check_interval))
        logger.info("🔍 Started health monitoring")

    async def stop_monitoring(self) -> None:
        """Stop health monitoring"""
        if not self.monitoring:
            return

        self.monitoring = False
        if self.monitor_task:
            self.monitor_task.cancel()
            try:
                await self.monitor_task
            except asyncio.CancelledError:
                pass
        logger.info("⏹️ Stopped health monitoring")

    async def _monitor_loop(self, check_interval: float) -> None:
        """Main monitoring loop"""
        start_time = time.time()

        while self.monitoring:
            try:
                # Update global metrics
                uptime = time.time() - start_time
                self.global_metrics["system_uptime"].value = uptime

                # Check all services
                await self._check_all_services()

                # Generate health report
                await self._generate_health_report()

                await asyncio.sleep(check_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"❌ Health monitor error: {e}")
                await asyncio.sleep(check_interval)

    async def _check_all_services(self) -> None:
        """Check health of all registered services"""
        for service_name, service in self.services.items():
            # Check if service is stale (no recent updates)
            if datetime.utcnow() - service.last_check > timedelta(minutes=5):
                if service.status != HealthStatus.DEGRADED:
                    service.status = HealthStatus.DEGRADED
                    logger.warning(
                        f"⚠️ Service {service_name} stale (no updates for 5 minutes)"
                    )

    async def _generate_health_report(self) -> None:
        """Generate periodic health report"""
        report = {
            "timestamp": datetime.utcnow().isoformat(),
            "global_metrics": {
                k: {
                    "value": v.value,
                    "threshold": v.threshold,
                    "is_critical": v.is_critical,
                }
                for k, v in self.global_metrics.items()
            },
            "services": {},
        }

        for name, service in self.services.items():
            service_report = {
                "status": service.status.value,
                "error_count": service.error_count,
                "consecutive_failures": service.consecutive_failures,
                "last_error": service.last_error,
                "last_check": service.last_check.isoformat(),
            }

            if name in self.circuit_breakers:
                service_report["circuit_breaker"] = self.circuit_breakers[
                    name
                ].get_stats()

            report["services"][name] = service_report

        # Log summary
        healthy = sum(
            1 for s in self.services.values() if s.status == HealthStatus.HEALTHY
        )
        total = len(self.services)

        logger.info(f"📊 Health Report: {healthy}/{total} services healthy")

        # Save report to file
        try:
            with open("health_report.json", "w") as f:
                json.dump(report, f, indent=2)
        except Exception as e:
            logger.warning(f"⚠️ Failed to save health report: {e}")

    def get_health_summary(self) -> Dict[str, Any]:
        """Get current health summary"""
        summary = {
            "timestamp": datetime.utcnow().isoformat(),
            "overall_status": HealthStatus.HEALTHY.value,
            "services": {},
            "global_metrics": {k: v.value for k, v in self.global_metrics.items()},
        }

        # Determine overall status
        for service in self.services.values():
            if service.status == HealthStatus.CRITICAL:
                summary["overall_status"] = HealthStatus.CRITICAL.value
                break
            elif service.status == HealthStatus.CIRCUIT_OPEN:
                summary["overall_status"] = HealthStatus.CIRCUIT_OPEN.value
                break
            elif service.status == HealthStatus.DEGRADED:
                summary["overall_status"] = HealthStatus.DEGRADED.value

        # Add service details
        for name, service in self.services.items():
            service_summary = {
                "status": service.status.value,
                "error_count": service.error_count,
                "consecutive_failures": service.consecutive_failures,
                "last_error": service.last_error,
            }

            if name in self.circuit_breakers:
                service_summary["circuit_breaker"] = self.circuit_breakers[
                    name
                ].get_stats()

            summary["services"][name] = service_summary

        return summary


# Global health monitor instance
health_monitor = HealthMonitor()


# Decorator for automatic health monitoring
def monitor_health(
    service_name: str, latency_threshold: float = 5.0, error_threshold: float = 0.1
):
    """
    Decorator to automatically monitor function health

    Usage:
        @monitor_health("trade_executor", latency_threshold=2.0)
        async def execute_order():
            pass
    """

    def decorator(func):
        if asyncio.iscoroutinefunction(func):
            return _async_monitor_wrapper(
                func, service_name, latency_threshold, error_threshold
            )
        else:
            return _sync_monitor_wrapper(
                func, service_name, latency_threshold, error_threshold
            )

    def _async_monitor_wrapper(func, service_name, latency_threshold, error_threshold):
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)

                # Report success and latency
                latency = time.time() - start_time
                health_monitor.update_metric(
                    service_name, "latency", latency, latency_threshold, True
                )
                health_monitor.report_success(service_name)

                return result
            except Exception as e:
                # Report error
                health_monitor.report_error(
                    service_name,
                    e,
                    {
                        "function": func.__name__,
                        "args": str(args)[:100],
                        "kwargs": str(kwargs)[:100],
                    },
                )
                raise e

        return wrapper

    def _sync_monitor_wrapper(func, service_name, latency_threshold, error_threshold):
        def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = func(*args, **kwargs)

                # Report success and latency
                latency = time.time() - start_time
                health_monitor.update_metric(
                    service_name, "latency", latency, latency_threshold, True
                )
                health_monitor.report_success(service_name)

                return result
            except Exception as e:
                # Report error
                health_monitor.report_error(
                    service_name,
                    e,
                    {
                        "function": func.__name__,
                        "args": str(args)[:100],
                        "kwargs": str(kwargs)[:100],
                    },
                )
                raise e

        return wrapper

    return decorator
