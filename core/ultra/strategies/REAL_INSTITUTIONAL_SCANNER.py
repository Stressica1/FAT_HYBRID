#!/usr/bin/env python3
"""
REAL INSTITUTIONAL SCANNER - COMPATIBILITY SHIM
================================================

This file provides backward compatibility for imports.
The actual implementation is now in src.ultra.strategies.REAL_INSTITUTIONAL_SCANNER

This consolidation eliminates ~3800 lines of duplicate code.

MIGRATION NOTICE:
- Please update imports to use: from src.ultra.strategies.REAL_INSTITUTIONAL_SCANNER
- This shim will be removed in a future version

Author: MAIN2 Institutional Trading System
"""

import warnings

# Issue deprecation warning
warnings.warn(
    "Importing from ultra.utils.REAL_INSTITUTIONAL_SCANNER is deprecated. "
    "Please use ultra.strategies.REAL_INSTITUTIONAL_SCANNER instead. "
    "This compatibility shim will be removed in a future version.",
    DeprecationWarning,
    stacklevel=2
)

# Re-export everything from the canonical location
from ..strategies.REAL_INSTITUTIONAL_SCANNER import *  # noqa: F401, F403

__all__ = [
    'RealInstitutionalScanner',
    'WEIGHTS',
    'MIN_CONFIDENCE',
    'BITGET_NATIVE_AVAILABLE',
]
