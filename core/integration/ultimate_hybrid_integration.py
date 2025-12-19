"""
FATDOG Ultimate Hybrid Scorer Integration
Integrates the ultimate hybrid scorer with the existing FATDOG system
"""

import asyncio
import logging
from typing import Dict, List, Any, Optional
from pathlib import Path
import sys

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from scoring.ultimate_hybrid_scorer import UltimateHybridScorer, create_ultimate_hybrid_scorer
from ultra.strategies.ml_assessor_enhanced import EnhancedMLAssessor

logger = logging.getLogger(__name__)

class UltimateHybridIntegration:
    """
    Integration layer for the Ultimate Hybrid Scorer
    Provides drop-in replacement for existing ML assessor
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.ultimate_scorer = None
        self.ml_assessor = None
        self.initialized = False

    async def initialize(self, symbols: List[str] = None):
        """Initialize the ultimate hybrid scorer"""
        logger.info("🚀 Initializing Ultimate Hybrid Scorer Integration...")

        try:
            # Create the ultimate hybrid scorer
            self.ultimate_scorer = create_ultimate_hybrid_scorer(
                self.config.get('ultimate_hybrid', {})
            )

            # Initialize enhanced ML assessor for base ML scores
            ml_config = {
                'enable_orderbook_integration': True,
                'exchange': 'bitget'
            }
            self.ml_assessor = EnhancedMLAssessor(ml_config)
            await self.ml_assessor.start_websocket_service()

            # Initialize orderbook feeds if symbols provided
            if symbols:
                await self.ml_assessor.initialize_orderbook(symbols[:50])

            # Connect ML assessor to ultimate scorer
            await self.ultimate_scorer.initialize(self.ml_assessor)

            self.initialized = True
            logger.info("✅ Ultimate Hybrid Scorer Integration ready")

        except Exception as e:
            logger.error(f"❌ Failed to initialize: {e}")
            raise

    async def assess_watchlist(self, scan_results: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Assess watchlist using ultimate hybrid scoring
        Drop-in replacement for existing assess_watchlist method
        """
        if not self.initialized:
            raise RuntimeError("Ultimate Hybrid Scorer not initialized")

        logger.info(f"🔍 Assessing {len(scan_results.get('scoring_data', {}))} symbols with Ultimate Hybrid Scorer")

        assessments = []
        scoring_data = scan_results.get('scoring_data', {})

        for symbol, market_data in scoring_data.items():
            try:
                # Get orderbook data if available
                orderbook_data = market_data.get('orderbook', {})

                # Generate ultimate hybrid score
                result = await self.ultimate_scorer.score_symbol(
                    symbol, market_data, orderbook_data
                )

                # Convert to standard assessment format
                assessment = {
                    'symbol': symbol,
                    'signal': result['signal'],
                    'confidence': result['confidence'],
                    'reason': f"Ultimate Hybrid Score: {result['final_score']:.2f}",
                    'timestamp': result['timestamp'],
                    'enhanced_metrics': {
                        'execution_urgency': result['execution_urgency'],
                        'spoofing_probability': result['spoofing_probability'],
                        'component_scores': result['component_scores'],
                        'vpin': result['metrics']['vpin'],
                        'ofi': result['metrics']['ofi'],
                        'spread_bps': result['metrics']['spread_bps'],
                        'microprice': result['metrics']['microprice']
                    }
                }

                assessments.append(assessment)

            except Exception as e:
                logger.error(f"Error scoring {symbol}: {e}")
                continue

        # Sort by confidence
        assessments.sort(key=lambda x: x['confidence'], reverse=True)

        logger.info(f"📊 Generated {len(assessments)} Ultimate Hybrid assessments")

        return assessments

    async def assess_watchlist_enhanced(self, scan_results: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Enhanced assessment with full ultimate hybrid metrics
        """
        return await self.assess_watchlist(scan_results)

    async def get_performance_metrics(self) -> Dict[str, Any]:
        """Get performance metrics from ultimate scorer"""
        if self.ultimate_scorer:
            return self.ultimate_scorer.get_performance_metrics()
        return {}

    async def cleanup(self):
        """Clean up resources"""
        if self.ml_assessor:
            await self.ml_assessor.cleanup()
        logger.info("✅ Ultimate Hybrid Scorer Integration cleaned up")


# Factory function for easy integration
def create_ultimate_hybrid_assessor(config: Dict[str, Any]) -> UltimateHybridIntegration:
    """
    Create ultimate hybrid assessor with optimal configuration

    Usage:
        # Replace existing ML assessor initialization with:
        from src.integration.ultimate_hybrid_integration import create_ultimate_hybrid_assessor

        self.ml_assessor = create_ultimate_hybrid_assessor(config)
        await self.ml_assessor.initialize(symbols)
    """
    default_config = {
        'ultimate_hybrid': {
            'vpin': {
                'bucket_size': 100,
                'time_window': 300
            },
            'ofi': {
                'depth_levels': 10
            },
            'microstructure': {
                'spread_threshold': 0.001
            },
            'technical': {
                'timeframes': ['1m', '5m', '15m']
            }
        }
    }

    # Merge with provided config
    final_config = {**default_config, **config}

    return UltimateHybridIntegration(final_config)


# Integration helper for isolated_worker_minimal.py
async def replace_ml_assessor(worker_instance, config: Dict[str, Any]):
    """
    Helper function to replace ML assessor in isolated_worker_minimal.py

    Usage in isolated_worker_minimal.py:
        from src.integration.ultimate_hybrid_integration import replace_ml_assessor

        # Replace the existing ML assessor initialization with:
        self.ml_assessor = await replace_ml_assessor(self, fatdog_config)
    """
    try:
        # Create ultimate hybrid assessor
        hybrid_assessor = create_ultimate_hybrid_assessor(config)

        # Initialize with futures symbols
        if hasattr(worker_instance, '_all_futures_symbols'):
            await hybrid_assessor.initialize(worker_instance._all_futures_symbols[:50])
        else:
            await hybrid_assessor.initialize()

        logger.info("🏆 Successfully replaced ML assessor with Ultimate Hybrid Scorer")
        return hybrid_assessor

    except Exception as e:
        logger.error(f"❌ Failed to replace ML assessor: {e}")
        raise
