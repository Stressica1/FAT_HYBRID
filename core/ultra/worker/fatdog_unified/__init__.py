#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                FATDOG UNIFIED PACKAGE
      Backward Compatibility Layer for Unified Trading System
═══════════════════════════════════════════════════════════════════════════════

This module provides backward compatibility by re-exporting all the main classes
from the unified fatdog system, allowing existing imports to continue working.
"""

# Core trading classes
from .trader import UnifiedTrader, TradingConfig, TradingMode
from .models import Signal, Position, RegimeDetector, OrderBook
from .analysis import OrderbookAnalyzer, OrderbookMetrics, InstitutionalSignalAnalyzer
from .execution import BitgetExecutor, OrderResult
from .scanner import FuturesScanner, FuturesSymbol, ScannerConfig
from .websocket import WebSocketManager, WebSocketConfig

# Aliases for backward compatibility
UltraTrader = UnifiedTrader  # Main class from ultra_simple_trader
Signal = Signal
Position = Position
RegimeDetector = RegimeDetector

# Version info
__version__ = "2.0.0"
__author__ = "FATDOG Trading System"

# Export all public classes
__all__ = [
    # Main classes
    "UnifiedTrader",
    "UltraTrader",  # Alias for backward compatibility
    "TradingConfig",
    "TradingMode",
    # Models
    "Signal",
    "Position",
    "RegimeDetector",
    "OrderBook",
    # Analysis
    "OrderbookAnalyzer",
    "OrderbookMetrics",
    "InstitutionalSignalAnalyzer",
    # Execution
    "BitgetExecutor",
    "OrderResult",
    # Scanner
    "FuturesScanner",
    "FuturesSymbol",
    "ScannerConfig",
    # WebSocket
    "WebSocketManager",
    "WebSocketConfig",
]
