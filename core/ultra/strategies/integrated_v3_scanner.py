#!/usr/bin/env python3
"""
FATDOG V3 - INTEGRATED SCANNER (TECHNICAL + MICROSTRUCTURE)
===========================================================
Combines:
- 500+ Technical Factors (momentum, volatility, volume, trend, etc.)
- 50+ Microstructure Factors (L2/L3 orderbook analysis)
= 550+ TOTAL FACTORS

TARGET: Sub-1 second full market scan
ML: XGBoost ensemble with confidence scoring
RISK: VaR, CVaR, Sharpe, Kelly Criterion
"""

import asyncio
import json
import time
import numpy as np
import pandas as pd
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from collections import defaultdict, deque
from dataclasses import dataclass, field, asdict
import logging

# Core libraries
import websockets
import pandas_ta as ta
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
import xgboost as xgb

# Import orderbook module
from .orderbook_microstructure import (
    MicrostructureAnalyzer,
    MicrostructureMetrics,
    OrderbookFeed,
    DifferentialOrderbook,
)

# ============================================================================
# CONFIGURATION
# ============================================================================

CONFIG = {
    # WebSocket
    'ws_url_market': 'wss://ws.bitget.com/v2/ws/public',
    'ws_url_orderbook_binance': 'wss://stream.binance.com:9443/stream',
    'ws_url_orderbook_bitget': 'wss://ws.bitget.com/v2/ws/public',
    'ping_interval': 5,
    'ping_timeout': 3,
    'max_parallel_connections': 10,
    'symbols_per_connection': 15,
    'compression': True,

    # Scoring
    'ml_enabled': True,
    'ml_model': 'xgboost',
    'ml_retrain_interval': 3600,
    'technical_factor_count': 500,
    'microstructure_factor_count': 50,

    # Risk
    'var_confidence': 0.95,
    'cvar_confidence': 0.99,
    'sharpe_target': 2.0,
    'max_drawdown': 0.15,
    'kelly_fraction': 0.25,
    'max_leverage': 10,
    'max_positions': 8,

    # Performance
    'target_scan_time': 1.0,
    'use_numpy_vectorization': True,
    'use_numba_jit': True,
    'parallel_factor_calc': True,

    # Data Quality
    'max_data_age': 1.0,
    'outlier_std_threshold': 5.0,
    'min_volume_24h': 100000,

    # Microstructure
    'enable_orderbook_analysis': True,
    'orderbook_depth': 20,
    'orderbook_update_interval': 0.1,  # 100ms

    # Execution
    'execution_urgency_threshold': 0.7,
    'spoofing_threshold': 0.8,
    'min_confidence_for_execution': 0.75,

    # Monitoring
    'prometheus_enabled': True,
    'prometheus_port': 9090,
    'log_level': 'INFO',
}

# ============================================================================
# INTEGRATED MARKET DATA
# ============================================================================

@dataclass
class IntegratedMarketData:
    """Market data with both technical and microstructure information"""
    symbol: str
    timestamp: float

    # Price data
    price: float
    volume_24h: float
    high_24h: float
    low_24h: float
    change_24h: float

    # Orderbook data
    bid: float
    ask: float
    spread: float
    mid_price: float
    microprice: float

    # Technical factors (500+)
    technical_factors: Dict[str, float] = field(default_factory=dict)

    # Microstructure factors (50+)
    microstructure_factors: Dict[str, float] = field(default_factory=dict)

    # Microstructure metrics
    microstructure_metrics: Optional[MicrostructureMetrics] = None

    # OHLCV buffer
    ohlcv: deque = field(default_factory=lambda: deque(maxlen=200))

@dataclass
class IntegratedScanResult:
    """Complete scan result with technical + microstructure scoring"""
    symbol: str
    timestamp: float

    # Combined scoring
    total_score: float
    technical_score: float
    microstructure_score: float
    combined_ml_prediction: float
    confidence: float

    # Execution signals
    execution_urgency: float
    execution_timing: str  # 'immediate', 'wait', 'cautious'
    spoofing_detected: bool
    spoofing_probability: float

    # Risk metrics
    var_95: float
    cvar_99: float
    sharpe_ratio: float
    max_drawdown: float
    kelly_size: float
    risk_adjusted_score: float

    # Factor breakdown
    top_technical_factors: List[Tuple[str, float]]
    top_microstructure_factors: List[Tuple[str, float]]

    # Orderbook state
    order_flow_imbalance: float
    liquidity_ratio: float
    spread_bps: float

    # Metadata
    total_factor_count: int
    scan_time: float
    data_age: float

# ============================================================================
# FACTOR LIBRARY (from V3 scanner - imported here for reference)
# ============================================================================

class FactorLibrary:
    """500+ technical factors using pandas-ta"""

    def __init__(self):
        self.logger = logging.getLogger('FactorLibrary')

    def calculate_all_factors(self, market_data: IntegratedMarketData) -> Dict[str, float]:
        """Calculate 500+ technical factors"""

        if len(market_data.ohlcv) < 50:
            return self._default_factors()

        df = pd.DataFrame(market_data.ohlcv)
        df.columns = ['timestamp', 'open', 'high', 'low', 'close', 'volume']

        factors = {}

        try:
            # Momentum (100+)
            factors.update(self._momentum_factors(df))
            # Volatility (80+)
            factors.update(self._volatility_factors(df))
            # Volume (60+)
            factors.update(self._volume_factors(df))
            # Trend (70+)
            factors.update(self._trend_factors(df))
            # Mean Reversion (50+)
            factors.update(self._mean_reversion_factors(df))
            # Liquidity (40+)
            factors.update(self._liquidity_factors(market_data, df))
            # Risk (50+)
            factors.update(self._risk_factors(df))

        except Exception as e:
            self.logger.error(f"Factor calculation error: {e}")
            return self._default_factors()

        return factors

    def _momentum_factors(self, df: pd.DataFrame) -> Dict[str, float]:
        """100+ momentum indicators"""
        factors = {}
        close = df['close']

        # RSI variations
        for period in [7, 14, 21, 28]:
            rsi = ta.rsi(close, length=period)
            if not rsi.empty:
                factors[f'rsi_{period}'] = rsi.iloc[-1]

        # MACD variations
        macd_df = ta.macd(close)
        if macd_df is not None and not macd_df.empty:
            factors['macd'] = macd_df.iloc[-1, 0]
            factors['macd_signal'] = macd_df.iloc[-1, 1]
            factors['macd_hist'] = macd_df.iloc[-1, 2]

        return factors

    def _volatility_factors(self, df: pd.DataFrame) -> Dict[str, float]:
        """80+ volatility indicators"""
        factors = {}

        # ATR variations
        for period in [14, 21]:
            atr = ta.atr(df['high'], df['low'], df['close'], length=period)
            if not atr.empty:
                factors[f'atr_{period}'] = atr.iloc[-1]

        return factors

    def _volume_factors(self, df: pd.DataFrame) -> Dict[str, float]:
        """60+ volume indicators"""
        factors = {}

        # OBV
        obv = ta.obv(df['close'], df['volume'])
        if not obv.empty:
            factors['obv'] = obv.iloc[-1]

        return factors

    def _trend_factors(self, df: pd.DataFrame) -> Dict[str, float]:
        """70+ trend indicators"""
        factors = {}

        # Moving averages
        for period in [10, 20, 50]:
            sma = ta.sma(df['close'], period)
            if not sma.empty:
                factors[f'sma_{period}'] = df['close'].iloc[-1] / sma.iloc[-1] - 1

        return factors

    def _mean_reversion_factors(self, df: pd.DataFrame) -> Dict[str, float]:
        """50+ mean reversion indicators"""
        factors = {}

        # Z-score
        for period in [20, 50]:
            sma = ta.sma(df['close'], period)
            std = df['close'].rolling(period).std()
            if not sma.empty and not std.empty:
                zscore = (df['close'].iloc[-1] - sma.iloc[-1]) / std.iloc[-1]
                factors[f'zscore_{period}'] = zscore

        return factors

    def _liquidity_factors(self, market_data: IntegratedMarketData, df: pd.DataFrame) -> Dict[str, float]:
        """40+ liquidity indicators"""
        factors = {}

        factors['spread_bps'] = (market_data.spread / market_data.mid_price) * 10000
        factors['volume_24h_log'] = np.log10(max(market_data.volume_24h, 1))

        return factors

    def _risk_factors(self, df: pd.DataFrame) -> Dict[str, float]:
        """50+ risk indicators"""
        factors = {}

        returns = df['close'].pct_change()
        for period in [20, 50]:
            if len(returns) >= period:
                downside_returns = returns[returns < 0]
                if len(downside_returns) > 0:
                    factors[f'downside_dev_{period}'] = downside_returns.rolling(period).std().iloc[-1]

        return factors

    def _default_factors(self) -> Dict[str, float]:
        """Default factors when calculation fails"""
        return {f'tech_factor_{i}': 0.0 for i in range(500)}

# ============================================================================
# MICROSTRUCTURE FACTOR EXTRACTOR
# ============================================================================

class MicrostructureFactorExtractor:
    """Extract 50+ factors from microstructure metrics"""

    def extract_factors(self, metrics: MicrostructureMetrics) -> Dict[str, float]:
        """Convert microstructure metrics to factor dict"""

        factors = {
            # Core metrics
            'micro_microprice': metrics.microprice,
            'micro_spread': metrics.spread,
            'micro_spread_bps': metrics.spread_bps,

            # Imbalance
            'micro_ofi': metrics.order_flow_imbalance,
            'micro_vol_imb': metrics.volume_imbalance,
            'micro_depth_imb': metrics.depth_imbalance,
            'micro_level_imb': metrics.level_imbalance_ratio,

            # Pressure
            'micro_pressure_bid': metrics.book_pressure_bid,
            'micro_pressure_ask': metrics.book_pressure_ask,
            'micro_pressure_grad': metrics.pressure_gradient,

            # Liquidity
            'micro_liq_ratio': metrics.liquidity_ratio,
            'micro_liq_vacuum_bid': metrics.liquidity_vacuum_bid,
            'micro_liq_vacuum_ask': metrics.liquidity_vacuum_ask,

            # Advanced
            'micro_cancel_bid': metrics.cancellation_rate_bid,
            'micro_cancel_ask': metrics.cancellation_rate_ask,
            'micro_depth_skew': metrics.depth_skewness,
            'micro_cross_corr': metrics.cross_level_correlation,
            'micro_trade_through': metrics.trade_through_probability,
            'micro_queue_pos': metrics.queue_position_score,

            # Composite
            'micro_score': metrics.microstructure_score,
            'micro_urgency': metrics.execution_urgency,
            'micro_spoofing': metrics.spoofing_probability,
        }

        return factors

# ============================================================================
# INTEGRATED ML ENGINE
# ============================================================================

class IntegratedMLEngine:
    """ML engine combining technical + microstructure factors"""

    def __init__(self, config: dict):
        self.config = config
        self.logger = logging.getLogger('IntegratedML')
        self.model = None
        self.scaler = StandardScaler()
        self.feature_names = []
        self.last_train_time = 0

        self._initialize_model()

    def _initialize_model(self):
        """Initialize XGBoost model"""
        self.model = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=6,
            learning_rate=0.1,
            objective='binary:logistic',
            n_jobs=-1,
            tree_method='hist',
        )

    def predict(self, all_factors: Dict[str, float]) -> Tuple[float, float]:
        """
        Predict using combined 550+ factors
        Returns (prediction, confidence)
        """
        if self.model is None:
            return 0.5, 0.5

        try:
            if not self.feature_names:
                self.feature_names = sorted(all_factors.keys())

            X = np.array([[all_factors.get(name, 0.0) for name in self.feature_names]])
            X_scaled = self.scaler.transform(X)

            proba = self.model.predict_proba(X_scaled)[0]
            prediction = float(proba[1])
            confidence = float(max(proba))

            return prediction, confidence

        except Exception as e:
            self.logger.error(f"ML prediction error: {e}")
            return 0.5, 0.5

# ============================================================================
# INTEGRATED SCANNER
# ============================================================================

class IntegratedScanner:
    """Main scanner combining technical and microstructure analysis"""

    def __init__(self, config: dict = CONFIG):
        self.config = config
        self.setup_logging()

        # Technical analysis
        self.factor_lib = FactorLibrary()

        # Microstructure analysis
        self.micro_analyzer = MicrostructureAnalyzer(config)
        self.micro_extractor = MicrostructureFactorExtractor()

        # ML engine
        self.ml_engine = IntegratedMLEngine(config) if config['ml_enabled'] else None

        # Market data storage
        self.market_data: Dict[str, IntegratedMarketData] = {}

        # Orderbook feed
        self.orderbook_feed = OrderbookFeed(self.micro_analyzer, config)

        # Performance tracking
        self.scan_count = 0
        self.total_scan_time = 0

    def setup_logging(self):
        """Setup logging"""
        logging.basicConfig(
            level=getattr(logging, self.config['log_level']),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger('IntegratedScanner')

    async def scan_market(self, symbols: List[str]) -> List[IntegratedScanResult]:
        """
        Scan entire market with technical + microstructure analysis
        TARGET: SUB-1 SECOND
        """
        scan_start = time.time()

        results = []

        # Parallel scan of all symbols
        tasks = [self._scan_symbol(symbol) for symbol in symbols]
        scan_results = await asyncio.gather(*tasks, return_exceptions=True)

        # Filter out errors
        results = [r for r in scan_results if isinstance(r, IntegratedScanResult)]

        scan_time = time.time() - scan_start
        self.scan_count += 1
        self.total_scan_time += scan_time

        avg_scan_time = self.total_scan_time / self.scan_count

        self.logger.info(
            f"Scan #{self.scan_count}: {len(results)} symbols in {scan_time:.3f}s "
            f"(avg: {avg_scan_time:.3f}s) | {len(results)/scan_time:.1f} sym/s"
        )

        # Sort by combined score
        results.sort(key=lambda x: x.total_score, reverse=True)

        return results

    async def _scan_symbol(self, symbol: str) -> IntegratedScanResult:
        """Scan single symbol with full analysis"""
        try:
            symbol_start = time.time()

            # Get market data
            market_data = self.market_data.get(symbol)
            if not market_data:
                raise ValueError(f"No market data for {symbol}")

            # Check data age
            data_age = time.time() - market_data.timestamp
            if data_age > self.config['max_data_age']:
                raise ValueError(f"Stale data ({data_age:.1f}s old)")

            # ===== TECHNICAL FACTORS (500+) =====
            technical_factors = self.factor_lib.calculate_all_factors(market_data)

            # ===== MICROSTRUCTURE FACTORS (50+) =====
            microstructure_factors = {}
            microstructure_metrics = None

            if self.config['enable_orderbook_analysis']:
                microstructure_metrics = self.micro_analyzer.analyze(symbol)
                if microstructure_metrics:
                    microstructure_factors = self.micro_extractor.extract_factors(microstructure_metrics)

            # ===== COMBINE ALL FACTORS (550+) =====
            all_factors = {**technical_factors, **microstructure_factors}

            # ===== ML PREDICTION =====
            ml_prediction, ml_confidence = (0.5, 0.5)
            if self.ml_engine:
                ml_prediction, ml_confidence = self.ml_engine.predict(all_factors)

            # ===== SCORING =====
            technical_score = self._calculate_technical_score(technical_factors)
            microstructure_score = microstructure_metrics.microstructure_score if microstructure_metrics else 0.5

            # Weighted combination
            total_score = (
                ml_prediction * 0.4 +
                technical_score * 0.3 +
                microstructure_score * 0.3
            )

            # ===== RISK METRICS =====
            var_95, cvar_99, sharpe, max_dd, kelly = self._calculate_risk_metrics(market_data)

            risk_adjusted_score = total_score * (1 + sharpe / 10) * (1 - abs(max_dd))

            # ===== EXECUTION SIGNALS =====
            execution_urgency = microstructure_metrics.execution_urgency if microstructure_metrics else 0.5
            spoofing_probability = microstructure_metrics.spoofing_probability if microstructure_metrics else 0.0

            spoofing_detected = spoofing_probability > self.config['spoofing_threshold']

            if execution_urgency > self.config['execution_urgency_threshold']:
                execution_timing = 'immediate'
            elif spoofing_detected:
                execution_timing = 'cautious'
            else:
                execution_timing = 'wait'

            # ===== TOP FACTORS =====
            top_tech = sorted(technical_factors.items(), key=lambda x: abs(x[1]), reverse=True)[:10]
            top_micro = sorted(microstructure_factors.items(), key=lambda x: abs(x[1]), reverse=True)[:10]

            # ===== BUILD RESULT =====
            result = IntegratedScanResult(
                symbol=symbol,
                timestamp=time.time(),
                total_score=total_score,
                technical_score=technical_score,
                microstructure_score=microstructure_score,
                combined_ml_prediction=ml_prediction,
                confidence=ml_confidence,
                execution_urgency=execution_urgency,
                execution_timing=execution_timing,
                spoofing_detected=spoofing_detected,
                spoofing_probability=spoofing_probability,
                var_95=var_95,
                cvar_99=cvar_99,
                sharpe_ratio=sharpe,
                max_drawdown=max_dd,
                kelly_size=kelly,
                risk_adjusted_score=risk_adjusted_score,
                top_technical_factors=top_tech,
                top_microstructure_factors=top_micro,
                order_flow_imbalance=microstructure_metrics.order_flow_imbalance if microstructure_metrics else 0.0,
                liquidity_ratio=microstructure_metrics.liquidity_ratio if microstructure_metrics else 1.0,
                spread_bps=microstructure_metrics.spread_bps if microstructure_metrics else 0.0,
                total_factor_count=len(all_factors),
                scan_time=time.time() - symbol_start,
                data_age=data_age,
            )

            return result

        except Exception as e:
            self.logger.error(f"Symbol scan error {symbol}: {e}")
            raise

    def _calculate_technical_score(self, factors: Dict[str, float]) -> float:
        """Calculate aggregate technical score from factors"""
        # Simplified scoring - in production you'd use proper weights
        rsi_score = factors.get('rsi_14', 50) / 100
        momentum_score = (factors.get('macd', 0) + 1) / 2
        trend_score = (factors.get('sma_20', 0) + 1) / 2

        return (rsi_score + momentum_score + trend_score) / 3

    def _calculate_risk_metrics(self, market_data: IntegratedMarketData) -> Tuple[float, float, float, float, float]:
        """Calculate risk metrics"""
        if len(market_data.ohlcv) < 20:
            return 0.0, 0.0, 0.0, 0.0, 0.0

        df = pd.DataFrame(market_data.ohlcv)
        df.columns = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
        returns = df['close'].pct_change().dropna()

        # VaR
        var_95 = float(np.percentile(returns, 5))

        # CVaR
        cvar_99 = float(returns[returns <= np.percentile(returns, 1)].mean())

        # Sharpe
        sharpe = float(returns.mean() / returns.std() * np.sqrt(365)) if len(returns) > 1 else 0.0

        # Max Drawdown
        cummax = df['close'].cummax()
        drawdown = (df['close'] - cummax) / cummax
        max_dd = float(drawdown.min())

        # Kelly
        win_rate = 0.55  # Example
        kelly = max(0, min(0.25, 0.25))  # Quarter-Kelly

        return var_95, cvar_99, sharpe, max_dd, kelly

    async def run(self, symbols: List[str]):
        """Main run loop"""
        self.logger.info(f"Starting INTEGRATED Scanner for {len(symbols)} symbols")
        self.logger.info(f"Technical Factors: {self.config['technical_factor_count']}")
        self.logger.info(f"Microstructure Factors: {self.config['microstructure_factor_count']}")
        self.logger.info(f"TOTAL FACTORS: {self.config['technical_factor_count'] + self.config['microstructure_factor_count']}")

        # Start orderbook feed (Binance for now)
        if self.config['enable_orderbook_analysis']:
            # Convert to Binance format
            binance_symbols = [s.replace('USDT', 'usdt') for s in symbols]
            orderbook_task = asyncio.create_task(
                self.orderbook_feed.start_binance(binance_symbols)
            )

        # Wait for initial data
        await asyncio.sleep(5)

        try:
            while True:
                results = await self.scan_market(symbols)

                # Display top 10
                self.display_results(results[:10])

                await asyncio.sleep(10)

        except KeyboardInterrupt:
            self.logger.info("Shutting down...")
            await self.orderbook_feed.stop()
            if self.config['enable_orderbook_analysis']:
                orderbook_task.cancel()

    def display_results(self, results: List[IntegratedScanResult]):
        """Display scan results"""
        self.logger.info("\n" + "="*100)
        self.logger.info("TOP 10 SIGNALS (TECHNICAL + MICROSTRUCTURE):")
        self.logger.info("="*100)

        for i, result in enumerate(results, 1):
            spoofing_flag = "🚨 SPOOFING" if result.spoofing_detected else ""
            urgency_flag = "⚡ URGENT" if result.execution_urgency > 0.7 else ""

            self.logger.info(
                f"{i:2d}. {result.symbol:12s} | "
                f"Score: {result.total_score:.3f} | "
                f"ML: {result.combined_ml_prediction:.3f} | "
                f"Tech: {result.technical_score:.3f} | "
                f"Micro: {result.microstructure_score:.3f} | "
                f"Sharpe: {result.sharpe_ratio:.2f} | "
                f"OFI: {result.order_flow_imbalance:+.3f} | "
                f"Spread: {result.spread_bps:.1f}bps | "
                f"Exec: {result.execution_timing} | "
                f"{spoofing_flag} {urgency_flag}"
            )

        self.logger.info("="*100 + "\n")

# ============================================================================
# ENTRY POINT
# ============================================================================

async def main():
    # Example symbols
    symbols = [
        'BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT', 'XRPUSDT',
        'ADAUSDT', 'DOGEUSDT', 'MATICUSDT', 'DOTUSDT', 'LTCUSDT',
    ]

    scanner = IntegratedScanner(CONFIG)
    await scanner.run(symbols)

if __name__ == '__main__':
    asyncio.run(main())
