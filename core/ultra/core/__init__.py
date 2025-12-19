"""
MAIN2 Institutional Trading System - Core Entry Points
======================================================

This package contains the core entry points for the MAIN2 Ultra Trading System,
an institutional-grade cryptocurrency trading platform.
"""

__version__ = "2.0.0"
__author__ = "MAIN2 Trading Systems"
__description__ = (
    "Institutional-grade cryptocurrency trading platform with advanced AI/ML scoring"
)

from typing import Any

__all__ = [
    "main",
    "run_ultra_main",
    "InstitutionalDumpingSystem",
    "GridReversalEngine",
    "TradingEngine",
]


def __getattr__(name: str) -> Any:
    if name == "main":
        from .main2 import main

        return main
    if name == "run_ultra_main":
        from .run_citadel_ultra_bot import main as run_ultra_main

        return run_ultra_main
    if name == "InstitutionalDumpingSystem":
        from .institutional_dumping_system import InstitutionalDumpingSystem

        return InstitutionalDumpingSystem
    if name == "GridReversalEngine":
        from .grid_reversal_engine import GridReversalEngine

        return GridReversalEngine
    if name == "TradingEngine":
        from .engine import TradingEngine

        return TradingEngine
    raise AttributeError(name)
