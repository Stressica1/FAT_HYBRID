#!/usr/bin/env python3
"""
AUTONOMOUS TRADING SYSTEM ORCHESTRATOR
======================================

Central orchestrator for the autonomous trading ecosystem. Manages and coordinates:
- Trading workers (signal detection, order execution, position management)
- Helper agents (debugging, research, optimization, monitoring)
- System health and self-healing
- Real-time monitoring and error recovery
- Continuous improvement and learning

This orchestrator runs 24/7 and ensures all components work together seamlessly.

Key Features:
- Dynamic worker pool management
- Automatic error detection and recovery
- Live debugging and optimization
- Intelligent resource allocation
- Self-healing capabilities
- Continuous system improvement
"""

import os
import sys
import asyncio
import logging
import signal
from pathlib import Path
from typing import Dict, List, Optional, Any, Set
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import traceback
from concurrent.futures import ThreadPoolExecutor
import psutil

# UTF-8 encoding enforcement
os.environ['PYTHONIOENCODING'] = 'utf-8'
os.environ['PYTHONUTF8'] = '1'

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

project_root = Path(__file__).parent.parent.parent.parent


class SimpleLogger:
    """Simple logger to avoid conflicts with existing system"""
    def __init__(self, name: str, log_file: str):
        self.name = name
        self.log_file = Path(project_root) / log_file
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Setup logging
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.INFO)
        
        # File handler
        fh = logging.FileHandler(str(self.log_file))
        fh.setLevel(logging.INFO)
        
        # Console handler
        ch = logging.StreamHandler()
        ch.setLevel(logging.INFO)
        
        # Formatter
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        fh.setFormatter(formatter)
        ch.setFormatter(formatter)
        
        self.logger.addHandler(fh)
        self.logger.addHandler(ch)
    
    def info(self, msg): self.logger.info(msg)
    def warning(self, msg): self.logger.warning(msg)
    def error(self, msg): self.logger.error(msg)
    def debug(self, msg): self.logger.debug(msg)


class DebugSuite(SimpleLogger):
    """Compatibility wrapper"""
    def __init__(self, log_file, log_level="INFO", **kwargs):
        super().__init__("AutonomousSystem", log_file)
    
    def start_logging(self):
        pass  # Already started in __init__


class ComponentType(Enum):
    """Types of components in the autonomous system"""
    ORCHESTRATOR = "orchestrator"
    TRADER = "trader"
    DEBUGGER = "debugger"
    RESEARCHER = "researcher"
    OPTIMIZER = "optimizer"
    MONITOR = "monitor"
    HELPER = "helper"


class ComponentState(Enum):
    """Component lifecycle states"""
    INITIALIZING = "initializing"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"
    STOPPED = "stopped"
    RECOVERING = "recovering"


@dataclass
class ComponentConfig:
    """Configuration for autonomous components"""
    name: str
    type: ComponentType
    enabled: bool = True
    auto_restart: bool = True
    max_restarts: int = 5
    restart_delay: int = 10  # seconds
    health_check_interval: int = 30  # seconds
    priority: int = 1  # 1=low, 5=critical
    dependencies: List[str] = field(default_factory=list)
    resource_limits: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ComponentStatus:
    """Real-time status of a component"""
    name: str
    type: ComponentType
    state: ComponentState
    started_at: Optional[datetime] = None
    last_heartbeat: Optional[datetime] = None
    restart_count: int = 0
    error_count: int = 0
    last_error: Optional[str] = None
    health_score: float = 100.0  # 0-100
    metrics: Dict[str, Any] = field(default_factory=dict)


class AutonomousOrchestrator:
    """
    Central orchestrator for the autonomous trading ecosystem.
    
    Manages all system components, ensures high availability,
    handles errors, and coordinates system-wide operations.
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize the autonomous orchestrator"""
        self.config = config or {}
        self.components: Dict[str, ComponentStatus] = {}
        self.tasks: Dict[str, asyncio.Task] = {}
        self.shutdown_event = asyncio.Event()
        self.running = False
        
        # Initialize logging
        self.debug = DebugSuite(
            log_file="autonomous_orchestrator.log",
            log_level="INFO",
            enable_console=True,
            enable_file=True,
            max_file_size="100 MB",
            retention="30 days"
        )
        self.debug.start_logging()
        
        # Component registry
        self.component_configs: Dict[str, ComponentConfig] = {}
        
        # Performance tracking
        self.start_time = None
        self.total_errors_handled = 0
        self.total_restarts = 0
        self.total_trades_executed = 0
        
        # Thread pool for blocking operations
        self.executor = ThreadPoolExecutor(max_workers=4)
        
        self.debug.info("🎯 Autonomous Orchestrator initialized")
        
    def register_component(self, config: ComponentConfig) -> bool:
        """Register a component with the orchestrator"""
        try:
            if config.name in self.component_configs:
                self.debug.warning(f"Component {config.name} already registered, updating config")
            
            self.component_configs[config.name] = config
            self.components[config.name] = ComponentStatus(
                name=config.name,
                type=config.type,
                state=ComponentState.INITIALIZING
            )
            
            self.debug.info(f"✅ Registered component: {config.name} ({config.type.value})")
            return True
            
        except Exception as e:
            self.debug.error(f"❌ Failed to register component {config.name}: {e}")
            return False
    
    async def start_component(self, name: str) -> bool:
        """Start a specific component"""
        try:
            if name not in self.component_configs:
                self.debug.error(f"❌ Component {name} not registered")
                return False
            
            config = self.component_configs[name]
            status = self.components[name]
            
            # Check if already running
            if status.state == ComponentState.RUNNING:
                self.debug.warning(f"⚠️ Component {name} already running")
                return True
            
            # Check dependencies
            for dep in config.dependencies:
                if dep not in self.components:
                    self.debug.error(f"❌ Dependency {dep} not found for {name}")
                    return False
                if self.components[dep].state != ComponentState.RUNNING:
                    self.debug.error(f"❌ Dependency {dep} not running for {name}")
                    return False
            
            self.debug.info(f"🚀 Starting component: {name}")
            
            # Update status
            status.state = ComponentState.RUNNING
            status.started_at = datetime.now()
            status.last_heartbeat = datetime.now()
            
            # Create component task based on type
            if config.type == ComponentType.TRADER:
                task = asyncio.create_task(self._run_trader(name))
            elif config.type == ComponentType.DEBUGGER:
                task = asyncio.create_task(self._run_debugger(name))
            elif config.type == ComponentType.RESEARCHER:
                task = asyncio.create_task(self._run_researcher(name))
            elif config.type == ComponentType.OPTIMIZER:
                task = asyncio.create_task(self._run_optimizer(name))
            elif config.type == ComponentType.MONITOR:
                task = asyncio.create_task(self._run_monitor(name))
            else:
                task = asyncio.create_task(self._run_helper(name))
            
            self.tasks[name] = task
            
            self.debug.info(f"✅ Component {name} started successfully")
            return True
            
        except Exception as e:
            self.debug.error(f"❌ Failed to start component {name}: {e}")
            self.debug.error(traceback.format_exc())
            if name in self.components:
                self.components[name].state = ComponentState.ERROR
                self.components[name].last_error = str(e)
                self.components[name].error_count += 1
            return False
    
    async def stop_component(self, name: str) -> bool:
        """Stop a specific component"""
        try:
            if name not in self.components:
                self.debug.error(f"❌ Component {name} not found")
                return False
            
            self.debug.info(f"🛑 Stopping component: {name}")
            
            # Cancel the task
            if name in self.tasks:
                task = self.tasks[name]
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                del self.tasks[name]
            
            # Update status
            self.components[name].state = ComponentState.STOPPED
            
            self.debug.info(f"✅ Component {name} stopped successfully")
            return True
            
        except Exception as e:
            self.debug.error(f"❌ Failed to stop component {name}: {e}")
            return False
    
    async def restart_component(self, name: str) -> bool:
        """Restart a component"""
        try:
            config = self.component_configs.get(name)
            status = self.components.get(name)
            
            if not config or not status:
                self.debug.error(f"❌ Component {name} not found")
                return False
            
            # Check restart limits
            if status.restart_count >= config.max_restarts:
                self.debug.error(
                    f"❌ Component {name} exceeded max restarts ({config.max_restarts})"
                )
                return False
            
            self.debug.info(f"🔄 Restarting component: {name}")
            
            # Stop the component
            await self.stop_component(name)
            
            # Wait for restart delay
            await asyncio.sleep(config.restart_delay)
            
            # Start the component
            success = await self.start_component(name)
            
            if success:
                status.restart_count += 1
                self.total_restarts += 1
                self.debug.info(
                    f"✅ Component {name} restarted (count: {status.restart_count})"
                )
            
            return success
            
        except Exception as e:
            self.debug.error(f"❌ Failed to restart component {name}: {e}")
            return False
    
    async def _run_trader(self, name: str):
        """Run the trading component"""
        try:
            from trader import AutonomousTrader
            
            self.debug.info(f"🤖 Trader {name} starting...")
            trader = AutonomousTrader(name=name, orchestrator=self)
            await trader.run()
            
        except asyncio.CancelledError:
            self.debug.info(f"🛑 Trader {name} cancelled")
            raise
        except Exception as e:
            self.debug.error(f"❌ Trader {name} error: {e}")
            self.debug.error(traceback.format_exc())
            await self._handle_component_error(name, e)
    
    async def _run_debugger(self, name: str):
        """Run the debugger component"""
        try:
            from debugger import AutonomousDebugger
            
            self.debug.info(f"🔍 Debugger {name} starting...")
            debugger = AutonomousDebugger(name=name, orchestrator=self)
            await debugger.run()
            
        except asyncio.CancelledError:
            self.debug.info(f"🛑 Debugger {name} cancelled")
            raise
        except Exception as e:
            self.debug.error(f"❌ Debugger {name} error: {e}")
            self.debug.error(traceback.format_exc())
            await self._handle_component_error(name, e)
    
    async def _run_researcher(self, name: str):
        """Run the researcher component"""
        try:
            from researcher import AutonomousResearcher
            
            self.debug.info(f"📚 Researcher {name} starting...")
            researcher = AutonomousResearcher(name=name, orchestrator=self)
            await researcher.run()
            
        except asyncio.CancelledError:
            self.debug.info(f"🛑 Researcher {name} cancelled")
            raise
        except Exception as e:
            self.debug.error(f"❌ Researcher {name} error: {e}")
            self.debug.error(traceback.format_exc())
            await self._handle_component_error(name, e)
    
    async def _run_optimizer(self, name: str):
        """Run the optimizer component"""
        try:
            from optimizer import AutonomousOptimizer
            
            self.debug.info(f"⚡ Optimizer {name} starting...")
            optimizer = AutonomousOptimizer(name=name, orchestrator=self)
            await optimizer.run()
            
        except asyncio.CancelledError:
            self.debug.info(f"🛑 Optimizer {name} cancelled")
            raise
        except Exception as e:
            self.debug.error(f"❌ Optimizer {name} error: {e}")
            self.debug.error(traceback.format_exc())
            await self._handle_component_error(name, e)
    
    async def _run_monitor(self, name: str):
        """Run the monitor component"""
        try:
            from monitor import AutonomousMonitor
            
            self.debug.info(f"📊 Monitor {name} starting...")
            monitor = AutonomousMonitor(name=name, orchestrator=self)
            await monitor.run()
            
        except asyncio.CancelledError:
            self.debug.info(f"🛑 Monitor {name} cancelled")
            raise
        except Exception as e:
            self.debug.error(f"❌ Monitor {name} error: {e}")
            self.debug.error(traceback.format_exc())
            await self._handle_component_error(name, e)
    
    async def _run_helper(self, name: str):
        """Run a helper component"""
        try:
            from helper import AutonomousHelper
            
            self.debug.info(f"🔧 Helper {name} starting...")
            helper = AutonomousHelper(name=name, orchestrator=self)
            await helper.run()
            
        except asyncio.CancelledError:
            self.debug.info(f"🛑 Helper {name} cancelled")
            raise
        except Exception as e:
            self.debug.error(f"❌ Helper {name} error: {e}")
            self.debug.error(traceback.format_exc())
            await self._handle_component_error(name, e)
    
    async def _handle_component_error(self, name: str, error: Exception):
        """Handle component errors with automatic recovery"""
        try:
            status = self.components.get(name)
            config = self.component_configs.get(name)
            
            if not status or not config:
                return
            
            # Update error tracking
            status.state = ComponentState.ERROR
            status.last_error = str(error)
            status.error_count += 1
            self.total_errors_handled += 1
            
            self.debug.error(
                f"🚨 Component {name} encountered error (count: {status.error_count}): {error}"
            )
            
            # Attempt automatic restart if enabled
            if config.auto_restart:
                self.debug.info(f"🔄 Attempting automatic restart of {name}...")
                await self.restart_component(name)
            
        except Exception as e:
            self.debug.error(f"❌ Error handling failed for {name}: {e}")
    
    async def health_check_loop(self):
        """Continuously monitor component health"""
        try:
            while not self.shutdown_event.is_set():
                await asyncio.sleep(10)  # Check every 10 seconds
                
                for name, status in list(self.components.items()):
                    try:
                        config = self.component_configs[name]
                        
                        # Skip if not running
                        if status.state != ComponentState.RUNNING:
                            continue
                        
                        # Check heartbeat
                        if status.last_heartbeat:
                            time_since_heartbeat = (
                                datetime.now() - status.last_heartbeat
                            ).total_seconds()
                            
                            # If no heartbeat in 2x interval, restart
                            if time_since_heartbeat > config.health_check_interval * 2:
                                self.debug.warning(
                                    f"⚠️ Component {name} health check failed "
                                    f"(no heartbeat for {time_since_heartbeat}s)"
                                )
                                if config.auto_restart:
                                    await self.restart_component(name)
                        
                        # Update health score based on metrics
                        self._update_health_score(name)
                        
                    except Exception as e:
                        self.debug.error(f"❌ Health check error for {name}: {e}")
                
        except asyncio.CancelledError:
            self.debug.info("🛑 Health check loop cancelled")
        except Exception as e:
            self.debug.error(f"❌ Health check loop error: {e}")
    
    def _update_health_score(self, name: str):
        """Update component health score based on metrics"""
        try:
            status = self.components[name]
            
            # Start with perfect score
            score = 100.0
            
            # Deduct for errors
            score -= min(status.error_count * 5, 50)
            
            # Deduct for restarts
            score -= min(status.restart_count * 10, 30)
            
            # Ensure score is in valid range
            score = max(0.0, min(100.0, score))
            
            status.health_score = score
            
        except Exception as e:
            self.debug.error(f"❌ Error updating health score for {name}: {e}")
    
    async def start(self):
        """Start the orchestrator and all enabled components"""
        try:
            self.debug.info("🚀 Starting Autonomous Trading System Orchestrator...")
            self.running = True
            self.start_time = datetime.now()
            
            # Start health check loop
            health_task = asyncio.create_task(self.health_check_loop())
            
            # Start all enabled components in priority order
            sorted_components = sorted(
                self.component_configs.values(),
                key=lambda c: -c.priority  # Higher priority first
            )
            
            for config in sorted_components:
                if config.enabled:
                    success = await self.start_component(config.name)
                    if not success and config.priority >= 4:
                        # Critical component failed
                        self.debug.error(
                            f"❌ Critical component {config.name} failed to start"
                        )
                        raise RuntimeError(f"Critical component {config.name} failed")
                    await asyncio.sleep(1)  # Stagger starts
            
            self.debug.info("✅ All components started successfully")
            self.debug.info("🎯 Autonomous Trading System is now operational")
            
            # Wait for shutdown signal
            await self.shutdown_event.wait()
            
            # Cancel health check
            health_task.cancel()
            try:
                await health_task
            except asyncio.CancelledError:
                pass
            
        except Exception as e:
            self.debug.error(f"❌ Orchestrator start failed: {e}")
            self.debug.error(traceback.format_exc())
            raise
    
    async def stop(self):
        """Stop the orchestrator and all components"""
        try:
            self.debug.info("🛑 Stopping Autonomous Trading System Orchestrator...")
            self.running = False
            
            # Stop all components
            for name in list(self.components.keys()):
                await self.stop_component(name)
            
            # Signal shutdown
            self.shutdown_event.set()
            
            # Cleanup
            self.executor.shutdown(wait=True)
            
            # Calculate uptime
            if self.start_time:
                uptime = datetime.now() - self.start_time
                self.debug.info(f"📊 System uptime: {uptime}")
                self.debug.info(f"📊 Total errors handled: {self.total_errors_handled}")
                self.debug.info(f"📊 Total component restarts: {self.total_restarts}")
                self.debug.info(f"📊 Total trades executed: {self.total_trades_executed}")
            
            self.debug.info("✅ Autonomous Trading System stopped")
            
        except Exception as e:
            self.debug.error(f"❌ Orchestrator stop failed: {e}")
            self.debug.error(traceback.format_exc())
    
    def update_heartbeat(self, name: str):
        """Update component heartbeat"""
        if name in self.components:
            self.components[name].last_heartbeat = datetime.now()
    
    def update_metrics(self, name: str, metrics: Dict[str, Any]):
        """Update component metrics"""
        if name in self.components:
            self.components[name].metrics.update(metrics)
    
    def get_status(self) -> Dict[str, Any]:
        """Get overall system status"""
        return {
            "running": self.running,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "uptime": str(datetime.now() - self.start_time) if self.start_time else None,
            "total_components": len(self.components),
            "running_components": sum(
                1 for s in self.components.values()
                if s.state == ComponentState.RUNNING
            ),
            "total_errors": self.total_errors_handled,
            "total_restarts": self.total_restarts,
            "total_trades": self.total_trades_executed,
            "components": {
                name: {
                    "type": status.type.value,
                    "state": status.state.value,
                    "health_score": status.health_score,
                    "error_count": status.error_count,
                    "restart_count": status.restart_count,
                }
                for name, status in self.components.items()
            }
        }


async def main():
    """Main entry point for the autonomous orchestrator"""
    orchestrator = AutonomousOrchestrator()
    
    # Register core components
    orchestrator.register_component(ComponentConfig(
        name="trader_main",
        type=ComponentType.TRADER,
        priority=5,
        enabled=True
    ))
    
    orchestrator.register_component(ComponentConfig(
        name="debugger_main",
        type=ComponentType.DEBUGGER,
        priority=5,
        enabled=True
    ))
    
    orchestrator.register_component(ComponentConfig(
        name="monitor_main",
        type=ComponentType.MONITOR,
        priority=4,
        enabled=True
    ))
    
    orchestrator.register_component(ComponentConfig(
        name="researcher_main",
        type=ComponentType.RESEARCHER,
        priority=3,
        enabled=True
    ))
    
    orchestrator.register_component(ComponentConfig(
        name="optimizer_main",
        type=ComponentType.OPTIMIZER,
        priority=3,
        enabled=True
    ))
    
    # Setup signal handlers for graceful shutdown
    def signal_handler(sig, frame):
        """Handle shutdown signals"""
        logger.info("\n🛑 Shutdown signal received...")
        asyncio.create_task(orchestrator.stop())
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Start the orchestrator
    try:
        await orchestrator.start()
    except KeyboardInterrupt:
        await orchestrator.stop()
    except Exception as e:
        logger.error(f"❌ Fatal error: {e}")
        await orchestrator.stop()
        raise


if __name__ == "__main__":
    asyncio.run(main())
