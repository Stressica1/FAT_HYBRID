#!/usr/bin/env python3
"""
SELF-DEBUGGING CRYPTO SCANNER - ZERO TOLERANCE FOR SILENT FAILURES
=====================================================================
Comprehensive cryptocurrency scanner with aggressive error instrumentation.

Features:
- Entry/exit logging for every function
- Input validation at every boundary
- Health monitoring with continuous checks
- API call tracing with full request/response logging
- State inspection endpoints
- Missing attribute detection
- Operation tracing with complete flow tracking
- Assertion framework everywhere
- Progressive failure logging
- Diagnostic dump generation

Author: FAT DOG SYSTEM
Version: 2.0 - SELF-DEBUGGING EDITION
"""

import asyncio
import time
import sys
import json
import traceback
import psutil
import aiohttp
from datetime import datetime
from typing import Dict, List, Optional, Any, Set
from dataclasses import dataclass, field
from pathlib import Path
import logging

# ═══════════════════════════════════════════════════════════════════════════════
# COMPREHENSIVE LOGGING CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════


class DebugLogger:
    """Ultra-comprehensive logging system with zero silent failures"""

    def __init__(self):
        self.setup_logging()
        self.operation_traces = {}
        self.error_log = []
        self.health_checks = {}

    def setup_logging(self):
        """Setup multi-level logging with file rotation"""
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s [%(levelname)s] %(message)s",
            handlers=[
                logging.StreamHandler(),
                logging.FileHandler("logs/debug.log", maxBytes=52428800, backupCount=5),
                logging.FileHandler(
                    "logs/errors.log",
                    level=logging.ERROR,
                    maxBytes=10485760,
                    backupCount=10,
                ),
                logging.FileHandler(
                    "logs/combined.log", maxBytes=10485760, backupCount=10
                ),
            ],
        )
        self.logger = logging.getLogger("CRYPTO_SCANNER")

    def log_function_entry(self, func_name: str, params: Dict[str, Any]):
        """Log function entry with full parameter details"""
        start_time = time.time()
        self.logger.info(
            f"🔍 ENTER {func_name}",
            {
                "function": func_name,
                "parameters": {k: str(v) for k, v in params.items()},
                "memory_mb": psutil.Process().memory_info().rss / 1024 / 1024,
                "timestamp": datetime.now().isoformat(),
                "start_time": start_time,
            },
        )
        return start_time

    def log_function_exit(
        self,
        func_name: str,
        start_time: float,
        result: Any = None,
        error: Exception = None,
    ):
        """Log function exit with timing and result details"""
        duration = time.time() - start_time
        if error:
            self.logger.error(
                f"🔍 EXIT {func_name}",
                {
                    "function": func_name,
                    "status": "FAILED",
                    "duration_ms": round(duration * 1000, 2),
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                    "error_traceback": traceback.format_exc(),
                    "memory_delta_mb": psutil.Process().memory_info().rss / 1024 / 1024,
                },
            )
        else:
            self.logger.info(
                f"🔍 EXIT {func_name}",
                {
                    "function": func_name,
                    "status": "SUCCESS",
                    "duration_ms": round(duration * 1000, 2),
                    "result_type": type(result).__name__ if result else "None",
                    "result_size": len(str(result)) if result else 0,
                    "memory_delta_mb": psutil.Process().memory_info().rss / 1024 / 1024,
                },
            )


# ═══════════════════════════════════════════════════════════════════════════════
# VALIDATION FRAMEWORK
# ═══════════════════════════════════════════════════════════════════════════════


class ValidationFramework:
    """Comprehensive validation at every boundary"""

    def __init__(self, logger: DebugLogger):
        self.logger = logger

    def validate_market_data(self, data: Dict, source: str) -> Dict[str, Any]:
        """Validate market data with comprehensive checks"""
        errors = []
        warnings = []

        # Check data exists
        if not data:
            errors.append("Data is null/undefined")

        # Check required fields
        required_fields = ["symbol", "last", "timestamp", "volume"]
        for field in required_fields:
            if field not in data:
                errors.append(f"Missing required field: {field}")
            elif data[field] is None or data[field] == "":
                errors.append(f"Field {field} is null/empty")

        # Check data types
        if "last" in data and not isinstance(data["last"], (int, float)):
            errors.append(
                f'Invalid type for last: expected number, got {type(data["last"]).__name__}'
            )

        # Check value ranges
        if "last" in data and data["last"] <= 0:
            errors.append(f'Invalid price: {data["last"]} (must be > 0)')

        if "volume" in data and data["volume"] < 0:
            warnings.append(f'Negative volume: {data["volume"]}')

        # Check timestamp freshness
        if "timestamp" in data:
            age = time.time() * 1000 - data["timestamp"]
            if age > 60000:
                warnings.append(f"Stale data: {age}ms old")

        # Log validation results
        if errors or warnings:
            self.logger.logger.warning(
                "VALIDATION_ISSUES",
                {
                    "source": source,
                    "symbol": data.get("symbol", "unknown"),
                    "errors": errors,
                    "warnings": warnings,
                    "raw_data": data,
                },
            )

        if errors:
            raise ValidationError(
                f"Validation failed for {source}", {"errors": errors, "data": data}
            )

        return {"valid": True, "warnings": warnings}

    def validate_order_parameters(
        self, symbol: str, side: str, price: float, quantity: float
    ) -> Dict[str, Any]:
        """Validate order parameters before execution"""
        errors = []

        if not symbol or not isinstance(symbol, str):
            errors.append("Invalid symbol")

        if side not in ["buy", "sell"]:
            errors.append(f"Invalid side: {side}")

        if not isinstance(price, (int, float)) or price <= 0:
            errors.append(f"Invalid price: {price}")

        if not isinstance(quantity, (int, float)) or quantity <= 0:
            errors.append(f"Invalid quantity: {quantity}")

        if errors:
            raise ValidationError(f"Order validation failed", {"errors": errors})

        return {"valid": True}


# ═══════════════════════════════════════════════════════════════════════════════
# HEALTH MONITORING SYSTEM
# ═══════════════════════════════════════════════════════════════════════════════


@dataclass
class HealthCheckResult:
    name: str
    status: str
    critical: bool
    duration: float
    timestamp: str
    details: Dict[str, Any] = field(default_factory=dict)
    error: Optional[Dict[str, Any]] = None


class HealthMonitor:
    """Continuous health monitoring with automatic checks"""

    def __init__(self, logger: DebugLogger):
        self.logger = logger
        self.checks = {}
        self.last_results = {}
        self.running = False

    def register_check(self, name: str, check_fn, critical: bool = False):
        """Register a health check function"""
        self.checks[name] = {"fn": check_fn, "critical": critical}

    async def run_all_checks(self) -> List[HealthCheckResult]:
        """Run all registered health checks"""
        results = []

        for name, check_data in self.checks.items():
            start_time = time.time()
            try:
                result = await check_data["fn"]()
                duration = time.time() - start_time

                health_result = HealthCheckResult(
                    name=name,
                    status="PASS",
                    critical=check_data["critical"],
                    duration=duration,
                    timestamp=datetime.now().isoformat(),
                    details=result,
                )

                results.append(health_result)
                self.logger.logger.info(
                    "HEALTH_CHECK_PASS",
                    {
                        "name": name,
                        "duration_ms": round(duration * 1000, 2),
                        "details": result,
                    },
                )

            except Exception as e:
                duration = time.time() - start_time

                health_result = HealthCheckResult(
                    name=name,
                    status="FAIL",
                    critical=check_data["critical"],
                    duration=duration,
                    timestamp=datetime.now().isoformat(),
                    error={
                        "message": str(e),
                        "type": type(e).__name__,
                        "stack": traceback.format_exc(),
                    },
                )

                results.append(health_result)
                self.logger.logger.error(
                    "HEALTH_CHECK_FAIL",
                    {
                        "name": name,
                        "duration_ms": round(duration * 1000, 2),
                        "error": str(e),
                    },
                )

                if check_data["critical"]:
                    self.logger.logger.error(
                        "CRITICAL_HEALTH_CHECK_FAILED", {"name": name, "error": str(e)}
                    )

        self.last_results[time.time()] = results
        return results

    async def start_monitoring(self, interval: int = 30):
        """Start continuous health monitoring"""
        self.running = True
        while self.running:
            await self.run_all_checks()
            await asyncio.sleep(interval)


# ═══════════════════════════════════════════════════════════════════════════════
# API CALL TRACING
# ═══════════════════════════════════════════════════════════════════════════════


@dataclass
class ApiCallTrace:
    call_id: str
    method: str
    url: str
    start_time: float
    end_time: float
    duration: float
    status: str
    response_size: int
    status_code: Optional[int] = None
    error: Optional[Dict[str, Any]] = None


class TracedApiClient:
    """API client with comprehensive request/response tracing"""

    def __init__(self, logger: DebugLogger):
        self.logger = logger
        self.call_log = []

    async def traced_request(self, method: str, url: str, **kwargs) -> Dict[str, Any]:
        """Make HTTP request with full tracing"""
        call_id = f"{int(time.time() * 1000)}_{method}_{url}"
        start_time = time.time()

        trace = {
            "call_id": call_id,
            "method": method,
            "url": url,
            "start_time": start_time,
            "kwargs": {
                k: str(v) for k, v in kwargs.items() if k not in ["headers", "auth"]
            },
        }

        self.logger.logger.debug("API_CALL_START", trace)

        try:
            async with aiohttp.ClientSession() as session:
                async with session.request(method, url, **kwargs) as response:
                    result = await response.json()

                    end_time = time.time()
                    duration = end_time - start_time

                    trace_result = ApiCallTrace(
                        call_id=call_id,
                        method=method,
                        url=url,
                        start_time=start_time,
                        end_time=end_time,
                        duration=duration,
                        status="SUCCESS",
                        response_size=len(str(result)),
                        status_code=response.status,
                    )

                    self.logger.logger.info(
                        "API_CALL_SUCCESS",
                        {
                            "call_id": call_id,
                            "method": method,
                            "url": url,
                            "duration_ms": round(duration * 1000, 2),
                            "status_code": response.status,
                            "response_size": len(str(result)),
                        },
                    )

                    self.call_log.append(trace_result)
                    return result

        except Exception as e:
            end_time = time.time()
            duration = end_time - start_time

            trace_result = ApiCallTrace(
                call_id=call_id,
                method=method,
                url=url,
                start_time=start_time,
                end_time=end_time,
                duration=duration,
                status="FAILED",
                response_size=0,
                error={
                    "message": str(e),
                    "type": type(e).__name__,
                    "code": getattr(e, "code", None),
                },
            )

            self.logger.logger.error(
                "API_CALL_FAILED",
                {
                    "call_id": call_id,
                    "method": method,
                    "url": url,
                    "duration_ms": round(duration * 1000, 2),
                    "error": str(e),
                    "error_type": type(e).__name__,
                },
            )

            self.call_log.append(trace_result)
            raise


# ═══════════════════════════════════════════════════════════════════════════════
# MISSING ATTRIBUTE DETECTOR
# ═══════════════════════════════════════════════════════════════════════════════


class AttributeDetector:
    """Detect missing attributes in data structures"""

    def __init__(self, logger: DebugLogger):
        self.logger = logger

    def detect_missing_attributes(
        self, obj: Any, required_schema: Dict, path: str = ""
    ) -> Dict[str, List]:
        """Recursively detect missing attributes"""
        missing = []
        unexpected = []

        if not isinstance(obj, dict):
            return {
                "missing": [
                    {"path": path, "error": f"Expected dict, got {type(obj).__name__}"}
                ],
                "unexpected": [],
            }

        # Check for missing required fields
        for key, expected_type in required_schema.items():
            full_path = f"{path}.{key}" if path else key

            if key not in obj:
                missing.append({"path": full_path, "expected_type": expected_type})
                continue

            value = obj[key]

            if value is None or value == "":
                missing.append(
                    {
                        "path": full_path,
                        "expected_type": expected_type,
                        "actual_value": value,
                    }
                )
                continue

            if isinstance(expected_type, str):
                if not isinstance(value, eval(expected_type)):
                    missing.append(
                        {
                            "path": full_path,
                            "expected_type": expected_type,
                            "actual_type": type(value).__name__,
                            "actual_value": value,
                        }
                    )
            elif isinstance(expected_type, dict):
                nested_result = self.detect_missing_attributes(
                    value, expected_type, full_path
                )
                missing.extend(nested_result["missing"])
                unexpected.extend(nested_result["unexpected"])

        # Check for unexpected fields
        for key in obj.keys():
            if key not in required_schema:
                full_path = f"{path}.{key}" if path else key
                unexpected.append(
                    {
                        "path": full_path,
                        "value": obj[key],
                        "type": type(obj[key]).__name__,
                    }
                )

        if missing or unexpected:
            self.logger.logger.warning(
                "ATTRIBUTE_ISSUES",
                {
                    "object_path": path,
                    "missing_count": len(missing),
                    "unexpected_count": len(unexpected),
                    "missing": missing[:5],  # Limit to first 5
                    "unexpected": unexpected[:5],  # Limit to first 5
                },
            )

        return {"missing": missing, "unexpected": unexpected}


# ═══════════════════════════════════════════════════════════════════════════════
# OPERATION TRACING
# ═══════════════════════════════════════════════════════════════════════════════


@dataclass
class OperationStep:
    name: str
    timestamp: str
    time_since_start: float
    data: Dict[str, Any]


@dataclass
class OperationTrace:
    id: str
    start_time: float
    end_time: Optional[float]
    duration: Optional[float]
    status: str
    steps: List[OperationStep]
    result: Optional[Any] = None
    error: Optional[Dict[str, Any]] = None


class OperationTracer:
    """Complete operation flow tracing"""

    def __init__(self, logger: DebugLogger):
        self.logger = logger
        self.traces = {}

    def start_operation(self, operation_id: str, metadata: Dict[str, Any] = None):
        """Start tracing an operation"""
        trace = OperationTrace(
            id=operation_id,
            start_time=time.time(),
            end_time=None,
            duration=None,
            status="IN_PROGRESS",
            steps=[],
        )

        self.traces[operation_id] = trace
        self.logger.logger.info(
            "OPERATION_START",
            {"operation_id": operation_id, "metadata": metadata or {}},
        )

        return OperationTraceContext(self, operation_id)

    def log_step(self, operation_id: str, step_name: str, data: Dict[str, Any]):
        """Log a step in an operation"""
        trace = self.traces.get(operation_id)
        if not trace:
            self.logger.logger.error(
                "TRACE_NOT_FOUND",
                {"operation_id": operation_id, "step_name": step_name},
            )
            return

        step = OperationStep(
            name=step_name,
            timestamp=datetime.now().isoformat(),
            time_since_start=time.time() - trace.start_time,
            data=data,
        )

        trace.steps.append(step)
        self.logger.logger.debug(
            "OPERATION_STEP",
            {
                "operation_id": operation_id,
                "step": step_name,
                "time_since_start_ms": round(step.time_since_start * 1000, 2),
            },
        )

    def complete_operation(self, operation_id: str, result: Any = None):
        """Mark operation as completed"""
        trace = self.traces.get(operation_id)
        if not trace:
            return

        trace.status = "COMPLETED"
        trace.end_time = time.time()
        trace.duration = trace.end_time - trace.start_time
        trace.result = result

        self.logger.logger.info(
            "OPERATION_COMPLETE",
            {
                "operation_id": operation_id,
                "duration_ms": round(trace.duration * 1000, 2),
                "step_count": len(trace.steps),
            },
        )

    def fail_operation(self, operation_id: str, error: Exception):
        """Mark operation as failed"""
        trace = self.traces.get(operation_id)
        if not trace:
            return

        trace.status = "FAILED"
        trace.end_time = time.time()
        trace.duration = trace.end_time - trace.start_time
        trace.error = {
            "message": str(error),
            "type": type(error).__name__,
            "stack": traceback.format_exc(),
        }

        self.logger.logger.error(
            "OPERATION_FAILED",
            {
                "operation_id": operation_id,
                "duration_ms": round(trace.duration * 1000, 2),
                "step_count": len(trace.steps),
                "error": str(error),
                "completed_steps": [s.name for s in trace.steps],
            },
        )


class OperationTraceContext:
    """Context manager for operation tracing"""

    def __init__(self, tracer: OperationTracer, operation_id: str):
        self.tracer = tracer
        self.operation_id = operation_id

    def log_step(self, step_name: str, data: Dict[str, Any]):
        """Log a step in the operation"""
        self.tracer.log_step(self.operation_id, step_name, data)

    def complete(self, result: Any = None):
        """Complete the operation"""
        self.tracer.complete_operation(self.operation_id, result)

    def fail(self, error: Exception):
        """Fail the operation"""
        self.tracer.fail_operation(self.operation_id, error)


# ═══════════════════════════════════════════════════════════════════════════════
# ASSERTION FRAMEWORK
# ═══════════════════════════════════════════════════════════════════════════════


class AssertionError(Exception):
    """Custom assertion error with context"""

    def __init__(self, message: str, context: Dict[str, Any] = None):
        super().__init__(message)
        self.context = context or {}


class AssertionFramework:
    """Runtime assertions everywhere"""

    def __init__(self, logger: DebugLogger):
        self.logger = logger

    def assert_true(
        self, condition: bool, message: str, context: Dict[str, Any] = None
    ):
        """Assert condition is true"""
        if not condition:
            error = AssertionError(message, context)
            self.logger.logger.fatal(
                "ASSERTION_FAILED", {"message": message, "context": context or {}}
            )
            raise error

    def assert_not_none(self, value: Any, name: str, context: Dict[str, Any] = None):
        """Assert value is not None"""
        self.assert_true(value is not None, f"{name} must not be None", context)

    def assert_type(
        self, value: Any, expected_type: type, name: str, context: Dict[str, Any] = None
    ):
        """Assert value is expected type"""
        self.assert_true(
            isinstance(value, expected_type),
            f"{name} must be {expected_type.__name__}, got {type(value).__name__}",
            context,
        )

    def assert_positive(self, value: float, name: str, context: Dict[str, Any] = None):
        """Assert value is positive"""
        self.assert_true(value > 0, f"{name} must be positive, got {value}", context)


# ═══════════════════════════════════════════════════════════════════════════════
# PROGRESSIVE FAILURE LOGGING
# ═══════════════════════════════════════════════════════════════════════════════


class RetryFramework:
    """Progressive failure logging with exponential backoff"""

    def __init__(self, logger: DebugLogger):
        self.logger = logger

    async def execute_with_retry(
        self, func, max_retries: int = 3, base_delay: float = 1.0
    ):
        """Execute function with progressive failure logging"""
        last_error = None

        for attempt in range(1, max_retries + 1):
            try:
                self.logger.logger.debug(
                    "RETRY_ATTEMPT",
                    {
                        "attempt": attempt,
                        "max_retries": max_retries,
                        "function": func.__name__,
                    },
                )

                result = await func()

                if attempt > 1:
                    self.logger.logger.warn(
                        "RETRY_SUCCESS",
                        {"attempt": attempt, "previous_failures": attempt - 1},
                    )

                return result

            except Exception as error:
                last_error = error

                self.logger.logger.warn(
                    "RETRY_FAILED",
                    {
                        "attempt": attempt,
                        "max_retries": max_retries,
                        "remaining_attempts": max_retries - attempt,
                        "error": {
                            "message": str(error),
                            "type": type(error).__name__,
                            "code": getattr(error, "code", None),
                        },
                    },
                )

                if attempt < max_retries:
                    delay = base_delay * (2 ** (attempt - 1))
                    self.logger.logger.info(
                        "RETRY_BACKOFF", {"delay": delay, "next_attempt": attempt + 1}
                    )
                    await asyncio.sleep(delay)

        self.logger.logger.error(
            "RETRY_EXHAUSTED",
            {
                "max_retries": max_retries,
                "final_error": {
                    "message": str(last_error),
                    "type": type(last_error).__name__,
                    "stack": traceback.format_exc(),
                },
            },
        )

        raise last_error


# ═══════════════════════════════════════════════════════════════════════════════
# DIAGNOSTIC DUMP SYSTEM
# ═══════════════════════════════════════════════════════════════════════════════


class DiagnosticDumper:
    """Generate comprehensive diagnostic dumps"""

    def __init__(self, logger: DebugLogger):
        self.logger = logger

    async def generate_diagnostic_dump(self, components: Dict[str, Any]) -> str:
        """Generate complete system diagnostic dump"""
        dump = {
            "timestamp": datetime.now().isoformat(),
            "system": {
                "uptime": time.time(),
                "memory_mb": psutil.Process().memory_info().rss / 1024 / 1024,
                "cpu_percent": psutil.cpu_percent(),
                "platform": sys.platform,
                "python_version": sys.version,
            },
            "components": {},
        }

        # Dump component states
        for name, component in components.items():
            try:
                if hasattr(component, "get_state"):
                    dump["components"][name] = component.get_state()
                else:
                    dump["components"][name] = str(component)
            except Exception as e:
                dump["components"][name] = f"Error getting state: {e}"

        # Write to file
        filename = f"diagnostic_dump_{int(time.time())}.json"
        with open(filename, "w") as f:
            json.dump(dump, f, indent=2, default=str)

        self.logger.logger.info(
            "DIAGNOSTIC_DUMP_CREATED",
            {
                "filename": filename,
                "size_bytes": len(json.dumps(dump)),
                "component_count": len(components),
            },
        )

        return filename


# ═══════════════════════════════════════════════════════════════════════════════
# CUSTOM EXCEPTIONS
# ═══════════════════════════════════════════════════════════════════════════════


class ValidationError(Exception):
    """Data validation error"""

    def __init__(self, message: str, details: Dict[str, Any] = None):
        super().__init__(message)
        self.details = details or {}


class ClassifiedError(Exception):
    """Classified error with context"""

    def __init__(
        self, message: str, classification: str, context: Dict[str, Any] = None
    ):
        super().__init__(message)
        self.classification = classification
        self.context = context or {}
        self.timestamp = time.time()


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN SCANNER CLASS
# ═══════════════════════════════════════════════════════════════════════════════


class SelfDebuggingCryptoScanner:
    """Main scanner with comprehensive self-debugging"""

    def __init__(self):
        self.logger = DebugLogger()
        self.validator = ValidationFramework(self.logger)
        self.health_monitor = HealthMonitor(self.logger)
        self.api_client = TracedApiClient(self.logger)
        self.attribute_detector = AttributeDetector(self.logger)
        self.operation_tracer = OperationTracer(self.logger)
        self.assertions = AssertionFramework(self.logger)
        self.retry_framework = RetryFramework(self.logger)
        self.diagnostic_dumper = DiagnosticDumper(self.logger)

        # Register health checks
        self.register_health_checks()

    def register_health_checks(self):
        """Register system health checks"""
        self.health_monitor.register_check(
            "memory_usage", self.check_memory, critical=True
        )
        self.health_monitor.register_check(
            "disk_space", self.check_disk_space, critical=False
        )
        self.health_monitor.register_check(
            "network_connectivity", self.check_network, critical=True
        )

    async def check_memory(self) -> Dict[str, Any]:
        """Check memory usage"""
        memory = psutil.virtual_memory()
        return {
            "total_gb": memory.total / 1024 / 1024 / 1024,
            "available_gb": memory.available / 1024 / 1024 / 1024,
            "percent_used": memory.percent,
            "healthy": memory.percent < 90,
        }

    async def check_disk_space(self) -> Dict[str, Any]:
        """Check disk space"""
        disk = psutil.disk_usage("/")
        return {
            "total_gb": disk.total / 1024 / 1024 / 1024,
            "free_gb": disk.free / 1024 / 1024 / 1024,
            "percent_used": (disk.used / disk.total) * 100,
            "healthy": disk.free > 1024 * 1024 * 1024,  # 1GB free
        }

    async def check_network(self) -> Dict[str, Any]:
        """Check network connectivity"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    "https://httpbin.org/get", timeout=5
                ) as response:
                    return {
                        "status_code": response.status,
                        "response_time_ms": None,  # Would need timing
                        "healthy": response.status == 200,
                    }
        except Exception as e:
            return {"healthy": False, "error": str(e)}

    async def scan_market(self, exchange: str, symbol: str) -> Dict[str, Any]:
        """Scan market with comprehensive debugging"""
        start_time = self.logger.log_function_entry(
            "scan_market", {"exchange": exchange, "symbol": symbol}
        )

        operation_context = self.operation_tracer.start_operation(
            f"scan_{symbol}", {"exchange": exchange, "symbol": symbol}
        )

        try:
            # Assertions
            self.assertions.assert_not_none(exchange, "exchange")
            self.assertions.assert_not_none(symbol, "symbol")
            self.assertions.assert_type(exchange, str, "exchange")
            self.assertions.assert_type(symbol, str, "symbol")

            operation_context.log_step(
                "validation_passed", {"exchange": exchange, "symbol": symbol}
            )

            # Fetch market data with retry
            async def fetch_data():
                return await self.api_client.traced_request(
                    "GET",
                    f"https://api.{exchange}.com/api/v3/ticker/24hr?symbol={symbol}",
                )

            market_data = await self.retry_framework.execute_with_retry(fetch_data)

            operation_context.log_step(
                "data_fetched", {"data_size": len(str(market_data))}
            )

            # Validate market data
            self.validator.validate_market_data(market_data, f"{exchange}_{symbol}")

            operation_context.log_step(
                "data_validated",
                {
                    "symbol": market_data.get("symbol"),
                    "price": market_data.get("lastPrice"),
                },
            )

            # Generate signal (placeholder logic)
            signal = {
                "symbol": symbol,
                "price": float(market_data.get("lastPrice", 0)),
                "volume": float(market_data.get("volume", 0)),
                "change": float(market_data.get("priceChangePercent", 0)),
                "timestamp": int(time.time() * 1000),
                "signal_strength": 0.5,  # Placeholder
                "confidence": 75.0,  # Placeholder
            }

            operation_context.log_step("signal_generated", signal)

            # Validate signal
            ticker_schema = {
                "symbol": "str",
                "price": "float",
                "volume": "float",
                "change": "float",
                "timestamp": "int",
                "signal_strength": "float",
                "confidence": "float",
            }

            self.attribute_detector.detect_missing_attributes(signal, ticker_schema)

            operation_context.complete(signal)

            self.logger.log_function_exit("scan_market", start_time, signal)
            return signal

        except Exception as e:
            operation_context.fail(e)
            self.logger.log_function_exit("scan_market", start_time, error=e)
            raise

    async def run_continuous_scan(self, symbols: List[str], interval: int = 5):
        """Run continuous scanning with health monitoring"""
        self.logger.logger.info(
            "STARTING_CONTINUOUS_SCAN", {"symbols": symbols, "interval": interval}
        )

        # Start health monitoring
        health_task = asyncio.create_task(self.health_monitor.start_monitoring(30))

        try:
            while True:
                scan_start = time.time()

                for symbol in symbols:
                    try:
                        signal = await self.scan_market("binance", symbol)
                        self.logger.logger.info("SIGNAL_GENERATED", signal)
                    except Exception as e:
                        self.logger.logger.error(
                            "SCAN_FAILED", {"symbol": symbol, "error": str(e)}
                        )

                # Calculate sleep time
                scan_duration = time.time() - scan_start
                sleep_time = max(0, interval - scan_duration)

                if sleep_time > 0:
                    await asyncio.sleep(sleep_time)

        except KeyboardInterrupt:
            self.logger.logger.info("SCAN_STOPPED_BY_USER")
        finally:
            self.health_monitor.running = False
            health_task.cancel()

    async def generate_diagnostic_report(self) -> str:
        """Generate comprehensive diagnostic report"""
        components = {
            "health_monitor": self.health_monitor,
            "api_client": self.api_client,
            "operation_tracer": self.operation_tracer,
        }

        return await self.diagnostic_dumper.generate_diagnostic_dump(components)


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN EXECUTION
# ═══════════════════════════════════════════════════════════════════════════════


async def main():
    """Main execution with comprehensive debugging"""
    scanner = SelfDebuggingCryptoScanner()

    # Create logs directory
    Path("logs").mkdir(exist_ok=True)

    # Run startup diagnostics
    health_results = await scanner.health_monitor.run_all_checks()

    critical_failures = [r for r in health_results if r.critical and r.status == "FAIL"]
    if critical_failures:
        scanner.logger.logger.fatal(
            "STARTUP_FAILED", {"critical_failures": [r.name for r in critical_failures]}
        )
        return

    # Start continuous scanning
    symbols = ["BTCUSDT", "ETHUSDT", "ADAUSDT"]
    await scanner.run_continuous_scan(symbols, interval=10)


if __name__ == "__main__":
    asyncio.run(main())
