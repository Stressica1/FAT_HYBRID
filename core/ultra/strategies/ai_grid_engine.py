#!/usr/bin/env python3
"""
AI-Integrated Grid Engine - Ultra High Impact Upgrades #11-15
=============================================================

AI/ML integration for dynamic grid trading:
11. AI models for dynamic TP calculation
12. AI models for dynamic SL calculation  
13. AI-driven position sizing
14. AI market regime detection for grid adjustment
15. ML-based entry timing optimization

Author: FATDOG Trading System
Version: 1.0.0
"""

import logging
import time
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
import math

logger = logging.getLogger("AIGridEngine")


# ═══════════════════════════════════════════════════════════════════════════════
# POSITION SIZING CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

# Minimum position size as percentage of balance (1%)
MIN_POSITION_SIZE_PCT = 0.01

# Maximum position size as percentage of balance (5%) 
MAX_POSITION_SIZE_PCT = 0.05

# Base position size at minimum confidence (1.5%)
BASE_POSITION_SIZE_PCT = 0.015

# Maximum position size at maximum confidence (3%)
MAX_CONFIDENCE_POSITION_SIZE_PCT = 0.03

# Minimum confidence threshold for position sizing (60%)
MIN_CONFIDENCE_THRESHOLD = 60

# Maximum confidence threshold for position sizing (100%)
MAX_CONFIDENCE_THRESHOLD = 100

# Confidence scaling factor: (max_size - base_size) / (max_conf - min_conf)
# = (0.03 - 0.015) / (1.0 - 0.6) = 0.0375
CONFIDENCE_SCALING_FACTOR = 0.0375


class AIMarketRegime(Enum):
    """AI-detected market regimes"""
    STRONG_BULLISH = "strong_bullish"
    BULLISH = "bullish"
    NEUTRAL = "neutral"
    BEARISH = "bearish"
    STRONG_BEARISH = "strong_bearish"
    HIGH_VOLATILITY = "high_volatility"
    LOW_VOLATILITY = "low_volatility"
    TRENDING = "trending"
    RANGING = "ranging"


class EntryTiming(Enum):
    """ML-optimized entry timing signals"""
    IMMEDIATE = "immediate"      # Enter now
    WAIT_DIP = "wait_dip"        # Wait for pullback
    WAIT_BREAKOUT = "wait_breakout"  # Wait for breakout
    SCALE_IN = "scale_in"        # Enter gradually
    AVOID = "avoid"              # Don't enter


@dataclass
class AIGridConfig:
    """AI-enhanced grid configuration"""
    # Base grid settings
    base_leverage: int = 20
    max_leverage: int = 50
    base_grid_levels: int = 8
    base_spacing_pct: float = 0.015
    base_tp_pct: float = 0.025
    base_sl_pct: float = 0.015
    
    # AI enhancement toggles
    enable_ai_tp: bool = True
    enable_ai_sl: bool = True
    enable_ai_position_sizing: bool = True
    enable_ai_regime_detection: bool = True
    enable_ai_entry_timing: bool = True
    
    # Risk parameters
    max_position_pct: float = 0.15  # Max 15% of balance per position
    min_position_pct: float = 0.01  # Min 1% of balance
    min_notional: float = 50.0     # Minimum $50 notional
    max_account_risk: float = 0.10  # Max 10% account risk per trade


@dataclass
class AIGridResult:
    """Result from AI grid calculations"""
    # Take Profit
    tp1_price: float
    tp1_pct: float
    tp2_price: float
    tp2_pct: float
    tp3_price: float
    tp3_pct: float
    tp_distribution: List[float]  # e.g., [0.4, 0.35, 0.25]
    
    # Stop Loss
    sl_price: float
    sl_pct: float
    trailing_sl_pct: Optional[float] = None
    
    # Position Sizing
    position_size_pct: float = 0.02
    recommended_leverage: int = 20
    notional_value: float = 0.0
    
    # Grid Configuration
    grid_spacing_pct: float = 0.015
    grid_levels: int = 8
    
    # Entry Timing
    entry_timing: EntryTiming = EntryTiming.IMMEDIATE
    entry_confidence: float = 0.5
    
    # Market Regime
    market_regime: AIMarketRegime = AIMarketRegime.NEUTRAL
    regime_confidence: float = 0.5
    
    # Metadata
    ai_model_used: str = "fallback"
    calculation_time_ms: float = 0.0


class AIGridEngine:
    """
    AI-Integrated Grid Engine
    
    Implements upgrades #11-15:
    - Dynamic TP/SL using AI models
    - AI-driven position sizing
    - Market regime detection
    - ML entry timing optimization
    """
    
    def __init__(
        self,
        config: Optional[AIGridConfig] = None,
        ai_model_manager = None
    ):
        self.config = config or AIGridConfig()
        self.ai_manager = ai_model_manager
        
        # Performance tracking
        self.calculations_count = 0
        self.ai_model_calls = 0
        self.fallback_calls = 0
        
        # Market data cache
        self.price_history_cache: Dict[str, List[float]] = {}
        self.volume_history_cache: Dict[str, List[float]] = {}
        self.regime_cache: Dict[str, Tuple[AIMarketRegime, float]] = {}
        
        logger.info("═" * 60)
        logger.info("AI GRID ENGINE INITIALIZED")
        logger.info("═" * 60)
        self._log_enabled_features()
    
    def _log_enabled_features(self):
        """Log which AI features are enabled"""
        features = [
            ("AI Take Profit", self.config.enable_ai_tp),
            ("AI Stop Loss", self.config.enable_ai_sl),
            ("AI Position Sizing", self.config.enable_ai_position_sizing),
            ("AI Regime Detection", self.config.enable_ai_regime_detection),
            ("AI Entry Timing", self.config.enable_ai_entry_timing),
        ]
        
        enabled = [f[0] for f in features if f[1]]
        logger.info(f"✅ AI FEATURES ENABLED ({len(enabled)}): {', '.join(enabled)}")
    
    def calculate_ai_grid(
        self,
        symbol: str,
        entry_price: float,
        direction: str,  # "LONG" or "SHORT"
        confidence: float,
        balance: float,
        market_features: Optional[List[float]] = None,
        market_data: Optional[Dict] = None
    ) -> AIGridResult:
        """
        Main AI grid calculation method
        
        Integrates all AI enhancements for TP/SL, sizing, regime, and timing
        """
        start_time = time.time()
        self.calculations_count += 1
        
        is_long = direction.upper() == "LONG"
        
        # Prepare market features if not provided
        if market_features is None:
            market_features = self._prepare_default_features(symbol, market_data)
        
        # UPGRADE #14: AI Market Regime Detection
        regime, regime_confidence = self._detect_market_regime(
            symbol, market_features, market_data
        )
        
        # UPGRADE #13: AI Position Sizing
        position_size_pct, recommended_leverage = self._calculate_ai_position_size(
            confidence, balance, regime, market_features
        )
        
        # UPGRADE #11: AI Dynamic TP
        tp_result = self._calculate_ai_take_profit(
            entry_price, direction, confidence, recommended_leverage,
            regime, market_features
        )
        
        # UPGRADE #12: AI Dynamic SL
        sl_result = self._calculate_ai_stop_loss(
            entry_price, direction, confidence, recommended_leverage,
            regime, market_features
        )
        
        # UPGRADE #15: ML Entry Timing
        entry_timing, entry_confidence = self._optimize_entry_timing(
            symbol, direction, confidence, regime, market_features, market_data
        )
        
        # Calculate grid parameters based on regime
        grid_spacing, grid_levels = self._calculate_grid_params(
            regime, confidence, recommended_leverage
        )
        
        # Calculate notional value
        notional_value = balance * position_size_pct * recommended_leverage
        
        calculation_time = (time.time() - start_time) * 1000
        
        return AIGridResult(
            # Take Profit
            tp1_price=tp_result["tp1_price"],
            tp1_pct=tp_result["tp1_pct"],
            tp2_price=tp_result["tp2_price"],
            tp2_pct=tp_result["tp2_pct"],
            tp3_price=tp_result["tp3_price"],
            tp3_pct=tp_result["tp3_pct"],
            tp_distribution=tp_result["distribution"],
            
            # Stop Loss
            sl_price=sl_result["sl_price"],
            sl_pct=sl_result["sl_pct"],
            trailing_sl_pct=sl_result.get("trailing_sl_pct"),
            
            # Position Sizing
            position_size_pct=position_size_pct,
            recommended_leverage=recommended_leverage,
            notional_value=notional_value,
            
            # Grid
            grid_spacing_pct=grid_spacing,
            grid_levels=grid_levels,
            
            # Entry Timing
            entry_timing=entry_timing,
            entry_confidence=entry_confidence,
            
            # Regime
            market_regime=regime,
            regime_confidence=regime_confidence,
            
            # Meta
            ai_model_used="ai_integrated" if self.ai_manager else "rule_based",
            calculation_time_ms=calculation_time
        )
    
    def _detect_market_regime(
        self,
        symbol: str,
        market_features: List[float],
        market_data: Optional[Dict]
    ) -> Tuple[AIMarketRegime, float]:
        """
        UPGRADE #14: AI Market Regime Detection
        
        Detects current market regime for grid adjustment
        """
        if not self.config.enable_ai_regime_detection:
            return AIMarketRegime.NEUTRAL, 0.5
        
        # Check cache (5 minute TTL)
        cache_key = symbol
        if cache_key in self.regime_cache:
            cached = self.regime_cache[cache_key]
            # Simple caching logic - in production would use timestamp
            return cached
        
        try:
            # Try AI model if available
            if self.ai_manager and hasattr(self.ai_manager, 'detect_market_regime'):
                regime_str = self.ai_manager.detect_market_regime(market_features)
                self.ai_model_calls += 1
                
                # Convert string to enum
                regime_map = {
                    "bullish": AIMarketRegime.BULLISH,
                    "strong_bull": AIMarketRegime.STRONG_BULLISH,
                    "bearish": AIMarketRegime.BEARISH,
                    "strong_bear": AIMarketRegime.STRONG_BEARISH,
                    "volatile": AIMarketRegime.HIGH_VOLATILITY,
                    "high_volatility": AIMarketRegime.HIGH_VOLATILITY,
                    "low_volatility": AIMarketRegime.LOW_VOLATILITY,
                    "sideways": AIMarketRegime.RANGING,
                    "ranging": AIMarketRegime.RANGING,
                    "trending": AIMarketRegime.TRENDING,
                }
                
                regime = regime_map.get(regime_str.lower(), AIMarketRegime.NEUTRAL)
                confidence = 0.7  # Default confidence for AI predictions
                
            else:
                # Rule-based fallback
                regime, confidence = self._rule_based_regime_detection(
                    market_features, market_data
                )
                self.fallback_calls += 1
            
            # Cache result
            self.regime_cache[cache_key] = (regime, confidence)
            return regime, confidence
            
        except Exception as e:
            logger.warning(f"Regime detection failed: {e}")
            return AIMarketRegime.NEUTRAL, 0.5
    
    def _rule_based_regime_detection(
        self,
        market_features: List[float],
        market_data: Optional[Dict]
    ) -> Tuple[AIMarketRegime, float]:
        """Rule-based regime detection fallback"""
        
        if len(market_features) < 3:
            return AIMarketRegime.NEUTRAL, 0.3
        
        # Extract features
        momentum = market_features[0] if len(market_features) > 0 else 0
        volume_momentum = market_features[1] if len(market_features) > 1 else 0
        volatility = market_features[2] if len(market_features) > 2 else 0
        
        # High volatility regime
        if abs(volatility) > 0.5:  # Normalized volatility
            return AIMarketRegime.HIGH_VOLATILITY, 0.7
        
        # Low volatility regime
        if abs(volatility) < 0.1:
            return AIMarketRegime.LOW_VOLATILITY, 0.6
        
        # Trend detection
        if momentum > 0.3:
            if momentum > 0.6:
                return AIMarketRegime.STRONG_BULLISH, 0.7
            return AIMarketRegime.BULLISH, 0.6
        
        if momentum < -0.3:
            if momentum < -0.6:
                return AIMarketRegime.STRONG_BEARISH, 0.7
            return AIMarketRegime.BEARISH, 0.6
        
        # Ranging market
        if abs(momentum) < 0.1 and abs(volume_momentum) < 0.1:
            return AIMarketRegime.RANGING, 0.6
        
        return AIMarketRegime.NEUTRAL, 0.5
    
    def _calculate_ai_position_size(
        self,
        confidence: float,
        balance: float,
        regime: AIMarketRegime,
        market_features: List[float]
    ) -> Tuple[float, int]:
        """
        UPGRADE #13: AI-Driven Position Sizing
        
        Returns: (position_size_pct, recommended_leverage)
        """
        if not self.config.enable_ai_position_sizing:
            return 0.02, self.config.base_leverage  # 2% default
        
        try:
            # Try AI model if available
            if self.ai_manager and hasattr(self.ai_manager, 'get_position_size'):
                ai_size = self.ai_manager.get_position_size(market_features)
                self.ai_model_calls += 1
            else:
                # Rule-based sizing
                ai_size = self._rule_based_position_sizing(confidence, regime)
                self.fallback_calls += 1
            
            # Confidence-based adjustment
            # Higher confidence = larger position
            confidence_normalized = confidence / 100.0
            confidence_factor = 0.5 + (confidence_normalized * 0.5)  # 0.5 to 1.0
            
            # Regime adjustment
            regime_multipliers = {
                AIMarketRegime.STRONG_BULLISH: 1.2,
                AIMarketRegime.BULLISH: 1.1,
                AIMarketRegime.NEUTRAL: 1.0,
                AIMarketRegime.BEARISH: 0.9,
                AIMarketRegime.STRONG_BEARISH: 0.8,
                AIMarketRegime.HIGH_VOLATILITY: 0.7,  # Reduce in high vol
                AIMarketRegime.LOW_VOLATILITY: 1.1,
                AIMarketRegime.TRENDING: 1.1,
                AIMarketRegime.RANGING: 0.9,
            }
            regime_mult = regime_multipliers.get(regime, 1.0)
            
            # Calculate final size
            final_size = ai_size * confidence_factor * regime_mult
            
            # Apply limits
            final_size = max(self.config.min_position_pct, final_size)
            final_size = min(self.config.max_position_pct, final_size)
            
            # Calculate leverage based on confidence
            # 65% confidence = 20x, 87.5% = 50x (linear interpolation)
            leverage = self._calculate_dynamic_leverage(confidence)
            
            return final_size, leverage
            
        except Exception as e:
            logger.warning(f"AI position sizing failed: {e}")
            return 0.02, self.config.base_leverage
    
    def _rule_based_position_sizing(
        self,
        confidence: float,
        regime: AIMarketRegime
    ) -> float:
        """
        Rule-based position sizing fallback.
        
        Uses defined constants for clarity:
        - MIN_CONFIDENCE_THRESHOLD (60%): Minimum confidence for trading
        - MAX_CONFIDENCE_THRESHOLD (100%): Maximum confidence cap
        - BASE_POSITION_SIZE_PCT (1.5%): Position size at min confidence
        - CONFIDENCE_SCALING_FACTOR (0.0375): Linear scaling per confidence %
        """
        # Clamp confidence to valid range
        confidence_clamped = max(MIN_CONFIDENCE_THRESHOLD, min(MAX_CONFIDENCE_THRESHOLD, confidence))
        
        # Linear interpolation from BASE_POSITION_SIZE_PCT at 60% to MAX_CONFIDENCE_POSITION_SIZE_PCT at 100%
        # Formula: base + (conf_normalized - min_conf_normalized) * scaling_factor
        conf_normalized = confidence_clamped / 100
        min_conf_normalized = MIN_CONFIDENCE_THRESHOLD / 100
        base_size = BASE_POSITION_SIZE_PCT + (conf_normalized - min_conf_normalized) * CONFIDENCE_SCALING_FACTOR
        
        # Ensure valid range
        return max(MIN_POSITION_SIZE_PCT, min(MAX_POSITION_SIZE_PCT, base_size))
    
    def _calculate_dynamic_leverage(self, confidence: float) -> int:
        """Calculate leverage based on confidence (65% = 20x, 87.5% = 50x)"""
        confidence = max(65, min(87.5, confidence))
        
        # Linear interpolation
        leverage_range = self.config.max_leverage - self.config.base_leverage  # 30
        confidence_range = 87.5 - 65  # 22.5
        
        leverage = self.config.base_leverage + ((confidence - 65) / confidence_range) * leverage_range
        
        return int(round(leverage))
    
    def _calculate_ai_take_profit(
        self,
        entry_price: float,
        direction: str,
        confidence: float,
        leverage: int,
        regime: AIMarketRegime,
        market_features: List[float]
    ) -> Dict[str, Any]:
        """
        UPGRADE #11: AI Dynamic Take Profit
        
        Calculates leverage-aware multi-level TP
        """
        if not self.config.enable_ai_tp:
            # Use base TP
            return self._calculate_base_tp(entry_price, direction, leverage)
        
        is_long = direction.upper() == "LONG"
        
        try:
            # Try AI model if available
            if self.ai_manager and hasattr(self.ai_manager, 'get_take_profit_distance'):
                ai_tp = self.ai_manager.get_take_profit_distance(market_features)
                self.ai_model_calls += 1
            else:
                ai_tp = self.config.base_tp_pct
                self.fallback_calls += 1
            
            # Regime-based adjustments
            regime_tp_mult = {
                AIMarketRegime.STRONG_BULLISH: 1.5 if is_long else 0.7,
                AIMarketRegime.BULLISH: 1.2 if is_long else 0.9,
                AIMarketRegime.NEUTRAL: 1.0,
                AIMarketRegime.BEARISH: 0.9 if is_long else 1.2,
                AIMarketRegime.STRONG_BEARISH: 0.7 if is_long else 1.5,
                AIMarketRegime.HIGH_VOLATILITY: 1.3,  # Wider TP in high vol
                AIMarketRegime.LOW_VOLATILITY: 0.8,   # Tighter TP in low vol
                AIMarketRegime.TRENDING: 1.3,
                AIMarketRegime.RANGING: 0.8,
            }
            regime_mult = regime_tp_mult.get(regime, 1.0)
            
            # Confidence adjustment
            confidence_mult = 0.8 + (confidence / 100 * 0.4)  # 0.8 to 1.2
            
            # Base TP levels (margin gain percentages)
            # These are margin gains, not price changes
            tp1_margin_gain = 0.10  # 10% margin gain
            tp2_margin_gain = 0.20  # 20% margin gain
            tp3_margin_gain = 0.35  # 35% margin gain
            
            # Apply adjustments to margin gains
            tp1_margin = tp1_margin_gain * regime_mult * confidence_mult
            tp2_margin = tp2_margin_gain * regime_mult * confidence_mult
            tp3_margin = tp3_margin_gain * regime_mult * confidence_mult
            
            # Convert margin gain to price percentage
            # margin_gain = price_change * leverage
            # price_change = margin_gain / leverage
            tp1_pct = tp1_margin / leverage
            tp2_pct = tp2_margin / leverage
            tp3_pct = tp3_margin / leverage
            
            # Calculate actual prices
            if is_long:
                tp1_price = entry_price * (1 + tp1_pct)
                tp2_price = entry_price * (1 + tp2_pct)
                tp3_price = entry_price * (1 + tp3_pct)
            else:
                tp1_price = entry_price * (1 - tp1_pct)
                tp2_price = entry_price * (1 - tp2_pct)
                tp3_price = entry_price * (1 - tp3_pct)
            
            # TP size distribution (can be adjusted by regime)
            distribution = [0.40, 0.35, 0.25]  # 40%, 35%, 25%
            
            return {
                "tp1_price": tp1_price,
                "tp1_pct": tp1_pct * 100,
                "tp2_price": tp2_price,
                "tp2_pct": tp2_pct * 100,
                "tp3_price": tp3_price,
                "tp3_pct": tp3_pct * 100,
                "distribution": distribution
            }
            
        except Exception as e:
            logger.warning(f"AI TP calculation failed: {e}")
            return self._calculate_base_tp(entry_price, direction, leverage)
    
    def _calculate_base_tp(
        self,
        entry_price: float,
        direction: str,
        leverage: int
    ) -> Dict[str, Any]:
        """Fallback base TP calculation"""
        is_long = direction.upper() == "LONG"
        
        # Base margin gains
        tp1_pct = 0.10 / leverage
        tp2_pct = 0.20 / leverage
        tp3_pct = 0.35 / leverage
        
        if is_long:
            tp1_price = entry_price * (1 + tp1_pct)
            tp2_price = entry_price * (1 + tp2_pct)
            tp3_price = entry_price * (1 + tp3_pct)
        else:
            tp1_price = entry_price * (1 - tp1_pct)
            tp2_price = entry_price * (1 - tp2_pct)
            tp3_price = entry_price * (1 - tp3_pct)
        
        return {
            "tp1_price": tp1_price,
            "tp1_pct": tp1_pct * 100,
            "tp2_price": tp2_price,
            "tp2_pct": tp2_pct * 100,
            "tp3_price": tp3_price,
            "tp3_pct": tp3_pct * 100,
            "distribution": [0.40, 0.35, 0.25]
        }
    
    def _calculate_ai_stop_loss(
        self,
        entry_price: float,
        direction: str,
        confidence: float,
        leverage: int,
        regime: AIMarketRegime,
        market_features: List[float]
    ) -> Dict[str, Any]:
        """
        UPGRADE #12: AI Dynamic Stop Loss
        
        Calculates leverage-aware SL
        """
        if not self.config.enable_ai_sl:
            return self._calculate_base_sl(entry_price, direction, leverage)
        
        is_long = direction.upper() == "LONG"
        
        try:
            # Try AI model if available
            if self.ai_manager and hasattr(self.ai_manager, 'get_stop_loss_distance'):
                ai_sl = self.ai_manager.get_stop_loss_distance(market_features, leverage)
                self.ai_model_calls += 1
            else:
                ai_sl = self._get_leverage_adjusted_sl(leverage)
                self.fallback_calls += 1
            
            # Regime-based adjustments
            regime_sl_mult = {
                AIMarketRegime.HIGH_VOLATILITY: 1.3,  # Wider SL in high vol
                AIMarketRegime.LOW_VOLATILITY: 0.8,   # Tighter SL in low vol
                AIMarketRegime.TRENDING: 1.1,
                AIMarketRegime.RANGING: 0.9,
            }
            regime_mult = regime_sl_mult.get(regime, 1.0)
            
            # Calculate final SL
            sl_pct = ai_sl * regime_mult
            
            # CRITICAL: Ensure SL doesn't risk more than max_account_risk
            max_sl_for_risk = self.config.max_account_risk / leverage
            sl_pct = min(sl_pct, max_sl_for_risk)
            
            # Minimum SL to avoid slippage issues
            min_sl = 0.002  # 0.2%
            sl_pct = max(sl_pct, min_sl)
            
            # Calculate price
            if is_long:
                sl_price = entry_price * (1 - sl_pct)
            else:
                sl_price = entry_price * (1 + sl_pct)
            
            # Trailing SL (optional, based on regime)
            trailing_sl_pct = None
            if regime in [AIMarketRegime.TRENDING, AIMarketRegime.STRONG_BULLISH, AIMarketRegime.STRONG_BEARISH]:
                trailing_sl_pct = sl_pct * 0.8  # Trailing at 80% of initial SL
            
            return {
                "sl_price": sl_price,
                "sl_pct": sl_pct * 100,
                "trailing_sl_pct": trailing_sl_pct * 100 if trailing_sl_pct else None
            }
            
        except Exception as e:
            logger.warning(f"AI SL calculation failed: {e}")
            return self._calculate_base_sl(entry_price, direction, leverage)
    
    def _calculate_base_sl(
        self,
        entry_price: float,
        direction: str,
        leverage: int
    ) -> Dict[str, Any]:
        """Fallback base SL calculation"""
        is_long = direction.upper() == "LONG"
        
        # 5% margin loss
        sl_margin_loss = 0.05
        sl_pct = sl_margin_loss / leverage
        
        if is_long:
            sl_price = entry_price * (1 - sl_pct)
        else:
            sl_price = entry_price * (1 + sl_pct)
        
        return {
            "sl_price": sl_price,
            "sl_pct": sl_pct * 100,
            "trailing_sl_pct": None
        }
    
    def _get_leverage_adjusted_sl(self, leverage: int) -> float:
        """Get leverage-adjusted stop loss percentage"""
        # Hard maximums per leverage tier
        leverage_max_sl = {
            1: 0.05,    # 5% for 1x
            2: 0.035,   # 3.5% for 2x
            5: 0.02,    # 2% for 5x
            10: 0.015,  # 1.5% for 10x
            20: 0.01,   # 1% for 20x
            25: 0.008,  # 0.8% for 25x
            50: 0.005,  # 0.5% for 50x
            100: 0.003, # 0.3% for 100x
        }
        
        # Find closest tier
        sorted_tiers = sorted(leverage_max_sl.keys())
        for tier in sorted_tiers:
            if leverage <= tier:
                return leverage_max_sl[tier]
        
        return 0.003  # Default for very high leverage
    
    def _optimize_entry_timing(
        self,
        symbol: str,
        direction: str,
        confidence: float,
        regime: AIMarketRegime,
        market_features: List[float],
        market_data: Optional[Dict]
    ) -> Tuple[EntryTiming, float]:
        """
        UPGRADE #15: ML-Based Entry Timing Optimization
        
        Determines optimal entry timing based on market conditions
        """
        if not self.config.enable_ai_entry_timing:
            return EntryTiming.IMMEDIATE, confidence / 100
        
        is_long = direction.upper() == "LONG"
        
        try:
            # Extract relevant features
            momentum = market_features[0] if len(market_features) > 0 else 0
            volatility = market_features[2] if len(market_features) > 2 else 0
            rsi_proxy = market_features[3] if len(market_features) > 3 else 0  # RSI-like
            
            # Entry timing logic based on regime and features
            
            # HIGH VOLATILITY: Scale in to reduce timing risk
            if regime == AIMarketRegime.HIGH_VOLATILITY:
                return EntryTiming.SCALE_IN, 0.7
            
            # RANGING MARKET: Wait for range extremes
            if regime == AIMarketRegime.RANGING:
                if is_long and rsi_proxy < -0.3:  # Oversold
                    return EntryTiming.IMMEDIATE, 0.8
                elif not is_long and rsi_proxy > 0.3:  # Overbought
                    return EntryTiming.IMMEDIATE, 0.8
                else:
                    return EntryTiming.WAIT_DIP if is_long else EntryTiming.WAIT_BREAKOUT, 0.5
            
            # STRONG TREND: Enter on breakout
            if regime in [AIMarketRegime.STRONG_BULLISH, AIMarketRegime.STRONG_BEARISH]:
                aligned = (regime == AIMarketRegime.STRONG_BULLISH and is_long) or \
                         (regime == AIMarketRegime.STRONG_BEARISH and not is_long)
                if aligned:
                    return EntryTiming.IMMEDIATE, 0.85
                else:
                    return EntryTiming.AVOID, 0.3
            
            # TRENDING: Wait for pullback
            if regime == AIMarketRegime.TRENDING:
                return EntryTiming.WAIT_DIP if is_long else EntryTiming.WAIT_BREAKOUT, 0.6
            
            # LOW VOLATILITY: Immediate entry with tight stops
            if regime == AIMarketRegime.LOW_VOLATILITY:
                return EntryTiming.IMMEDIATE, 0.75
            
            # Default: Immediate for moderate confidence
            entry_confidence = confidence / 100
            if entry_confidence >= 0.75:
                return EntryTiming.IMMEDIATE, entry_confidence
            elif entry_confidence >= 0.60:
                return EntryTiming.SCALE_IN, entry_confidence
            else:
                return EntryTiming.WAIT_DIP, entry_confidence * 0.8
                
        except Exception as e:
            logger.warning(f"Entry timing optimization failed: {e}")
            return EntryTiming.IMMEDIATE, 0.5
    
    def _calculate_grid_params(
        self,
        regime: AIMarketRegime,
        confidence: float,
        leverage: int
    ) -> Tuple[float, int]:
        """Calculate grid spacing and levels based on regime"""
        
        # Regime-based spacing adjustment
        spacing_multipliers = {
            AIMarketRegime.HIGH_VOLATILITY: 1.5,   # Wider spacing
            AIMarketRegime.LOW_VOLATILITY: 0.7,    # Tighter spacing
            AIMarketRegime.TRENDING: 1.2,
            AIMarketRegime.RANGING: 0.9,
            AIMarketRegime.STRONG_BULLISH: 1.1,
            AIMarketRegime.STRONG_BEARISH: 1.1,
            AIMarketRegime.NEUTRAL: 1.0,
        }
        
        spacing_mult = spacing_multipliers.get(regime, 1.0)
        grid_spacing = self.config.base_spacing_pct * spacing_mult
        
        # Levels based on confidence
        if confidence >= 80:
            grid_levels = 10
        elif confidence >= 70:
            grid_levels = 8
        else:
            grid_levels = 6
        
        return grid_spacing, grid_levels
    
    def _prepare_default_features(
        self,
        symbol: str,
        market_data: Optional[Dict]
    ) -> List[float]:
        """Prepare default market features when not provided"""
        
        if market_data is None:
            # Return neutral features
            return [0.0] * 10
        
        features = []
        
        # Feature 1: Price momentum
        price = market_data.get("price", 0)
        prev_price = market_data.get("prev_price", price)
        momentum = (price - prev_price) / prev_price if prev_price > 0 else 0
        features.append(math.tanh(momentum * 10))
        
        # Feature 2: Volume momentum
        volume = market_data.get("volume", 0)
        prev_volume = market_data.get("prev_volume", volume)
        vol_momentum = (volume - prev_volume) / prev_volume if prev_volume > 0 else 0
        features.append(math.tanh(vol_momentum * 5))
        
        # Feature 3: Volatility proxy
        volatility = market_data.get("volatility", 0.02)
        features.append(math.tanh(volatility * 20))
        
        # Feature 4: RSI proxy
        rsi = market_data.get("rsi", 50)
        features.append((rsi - 50) / 50)
        
        # Feature 5: Order book imbalance
        orderbook = market_data.get("orderbook", {})
        bids = orderbook.get("bids", [])
        asks = orderbook.get("asks", [])
        if bids and asks:
            bid_vol = sum(b[1] for b in bids[:5]) if bids else 0
            ask_vol = sum(a[1] for a in asks[:5]) if asks else 0
            total = bid_vol + ask_vol
            imbalance = (bid_vol - ask_vol) / total if total > 0 else 0
        else:
            imbalance = 0
        features.append(imbalance)
        
        # Pad to 10 features
        while len(features) < 10:
            features.append(0.0)
        
        return features[:10]
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get engine statistics"""
        total_calls = self.ai_model_calls + self.fallback_calls
        ai_ratio = self.ai_model_calls / total_calls if total_calls > 0 else 0
        
        return {
            "calculations_count": self.calculations_count,
            "ai_model_calls": self.ai_model_calls,
            "fallback_calls": self.fallback_calls,
            "ai_usage_ratio": ai_ratio,
            "ai_model_available": self.ai_manager is not None
        }


# Factory function
def create_ai_grid_engine(
    config: Optional[AIGridConfig] = None,
    ai_model_manager = None
) -> AIGridEngine:
    """Create an AI Grid Engine instance"""
    return AIGridEngine(config=config, ai_model_manager=ai_model_manager)


# ═══════════════════════════════════════════════════════════════════════════════
# MOMENTUM HEDGE INTEGRATION
# ═══════════════════════════════════════════════════════════════════════════════

# Import momentum hedge engine for combined AI + hedge strategy
try:
    from .momentum_hedge_grid_engine import (
        MomentumHedgeGridEngine,
        MomentumHedgeConfig,
        create_momentum_hedge_engine
    )
    MOMENTUM_HEDGE_AVAILABLE = True
except ImportError:
    MOMENTUM_HEDGE_AVAILABLE = False


class AIWithMomentumHedgeEngine:
    """
    Combined AI Grid Engine with Momentum Hedge capabilities.
    
    Provides:
    - AI-driven TP/SL calculation
    - AI market regime detection
    - Momentum-following grid positioning
    - Automatic pullback hedging
    """
    
    def __init__(
        self,
        ai_config: Optional[AIGridConfig] = None,
        hedge_config: Optional['MomentumHedgeConfig'] = None,
        ai_model_manager = None
    ):
        self.ai_engine = AIGridEngine(
            config=ai_config or AIGridConfig(),
            ai_model_manager=ai_model_manager
        )
        
        self.hedge_engine = None
        if MOMENTUM_HEDGE_AVAILABLE:
            self.hedge_engine = MomentumHedgeGridEngine(
                config=hedge_config or MomentumHedgeConfig(),
                ai_model_manager=ai_model_manager
            )
        
        logger.info("═" * 60)
        logger.info("AI WITH MOMENTUM HEDGE ENGINE INITIALIZED")
        logger.info("═" * 60)
    
    def calculate_combined_grid(
        self,
        symbol: str,
        entry_price: float,
        direction: str,
        confidence: float,
        balance: float,
        position_size: float = 0.0,
        prices: List[float] = None,
        volumes: List[float] = None,
        market_features: List[float] = None,
        market_data: Dict = None
    ) -> Dict[str, Any]:
        """
        Calculate grid with both AI and momentum hedge features.
        
        Returns:
            Combined result with AI analysis and hedge recommendations
        """
        # Get AI grid analysis
        ai_result = self.ai_engine.calculate_ai_grid(
            symbol=symbol,
            entry_price=entry_price,
            direction=direction,
            confidence=confidence,
            balance=balance,
            market_features=market_features,
            market_data=market_data
        )
        
        result = {
            "ai_grid": ai_result,
            "tp_levels": {
                "tp1": {"price": ai_result.tp1_price, "pct": ai_result.tp1_pct},
                "tp2": {"price": ai_result.tp2_price, "pct": ai_result.tp2_pct},
                "tp3": {"price": ai_result.tp3_price, "pct": ai_result.tp3_pct}
            },
            "tp_distribution": ai_result.tp_distribution,
            "sl_price": ai_result.sl_price,
            "sl_pct": ai_result.sl_pct,
            "trailing_sl_pct": ai_result.trailing_sl_pct,
            "position_size_pct": ai_result.position_size_pct,
            "recommended_leverage": ai_result.recommended_leverage,
            "notional_value": ai_result.notional_value,
            "grid_spacing_pct": ai_result.grid_spacing_pct,
            "grid_levels": ai_result.grid_levels,
            "entry_timing": ai_result.entry_timing.value,
            "entry_confidence": ai_result.entry_confidence,
            "market_regime": ai_result.market_regime.value,
            "regime_confidence": ai_result.regime_confidence,
            "ai_model_used": ai_result.ai_model_used,
            "hedge_available": False,
            "hedge_recommendation": None,
            "momentum_analysis": None,
            "pullback_analysis": None
        }
        
        # Get momentum hedge analysis if available
        if self.hedge_engine and prices:
            try:
                hedge_result = self.hedge_engine.calculate_momentum_grid(
                    symbol=symbol,
                    current_price=entry_price,
                    main_direction=direction,
                    main_position_size=position_size,
                    balance=balance,
                    confidence=confidence,
                    prices=prices,
                    volumes=volumes
                )
                
                result["hedge_available"] = True
                result["momentum_analysis"] = {
                    "direction": hedge_result.momentum.direction.value,
                    "strength": hedge_result.momentum.strength,
                    "rsi": hedge_result.momentum.rsi,
                    "rsi_divergence": hedge_result.momentum.rsi_divergence,
                    "velocity": hedge_result.momentum.price_velocity,
                    "volume_momentum": hedge_result.momentum.volume_momentum,
                    "bias": hedge_result.momentum_bias
                }
                
                result["hedge_recommendation"] = {
                    "should_place": hedge_result.should_place_hedge,
                    "direction": hedge_result.hedge_direction,
                    "entry_price": hedge_result.hedge_entry_price,
                    "size": hedge_result.hedge_size,
                    "target_price": hedge_result.hedge_target_price,
                    "should_close": hedge_result.should_close_hedge
                }
                
                if hedge_result.pullback:
                    result["pullback_analysis"] = {
                        "state": hedge_result.pullback.state.value,
                        "depth_pct": hedge_result.pullback.depth_pct,
                        "duration_bars": hedge_result.pullback.duration_bars,
                        "exhaustion_score": hedge_result.pullback.exhaustion_score,
                        "reversal_probability": hedge_result.pullback.reversal_probability
                    }
                
                result["notes"] = hedge_result.notes
                
            except Exception as e:
                logger.warning(f"Momentum hedge calculation failed: {e}")
        
        return result
    
    def update_hedge_state(self, symbol: str, state: str, fill_price: float = None):
        """Update hedge position state"""
        if self.hedge_engine:
            from .momentum_hedge_grid_engine import HedgeState
            state_enum = HedgeState[state.upper()]
            self.hedge_engine.update_hedge_state(symbol, state_enum, fill_price)
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get combined statistics"""
        stats = {
            "ai_engine": self.ai_engine.get_statistics()
        }
        
        if self.hedge_engine:
            stats["momentum_hedge_engine"] = self.hedge_engine.get_statistics()
        
        return stats


def create_ai_with_momentum_hedge_engine(
    ai_config: Optional[AIGridConfig] = None,
    hedge_config = None,
    ai_model_manager = None
) -> AIWithMomentumHedgeEngine:
    """
    Create combined AI + Momentum Hedge engine.
    
    Args:
        ai_config: AI grid configuration
        hedge_config: Momentum hedge configuration
        ai_model_manager: Optional AI model manager
    
    Returns:
        AIWithMomentumHedgeEngine instance
    """
    return AIWithMomentumHedgeEngine(
        ai_config=ai_config,
        hedge_config=hedge_config,
        ai_model_manager=ai_model_manager
    )
