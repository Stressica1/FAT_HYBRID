#!/usr/bin/env python3
"""
MINIMAL AUTONOMOUS OS - Test version to isolate circular import
"""

import asyncio
import signal
import time
import json
import psutil
import logging
import platform
from pathlib import Path
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from enum import Enum

from aiohttp import web, WSMsgType
import aiohttp_cors

from ..worker.multi_account.manager import MultiAccountManager
from ..worker.multi_account.config import WorkerConfig, load_worker_config
from ..utils.lightweight_debug_suite import DebugSuite
from ..utils.circuit_breaker import CircuitBreaker

logger.info("✅ MINIMAL: All imports completed successfully")


class SystemState(Enum):
    """System operational states"""

    STARTING = "starting"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    CRITICAL = "critical"
    SHUTTING_DOWN = "shutting_down"
    EMERGENCY_STOP = "emergency_stop"


logger.info("✅ MINIMAL: SystemState enum defined")


class HealthStatus(Enum):
    """Component health status"""

    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


logger.info("✅ MINIMAL: HealthStatus enum defined")


@dataclass
class HealthCheck:
    """Individual health check result"""

    name: str
    status: HealthStatus
    message: str
    timestamp: datetime
    metrics: Dict[str, Any] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            **asdict(self),
            "status": self.status.value,
            "timestamp": self.timestamp.isoformat(),
        }


logger.info("✅ MINIMAL: HealthCheck dataclass defined")


class AutonomousOS:
    """Minimal Autonomous OS for testing"""

    def __init__(self, config_path: Optional[str] = None):
        logger.info("✅ MINIMAL: AutonomousOS.__init__ called")
        self.config_path = config_path or "config/fatdog_max_profit.json"
        self.config: Optional[WorkerConfig] = None
        self.manager: Optional[MultiAccountManager] = None
        self.debug_suite: Optional[DebugSuite] = None

        # System state
        self.state = SystemState.STARTING
        self.start_time = time.time()
        self.shutdown_requested = False

        logger.info("✅ MINIMAL: AutonomousOS.__init__ completed")


logger.info("✅ MINIMAL: AutonomousOS class defined successfully")
