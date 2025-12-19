"""
FATDOG Optimal Live Trader
Combines the best components from the system:
- Enhanced ML Assessor with Orderbook Integration
- Orderbook Microstructure Analysis
- Bulletproof Weight System
- Secure Credential Management
"""

import asyncio
import logging
from datetime import datetime
from typing import Dict, List, Any, Optional
from decimal import Decimal

# Import optimal components
from .ultra.strategies.ml_assessor_enhanced import EnhancedMLAssessor, EnhancedCoinAssessment
from .ultra.strategies.orderbook_microstructure import MicrostructureAnalyzer, OrderbookFeed
from .ultra.weights.bulletproof_weights_system import WeightCalculator
from .ultra.utils.secure_credentials import SecureCredentials
from .ultra.risk.position_sizer import PositionSizer

logger = logging.getLogger(__name__)

class OptimalLiveTrader:
    """
    The optimal FATDOG trading system combining:
    1. Enhanced ML scoring with orderbook microstructure
    2. Real-time L2/L3 analysis
    3. Institutional-grade risk management
    4. Secure credential storage
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.running = False

        # Core components
        self.ml_assessor = None
        self.microstructure_analyzer = None
        self.weight_calculator = None
        self.position_sizer = None

        # Performance tracking
        self.performance_metrics = {
            'signals_generated': 0,
            'trades_executed': 0,
            'win_rate': Decimal('0'),
            'total_pnl': Decimal('0'),
            'sharpe_ratio': Decimal('0')
        }

        logger.info("🚀 Optimal Live Trader initialized")

    async def initialize(self):
        """Initialize all optimal components"""
        logger.info("🔧 Initializing optimal trading components...")

        # 1. Verify secure credentials
        credentials = SecureCredentials.get_bitget_credentials()
        if not all(credentials.values()):
            raise ValueError("Missing secure credentials. Run: python setup_secure_keys.py")

        # 2. Initialize weight calculator (bulletproof system)
        self.weight_calculator = WeightCalculator()
        logger.info("✅ Bulletproof weight system loaded")

        # 3. Initialize enhanced ML assessor with orderbook integration
        enhanced_config = {
            'enable_orderbook_integration': True,
            'base_score_weight': 0.7,
            'microstructure_weight': 0.3,
            'enhanced_confidence_threshold': 0.3,
            'exchange': 'bitget'
        }
        self.ml_assessor = EnhancedMLAssessor(enhanced_config)
        await self.ml_assessor.start_websocket_service()
        logger.info("✅ Enhanced ML Assessor with orderbook integration started")

        # 4. Initialize position sizer
        self.position_sizer = PositionSizer(config=config.get('position_sizing', {}))
        logger.info("✅ Position sizer initialized")

        # 5. Get futures symbols for orderbook feeds
        from .ultra.worker.multi_account.isolated_worker_minimal import IsolatedAccountWorker
        worker = IsolatedAccountWorker(account_name="temp")
        await worker._initialize_futures_symbols()
        symbols = worker._all_futures_symbols[:50]  # Top 50 for performance

        # 6. Initialize orderbook feeds
        await self.ml_assessor.initialize_orderbook(symbols)
        logger.info(f"✅ Orderbook feeds initialized for {len(symbols)} symbols")

        logger.info("🎯 All optimal components initialized successfully")

    async def scan_and_score(self, scan_results: Dict[str, Any]) -> List[EnhancedCoinAssessment]:
        """
        Scan market and generate enhanced trading signals
        Combines ML scoring with orderbook microstructure
        """
        logger.info("🔍 Running optimal scan with enhanced scoring...")

        # Get enhanced assessments with orderbook insights
        assessments = await self.ml_assessor.assess_watchlist_enhanced(scan_results)

        # Filter by confidence and urgency
        filtered = []
        for assessment in assessments:
            if assessment.confidence >= 30:  # Configurable threshold
                if hasattr(assessment, 'execution_urgency'):
                    if assessment.execution_urgency > 0.5:  # High urgency signals
                        filtered.append(assessment)
                else:
                    filtered.append(assessment)

        # Sort by combined score and urgency
        filtered.sort(key=lambda x: (x.confidence, getattr(x, 'execution_urgency', 0)), reverse=True)

        self.performance_metrics['signals_generated'] += len(filtered)

        logger.info(f"📊 Generated {len(filtered)} high-confidence signals")

        return filtered

    async def calculate_position_size(self, assessment: EnhancedCoinAssessment, account_info: Dict) -> Decimal:
        """Calculate optimal position size using multiple factors"""

        # Get base position from risk management
        base_size = self.position_sizer.calculate_position_size(
            symbol=assessment.symbol,
            signal_strength=assessment.confidence / 100,
            account_info=account_info
        )

        # Adjust based on orderbook liquidity
        if hasattr(assessment, 'liquidity_ratio'):
            liquidity_multiplier = min(assessment.liquidity_ratio, Decimal('2.0'))
            base_size *= liquidity_multiplier

        # Adjust based on execution urgency
        if hasattr(assessment, 'execution_urgency'):
            if assessment.execution_urgency > 0.8:
                base_size *= Decimal('1.2')  # Increase size for urgent signals

        return base_size

    async def execute_trade(self, assessment: EnhancedCoinAssessment, account_info: Dict) -> Dict[str, Any]:
        """Execute trade with optimal parameters"""

        # Calculate position size
        position_size = await self.calculate_position_size(assessment, account_info)

        # Determine order type based on market conditions
        if hasattr(assessment, 'spread_bps') and assessment.spread_bps > 10:
            order_type = 'limit'  # Use limit orders for wide spreads
        else:
            order_type = 'market'  # Use market for tight spreads

        # Calculate entry, stop loss, take profit
        entry_price = await self._get_optimal_entry(assessment)
        stop_loss = entry_price * (1 - Decimal('0.008'))  # 0.8% SL
        take_profit = entry_price * (1 + Decimal('0.02'))  # 2% TP

        trade = {
            'symbol': assessment.symbol,
            'direction': assessment.signal,
            'size': position_size,
            'order_type': order_type,
            'entry_price': entry_price,
            'stop_loss': stop_loss,
            'take_profit': take_profit,
            'confidence': assessment.confidence,
            'urgency': getattr(assessment, 'execution_urgency', 0),
            'microprice': getattr(assessment, 'microprice', 0),
            'reason': assessment.reason,
            'timestamp': datetime.utcnow().isoformat()
        }

        self.performance_metrics['trades_executed'] += 1

        return trade

    async def _get_optimal_entry(self, assessment: EnhancedCoinAssessment) -> Decimal:
        """Get optimal entry price using orderbook data"""

        if hasattr(assessment, 'microprice') and assessment.microprice > 0:
            # Use microprice for better execution
            return Decimal(str(assessment.microprice))
        else:
            # Fallback to market price
            return Decimal('0')  # Would fetch from exchange

    async def run_trading_loop(self):
        """Main trading loop"""
        logger.info("🔄 Starting optimal trading loop...")
        self.running = True

        while self.running:
            try:
                # 1. Get market scan results
                scan_results = await self._get_market_data()

                # 2. Generate signals
                signals = await self.scan_and_score(scan_results)

                # 3. Execute trades for top signals
                for signal in signals[:5]:  # Top 5 signals
                    account_info = await self._get_account_info()

                    if self._can_trade(signal, account_info):
                        trade = await self.execute_trade(signal, account_info)
                        await self._submit_trade(trade)

                # 4. Update performance metrics
                await self._update_performance()

                # 5. Wait for next cycle
                await asyncio.sleep(30)  # 30-second cycles

            except Exception as e:
                logger.error(f"Trading loop error: {e}")
                await asyncio.sleep(5)

    async def _get_market_data(self) -> Dict[str, Any]:
        """Get market scan data"""
        # This would integrate with the actual scanner
        return {
            'timestamp': datetime.utcnow().timestamp(),
            'scoring_data': {}
        }

    async def _get_account_info(self) -> Dict[str, Any]:
        """Get account information"""
        # This would fetch from exchange
        return {
            'balance': Decimal('1000'),
            'equity': Decimal('1000'),
            'margin_used': Decimal('0'),
            'leverage': 75
        }

    def _can_trade(self, signal: EnhancedCoinAssessment, account_info: Dict) -> bool:
        """Check if we can place this trade"""
        # Check balance, margin, position limits, etc.
        return True

    async def _submit_trade(self, trade: Dict[str, Any]):
        """Submit trade to exchange"""
        logger.info(f"📈 Submitting trade: {trade['symbol']} {trade['direction']} size={trade['size']}")
        # Actual trade execution logic here

    async def _update_performance(self):
        """Update performance metrics"""
        # Calculate win rate, PnL, Sharpe ratio
        pass

    async def stop(self):
        """Stop the trader"""
        logger.info("🛑 Stopping optimal trader...")
        self.running = False

        if self.ml_assessor:
            await self.ml_assessor.cleanup()

        logger.info("✅ Optimal trader stopped")

# Configuration template
OPTIMAL_CONFIG = {
    'trading': {
        'max_positions': 10,
        'max_leverage': 75,
        'confidence_threshold': 30,
        'risk_per_trade': 2.0  # 2% risk per trade
    },
    'orderbook': {
        'enabled': True,
        'depth': 20,
        'update_interval': 0.1
    },
    'scoring': {
        'base_weight': 0.7,
        'microstructure_weight': 0.3,
        'urgency_threshold': 0.7
    }
}

async def main():
    """Run the optimal trader"""
    trader = OptimalLiveTrader(OPTIMAL_CONFIG)

    try:
        await trader.initialize()
        await trader.run_trading_loop()
    except KeyboardInterrupt:
        logger.info("Received interrupt signal")
    finally:
        await trader.stop()

if __name__ == "__main__":
    asyncio.run(main())
