# -*- coding: utf-8 -*-
"""
INSTITUTIONAL GRID CONFIGURATION - SEPARATED ENTITY
====================================================
Grid trading configuration optimized for crypto with:
- Exponential sizing (institutional approach)
- High leverage (34x)
- Order book heavy (L2 focus)
- Institutional metrics and tactics only

This module separates grid bot configuration from regular trading
to maintain a clean architecture.

Author: Ultra Trading System
Version: 2.0
Last Updated: 2025-11-19
"""

from typing import Dict, Any
from dataclasses import dataclass

# ============================================================================
# INSTITUTIONAL GRID WEIGHTS - L2 ORDER BOOK FOCUS
# ============================================================================
# Grid-specific weights optimized for order book heavy trading
# Based on institutional liquidation hunting and microstructure analysis

INSTITUTIONAL_GRID_WEIGHTS: Dict[str, int] = {
    # PRIMARY FOCUS: Order Book & Microstructure (60%)
    "execution": 25,  # L2 execution quality (spread, slippage)
    "microstructure": 20,  # L2 order book depth analysis
    "liquidation_cascade": 15,  # Liquidation hunting via L2 signals
    # SECONDARY FOCUS: Market Dynamics (30%)
    "liquidity": 15,  # L2 market depth and impact
    "order_flow_imbalance": 10,  # L2 bid/ask imbalance (OFI)
    "volatility": 5,  # Grid spacing adaptation
    # TERTIARY FOCUS: Risk Management (10%)
    "volume_profile": 5,  # VWAP positioning
    "funding_divergence": 3,  # Perpetual arbitrage
    "momentum": 2,  # Mean reversion bias
    # Total: 100%
}

# Validation
assert (
    sum(INSTITUTIONAL_GRID_WEIGHTS.values()) == 100
), f"Grid weights must sum to 100, got {sum(INSTITUTIONAL_GRID_WEIGHTS.values())}"


# ============================================================================
# INSTITUTIONAL GRID CONFIGURATION
# ============================================================================


@dataclass
class InstitutionalGridConfig:
    """
    Institutional-grade grid configuration for crypto trading

    Key Features:
    - Exponential position sizing (1.25 exponent)
    - Tight spacing (0.4% base with adaptive adjustments)
    - High leverage (34x isolated margin)
    - L2 order book driven
    - 16-24 grid levels (dynamic based on conditions)
    """

    # === CORE SETTINGS ===
    enabled: bool = True
    leverage: int = 35  # 35x leverage - high leverage crypto
    margin_mode: str = "crossed"  # Cross margin for full account backing

    # === GRID LEVELS ===
    levels_default: int = 12  # Base grid levels (optimized for trend following)
    levels_max: int = 15  # Maximum levels (reduced for better trend adaptation)
    levels_min: int = 10  # Minimum levels (trend-aware minimum)
    levels_volatility_bonus: int = 2  # Extra levels for high volatility (reduced)
    levels_cascade_bonus: int = 3  # Extra levels for liquidations (reduced)

    # === EXPONENTIAL SIZING ===
    size_exponent: float = 1.25  # Exponential growth base (institutional)
    exponential_base: float = 1.35  # Smoother exponential curve

    # === SPACING CONFIGURATION ===
    spacing_pct: float = 0.004  # Tight 0.4% base spacing
    spacing_min: float = 0.002  # Very tight minimum (0.2%)
    spacing_max: float = 0.015  # Wide maximum for volatility (1.5%)

    # === ADAPTIVE MULTIPLIERS ===
    volatility_multiplier: float = 2.5  # Volatility spacing adjustment
    cascade_multiplier: float = 0.3  # Cascade tightness multiplier

    # === CAPITAL MANAGEMENT ===
    max_capital: float = 0.35  # Maximum 35% capital utilization
    min_order_usdt: float = 150.0  # Minimum order size in USDT

    # === L2 ORDER BOOK SETTINGS ===
    orderbook_depth: int = 200  # L2 depth levels to analyze
    orderbook_update_freq_ms: int = 100  # Update frequency (milliseconds)
    use_level3: bool = False  # Level 2 only (as specified)

    # === INSTITUTIONAL TACTICS ===
    hunt_liquidations: bool = True  # Enable liquidation cascade hunting
    follow_institutional_flow: bool = True  # Follow large order flow
    adaptive_spacing: bool = True  # Dynamic spacing based on conditions
    exponential_sizing: bool = True  # Exponential position sizing

    # === TREND AWARENESS (NEW) ===
    enable_trend_detection: bool = True  # Enable multi-timeframe trend analysis
    trend_timeframes: list = None  # Multi-timeframe periods [5m, 15m, 1h, 4h]
    zigzag_threshold: float = 0.015  # 1.5% zigzag detection threshold
    trend_strength_min: float = 0.6  # Minimum trend strength to follow (0-1)
    rebalance_on_trend_change: bool = True  # Rebalance grids when trend changes

    # === PROFITABILITY ENHANCEMENTS (NEW) ===
    # Feature 1: Dynamic take profit based on volatility
    dynamic_take_profit: bool = True
    tp_volatility_multiplier: float = 1.5

    # Feature 2: Trailing stops for trend capture
    enable_trailing_stops: bool = True
    trailing_stop_activation: float = 0.015  # Activate after 1.5% profit
    trailing_stop_distance: float = 0.008  # Trail by 0.8%

    # Feature 3: Grid repositioning on trend reversals
    auto_reposition_grids: bool = True
    reposition_threshold: float = 0.025  # Reposition after 2.5% move

    # Feature 4: Volume-weighted grid placement
    volume_weighted_placement: bool = True

    # Feature 5: Order flow imbalance adjustments
    ofi_grid_adjustment: bool = True
    ofi_threshold: float = 0.3  # OFI threshold for adjustment

    # Feature 6: Partial profit taking
    enable_partial_profits: bool = True
    partial_profit_levels: list = None  # [0.5%, 1.0%, 1.5%] partial exits
    partial_profit_sizes: list = None  # [33%, 33%, 34%] exit sizes

    # Feature 7: Liquidity-aware order sizing
    liquidity_aware_sizing: bool = True
    max_size_of_book_depth: float = 0.10  # Max 10% of book depth

    # Feature 8: Spread-based fee optimization
    spread_fee_optimization: bool = True
    maker_rebate_target: bool = True  # Target maker rebates

    # Feature 9: Grid density adaptation
    adaptive_grid_density: bool = True
    high_volatility_density: float = 0.8  # Reduce density in high vol
    low_volatility_density: float = 1.2  # Increase density in low vol

    # Feature 10: Correlation-based position limits
    enable_correlation_limits: bool = True
    max_correlated_exposure: float = 0.50  # Max 50% in correlated pairs

    def __post_init__(self):
        """Initialize default lists after dataclass creation"""
        if self.trend_timeframes is None:
            self.trend_timeframes = ["5m", "15m", "1h", "4h"]
        if self.partial_profit_levels is None:
            self.partial_profit_levels = [0.005, 0.010, 0.015]  # 0.5%, 1.0%, 1.5%
        if self.partial_profit_sizes is None:
            self.partial_profit_sizes = [0.33, 0.33, 0.34]  # 33%, 33%, 34%


# Default configuration instance
DEFAULT_GRID_CONFIG = InstitutionalGridConfig()


# ============================================================================
# GRID CONFIGURATION DICTIONARY (for backward compatibility)
# ============================================================================

ULTRA_GRID_CONFIG: Dict[str, Any] = {
    "ULTRA_GRID_ENABLED": DEFAULT_GRID_CONFIG.enabled,
    "ULTRA_GRID_LEVERAGE": DEFAULT_GRID_CONFIG.leverage,
    "ULTRA_GRID_MODE": DEFAULT_GRID_CONFIG.margin_mode,
    "ULTRA_GRID_LEVELS_DEFAULT": DEFAULT_GRID_CONFIG.levels_default,
    "ULTRA_GRID_LEVELS_MAX": DEFAULT_GRID_CONFIG.levels_max,
    "ULTRA_GRID_LEVELS_VOLATILITY_BONUS": DEFAULT_GRID_CONFIG.levels_volatility_bonus,
    "ULTRA_GRID_LEVELS_CASCADE_BONUS": DEFAULT_GRID_CONFIG.levels_cascade_bonus,
    "ULTRA_GRID_SIZE_EXPONENT": DEFAULT_GRID_CONFIG.size_exponent,
    "ULTRA_GRID_EXPONENTIAL_BASE": DEFAULT_GRID_CONFIG.exponential_base,
    "ULTRA_GRID_SPACING_PCT": DEFAULT_GRID_CONFIG.spacing_pct,
    "ULTRA_GRID_SPACING_MIN": DEFAULT_GRID_CONFIG.spacing_min,
    "ULTRA_GRID_SPACING_MAX": DEFAULT_GRID_CONFIG.spacing_max,
    "ULTRA_GRID_VOLATILITY_MULTIPLIER": DEFAULT_GRID_CONFIG.volatility_multiplier,
    "ULTRA_GRID_CASCADE_MULTIPLIER": DEFAULT_GRID_CONFIG.cascade_multiplier,
    "ULTRA_GRID_MAX_CAPITAL": DEFAULT_GRID_CONFIG.max_capital,
    "ULTRA_GRID_MIN_ORDER_USDT": DEFAULT_GRID_CONFIG.min_order_usdt,
    # L2 Order Book Settings
    "ULTRA_GRID_ORDERBOOK_DEPTH": DEFAULT_GRID_CONFIG.orderbook_depth,
    "ULTRA_GRID_ORDERBOOK_UPDATE_FREQ_MS": DEFAULT_GRID_CONFIG.orderbook_update_freq_ms,
    "ULTRA_GRID_USE_LEVEL3": DEFAULT_GRID_CONFIG.use_level3,
    # Institutional Tactics
    "ULTRA_GRID_HUNT_LIQUIDATIONS": DEFAULT_GRID_CONFIG.hunt_liquidations,
    "ULTRA_GRID_FOLLOW_INSTITUTIONAL_FLOW": DEFAULT_GRID_CONFIG.follow_institutional_flow,
    "ULTRA_GRID_ADAPTIVE_SPACING": DEFAULT_GRID_CONFIG.adaptive_spacing,
    "ULTRA_GRID_EXPONENTIAL_SIZING": DEFAULT_GRID_CONFIG.exponential_sizing,
}


# ============================================================================
# VALIDATION FUNCTIONS
# ============================================================================


def validate_grid_config(config: InstitutionalGridConfig) -> bool:
    """
    Validate institutional grid configuration

    Returns:
        bool: True if configuration is valid, raises ValueError otherwise
    """
    # Leverage validation
    if config.leverage < 1 or config.leverage > 100:
        raise ValueError(
            f"Invalid leverage: {config.leverage}. Must be between 1 and 100"
        )

    # Grid levels validation
    if config.levels_default < 4:
        raise ValueError(
            f"Too few default levels: {config.levels_default}. Minimum is 4"
        )

    if config.levels_max < config.levels_default:
        raise ValueError(
            f"Max levels ({config.levels_max}) must be >= default levels ({config.levels_default})"
        )

    # Exponential sizing validation
    if config.size_exponent < 1.0:
        raise ValueError(f"Size exponent ({config.size_exponent}) must be >= 1.0")

    # Spacing validation
    if config.spacing_min >= config.spacing_max:
        raise ValueError(
            f"Spacing min ({config.spacing_min}) must be < spacing max ({config.spacing_max})"
        )

    if (
        config.spacing_pct < config.spacing_min
        or config.spacing_pct > config.spacing_max
    ):
        raise ValueError(
            f"Base spacing ({config.spacing_pct}) must be between min ({config.spacing_min}) and max ({config.spacing_max})"
        )

    # Capital validation
    if config.max_capital <= 0 or config.max_capital > 1.0:
        raise ValueError(
            f"Max capital ({config.max_capital}) must be between 0 and 1.0"
        )

    return True


def get_grid_summary(config: InstitutionalGridConfig) -> str:
    """
    Get a human-readable summary of the grid configuration

    Returns:
        str: Formatted configuration summary
    """
    return f"""
╔══════════════════════════════════════════════════════════════╗
║         INSTITUTIONAL GRID CONFIGURATION                     ║
╚══════════════════════════════════════════════════════════════╝

┌─ Core Settings ─────────────────────────────────────────────┐
│ Leverage:      {config.leverage}x (isolated margin)
│ Grid Enabled:  {config.enabled}
│ Grid Levels:   {config.levels_default}-{config.levels_max} (dynamic)
└──────────────────────────────────────────────────────────────┘

┌─ Exponential Sizing (Institutional) ────────────────────────┐
│ Size Exponent:     {config.size_exponent} (exponential growth)
│ Exponential Base:  {config.exponential_base} (smooth curve)
└──────────────────────────────────────────────────────────────┘

┌─ Spacing Configuration (Adaptive) ──────────────────────────┐
│ Base Spacing:  {config.spacing_pct * 100:.1f}% (tight)
│ Min Spacing:   {config.spacing_min * 100:.1f}% (very tight)
│ Max Spacing:   {config.spacing_max * 100:.1f}% (volatile)
└──────────────────────────────────────────────────────────────┘

┌─ L2 Order Book Focus ───────────────────────────────────────┐
│ Orderbook Depth:  {config.orderbook_depth} levels (L2)
│ Update Freq:      {config.orderbook_update_freq_ms}ms
│ Use Level 3:      {config.use_level3} (L2 only)
└──────────────────────────────────────────────────────────────┘

┌─ Institutional Tactics ─────────────────────────────────────┐
│ Hunt Liquidations:      {config.hunt_liquidations}
│ Follow Inst. Flow:      {config.follow_institutional_flow}
│ Adaptive Spacing:       {config.adaptive_spacing}
│ Exponential Sizing:     {config.exponential_sizing}
└──────────────────────────────────────────────────────────────┘

┌─ Capital Management ────────────────────────────────────────┐
│ Max Capital Usage:  {config.max_capital * 100:.0f}%
│ Min Order Size:     ${config.min_order_usdt:.0f} USDT
└──────────────────────────────────────────────────────────────┘
"""


# ============================================================================
# EXPORT ALL
# ============================================================================

__all__ = [
    "INSTITUTIONAL_GRID_WEIGHTS",
    "InstitutionalGridConfig",
    "DEFAULT_GRID_CONFIG",
    "ULTRA_GRID_CONFIG",
    "validate_grid_config",
    "get_grid_summary",
]
