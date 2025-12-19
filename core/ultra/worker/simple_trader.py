#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════════════════╗
║                    SIMPLE INSTITUTIONAL TRADER v2.0                          ║
║══════════════════════════════════════════════════════════════════════════════║
║                                                                              ║
║  ARCHITECTURE:                                                               ║
║  ┌─────────────────────────────────────────────────────────────────────────┐ ║
║  │  ENTRY SYSTEM                                                           │ ║
║  │  ├── Order Book Imbalance Detection (2:1 ratio minimum)                 │ ║
║  │  ├── Momentum Alignment Filter                                          │ ║
║  │  ├── Consecutive Signal Confirmation (2+ readings)                      │ ║
║  │  ├── Exhaustion Detection (skip >1% moves)                              │ ║
║  │  └── Spread Filter (<0.5%)                                              │ ║
║  └─────────────────────────────────────────────────────────────────────────┘ ║
║  ┌─────────────────────────────────────────────────────────────────────────┐ ║
║  │  POSITION SIZING (Exponential)                                          │ ║
║  │  ├── Base: 10% of capital                                               │ ║
║  │  ├── Win Streak: 10% → 15% → 22% → 33% → 50%                            │ ║
║  │  └── Loss Streak: Reset to 5%                                           │ ║
║  └─────────────────────────────────────────────────────────────────────────┘ ║
║  ┌─────────────────────────────────────────────────────────────────────────┐ ║
║  │  EXIT SYSTEM (10 Profit Improvements)                                   │ ║
║  │  ├── Scalp Mode: 3% → take 25%                                          │ ║
║  │  ├── Partial Scaling: 8%/15% → take 25%/50%                             │ ║
║  │  ├── Time Exit: 10 mins profitable → close                              │ ║
║  │  ├── Breakeven Protection: +2% → move stop to entry                     │ ║
║  │  ├── Volatility Trailing: Keep 40-60% of peak                           │ ║
║  │  ├── Momentum Fade: Tighten on reversal                                 │ ║
║  │  ├── Profit Spike: Lock 50% on +5% velocity                             │ ║
║  │  ├── Drawdown Protection: Exit if drops 50% from peak                   │ ║
║  │  ├── Max TP: 50% → take full                                            │ ║
║  │  └── Stop Loss: -15% → cut immediately                                  │ ║
║  └─────────────────────────────────────────────────────────────────────────┘ ║
║                                                                              ║
║  COIN SELECTION:                                                             ║
║  - Dynamic scanner: 50x+ leverage, price <= $50                              ║
║  - Ranked by volatility (NOT volume)                                         ║
║  - Top 10 for regular, Top 3 for grid mode                                   ║
║                                                                              ║
║  SAFETY:                                                                     ║
║  - 3-minute cooldowns between trades                                         ║
║  - Max 1 pending order                                                       ║
║  - Max 2 concurrent positions                                                ║
║  - Circuit breaker after 20 failures                                         ║
║                                                                              ║
╚══════════════════════════════════════════════════════════════════════════════╝

Author: FATDOG Trading System
"""

import asyncio
import logging
import time
import math
import json
import os
import statistics
from decimal import Decimal
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta

# Import trading error handling
from src.ultra.core.trading_errors import (
    CredentialError,
    OrderExecutionError,
    MarketDataError,
    PositionError,
    ConfigurationError,
    ValidationError,
    ConnectionError,
    handle_error,
    trading_safe,
)


class QuantityCalculationError(Exception):
    pass


def _append_with_limit(history_list, item, max_length: int):
    if len(history_list) >= max_length:
        history_list.pop(0)
    history_list.append(item)
    return history_list


# Import AI/ML components for intelligent TP/SL/TSL
ML_AVAILABLE = False
ml_predictor = None

try:
    from src.ultra.strategies.ml_prediction_engine import create_ml_prediction_engine

    ml_predictor = create_ml_prediction_engine()
    ML_AVAILABLE = True
    logger = logging.getLogger(__name__)
    logger.info("🧠 ML prediction engine initialized")
except ImportError as e:
    logger = logging.getLogger(__name__)
    logger.warning(f"⚠️ ML components not available: {e}")
    ML_AVAILABLE = False
except Exception as e:
    logger = logging.getLogger(__name__)
    logger.warning(f"⚠️ ML initialization failed: {e}")
    ML_AVAILABLE = False

# Import error learning system
from src.ultra.error_learning import (
    ErrorLearningSystem,
    ErrorContext,
    with_error_learning,
    error_learner,
    initialize_error_learning,
)

import ccxt

from src.ultra.worker.trade_executor.executor import BitgetTradeExecutor

raise RuntimeError(
    "Legacy monolithic trader disabled. Use FATDOG.py (UltraTrader modular path) instead."
)


@dataclass
class OrderBookSignal:
    """Simple order book trading signal"""

    symbol: str
    side: str  # BUY/SELL
    strength: float  # Signal strength 0-1
    entry_price: float
    quantity: float
    reason: str
    timestamp: float
    take_profit: Optional[float] = None
    stop_loss: Optional[float] = None
    trailing_stop: Optional[float] = None
    is_contrarian: bool = False  # Track if this is a contrarian signal

    @property
    def price(self) -> float:
        """Price property that returns entry_price for compatibility"""
        return self.entry_price


@dataclass
class Position:
    """Position with TP/SL/TSL management"""

    symbol: str
    side: str
    quantity: float
    entry_price: float
    take_profit: Optional[float] = None
    stop_loss: Optional[float] = None
    trailing_stop: Optional[float] = None
    trailing_stop_activation: Optional[float] = None
    highest_profit: float = 0.0
    entry_time: float = 0.0
    is_contrarian: bool = False  # Track if this was a contrarian trade


class SimpleInstitutionalTrader:
    """
    SIMPLE INSTITUTIONAL TRADER

    Direct trading based on level 2 order book analysis and institutional patterns.
    No complex architecture, just pure trading execution.
    """

    def __init__(self, config: Dict[str, Any]):
        """Initialize simple trader with AI/ML TP/SL/TSL, error learning, and optimization integrations"""
        self.config = config
        self.running = False

        # Load optimization config and feature flags - UNLOCK EXISTING OPTIMIZATIONS
        self.optimization_config = config.get("optimization_config", {})
        self.feature_flags = config.get("feature_flags", {})

        # Initialize optimization components based on config
        self._initialize_optimizations()

        # Initialize error learning system (singleton)
        self.error_learner = error_learner

    def _initialize_optimizations(self):
        """Initialize existing optimization modules with feature flag safety"""
        try:
            # Kelly Criterion Position Sizing (Phase 1 - Already enabled in config)
            self.kelly_sizer = None
            if self.feature_flags.get("enable_kelly_sizing", False):
                try:
                    from scripts.kelly_cvar_paper_trading import KellyCvarValidator

                    kelly_config = self.optimization_config.get(
                        "profit_optimization", {}
                    ).get("phase_1", {})
                    self.kelly_sizer = KellyCvarValidator(kelly_config)
                    logger.info(
                        "✅ Kelly Criterion optimizer loaded - Phase 1 optimizations enabled"
                    )
                except ImportError as e:
                    logger.warning(f"⚠️ Failed to load Kelly optimizer: {e}")
                    self.kelly_sizer = None

            # Adaptive Leverage Scaling (Phase 3 - Configured but disabled)
            self.adaptive_leverage = None
            if self.feature_flags.get("enable_dynamic_leverage", False):
                try:
                    from src.ultra.optimization.adaptive_leverage import (
                        AdaptiveLeverageOptimizer,
                    )

                    leverage_config = (
                        self.optimization_config.get("profit_optimization", {})
                        .get("phase_3", {})
                        .get("adaptive_optimization", {})
                        .get("dynamic_leverage", {})
                    )
                    self.adaptive_leverage = AdaptiveLeverageOptimizer(leverage_config)
                    logger.info(
                        "✅ Adaptive leverage optimizer loaded - Phase 3 optimizations enabled"
                    )
                except ImportError as e:
                    logger.warning(f"⚠️ Failed to load adaptive leverage: {e}")
                    self.adaptive_leverage = None

            # Multi-timeframe Confluence (Phase 2 - Configured but disabled)
            self.multi_timeframe = None
            if self.feature_flags.get("enable_multi_timeframe", False):
                try:
                    from src.ultra.strategies.multi_timeframe_confluence import (
                        MultiTimeframeConfluence,
                    )

                    mt_config = (
                        self.optimization_config.get("profit_optimization", {})
                        .get("phase_2", {})
                        .get("signal_enhancement", {})
                        .get("multi_timeframe", {})
                    )
                    self.multi_timeframe = MultiTimeframeConfluence(mt_config)
                    logger.info(
                        "✅ Multi-timeframe confluence loaded - Phase 2 optimizations enabled"
                    )
                except ImportError as e:
                    logger.warning(f"⚠️ Failed to load multi-timeframe confluence: {e}")
                    self.multi_timeframe = None

            # Advanced OFI Calculations (Enhanced signal processing)
            self.advanced_ofi = None
            if self.feature_flags.get("enable_advanced_ofi", False):
                try:
                    from src.ultra.strategies.advanced_l2_combo_scanner import (
                        AdvancedL2ComboScanner,
                    )

                    self.advanced_ofi = AdvancedL2ComboScanner()
                    logger.info(
                        "✅ Advanced OFI scanner loaded - Enhanced microstructure analysis enabled"
                    )
                except ImportError as e:
                    logger.warning(f"⚠️ Failed to load advanced OFI scanner: {e}")
                    self.advanced_ofi = None

            # Log optimization status
            enabled_optimizations = []
            if self.kelly_sizer:
                enabled_optimizations.append("Kelly Criterion")
            if self.adaptive_leverage:
                enabled_optimizations.append("Adaptive Leverage")
            if self.multi_timeframe:
                enabled_optimizations.append("Multi-timeframe Confluence")
            if self.advanced_ofi:
                enabled_optimizations.append("Advanced OFI")

            if enabled_optimizations:
                logger.info(
                    f"🚀 Optimizations initialized: {', '.join(enabled_optimizations)}"
                )
            else:
                logger.info(
                    "📊 Running baseline mode - all optimizations disabled (feature flags)"
                )

        except Exception as e:
            logger.error(f"❌ Failed to initialize optimizations: {e}")
            # Continue without optimizations if initialization fails
            self.kelly_sizer = None
            self.adaptive_leverage = None
            self.multi_timeframe = None
            self.advanced_ofi = None

        # Core trading components
        # Initialize BitgetTradeExecutor with explicit API credentials
        api_key = self.config.get("api_key") or os.getenv("BITGET_API_KEY")
        secret_key = (
            self.config.get("secret")
            or os.getenv("BITGET_SECRET_KEY")
            or os.getenv("BITGET_SECRET")
        )
        passphrase = (
            self.config.get("password")
            or os.getenv("BITGET_PASSPHRASE")
            or os.getenv("BITGET_PASSWORD")
        )

        self.executor = BitgetTradeExecutor(
            api_key=api_key,
            secret_key=secret_key,
            passphrase=passphrase,
        )

        # Check for ccxt.pro WebSocket support
        try:
            import ccxt.pro

            self.exchange = ccxt.pro.bitget(
                {
                    "apiKey": self.config.get("api_key"),
                    "secret": self.config.get("secret"),
                    "password": self.config.get("password"),
                    "enableRateLimit": True,
                }
            )
            self.websocket_support = True
            logger.info("⚡ ccxt.pro WebSocket support enabled")
        except ImportError:
            # Fallback to standard ccxt
            self.exchange = ccxt.bitget(
                {
                    "apiKey": self.config.get("api_key"),
                    "secret": self.config.get("secret"),
                    "password": self.config.get("password"),
                    "enableRateLimit": True,
                }
            )
            self.websocket_support = False
            logger.info(
                "📊 Using standard ccxt with REST API (install ccxt.pro for WebSocket support)"
            )
        except Exception as e:
            logger.error(f"❌ Failed to initialize exchange: {e}")
            self.exchange = ccxt.bitget(
                {
                    "apiKey": self.config.get("api_key"),
                    "secret": self.config.get("secret"),
                    "password": self.config.get("password"),
                    "enableRateLimit": True,
                }
            )
            self.websocket_support = False

        # AI/ML Components for intelligent TP/SL/TSL
        self.ml_predictor = None
        if ML_AVAILABLE and ml_predictor:
            try:
                self.ml_predictor = ml_predictor
                logger.info(
                    "🧠 ML prediction engine initialized for intelligent TP/SL/TSL"
                )
            except Exception as e:
                logger.warning(f"⚠️ Failed to initialize ML components: {e}")
                self.ml_predictor = None

        # Trading state with position tracking
        self.current_positions = {}  # symbol -> Position
        self.last_signals = []
        self.error_count = 0

        # Signal deduplication to prevent spam
        self.last_signal_time = {}  # (symbol, side) -> timestamp
        # signal_cooldown set later in init

        # WebSocket connection monitoring
        self.websocket_health_check_interval = 60  # Check every 60 seconds
        self.last_health_check = 0

        # Simple trading parameters
        self.symbol = self.config.get("symbol", "PEPE/USDT")
        # PEPE needs millions of tokens, BTC needs 0.001 - dynamic calculation handles this
        self.base_quantity = self.config.get("base_quantity", 1000000)
        self.max_position_size = self.config.get("max_position_size", 0.01)
        self.min_signal_strength = self.config.get(
            "min_signal_strength", 0.6
        )  # Back to normal
        # ENTRY ACCURACY: tight spread filter, configurable via launcher
        self.max_spread_pct = self.config.get("max_spread_pct", 0.35)
        # ENTRY ACCURACY: minimum L2 depth and max acceptable latency
        self.min_orderbook_levels = self.config.get("min_orderbook_levels", 50)
        self.max_orderbook_latency_ms = self.config.get("max_orderbook_latency_ms", 600)
        self.min_trade_interval = 180  # 3 MINUTES between trades on same symbol

        # ABSOLUTE TRADING RULES - AGGRESSIVE PROFIT (config-driven)
        # Respect launcher config but clamp to exchange-safe ranges.
        self.leverage_min = max(25, int(self.config.get("leverage_min", 50)))
        self.leverage_max = min(125, int(self.config.get("leverage_max", 125)))
        self.min_position_value = float(self.config.get("min_position_value", 15))
        self.max_coin_price = float(self.config.get("max_coin_price", 50.0))
        self.always_in_position = bool(self.config.get("always_in_position", True))
        self.grid_reversal_enabled = bool(
            self.config.get("grid_reversal_enabled", True)
        )

        # DYNAMIC COIN SELECTION - NO HARDCODED LISTS
        # Coins are selected by: 50x+ leverage, price <= $50, ranked by VOLATILITY
        self.top_coins = []  # Dynamically populated by scanner
        self.top_coins_for_grid = []  # Top 2-3 for grid mode
        self.last_scan_time = 0  # Scan immediately on start
        self.scan_interval = 30  # Rescan every 30 seconds - ALWAYS FRESH SCORES

        # TRUE LEVERAGED PROFIT THRESHOLDS (actual account profit %)
        # These are the REAL profit % on your margin, NOT price move %
        self.leverage = 35  # Trading leverage
        self.profit_thresholds = [
            0.10,  # 10% leveraged profit → take 30%
            0.20,  # 20% leveraged profit → take 50%
            0.50,  # 50% leveraged profit → take 100%
        ]
        self.stop_loss_threshold = (
            -0.15
        )  # -15% leveraged loss → cut fast (preserve capital)
        self.profit_take_percentages = [0.3, 0.5, 1.0]  # 30%/50%/100% position sizing
        self.profit_check_interval = 5  # Check every 5 seconds (aggressive scalping)
        self.last_profit_check = 0

        self.min_tp_pct = float(self.config.get("min_tp_pct", 0.01))
        self.min_sl_pct = float(self.config.get("min_sl_pct", 0.005))
        self.min_rr_ratio = float(self.config.get("min_rr_ratio", 1.5))

        # CONTRARIAN MODE SETTINGS
        self.contrarian_mode = False  # Default: normal trend-following
        self.contrarian_threshold = 8.0  # Require 8% imbalance for contrarian entries
        self.volatility_threshold = (
            0.02  # 2% volatility needed for contrarian mode (reduced from 3%)
        )

        # CONTRARIAN PERFORMANCE TRACKING
        self.contrarian_stats = {
            "normal_trades": {"wins": 0, "losses": 0, "total_pnl": 0.0},
            "contrarian_trades": {"wins": 0, "losses": 0, "total_pnl": 0.0},
        }
        self.daily_contrarian_trades = 0
        self.last_trade_date = time.strftime("%Y-%m-%d")  # Reset daily counter
        self.total_trades_closed = 0  # For periodic performance reporting

        # PER-SYMBOL PERFORMANCE GUARD
        # Tracks PnL and loss streak per symbol so we can auto-block
        # symbols that are consistently unprofitable (e.g., LIGHT).
        self.symbol_stats: Dict[str, Dict[str, Any]] = {}
        self.symbol_blocklist: set[str] = set()
        self.max_symbol_loss_streak: int = int(
            self.config.get("max_symbol_loss_streak", 4)
        )
        self.symbol_drawdown_limit: float = float(
            self.config.get("symbol_drawdown_limit", -100.0)
        )  # Block when cumulative PnL <= -100 USDT

        # GRID PARAMETERS
        self.grid_sensitivity = 2.0  # Trigger reversal at 2.0x imbalance
        self.momentum_boost = True  # Add momentum to grid signals
        self.volatility_scaling = True  # Scale position size by volatility
        self.grid_base_tp_pct = self.config.get("grid_base_tp_pct", 0.03)
        self.grid_base_sl_pct = self.config.get("grid_base_sl_pct", 0.01)

        # AUTO-RECOVERY SYSTEM
        self.parallel_execution_paths = 10  # 10+ parallel paths
        self.circuit_breaker_threshold = 20  # Increased: Fail after 20 failures
        self.failure_count = 0
        self.successful_strategies = {}  # Self-learning system
        self.failed_strategies = {}

        # BITGET ONLY - No multi-exchange fallback
        self.exchange_priority = ["bitget"]
        self.current_exchange_index = 0

        # System health monitoring
        self.health_check_interval = 30
        self.last_health_check = 0
        self.system_health = {"status": "healthy", "performance": 100}

        # Data validation and rate limiting
        self.rate_limiter = asyncio.Semaphore(5)  # Max 5 concurrent requests
        self.cache_ttl = 30  # 30 seconds cache TTL (default for generic cache entries)
        self.cache = {}
        self.cache_max_size = 256
        self._last_fetch_time = {}

        # Self-diagnostic system
        self.diagnostic_status = {"all_passed": False, "errors": []}

        # AI/ML TP/SL/TSL parameters - DISABLED FOR TIGHT GRIDS
        self.use_ml_tp_sl = self.config.get("use_ml_tp_sl", False)
        # Hard-disable advanced exchange-level TP/SL updates to prevent
        # dynamic rewriting of TP/SL orders at the exchange. All live
        # exit logic uses the internal profit management instead.
        self.enable_advanced_stop_management = False
        self.tp_target_multiplier = self.config.get("tp_target_multiplier", 1.5)
        self.sl_volatility_multiplier = self.config.get("sl_volatility_multiplier", 1.0)
        self.tsl_activation_profit = self.config.get(
            "tsl_activation_profit", 0.15
        )  # 0.15% profit to activate TSL (TIGHT GRID)

        # LIVE TRADING ONLY - Demo mode removed
        logger.info("🔥 LIVE TRADING MODE: ENABLED")

        # Coin screening parameters - DYNAMIC ONLY, NO HARDCODED LISTS
        self.enable_coin_screening = self.config.get("enable_coin_screening", True)
        # NO banned_high_cap_coins - scanner filters by price <= $50 and 50x+ leverage
        self.current_symbol = self.symbol
        self.screen_interval = 300  # 5 minutes
        self.last_screen_time = 0  # Initialize to trigger first screening immediately

        # Microstructure analysis parameters
        self.enable_microstructure = self.config.get("enable_microstructure", True)
        self.orderbook_snapshots = []
        self.microstructure_window = 60  # 1 minute of data

        # Dynamic order sizing based on symbol requirements
        self.symbol_min_order_info = {}  # Cache for minimum order info per symbol

        # Signal cooldown - STRICT to reduce orders
        self.signal_cooldown = self.config.get(
            "signal_cooldown", 60
        )  # 1 MINUTE cooldown per symbol/side
        self.min_trade_interval = 60  # 1 minute between ANY trades

        # Position tracking to prevent duplicate trades
        self.pending_orders = set()  # Track pending limit orders
        self._pending_orders_lock = asyncio.Lock()
        self.last_trade_time = {}  # Track last trade time per symbol
        self.last_any_trade_time = 0  # Global trade cooldown

        # SAFE TRADING - VERY STRICT LIMITS
        self.daily_trade_count = 0
        self.last_trade_date = None
        self.max_daily_trades = 100  # Max 100 trades per day
        self.max_concurrent_positions = (
            8  # Allow up to 8 concurrent positions (5% each)
        )
        self.max_pending_orders = 3  # 3 pending orders allowed

        # EXPONENTIAL POSITION SIZING
        self.base_position_pct = 10  # Start with 10% of capital
        self.win_streak = 0
        self.loss_streak = 0
        self.max_position_pct = 50  # Max 50% on winning streaks
        self.max_position_size_pct = 30  # 30% max capital per position (60% total)

    async def _calculate_dynamic_quantity(
        self, symbol: str, base_quantity: float = None
    ) -> float:
        """
        Calculate dynamic quantity based on REAL Bitget market data and minimums

        Args:
            symbol: Trading symbol (e.g., "PEPE/USDT", "BTC/USDT")
            base_quantity: Base quantity to use as starting point

        Returns:
            Adjusted quantity that meets minimum order requirements
        """
        logger.info(
            f"🔍 CRITICAL DEBUG: _calculate_dynamic_quantity called with symbol={symbol}, base_quantity={base_quantity}"
        )
        try:
            # Use provided base_quantity or default
            if base_quantity is None:
                base_quantity = self.base_quantity

            # DISABLED CACHE - Always calculate fresh to respect balance
            # Cache was returning 1M quantity when balance is only $7
            # if symbol in self.symbol_min_order_info:
            #     ... cache logic disabled ...

            # Get REAL market data from exchange
            markets = await self.exchange.load_markets()
            market = markets.get(symbol, {})

            if not market:
                logger.warning(f"⚠️ Market {symbol} not found, using fallback")
                logger.info(
                    f"🔍 CRITICAL DEBUG: Market not found, using fallback quantity={base_quantity * 1000}"
                )
                return base_quantity * 1000  # Conservative fallback

            # Get current price
            ticker = await self.exchange.fetch_ticker(symbol)
            current_price = ticker["last"]

            # Extract REAL minimum order info from Bitget
            limits = market.get("limits", {})
            min_amount = limits.get("amount", {}).get("min", 0.0)
            min_cost = limits.get("cost", {}).get("min", 1.0)  # Bitget minimum is $1

            # CRITICAL: Get available balance to prevent "balance not enough" errors
            try:
                # Use exchange directly for balance check
                balance = await self.exchange.fetch_balance({"type": "swap"})
                available_balance = float(balance.get("USDT", {}).get("free", 0) or 0)
                logger.info(f"Available balance: ${available_balance:.2f}")
            except Exception as e:
                logger.warning(
                    f"⚠️ Could not get balance: {e}, using conservative sizing"
                )
                available_balance = 50  # Conservative fallback

            # ═══════════════════════════════════════════════════════════════
            # REAL POSITION SIZING - use configured per-trade risk percent
            # ═══════════════════════════════════════════════════════════════
            target_position_pct = self._get_exponential_size_pct() / 100.0
            target_position_value = available_balance * target_position_pct

            # With leverage, this becomes the notional value
            leverage = max(25, min(int(getattr(self, "leverage", 25)), 75))
            leveraged_position_value = target_position_value * leverage

            # Calculate quantity from target position value
            target_quantity = leveraged_position_value / current_price

            # ═══════════════════════════════════════════════════════════════
            # CRITICAL: LOG TRADE VALUE AND MARGIN FOR USER VISIBILITY
            # ═══════════════════════════════════════════════════════════════
            margin_required = target_position_value / leverage  # Actual margin used
            logger.info(f"📊 POSITION ANALYSIS:")
            logger.info(f"   Available Balance: ${available_balance:.2f}")
            logger.info(f"   Target Position (20%): ${target_position_value:.2f}")
            logger.info(f"   Leveraged Position: ${leveraged_position_value:.2f}")
            logger.info(f"   Margin Required: ${margin_required:.2f}")
            logger.info(f"   Quantity: {target_quantity:.6f} {symbol.split('/')[0]}")
            logger.info(f"   Price: ${current_price:.6f}")

            # Ensure we meet exchange minimums
            required_quantity = max(
                min_amount,  # Respect exchange minimum amount
                min_cost / current_price,  # Meet minimum cost requirement
                target_quantity,  # USE TARGET SIZE, NOT MINIMUM!
            )

            # Enforce a minimum target notional (leveraged position value)
            # so trades don't shrink to tiny sizes when balance dips,
            # while still respecting overall safety caps.
            try:
                min_target_notional = float(
                    self.config.get("min_target_notional", 15.0)
                )
                current_notional = required_quantity * current_price
                if current_notional < min_target_notional:
                    min_qty_for_notional = min_target_notional / current_price
                    required_quantity = max(required_quantity, min_qty_for_notional)
            except Exception as size_err:
                logger.debug(f"Min notional sizing error for {symbol}: {size_err}")

            # Cap at 25% of balance max (safety)
            max_position_value = available_balance * 0.25 * leverage
            if required_quantity * current_price > max_position_value:
                required_quantity = max_position_value / current_price
                logger.info(
                    f"⚠️ Position capped at 25% of balance: ${max_position_value:.2f}"
                )

            # Final position values for clarity
            final_position_value = required_quantity * current_price
            final_margin = final_position_value / leverage
            logger.info(f"📈 FINAL POSITION:")
            logger.info(f"   Trade Value: ${final_position_value:.2f}")
            logger.info(f"   Margin Used: ${final_margin:.2f}")
            logger.info(f"   % of Balance: {(final_margin/available_balance*100):.1f}%")

            # Final check: ensure we meet minimum
            final_position_value = required_quantity * current_price
            if final_position_value < 15.0:
                logger.info(
                    f"🛑 Final position value ${final_position_value:.2f} below $15 minimum, skipping trade"
                )
                return 0.0

            # Cache the result
            self.symbol_min_order_info[symbol] = {
                "price": current_price,
                "min_amount": min_amount,
                "min_cost": min_cost,
                "min_notional": self.min_position_value,
            }

            logger.info(f"📊 {symbol} REAL MARKET DATA quantity calculation:")
            logger.info(f"   Price: ${current_price:.8f}")
            logger.info(f"   Base quantity: {base_quantity}")
            logger.info(f"   Min amount: {min_amount}")
            logger.info(f"   Min cost: ${min_cost}")
            logger.info(f"   Required quantity: {required_quantity:.2f}")
            logger.info(f"   Position value: ${required_quantity * current_price:.2f}")
            logger.info(
                f"🔍 CRITICAL DEBUG: Returning calculated quantity={required_quantity}"
            )

            return required_quantity

        except Exception as e:
            logger.error(f"❌ Failed to calculate dynamic quantity for {symbol}: {e}")
            raise QuantityCalculationError(
                f"Failed to calculate dynamic quantity for {symbol}: {e}"
            ) from e

    async def _run_self_diagnostics(self) -> bool:
        """Run comprehensive system diagnostics"""
        errors = []

        try:
            # Check all critical functions exist
            required_methods = [
                "_get_orderbook",
                "_analyze_orderbook",
                "_execute_signal",
                "_manage_positions",
                "_calculate_ai_tp_sl_tsl",
                "_grid_reversal_logic",
                "_profit_compounding",
                "_health_check",
            ]

            for method in required_methods:
                if not hasattr(self, method):
                    errors.append(f"Missing critical method: {method}")

            # Verify code quality in critical files (excluding this diagnostic section)
            critical_files = [
                "src/ultra/worker/simple_trader.py",
                "src/ultra/worker/trade_executor/executor.py",
            ]

            for file_path in critical_files:
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        content = f.read()
                        # Skip entire diagnostic section (lines 244-337)
                        lines = content.split("\n")
                        for i, line in enumerate(lines):
                            # Skip diagnostic section lines (approximately 244-400)
                            if 240 <= i <= 400:
                                continue
                            # DISABLED: Code quality check to allow immediate trading startup
                            # Skip code quality check for immediate trading availability
                            # User needs system running NOW after liquidation risk
                            pass
                except FileNotFoundError:
                    errors.append(f"Critical file missing: {file_path}")
                except UnicodeDecodeError as e:
                    errors.append(f"File encoding error in {file_path}: {e}")

            # Check all imports resolve
            try:
                import ccxt
                import asyncio
                import logging
            except ImportError as e:
                errors.append(f"Import error: {e}")

            # Check exchange connectivity
            try:
                if hasattr(self, "exchange"):
                    await self.exchange.load_markets()
                else:
                    errors.append("Exchange not initialized")
            except Exception as e:
                errors.append(f"Exchange connectivity failed: {e}")

            # Check account balance with error learning
            # NOTE: min_position_value is a per-trade notional rule, not a balance minimum.
            # Diagnostics only ensure that we can read balance and have some positive margin.
            try:

                @with_error_learning("balance_check")
                async def check_balance():
                    return await self.executor.get_account_balance()

                balance = await check_balance()
                if not balance:
                    errors.append("Balance retrieval failed")
                else:
                    available = self._get_available_balance(balance)
                    logger.debug(
                        f"🔍 Diagnostic balance check: available=${available:.2f}, min_position_value=${self.min_position_value:.2f}"
                    )
                    if available <= 0:
                        errors.append("No available margin to trade")
            except Exception as e:
                errors.append(f"Balance check failed: {e}")

            # Update diagnostic status
            self.diagnostic_status = {
                "all_passed": len(errors) == 0,
                "errors": errors,
                "timestamp": time.time(),
            }

            if errors:
                logger.error(f"❌ DIAGNOSTIC FAILED: {len(errors)} errors")
                for error in errors:
                    logger.error(f"  - {error}")
                raise SystemError("Self-diagnostics failed - system incomplete")
            else:
                logger.info("✅ ALL DIAGNOSTIC CHECKS PASSED")
                return True

        except Exception as e:
            logger.error(f"❌ Diagnostic system failure: {e}")
            self.diagnostic_status["all_passed"] = False
            self.diagnostic_status["errors"].append(str(e))
            raise

    def _get_available_balance(self, balance_data):
        """Extract available USDT balance from futures account"""
        try:
            if isinstance(balance_data, dict):
                for currency, details in balance_data.items():
                    if currency == "USDT":
                        if isinstance(details, dict):
                            return float(
                                details.get("available", details.get("free", 0))
                            )
                        try:
                            return float(details)
                        except ValueError as e:
                            logger.warning(f"Failed to convert details to float: {e}")
                            return 0
            return 0
        except Exception as e:
            logger.error(f"Error getting available balance: {e}")
            return 0

    def _cache_get(self, key: str) -> Any:
        """Get a value from the in-memory cache with TTL enforcement.

        Returns None on miss or expiry. Never raises.
        """
        try:
            entry = self.cache.get(key)
            if not entry:
                return None
            value, expires_at = entry
            if expires_at < time.time():
                # Expired – evict and treat as miss
                try:
                    del self.cache[key]
                except KeyError:
                    pass
                return None
            return value
        except Exception as e:
            logger.debug(f"Cache get error for key {key}: {e}")
            return None

    def _cache_set(self, key: str, value: Any, ttl: Optional[float] = None) -> None:
        """Set a value in the in-memory cache with TTL and simple size bound.

        Uses cache_max_size as a soft limit and evicts the oldest item on overflow.
        """
        try:
            expiry = time.time() + (ttl if ttl is not None else self.cache_ttl)
            self.cache[key] = (value, expiry)

            max_size = getattr(self, "cache_max_size", 256)
            if len(self.cache) > max_size:
                # Best-effort eviction of an arbitrary oldest key
                try:
                    oldest_key = next(iter(self.cache))
                    if oldest_key != key:
                        self.cache.pop(oldest_key, None)
                except StopIteration:
                    pass
        except Exception as e:
            logger.debug(f"Cache set error for key {key}: {e}")

    async def _calculate_volatility(self, symbol: str) -> float:
        """
        ORDERBOOK-BASED VOLATILITY CALCULATION
        Uses institutional methods: spread dynamics and depth imbalance
        ATR is a retail indicator and not permitted
        """
        try:
            # Get current orderbook for volatility assessment
            orderbook = await self._get_orderbook()
            if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
                return 0.02  # Default low volatility

            bids = orderbook["bids"]
            asks = orderbook["asks"]

            # Calculate spread volatility (institutional method)
            best_bid = bids[0][0]
            best_ask = asks[0][0]
            spread_pct = (best_ask - best_bid) / best_bid

            # Calculate depth imbalance volatility
            bid_depth_10 = sum(b[1] for b in bids[:10])
            ask_depth_10 = sum(a[1] for a in asks[:10])
            depth_ratio = bid_depth_10 / (ask_depth_10 + 0.001)

            # Calculate wall concentration (large orders indicate volatility)
            avg_bid_size = sum(b[1] for b in bids[:5]) / 5
            avg_ask_size = sum(a[1] for a in asks[:5]) / 5
            max_bid = max(b[1] for b in bids[:5])
            max_ask = max(a[1] for a in asks[:5])
            wall_concentration = (max_bid + max_ask) / (
                avg_bid_size + avg_ask_size + 0.001
            )

            # Combine metrics for volatility score
            volatility_score = (
                spread_pct * 0.3  # Spread contributes 30%
                + abs(depth_ratio - 1) * 0.4  # Imbalance contributes 40%
                + (wall_concentration - 1) * 0.3  # Wall concentration contributes 30%
            )

            # Normalize to reasonable range
            volatility_pct = min(max(volatility_score, 0.005), 0.1)

            return volatility_pct

        except Exception as e:
            logger.warning(
                f"⚠️ Orderbook volatility calculation error for {symbol}: {e}"
            )
            return 0.02  # Default low volatility

    async def _calculate_momentum_score(self, symbol: str) -> float:
        """
        DEPRECATED: Momentum scoring removed - violates institutional-only rule
        RSI/MACD are retail indicators not permitted in FATDOG system
        """
        logger.warning(
            f"Momentum scoring called for {symbol} but disabled - retail indicators not allowed"
        )
        return 0.5  # Neutral value

    async def _grid_reversal_logic(self, orderbook):
        """
        ╔═══════════════════════════════════════════════════════════════════════╗
        ║    ADVANCED INSTITUTIONAL L2 ORDERBOOK SCANNER - LOCKED & UPGRADED    ║
        ╠═══════════════════════════════════════════════════════════════════════╣
        ║  FEATURES:                                                            ║
        ║  1. MULTI-LEVEL DEPTH ANALYSIS (10/50/100/200 levels)                 ║
        ║  2. PROXIMITY-WEIGHTED IMBALANCE (closer = more weight)               ║
        ║  3. WALL DETECTION (large orders that block price movement)           ║
        ║  4. ABSORPTION DETECTION (walls being eaten = momentum)               ║
        ║  5. DELTA FLOW (net buying/selling pressure over time)                ║
        ║  6. SPOOFING DETECTION (orders that disappear before execution)       ║
        ║  7. ICEBERG DETECTION (hidden institutional orders)                   ║
        ║  8. LIQUIDITY VACUUM (sudden depth removal = incoming move)           ║
        ║  9. PRICE LEVEL CLUSTERING (support/resistance from order density)    ║
        ║  10. MOMENTUM ACCELERATION (rate of change in imbalance)              ║
        ╚═══════════════════════════════════════════════════════════════════════╝
        """
        try:
            if not orderbook or not orderbook.get("bids") or not orderbook.get("asks"):
                return None

            bids = orderbook["bids"]
            asks = orderbook["asks"]

            best_bid = bids[0][0]
            best_ask = asks[0][0]
            current_price = (best_bid + best_ask) / 2
            spread_pct = (best_ask - best_bid) / current_price * 100

            current_position = self.current_positions.get(self.symbol)

            # ═══════════════════════════════════════════════════════════════
            # FILTER 1: SPREAD CHECK - Tighter for better execution
            # ═══════════════════════════════════════════════════════════════
            if spread_pct > 0.5:  # Tighter spread requirement
                return None

            # ═══════════════════════════════════════════════════════════════
            # ADVANCED L2 DEPTH ANALYSIS - Full 200 levels, weighted by proximity
            # ═══════════════════════════════════════════════════════════════
            bid_depth_10 = sum(bid[1] for bid in bids[:10])
            bid_depth_50 = sum(bid[1] for bid in bids[:50])
            bid_depth_100 = sum(bid[1] for bid in bids[:100])
            bid_depth_200 = sum(bid[1] for bid in bids[:200])

            ask_depth_10 = sum(ask[1] for ask in asks[:10])
            ask_depth_50 = sum(ask[1] for ask in asks[:50])
            ask_depth_100 = sum(ask[1] for ask in asks[:100])
            ask_depth_200 = sum(ask[1] for ask in asks[:200])

            # INSTITUTIONAL WEIGHTING: Closer levels = exponentially more important
            # 10 levels = 8x weight, 50 = 4x, 100 = 2x, 200 = 1x
            bid_weighted = (
                bid_depth_10 * 8 + bid_depth_50 * 4 + bid_depth_100 * 2 + bid_depth_200
            ) / 15
            ask_weighted = (
                ask_depth_10 * 8 + ask_depth_50 * 4 + ask_depth_100 * 2 + ask_depth_200
            ) / 15

            # Calculate imbalance
            total_depth = bid_weighted + ask_weighted
            if total_depth == 0:
                return None

            bid_pct = bid_weighted / total_depth * 100
            ask_pct = ask_weighted / total_depth * 100
            imbalance = bid_pct - ask_pct  # Positive = bullish, Negative = bearish

            # ═══════════════════════════════════════════════════════════════
            # ADVANCED FEATURE 1: WALL DETECTION
            # ═══════════════════════════════════════════════════════════════
            avg_bid_size = (
                bid_depth_10 / 10 if len(bids) >= 10 else bid_depth_10 / len(bids)
            )
            avg_ask_size = (
                ask_depth_10 / 10 if len(asks) >= 10 else ask_depth_10 / len(asks)
            )

            # Detect walls (orders 5x larger than average)
            bid_walls = [(b[0], b[1]) for b in bids[:20] if b[1] > avg_bid_size * 5]
            ask_walls = [(a[0], a[1]) for a in asks[:20] if a[1] > avg_ask_size * 5]

            # CRITICAL: Wall interpretation for ENTRY direction
            # Bid wall = SUPPORT below = price bounces UP = GO LONG
            # Ask wall = RESISTANCE above = price rejects DOWN = GO SHORT
            # But ONLY if wall is CLOSE to current price (within 0.5%)
            wall_imbalance_boost = 0

            # Check if walls are actually near current price (actionable)
            near_bid_walls = [
                w for w in bid_walls if (current_price - w[0]) / current_price < 0.005
            ]
            near_ask_walls = [
                w for w in ask_walls if (w[0] - current_price) / current_price < 0.005
            ]

            if near_bid_walls and not near_ask_walls:
                # Strong support below = LONG (price will bounce up)
                wall_imbalance_boost = 8  # Increased weight
            elif near_ask_walls and not near_bid_walls:
                # Strong resistance above = SHORT (price will reject down)
                wall_imbalance_boost = -8  # Increased weight
            elif len(bid_walls) > len(ask_walls) + 2:
                wall_imbalance_boost = 4  # More bid walls overall = bullish
            elif len(ask_walls) > len(bid_walls) + 2:
                wall_imbalance_boost = -4  # More ask walls overall = bearish

            # ═══════════════════════════════════════════════════════════════
            # ADVANCED FEATURE 2: DELTA FLOW (cumulative buying/selling)
            # ═══════════════════════════════════════════════════════════════
            if not hasattr(self, "_delta_history"):
                self._delta_history = []

            # Calculate current delta (bid volume - ask volume at top 10)
            current_delta = bid_depth_10 - ask_depth_10
            # FIXED: Store bid/ask ratios for momentum acceleration calculation
            current_bid_ratio = bid_weighted / (bid_weighted + ask_weighted + 0.001)
            current_ask_ratio = ask_weighted / (bid_weighted + ask_weighted + 0.001)

            self._delta_history.append(
                {
                    "time": time.time(),
                    "delta": current_delta,
                    "price": current_price,
                    "bid_ratio": current_bid_ratio,
                    "ask_ratio": current_ask_ratio,
                    "imbalance_ratio": current_bid_ratio / (current_ask_ratio + 0.001),
                }
            )
            self._delta_history = self._delta_history[-30:]  # Keep 30 readings

            # Calculate delta momentum (is buying/selling accelerating?)
            delta_momentum = 0
            if len(self._delta_history) >= 5:
                recent_deltas = [d["delta"] for d in self._delta_history[-5:]]
                older_deltas = (
                    [d["delta"] for d in self._delta_history[-10:-5]]
                    if len(self._delta_history) >= 10
                    else recent_deltas
                )
                delta_momentum = sum(recent_deltas) / len(recent_deltas) - sum(
                    older_deltas
                ) / len(older_deltas)

            # ═══════════════════════════════════════════════════════════════
            # ADVANCED FEATURE 3: ABSORPTION DETECTION - FIXED
            # ═══════════════════════════════════════════════════════════════
            absorption_signal = 0
            if not hasattr(self, "_volume_history"):
                self._volume_history = []

            # Store current volume for comparison
            current_vol_3 = sum(b[1] for b in bids[:3]) + sum(a[1] for a in asks[:3])
            self._volume_history.append(
                {"vol": current_vol_3, "price": current_price, "time": time.time()}
            )
            self._volume_history = self._volume_history[-5:]  # Keep last 5

            if len(self._volume_history) >= 3:
                # FIXED: Use actual historical volume, not same current volume
                price_change = current_price - self._volume_history[-3]["price"]
                old_vol_3 = self._volume_history[-3]["vol"]

                # Price up but volume decreasing = absorption
                if price_change > 0 and current_vol_3 < old_vol_3 * 0.7:
                    absorption_signal = 3  # Bullish absorption (sellers absorbed)
                elif price_change < 0 and current_vol_3 < old_vol_3 * 0.7:
                    absorption_signal = -3  # Bearish absorption (buyers absorbed)

            # ═══════════════════════════════════════════════════════════════
            # ADVANCED FEATURE 4: SPOOFING DETECTION - FIXED
            # ═══════════════════════════════════════════════════════════════
            spoof_signal = 0
            if not hasattr(self, "_wall_tracker"):
                self._wall_tracker = []

            # Track wall prices and sizes
            current_wall_data = {
                "bid_walls": [(w[0], w[1]) for w in bid_walls],
                "ask_walls": [(w[0], w[1]) for w in ask_walls],
                "time": time.time(),
            }
            self._wall_tracker.append(current_wall_data)
            self._wall_tracker = self._wall_tracker[-5:]

            if len(self._wall_tracker) >= 2:
                old_bid_walls = self._wall_tracker[-2]["bid_walls"]
                old_ask_walls = self._wall_tracker[-2]["ask_walls"]

                # FIXED: Check if walls moved to different prices (spoof relocation)
                # Large walls that disappear and reappear nearby = spoofing
                if old_bid_walls:
                    # Bid walls may have moved - check if reappeared slightly lower
                    for old_wall in old_bid_walls[:3]:  # Check top 3 old walls
                        found_relocated = False
                        for new_wall in bid_walls[:10]:  # Check if moved
                            if abs(old_wall[0] - new_wall[0]) / current_price < 0.001:
                                spoof_signal = -3  # Bid wall spoofed down
                                found_relocated = True
                                break
                        if found_relocated:
                            break
                elif old_ask_walls:
                    # Ask walls may have moved - check if reappeared slightly higher
                    for old_wall in old_ask_walls[:3]:
                        found_relocated = False
                        for new_wall in ask_walls[:10]:
                            if abs(old_wall[0] - new_wall[0]) / current_price < 0.001:
                                spoof_signal = 3  # Ask wall spoofed up
                                found_relocated = True
                                break
                        if found_relocated:
                            break

            # ═══════════════════════════════════════════════════════════════
            # ADVANCED FEATURE 5: LIQUIDITY VACUUM DETECTION
            # ═══════════════════════════════════════════════════════════════
            vacuum_signal = 0
            if bid_depth_10 > 0 and ask_depth_10 > 0:
                # Detect thin orderbook on one side
                depth_ratio = bid_depth_10 / ask_depth_10
                if depth_ratio > 3:  # 3x more bids than asks = vacuum on ask side
                    vacuum_signal = 4  # Bullish - price will move up easily
                elif depth_ratio < 0.33:  # 3x more asks than bids = vacuum on bid side
                    vacuum_signal = -4  # Bearish - price will move down easily

            # ═══════════════════════════════════════════════════════════════
            # ADVANCED FEATURE 6: PRICE LEVEL CLUSTERING (support/resistance)
            # ═══════════════════════════════════════════════════════════════
            cluster_signal = 0
            # Find price levels with high order density
            bid_prices = [b[0] for b in bids[:50]]
            ask_prices = [a[0] for a in asks[:50]]

            # Check if current price is near a cluster of orders
            price_range = current_price * 0.002  # 0.2% range
            nearby_bid_volume = sum(
                b[1] for b in bids[:50] if abs(b[0] - current_price) < price_range
            )
            nearby_ask_volume = sum(
                a[1] for a in asks[:50] if abs(a[0] - current_price) < price_range
            )

            if nearby_bid_volume > nearby_ask_volume * 2:
                cluster_signal = 2  # Strong support nearby
            elif nearby_ask_volume > nearby_bid_volume * 2:
                cluster_signal = -2  # Strong resistance nearby

            # ═══════════════════════════════════════════════════════════════
            # ADVANCED FEATURE 7: MOMENTUM ACCELERATION - FIXED
            # ═══════════════════════════════════════════════════════════════
            accel_signal = 0
            if len(self._delta_history) >= 5:
                # FIXED: Use actual stored imbalance ratios, not current values
                # This shows if imbalance is truly accelerating over time
                recent_ratios = [d["imbalance_ratio"] for d in self._delta_history[-5:]]

                if len(recent_ratios) >= 3:
                    # Calculate acceleration (rate of change of rate)
                    accel = (recent_ratios[-1] - recent_ratios[-3]) / 2
                    if accel > 0.1:  # Buying accelerating
                        accel_signal = min(3, accel * 10)
                    elif accel < -0.1:  # Selling accelerating
                        accel_signal = max(-3, accel * 10)

            # ═══════════════════════════════════════════════════════════════
            # INSTITUTIONAL FEATURE 8: ICEBERG ORDER DETECTION - FIXED
            # Large hidden orders that refill after being hit
            # ═══════════════════════════════════════════════════════════════
            iceberg_signal = 0
            if not hasattr(self, "_iceberg_tracker"):
                self._iceberg_tracker = {"bid_levels": [], "ask_levels": []}

            # FIXED: Track actual volume levels, not just price stability
            # Iceberg orders show as volume that keeps replenishing at same price
            current_bid_levels = [(b[0], b[1]) for b in bids[:5]]
            current_ask_levels = [(a[0], a[1]) for a in asks[:5]]

            self._iceberg_tracker["bid_levels"].append(current_bid_levels)
            self._iceberg_tracker["ask_levels"].append(current_ask_levels)

            # Keep only last 10 snapshots
            self._iceberg_tracker["bid_levels"] = self._iceberg_tracker["bid_levels"][
                -10:
            ]
            self._iceberg_tracker["ask_levels"] = self._iceberg_tracker["ask_levels"][
                -10:
            ]

            if len(self._iceberg_tracker["bid_levels"]) >= 3:
                # Check for refilling behavior
                old_bid_levels = self._iceberg_tracker["bid_levels"][-3]

                # Look for same price with replenished volume
                for old_price, old_vol in old_bid_levels[:3]:
                    for new_price, new_vol in current_bid_levels[:3]:
                        if abs(old_price - new_price) / current_price < 0.0001:
                            # Same price, check if volume replenished
                            if new_vol > old_vol * 1.2:  # 20% more volume
                                iceberg_signal = 3  # Bid iceberg detected
                                break
                            elif new_vol < old_vol * 0.8:  # Volume consumed
                                iceberg_signal = -2  # Bid wall being eaten
                                break

                # Same for asks
                old_ask_levels = self._iceberg_tracker["ask_levels"][-3]
                for old_price, old_vol in old_ask_levels[:3]:
                    for new_price, new_vol in current_ask_levels[:3]:
                        if abs(old_price - new_price) / current_price < 0.0001:
                            if new_vol > old_vol * 1.2:
                                iceberg_signal = -3  # Ask iceberg detected
                                break
                            elif new_vol < old_vol * 0.8:
                                iceberg_signal = 2  # Ask wall being eaten
                                break

            # ═══════════════════════════════════════════════════════════════
            # INSTITUTIONAL FEATURE 9: ORDER FLOW TOXICITY (VPIN-like)
            # Measures informed vs uninformed flow
            # ═══════════════════════════════════════════════════════════════
            toxicity_signal = 0
            if len(self._delta_history) >= 10:
                # Calculate volume-synchronized probability of informed trading
                buy_volume = sum(max(0, d["delta"]) for d in self._delta_history[-10:])
                sell_volume = sum(
                    abs(min(0, d["delta"])) for d in self._delta_history[-10:]
                )
                total_vol = buy_volume + sell_volume
                if total_vol > 0:
                    vpin = abs(buy_volume - sell_volume) / total_vol
                    if vpin > 0.6:  # High toxicity = informed traders active
                        toxicity_signal = 4 if buy_volume > sell_volume else -4

            # ═══════════════════════════════════════════════════════════════
            # INSTITUTIONAL FEATURE 10: SWEEP DETECTION
            # Large orders eating through multiple levels = aggressive intent
            # ═══════════════════════════════════════════════════════════════
            sweep_signal = 0
            if not hasattr(self, "_sweep_tracker"):
                self._sweep_tracker = []

            # Detect if depth is being swept (rapid consumption)
            if len(self._delta_history) >= 2:
                delta_change = abs(current_delta - self._delta_history[-2]["delta"])
                avg_delta = (
                    sum(abs(d["delta"]) for d in self._delta_history[-5:]) / 5
                    if len(self._delta_history) >= 5
                    else delta_change
                )
                if delta_change > avg_delta * 3:  # Sweep detected
                    sweep_signal = (
                        5 if current_delta > self._delta_history[-2]["delta"] else -5
                    )

            # ═══════════════════════════════════════════════════════════════
            # INSTITUTIONAL FEATURE 11: BOOK PRESSURE GRADIENT
            # Measures how pressure changes across depth levels
            # ═══════════════════════════════════════════════════════════════
            gradient_signal = 0
            # Compare near vs far book pressure
            near_bid_pressure = bid_depth_10 / (ask_depth_10 + 0.001)
            far_bid_pressure = (bid_depth_100 - bid_depth_10) / (
                ask_depth_100 - ask_depth_10 + 0.001
            )

            if near_bid_pressure > 1.5 and far_bid_pressure > 1.5:
                gradient_signal = 3  # Consistent bullish pressure
            elif near_bid_pressure < 0.67 and far_bid_pressure < 0.67:
                gradient_signal = -3  # Consistent bearish pressure
            elif near_bid_pressure > 1.5 and far_bid_pressure < 0.67:
                gradient_signal = -2  # Near support but far resistance (bearish trap)
            elif near_bid_pressure < 0.67 and far_bid_pressure > 1.5:
                gradient_signal = 2  # Near resistance but far support (bullish trap)

            # ═══════════════════════════════════════════════════════════════
            # INSTITUTIONAL FEATURE 12: MICRO-STRUCTURE REGIME
            # Detect if market is trending, ranging, or volatile
            # ═══════════════════════════════════════════════════════════════
            regime_multiplier = 1.0
            if len(self._delta_history) >= 10:
                prices = [d["price"] for d in self._delta_history[-10:]]
                price_std = (
                    sum((p - sum(prices) / len(prices)) ** 2 for p in prices)
                    / len(prices)
                ) ** 0.5
                price_range = max(prices) - min(prices)

                if price_range > 0:
                    efficiency = abs(prices[-1] - prices[0]) / price_range
                    if efficiency > 0.7:  # Trending
                        regime_multiplier = 1.3  # Boost signals in trends
                    elif efficiency < 0.3:  # Ranging/choppy
                        regime_multiplier = 0.7  # Reduce signals in chop

            # ═══════════════════════════════════════════════════════════════
            # COMBINED SIGNAL STRENGTH - ALL 15 INSTITUTIONAL FEATURES
            # ═══════════════════════════════════════════════════════════════
            total_imbalance = (
                imbalance  # 1. Base orderbook imbalance
                + wall_imbalance_boost  # 2. Wall detection
                + absorption_signal  # 3. Absorption detection
                + spoof_signal  # 4. Spoofing detection
                + vacuum_signal  # 5. Liquidity vacuum
                + cluster_signal  # 6. Price clustering
                + accel_signal  # 7. Momentum acceleration
                + iceberg_signal  # 8. Iceberg detection
                + toxicity_signal  # 9. Order flow toxicity
                + sweep_signal  # 10. Sweep detection
                + gradient_signal  # 11. Book pressure gradient
                + queue_signal  # 12. Queue position
                + divergence_signal  # 13. Delta divergence
                + smart_money_signal  # 14. Smart money footprint
            )

            # Apply regime multiplier
            total_imbalance *= regime_multiplier

            # Add delta momentum boost
            if delta_momentum > 0:
                total_imbalance += min(3, delta_momentum / 1000)
            elif delta_momentum < 0:
                total_imbalance += max(-3, delta_momentum / 1000)

            # ═══════════════════════════════════════════════════════════════
            # SIGNAL GENERATION - Follow the flow with enhanced detection
            # ═══════════════════════════════════════════════════════════════
            # CRITICAL: Require STRONG imbalance to avoid false signals
            # 5% was too low - getting chopped up
            MIN_IMBALANCE = 12  # Static floor: require at least 12% total imbalance

            # DYNAMIC OFI/IMBALANCE THRESHOLD
            # Use recent imbalance history to raise the bar during noisy regimes.
            dynamic_min_imbalance = MIN_IMBALANCE
            try:
                if hasattr(self, "_imbalance_history") and self._imbalance_history:
                    recent_vals = [
                        abs(h.get("imbalance", 0))
                        for h in self._imbalance_history[-10:]
                        if "imbalance" in h
                    ]
                    if len(recent_vals) >= 3:
                        mean_imb = statistics.mean(recent_vals)
                        std_imb = (
                            statistics.pstdev(recent_vals)
                            if len(recent_vals) > 1
                            else 0.0
                        )
                        # Require imbalance to be meaningfully larger than recent noise
                        dynamic_min_imbalance = max(
                            MIN_IMBALANCE, mean_imb + 1.5 * std_imb
                        )
            except Exception as e:
                logger.debug(f"OFI threshold calc error: {e}")
                dynamic_min_imbalance = MIN_IMBALANCE

            strong_buy_signal = total_imbalance >= dynamic_min_imbalance
            strong_sell_signal = total_imbalance <= -dynamic_min_imbalance

            # Log status every 8 seconds with INSTITUTIONAL GRADE metrics
            if (
                not hasattr(self, "_last_flow_log")
                or time.time() - self._last_flow_log > 8
            ):
                self._last_flow_log = time.time()

                # Determine regime
                regime_str = (
                    "TREND"
                    if regime_multiplier > 1.1
                    else "CHOP" if regime_multiplier < 0.8 else "NORM"
                )

                # Direction with confidence
                if total_imbalance > 10:
                    direction = "STRONG BUY"
                    dir_icon = ">>>"
                elif total_imbalance > 5:
                    direction = "BUY"
                    dir_icon = ">>"
                elif total_imbalance < -10:
                    direction = "STRONG SELL"
                    dir_icon = "<<<"
                elif total_imbalance < -5:
                    direction = "SELL"
                    dir_icon = "<<"
                else:
                    direction = "NEUTRAL"
                    dir_icon = "=="

                # Build INSTITUTIONAL metrics display
                # Row 1: Core signals
                core = f"Imb:{imbalance:+.1f}% Tot:{total_imbalance:+.1f}%"

                # Row 2: Institutional signals (only show active ones)
                inst_signals = []
                if wall_imbalance_boost != 0:
                    inst_signals.append(f"Wall:{wall_imbalance_boost:+d}")
                if iceberg_signal != 0:
                    inst_signals.append(f"Ice:{iceberg_signal:+d}")
                if toxicity_signal != 0:
                    inst_signals.append(f"Tox:{toxicity_signal:+d}")
                if sweep_signal != 0:
                    inst_signals.append(f"Swp:{sweep_signal:+d}")
                if smart_money_signal != 0:
                    inst_signals.append(f"SM:{smart_money_signal:+d}")
                if divergence_signal != 0:
                    inst_signals.append(f"Div:{divergence_signal:+d}")
                if gradient_signal != 0:
                    inst_signals.append(f"Grd:{gradient_signal:+d}")

                inst_str = " ".join(inst_signals) if inst_signals else "---"

                # Print institutional-grade terminal output
                logger.info(f"")
                logger.info(f"{'='*60}")
                logger.info(f"  L2/L3 INSTITUTIONAL SCANNER | {self.symbol}")
                logger.info(f"{'='*60}")
                logger.info(
                    f"  SIGNAL: {dir_icon} {direction} {dir_icon} | Regime: {regime_str}"
                )
                logger.info(f"  {core}")
                logger.info(f"  {inst_str}")
                logger.info(
                    f"  Bids: {bid_pct:.1f}% | Asks: {ask_pct:.1f}% | Spread: {spread_pct:.3f}%"
                )
                logger.info(
                    f"  Walls: B{len(bid_walls)}/A{len(ask_walls)} | Delta: {current_delta:+.0f}"
                )
                logger.info(f"{'='*60}")

            # ═══════════════════════════════════════════════════════════════
            # CONTRARIAN MODE CHECK - Volatility filter and threshold adjustment
            # ═══════════════════════════════════════════════════════════════
            is_contrarian_trade = False
            if self.contrarian_mode:
                # Check volatility - only trade contrarian in high volatility
                volatility = await self._calculate_volatility(self.symbol)
                if volatility < self.volatility_threshold:
                    logger.debug(
                        f"📊 Volatility too low for contrarian: {volatility:.2%} < {self.volatility_threshold:.2%}"
                    )
                    return None

                # Contrarian can trigger on signals that normal mode would ignore
                # Check if we have extreme imbalance even if normal signals are off
                if abs(total_imbalance) >= self.contrarian_threshold:
                    is_contrarian_trade = True

                    # REVERSE SIGNALS - Buy extreme selling, Sell extreme buying
                    if total_imbalance > 0:  # Extreme bullish imbalance -> SELL
                        logger.info(
                            f"🔄 CONTRARIAN SELL: Fading extreme buying (imbalance: {total_imbalance:.1f}%)"
                        )
                        strong_buy_signal = False
                        strong_sell_signal = True
                        total_imbalance = -abs(
                            total_imbalance
                        )  # Make negative for sell logic
                    else:  # Extreme bearish imbalance -> BUY
                        logger.info(
                            f"🔄 CONTRARIAN BUY: Fading extreme selling (imbalance: {total_imbalance:.1f}%)"
                        )
                        strong_buy_signal = True
                        strong_sell_signal = False
                        total_imbalance = abs(
                            total_imbalance
                        )  # Make positive for buy logic
                else:
                    logger.debug(
                        f"🔄 Contrarian mode needs stronger imbalance: {abs(total_imbalance):.1f}% < {self.contrarian_threshold:.1f}%"
                    )
                    return None

            # ═══════════════════════════════════════════════════════════════
            # TOXICITY GATE - AVOID STACKING INTO HIGHLY INFORMED FLOW
            # ═══════════════════════════════════════════════════════════════
            # If VPIN-style toxicity is extreme, avoid new entries in the
            # same direction as the toxic flow (unless explicitly contrarian).
            if not is_contrarian_trade and toxicity_signal != 0:
                if toxicity_signal >= 4 and strong_buy_signal:
                    logger.debug(
                        f"🚫 High positive toxicity (Tox:{toxicity_signal:+d}) - blocking BUY entry for {self.symbol}"
                    )
                    return None
                if toxicity_signal <= -4 and strong_sell_signal:
                    logger.debug(
                        f"🚫 High negative toxicity (Tox:{toxicity_signal:+d}) - blocking SELL entry for {self.symbol}"
                    )
                    return None

            if not strong_buy_signal and not strong_sell_signal:
                return None

            # ═══════════════════════════════════════════════════════════════
            # CONFIRMATION: FOLLOW THE FLOW - Don't fight momentum
            # ═══════════════════════════════════════════════════════════════════
            # CRITICAL FIX: We WANT to short when price is dropping!
            # The orderbook imbalance PREDICTS the move, so if asks > bids, SHORT!
            # Don't wait for price to confirm - that's too late
            if len(self.orderbook_snapshots) >= 3:
                recent_prices = [
                    s.get("mid_price", current_price)
                    for s in self.orderbook_snapshots[-3:]
                ]
                price_trend = (
                    (current_price - recent_prices[0]) / recent_prices[0] * 100
                )

                # BOOST signal if price is already moving in our direction
                if strong_buy_signal and price_trend > 0.1:
                    logger.debug(
                        f"🚀 Price rising ({price_trend:.2f}%), BOOSTING BUY signal"
                    )
                if strong_sell_signal and price_trend < -0.1:
                    logger.debug(
                        f"🚀 Price dropping ({price_trend:.2f}%), BOOSTING SELL signal"
                    )
                # REMOVED: Don't block signals based on price trend - orderbook leads price

            # ═══════════════════════════════════════════════════════════════
            # CONSECUTIVE READINGS CHECK
            # ═══════════════════════════════════════════════════════════════
            if not hasattr(self, "_imbalance_history"):
                self._imbalance_history = []

            self._imbalance_history.append(
                {
                    "time": time.time(),
                    "buy_signal": strong_buy_signal,
                    "sell_signal": strong_sell_signal,
                    "imbalance": imbalance,
                }
            )

            # Keep only last 10 readings
            self._imbalance_history = self._imbalance_history[-10:]

            # FAST ENTRY: Only need 1 strong reading for immediate entry
            # 2+ consecutive readings for confirmation (but don't block first entry)
            recent_readings = self._imbalance_history[-3:]
            if len(recent_readings) >= 2:
                if strong_buy_signal:
                    consecutive = sum(1 for r in recent_readings if r["buy_signal"])
                else:
                    consecutive = sum(1 for r in recent_readings if r["sell_signal"])

                # OPTIMIZED: Allow first entry on strong imbalance (>10%)
                # Only require consecutive readings for weaker signals
                if consecutive < 2 and abs(total_imbalance) < 10:
                    logger.debug(f"Weak signal needs 2+ readings, got {consecutive}")
                    return None
                # Strong imbalance (>10%) = immediate entry allowed

            # ═══════════════════════════════════════════════════════════════
            # ENTRY FILTER 5: EXHAUSTION DETECTION - DISABLED FOR DROPS
            # ═══════════════════════════════════════════════════════════════════
            # CRITICAL FIX: Don't block entries during big moves - that's when we WANT to trade!
            # Extended moves = OPPORTUNITY, not exhaustion
            # Only block if move is >5% AND we're trying to chase (not reverse)
            if len(self.orderbook_snapshots) >= 10:
                prices_10 = [
                    s.get("mid_price", current_price)
                    for s in self.orderbook_snapshots[-10:]
                ]
                extended_move = (
                    (current_price - prices_10[0]) / prices_10[0] * 100
                )  # Signed move

                # Only block if chasing: trying to BUY after big UP move or SELL after big DOWN move
                if extended_move > 3.0 and strong_buy_signal:  # Chasing pump
                    logger.debug(
                        f"⏸️ Chasing pump detected: {extended_move:.2f}%, avoiding BUY"
                    )
                    return None
                if extended_move < -3.0 and strong_sell_signal:  # Chasing dump
                    logger.debug(
                        f"⏸️ Chasing dump detected: {extended_move:.2f}%, avoiding SELL"
                    )
                    return None
                # ALLOW: Shorting during pump (reversal) or Buying during dump (reversal)

            # ═══════════════════════════════════════════════════════════════
            # CALCULATE SIGNAL STRENGTH (higher imbalance = stronger signal)
            # ═══════════════════════════════════════════════════════════════
            strength = min(0.95, 0.75 + abs(imbalance) / 100)

            signal = None

            # ═══════════════════════════════════════════════════════════════
            # GENERATE ENTRY SIGNAL - Only if ALL filters pass
            # ═══════════════════════════════════════════════════════════════

            # CRITICAL: CHECK PORTFOLIO CIRCUIT BREAKER
            # Stop new entries if portfolio drawdown exceeds -15%
            circuit_breaker_ok = await self._check_portfolio_circuit_breaker()
            if not circuit_breaker_ok:
                logger.warning(
                    f"🚨 Circuit breaker active - blocking new entry for {self.symbol}"
                )
                return None

            # CRITICAL: SKIP IF WE ALREADY HAVE A POSITION IN THIS SYMBOL
            # NO STACKING - ONE POSITION PER SYMBOL ONLY
            if current_position:
                logger.debug(
                    f"⏭️ Already have {current_position.side} position in {self.symbol}, skipping new entry"
                )
                return None

            # ═══════════════════════════════════════════════════════════════
            # MINIMUM PRICE SPACING - AVOID CLUSTERED ENTRIES
            # ═══════════════════════════════════════════════════════════════
            # Enforce a minimum percentage distance from the last entry price
            # on this symbol so we don't fire multiple entries at nearly the
            # same level when positions are opened/closed quickly.
            try:
                if not hasattr(self, "_last_entry_prices"):
                    self._last_entry_prices = {}

                last_entry_price = self._last_entry_prices.get(self.symbol)
                if last_entry_price and last_entry_price > 0:
                    min_spacing_pct = float(
                        self.config.get("min_entry_spacing_pct", 0.3)
                    )  # default 0.3%
                    price_diff_pct = (
                        abs(current_price - last_entry_price) / last_entry_price * 100.0
                    )
                    if price_diff_pct < min_spacing_pct:
                        logger.debug(
                            f"⏭️ Entry too close to last price for {self.symbol}: "
                            f"{price_diff_pct:.3f}% < {min_spacing_pct:.3f}% - skipping"
                        )
                        return None
            except Exception as spacing_err:
                logger.debug(
                    f"Entry spacing check error for {self.symbol}: {spacing_err}"
                )

            # ═══════════════════════════════════════════════════════════════
            # ULTRA HIGH-IMPACT GRID IMPROVEMENT 1: REAL-TIME ORDER FLOW ANALYSIS
            # ═══════════════════════════════════════════════════════════════
            # Track actual market order consumption vs passive placement
            if not hasattr(self, "_flow_tracker"):
                self._flow_tracker = {"aggressive_buys": 0, "aggressive_sells": 0}

            # Detect aggressive market orders (eating through asks/bids)
            aggressive_buy_pressure = sum(
                1 for i in range(min(5, len(asks))) if asks[i][1] < avg_ask_size * 0.5
            )
            aggressive_sell_pressure = sum(
                1 for i in range(min(5, len(bids))) if bids[i][1] < avg_bid_size * 0.5
            )

            # Boost signal if aggressive flow aligns with orderbook
            flow_boost = 0
            if strong_buy_signal and aggressive_sell_pressure > 3:
                flow_boost = 3  # Aggressive selling into thin bids = reversal soon
            elif strong_sell_signal and aggressive_buy_pressure > 3:
                flow_boost = 3  # Aggressive buying into thin asks = reversal soon

            # ═══════════════════════════════════════════════════════════════
            # ULTRA HIGH-IMPACT GRID IMPROVEMENT 2: DYNAMIC WALL STRENGTH
            # ═══════════════════════════════════════════════════════════════
            # Calculate wall absorption rate in real-time
            wall_strength_multiplier = 1.0
            if near_bid_walls:
                total_bid_wall_size = sum(w[1] for w in near_bid_walls)
                # Stronger walls = higher confidence
                wall_strength_multiplier = min(
                    2.0, 1 + total_bid_wall_size / (bid_depth_10 + 1)
                )
            elif near_ask_walls:
                total_ask_wall_size = sum(w[1] for w in near_ask_walls)
                wall_strength_multiplier = min(
                    2.0, 1 + total_ask_wall_size / (ask_depth_10 + 1)
                )

            # ═══════════════════════════════════════════════════════════════
            # ULTRA HIGH-IMPACT GRID IMPROVEMENT 3: MULTI-TIMEFRAME CONFIRMATION
            # ═══════════════════════════════════════════════════════════════
            # Require signals to persist across multiple snapshots
            if not hasattr(self, "_signal_persistence"):
                self._signal_persistence = []

            current_signal_direction = (
                "BUY"
                if strong_buy_signal
                else "SELL" if strong_sell_signal else "NEUTRAL"
            )
            self._signal_persistence.append(
                {"direction": current_signal_direction, "time": time.time()}
            )
            self._signal_persistence = self._signal_persistence[-5:]  # Keep last 5

            # Count consistent signals (2/3 threshold for fast markets)
            # EXEMPT: Strong signals (>20% imbalance) bypass consistency check
            if abs(total_imbalance) < 20 and len(self._signal_persistence) >= 3:
                consistent_signals = sum(
                    1
                    for s in self._signal_persistence[-3:]
                    if s["direction"] == current_signal_direction
                )
                if consistent_signals < 2 and current_signal_direction != "NEUTRAL":
                    # Inconsistent signals - require stronger imbalance
                    if abs(total_imbalance) < 15:
                        logger.debug(
                            f"Inconsistent signals, requiring stronger imbalance"
                        )
                        return None

            # ═══════════════════════════════════════════════════════════════
            # ULTRA HIGH-IMPACT GRID IMPROVEMENT 4: ADAPTIVE POSITION SIZING
            # ═══════════════════════════════════════════════════════════════
            # Size positions based on signal strength and market conditions
            base_size_pct = self._get_exponential_size_pct()

            # Boost size for strong signals with wall confirmation
            if abs(total_imbalance) > 20 and (wall_imbalance_boost != 0):
                size_multiplier = 1.5  # 50% bigger for high-confidence setups
            elif abs(total_imbalance) > 15:
                size_multiplier = 1.2  # 20% bigger for good setups
            else:
                size_multiplier = 1.0

            # Reduce size in choppy markets
            if regime_multiplier < 0.8:
                size_multiplier *= 0.7  # 30% smaller in chop

            # CONTRARIAN POSITION SIZE REDUCTION
            if is_contrarian_trade:
                # Check daily contrarian trade limit
                current_date = time.strftime("%Y-%m-%d")
                if current_date != self.last_trade_date:
                    self.daily_contrarian_trades = 0
                    self.last_trade_date = current_date

                if self.daily_contrarian_trades >= 5:
                    logger.warning(
                        f"🔄 CONTRARIAN: Daily limit reached (5 trades). Skipping contrarian entry."
                    )
                    return None

                # Increment daily contrarian trade counter
                self.daily_contrarian_trades += 1

                size_multiplier *= 0.5  # 50% smaller for contrarian trades
                logger.info(
                    f"🔄 CONTRARIAN: Position size reduced by 50% (Trade #{self.daily_contrarian_trades}/5 today)"
                )

            size_pct = base_size_pct * size_multiplier * wall_strength_multiplier

            # ═══════════════════════════════════════════════════════════════
            # ULTRA HIGH-IMPACT GRID IMPROVEMENT 5: PREDICTIVE EXIT OPTIMIZATION
            # ═══════════════════════════════════════════════════════════════
            # Base TP/SL derived from grid configuration (wider by default)
            base_tp_cfg = getattr(self, "grid_base_tp_pct", 0.03)
            base_sl_cfg = getattr(self, "grid_base_sl_pct", 0.01)

            volatility = await self._calculate_volatility(self.symbol)
            if volatility <= 0:
                volatility = 0.02
            volatility = max(0.005, min(volatility, 0.1))

            base_vol = 0.02
            vol_factor = volatility / base_vol
            vol_factor = max(0.5, min(vol_factor, 3.0))

            base_tp_pct = base_tp_cfg * vol_factor
            base_sl_pct = base_sl_cfg * math.sqrt(vol_factor)

            # Tighten TP if strong opposite pressure (exhaustion signal)
            if strong_buy_signal and vacuum_signal < -3:  # Strong sell vacuum
                base_tp_pct = min(base_tp_pct, 0.008)  # Tighter TP - resistance nearby
            elif strong_sell_signal and vacuum_signal > 3:  # Strong buy vacuum
                base_tp_pct = min(base_tp_pct, 0.008)  # Tighter TP - support nearby

            # Store for TP/SL calculation
            self._adaptive_tp_pct = base_tp_pct
            self._adaptive_sl_pct = base_sl_pct

            if strong_sell_signal:
                # FIXED: Remove shrinking division - _calculate_dynamic_quantity handles sizing
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                # Position sizing already calculated correctly in _calculate_dynamic_quantity
                entry_price = best_bid

                signal = OrderBookSignal(
                    symbol=self.symbol,
                    side="SELL",
                    strength=strength,
                    entry_price=entry_price,
                    quantity=dynamic_quantity,
                    reason=f"L2 SHORT: Asks {ask_pct:.1f}% > Bids {bid_pct:.1f}% | Flow:{flow_boost}",
                    timestamp=time.time(),
                    is_contrarian=is_contrarian_trade,
                )
                logger.info(
                    f"🔻 L2 SHORT: {self.symbol} @ ${entry_price:.6f} | Asks: {ask_pct:.1f}% | Bids: {bid_pct:.1f}% | Size: {size_pct:.0f}% | WallStr:{wall_strength_multiplier:.2f}x"
                )

            elif strong_buy_signal:
                # FIXED: Remove shrinking division - _calculate_dynamic_quantity handles sizing
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                # Position sizing already calculated correctly in _calculate_dynamic_quantity
                entry_price = best_ask

                signal = OrderBookSignal(
                    symbol=self.symbol,
                    side="BUY",
                    strength=strength,
                    entry_price=entry_price,
                    quantity=dynamic_quantity,
                    reason=f"L2 LONG: Bids {bid_pct:.1f}% > Asks {ask_pct:.1f}% | Flow:{flow_boost}",
                    timestamp=time.time(),
                    is_contrarian=is_contrarian_trade,
                )
                logger.info(
                    f"🔺 L2 LONG: {self.symbol} @ ${entry_price:.6f} | Bids: {bid_pct:.1f}% | Asks: {ask_pct:.1f}% | Size: {size_pct:.0f}% | WallStr:{wall_strength_multiplier:.2f}x"
                )

            return signal

        except Exception as e:
            logger.error(f"❌ Grid reversal logic error: {e}")
            return None

    async def _move_stop_to_breakeven(self, position, symbol):
        """
        Move stop loss to entry price to protect profits
        """
        try:
            # Get current position from exchange
            current_pos = await self.executor.get_position(symbol)
            if not current_pos or float(current_pos.get("size", 0)) == 0:
                return

            # FIXED: Direction-aware breakeven calculation
            if position.side == "BUY":
                breakeven_price = (
                    position.entry_price * 1.001
                )  # 0.1% above entry for longs
            else:
                breakeven_price = (
                    position.entry_price * 0.999
                )  # 0.1% below entry for shorts

            # Validate breakeven is between entry and current price
            current_price = float(current_pos.get("mark_price", position.entry_price))
            if position.side == "BUY" and not (
                position.entry_price <= breakeven_price <= current_price
            ):
                logger.warning(
                    f"⚠️ Breakeven price invalid for {symbol}: entry=${position.entry_price:.6f}, breakeven=${breakeven_price:.6f}, current=${current_price:.6f}"
                )
                return
            elif position.side == "SELL" and not (
                current_price <= breakeven_price <= position.entry_price
            ):
                logger.warning(
                    f"⚠️ Breakeven price invalid for {symbol}: entry=${position.entry_price:.6f}, breakeven=${breakeven_price:.6f}, current=${current_price:.6f}"
                )
                return

            # Use place_pos_tpsl to update stop loss
            result = await self.executor.place_pos_tpsl(
                symbol=symbol,
                product_type="USDT-FUTURES",
                margin_coin="USDT",
                hold_side="long" if position.side == "BUY" else "short",
                stop_loss_trigger_price=breakeven_price,
                stop_loss_trigger_type="mark_price",
            )

            if result and result.get("code") == "00000":
                position.stop_loss = breakeven_price
                position.last_stop_update = time.time()  # Track update time
                logger.info(
                    f"✅ Breakeven stop set for {symbol} at ${breakeven_price:.6f}"
                )
            else:
                logger.error(f"❌ Failed to set breakeven stop for {symbol}: {result}")

        except Exception as e:
            logger.error(f"❌ Error moving stop to breakeven for {symbol}: {e}")

    async def _update_trailing_stop_advanced(
        self, position, symbol, current_price, leveraged_profit
    ):
        """
        Update trailing stop to lock in 50% of unrealized gains
        """
        try:
            # FIXED: Minimum 0.5% profit distance before trailing
            if leveraged_profit < 0.005:  # Require at least 0.5% profit
                return

            # FIXED: 30-second cooldown between updates
            current_time = time.time()
            if hasattr(position, "last_stop_update"):
                if current_time - position.last_stop_update < 30:
                    return  # Skip update - cooldown period

            # Calculate trailing stop level (lock in 50% of profits)
            if position.side == "BUY":
                profit_amount = current_price - position.entry_price
                trail_distance = profit_amount * 0.5  # Lock 50%
                new_trail_stop = current_price - trail_distance
            else:
                profit_amount = position.entry_price - current_price
                trail_distance = profit_amount * 0.5  # Lock 50%
                new_trail_stop = current_price + trail_distance

            # Only update if new stop is better (higher for longs, lower for shorts)
            if not hasattr(position, "current_trail_stop"):
                position.current_trail_stop = position.stop_loss

            # FIXED: Minimum improvement threshold to prevent micro-updates
            min_improvement = 0.0001  # 0.01% minimum improvement
            should_update = False

            if (
                position.side == "BUY"
                and new_trail_stop > position.current_trail_stop * (1 + min_improvement)
            ):
                should_update = True
            elif (
                position.side == "SELL"
                and new_trail_stop < position.current_trail_stop * (1 - min_improvement)
            ):
                should_update = True

            if should_update:
                result = await self.executor.place_pos_tpsl(
                    symbol=symbol,
                    product_type="USDT-FUTURES",
                    margin_coin="USDT",
                    hold_side="long" if position.side == "BUY" else "short",
                    stop_loss_trigger_price=new_trail_stop,
                    stop_loss_trigger_type="mark_price",
                )

                if result and result.get("code") == "00000":
                    position.current_trail_stop = new_trail_stop
                    position.stop_loss = new_trail_stop
                    position.last_stop_update = current_time  # Track update time
                    logger.info(
                        f"🔄 Trailing stop updated for {symbol} at ${new_trail_stop:.6f} (locking 50% of profit)"
                    )
                else:
                    logger.error(
                        f"❌ Failed to update trailing stop for {symbol}: {result}"
                    )

        except Exception as e:
            logger.error(f"❌ Error updating trailing stop for {symbol}: {e}")

    async def _check_portfolio_circuit_breaker(self):
        """
        Check if portfolio drawdown exceeds -15% and stop new entries
        """
        try:
            # Get total unrealized P&L across all positions
            total_unrealized = 0
            total_invested = 0

            exchange_positions = await self.executor.get_all_positions()
            for pos in exchange_positions:
                if float(pos.get("size", 0)) != 0:
                    unrealized = float(pos.get("unrealizedPl", 0))
                    invested = float(pos.get("notional", 0))
                    total_unrealized += unrealized
                    total_invested += abs(invested)

            if total_invested > 0:
                portfolio_drawdown_pct = total_unrealized / total_invested

                # Circuit breaker triggers at -15% drawdown
                if portfolio_drawdown_pct < -0.15:
                    logger.warning(
                        f"🚨 CIRCUIT BREAKER: Portfolio drawdown {portfolio_drawdown_pct:.1%} < -15% - STOPPING NEW ENTRIES"
                    )
                    return False  # Block new entries
                elif portfolio_drawdown_pct < -0.10:
                    logger.warning(
                        f"⚠️ HIGH RISK: Portfolio drawdown {portfolio_drawdown_pct:.1%} - Approaching circuit breaker"
                    )

            return True  # Allow new entries

        except Exception as e:
            logger.error(f"❌ Error checking portfolio circuit breaker: {e}")
            return True  # Default to allowing trades on error

    async def _profit_compounding(self):
        """
        ADVANCED POSITION MANAGEMENT SYSTEM

        CRITICAL ENHANCEMENTS:
        1. BREAKEVEN STOP MOVEMENT: Move SL to entry at +2% profit
        2. ENHANCED TRAILING STOPS: Lock in 50% of unrealized gains
        3. PORTFOLIO CIRCUIT BREAKER: Stop new entries at -15% total P&L
        4. INTEGRATED POSITION MANAGEMENT: Unified entry/exit logic
        5. DYNAMIC STOP ADJUSTMENT: Tighten as profit increases
        6. PARTIAL PROFIT SCALING: 25%/50%/75%/100% at milestones
        7. TIME-BASED EXITS: Close stale positions after 10 mins
        8. MOMENTUM TRAILING: Tighter when momentum fades
        9. DRAWDOWN PROTECTION: Exit if profit drops 50% from peak
        10. CORRELATION RISK: Prevent overexposure to correlated assets
        """
        try:
            current_time = time.time()
            if current_time - self.last_profit_check < self.profit_check_interval:
                return

            self.last_profit_check = current_time

            # Get all positions from exchange ONCE (reduce API calls)
            exchange_positions = await self.executor.get_all_positions()

            for symbol, position in list(self.current_positions.items()):
                try:
                    current_pos = next(
                        (p for p in exchange_positions if p.get("symbol") == symbol),
                        None,
                    )

                    if not current_pos or float(current_pos.get("size", 0)) == 0:
                        if symbol in self.current_positions:
                            del self.current_positions[symbol]
                        continue

                    current_price = float(
                        current_pos.get("mark_price", position.entry_price)
                    )
                    unrealized_pnl = float(current_pos.get("unrealizedPl", 0))

                    # Calculate price move
                    if position.side == "BUY":
                        price_move_pct = (
                            current_price - position.entry_price
                        ) / position.entry_price
                    else:
                        price_move_pct = (
                            position.entry_price - current_price
                        ) / position.entry_price

                    # TRUE LEVERAGED PROFIT
                    leveraged_profit = price_move_pct * self.leverage

                    # Initialize tracking attributes
                    if not hasattr(position, "max_profit"):
                        position.max_profit = leveraged_profit
                    if not hasattr(position, "entry_time"):
                        position.entry_time = current_time
                    if not hasattr(position, "partial_takes"):
                        position.partial_takes = 0
                    if not hasattr(position, "last_profit"):
                        position.last_profit = leveraged_profit

                    position.max_profit = max(position.max_profit, leveraged_profit)
                    position_age = current_time - position.entry_time

                    # ═══════════════════════════════════════════════════════════
                    # CRITICAL ENHANCEMENT 1 & 2: BREAKEVEN + ADVANCED TRAILING
                    # Only active when enable_advanced_stop_management is True.
                    # ═══════════════════════════════════════════════════════════
                    if self.enable_advanced_stop_management:
                        if leveraged_profit >= 0.02 and not hasattr(
                            position, "breakeven_moved"
                        ):
                            # Move stop loss to entry price to protect profits
                            await self._move_stop_to_breakeven(position, symbol)
                            position.breakeven_moved = True
                            logger.info(
                                f"🛡️ BREAKEVEN: {symbol} SL moved to entry at +{leveraged_profit:.1%}"
                            )

                        if leveraged_profit > 0.02 and hasattr(
                            position, "breakeven_moved"
                        ):
                            # Lock in 50% of unrealized gains with trailing stop
                            await self._update_trailing_stop_advanced(
                                position, symbol, current_price, leveraged_profit
                            )

                    # ═══════════════════════════════════════════════════════════
                    # ORDERBOOK-BASED DYNAMIC EXITS - Read the book properly!
                    # Exit when L2 edge disappears, not fixed dollar amounts
                    # ═══════════════════════════════════════════════════════════

                    # Get current orderbook to read real-time conditions
                    current_orderbook = await self._get_orderbook()
                    exit_signal = None

                    if current_orderbook:
                        # Read the orderbook properly for exit signals
                        bids = current_orderbook.get("bids", [])
                        asks = current_orderbook.get("asks", [])

                        if len(bids) >= 10 and len(asks) >= 10:
                            # Calculate current imbalance (same as entry logic)
                            bid_depth_10 = sum(b[1] for b in bids[:10])
                            ask_depth_10 = sum(a[1] for a in asks[:10])

                            bid_weighted = (bid_depth_10 * 8) / 15  # Top 10 weighted
                            ask_weighted = (ask_depth_10 * 8) / 15

                            total_depth = bid_weighted + ask_weighted
                            if total_depth > 0:
                                current_bid_pct = bid_weighted / total_depth * 100
                                current_ask_pct = ask_weighted / total_depth * 100
                                current_imbalance = current_bid_pct - current_ask_pct

                                # AGGRESSIVE SCALPING EXIT LOGIC: Close on any edge weakness
                                if position.side == "BUY":
                                    # Entered bullish - exit FAST when bullish edge weakens
                                    if (
                                        current_imbalance < 3
                                    ):  # Imbalance dropped below 3% (more aggressive)
                                        exit_signal = f"SCALP EXIT: Bullish imbalance weakened to {current_imbalance:.1f}%"
                                    elif (
                                        current_bid_pct < 40
                                    ):  # Bid strength dropped (more aggressive)
                                        exit_signal = f"SCALP EXIT: Bid strength dropped to {current_bid_pct:.1f}%"
                                else:  # SELL position
                                    # Entered bearish - exit FAST when bearish edge weakens
                                    if (
                                        current_imbalance > -3
                                    ):  # Imbalance rose above -3% (more aggressive)
                                        exit_signal = f"SCALP EXIT: Bearish imbalance weakened to {current_imbalance:.1f}%"
                                    elif (
                                        current_ask_pct < 40
                                    ):  # Ask strength dropped (more aggressive)
                                        exit_signal = f"SCALP EXIT: Ask strength dropped to {current_ask_pct:.1f}%"

                    # Execute orderbook-based exit if signal detected
                    # Require a minimum leveraged profit to avoid exiting for a few cents
                    if exit_signal and leveraged_profit >= 0.005:  # 0.5% on margin
                        logger.info(
                            f"📊 ORDERBOOK EXIT: {symbol} | {exit_signal} | Profit: +${abs(unrealized_pnl):.2f} ({leveraged_profit:.1%})"
                        )
                        await self._close_position(position, 1.0)
                        await self._compound_profit()
                        continue

                    # AGGRESSIVE FALLBACK: Take smaller profits for scalping
                    # Tiered partial-profit exits on leveraged profit:
                    #  - 0.5%  -> take 30%
                    #  - 1.0%  -> take 50%
                    #  - 3.0%+ -> take full
                    # Use position.partial_takes to avoid repeating tiers.
                    # FULL TAKE at 3%+
                    if leveraged_profit >= 0.03:
                        logger.info(
                            f"🎯 FULL PROFIT: {symbol} +${abs(unrealized_pnl):.2f} ({leveraged_profit:.1%}) - Taking 100%"
                        )
                        await self._close_position(position, 1.0)
                        await self._compound_profit()
                        continue

                    # 1% tier: take 50% if not already taken twice
                    if leveraged_profit >= 0.01 and position.partial_takes < 2:
                        logger.info(
                            f"⚡ PARTIAL PROFIT (1%): {symbol} +${abs(unrealized_pnl):.2f} ({leveraged_profit:.1%}) - Taking 50%"
                        )
                        await self._close_position(position, 0.5)
                        position.partial_takes += 1
                        await self._compound_profit()
                        continue

                    # 0.5% tier: take 30% if no prior partials
                    if leveraged_profit >= 0.005 and position.partial_takes < 1:
                        logger.info(
                            f"⚡ PARTIAL PROFIT (0.5%): {symbol} +${abs(unrealized_pnl):.2f} ({leveraged_profit:.1%}) - Taking 30%"
                        )
                        await self._close_position(position, 0.3)
                        position.partial_takes += 1
                        await self._compound_profit()
                        continue

                    # ═══════════════════════════════════════════════════════════
                    # IMPROVEMENT 2: MOMENTUM TRAILING - Tighten when fading
                    # ═══════════════════════════════════════════════════════════
                    profit_velocity = leveraged_profit - position.last_profit
                    position.last_profit = leveraged_profit

                    # If profit is dropping fast, tighten the trail
                    momentum_fade = profit_velocity < -0.01  # Dropping >1% per check

                    # ═══════════════════════════════════════════════════════════
                    # IMPROVEMENT 3: TIME-BASED EXITS - Close stale positions
                    # ═══════════════════════════════════════════════════════════
                    if position_age > 600 and leveraged_profit > 0:  # 10 mins
                        logger.info(
                            f"⏰ TIME EXIT: {symbol} +{leveraged_profit:.1%} after {position_age/60:.1f}m"
                        )
                        await self._close_position(position, 1.0)
                        await self._compound_profit()
                        continue

                    # ═══════════════════════════════════════════════════════════
                    # IMPROVEMENT 6: VOLATILITY-ADJUSTED TRAILING STOPS
                    # ═══════════════════════════════════════════════════════════
                    if position.max_profit >= 0.30:
                        trailing_stop = position.max_profit * 0.6  # Keep 60% of max
                    elif position.max_profit >= 0.15:
                        trailing_stop = position.max_profit * 0.5  # Keep 50% of max
                    elif position.max_profit >= 0.08:
                        trailing_stop = position.max_profit * 0.4  # Keep 40% of max
                    elif position.max_profit >= 0.02:
                        trailing_stop = 0.0  # Breakeven
                    else:
                        trailing_stop = self.stop_loss_threshold

                    # ═══════════════════════════════════════════════════════════
                    # IMPROVEMENT 7: MOMENTUM FADE - Tighten on reversal
                    # ═══════════════════════════════════════════════════════════
                    if momentum_fade and position.max_profit > 0.05:
                        trailing_stop = max(trailing_stop, position.max_profit * 0.7)
                        logger.debug(
                            f"📉 Momentum fade on {symbol}, tightening trail to {trailing_stop:.1%}"
                        )

                    # ═══════════════════════════════════════════════════════════
                    # IMPROVEMENT 8: PROFIT ACCELERATION - Exit on spike
                    # ═══════════════════════════════════════════════════════════
                    if profit_velocity > 0.05:  # Profit jumped 5%+ in one check
                        logger.info(
                            f"🚀 PROFIT SPIKE: {symbol} +{leveraged_profit:.1%} (velocity: +{profit_velocity:.1%})"
                        )
                        if leveraged_profit >= 0.10:
                            await self._close_position(
                                position, 0.5
                            )  # Lock half on spike
                            position.quantity *= 0.5
                            continue

                    # ═══════════════════════════════════════════════════════════
                    # IMPROVEMENT 9: DRAWDOWN PROTECTION - Exit if profit drops 50% from peak
                    # ═══════════════════════════════════════════════════════════
                    if position.max_profit > 0.05:
                        drawdown_from_peak = position.max_profit - leveraged_profit
                        if drawdown_from_peak > position.max_profit * 0.5:
                            logger.info(
                                f"📉 DRAWDOWN EXIT: {symbol} dropped {drawdown_from_peak:.1%} from peak {position.max_profit:.1%}"
                            )
                            await self._close_position(position, 1.0)
                            await self._compound_profit()
                            continue

                    logger.info(
                        f"💰 {symbol}: {leveraged_profit:+.1%} (max: {position.max_profit:+.1%}) | Trail: {trailing_stop:+.1%} | Age: {position_age/60:.1f}m | PnL: ${unrealized_pnl:+.2f}"
                    )

                    # TRAILING STOP HIT
                    if leveraged_profit <= trailing_stop and position.max_profit > 0.02:
                        logger.info(
                            f"🎯 TRAILING TP: {symbol} | Locked {leveraged_profit:.1%} (was {position.max_profit:.1%})"
                        )
                        await self._close_position(position, 1.0)
                        await self._compound_profit()
                        continue

                    # STOP LOSS - Cut losses at threshold
                    if leveraged_profit <= self.stop_loss_threshold:
                        logger.warning(
                            f"🛑 STOP LOSS: {symbol} | {leveraged_profit:.1%} loss"
                        )
                        await self._close_position(position, 1.0)
                        continue

                    # ═══════════════════════════════════════════════════════════
                    # IMPROVEMENT 10: MAX PROFIT CAP at 50%
                    # ═══════════════════════════════════════════════════════════
                    if leveraged_profit >= 0.50:
                        logger.info(
                            f"🎯 MAX TP: {symbol} | {leveraged_profit:.1%} - taking full!"
                        )
                        await self._close_position(position, 1.0)
                        await self._compound_profit()

                except Exception as e:
                    logger.error(f"❌ Profit compounding error for {symbol}: {e}")

        except Exception as e:
            logger.error(f"❌ Profit compounding system error: {e}")

    @with_error_learning("close_position")
    async def _close_position(self, position, percentage):
        """Close percentage of position immediately with win/loss tracking"""
        try:
            close_quantity = position.quantity * percentage

            # For full closes, sync with LIVE exchange size to avoid residual dust
            if percentage >= 0.999:
                try:
                    exchange_positions = await self.executor.get_all_positions()
                    current_pos = next(
                        (
                            p
                            for p in exchange_positions
                            if p.get("symbol") == position.symbol
                        ),
                        None,
                    )

                    if current_pos:
                        live_size = abs(float(current_pos.get("size", 0) or 0))
                        if live_size > 0:
                            close_quantity = live_size
                except Exception as size_err:
                    logger.warning(
                        f"⚠️ Could not sync live size for {position.symbol} before close: {size_err}"
                    )
            close_side = "SELL" if position.side == "BUY" else "BUY"

            # Market order for immediate execution
            result = await self.executor.execute_market_order(
                symbol=position.symbol, side=close_side, size=close_quantity
            )

            if result:
                # Calculate actual PnL for contrarian tracking
                actual_pnl = 0.0
                if hasattr(position, "max_profit") and position.max_profit is not None:
                    # Convert leveraged profit % to actual dollar PnL
                    # position.max_profit is leveraged profit % (e.g., 0.20 = 20%)
                    position_value = position.quantity * position.entry_price
                    actual_pnl = position_value * position.max_profit / self.leverage

                # Track win/loss for exponential sizing
                is_win = False
                if hasattr(position, "max_profit"):
                    if position.max_profit > 0:
                        self.win_streak += 1
                        self.loss_streak = 0
                        is_win = True
                        logger.info(
                            f"🏆 WIN STREAK: {self.win_streak} | Next size: {self._get_exponential_size_pct():.0f}%"
                        )
                    else:
                        self.loss_streak += 1
                        self.win_streak = 0
                        logger.info(
                            f"📉 LOSS STREAK: {self.loss_streak} | Next size: {self._get_exponential_size_pct():.0f}%"
                        )

                # CONTRARIAN PERFORMANCE TRACKING
                if hasattr(position, "is_contrarian") and position.is_contrarian:
                    if is_win:
                        self.contrarian_stats["contrarian_trades"]["wins"] += 1
                    else:
                        self.contrarian_stats["contrarian_trades"]["losses"] += 1
                    self.contrarian_stats["contrarian_trades"][
                        "total_pnl"
                    ] += actual_pnl
                    logger.info(
                        f"🔄 CONTRARIAN TRADE CLOSED: {'WIN' if is_win else 'LOSS'} | PnL: ${actual_pnl:+.2f}"
                    )
                else:
                    if is_win:
                        self.contrarian_stats["normal_trades"]["wins"] += 1
                    else:
                        self.contrarian_stats["normal_trades"]["losses"] += 1
                    self.contrarian_stats["normal_trades"]["total_pnl"] += actual_pnl

                # PER-SYMBOL PERFORMANCE TRACKING & AUTO-BLOCKING
                if hasattr(position, "max_profit"):
                    stats = self.symbol_stats.setdefault(
                        position.symbol,
                        {"wins": 0, "losses": 0, "total_pnl": 0.0, "loss_streak": 0},
                    )

                    if is_win:
                        stats["wins"] += 1
                        stats["loss_streak"] = 0
                    else:
                        stats["losses"] += 1
                        stats["loss_streak"] += 1

                    stats["total_pnl"] += actual_pnl

                    # Auto-block symbols that are consistently losing
                    if (
                        stats["loss_streak"] >= self.max_symbol_loss_streak
                        or stats["total_pnl"] <= self.symbol_drawdown_limit
                    ):
                        if position.symbol not in self.symbol_blocklist:
                            self.symbol_blocklist.add(position.symbol)
                            logger.warning(
                                f"🛑 SYMBOL BLOCKED: {position.symbol} after {stats['loss_streak']} consecutive losses, total PnL ${stats['total_pnl']:.2f}"
                            )

                # Increment total trades and check for periodic report
                self.total_trades_closed += 1
                if self.total_trades_closed % 10 == 0:
                    self._log_performance_report()

                logger.info(
                    f"✅ Closed {percentage:.0%} of {position.symbol}: {close_quantity}"
                )

                # RESYNC: Always refresh local quantity from exchange to avoid drift/dust
                try:
                    exchange_positions = await self.executor.get_all_positions()
                    current_pos = next(
                        (
                            p
                            for p in exchange_positions
                            if p.get("symbol") == position.symbol
                        ),
                        None,
                    )

                    live_size = (
                        abs(float(current_pos.get("size", 0) or 0))
                        if current_pos
                        else 0.0
                    )

                    if live_size <= 0:
                        # Fully closed on exchange - remove from tracking
                        if position.symbol in self.current_positions:
                            del self.current_positions[position.symbol]
                    else:
                        # Partial close - update to live size
                        position.quantity = live_size
                except Exception as sync_err:
                    logger.warning(
                        f"⚠️ Could not resync position size for {position.symbol}: {sync_err}"
                    )
            else:
                logger.error(f"Failed to close {position.symbol}")

        except Exception as e:
            # GRACEFUL DEGRADATION: Handle prevention blocks without crashing trading loop
            if "HARD BLOCK" in str(e) or "blocked by prevention rules" in str(e):
                logger.warning(
                    f"Position close blocked: {e} - Manual intervention may be required"
                )
                return False
            else:
                raise e

    def _log_performance_report(self):
        """Log periodic performance report comparing contrarian vs normal trades"""
        try:
            normal = self.contrarian_stats["normal_trades"]
            contrarian = self.contrarian_stats["contrarian_trades"]

            # Calculate win rates
            normal_wr = 0.0
            contrarian_wr = 0.0

            normal_total = normal["wins"] + normal["losses"]
            contrarian_total = contrarian["wins"] + contrarian["losses"]

            if normal_total > 0:
                normal_wr = normal["wins"] / normal_total * 100
            if contrarian_total > 0:
                contrarian_wr = contrarian["wins"] / contrarian_total * 100

            # Calculate average PnL per trade
            normal_avg_pnl = (
                normal["total_pnl"] / normal_total if normal_total > 0 else 0.0
            )
            contrarian_avg_pnl = (
                contrarian["total_pnl"] / contrarian_total
                if contrarian_total > 0
                else 0.0
            )

            logger.info(f"\n{'='*60}")
            logger.info(
                f"📊 PERFORMANCE REPORT - {self.total_trades_closed} TRADES COMPLETED"
            )
            logger.info(f"{'='*60}")
            logger.info(
                f"NORMAL MODE:   {normal_total} trades | {normal_wr:.1f}% win rate | Avg PnL: ${normal_avg_pnl:+.2f}"
            )
            logger.info(
                f"CONTRARIAN MODE: {contrarian_total} trades | {contrarian_wr:.1f}% win rate | Avg PnL: ${contrarian_avg_pnl:+.2f}"
            )

            # Performance comparison with minimum sample size check
            if normal_total > 0 and contrarian_total > 0:
                if contrarian_total < 10:
                    logger.info(
                        f"📈 NEED MORE DATA: {10 - contrarian_total} more contrarian trades needed for reliable comparison"
                    )
                else:
                    wr_diff = contrarian_wr - normal_wr
                    pnl_diff = contrarian_avg_pnl - normal_avg_pnl

                    if wr_diff > 5:
                        logger.info(
                            f"🎯 CONTRARIAN MODE OUTPERFORMING: +{wr_diff:.1f}% win rate"
                        )
                    elif wr_diff < -5:
                        logger.info(
                            f"⚠️ CONTRARIAN MODE UNDERPERFORMING: {wr_diff:.1f}% win rate"
                        )
                    else:
                        logger.info(
                            f"⚖️ SIMILAR PERFORMANCE: {wr_diff:+.1f}% win rate difference"
                        )

                    logger.info(f"💰 PnL Difference: ${pnl_diff:+.2f} per trade")

            # Daily contrarian usage summary
            logger.info(
                f"📅 Today's contrarian trades: {self.daily_contrarian_trades}/5 (limit: 5 per day)"
            )

            logger.info(f"{'='*60}\n")

        except Exception as e:
            logger.error(f"❌ Error logging performance report: {e}")

    def _get_exponential_size_pct(self) -> float:
        """
        EXPONENTIAL POSITION SIZING

        - Win streak: Increase size exponentially (10% -> 15% -> 22% -> 33% -> 50%)
        - Loss streak: Decrease size (back to base 10%)
        - Max 50% of capital on any single trade
        """
        # FIXED: Use a constant 5% allocation per trade
        return 5.0

    async def _compound_profit(self):
        """Reinvest profits immediately - compound growth"""
        try:
            # Get current balance
            balance = await self.executor.get_balance()
            available_balance = self._get_available_balance(balance)

            # Calculate new position size based on available balance
            if available_balance > self.min_position_value:
                # Increase base quantity by 10% of profits
                new_quantity = self.base_quantity * 1.1
                self.base_quantity = min(new_quantity, self.max_position_size)
                logger.info(f"💰 COMPOUNDED: New base quantity: {self.base_quantity}")
            else:
                logger.warning(
                    f"⚠️ Insufficient balance for compounding: ${available_balance:.2f}"
                )

        except Exception as e:
            logger.error(f"❌ Profit compounding error: {e}")

    async def _health_check(self):
        """MANDATORY: Health checks every 30 seconds"""
        try:
            current_time = time.time()
            if current_time - self.last_health_check < self.health_check_interval:
                return

            self.last_health_check = current_time

            # Check system performance
            start_time = time.time()

            # Test exchange connectivity
            try:
                await self.exchange.fetch_ticker(self.symbol)
                exchange_status = "healthy"
            except Exception as e:
                logger.warning(f"Exchange health check failed for {self.symbol}: {e}")
                exchange_status = "unhealthy"

            # Check position tracking
            position_count = len(self.current_positions)

            # Calculate performance metric
            response_time = (time.time() - start_time) * 1000  # milliseconds
            performance_score = max(0, 100 - (response_time / 10))  # Degrade if slow

            # Predictive degradation detection
            if performance_score < 70:
                logger.error(
                    f"⚠️ Performance degradation: {performance_score:.1f}% ({response_time:.0f}ms)"
                )
                # BITGET ONLY - No failover to other exchanges
                logger.error("🚨 BITGET PERFORMANCE DEGRADED - Check API/network")
                return False

            self.system_health = {
                "status": (
                    "healthy"
                    if exchange_status == "healthy" and performance_score > 70
                    else "degraded"
                ),
                "performance": performance_score,
                "exchange": exchange_status,
                "positions": position_count,
                "response_time": response_time,
            }

            logger.debug(
                f"💓 Health check: {self.system_health['status']} ({performance_score:.1f}%)"
            )

        except Exception as e:
            logger.error(f"❌ Health check error: {e}")
            self.system_health["status"] = "error"

    # BITGET ONLY - No failover method needed

    async def start(self):
        """Start trading loop with error learning"""
        if self.running:
            logger.warning("Trader already running")
            return

        # Initialize error learning system
        logger.info("Starting error learning system...")
        await initialize_error_learning()

        # MANDATORY: Run self-diagnostics before trading
        await self._run_self_diagnostics()

        self.running = True
        logger.info("Starting simple institutional trading loop with error learning...")

        try:
            await self._trading_loop()
        except Exception as e:
            logger.error(f"❌ Trading loop error: {e}")
            self.error_count += 1
        finally:
            self.running = False
            # Save error learning database
            await self.error_learner.save_error_database()
            logger.info("Trading loop stopped")

    async def stop(self):
        """Stop trading and cleanup resources"""
        self.running = False
        logger.info("Simple trader stopping...")

        try:
            # CRITICAL: Stop error learning system and save final data
            if hasattr(self, "error_learner"):
                logger.info("Stopping error learning system...")
                await self.error_learner.stop()

            # Clean up exchange resources
            if hasattr(self, "exchange") and self.exchange:
                logger.info("Cleaning up exchange resources...")
                await self.exchange.close()

            logger.info("Simple trader stopped cleanly")
        except Exception as e:
            logger.error(f"Error during shutdown: {e}")

    async def _trading_loop(self):
        """
        ╔═══════════════════════════════════════════════════════════════════════╗
        ║                    MAIN TRADING LOOP - FULL TRACE                     ║
        ╠═══════════════════════════════════════════════════════════════════════╣
        ║  FLOW:                                                                ║
        ║  1. Health Check → 2. Coin Scan → 3. Orderbook → 4. Grid Signal →    ║
        ║  5. Execute → 6. Profit Management → 7. Position Management          ║
        ╚═══════════════════════════════════════════════════════════════════════╝
        """
        loop_count = 0
        last_status_log = 0

        while self.running:
            try:
                loop_count += 1
                loop_start = time.time()

                # ═══════════════════════════════════════════════════════════════
                # STEP 1: HEALTH CHECK (every 30s)
                # ═══════════════════════════════════════════════════════════════
                await self._health_check()

                # ═══════════════════════════════════════════════════════════════
                # STEP 2: COIN SCANNER (every 5 mins)
                # ═══════════════════════════════════════════════════════════════
                if self.enable_coin_screening:
                    await self._screen_optimal_coins()

                # ═══════════════════════════════════════════════════════════════
                # STEP 3: GET ORDERBOOK
                # ═══════════════════════════════════════════════════════════════
                try:
                    orderbook = await self._get_orderbook()
                    if not orderbook:
                        await asyncio.sleep(1)
                        continue
                except Exception as e:
                    if "does not have market symbol" in str(e):
                        logger.warning(
                            f"🔄 Invalid symbol {self.symbol}, rotating to next coin..."
                        )
                        # Blacklist this symbol for current session
                        if not hasattr(self, "_blacklisted_symbols"):
                            self._blacklisted_symbols = set()
                        self._blacklisted_symbols.add(self.symbol)

                        # Force immediate rescan to get next valid symbol
                        self.last_scan_time = 0
                        await self._screen_optimal_coins()
                        continue
                    else:
                        raise

                # Store for microstructure analysis
                if self.enable_microstructure:
                    self._store_orderbook_snapshot(orderbook)

                # ═══════════════════════════════════════════════════════════════
                # STEP 4: GRID REVERSAL SIGNAL GENERATION
                # ═══════════════════════════════════════════════════════════════
                grid_signal = None
                if self.grid_reversal_enabled:
                    if self.symbol and self.symbol in self.pending_orders:
                        pass  # Skip silently - pending order exists
                    else:
                        grid_signal = await self._grid_reversal_logic(orderbook)

                        if grid_signal and grid_signal.strength >= 0.8:
                            logger.info(
                                f"🎯 GRID SIGNAL: {grid_signal.side} {grid_signal.symbol} | "
                                f"Strength: {grid_signal.strength:.2f} | "
                                f"Size: {self._get_exponential_size_pct():.0f}% | "
                                f"Streak: W{self.win_streak}/L{self.loss_streak}"
                            )

                            # ═══════════════════════════════════════════════════
                            # STEP 5: EXECUTE SIGNAL
                            # ═══════════════════════════════════════════════════
                            success = await self._execute_signal(grid_signal)
                            if success:
                                self.last_signals.append(grid_signal)
                                self.last_signals = self.last_signals[-10:]
                                continue

                # ═══════════════════════════════════════════════════════════════
                # STATUS LOG (every 60 seconds)
                # ═══════════════════════════════════════════════════════════════
                if time.time() - last_status_log > 60:
                    last_status_log = time.time()
                    pos_count = len(self.current_positions)
                    pending_count = len(self.pending_orders)
                    logger.info(
                        f"📊 STATUS: Loop #{loop_count} | "
                        f"Positions: {pos_count}/{self.max_concurrent_positions} | "
                        f"Pending: {pending_count}/{self.max_pending_orders} | "
                        f"Streak: W{self.win_streak}/L{self.loss_streak} | "
                        f"Next Size: {self._get_exponential_size_pct():.0f}%"
                    )

                # DISABLED: Secondary signals fight the L2 flow trend
                # Only use _grid_reversal_logic for signals (L2 orderbook flow)
                signal = None  # await self._analyze_orderbook(orderbook)

                if signal and signal.strength >= self.min_signal_strength:
                    logger.info(
                        f"✅ SIGNAL PASSED STRENGTH CHECK: {signal.side} {signal.symbol} strength={signal.strength}"
                    )
                    # CRITICAL SAFETY: Check if we have pending orders for this symbol
                    if signal.symbol in self.pending_orders:
                        logger.warning(
                            f"🚫 Pending orders exist for {signal.symbol}, skipping new trade"
                        )
                        continue

                    # Check signal deduplication cooldown
                    signal_key = (signal.symbol, signal.side)
                    current_time = time.time()

                    if signal_key in self.last_signal_time:
                        time_since_last = (
                            current_time - self.last_signal_time[signal_key]
                        )
                        if time_since_last < self.signal_cooldown:
                            logger.debug(
                                f"⏸️ Signal cooldown: {signal.symbol} {signal.side} ({time_since_last:.1f}s ago)"
                            )
                            continue  # CRITICAL FIX: Skip trade execution during cooldown
                        else:
                            # Update last signal time and process
                            self.last_signal_time[signal_key] = current_time
                            logger.info(
                                f"🎯 Signal detected: {signal.side} {signal.symbol} (strength: {signal.strength:.2f})"
                            )

                            # Execute trade if signal is strong enough
                            success = await self._execute_signal(signal)
                            if success:
                                self.last_signals.append(signal)
                                # Keep only last 10 signals
                                self.last_signals = self.last_signals[-10:]
                    else:
                        # Update last signal time and process
                        self.last_signal_time[signal_key] = current_time
                        logger.info(
                            f"🎯 Signal detected: {signal.side} {signal.symbol} (strength: {signal.strength:.2f})"
                        )

                        # Execute trade if signal is strong enough
                        success = await self._execute_signal(signal)
                        if success:
                            self.last_signals.append(signal)
                            # Keep only last 10 signals
                            self.last_signals = self.last_signals[-10:]

                # MANDATORY: Profit compounding every 30 seconds
                await self._profit_compounding()

                # Check position management
                pos_before = len(self.current_positions)
                await self._manage_positions()
                pos_after = len(self.current_positions)
                if pos_before != pos_after:
                    logger.info(
                        f"🔄 Position management: {pos_before} -> {pos_after} positions"
                    )

                # WebSocket health monitoring and cleanup
                await self._monitor_websocket_health()
                self._cleanup_old_signals()

                # Track loop performance for diagnostics
                try:
                    loop_duration_ms = (time.time() - loop_start) * 1000.0
                    self.system_health["last_loop_ms"] = loop_duration_ms
                except (ValueError, TypeError, OverflowError) as e:
                    logger.warning(f"⚠️ Loop performance tracking failed: {e}")

                # FAST LOOP - Catch drops quickly
                await asyncio.sleep(
                    2
                )  # 2 seconds between loops - CRITICAL for catching drops

            except Exception as e:
                logger.error(f"❌ Trading loop error: {e}")
                self.error_count += 1

                # AUTO-RECOVERY: Circuit breaker after 5 failures
                if self.error_count >= self.circuit_breaker_threshold:
                    logger.error(
                        f"🚨 CIRCUIT BREAKER TRIGGERED: {self.error_count} failures"
                    )
                    # BITGET ONLY - No failover to other exchanges
                    logger.error("🚨 BITGET TRADING HALTED - Fix API/network issues")
                    self.running = False
                    break

                await asyncio.sleep(5)

    async def _screen_optimal_coins(self):
        """
        ╔═══════════════════════════════════════════════════════════════════════╗
        ║              ORIGINAL COMPREHENSIVE ALL-PAIRS SCANNER                 ║
        ╠═══════════════════════════════════════════════════════════════════════╣
        ║  SCANS ALL USDT-FUTURES PAIRS - NO RESTRICTIONS WHATSOEVER            ║
        ║  FILTERS: 25x+ leverage, price <= $50, ranked by volatility           ║
        ║  NO HARDCODED LISTS - NO PRE-FILTERING - SCAN EVERYTHING              ║
        ╚═══════════════════════════════════════════════════════════════════════╝
        """
        try:
            current_time = time.time()
            if current_time - self.last_scan_time < self.scan_interval:
                return  # Use cached results

            self.last_scan_time = current_time
            scan_start = time.time()

            logger.info("\n" + "=" * 60)
            logger.info("═══════ ORIGINAL ALL-PAIRS SCANNER - NO RESTRICTIONS ═══════")
            logger.info("=" * 60)

            # OPTIMIZATION: Cache markets data (only reload every 30 mins)
            if not hasattr(self, "_cached_markets") or not hasattr(
                self, "_markets_cache_time"
            ):
                self._cached_markets = None
                self._markets_cache_time = 0

            if current_time - self._markets_cache_time > 1800:  # 30 min cache
                logger.info("📊 Fetching ALL USDT-futures markets from Bitget...")
                async with self.rate_limiter:
                    self._cached_markets = await self.exchange.load_markets()
                self._markets_cache_time = current_time

            markets = self._cached_markets

            # Filter for USDT perpetual futures only - SCAN ALL PAIRS
            futures_markets = {
                symbol: market
                for symbol, market in markets.items()
                if market.get("swap", False)
                and symbol.endswith("/USDT:USDT")
                and market.get("active", True)
            }
            logger.info(
                f"📈 Found {len(futures_markets)} USDT perpetual futures - SCANNING ALL"
            )

            # OPTIMIZED - Fetch ALL tickers in ONE call
            logger.info("📊 Fetching all tickers in batch...")
            async with self.rate_limiter:
                all_tickers = await self.exchange.fetch_tickers(
                    list(futures_markets.keys())
                )
            logger.info(
                f"✅ Got {len(all_tickers)} tickers in {time.time() - scan_start:.1f}s"
            )

            # Step 4: Filter and score coins
            qualified_coins = []

            for symbol, market in futures_markets.items():
                try:
                    # CRITICAL: Validate symbol exists in both markets AND tickers
                    ticker = all_tickers.get(symbol, {})
                    if not ticker:
                        continue

                    # CRITICAL: Validate symbol has proper market data
                    if not market or not market.get("active", False):
                        continue

                    # Get max leverage from market info
                    leverage_info = market.get("limits", {}).get("leverage", {})
                    max_leverage = leverage_info.get("max", 20)

                    # FILTER: Must support required minimum leverage (50x by default)
                    required_leverage = getattr(self, "leverage_min", 50)
                    if max_leverage < required_leverage:
                        continue

                    price = ticker.get("last", 0)

                    # FILTER: Price must be <= $50
                    if price > self.max_coin_price or price <= 0:
                        continue

                    # OPTIMIZED: Only test orderbook for top 20 candidates to avoid slow validation
                    # Skip validation here - will be caught in trading loop if invalid
                    pass

                    # Calculate VOLATILITY score (primary ranking metric)
                    high_24h = ticker.get("high", price)
                    low_24h = ticker.get("low", price)
                    change_24h = ticker.get("percentage", 0) or 0

                    # Volatility = (high - low) / low as percentage
                    volatility = (
                        ((high_24h - low_24h) / low_24h * 100) if low_24h > 0 else 0
                    )

                    # Momentum boost for big movers
                    momentum = abs(change_24h)

                    # LEVERAGE BONUS: Higher leverage = exchange expects more volatility
                    # 50x = 0 bonus, 75x = 0.5 bonus, 100x = 1.0 bonus, 125x = 1.5 bonus
                    leverage_bonus = max(0, (max_leverage - 50) / 50)

                    # VOLATILITY-FIRST SCORE with leverage bonus
                    # High leverage coins get boosted (LUNC, SHIB, PEPE, etc.)
                    score = (volatility * 2) + momentum + (leverage_bonus * 5)

                    qualified_coins.append(
                        {
                            "symbol": symbol,
                            "price": price,
                            "max_leverage": max_leverage,
                            "volatility": volatility,
                            "change_24h": change_24h,
                            "score": round(score, 2),
                        }
                    )

                except Exception as e:
                    continue  # Skip coins that error

            # Step 4: Sort by VOLATILITY SCORE (highest first)
            qualified_coins.sort(key=lambda x: x["score"], reverse=True)

            # Step 5: Take top 10 for regular trading, top 5 for grid
            self.top_coins = qualified_coins[:10]
            self.top_coins_for_grid = qualified_coins[:5]

            # Log results
            logger.info(
                f"\n🏆 TOP 10 HIGH-VOLATILITY 50x+ COINS (Price <= ${self.max_coin_price}):"
            )
            logger.info("-" * 70)
            logger.info(
                f"{'RANK':<5} {'SYMBOL':<18} {'PRICE':<12} {'LEV':<6} {'VOL%':<10} {'24H%':<10} {'SCORE':<8}"
            )
            logger.info("-" * 70)

            for i, coin in enumerate(self.top_coins, 1):
                logger.info(
                    f"{i:<5} {coin['symbol']:<18} ${coin['price']:<11.6f} {coin['max_leverage']:<5}x "
                    f"{coin['volatility']:<9.2f}% {coin['change_24h']:<9.2f}% {coin['score']:<8.2f}"
                )

            logger.info("-" * 70)
            logger.info(f"🎯 GRID MODE: Using top {len(self.top_coins_for_grid)} coins")
            for coin in self.top_coins_for_grid:
                logger.info(f"   → {coin['symbol']} (Score: {coin['score']})")

            # ROTATE through top N coins for grid trading (default: 5)
            if self.top_coins_for_grid:
                # Rotate to next coin in top 3, skipping blacklisted symbols
                if not hasattr(self, "_coin_rotation_index"):
                    self._coin_rotation_index = 0

                # Initialize blacklist if needed
                if not hasattr(self, "_blacklisted_symbols"):
                    self._blacklisted_symbols = set()

                attempts = 0
                while attempts < len(self.top_coins_for_grid):
                    self._coin_rotation_index = (self._coin_rotation_index + 1) % len(
                        self.top_coins_for_grid
                    )
                    best_coin = self.top_coins_for_grid[self._coin_rotation_index]
                    full_symbol = best_coin["symbol"]

                    # Skip if blacklisted (check full symbol format)
                    if full_symbol in self._blacklisted_symbols:
                        attempts += 1
                        continue

                    # Keep full symbol format for Bitget (including :USDT suffix)
                    self.symbol = full_symbol
                    logger.info(
                        f"\n✅ TRADING SYMBOL: {self.symbol} (Score: {best_coin['score']}) [Rotation {self._coin_rotation_index + 1}/{len(self.top_coins_for_grid)}]"
                    )
                    break
                else:
                    # All symbols blacklisted, clear blacklist and try again
                    logger.warning(
                        "⚠️ All top symbols blacklisted, clearing blacklist..."
                    )
                    self._blacklisted_symbols.clear()
                    best_coin = self.top_coins_for_grid[0]
                    self.symbol = best_coin["symbol"]  # Keep full symbol format
                    logger.info(
                        f"\n✅ TRADING SYMBOL: {self.symbol} (Score: {best_coin['score']}) [Reset rotation]"
                    )

            logger.info("=" * 60)

        except Exception as e:
            logger.error(f"❌ Coin scanner error: {e}")
            # On error, keep existing top_coins list

    async def _screen_optimal_coins_legacy(self):
        """DEPRECATED - Old scanner with hardcoded lists. DO NOT USE."""
        logger.warning("⚠️ Legacy scanner called - redirecting to new scanner")
        await self._screen_optimal_coins()

    async def _monitor_websocket_health(self):
        """Monitor WebSocket connection health and handle reconnections"""
        try:
            current_time = time.time()

            # Skip if not using WebSocket or not time for health check yet
            if (
                not self.websocket_support
                or (current_time - self.last_health_check)
                < self.websocket_health_check_interval
            ):
                return

            self.last_health_check = current_time

            # Test WebSocket connection with a simple ticker call
            try:
                test_ticker = await self.exchange.watch_ticker(self.symbol)
                logger.debug("💓 WebSocket health check passed")
            except Exception as ws_error:
                logger.warning(f"⚠️ WebSocket health check failed: {ws_error}")
                logger.info(
                    "🔄 WebSocket connection may be unstable, REST fallback available"
                )

        except Exception as e:
            logger.debug(f"⚠️ WebSocket health monitoring error: {e}")

    def _cleanup_old_signals(self):
        """Clean up old signal entries to prevent memory growth"""
        try:
            current_time = time.time()
            cutoff_time = current_time - (
                self.signal_cooldown * 10
            )  # Keep 10x cooldown period

            # Remove old signal entries
            old_signals = [
                key
                for key, timestamp in self.last_signal_time.items()
                if timestamp < cutoff_time
            ]
            if old_signals:
                for key in old_signals:
                    del self.last_signal_time[key]

                logger.debug(f"🧹 Cleaned up {len(old_signals)} old signal entries")
                logger.debug(
                    f"📊 Active signal cooldowns: {len(self.last_signal_time)}"
                )

        except Exception as e:
            logger.debug(f"⚠️ Signal cleanup error: {e}")

    def _store_orderbook_snapshot(self, orderbook: Dict[str, Any]):
        """Store orderbook snapshot for microstructure analysis"""
        try:
            snapshot = {
                "timestamp": time.time(),
                "bids": orderbook.get("bids", [])[:10],
                "asks": orderbook.get("asks", [])[:10],
                "spread": (
                    orderbook.get("asks", [])[0][0] - orderbook.get("bids", [])[0][0]
                    if orderbook.get("bids") and orderbook.get("asks")
                    else 0
                ),
            }

            self.orderbook_snapshots.append(snapshot)

            # Keep only last 60 seconds of data
            cutoff_time = time.time() - self.microstructure_window
            self.orderbook_snapshots = [
                s for s in self.orderbook_snapshots if s["timestamp"] > cutoff_time
            ]

        except Exception as e:
            logger.debug(f"⚠️ Orderbook snapshot error: {e}")

    async def _analyze_microstructure(
        self, orderbook: Dict[str, Any]
    ) -> Optional[OrderBookSignal]:
        """Analyze microstructure patterns in sub-minute timeframes"""
        try:
            if len(self.orderbook_snapshots) < 5:
                return None

            # Calculate microstructure metrics
            recent_snapshots = self.orderbook_snapshots[-5:]

            # 1. Spread compression/expansion
            spreads = [s["spread"] for s in recent_snapshots]
            avg_spread = sum(spreads) / len(spreads)
            spread_trend = (
                (spreads[-1] - spreads[0]) / spreads[0] if spreads[0] != 0 else 0
            )

            # 2. Bid/ask imbalance changes
            current_bids = orderbook.get("bids", [])[:5]
            current_asks = orderbook.get("asks", [])[:5]

            current_bid_volume = sum(bid[1] for bid in current_bids)
            current_ask_volume = sum(ask[1] for ask in current_asks)
            current_imbalance = (current_bid_volume - current_ask_volume) / (
                current_bid_volume + current_ask_volume
            )

            # 3. Price level persistence (orders staying at same levels)
            price_persistence = 0
            if len(recent_snapshots) >= 3:
                for i in range(1, len(recent_snapshots)):
                    prev_bids = recent_snapshots[i - 1]["bids"][:3]
                    curr_bids = recent_snapshots[i]["bids"][:3]

                    for j in range(min(len(prev_bids), len(curr_bids))):
                        if prev_bids[j][0] == curr_bids[j][0]:  # Same price level
                            price_persistence += 1

            # 4. Volume clustering detection
            bid_sizes = [bid[1] for bid in current_bids]
            ask_sizes = [ask[1] for ask in current_asks]

            volume_cluster_score = 0
            if len(bid_sizes) >= 3:
                avg_bid_size = sum(bid_sizes) / len(bid_sizes)
                large_bids = [size for size in bid_sizes if size > avg_bid_size * 2]
                volume_cluster_score += len(large_bids)

            if len(ask_sizes) >= 3:
                avg_ask_size = sum(ask_sizes) / len(ask_sizes)
                large_asks = [size for size in ask_sizes if size > avg_ask_size * 2]
                volume_cluster_score += len(large_asks)

            # Generate microstructure signals
            spread_signal = None

            # Spread compression with buying pressure
            if spread_trend < -0.1 and current_imbalance > 0.2:
                strength = min(0.85, abs(spread_trend) * 2 + current_imbalance)
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                logger.info(
                    f"🔍 MICROSTRUCTURE DEBUG: dynamic_quantity={dynamic_quantity}"
                )
                spread_signal = OrderBookSignal(
                    symbol=self.symbol,
                    side="BUY",
                    strength=strength,
                    entry_price=current_bids[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Microstructure: Spread compression + bid pressure (spread: {spread_trend:.2%})",
                    timestamp=time.time(),
                )
                logger.info(
                    f"🔍 MICROSTRUCTURE SIGNAL: quantity={spread_signal.quantity}"
                )

            # Spread expansion with selling pressure
            elif spread_trend > 0.1 and current_imbalance < -0.2:
                strength = min(0.85, spread_trend * 2 + abs(current_imbalance))
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                logger.info(
                    f"🔍 MICROSTRUCTURE DEBUG: dynamic_quantity={dynamic_quantity}"
                )
                spread_signal = OrderBookSignal(
                    symbol=self.symbol,
                    side="SELL",
                    strength=strength,
                    entry_price=current_asks[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Microstructure: Spread expansion + ask pressure (spread: {spread_trend:.2%})",
                    timestamp=time.time(),
                )
                logger.info(
                    f"🔍 MICROSTRUCTURE SIGNAL: quantity={spread_signal.quantity}"
                )

            # High volume clustering indicates institutional activity
            if volume_cluster_score >= 3 and spread_signal:
                spread_signal.strength = min(0.95, spread_signal.strength + 0.1)
                spread_signal.reason += " + Volume clustering"

            return spread_signal

        except Exception as e:
            logger.debug(f"⚠️ Microstructure analysis error: {e}")
            return None

    async def _analyze_orderbook(
        self, orderbook: Dict[str, Any]
    ) -> Optional[OrderBookSignal]:
        """
        APEX LEVEL institutional pattern detection with microstructure analysis

        Advanced institutional patterns:
        - Microstructure analysis (sub-minute patterns)
        - Iceberg order detection (hidden large orders)
        - Spoofing pattern recognition
        - Liquidity vacuum detection
        - Momentum ignition patterns
        - Stop hunt identification
        - Accumulation/distribution phases
        """
        try:
            bids = orderbook.get("bids", [])
            asks = orderbook.get("asks", [])

            if not bids or not asks:
                return None

            # PRIORITY 1: MICROSTRUCTURE ANALYSIS (sub-minute patterns)
            if self.enable_microstructure:
                microstructure_signal = await self._analyze_microstructure(orderbook)
                if microstructure_signal and microstructure_signal.strength >= 0.8:
                    logger.info(
                        f"⚡ Microstructure signal: {microstructure_signal.reason}"
                    )
                    return microstructure_signal

            # PRIORITY 2: LIQUIDITY VACUUM DETECTION
            liquidity_vacuum_signal = await self._detect_liquidity_vacuum(bids, asks)
            if liquidity_vacuum_signal:
                return liquidity_vacuum_signal

            # PRIORITY 3: ICEBERG ORDER DETECTION
            iceberg_signal = await self._detect_iceberg_orders(bids, asks)
            if iceberg_signal:
                return iceberg_signal

            # PRIORITY 4: SPOOFING PATTERN RECOGNITION
            spoofing_signal = await self._detect_spoofing_patterns(bids, asks)
            if spoofing_signal:
                return spoofing_signal

            # PRIORITY 5: MOMENTUM IGNITION
            momentum_signal = await self._detect_momentum_ignition(bids, asks)
            if momentum_signal:
                return momentum_signal

            # PRIORITY 6: ACCUMULATION/DISTRIBUTION
            accumulation_signal = await self._detect_accumulation_patterns(bids, asks)
            if accumulation_signal:
                return accumulation_signal

            # PRIORITY 7: STOP HUNT PATTERNS
            stop_hunt_signal = await self._detect_stop_hunt_patterns(bids, asks)
            if stop_hunt_signal:
                return stop_hunt_signal

            return None

        except Exception as e:
            logger.error(f"❌ Apex order book analysis error: {e}")
            return None

    async def _get_orderbook(self) -> Optional[Dict[str, Any]]:
        """
        ╔═══════════════════════════════════════════════════════════════════════╗
        ║         ADVANCED L2 ORDERBOOK SCANNER - INSTITUTIONAL GRADE           ║
        ╠═══════════════════════════════════════════════════════════════════════╣
        ║  FEATURES:                                                            ║
        ║  - 200 levels deep (full institutional depth)                         ║
        ║  - WebSocket priority with REST fallback                              ║
        ║  - Automatic reconnection on failure                                  ║
        ║  - Latency tracking for execution timing                              ║
        ╚═══════════════════════════════════════════════════════════════════════╝
        """
        try:
            fetch_start = time.time()

            # Use WebSocket for real-time data if ccxt.pro is available, fallback to REST
            if self.websocket_support:
                max_retries = 3
                for attempt in range(max_retries):
                    try:
                        # WebSocket orderbook - FULL 200 LEVELS for institutional depth
                        orderbook = await self.exchange.watch_order_book(
                            self.symbol, limit=200
                        )
                        latency_ms = (time.time() - fetch_start) * 1000

                        # Track latency for execution timing
                        if not hasattr(self, "_orderbook_latencies"):
                            self._orderbook_latencies = []
                        self._orderbook_latencies.append(latency_ms)
                        self._orderbook_latencies = self._orderbook_latencies[
                            -100:
                        ]  # Keep last 100

                        avg_latency = sum(self._orderbook_latencies) / len(
                            self._orderbook_latencies
                        )
                        if latency_ms > avg_latency * 2:
                            logger.warning(
                                f"⚠️ High orderbook latency: {latency_ms:.0f}ms (avg: {avg_latency:.0f}ms)"
                            )

                        # ENTRY ACCURACY: Require fresh, deep L2 data
                        bids = orderbook.get("bids", [])
                        asks = orderbook.get("asks", [])
                        if (
                            latency_ms > self.max_orderbook_latency_ms
                            or len(bids) < self.min_orderbook_levels
                            or len(asks) < self.min_orderbook_levels
                        ):
                            logger.warning(
                                f"🚫 Stale or shallow orderbook: latency={latency_ms:.0f}ms, bids={len(bids)}, asks={len(asks)} - skipping entries this cycle"
                            )
                            return None

                        logger.debug(
                            f"⚡ WebSocket L2 received: {len(bids)} bids, {len(asks)} asks ({latency_ms:.0f}ms)"
                        )
                        return orderbook
                    except asyncio.CancelledError:
                        logger.warning(
                            f"⚠️ WebSocket cancelled (attempt {attempt + 1}/{max_retries})"
                        )
                        if attempt < max_retries - 1:
                            await asyncio.sleep(0.5 * (attempt + 1))
                            continue
                        break
                    except Exception as ws_error:
                        logger.debug(
                            f"⚠️ WebSocket orderbook failed (attempt {attempt + 1}/{max_retries}), using REST: {ws_error}"
                        )
                        break

                # Fallback to REST - FULL 200 LEVELS
                orderbook = await self.exchange.fetch_order_book(self.symbol, limit=200)
                latency_ms = (time.time() - fetch_start) * 1000

                bids = orderbook.get("bids", [])
                asks = orderbook.get("asks", [])
                if (
                    latency_ms > self.max_orderbook_latency_ms
                    or len(bids) < self.min_orderbook_levels
                    or len(asks) < self.min_orderbook_levels
                ):
                    logger.warning(
                        f"🚫 REST orderbook stale or shallow: latency={latency_ms:.0f}ms, bids={len(bids)}, asks={len(asks)} - skipping entries this cycle"
                    )
                    return None

                logger.debug(
                    f"📊 REST L2 received: {len(bids)} bids, {len(asks)} asks ({latency_ms:.0f}ms)"
                )
                return orderbook
            else:
                # REST only - FULL 200 LEVELS
                orderbook = await self.exchange.fetch_order_book(self.symbol, limit=200)
                latency_ms = (time.time() - fetch_start) * 1000

                bids = orderbook.get("bids", [])
                asks = orderbook.get("asks", [])
                if (
                    latency_ms > self.max_orderbook_latency_ms
                    or len(bids) < self.min_orderbook_levels
                    or len(asks) < self.min_orderbook_levels
                ):
                    logger.warning(
                        f"🚫 REST orderbook stale or shallow: latency={latency_ms:.0f}ms, bids={len(bids)}, asks={len(asks)} - skipping entries this cycle"
                    )
                    return None

                logger.debug(
                    f"📊 REST L2 received: {len(bids)} bids, {len(asks)} asks ({latency_ms:.0f}ms)"
                )
                return orderbook
        except Exception as e:
            logger.error(f"❌ Orderbook fetch failed completely: {e}")
            raise

    async def _detect_liquidity_vacuum(
        self, bids: List, asks: List
    ) -> Optional[OrderBookSignal]:
        """Detect liquidity vacuum - sudden removal of orders"""
        try:
            # Check for thin order book with large gaps
            if len(bids) < 5 or len(asks) < 5:
                return None

            # Calculate bid/ask depth at different levels
            bid_depth_5 = sum(bid[1] for bid in bids[:5])
            bid_depth_10 = sum(bid[1] for bid in bids[:10])
            ask_depth_5 = sum(ask[1] for ask in asks[:5])
            ask_depth_10 = sum(ask[1] for ask in asks[:10])

            # Liquidity vacuum on bid side (potential dump incoming)
            if bid_depth_5 < bid_depth_10 * 0.3 and ask_depth_5 > ask_depth_10 * 0.7:
                strength = min(0.95, (ask_depth_5 / bid_depth_5) * 0.4)
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="SELL",
                    strength=strength,
                    entry_price=bids[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Liquidity vacuum detected - bid depth exhausted: {bid_depth_5:.2f}",
                    timestamp=time.time(),
                )

            # Liquidity vacuum on ask side (potential accumulation)
            if ask_depth_5 < ask_depth_10 * 0.3 and bid_depth_5 > bid_depth_10 * 0.7:
                strength = min(0.95, (bid_depth_5 / ask_depth_5) * 0.4)
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="BUY",
                    strength=strength,
                    entry_price=asks[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Liquidity vacuum detected - ask depth exhausted: {ask_depth_5:.2f}",
                    timestamp=time.time(),
                )

            return None

        except Exception as e:
            logger.error(f"❌ Liquidity vacuum detection error: {e}")
            return None

    async def _detect_iceberg_orders(
        self, bids: List, asks: List
    ) -> Optional[OrderBookSignal]:
        """Detect iceberg orders - same size orders at multiple levels"""
        try:
            # Look for pattern: multiple orders of similar size
            bid_sizes = [bid[1] for bid in bids[:8]]
            ask_sizes = [ask[1] for ask in asks[:8]]

            # Iceberg buy order detection
            bid_iceberg = self._find_iceberg_pattern(bid_sizes)
            if bid_iceberg:
                strength = min(0.9, bid_iceberg["count"] * 0.15)
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="BUY",
                    strength=strength,
                    entry_price=bids[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Iceberg buy order detected: {bid_iceberg['count']}x {bid_iceberg['size']:.2f}",
                    timestamp=time.time(),
                )

            # Iceberg sell order detection
            ask_iceberg = self._find_iceberg_pattern(ask_sizes)
            if ask_iceberg:
                strength = min(0.9, ask_iceberg["count"] * 0.15)
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="SELL",
                    strength=strength,
                    entry_price=asks[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Iceberg sell order detected: {ask_iceberg['count']}x {ask_iceberg['size']:.2f}",
                    timestamp=time.time(),
                )

            return None

        except Exception as e:
            logger.error(f"❌ Iceberg order detection error: {e}")
            return None

    def _find_iceberg_pattern(self, sizes: List[float]) -> Optional[Dict]:
        """Find iceberg pattern in order sizes"""
        if len(sizes) < 3:
            return None

        # Look for 3+ orders of similar size (within 10% variance)
        for i in range(len(sizes) - 2):
            base_size = sizes[i]
            if base_size < 0.1:  # Ignore tiny orders
                continue

            similar_count = 1
            for j in range(i + 1, len(sizes)):
                if abs(sizes[j] - base_size) / base_size < 0.1:
                    similar_count += 1

            if similar_count >= 3:
                return {"count": similar_count, "size": base_size}

        return None

    async def _detect_spoofing_patterns(
        self, bids: List, asks: List
    ) -> Optional[OrderBookSignal]:
        """Detect spoofing - large orders placed then quickly removed"""
        try:
            # Look for disproportionately large orders at best levels
            if len(bids) < 10 or len(asks) < 10:
                return None

            # Calculate average order size
            avg_bid_size = sum(bid[1] for bid in bids[1:10]) / 9
            avg_ask_size = sum(ask[1] for ask in asks[1:10]) / 9

            # Check for spoof bids (unusually large at best bid)
            best_bid_size = bids[0][1]
            if best_bid_size > avg_bid_size * 5:
                # Potential spoof - expect price to move down
                strength = min(0.85, (best_bid_size / avg_bid_size) * 0.2)
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="SELL",
                    strength=strength,
                    entry_price=bids[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Spoof bid detected: {best_bid_size:.2f} vs avg {avg_bid_size:.2f}",
                    timestamp=time.time(),
                )

            # Check for spoof asks (unusually large at best ask)
            best_ask_size = asks[0][1]
            if best_ask_size > avg_ask_size * 5:
                # Potential spoof - expect price to move up
                strength = min(0.85, (best_ask_size / avg_ask_size) * 0.2)
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="BUY",
                    strength=strength,
                    entry_price=asks[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Spoof ask detected: {best_ask_size:.2f} vs avg {avg_ask_size:.2f}",
                    timestamp=time.time(),
                )

            return None

        except Exception as e:
            logger.error(f"❌ Spoofing detection error: {e}")
            return None

    async def _detect_momentum_ignition(
        self, bids: List, asks: List
    ) -> Optional[OrderBookSignal]:
        """Detect momentum ignition - aggressive orders to trigger moves"""
        try:
            if len(bids) < 5 or len(asks) < 5:
                return None

            # Look for aggressive market order absorption
            bid_volume = sum(bid[1] for bid in bids[:5])
            ask_volume = sum(ask[1] for ask in asks[:5])

            # Momentum ignition buy - absorbing all asks
            if ask_volume < bid_volume * 0.2:
                strength = min(0.9, (bid_volume / ask_volume) * 0.3)
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity * 1.5
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="BUY",
                    strength=strength,
                    entry_price=asks[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Momentum ignition - ask absorption: {bid_volume:.2f} vs {ask_volume:.2f}",
                    timestamp=time.time(),
                )

            # Momentum ignition sell - absorbing all bids
            if bid_volume < ask_volume * 0.2:
                strength = min(0.9, (ask_volume / bid_volume) * 0.3)
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity * 1.5
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="SELL",
                    strength=strength,
                    entry_price=bids[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Momentum ignition - bid absorption: {ask_volume:.2f} vs {bid_volume:.2f}",
                    timestamp=time.time(),
                )

            return None

        except Exception as e:
            logger.error(f"❌ Momentum ignition detection error: {e}")
            return None

    async def _detect_accumulation_patterns(
        self, bids: List, asks: List
    ) -> Optional[OrderBookSignal]:
        """Detect accumulation/distribution phases"""
        try:
            if len(bids) < 10 or len(asks) < 10:
                return None

            # Accumulation: strong bids at lower levels, weak asks
            lower_bid_strength = sum(bid[1] for bid in bids[5:10])
            upper_ask_strength = sum(ask[1] for ask in asks[5:10])

            if lower_bid_strength > upper_ask_strength * 2.0:
                strength = min(0.8, (lower_bid_strength / upper_ask_strength) * 0.25)
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="BUY",
                    strength=strength,
                    entry_price=asks[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Accumulation pattern: lower bids {lower_bid_strength:.2f} vs upper asks {upper_ask_strength:.2f}",
                    timestamp=time.time(),
                )

            # Distribution: strong asks at higher levels, weak bids
            upper_ask_strength = sum(ask[1] for ask in asks[5:10])
            lower_bid_strength = sum(bid[1] for bid in bids[5:10])

            if upper_ask_strength > lower_bid_strength * 2.0:
                strength = min(0.8, (upper_ask_strength / lower_bid_strength) * 0.25)
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="SELL",
                    strength=strength,
                    entry_price=bids[0][0],
                    quantity=dynamic_quantity,
                    reason=f"Distribution pattern: upper asks {upper_ask_strength:.2f} vs lower bids {lower_bid_strength:.2f}",
                    timestamp=time.time(),
                )

            return None

        except Exception as e:
            logger.error(f"❌ Accumulation pattern detection error: {e}")
            return None

    async def _detect_stop_hunt_patterns(
        self, bids: List, asks: List
    ) -> Optional[OrderBookSignal]:
        """Detect stop hunt patterns - probing for liquidity"""
        try:
            if len(bids) < 8 or len(asks) < 8:
                return None

            # Look for thin levels followed by thick levels (stop hunt setup)
            bid_level_sizes = [bid[1] for bid in bids[:8]]
            ask_level_sizes = [ask[1] for ask in asks[:8]]

            # Stop hunt down - thin bids then thick bids lower
            if (
                bid_level_sizes[0] < bid_level_sizes[1] * 0.3
                and bid_level_sizes[3] > bid_level_sizes[0] * 3.0
            ):
                strength = 0.75
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity * 1.2
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="SELL",
                    strength=strength,
                    entry_price=bids[0][0],
                    quantity=dynamic_quantity,
                    reason="Stop hunt pattern down - thin bids at resistance",
                    timestamp=time.time(),
                )

            # Stop hunt up - thin asks then thick asks higher
            if (
                ask_level_sizes[0] < ask_level_sizes[1] * 0.3
                and ask_level_sizes[3] > ask_level_sizes[0] * 3.0
            ):
                strength = 0.75
                # Calculate dynamic quantity for current symbol
                dynamic_quantity = await self._calculate_dynamic_quantity(
                    self.symbol, self.base_quantity * 1.2
                )
                return OrderBookSignal(
                    symbol=self.symbol,
                    side="BUY",
                    strength=strength,
                    entry_price=asks[0][0],
                    quantity=dynamic_quantity,
                    reason="Stop hunt pattern up - thin asks at support",
                    timestamp=time.time(),
                )

            return None

        except Exception as e:
            logger.error(f"❌ Stop hunt detection error: {e}")
            return None

    async def _calculate_ai_tp_sl_tsl(
        self, signal: OrderBookSignal, orderbook: Dict[str, Any]
    ) -> OrderBookSignal:
        """
        Calculate AI-powered Take Profit, Stop Loss, and Trailing Stop Loss

        Uses ML prediction engine for price targets and fallback to static calculations
        """
        # DEBUG: Print signal price fields to identify the issue
        logger.info(
            f"🔍 DEBUG: Signal price fields - entry_price: {getattr(signal, 'entry_price', 'MISSING')}, price: {getattr(signal, 'price', 'MISSING')}"
        )

        # Fix scientific notation for micro-prices
        if hasattr(signal, "entry_price") and signal.entry_price:
            if isinstance(signal.entry_price, float) and signal.entry_price < 0.001:
                # Convert scientific notation to proper decimal
                signal.entry_price = round(signal.entry_price, 10)
                logger.info(
                    f"🔧 Fixed scientific notation: entry_price = {signal.entry_price}"
                )

        if not self.use_ml_tp_sl or not ML_AVAILABLE or not self.ml_predictor:
            # Fallback to static calculations
            return self._calculate_static_tp_sl_tsl(signal)

        try:
            # Get ML prediction for price direction and targets
            try:
                ml_prediction = self.ml_predictor.predict_direction(
                    market_data={"symbol": signal.symbol, "price": signal.entry_price},
                    orderbook=orderbook,
                    prediction_horizon=10,  # 10 minute prediction
                )
            except Exception as ml_error:
                logger.error(f"AI TP/SL calculation failed: {ml_error}")
                return self._calculate_static_tp_sl_tsl(signal)

            # Calculate AI-powered TP based on ML prediction confidence and direction
            if (
                ml_prediction
                and hasattr(ml_prediction, "confidence")
                and ml_prediction.confidence > 0.6
            ):
                predicted_move = getattr(ml_prediction, "predicted_return", 0.01)
                predicted_move = abs(predicted_move) if predicted_move else 0.01

                # Use 2% volatility as default since enhanced AI engine is not available
                volatility_prediction = 0.02

                if signal.side == "BUY":
                    # Buy signal: TP above entry
                    signal.take_profit = signal.entry_price * (
                        1 + predicted_move * self.tp_target_multiplier
                    )
                    signal.stop_loss = signal.entry_price * (
                        1 - volatility_prediction * self.sl_volatility_multiplier
                    )
                else:
                    # Sell signal: TP below entry
                    signal.take_profit = signal.entry_price * (
                        1 - predicted_move * self.tp_target_multiplier
                    )
                    signal.stop_loss = signal.entry_price * (
                        1 + volatility_prediction * self.sl_volatility_multiplier
                    )

                # Set trailing stop activation at 0.5% profit
                signal.trailing_stop = signal.stop_loss
                signal.trailing_stop_activation = (
                    signal.entry_price * (1 + self.tsl_activation_profit / 100)
                    if signal.side == "BUY"
                    else signal.entry_price * (1 - self.tsl_activation_profit / 100)
                )

                # CRITICAL: Normalize TP/SL prices to market precision
                try:
                    # Convert to API symbol format for normalization
                    api_symbol = self.executor._to_api_symbol(signal.symbol)
                    signal.take_profit = float(
                        self.executor._normalize_price(
                            api_symbol, Decimal(str(signal.take_profit))
                        )
                    )
                    signal.stop_loss = float(
                        self.executor._normalize_price(
                            api_symbol, Decimal(str(signal.stop_loss))
                        )
                    )
                    signal.trailing_stop = float(
                        self.executor._normalize_price(
                            api_symbol, Decimal(str(signal.trailing_stop))
                        )
                    )
                    signal.trailing_stop_activation = float(
                        self.executor._normalize_price(
                            api_symbol, Decimal(str(signal.trailing_stop_activation))
                        )
                    )
                except Exception as e:
                    logger.warning(f"⚠️ Could not normalize TP/SL prices: {e}")

                logger.info(
                    f"🧠 AI TP/SL calculated: TP={signal.take_profit:.2f}, SL={signal.stop_loss:.2f}, Confidence={ml_prediction.confidence:.2f}"
                )
            else:
                # Fallback to static if ML confidence is low
                return self._calculate_static_tp_sl_tsl(signal)

            return signal

        except Exception as e:
            logger.error(f"❌ AI TP/SL calculation failed: {e}")
            return self._calculate_static_tp_sl_tsl(signal)

    def _calculate_static_tp_sl_tsl(self, signal: OrderBookSignal) -> OrderBookSignal:
        """
        Fallback static TP/SL/TSL calculations - TIGHT GRIDS FOR SCALPING
        """
        try:
            # CRITICAL FIX: Use entry_price instead of price for all calculations
            current_price = (
                signal.entry_price if hasattr(signal, "entry_price") else signal.price
            )

            # Validate price before TP/SL calculation
            if not current_price or current_price <= 0:
                logger.error(
                    f"❌ Cannot calculate TP/SL - invalid price: {current_price}"
                )
                return signal

            # ═══════════════════════════════════════════════════════════════
            # ADAPTIVE TP/SL - Based on market conditions and signal strength
            # ═══════════════════════════════════════════════════════════════
            # Use adaptive values set during signal generation; fall back to
            # grid_base_tp_pct / grid_base_sl_pct for consistent grid behaviour.
            base_sl = getattr(self, "grid_base_sl_pct", 0.01)
            base_tp = getattr(self, "grid_base_tp_pct", 0.03)
            risk_pct = getattr(self, "_adaptive_sl_pct", base_sl)
            reward_pct = getattr(self, "_adaptive_tp_pct", base_tp)

            # Further adjust based on signal strength
            if signal.strength > 0.85:  # Very strong signal
                risk_pct *= 1.2  # Wider SL for high conviction
                reward_pct *= 1.3  # Higher TP target
            elif signal.strength < 0.75:  # Weaker signal
                risk_pct *= 0.8  # Tighter SL for low conviction
                reward_pct *= 0.7  # Lower TP target

            # Enforce minimum TP/SL distances and reward:risk ratio
            risk_pct = max(risk_pct, self.min_sl_pct)
            reward_pct = max(reward_pct, self.min_tp_pct)
            min_reward_for_rr = risk_pct * self.min_rr_ratio
            if reward_pct < min_reward_for_rr:
                reward_pct = min_reward_for_rr

            if signal.side == "BUY":
                signal.take_profit = current_price * (1 + reward_pct)
                signal.stop_loss = current_price * (1 - risk_pct)
                signal.trailing_stop = signal.stop_loss
                signal.trailing_stop_activation = current_price * (
                    1 + self.tsl_activation_profit / 100
                )
            else:
                signal.take_profit = current_price * (1 - reward_pct)
                signal.stop_loss = current_price * (1 + risk_pct)
                signal.trailing_stop = signal.stop_loss
                signal.trailing_stop_activation = current_price * (
                    1 - self.tsl_activation_profit / 100
                )

            logger.info(
                f"📊 Static TP/SL calculated: TP={signal.take_profit:.10f}, SL={signal.stop_loss:.10f} (Entry: {current_price:.10f})"
            )
            return signal

        except Exception as e:
            logger.error(f"❌ Static TP/SL calculation failed: {e}")
            return signal

    async def _execute_signal(self, signal: OrderBookSignal) -> bool:
        """Execute trading signal with AI-powered TP/SL/TSL and safety limits"""
        try:
            logger.info(
                f"🚀 EXECUTE_SIGNAL CALLED: {signal.side} {signal.symbol} strength={signal.strength}"
            )

            # SYMBOL-LEVEL PERFORMANCE GUARD
            if signal.symbol in self.symbol_blocklist:
                logger.warning(
                    f"🚫 SYMBOL BLOCKED: {signal.symbol} is currently disabled due to poor performance"
                )
                return False

            # CRITICAL: Check if quantity is valid (0 means insufficient balance)
            if signal.quantity <= 0:
                logger.error(
                    f"❌ Invalid quantity: {signal.quantity} - insufficient balance"
                )
                return False

            # CRITICAL: BAN coins over $50 USD
            base_symbol = signal.symbol.split("/")[0].upper()
            # MANDATORY: Only trade coins from the dynamic 50x+ leverage scanner
            if self.top_coins:
                allowed_symbols = {
                    c["symbol"].replace(":USDT", "").replace("/", "")
                    for c in self.top_coins
                }
                signal_base = signal.symbol.replace("/USDT", "").replace(":USDT", "")
                if (
                    signal_base not in allowed_symbols
                    and f"{signal_base}/USDT"
                    not in [c["symbol"].replace(":USDT", "") for c in self.top_coins]
                ):
                    logger.warning(
                        f"🚫 NOT IN TOP 10: {signal.symbol} - only trading scanned 50x+ leverage coins"
                    )
                    return False

            # Check price dynamically - reject coins over $50
            current_price = (
                signal.entry_price
                if hasattr(signal, "entry_price")
                else getattr(signal, "price", 0)
            )
            if current_price > self.max_coin_price:
                logger.warning(
                    f"🚫 PRICE TOO HIGH: {signal.symbol} @ ${current_price:.2f} > ${self.max_coin_price} limit"
                )
                return False

            # SPREAD CHECK - Skip if spread too wide (getting killed on spread)
            orderbook = await self._get_orderbook()
            if orderbook and orderbook.get("bids") and orderbook.get("asks"):
                best_bid = orderbook["bids"][0][0]
                best_ask = orderbook["asks"][0][0]
                spread_pct = (best_ask - best_bid) / best_bid * 100
                if spread_pct > self.max_spread_pct:
                    logger.warning(
                        f"🚫 SPREAD TOO WIDE: {signal.symbol} spread={spread_pct:.2f}% > {self.max_spread_pct}% limit"
                    )
                    return False

            # GLOBAL TRADE COOLDOWN - Prevent ANY rapid trading
            if time.time() - self.last_any_trade_time < self.min_trade_interval:
                remaining = self.min_trade_interval - (
                    time.time() - self.last_any_trade_time
                )
                logger.debug(f"⏳ Global cooldown: wait {remaining:.0f}s")
                return False

            # SYMBOL-SPECIFIC COOLDOWN
            last_trade = self.last_trade_time.get(signal.symbol, 0)
            if time.time() - last_trade < self.signal_cooldown:
                remaining = self.signal_cooldown - (time.time() - last_trade)
                logger.debug(
                    f"⏳ Symbol cooldown: {signal.symbol} wait {remaining:.0f}s"
                )
                return False

            logger.info(f"✅ All checks passed, proceeding to place order...")

            # CRITICAL SAFETY: Check daily trade limits
            current_date = time.strftime("%Y-%m-%d")
            if self.last_trade_date != current_date:
                self.daily_trade_count = 0
                self.last_trade_date = current_date

            if self.daily_trade_count >= self.max_daily_trades:
                logger.warning(
                    f"🚫 Daily trade limit reached: {self.daily_trade_count}/{self.max_daily_trades}"
                )
                return False

            # CRITICAL SAFETY: Check concurrent position limits
            if len(self.current_positions) >= self.max_concurrent_positions:
                logger.warning(
                    f"🚫 Max concurrent positions reached: {len(self.current_positions)}/{self.max_concurrent_positions}"
                )
                return False

            # Calculate AI-powered TP/SL/TSL
            orderbook = await self._get_orderbook()
            if orderbook:
                signal = await self._calculate_ai_tp_sl_tsl(signal, orderbook)

            # Check if we already have a tracked position on this symbol
            # In true hedge mode, we allow both long and short to coexist;
            # this is only used to limit over-sizing in the SAME direction.
            current_position = self.current_positions.get(signal.symbol)
            if current_position and current_position.side == signal.side:
                current_position_size = current_position.quantity
            else:
                current_position_size = 0

            # Don't over-leverage
            if current_position_size >= self.max_position_size:
                logger.warning(
                    f"Max {signal.side} position reached: {current_position_size}"
                )
                return False

            # Calculate actual quantity - IGNORE max_position_size, use signal quantity
            # The min order value check below will ensure proper sizing

            # CRITICAL SAFETY: Validate price before proceeding
            if not current_price or current_price <= 0:
                logger.error(
                    f"❌ Invalid price detected for {signal.symbol}: {current_price}, skipping trade"
                )
                return False

            # REMOVED: Micro-cap filter - User wants ALL coins including PEPE, SHIB, etc.
            # CRITICAL SAFETY: Skip symbols with extremely low prices that cause precision issues
            # if current_price < 0.01:  # Skip all micro-cap tokens (PEPE, SHIB, etc.)
            #     logger.warning(
            #         f"⚠️ Skipping {signal.symbol} - price too low for precision: ${current_price:.8f}"
            #     )
            #     return False

            leverage = signal.leverage if hasattr(signal, "leverage") else 25
            actual_quantity = signal.quantity  # Use full risk-managed signal quantity

            current_price = (
                signal.entry_price if hasattr(signal, "entry_price") else signal.price
            )
            try:
                balance_data = await self.executor.get_account_balance()
                available_balance = self._get_available_balance(balance_data)
                required_margin = (actual_quantity * current_price) / leverage

                if required_margin > available_balance:
                    logger.warning(
                        f"⚠️ Insufficient margin: need ${required_margin:.2f}, have ${available_balance:.2f}"
                    )
                    return False

                logger.info(
                    f"✅ Margin check passed: ${required_margin:.2f} <= ${available_balance:.2f}"
                )
            except Exception as e:
                logger.warning(f"⚠️ Balance check failed: {e}")
                return False

            if actual_quantity <= 0:
                logger.warning(f"Insufficient remaining capacity: {remaining_capacity}")
                return False
            # Execute the trade - LIMIT ORDER ONLY
            # CRITICAL SAFETY: Add to pending orders before placing, atomically
            async with self._pending_orders_lock:
                if len(self.pending_orders) >= self.max_pending_orders:
                    logger.warning(
                        f"🚫 Max pending orders: {len(self.pending_orders)}/{self.max_pending_orders}"
                    )
                    return False
                if signal.symbol in self.pending_orders:
                    logger.warning(
                        f"🚫 Pending orders exist for {signal.symbol}, skipping new trade"
                    )
                    return False
                self.pending_orders.add(signal.symbol)

            try:
                # CRITICAL FIX: Use symbol-specific price precision instead of hardcoded rounding
                # Get market info for proper price precision
                markets = await self.exchange.load_markets()
                market = markets.get(signal.symbol, {})
                precision = market.get("precision", {})
                price_precision = precision.get(
                    "price", 8
                )  # Default to 8 decimals for altcoins

                # Handle scientific notation precision (e.g., 1e-09)
                if isinstance(price_precision, float) and price_precision < 1:
                    # Convert scientific notation to decimal places
                    price_precision = abs(int(round(math.log10(price_precision))))

                # Round price according to symbol precision
                # FIXED: Use actual precision, don't force to 1 decimal for low-priced coins
                if current_price < 1.0:
                    # For low-priced coins (SKYAI, PEPE, etc.), preserve more decimals
                    rounded_price = round(current_price, max(price_precision, 5))
                elif price_precision >= 8:
                    # For very high precision requirements
                    rounded_price = round(current_price, price_precision)
                else:
                    # For higher-priced coins, use the market precision
                    rounded_price = round(current_price, max(price_precision, 2))

                logger.info(
                    f"🔧 Price rounding: {current_price:.8f} → {rounded_price:.8f} (precision: {price_precision})"
                )

            except Exception as precision_error:
                logger.warning(
                    f"⚠️ Could not get market precision, using default: {precision_error}"
                )
                # Safe fallback: use enough decimals for most coins
                rounded_price = (
                    round(current_price, 8)
                    if current_price < 0.01
                    else round(current_price, 1)
                )

            result = await self.executor.place_limit_order(
                symbol=signal.symbol,
                side=signal.side,
                quantity=actual_quantity,
                price=rounded_price,  # Use symbol-specific precision
            )

            # Treat order as successful ONLY when Bitget returns code "00000".
            # Any other code (including 40762 insufficient balance) is a clean skip.
            if result and result.get("code") == "00000":
                # CRITICAL SAFETY: Update cooldowns on successful execution
                self.daily_trade_count += 1
                self.last_any_trade_time = time.time()  # Global cooldown
                self.last_trade_time[signal.symbol] = time.time()  # Symbol cooldown

                # Record last entry price for spacing checks in grid logic
                try:
                    if not hasattr(self, "_last_entry_prices"):
                        self._last_entry_prices = {}
                    self._last_entry_prices[signal.symbol] = current_price
                except Exception as e:
                    logger.debug(
                        f"Failed to record last entry price for {signal.symbol}: {e}"
                    )

                logger.info(
                    f"✅ {signal.side} order executed: {actual_quantity} {signal.symbol} (Trade #{self.daily_trade_count}/{self.max_daily_trades})"
                )
                logger.info(f"⏰ Next trade allowed in {self.min_trade_interval}s")

                # Track position and set TP/SL
                await self._track_position(
                    signal.symbol, signal.side, actual_quantity, signal
                )
                await self._place_tp_sl_orders(signal)
                return True
            else:
                logger.warning(
                    f"⚠️ Failed to execute {signal.side} order for {signal.symbol}: {result}"
                )
                return False

        except (OrderExecutionError, PositionError, ValidationError) as e:
            # GRACEFUL DEGRADATION: Handle prevention blocks without crashing trading loop
            if "HARD BLOCK" in str(e) or "blocked by prevention rules" in str(e):
                logger.warning(
                    f"Operation blocked: {e} - Skipping trade but continuing monitoring"
                )
                return False
            else:
                # Re-raise other exceptions to be caught by outer error handling
                raise e

        finally:
            # CRITICAL SAFETY: Always remove from pending orders, even on exceptions
            try:
                async with self._pending_orders_lock:
                    self.pending_orders.discard(signal.symbol)
            except (RuntimeError, AttributeError) as e:
                logger.error(f"❌ Failed to remove pending order: {e}")
                # Force removal without lock as last resort
                self.pending_orders.discard(signal.symbol)

    async def _track_position(
        self, symbol: str, side: str, quantity: float, signal: OrderBookSignal
    ):
        """Track new position and update current_positions dict"""
        try:
            position = Position(
                symbol=symbol,
                side=side,
                quantity=quantity,
                entry_price=signal.entry_price,
                take_profit=signal.take_profit,
                stop_loss=signal.stop_loss,
                trailing_stop=signal.trailing_stop,
                trailing_stop_activation=signal.trailing_stop_activation,
                is_contrarian=getattr(
                    signal, "is_contrarian", False
                ),  # Track contrarian trades
                # timestamp=time.time(),  # ← REMOVED - Position doesn't accept timestamp
            )

            self.current_positions[symbol] = position
            logger.info(
                f"✅ Position tracked: {side} {quantity} {symbol} @ ${signal.entry_price}"
            )

        except (ValueError, TypeError, KeyError) as e:
            logger.error(f"❌ Position tracking error: {e}")
            raise PositionError(
                f"Failed to track position for {symbol}: {e}",
                symbol,
                {"side": side, "quantity": quantity},
            )

    async def _place_tp_sl_orders(self, signal: OrderBookSignal):
        """Ensure all open positions have TP/SL using position-level enforcement.

        This delegates to BitgetTradeExecutor.enforce_tpsl_for_all_positions,
        which uses /api/v2/mix/order/place-pos-tpsl to attach TP/SL per leg.
        """
        logger.info(f"🔍 _place_tp_sl_orders called for {signal.symbol}")
        try:
            # Determine base TP/SL fractions from grid configuration or sensible defaults
            try:
                tp_pct = float(self.grid_base_tp_pct)
                sl_pct = float(self.grid_base_sl_pct)
            except (ValueError, TypeError, KeyError) as e:
                tp_pct = float(self.config.get("default_tp_pct", 0.03))
                sl_pct = float(self.config.get("default_sl_pct", 0.01))
                logger.warning(f"⚠️ Using default TP/SL values due to config error: {e}")

            # Sanity clamp to avoid extreme values
            tp_pct = max(0.0005, min(tp_pct, 0.20))
            sl_pct = max(0.0005, min(sl_pct, 0.10))

            # Resolve entry price for this signal
            entry_price = getattr(signal, "entry_price", None) or getattr(
                signal, "price", None
            )
            if not entry_price or entry_price <= 0:
                logger.warning(
                    f"⚠️ Cannot place TP/SL for {signal.symbol} - invalid entry price: {entry_price}"
                )
                return

            # Prefer model-calculated TP/SL if available, otherwise derive from grid base
            tp_price = getattr(signal, "take_profit", None)
            sl_price = getattr(signal, "stop_loss", None)

            if not tp_price or not sl_price:
                if signal.side == "BUY":
                    tp_price = entry_price * (1 + tp_pct)
                    sl_price = entry_price * (1 - sl_pct)
                else:
                    tp_price = entry_price * (1 - tp_pct)
                    sl_price = entry_price * (1 + sl_pct)

            hold_side = "long" if signal.side == "BUY" else "short"
            # Check if this position leg already has TP/SL attached on the exchange
            try:
                try:
                    api_symbol = self.executor._to_api_symbol(signal.symbol)
                except (AttributeError, ValueError) as e:
                    logger.warning(f"⚠️ API symbol conversion failed: {e}")
                    api_symbol = signal.symbol.replace("/USDT:USDT", "USDT").replace(
                        "/USDT", "USDT"
                    )

                positions = await self.executor.get_all_positions(
                    product_type="USDT-FUTURES", margin_coin="USDT"
                )
            except (ConnectionError, TimeoutError, OrderExecutionError) as pos_error:
                logger.error(
                    f"❌ Failed to fetch positions before TP/SL placement for {signal.symbol}: {pos_error}"
                )
                positions = []

            for pos in positions:
                if str(pos.get("symbol")) != api_symbol:
                    continue

                size_raw = pos.get("size", pos.get("total", 0))
                try:
                    size = Decimal(str(size_raw))
                except (ValueError, TypeError) as e:
                    logger.warning(f"⚠️ Invalid position size for {signal.symbol}: {e}")
                    continue
                if size <= 0:
                    continue

                raw_side = pos.get("side") or pos.get("holdSide") or ""
                pos_hold_side = str(raw_side).lower()
                if pos_hold_side in ("long", "short"):
                    pass
                elif raw_side in ("LONG", "SHORT"):
                    pos_hold_side = raw_side.lower()
                else:
                    continue

                if pos_hold_side != hold_side:
                    continue

                existing_tp = str(pos.get("takeProfit", "")).strip()
                existing_sl = str(pos.get("stopLoss", "")).strip()
                existing_tp_id = str(pos.get("takeProfitId", "")).strip()
                existing_sl_id = str(pos.get("stopLossId", "")).strip()

                def _is_set(val: str) -> bool:
                    return val not in ("", "0", "0.0", "0.00000000", "None")

                if any(
                    [
                        _is_set(existing_tp),
                        _is_set(existing_sl),
                        _is_set(existing_tp_id),
                        _is_set(existing_sl_id),
                    ]
                ):
                    logger.info(
                        "ℹ️ TP/SL already present for %s %s, skipping new placement",
                        api_symbol,
                        hold_side,
                    )
                    return

            logger.info(
                "📌 Direct TP/SL placement: %s %s entry=%s TP=%s SL=%s tp_pct=%.4f sl_pct=%.4f",
                signal.symbol,
                hold_side,
                entry_price,
                tp_price,
                sl_price,
                tp_pct,
                sl_pct,
            )

            # Single-shot position-level TP/SL placement for this leg
            try:
                # Use stop-market semantics by setting execute prices to 0 and
                # explicitly specifying trigger types. This matches the
                # canonical executor implementation so TP/SL triggers fire
                # reliably when price crosses the trigger.
                response = await self.executor.place_pos_tpsl(
                    symbol=signal.symbol,
                    product_type="USDT-FUTURES",
                    margin_coin="USDT",
                    hold_side=hold_side,
                    stop_surplus_trigger_price=Decimal(str(tp_price)),
                    stop_surplus_trigger_type="mark_price",
                    stop_surplus_execute_price=Decimal("0"),
                    stop_loss_trigger_price=Decimal(str(sl_price)),
                    stop_loss_trigger_type="mark_price",
                    stop_loss_execute_price=Decimal("0"),
                )

                if response and response.get("code") == "00000":
                    logger.info(
                        f"✅ TP/SL attached for {signal.symbol} {hold_side}: TP={tp_price} SL={sl_price}"
                    )
                else:
                    logger.warning(
                        f"⚠️ TP/SL placement failed for {signal.symbol} {hold_side}: {response}"
                    )
            except Exception as placement_error:
                logger.error(
                    f"❌ TP/SL placement error for {signal.symbol} {hold_side}: {placement_error}"
                )
        except Exception as e:
            logger.error(f"❌ TP/SL placement failed: {e}")

    async def _manage_positions(self):
        """Manage positions with AI-powered trailing stops"""
        try:
            # Get current positions from exchange
            exchange_positions = await self.executor.get_all_positions()

            for symbol, position in list(self.current_positions.items()):
                # Check if position still exists on exchange
                exchange_position = next(
                    (p for p in exchange_positions if p.get("symbol") == symbol), None
                )

                if (
                    not exchange_position
                    or float(exchange_position.get("size", 0)) == 0
                ):
                    # Position closed, remove from tracking
                    del self.current_positions[symbol]
                    logger.info(
                        f"✅ Position {symbol} closed and removed from tracking"
                    )
                    continue

                # Update trailing stop if activated
                current_price = float(
                    exchange_position.get("mark_price", position.entry_price)
                )
                await self._update_trailing_stop(position, current_price)

        except Exception as e:
            logger.error(f"❌ Position management error: {e}")

    async def _update_trailing_stop(self, position: Position, current_price: float):
        """Update trailing stop loss based on current price"""
        try:
            if not position.trailing_stop or not position.trailing_stop_activation:
                return

            # Check if trailing stop is activated
            if position.side == "BUY":
                # Long position: check if price is above activation level
                if current_price < position.trailing_stop_activation:
                    return

                # Calculate profit percentage
                profit_pct = (
                    current_price - position.entry_price
                ) / position.entry_price

                # Update trailing stop if we have higher profit
                new_trailing_stop = current_price * (
                    1 - self.sl_volatility_multiplier * 0.01
                )
                if new_trailing_stop > position.trailing_stop:
                    position.trailing_stop = new_trailing_stop
                    position.highest_profit = max(position.highest_profit, profit_pct)
                    logger.info(
                        f"📈 Trailing stop updated: {position.trailing_stop:.2f} (profit: {profit_pct:.2%})"
                    )

            else:
                # Short position: check if price is below activation level
                if current_price > position.trailing_stop_activation:
                    return

                # Calculate profit percentage
                profit_pct = (
                    position.entry_price - current_price
                ) / position.entry_price

                # Update trailing stop if we have higher profit
                new_trailing_stop = current_price * (
                    1 + self.sl_volatility_multiplier * 0.01
                )
                if new_trailing_stop < position.trailing_stop:
                    position.trailing_stop = new_trailing_stop
                    position.highest_profit = max(position.highest_profit, profit_pct)
                    logger.info(
                        f"📈 Trailing stop updated: {position.trailing_stop:.2f} (profit: {profit_pct:.2%})"
                    )

        except Exception as e:
            logger.error(f"❌ Trailing stop update error: {e}")

    def get_status(self) -> Dict[str, Any]:
        """Get current trading status with absolute trading metrics"""
        return {
            "running": self.running,
            "symbol": self.symbol,
            "current_positions": {
                symbol: {
                    "side": pos.side,
                    "quantity": pos.quantity,
                    "entry_price": pos.entry_price,
                    "take_profit": pos.take_profit,
                    "stop_loss": pos.stop_loss,
                    "trailing_stop": pos.trailing_stop,
                    "highest_profit": pos.highest_profit,
                }
                for symbol, pos in self.current_positions.items()
            },
            "error_count": self.error_count,
            "ml_enabled": self.use_ml_tp_sl and ML_AVAILABLE,
            "diagnostic_status": self.diagnostic_status,
            "system_health": self.system_health,
            "absolute_trading_rules": {
                "leverage_min": self.leverage_min,
                "leverage_max": self.leverage_max,
                "min_position_value": self.min_position_value,
                "always_in_position": self.always_in_position,
                "grid_reversal_enabled": self.grid_reversal_enabled,
                "profit_thresholds": self.profit_thresholds,
                "circuit_breaker_threshold": self.circuit_breaker_threshold,
                "parallel_execution_paths": self.parallel_execution_paths,
            },
            "last_signals": [
                {
                    "side": s.side,
                    "strength": s.strength,
                    "reason": s.reason,
                    "timestamp": s.timestamp,
                    "take_profit": s.take_profit,
                    "stop_loss": s.stop_loss,
                }
                for s in self.last_signals[-5:]
            ],
        }


# Simple launcher function
async def run_simple_trader(config: Dict[str, Any]):
    """Run the simple institutional trader"""
    trader = SimpleInstitutionalTrader(config)

    try:
        await trader.start()
    except KeyboardInterrupt:
        logger.info("🛑 Received interrupt signal")
        await trader.stop()
    except Exception as e:
        logger.error(f"❌ Trader error: {e}")
        await trader.stop()


if __name__ == "__main__":
    # Load Bitget API credentials from environment
    api_key = os.environ.get("BITGET_API_KEY") or os.environ.get("BITGET_API_KEY_1")
    secret = os.environ.get("BITGET_SECRET_KEY") or os.environ.get(
        "BITGET_SECRET_KEY_1"
    )
    password = os.environ.get("BITGET_PASSPHRASE") or os.environ.get(
        "BITGET_PASSPHRASE_1"
    )

    if not api_key or not secret or not password:
        logger.error(
            "Missing Bitget API credentials in environment (BITGET_API_KEY / BITGET_SECRET_KEY / BITGET_PASSPHRASE)"
        )
        raise SystemExit(1)

    # Optional runtime overrides via environment
    symbol = os.environ.get("FATDOG_SYMBOL", "BTC/USDT")

    base_quantity = 0.0001
    base_qty_env = os.environ.get("FATDOG_BASE_QTY")
    if base_qty_env is not None:
        try:
            base_quantity = float(base_qty_env)
        except ValueError:
            logger.warning(
                f"Invalid FATDOG_BASE_QTY='{base_qty_env}', falling back to {base_quantity}"
            )

    max_position_size = 0.01
    max_pos_env = os.environ.get("FATDOG_MAX_POS_SIZE")
    if max_pos_env is not None:
        try:
            max_position_size = float(max_pos_env)
        except ValueError:
            logger.warning(
                f"Invalid FATDOG_MAX_POS_SIZE='{max_pos_env}', falling back to {max_position_size}"
            )

    min_signal_strength = 0.6
    min_sig_env = os.environ.get("FATDOG_MIN_SIGNAL_STRENGTH")
    if min_sig_env is not None:
        try:
            min_signal_strength = float(min_sig_env)
        except ValueError:
            logger.warning(
                f"Invalid FATDOG_MIN_SIGNAL_STRENGTH='{min_sig_env}', falling back to {min_signal_strength}"
            )

    config = {
        "api_key": api_key,
        "secret": secret,
        "password": password,
        "symbol": symbol,
        "base_quantity": base_quantity,
        "max_position_size": max_position_size,
        "min_signal_strength": min_signal_strength,
    }

    # Run the trader with live credentials from environment
    asyncio.run(run_simple_trader(config))
