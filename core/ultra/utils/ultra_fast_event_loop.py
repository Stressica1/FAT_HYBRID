"""
Ultra Fast Event Loop Utilities
===============================

Provides optimized event loop functionality using uvloop when available.
Fallback to standard asyncio if uvloop is not installed.

Functions:
- get_ultra_fast_loop(): Returns an optimized event loop
- run_ultra_fast(coro): Runs a coroutine with optimized event loop
"""

import asyncio

try:
    import uvloop
    _uvloop_available = True
except ImportError:
    _uvloop_available = False

def get_ultra_fast_loop():
    """
    Get an ultra-fast event loop.

    Returns uvloop event loop if available, otherwise standard asyncio loop.
    """
    if _uvloop_available:
        return uvloop.new_event_loop()
    else:
        return asyncio.new_event_loop()

def run_ultra_fast(coro):
    """
    Run a coroutine with ultra-fast event loop.

    Uses uvloop if available for 2-4x performance improvement.
    """
    if _uvloop_available:
        uvloop.run(coro)
    else:
        asyncio.run(coro)
