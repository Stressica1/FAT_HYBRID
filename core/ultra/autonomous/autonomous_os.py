#!/usr/bin/env python3
"""
AUTONOMOUS AI OPERATING SYSTEM v7.0 - Production Wrapper
Zero-Intervention Production Intelligence

This wrapper imports and re-exports from the working implementation
to protect against file corruption issues.
"""
import logging


# Import the working implementation
from .autonomous_os_v2 import (
    AutonomousOS,
    SystemState,
    HealthStatus,
    HealthCheck,
    main,
)

# Re-export everything for backward compatibility
__all__ = [
    "AutonomousOS",
    "SystemState",
    "HealthStatus",
    "HealthCheck",
    "main",
]

logger.info("✅ AutonomousOS v7.0 wrapper loaded successfully")
