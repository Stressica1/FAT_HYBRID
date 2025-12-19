"""
Institutional Order Book Signaling System
==========================================

Advanced Level 2/3 order book analysis for detecting institutional dumping patterns.
Combines VPIN-CDF toxicity detection, Order Flow Imbalance, and multi-exchange correlation.
"""

from .vpin_detector import VPINToxicityDetector
from .order_flow_imbalance import OrderFlowImbalanceDetector
from .quote_imbalance import QuoteImbalanceDetector
from .signal_aggregator import InstitutionalSignalAggregator
from .multi_exchange_correlation import MultiExchangeCorrelation

__all__ = [
    "VPINToxicityDetector",
    "OrderFlowImbalanceDetector",
    "QuoteImbalanceDetector",
    "InstitutionalSignalAggregator",
    "MultiExchangeCorrelation",
]

__version__ = "1.0.0"
__author__ = "FATDOG_TRADING_SYSTEM"
