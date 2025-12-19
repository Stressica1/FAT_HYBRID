"""
FATDOG Trading System - Resource Management and Cleanup
CRITICAL: Prevent resource leaks in real money trading
"""

import asyncio
import logging
import weakref
import gc
from typing import Dict, List, Set, Optional, Any, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)


@dataclass
class ResourceInfo:
    """Track resource information for cleanup"""

    resource_id: str
    resource_type: str
    created_at: datetime = field(default_factory=datetime.utcnow)
    cleanup_func: Optional[Callable] = None
    is_cleaned: bool = False
    last_accessed: datetime = field(default_factory=datetime.utcnow)


class ResourceManager:
    """
    Centralized resource manager for the FATDOG trading system.
    Tracks and cleans up all resources to prevent leaks.
    """

    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._resources: Dict[str, ResourceInfo] = {}
        self._locks: Dict[str, asyncio.Lock] = {}
        self._cleanup_tasks: Set[asyncio.Task] = set()
        self._monitoring = False
        self._monitor_task: Optional[asyncio.Task] = None
        self._initialized = True

        # Setup cleanup on exit
        import atexit

        atexit.register(self.cleanup_all_sync)

    @classmethod
    def get_instance(cls) -> "ResourceManager":
        """Get singleton instance"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def register_resource(
        self,
        resource_id: str,
        resource_type: str,
        cleanup_func: Optional[Callable] = None,
    ) -> None:
        """
        Register a resource for tracking

        Args:
            resource_id: Unique identifier for the resource
            resource_type: Type of resource (websocket, connection, file, etc.)
            cleanup_func: Function to call for cleanup
        """
        self._resources[resource_id] = ResourceInfo(
            resource_id=resource_id,
            resource_type=resource_type,
            cleanup_func=cleanup_func,
        )
        logger.debug(f"Registered {resource_type} resource: {resource_id}")

    def unregister_resource(self, resource_id: str) -> None:
        """Remove a resource from tracking"""
        if resource_id in self._resources:
            resource = self._resources[resource_id]
            resource.is_cleaned = True
            del self._resources[resource_id]
            logger.debug(f"Unregistered resource: {resource_id}")

    async def cleanup_resource(self, resource_id: str) -> bool:
        """
        Clean up a specific resource

        Args:
            resource_id: ID of resource to clean

        Returns:
            True if cleaned successfully
        """
        if resource_id not in self._resources:
            return False

        resource = self._resources[resource_id]
        if resource.is_cleaned:
            return False

        try:
            if resource.cleanup_func:
                if asyncio.iscoroutinefunction(resource.cleanup_func):
                    await resource.cleanup_func()
                else:
                    resource.cleanup_func()

            resource.is_cleaned = True
            self.unregister_resource(resource_id)
            logger.info(f"✅ Cleaned up resource: {resource_id}")
            return True

        except Exception as e:
            logger.error(f"❌ Failed to cleanup resource {resource_id}: {e}")
            return False

    async def cleanup_all(self, resource_type: Optional[str] = None) -> int:
        """
        Clean up all resources or specific type

        Args:
            resource_type: Type of resources to clean (None for all)

        Returns:
            Number of resources cleaned
        """
        to_clean = []

        for resource_id, resource in self._resources.items():
            if resource_type is None or resource.resource_type == resource_type:
                to_clean.append(resource_id)

        cleaned = 0
        for resource_id in to_clean:
            if await self.cleanup_resource(resource_id):
                cleaned += 1

        logger.info(
            f"✅ Cleaned up {cleaned} resources of type {resource_type or 'all'}"
        )
        return cleaned

    def cleanup_all_sync(self) -> int:
        """Synchronous cleanup for atexit handler"""

        async def _cleanup():
            return await self.cleanup_all()

        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Schedule cleanup if loop is running
                task = loop.create_task(_cleanup())
                return 0  # Can't get result immediately
            else:
                # Run cleanup if loop is not running
                return loop.run_until_complete(_cleanup())
        except Exception as e:
            logger.error(f"❌ Sync cleanup failed: {e}")
            return 0

    def get_lock(self, lock_id: str) -> asyncio.Lock:
        """Get or create a lock for synchronization"""
        if lock_id not in self._locks:
            self._locks[lock_id] = asyncio.Lock()
        return self._locks[lock_id]

    async def start_monitoring(self, check_interval: float = 60.0) -> None:
        """
        Start monitoring resources for cleanup

        Args:
            check_interval: How often to check for stale resources
        """
        if self._monitoring:
            return

        self._monitoring = True
        self._monitor_task = asyncio.create_task(self._monitor_loop(check_interval))
        logger.info("🔍 Started resource monitoring")

    async def stop_monitoring(self) -> None:
        """Stop resource monitoring"""
        if not self._monitoring:
            return

        self._monitoring = False
        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
        logger.info("⏹️ Stopped resource monitoring")

    async def _monitor_loop(self, check_interval: float) -> None:
        """Monitor resources and clean up stale ones"""
        while self._monitoring:
            try:
                await self._check_stale_resources()
                await asyncio.sleep(check_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"❌ Resource monitor error: {e}")
                await asyncio.sleep(check_interval)

    async def _check_stale_resources(self) -> None:
        """Check for and clean up stale resources"""
        now = datetime.utcnow()
        stale_threshold = timedelta(minutes=30)  # Resources unused for 30 minutes

        to_clean = []
        for resource_id, resource in self._resources.items():
            if now - resource.last_accessed > stale_threshold:
                to_clean.append(resource_id)

        if to_clean:
            logger.info(f"🧹 Found {len(to_clean)} stale resources to clean")
            for resource_id in to_clean:
                await self.cleanup_resource(resource_id)

    def get_stats(self) -> Dict[str, Any]:
        """Get resource statistics"""
        stats = {
            "total_resources": len(self._resources),
            "by_type": {},
            "monitoring": self._monitoring,
            "locks": len(self._locks),
        }

        for resource in self._resources.values():
            stats["by_type"][resource.resource_type] = (
                stats["by_type"].get(resource.resource_type, 0) + 1
            )

        return stats

    @asynccontextmanager
    async def managed_resource(
        self,
        resource_id: str,
        resource_type: str,
        cleanup_func: Optional[Callable] = None,
    ):
        """
        Context manager for automatic resource cleanup

        Usage:
            async with resource_manager.managed_resource("ws_1", "websocket", ws.close):
                # Use resource here
                pass
        """
        self.register_resource(resource_id, resource_type, cleanup_func)
        try:
            yield
        finally:
            await self.cleanup_resource(resource_id)


# Global instance
resource_manager = ResourceManager.get_instance()


# Decorator for automatic resource cleanup
def auto_cleanup(resource_type: str, cleanup_func: Optional[Callable] = None):
    """
    Decorator to automatically cleanup function resources

    Usage:
        @auto_cleanup("websocket", lambda ws: ws.close())
        async def connect_websocket():
            ws = await connect()
            return ws
    """

    def decorator(func):
        async def wrapper(*args, **kwargs):
            resource_id = f"{func.__name__}_{datetime.utcnow().timestamp()}"

            # Call function
            result = await func(*args, **kwargs)

            # Register result for cleanup if it's a resource
            if result is not None:
                resource_manager.register_resource(
                    resource_id, resource_type, cleanup_func
                )

                # Schedule cleanup after a delay
                async def delayed_cleanup():
                    await asyncio.sleep(300)  # 5 minutes
                    await resource_manager.cleanup_resource(resource_id)

                task = asyncio.create_task(delayed_cleanup())
                resource_manager._cleanup_tasks.add(task)
                task.add_done_callback(resource_manager._cleanup_tasks.discard)

            return result

        return wrapper

    return decorator


# WebSocket helper
class WebSocketManager:
    """Helper for managing WebSocket connections"""

    def __init__(self):
        self._connections: Dict[str, Any] = {}
        self.resource_manager = resource_manager

    async def connect(self, url: str, connection_id: Optional[str] = None) -> Any:
        """
        Connect to WebSocket and track for cleanup

        Args:
            url: WebSocket URL
            connection_id: Optional ID for tracking

        Returns:
            WebSocket connection
        """
        if connection_id is None:
            connection_id = f"ws_{url}_{datetime.utcnow().timestamp()}"

        # Import here to avoid circular dependency
        import websockets

        ws = await websockets.connect(url)
        self._connections[connection_id] = ws

        # Register for cleanup
        self.resource_manager.register_resource(
            connection_id,
            "websocket",
            lambda: asyncio.create_task(self._close_ws(connection_id)),
        )

        return ws

    async def _close_ws(self, connection_id: str) -> None:
        """Close WebSocket connection"""
        if connection_id in self._connections:
            ws = self._connections[connection_id]
            try:
                await ws.close()
            except Exception as e:
                logger.warning(f"⚠️ Error closing WebSocket {connection_id}: {e}")
            finally:
                del self._connections[connection_id]

    async def disconnect(self, connection_id: str) -> None:
        """Manually disconnect a WebSocket"""
        await self._close_ws(connection_id)
        await self.resource_manager.cleanup_resource(connection_id)

    async def disconnect_all(self) -> int:
        """Disconnect all WebSockets"""
        count = len(self._connections)
        for connection_id in list(self._connections.keys()):
            await self.disconnect(connection_id)
        return count


# Global WebSocket manager
websocket_manager = WebSocketManager()
