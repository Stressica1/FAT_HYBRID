"""
UltraTrader Strategies - Institutional Components Only

This package contains only the critical components used in production.
All experimental, duplicate, and non-institutional code has been archived.
"""

from .config_loader import get_config
from .citadel_ultra_scorer import EnhancedInstitutionalScorer

# AdvancedL2ComboScanner deprecated - use L2Scanner instead
# from .advanced_l2_combo_scanner import AdvancedL2ComboScanner
from .institutional_grid_config import InstitutionalGridConfig, DEFAULT_GRID_CONFIG
from .ml_position_sizer import MLPositionSizer
from .institutional_components import InstitutionalComponents
from .advanced_sequential_thinking import SequentialFactor
from .institutional_microstructure_signals import InstitutionalMicrostructureSignals
from .l2_scanner_integration import IntegratedL2Scanner
from .unified_scoring_aggregator import UnifiedScoringAggregator, ScoreComponent
from .websocket_manager import BitgetWebSocketManager

# Grid Engine Imports
try:
    from .enhanced_grid_engine import (
        EnhancedGridEngine,
        GridConfig,
        EnhancedGridState,
        VolatilityRegime,
        MarketRegime,
        create_enhanced_engine,
        create_ai_enhanced_grid_engine,
        create_momentum_hedge_grid_engine,
        create_hybrid_grid_engine,
        HybridGridEngine,
    )

    ENHANCED_GRID_AVAILABLE = True
except ImportError:
    ENHANCED_GRID_AVAILABLE = False

# AI Grid Engine Imports
try:
    from .ai_grid_engine import (
        AIGridEngine,
        AIGridConfig,
        AIGridResult,
        AIMarketRegime,
        EntryTiming,
        create_ai_grid_engine,
        AIWithMomentumHedgeEngine,
        create_ai_with_momentum_hedge_engine,
    )

    AI_GRID_AVAILABLE = True
except ImportError:
    AI_GRID_AVAILABLE = False

# Momentum Hedge Grid Engine Imports
try:
    from .momentum_hedge_grid_engine import (
        MomentumHedgeGridEngine,
        MomentumHedgeConfig,
        MomentumHedgeResult,
        MomentumHedgeState,
        MomentumDirection,
        PullbackState,
        HedgeState,
        MomentumData,
        PullbackData,
        HedgePosition,
        create_momentum_hedge_engine,
        create_aggressive_momentum_hedge_engine,
        create_conservative_momentum_hedge_engine,
    )

    MOMENTUM_HEDGE_AVAILABLE = True
except ImportError:
    MOMENTUM_HEDGE_AVAILABLE = False

__all__ = [
    "get_config",
    "EnhancedInstitutionalScorer",
    "AdvancedL2ComboScanner",
    "InstitutionalGridConfig",
    "DEFAULT_GRID_CONFIG",
    "MLPositionSizer",
    "InstitutionalComponents",
    "SequentialFactor",
    "InstitutionalMicrostructureSignals",
    "IntegratedL2Scanner",
    "UnifiedScoringAggregator",
    "ScoreComponent",
    "BitgetWebSocketManager",
    # Enhanced Grid Engine
    "EnhancedGridEngine",
    "GridConfig",
    "EnhancedGridState",
    "VolatilityRegime",
    "MarketRegime",
    "create_enhanced_engine",
    "create_ai_enhanced_grid_engine",
    "create_momentum_hedge_grid_engine",
    "create_hybrid_grid_engine",
    "HybridGridEngine",
    # AI Grid Engine
    "AIGridEngine",
    "AIGridConfig",
    "AIGridResult",
    "AIMarketRegime",
    "EntryTiming",
    "create_ai_grid_engine",
    "AIWithMomentumHedgeEngine",
    "create_ai_with_momentum_hedge_engine",
    # Momentum Hedge Grid Engine
    "MomentumHedgeGridEngine",
    "MomentumHedgeConfig",
    "MomentumHedgeResult",
    "MomentumHedgeState",
    "MomentumDirection",
    "PullbackState",
    "HedgeState",
    "MomentumData",
    "PullbackData",
    "HedgePosition",
    "create_momentum_hedge_engine",
    "create_aggressive_momentum_hedge_engine",
    "create_conservative_momentum_hedge_engine",
    # Availability flags
    "ENHANCED_GRID_AVAILABLE",
    "AI_GRID_AVAILABLE",
    "MOMENTUM_HEDGE_AVAILABLE",
]
