#!/usr/bin/env python3
"""
Analysis Engine Module
======================

Handles institutional analysis and scoring for trading workers.
Optimized for high-performance signal generation.
"""

import time
import statistics
from typing import Dict, List, Optional, Any, Tuple
from decimal import Decimal
from functools import lru_cache
import asyncio

from ..utils.lightweight_debug_suite import DebugSuite

# Initialize debug suite for analysis engine
debug = DebugSuite(
    log_file="analysis_engine_debug.log",
    log_level="INFO",
    enable_console=False,
    enable_file=True
)
debug.start_logging()
from ..strategies.citadel_ultra_scorer import MarketData
from .config import InstitutionalMetrics


class AnalysisEngine:
    """
    Handles institutional analysis and scoring with performance optimizations.
    
    Performance features:
    - Multi-level caching for repeated calculations
    - Async batch processing for multiple symbols
    - Memory-efficient metric storage
    - Optimized cache eviction
    """

    def __init__(self, cache_ttl: int = 30, max_cache_size: int = 1000):
        self.institutional_scores: Dict[str, InstitutionalMetrics] = {}
        self.analysis_cache: Dict[str, Dict] = {}
        self.cache_ttl = cache_ttl  # seconds
        self.max_cache_size = max_cache_size
        
        # Performance tracking
        self._cache_hits = 0
        self._cache_misses = 0
        self._last_cleanup = time.monotonic()

    def get_institutional_metrics(self, symbol: str) -> Optional[InstitutionalMetrics]:
        """Get institutional metrics for a symbol"""
        return self.institutional_scores.get(symbol)

    def set_institutional_metrics(self, symbol: str, metrics: InstitutionalMetrics):
        """Set institutional metrics for a symbol"""
        self.institutional_scores[symbol] = metrics

    def clear_old_cache(self):
        """Clear expired analysis cache with optimized cleanup"""
        current_time = time.time()
        
        # Only run cleanup periodically to reduce overhead
        if time.monotonic() - self._last_cleanup < 10:  # Cleanup every 10 seconds
            return
        
        self._last_cleanup = time.monotonic()
        
        # Use list comprehension for faster filtering
        expired_keys = [
            key for key, cache_data in self.analysis_cache.items()
            if current_time - cache_data.get('timestamp', 0) > self.cache_ttl
        ]

        for key in expired_keys:
            del self.analysis_cache[key]
        
        # Enforce max cache size by removing oldest entries
        if len(self.analysis_cache) > self.max_cache_size:
            # Sort by timestamp and remove oldest
            sorted_items = sorted(
                self.analysis_cache.items(),
                key=lambda x: x[1].get('timestamp', 0)
            )
            to_remove = len(self.analysis_cache) - self.max_cache_size
            for key, _ in sorted_items[:to_remove]:
                del self.analysis_cache[key]
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache performance statistics"""
        total_requests = self._cache_hits + self._cache_misses
        hit_rate = (self._cache_hits / total_requests * 100) if total_requests > 0 else 0
        return {
            'cache_size': len(self.analysis_cache),
            'cache_hits': self._cache_hits,
            'cache_misses': self._cache_misses,
            'hit_rate': f"{hit_rate:.2f}%",
            'total_requests': total_requests
        }

    async def run_institutional_analysis(self, symbol: str, market_data: MarketData,
                                       ws_orderbooks: Dict = None) -> Optional[InstitutionalMetrics]:
        """Run complete institutional analysis for a symbol with optimized caching"""
        try:
            # Check cache first with improved key generation
            cache_key = f"{symbol}_{int(market_data.price * 100000) if market_data.price else 0}"
            current_time = time.time()
            
            if cache_key in self.analysis_cache:
                cached = self.analysis_cache[cache_key]
                if current_time - cached['timestamp'] < self.cache_ttl:
                    self._cache_hits += 1
                    return cached['metrics']
            
            self._cache_misses += 1
            
            # Create metrics object
            metrics = InstitutionalMetrics(symbol=symbol, timestamp=current_time)

            # Run all analysis components
            metrics.liquidity_score = self.calculate_liquidity_score(market_data)
            metrics.execution_score = self.calculate_execution_quality(market_data)
            metrics.microstructure_score = self.calculate_microstructure_score(market_data)
            metrics.volatility_score = self.calculate_volatility_score(market_data)
            metrics.momentum_score = self.calculate_momentum_score(market_data)
            metrics.risk_score = self.calculate_risk_score(market_data)

            # Advanced analysis
            metrics.order_flow_imbalance = self.calculate_order_flow_imbalance(market_data)
            metrics.liquidation_cascade = self.calculate_liquidation_cascade(market_data)
            metrics.mean_reversion = self.calculate_mean_reversion(market_data)

            # Tick size analysis
            if market_data.orderbook:
                metrics.tick_size_pct, metrics.tick_size_score = self.analyze_tick_size(market_data)

            # L2 Orderbook analysis
            if ws_orderbooks and symbol in ws_orderbooks:
                l2_metrics = self.analyze_l2_orderbook(ws_orderbooks[symbol])
                metrics.bid_ask_spread = l2_metrics['spread']
                metrics.orderbook_depth = l2_metrics['depth']
                metrics.orderbook_imbalance = l2_metrics['imbalance']

            # Calculate composite score
            # Use ULTRA_REGULAR_WEIGHTS for consistency
            from ..strategies.citadel_ultra_scorer import ULTRA_REGULAR_WEIGHTS
            weights = {k: v / 100.0 for k, v in ULTRA_REGULAR_WEIGHTS.items()}
            # Add advanced metrics with zero weight (can be activated in specialized modes)
            weights.update({
                'order_flow_imbalance': 0.0,
                'liquidation_cascade': 0.0,
                'mean_reversion': 0.0
            })

            base_score = (
                metrics.liquidity_score * weights['liquidity'] +
                metrics.execution_score * weights['execution'] +
                metrics.microstructure_score * weights['microstructure'] +
                metrics.volatility_score * weights['volatility'] +
                metrics.momentum_score * weights['momentum'] +
                metrics.risk_score * weights['risk']
            )

            advanced_bonus = (
                metrics.order_flow_imbalance * weights['order_flow_imbalance'] +
                metrics.liquidation_cascade * weights['liquidation_cascade'] +
                metrics.mean_reversion * weights['mean_reversion']
            )

            metrics.composite_score = base_score + advanced_bonus

            # Generate trading signals
            metrics.confidence, metrics.recommended_action, metrics.signals = self.generate_signals(metrics)

            # Position sizing and risk management
            metrics.position_size_pct, metrics.leverage_suggestion = self.calculate_position_sizing(metrics)
            metrics.stop_loss_pct, metrics.take_profit_pct = self.calculate_risk_levels(metrics)

            # Cache results
            self.analysis_cache[cache_key] = {
                'metrics': metrics,
                'timestamp': time.time()
            }

            # Store in main scores dict
            self.institutional_scores[symbol] = metrics

            return metrics

        except Exception as e:
            debug.error(f"❌ Institutional analysis failed for {symbol}: {e}")
            return None
    
    async def run_batch_analysis(
        self,
        symbols_data: Dict[str, MarketData],
        ws_orderbooks: Dict = None
    ) -> Dict[str, Optional[InstitutionalMetrics]]:
        """
        Run institutional analysis for multiple symbols concurrently.
        
        This is significantly faster than running analyses sequentially.
        
        Args:
            symbols_data: Dict mapping symbols to their market data
            ws_orderbooks: Optional websocket orderbook data
            
        Returns:
            Dict mapping symbols to their metrics
        """
        try:
            # Create tasks for all symbols
            tasks = []
            symbols = []
            
            for symbol, market_data in symbols_data.items():
                task = self.run_institutional_analysis(symbol, market_data, ws_orderbooks)
                tasks.append(task)
                symbols.append(symbol)
            
            # Run all analyses concurrently
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Build results dict
            metrics_dict = {}
            for symbol, result in zip(symbols, results):
                if isinstance(result, Exception):
                    debug.error(f"Batch analysis failed for {symbol}: {result}")
                    metrics_dict[symbol] = None
                else:
                    metrics_dict[symbol] = result
            
            return metrics_dict
            
        except Exception as e:
            debug.error(f"❌ Batch analysis failed: {e}")
            return {}

    def calculate_liquidity_score(self, market_data: MarketData) -> float:
        """Calculate liquidity score (0-1)"""
        try:
            volume_24h = market_data.volume_24h or 0
            price = market_data.price or 0

            if price <= 0:
                return 0.0

            # Volume in USD
            volume_usd = volume_24h * price

            # Liquidity scoring based on volume
            if volume_usd >= 10000000:  # $10M+
                return 1.0
            elif volume_usd >= 5000000:  # $5M+
                return 0.9
            elif volume_usd >= 1000000:  # $1M+
                return 0.8
            elif volume_usd >= 500000:   # $500K+
                return 0.7
            elif volume_usd >= 100000:   # $100K+
                return 0.5
            elif volume_usd >= 50000:    # $50K+
                return 0.3
            else:
                return 0.1

        except Exception as e:
            debug.warning(f"Liquidity score calculation failed: {e}")
            return 0.5

    def calculate_execution_quality(self, market_data: MarketData) -> float:
        """Calculate execution quality score (0-1)"""
        try:
            if not market_data.orderbook:
                return 0.5

            bids = market_data.orderbook.get('bids', [])
            asks = market_data.orderbook.get('asks', [])

            if not bids or not asks:
                return 0.5

            # Spread analysis
            best_bid = float(bids[0][0]) if bids else 0
            best_ask = float(asks[0][0]) if asks else 0

            if best_bid <= 0 or best_ask <= 0:
                return 0.5

            spread_pct = (best_ask - best_bid) / best_bid

            # Depth analysis - vectorized with institutional depth (top 50 levels)
            import numpy as np
            bid_sizes = np.array([float(bid[1]) for bid in bids[:50]])
            ask_sizes = np.array([float(ask[1]) for ask in asks[:50]])
            bid_depth = np.sum(bid_sizes)  # Top 50 levels for institutional analysis
            ask_depth = np.sum(ask_sizes)  # Top 50 levels for institutional analysis
            total_depth = bid_depth + ask_depth

            # Score based on spread and depth
            spread_score = max(0, 1 - (spread_pct * 100))  # Tighter spread = higher score
            depth_score = min(1.0, total_depth / 1000)     # More depth = higher score

            return (spread_score * 0.6) + (depth_score * 0.4)

        except Exception as e:
            debug.warning(f"Execution quality calculation failed: {e}")
            return 0.5

    def calculate_microstructure_score(self, market_data: MarketData) -> float:
        """Calculate market microstructure score (0-1)"""
        try:
            if not market_data.orderbook:
                return 0.5

            bids = market_data.orderbook.get('bids', [])
            asks = market_data.orderbook.get('asks', [])

            if len(bids) < 3 or len(asks) < 3:
                return 0.5

            # Analyze order book shape - vectorized with institutional depth (top 50 levels)
            import numpy as np
            bid_sizes = np.array([float(bid[1]) for bid in bids[:50]])
            ask_sizes = np.array([float(ask[1]) for ask in asks[:50]])

            # Calculate concentration (how much liquidity is in top levels)
            total_bid_liquidity = np.sum(bid_sizes)
            total_ask_liquidity = np.sum(ask_sizes)

            if total_bid_liquidity == 0 or total_ask_liquidity == 0:
                return 0.5

            top_bid_pct = np.sum(bid_sizes[:3]) / total_bid_liquidity
            top_ask_pct = np.sum(ask_sizes[:3]) / total_ask_liquidity

            # Lower concentration = better microstructure (more distributed liquidity)
            concentration_score = 1 - ((top_bid_pct + top_ask_pct) / 2)

            return concentration_score

        except Exception as e:
            debug.warning(f"Microstructure calculation failed: {e}")
            return 0.5

    def calculate_volatility_score(self, market_data: MarketData) -> float:
        """Calculate volatility score (0-1)"""
        try:
            if not market_data.price_history or len(market_data.price_history) < 10:
                return 0.5

            # Vectorized volatility calculation with numpy
            import numpy as np
            prices = np.array(market_data.price_history[-100:])  # Last 100 candles

            # Calculate returns - vectorized
            prev_prices = prices[:-1]
            curr_prices = prices[1:]
            
            # Filter out zero prices
            valid_mask = prev_prices > 0
            if not np.any(valid_mask):
                return 0.5
            
            returns = np.abs((curr_prices[valid_mask] - prev_prices[valid_mask]) / prev_prices[valid_mask])

            if len(returns) == 0:
                return 0.5

            # Calculate volatility metrics
            avg_volatility = float(np.mean(returns))
            std_volatility = float(np.std(returns)) if len(returns) > 1 else 0

            # Score based on volatility (moderate volatility is preferred)
            if avg_volatility <= 0.005:  # Very low volatility (≤0.5%)
                return 0.3  # Too stable, limited opportunity
            elif avg_volatility <= 0.02:  # Moderate volatility (≤2%)
                return 1.0  # Ideal for scalping
            elif avg_volatility <= 0.05:  # High volatility (≤5%)
                return 0.7  # Acceptable but risky
            else:  # Very high volatility (>5%)
                return 0.4  # Too volatile, high risk

        except Exception as e:
            debug.warning(f"Volatility calculation failed: {e}")
            return 0.5

    def calculate_momentum_score(self, market_data: MarketData) -> float:
        """Calculate momentum score (0-1)"""
        try:
            if not market_data.price_history or len(market_data.price_history) < 20:
                return 0.5

            prices = market_data.price_history[-50:]  # Last 50 candles

            # Simple momentum calculation (recent trend strength)
            short_trend = (prices[-1] - prices[-5]) / prices[-5] if prices[-5] > 0 else 0
            medium_trend = (prices[-1] - prices[-20]) / prices[-20] if prices[-20] > 0 else 0

            # Score based on trend alignment and strength
            if abs(short_trend) < 0.01:  # Very weak momentum
                return 0.5
            elif short_trend * medium_trend > 0:  # Consistent trend direction
                momentum_strength = abs(short_trend + medium_trend) / 2
                return min(1.0, momentum_strength * 10)  # Scale to 0-1
            else:  # Conflicting trends
                return 0.3

        except Exception as e:
            debug.warning(f"Momentum calculation failed: {e}")
            return 0.5

    def calculate_risk_score(self, market_data: MarketData) -> float:
        """Calculate risk score (0-1, higher = lower risk)"""
        try:
            # Simple risk assessment based on price stability and liquidity
            volatility = self.calculate_volatility_score(market_data)
            liquidity = self.calculate_liquidity_score(market_data)

            # Lower volatility + higher liquidity = lower risk
            risk_score = (liquidity * 0.7) + ((1 - volatility) * 0.3)

            return risk_score

        except Exception as e:
            debug.warning(f"Risk calculation failed: {e}")
            return 0.5

    def calculate_order_flow_imbalance(self, market_data: MarketData) -> float:
        """Calculate order flow imbalance (advanced metric)"""
        try:
            if not market_data.recent_trades or len(market_data.recent_trades) < 10:
                return 0.5

            # Analyze recent trade direction - vectorized
            import numpy as np
            sizes = np.array([t.get('size', 0) for t in market_data.recent_trades])
            sides = np.array([1 if t.get('side', '').lower() == 'buy' else -1 
                            for t in market_data.recent_trades])
            
            buy_volume = np.sum(sizes[sides == 1])
            sell_volume = np.sum(sizes[sides == -1])

            total_volume = buy_volume + sell_volume
            if total_volume == 0:
                return 0.5

            # Calculate imbalance (-1 to 1, where 1 = strong buying pressure)
            imbalance = (buy_volume - sell_volume) / total_volume

            # Convert to 0-1 scale for scoring
            return float((imbalance + 1) / 2)

        except Exception as e:
            debug.warning(f"Order flow imbalance calculation failed: {e}")
            return 0.5

    def calculate_liquidation_cascade(self, market_data: MarketData) -> float:
        """Calculate liquidation cascade risk (advanced metric)"""
        try:
            # This would analyze order book for potential liquidation cascades
            # Simplified version based on order book concentration
            if not market_data.orderbook:
                return 0.5

            bids = market_data.orderbook.get('bids', [])
            asks = market_data.orderbook.get('asks', [])

            if not bids or not asks:
                return 0.5

            # Check for large orders at round numbers (potential liquidation levels)
            # This is a simplified heuristic - vectorized with institutional depth (top 20 levels)
            import numpy as np
            bid_sizes = np.array([float(bid[1]) for bid in bids[:20]])
            ask_sizes = np.array([float(ask[1]) for ask in asks[:20]])

            max_bid_size = np.max(bid_sizes) if len(bid_sizes) > 0 else 0
            max_ask_size = np.max(ask_sizes) if len(ask_sizes) > 0 else 0

            total_top_liquidity = np.sum(bid_sizes[:5]) + np.sum(ask_sizes[:5])

            if total_top_liquidity == 0:
                return 0.5

            # Higher concentration of liquidity in top levels = higher cascade risk
            concentration_risk = (max_bid_size + max_ask_size) / total_top_liquidity

            # Lower concentration risk = higher score (safer)
            return float(1 - min(1.0, concentration_risk))

        except Exception as e:
            debug.warning(f"Liquidation cascade calculation failed: {e}")
            return 0.5

    def calculate_mean_reversion(self, market_data: MarketData) -> float:
        """Calculate mean reversion potential (advanced metric)"""
        try:
            if not market_data.price_history or len(market_data.price_history) < 50:
                return 0.5

            prices = market_data.price_history[-50:]

            # Calculate distance from moving average
            ma_20 = statistics.mean(prices[-20:])
            current_price = prices[-1]

            deviation = abs(current_price - ma_20) / ma_20

            # Score based on deviation (moderate deviation = good reversion opportunity)
            if deviation <= 0.02:  # Very close to MA
                return 0.6  # Limited reversion opportunity
            elif deviation <= 0.05:  # Moderate deviation
                return 1.0  # Good reversion opportunity
            elif deviation <= 0.10:  # Large deviation
                return 0.8  # Still good but less reliable
            else:  # Extreme deviation
                return 0.4  # Risky, potential trend continuation

        except Exception as e:
            debug.warning(f"Mean reversion calculation failed: {e}")
            return 0.5

    def analyze_tick_size(self, market_data: MarketData) -> Tuple[float, float]:
        """Analyze tick size efficiency"""
        try:
            if not market_data.orderbook:
                return 0.0005, 0.7  # Default moderate values

            bids = market_data.orderbook.get('bids', [])
            asks = market_data.orderbook.get('asks', [])

            if not bids or not asks or len(bids) < 3 or len(asks) < 3:
                return 0.0005, 0.7

            # Calculate tick sizes - vectorized
            import numpy as np
            bid_prices = np.array([float(bid[0]) for bid in bids[:5] 
                                 if isinstance(bid, list) and len(bid) > 0])
            ask_prices = np.array([float(ask[0]) for ask in asks[:5] 
                                 if isinstance(ask, list) and len(ask) > 0])
            
            price_levels = np.concatenate([bid_prices, ask_prices])

            if len(price_levels) < 6:
                return 0.0005, 0.7

            price_levels = np.sort(price_levels)
            tick_diffs = np.diff(price_levels)
            tick_sizes = tick_diffs[tick_diffs > 0]

            if not tick_sizes:
                return 0.0005, 0.7

            avg_tick_size = float(np.mean(tick_sizes))
            current_price = float(market_data.price) if market_data.price else 50000.0

            if current_price > 0:
                avg_tick_pct = avg_tick_size / current_price

                # Score based on tick size percentage
                if avg_tick_pct <= 0.0001:  # Very tight ticks (≤0.01%)
                    tick_score = 1.0
                elif avg_tick_pct <= 0.0005:  # Tight ticks (≤0.05%)
                    tick_score = 0.95
                elif avg_tick_pct <= 0.001:  # Good ticks (≤0.1%)
                    tick_score = 0.85
                elif avg_tick_pct <= 0.005:  # Moderate ticks (≤0.5%)
                    tick_score = 0.7
                elif avg_tick_pct <= 0.01:  # Wide ticks (≤1%)
                    tick_score = 0.5
                else:  # Very wide ticks (>1%)
                    tick_score = 0.3

                return avg_tick_pct, tick_score

            return 0.0005, 0.7

        except Exception as e:
            debug.warning(f"Tick size analysis failed: {e}")
            return 0.0005, 0.7

    def analyze_l2_orderbook(self, orderbook_data: Dict) -> Dict[str, float]:
        """Analyze L2 orderbook metrics"""
        try:
            bids = orderbook_data.get('bids', [])
            asks = orderbook_data.get('asks', [])

            if not bids or not asks:
                return {'spread': 0.01, 'depth': 0, 'imbalance': 0.5}

            # Bid-ask spread
            best_bid = float(bids[0][0]) if bids else 0
            best_ask = float(asks[0][0]) if asks else 0

            if best_bid > 0 and best_ask > 0:
                spread = (best_ask - best_bid) / best_bid
            else:
                spread = 0.01

            # Orderbook depth (total volume in top 10 levels) - vectorized
            import numpy as np
            bid_volumes = np.array([float(bid[1]) for bid in bids[:10] if len(bid) > 1])
            ask_volumes = np.array([float(ask[1]) for ask in asks[:10] if len(ask) > 1])
            bid_depth = np.sum(bid_volumes) if len(bid_volumes) > 0 else 0
            ask_depth = np.sum(ask_volumes) if len(ask_volumes) > 0 else 0
            total_depth = bid_depth + ask_depth

            # Orderbook imbalance
            if total_depth > 0:
                imbalance = (bid_depth - ask_depth) / total_depth
                imbalance = (imbalance + 1) / 2  # Convert to 0-1 scale
            else:
                imbalance = 0.5

            return {
                'spread': spread,
                'depth': total_depth,
                'imbalance': imbalance
            }

        except Exception as e:
            debug.warning(f"L2 orderbook analysis failed: {e}")
            return {'spread': 0.01, 'depth': 0, 'imbalance': 0.5}

    def generate_signals(self, metrics: InstitutionalMetrics) -> Tuple[float, str, List[Dict]]:
        """Generate trading signals based on analysis"""
        try:
            signals = []
            confidence = metrics.composite_score

            # Determine action based on composite score
            if confidence >= 0.65:  # High confidence
                action = "long"
                signals.append({
                    'type': 'entry',
                    'direction': 'long',
                    'confidence': confidence,
                    'reason': 'High composite score indicates strong bullish setup'
                })
            elif confidence <= 0.22:  # High confidence for short
                action = "short"
                signals.append({
                    'type': 'entry',
                    'direction': 'short',
                    'confidence': 1 - confidence,
                    'reason': 'Low composite score indicates strong bearish setup'
                })
            else:
                action = "hold"
                signals.append({
                    'type': 'hold',
                    'confidence': 0.5,
                    'reason': 'Neutral conditions, wait for clearer setup'
                })

            return confidence, action, signals

        except Exception as e:
            debug.error(f"Signal generation failed: {e}")
            return 0.5, "hold", []

    def calculate_position_sizing(self, metrics: InstitutionalMetrics) -> Tuple[float, int]:
        """Calculate position sizing and leverage"""
        try:
            confidence = metrics.composite_score

            # Base position size on confidence
            if confidence >= 0.8:
                position_pct = 0.05  # 5% of capital
                leverage = 50
            elif confidence >= 0.7:
                position_pct = 0.03  # 3% of capital
                leverage = 40
            elif confidence >= 0.6:
                position_pct = 0.02  # 2% of capital
                leverage = 30
            else:
                position_pct = 0.01  # 1% of capital
                leverage = 20

            return position_pct, leverage

        except Exception as e:
            debug.error(f"Position sizing calculation failed: {e}")
            return 0.01, 25

    def calculate_risk_levels(self, metrics: InstitutionalMetrics) -> Tuple[float, float]:
        """Calculate stop loss and take profit levels"""
        try:
            volatility = metrics.volatility_score

            # Adjust risk levels based on volatility
            if volatility >= 0.8:  # High volatility
                stop_loss_pct = 0.02  # 2% stop loss
                take_profit_pct = 0.04  # 4% take profit
            elif volatility >= 0.6:  # Moderate volatility
                stop_loss_pct = 0.015  # 1.5% stop loss
                take_profit_pct = 0.03  # 3% take profit
            else:  # Low volatility
                stop_loss_pct = 0.01  # 1% stop loss
                take_profit_pct = 0.02  # 2% take profit

            return stop_loss_pct, take_profit_pct

        except Exception as e:
            debug.error(f"Risk level calculation failed: {e}")
            return 0.015, 0.03
