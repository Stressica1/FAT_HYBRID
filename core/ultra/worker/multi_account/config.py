"""
Configuration dataclasses for multi-account trading system.
"""

import logging
import json

logger = logging.getLogger(__name__)
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, Optional, Any


@dataclass
class InstitutionalConfig:
    """Configuration for institutional-grade execution methods"""

    # VPIN-Based Toxic Flow Detection
    vpin_threshold: float = 0.4  # Pause when VPIN > 0.4 (toxic flow)

    # Kyle's lambda Order Flow Toxicity Filtering
    kyle_lambda_threshold: float = 0.6  # Avoid toxic order flow

    # Iceberg Liquidity Discovery Algorithm
    iceberg_confidence_min: float = 0.7  # Require strong iceberg signal

    # Microstructure Timing Optimization
    timing_score_min: float = 0.7  # Minimum timing quality

    # Adverse Selection Cost Estimation
    max_adverse_selection: float = 0.002  # 20bps max adverse selection

    # Implementation Shortfall Minimization
    max_implementation_shortfall: float = 0.003  # 30bps max shortfall

    # Market Impact Function Modeling
    impact_alpha: float = 0.001  # Base impact coefficient
    impact_beta: float = 0.5  # Square-root exponent

    # Execution optimization
    enable_ml_prediction: bool = True  # Hidden order flow prediction
    enable_venue_optimization: bool = True  # Venue-specific analysis
    execution_confidence_min: float = 0.6  # Minimum confidence to execute

    # Risk management
    max_toxicity_exposure: float = 0.8  # Maximum toxicity score for execution
    liquidity_multiplier_min: float = 0.9  # Minimum liquidity for execution


@dataclass
class WorkerConfig:
    """Enhanced worker configuration with all working settings from main bot."""

    # Core strategy settings - AGGRESSIVE MODE
    confidence_threshold: float = 30.0  # Aggressive - match 30% config threshold
    leverage_range: tuple = (50, 125)
    default_leverage: int = 75
    min_leverage: int = 50
    max_leverage: int = 125
    max_symbols: int = 2000
    margin_mode: str = "cross"
    paper_trading: bool = False
    execute_trades: bool = True
    weights: Dict[str, float] = field(default_factory=dict)

    # Capital management settings (CRITICAL: 10% per grid, max 3 grids)
    max_capital_usage_pct: float = 10.0  # 10% per grid as requested
    min_position_usdt: float = 50.0  # Minimum $50 notional per trade
    max_stacked_capital_pct: float = 30.0  # Max 3 grids @ 10% each
    max_total_capital_deployed_pct: float = 30.0  # 30% total deployment limit
    min_capital_per_trade_pct: float = 1.0
    capital_buffer_pct: float = 70.0  # 70% buffer for safety

    # Position limits
    max_positions_per_symbol: int = 2
    max_total_positions: int = 10  # Set to 10 as requested
    max_concurrent_orders: int = 30
    max_positions_per_direction: int = 10

    # Entry optimization
    slippage_tolerance_pct: float = 0.15
    use_limit_orders: bool = True
    aggressive_entry_on_strong_signal: bool = True

    # Stop loss settings - LEVERAGE-AWARE
    # At 50x: 0.5% price move = 25% margin, 1% = 50% margin, 2% = 100% (liquidation!)
    # Target: Lose max 20-30% of margin per trade
    default_stop_loss_pct: float = 0.5  # 0.5% price = 25% margin loss at 50x
    max_stop_loss_pct: float = 1.0  # 1% price = 50% margin loss at 50x
    min_stop_loss_pct: float = 0.3  # 0.3% price = 15% margin loss at 50x

    # Take profit settings - LEVERAGE-AWARE
    # At 50x: 0.4% price = 20% margin gain, 0.8% = 40%, 1.2% = 60%
    # Quick scalps with high leverage = fast profits
    take_profit_levels: Dict[str, float] = field(
        default_factory=lambda: {
            "tp1_pct": 0.4,  # 0.4% price = 20% margin gain at 50x (QUICK SCALP)
            "tp1_close_pct": 40,
            "tp2_pct": 0.8,  # 0.8% price = 40% margin gain at 50x
            "tp2_close_pct": 35,
            "tp3_pct": 1.2,  # 1.2% price = 60% margin gain at 50x
            "tp3_close_pct": 25,
        }
    )

    # Trailing stop settings - LEVERAGE-AWARE
    # Activate TSL after 0.3% price move (15% margin gain at 50x)
    trailing_stop: Dict[str, Any] = field(
        default_factory=lambda: {
            "enabled": True,
            "activation_pct": 0.3,  # Activate after 0.3% price (15% margin at 50x)
            "trail_distance_pct": 0.15,  # Trail 0.15% behind (7.5% margin at 50x)
            "lock_profit_at_pct": 0.5,  # Lock profit at 0.5% (25% margin at 50x)
        }
    )

    # Risk management
    daily_loss_limit_pct: float = 8.0
    daily_profit_target_pct: float = 15.0
    max_drawdown_limit_pct: float = 12.0

    # Circuit breakers
    circuit_breakers: Dict[str, Any] = field(
        default_factory=lambda: {
            "portfolio_drawdown_pct": 8.0,
            "daily_loss_pct": 8.0,
            "consecutive_losses": 5,
            "cooldown_minutes": 15,
        }
    )
    circuit_breaker_cooldown_min: int = 15  # Minutes to pause after circuit breaker
    max_daily_trades: int = 100  # Maximum trades per day

    # Scanner settings
    scan_interval_seconds: int = 10
    max_symbols_to_scan: int = 2000
    parallel_processing: bool = True
    concurrent_api_limit: int = 10
    batch_size: int = 100

    # Hedge Mode settings (pullback protection)
    hedge_mode_enabled: bool = True
    pullback_trigger_pct: float = 0.005  # 0.5% pullback triggers hedge
    min_profit_to_protect_pct: float = 0.01  # Only hedge if +1% profitable
    hedge_size_multiplier: float = 1.20  # 120% of main position
    max_hedge_size_pct: float = 0.08  # Max 8% of capital for hedge
    reversal_close_pct: float = 0.003  # Close hedge if 0.3% reversal
    max_hedge_duration_sec: int = 300  # Max 5 min hedge duration

    # V2 Ultra-Optimized Scorer Configuration
    v2_scorer_config: Dict[str, Any] = field(default_factory=dict)

    # EXPONENTIAL TWAP - Intelligent order scaling using L2/L3 orderbook
    twap_config: Dict[str, Any] = field(
        default_factory=lambda: {
            "enabled": True,
            "slices": 4,  # Split order into 4 slices
            "interval_seconds": 15,  # 15 seconds between slices
            "exponential_scaling": True,  # Use 1x, 2x, 4x, 8x sizing
            "adapt_to_liquidity": True,  # Scale based on L2 depth
            "min_slice_usdt": 10.0,  # Minimum slice size
            "max_slice_pct_of_orderbook": 0.5,  # Don't exceed 0.5% of best bid/ask
            "spread_limit_bps": 50,  # Skip if spread > 50 bps
        }
    )

    # VOLATILITY-ADAPTIVE GRID SETTINGS - LEVERAGE-AWARE
    # All percentages are PRICE moves, multiply by leverage for margin impact
    # At 50x: 0.4% price = 20% margin, 0.5% = 25%, 1% = 50%
    volatility_grid_config: Dict[str, Any] = field(
        default_factory=lambda: {
            "enabled": True,
            "high_volatility_threshold": 5.0,  # >5% 24h change = high volatility
            "extreme_volatility_threshold": 10.0,  # >10% = extreme
            # Normal volatility (<5%) - Standard scalping
            "normal": {
                "grid_spacing_pct": 0.2,  # 0.2% grid = 10% margin spacing at 50x
                "tp1_pct": 0.4,  # 0.4% = 20% margin gain at 50x
                "sl_pct": 0.5,  # 0.5% = 25% margin loss at 50x
                "max_positions": 3,
            },
            # High volatility (5-10%) - Tighter, faster
            "high": {
                "grid_spacing_pct": 0.15,  # 0.15% grid = 7.5% margin at 50x
                "tp1_pct": 0.3,  # 0.3% = 15% margin gain at 50x
                "sl_pct": 0.4,  # 0.4% = 20% margin loss at 50x
                "max_positions": 2,
            },
            # Extreme volatility (>10%) - Super tight scalps
            "extreme": {
                "grid_spacing_pct": 0.1,  # 0.1% grid = 5% margin at 50x
                "tp1_pct": 0.2,  # 0.2% = 10% margin gain at 50x
                "sl_pct": 0.3,  # 0.3% = 15% margin loss at 50x
                "max_positions": 1,
            },
        }
    )

    # Quality over quantity - STRICT signal filtering (FORTIFIED)
    signal_quality_config: Dict[str, Any] = field(
        default_factory=lambda: {
            "min_l2_score": 70.0,  # RAISED: 70% L2 score (was 65%)
            "min_institutional_score": 68.0,  # RAISED: 68% Citadel (was 60%)
            "require_volume_confirmation": True,
            "require_orderbook_imbalance": True,
            "min_imbalance_ratio": 1.5,  # RAISED: 50% imbalance (was 30%)
            "cooldown_same_symbol_sec": 600,  # RAISED: 10 min cooldown (was 5 min)
            "require_regime_alignment": True,  # NEW: Must align with market regime
            "require_order_flow_confirmation": True,  # NEW: Order flow must confirm
            "min_order_flow_confidence": 60.0,  # NEW: 60% order flow confidence
        }
    )

    # Scanner weight profile selection
    # Options: "default" (balanced OFI-focused) or "microstructure_momentum" (15m/1h momentum)
    weight_profile: str = "default"

    # Institutional execution settings
    use_institutional_execution: bool = False  # Enable institutional-grade execution
    institutional_config: Optional[Dict[str, Any]] = field(default_factory=dict)


@dataclass(slots=True)
class AccountConfig:
    """Enhanced account configuration with trading parameters."""

    account_id: str
    account_name: str
    api_key: str
    secret_key: str
    passphrase: str
    # Account-specific trading parameters
    max_capital_percent: Optional[float] = None  # Override capital usage %
    max_positions: Optional[int] = None  # Max concurrent positions
    max_leverage: Optional[int] = None  # Max leverage override
    worker_type: str = "TradingWorker"  # Worker implementation


def load_worker_config(config_path: str) -> Optional[WorkerConfig]:
    """Load WorkerConfig from JSON file with proper field mapping.

    Args:
        config_path: Path to JSON configuration file

    Returns:
        WorkerConfig instance or None if loading failed
    """
    try:
        config_file = Path(config_path)
        if not config_file.exists():
            logger.info(f"❌ Config file not found: {config_path}")
            return None

        with open(config_file, "r") as f:
            json_config = json.load(f)

        # Extract and map relevant fields from JSON to WorkerConfig
        # Use defaults for any missing fields

        # Capital allocation settings
        capital = json_config.get("capital_allocation", {})

        # Leverage optimization settings
        leverage = json_config.get("leverage_optimization", {})

        # Create WorkerConfig with mapped values
        # Get all valid WorkerConfig parameters from dataclass fields
        valid_params = set(WorkerConfig.__dataclass_fields__.keys())

        # Filter config parameters to only include valid ones
        filtered_config = {
            k: v
            for k, v in {
                # Core strategy settings
                "confidence_threshold": json_config.get("confidence_threshold", 60.0),
                "leverage_range": tuple(json_config.get("leverage_range", [20, 50])),
                "default_leverage": json_config.get("default_leverage", 35),
                "min_leverage": json_config.get("min_leverage", 20),
                "max_leverage": json_config.get("max_leverage", 50),
                "max_symbols": json_config.get("max_symbols", 2000),
                "margin_mode": json_config.get("margin_mode", "cross"),
                "paper_trading": json_config.get("paper_trading", False),
                "execute_trades": json_config.get("execute_trades", True),
                "weights": json_config.get("weights", {}),
                # Capital management settings
                "max_capital_usage_pct": capital.get("max_capital_per_trade_pct", 5.0),
                "min_position_usdt": capital.get("min_position_usdt", 50.0),
                "max_stacked_capital_pct": capital.get("max_stacked_capital_pct", 8.0),
                "max_total_capital_deployed_pct": capital.get(
                    "max_total_capital_deployed_pct", 50.0
                ),
                "min_capital_per_trade_pct": capital.get(
                    "min_capital_per_trade_pct", 2.0
                ),
                "capital_buffer_pct": capital.get("capital_buffer_pct", 25.0),
                # Position limits
                "max_positions_per_symbol": json_config.get(
                    "max_positions_per_symbol", 2
                ),
                "max_total_positions": json_config.get("max_total_positions", 25),
                "max_concurrent_orders": json_config.get("max_concurrent_orders", 30),
                "max_positions_per_direction": json_config.get(
                    "max_positions_per_direction", 10
                ),
                # Entry optimization
                "slippage_tolerance_pct": json_config.get(
                    "slippage_tolerance_pct", 0.15
                ),
                "use_limit_orders": json_config.get("use_limit_orders", True),
                "aggressive_entry_on_strong_signal": json_config.get(
                    "aggressive_entry_on_strong_signal", True
                ),
                # Stop loss settings
                "default_stop_loss_pct": json_config.get("default_stop_loss_pct", 0.5),
                "max_stop_loss_pct": json_config.get("max_stop_loss_pct", 1.0),
                "min_stop_loss_pct": json_config.get("min_stop_loss_pct", 0.3),
                # Take profit settings
                "take_profit_levels": json_config.get(
                    "take_profit_levels",
                    [
                        {"pct": 1.5, "close_pct": 40},
                        {"pct": 3.0, "close_pct": 35},
                        {"pct": 5.0, "close_pct": 25},
                    ],
                ),
                # Risk management
                "daily_loss_limit_pct": json_config.get("daily_loss_limit_pct", 8.0),
                "daily_profit_target_pct": json_config.get(
                    "daily_profit_target_pct", 15.0
                ),
                "max_drawdown_limit_pct": json_config.get(
                    "max_drawdown_limit_pct", 12.0
                ),
                # Scanner settings
                "scan_interval_seconds": json_config.get("scan_interval_seconds", 10),
                "max_symbols_to_scan": json_config.get("max_symbols_to_scan", 2000),
                # Hedge mode settings (FIX: Correct decimal values)
                "hedge_mode_enabled": json_config.get("hedge_mode_enabled", True),
                "pullback_trigger_pct": json_config.get(
                    "pullback_trigger_pct", 0.005
                ),  # 0.5% as decimal
                "min_profit_to_protect_pct": json_config.get(
                    "min_profit_to_protect_pct", 0.01  # 1% as decimal
                ),
                "hedge_size_multiplier": json_config.get("hedge_size_multiplier", 1.20),
                "max_hedge_size_pct": json_config.get(
                    "max_hedge_size_pct", 0.08
                ),  # 8% as decimal
                "reversal_close_pct": json_config.get(
                    "reversal_close_pct", 0.003
                ),  # 0.3% as decimal
                "max_hedge_duration_sec": json_config.get(
                    "max_hedge_duration_sec", 300
                ),
            }.items()
            if k in valid_params
        }

        config = WorkerConfig(**filtered_config)

        logger.info(f"✅ Loaded configuration from {config_path}")
        return config

    except Exception as e:
        logger.info(f"❌ Failed to load configuration from {config_path}: {e}")
        return None
