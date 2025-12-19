#!/usr/bin/env python3
"""
FATDOG TRADING SYSTEM - HEALTH CHECK ENDPOINTS
==============================================
Provides HTTP endpoints for system health monitoring.
"""

import json
import logging
import asyncio
import psutil
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from dataclasses import dataclass
from pathlib import Path

from src.validation.startup_validator import get_validation_issues
from src.core.trading_mode import get_trading_mode_instance

logger = logging.getLogger(__name__)

@dataclass
class HealthStatus:
    """Health check status response"""
    status: str  # "healthy", "degraded", "unhealthy"
    timestamp: str
    uptime_seconds: float
    trading_mode: str
    validation_issues: int
    cpu_percent: float
    memory_percent: float
    disk_percent: float
    last_trade: Optional[str] = None
    active_positions: int = 0
    error_count_24h: int = 0

class HealthMonitor:
    """
    Health monitoring system for FATDOG trading system.
    Provides HTTP endpoints and status tracking.
    """

    def __init__(self):
        self.start_time = datetime.now()
        self.last_trade_time: Optional[datetime] = None
        self.error_count = 0
        self.active_positions = 0

    def get_system_health(self) -> HealthStatus:
        """Get comprehensive system health status"""
        try:
            # Get trading mode
            trading_mode = get_trading_mode_instance()

            # Get validation issues
            validation_issues = get_validation_issues()
            error_count = len([i for i in validation_issues if i.severity == "ERROR"])

            # System metrics
            cpu_percent = psutil.cpu_percent(interval=1)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage('/')

            # Determine overall health
            status = "healthy"
            if error_count > 0:
                status = "degraded"
            if cpu_percent > 90 or memory.percent > 90 or disk.percent > 95:
                status = "unhealthy"
            if error_count > 5:
                status = "unhealthy"

            # Calculate uptime
            uptime = (datetime.now() - self.start_time).total_seconds()

            return HealthStatus(
                status=status,
                timestamp=datetime.now().isoformat(),
                uptime_seconds=uptime,
                trading_mode=trading_mode.mode.value,
                validation_issues=error_count,
                cpu_percent=cpu_percent,
                memory_percent=memory.percent,
                disk_percent=disk.percent,
                last_trade=self.last_trade_time.isoformat() if self.last_trade_time else None,
                active_positions=self.active_positions,
                error_count_24h=self.error_count
            )

        except Exception as e:
            logger.error(f"Error getting health status: {e}")
            return HealthStatus(
                status="unhealthy",
                timestamp=datetime.now().isoformat(),
                uptime_seconds=0.0,
                trading_mode="unknown",
                validation_issues=999,
                cpu_percent=0.0,
                memory_percent=0.0,
                disk_percent=0.0,
                error_count_24h=999
            )

    def get_trading_mode_status(self) -> Dict[str, Any]:
        """Get trading mode configuration and status"""
        try:
            trading_mode = get_trading_mode_instance()
            config = trading_mode.config

            return {
                "mode": trading_mode.mode.value,
                "is_live": trading_mode.is_live,
                "is_paper": trading_mode.is_paper,
                "source": config.source,
                "api_credentials_present": config.api_credentials_present,
                "dry_run_env": config.dry_run_env,
                "dry_run_flag": config.dry_run_flag,
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"Error getting trading mode status: {e}")
            return {
                "mode": "error",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    def get_validation_status(self) -> Dict[str, Any]:
        """Get last validation result"""
        try:
            issues = get_validation_issues()

            # Group by severity
            errors = [i for i in issues if i.severity == "ERROR"]
            warnings = [i for i in issues if i.severity == "WARNING"]
            infos = [i for i in issues if i.severity == "INFO"]

            return {
                "total_issues": len(issues),
                "errors": len(errors),
                "warnings": len(warnings),
                "infos": len(infos),
                "status": "passed" if len(errors) == 0 else "failed",
                "issues": [
                    {
                        "severity": i.severity,
                        "category": i.category,
                        "message": i.message,
                        "fix": i.fix,
                        "file": i.file
                    } for i in issues
                ],
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            logger.error(f"Error getting validation status: {e}")
            return {
                "status": "error",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    def record_trade(self) -> None:
        """Record that a trade was executed"""
        self.last_trade_time = datetime.now()
        logger.info("Trade recorded for health monitoring")

    def record_error(self) -> None:
        """Record an error occurrence"""
        self.error_count += 1
        logger.warning("Error recorded for health monitoring")

    def update_positions(self, count: int) -> None:
        """Update active position count"""
        self.active_positions = count
        logger.debug(f"Updated active positions: {count}")

# Global health monitor instance
health_monitor = HealthMonitor()

def get_health_monitor() -> HealthMonitor:
    """Get the global health monitor instance"""
    return health_monitor

# HTTP server for health endpoints (optional)
async def start_health_server(port: int = 8080) -> None:
    """Start HTTP server for health endpoints"""
    try:
        from aiohttp import web, ClientSession

        async def health_handler(request):
            """GET /health - Overall system health"""
            status = health_monitor.get_system_health()
            return web.json_response(status.__dict__)

        async def trading_mode_handler(request):
            """GET /health/trading-mode - Trading mode status"""
            status = health_monitor.get_trading_mode_status()
            return web.json_response(status)

        async def validation_handler(request):
            """GET /health/validation - Validation status"""
            status = health_monitor.get_validation_status()
            return web.json_response(status)

        app = web.Application()
        app.router.add_get('/health', health_handler)
        app.router.add_get('/health/trading-mode', trading_mode_handler)
        app.router.add_get('/health/validation', validation_handler)

        runner = web.AppRunner(app)
        await runner.setup()

        site = web.TCPSite(runner, 'localhost', port)
        await site.start()

        logger.info(f"Health server started on http://localhost:{port}")

        # Keep server running
        while True:
            await asyncio.sleep(60)

    except ImportError:
        logger.warning("aiohttp not available - health server disabled")
    except Exception as e:
        logger.error(f"Failed to start health server: {e}")

if __name__ == "__main__":
    # Test health endpoints
    import sys

    print("Testing FATDOG Health Endpoints")
    print("=" * 40)

    # Test overall health
    health = health_monitor.get_system_health()
    print(f"Status: {health.status}")
    print(f"Trading Mode: {health.trading_mode}")
    print(f"Validation Issues: {health.validation_issues}")
    print(f"CPU: {health.cpu_percent}%")
    print(f"Memory: {health.memory_percent}%")
    print()

    # Test trading mode
    mode = health_monitor.get_trading_mode_status()
    print(f"Trading Mode Details: {json.dumps(mode, indent=2)}")
    print()

    # Test validation
    validation = health_monitor.get_validation_status()
    print(f"Validation Status: {json.dumps(validation, indent=2)}")
