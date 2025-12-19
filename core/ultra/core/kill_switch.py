"""
FATDOG Trading System - Emergency Kill Switch
CRITICAL: Immediate halt capability for real money trading safety
"""

import os
import logging
import asyncio
import time
from datetime import datetime
from typing import Optional, Dict, Any
from pathlib import Path

logger = logging.getLogger(__name__)


    safe_async,
    safe_async_trade,
    safe_async_market_data,
    safe_async_risk_management
)
class KillSwitch:
    """
    Emergency kill switch to halt all trading immediately
    Monitors file and environment variable for kill signal
    """

    def __init__(
        self,
        kill_file_path: str = "KILL_TRADING_NOW",
        kill_env_var: str = "FATDOG_KILL_SWITCH",
    ):
        """
        Args:
            kill_file_path: Path to kill file (existence kills trading)
            kill_env_var: Environment variable to check
        """
        self.kill_file_path = Path(kill_file_path)
        self.kill_env_var = kill_env_var
        self.is_killed = False
        self.kill_time: Optional[datetime] = None
        self.kill_reason: Optional[str] = None
        self.monitoring = False
        self.monitor_task: Optional[asyncio.Task] = None

        # Register shutdown handlers
        import atexit

        atexit.register(self._cleanup)

    def check_kill_switch(self) -> bool:
        """
        Check if kill switch is activated

        Returns:
            True if trading should be halted
        """
        # Check environment variable
        if os.getenv(self.kill_env_var) == "1":
            self._activate("environment variable")
            return True

        # Check kill file
        if self.kill_file_path.exists():
            reason = "kill file exists"
            try:
                with open(self.kill_file_path, "r") as f:
                    reason = f.read().strip() or reason
            except Exception:
                pass
            self._activate(reason)
            return True

        return False

    def _activate(self, reason: str) -> None:
        """Activate kill switch"""
        if not self.is_killed:
            self.is_killed = True
            self.kill_time = datetime.utcnow()
            self.kill_reason = reason

            logger.critical(f"🚨🚨🚨 KILL SWITCH ACTIVATED 🚨🚨🚨")
            logger.critical(f"Reason: {reason}")
            logger.critical(f"Time: {self.kill_time}")
            logger.critical(f"ALL TRADING HALTED IMMEDIATELY")

            # Log to separate critical file
            critical_logger = logging.getLogger("FATDOG_CRITICAL")
            critical_logger.critical(
                f"KILL_SWITCH_ACTIVATED: {reason} at {self.kill_time}"
            )

    def activate(self, reason: str = "manual activation") -> None:
        """
        Manually activate kill switch

        Args:
            reason: Reason for activation
        """
        # Create kill file
        try:
            with open(self.kill_file_path, "w") as f:
                f.write(f"Kill switch activated: {reason}\n")
                f.write(f"Time: {datetime.utcnow().isoformat()}\n")
        except Exception as e:
            logger.error(f"Failed to create kill file: {e}")

        self._activate(reason)

    def deactivate(self) -> None:
        """Deactivate kill switch (requires manual intervention)"""
        if self.is_killed:
            logger.warning(
                "⚠️ Kill switch was active - manual intervention required to resume"
            )

        self.is_killed = False
        self.kill_time = None
        self.kill_reason = None

        # Remove kill file
        try:
            if self.kill_file_path.exists():
                self.kill_file_path.unlink()
        except Exception as e:
            logger.error(f"Failed to remove kill file: {e}")

        # Clear environment variable
        if self.kill_env_var in os.environ:
            del os.environ[self.kill_env_var]

        logger.info("✅ Kill switch deactivated - trading can resume")

    async def start_monitoring(self, check_interval: float = 1.0) -> None:
        """
        Start monitoring kill switch

        Args:
            check_interval: How often to check (seconds)
        """
        if self.monitoring:
            return

        self.monitoring = True
        self.monitor_task = asyncio.create_task(self._monitor_loop(check_interval))
        logger.info("🔴 Started kill switch monitoring")

    async def stop_monitoring(self) -> None:
        """Stop monitoring kill switch"""
        if not self.monitoring:
            return

        self.monitoring = False
        if self.monitor_task:
            self.monitor_task.cancel()
            try:
                await self.monitor_task
            except asyncio.CancelledError:
                pass
        logger.info("⏹️ Stopped kill switch monitoring")

    async def _monitor_loop(self, check_interval: float) -> None:
        """Monitor kill switch status"""
        while self.monitoring:
            try:
                if self.check_kill_switch():
                    # Kill switch activated - stop all trading activities
                    await self._emergency_stop()
                    break

                await asyncio.sleep(check_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"❌ Kill switch monitor error: {e}")
                await asyncio.sleep(check_interval)

    async def _emergency_stop(self) -> None:
        """Emergency stop all trading activities"""
        logger.critical("🚨 EMERGENCY STOP INITIATED")

        # Stop all trading components
        try:
            # Import here to avoid circular dependency
            from .resource_manager import resource_manager

            await resource_manager.cleanup_all()
        except Exception as e:
            logger.error(f"Failed to cleanup resources: {e}")

        try:
            from .health_monitor import health_monitor

            await health_monitor.stop_monitoring()
        except Exception as e:
            logger.error(f"Failed to stop health monitor: {e}")

        # Add more emergency stop actions as needed
        logger.critical("✅ Emergency stop completed")

    def _cleanup(self) -> None:
        """Cleanup on exit"""
        if self.monitor_task and not self.monitor_task.done():
            self.monitor_task.cancel()

    def get_status(self) -> Dict[str, Any]:
        """Get kill switch status"""
        return {
            "is_active": self.is_killed,
            "kill_time": self.kill_time.isoformat() if self.kill_time else None,
            "kill_reason": self.kill_reason,
            "kill_file_exists": self.kill_file_path.exists(),
            "kill_env_var_set": os.getenv(self.kill_env_var) == "1",
            "monitoring": self.monitoring,
        }


# Global kill switch instance
kill_switch = KillSwitch()


# Decorator to check kill switch before trading operations
def check_kill_switch(func):
    """
    Decorator to check kill switch before executing trading functions

    Usage:
        @check_kill_switch
        @safe_async_trade(default_return={"error": "Order failed"})

        async def place_order():
            pass
    """
    if asyncio.iscoroutinefunction(func):

        async def wrapper(*args, **kwargs):
            if kill_switch.check_kill_switch():
                raise RuntimeError("Trading halted by kill switch")
            return await func(*args, **kwargs)

        return wrapper
    else:

        def wrapper(*args, **kwargs):
            if kill_switch.check_kill_switch():
                raise RuntimeError("Trading halted by kill switch")
            return func(*args, **kwargs)

        return wrapper


# Convenience functions for external activation
def emergency_halt(reason: str = "Emergency halt requested") -> None:
    """Emergency halt - can be called from anywhere"""
    kill_switch.activate(reason)


def is_trading_halted() -> bool:
    """Check if trading is halted"""
    return kill_switch.check_kill_switch()


def get_kill_status() -> Dict[str, Any]:
    """Get kill switch status"""
    return kill_switch.get_status()
