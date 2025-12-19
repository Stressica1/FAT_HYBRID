#!/usr/bin/env python3
"""
Compatibility Layer for BitgetTradeExecutor - Final Version
==========================================================
Ensures backward compatibility while using the new modular architecture.
"""

# Import the new refactored executor
from .executor_refactored_final import BitgetTradeExecutor as RefactoredExecutor

# Re-export as the original name for backward compatibility
BitgetTradeExecutor = RefactoredExecutor

# Export any other classes that might be imported
__all__ = ["BitgetTradeExecutor"]
