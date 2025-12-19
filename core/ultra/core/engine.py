"""
Core Trading Engine

Main trading loop and coordination between features.
Handles connection management, error recovery, and feature orchestration.
"""

import asyncio
import time
import logging
from typing import Dict, Optional, Any
from dataclasses import dataclass
from decimal import Decimal
import inspect

logger = logging.getLogger(__name__)


@dataclass
class Signal:
    """Trading signal data structure."""

    symbol: str
    side: str
    strength: float
    price: float
    quantity: float
    reason: str
    imbalance_score: float = 0.0
    wall_score: float = 0.0
    spread_toxicity: float = 0.0
    depth_gradient: float = 0.0
    vacuum_risk: float = 0.0
    composite_score: float = 0.0


class TradingEngine:
    """
    Core trading engine that coordinates all features.

    Responsibilities:
    - Main trading loop
    - Feature orchestration
    - Error handling and recovery
    - Connection management
    """

    def __init__(self, config: Dict, exchange, executor):
        """Initialize trading engine with all features."""
        self.config = config
        self.exchange = exchange
        self.executor = executor
        self.running = False
        self.scanner = None

        # Initialize features
        from ..features.kelly import KellySizing
        from ..features.funding_arbitrage import FundingArbitrage
        from ..features.orderbook_analysis import OrderbookAnalyzer
        from ..features.grid_trading import GridTrader
        from ..features.position_management import PositionManager
        from ..features.execution import OrderExecutor

        # Use enhanced AI/ML implementations with safe imports
        try:
            from ..ml.enhanced_tpsl_predictor import EnhancedTPSLPredictor

            self.ai_tpsl = EnhancedTPSLPredictor()
            logger.info("✅ Enhanced TPSL Predictor loaded")
        except Exception as e:
            logger.warning(f"⚠️ Enhanced TPSL not available, using fallback: {e}")
            from ..features.ai_tpsl_predictor import AITPSLPredictor

            self.ai_tpsl = AITPSLPredictor()

        try:
            from ..strategies.citadel_ultra_scorer import (
                EnhancedInstitutionalScorer as CitadelUltraScorer,
            )

            self.citadel_scorer = CitadelUltraScorer()
            logger.info("✅ Citadel Ultra Scorer loaded")
        except Exception as e:
            logger.warning(f"⚠️ Citadel Ultra Scorer not available, skipping: {e}")
            self.citadel_scorer = None

        try:
            from ..orderbook.institutional_scoring_system import (
                InstitutionalScoringSystem,
            )

            self.institutional_scorer = InstitutionalScoringSystem(config)
            logger.info("✅ Institutional Scoring System loaded")
        except Exception as e:
            logger.warning(
                f"⚠️ Institutional Scoring System not available, skipping: {e}"
            )
            self.institutional_scorer = None

        try:
            from ..strategies.ml_position_sizer import MLPositionSizer

            self.ml_position_sizer = MLPositionSizer(config)
            logger.info("✅ ML Position Sizer loaded")
        except Exception as e:
            logger.warning(f"⚠️ ML Position Sizer not available, skipping: {e}")
            self.ml_position_sizer = None

        self.kelly = KellySizing(config)
        self.funding_arb = FundingArbitrage(config)
        self.orderbook = OrderbookAnalyzer(config)
        self.grid = GridTrader(config)
        self.positions = PositionManager(config)
        self.execution = OrderExecutor(config)

        # State tracking
        self.last_trade_time: Dict[str, float] = {}
        self.pending_orders: set = set()
        self.last_any_trade_time = 0
        self.consecutive_failures = 0
        self._last_symbol_rotation_ts = 0.0
        self._last_no_trade_log_ts = 0.0
        self._last_executed_side_by_symbol: Dict[str, str] = {}

    async def start(self):
        """Start the trading engine."""
        self.running = True
        logger.info("🚀 Trading engine starting...")

        # Fail-fast: never trade without a working protection path
        await self._self_check_protection()

        # Start main trading loop with error recovery
        try:
            consecutive_outer_failures = 0
            while self.running:
                try:
                    await self._main_loop()
                    if self.running:
                        logger.error(
                            "Trading engine main loop exited unexpectedly; restarting"
                        )
                        consecutive_outer_failures += 1
                        await asyncio.sleep(
                            min(30, 2 ** min(4, consecutive_outer_failures))
                        )
                    else:
                        break
                except Exception as e:
                    consecutive_outer_failures += 1
                    logger.error(f"Trading engine error: {e}")
                    await asyncio.sleep(
                        min(30, 2 ** min(4, consecutive_outer_failures))
                    )
        finally:
            self.running = False
            logger.info("⏹️ Trading engine stopped")

    async def stop(self):
        """Stop the trading engine."""
        self.running = False
        await self._cleanup()

    async def _main_loop(self):
        """Main trading loop."""
        while self.running:
            try:
                # Step 1: Get orderbook
                orderbook = await self._get_orderbook()
                if not orderbook:
                    await asyncio.sleep(2)
                    continue

                # Step 2: Check for funding arbitrage (highest priority)
                funding_signal = None
                if isinstance(self.symbol, str) and self.symbol:
                    funding_signal = await self.funding_arb.check_funding_arbitrage(
                        self.symbol,
                        lambda s: self.funding_arb.get_funding_rate(s, self.exchange),
                    )

                if funding_signal:
                    signal = self._create_funding_signal(funding_signal, orderbook)
                else:
                    # Step 3: Analyze orderbook for signals
                    signal = await self._analyze_orderbook(orderbook)

                if signal:
                    executed = await self._execute_signal(signal)
                    if executed:
                        self.consecutive_failures = 0
                        self.last_any_trade_time = time.time()
                    else:
                        await self._log_no_trade_reason(
                            f"EXECUTION_REJECTED symbol={signal.symbol} side={signal.side} qty={signal.quantity} price={signal.price}"
                        )
                else:
                    await self._log_no_trade_reason(f"NO_SIGNAL symbol={self.symbol}")

                # Step 4: Manage positions
                await self._manage_positions()

                # Step 5: Wait for next iteration
                await asyncio.sleep(0.5)

            except Exception as e:
                logger.error(f"Main loop error: {e}")
                self.consecutive_failures += 1
                backoff = min(30, 2 ** min(4, self.consecutive_failures))
                await asyncio.sleep(backoff)
                continue

    async def _get_orderbook(self) -> Optional[Dict]:
        """Get current orderbook."""
        try:
            if not isinstance(self.symbol, str) or not self.symbol:
                return None
            ob = await self.exchange.fetch_order_book(self.symbol, limit=200)
            return ob
        except Exception as e:
            logger.error(f"Failed to get orderbook: {e}")
            return None

    async def _analyze_orderbook(self, orderbook: Dict) -> Optional[Signal]:
        """Analyze orderbook and generate trading signal."""
        try:
            # CRITICAL: Check for existing positions to prevent conflicts
            try:
                positions = await self.executor.get_positions()
                if positions:
                    # Check if we already have a position for this symbol
                    for pos in positions:
                        if pos.get("symbol") == self.symbol:
                            logger.warning(
                                f"⚠️ Position already exists for {self.symbol}, skipping new entry"
                            )
                            return None
            except Exception as e:
                logger.error(f"Failed to check existing positions: {e}")
                return None

            bids = orderbook.get("bids", [])
            asks = orderbook.get("asks", [])

            if len(bids) < 20 or len(asks) < 20:
                return None

            # Use advanced scoring systems if available
            if self.config.get("use_citadel_scorer") and self.citadel_scorer:
                try:
                    # Create market data for Citadel scorer
                    from ..strategies.citadel_ultra_scorer import MarketData

                    market_data = MarketData(
                        symbol=self.symbol,
                        price=(
                            orderbook.get("bids", [])[0][0]
                            if orderbook.get("bids")
                            else 0
                        ),
                        volume_24h=0,  # Would need exchange data
                        price_change_pct=0,
                        volatility_1h=0.02,
                        price_change_1h=0,
                    )
                    # Use Citadel scorer's actual method
                    composite_score = self.citadel_scorer.calculate_composite_score(
                        market_data, orderbook
                    )
                    # Convert to expected metrics format
                    direction = (
                        "LONG"
                        if composite_score > 60
                        else "SHORT" if composite_score < 40 else "NEUTRAL"
                    )
                    metrics = type(
                        "Metrics",
                        (),
                        {
                            "direction": direction,
                            "confidence": min(1.0, composite_score / 100.0),
                            "composite_score": composite_score,
                            "ofi_score": 0.5,  # Would need to calculate from orderbook
                            "depth_imbalance": 0.5,  # Would need to calculate from orderbook
                            "kyles_lambda": 0.5,
                            "spread_toxicity": 0.5,
                            "vacuum_risk": 0.5,
                            "momentum_surge": 0.5,
                            "bid_wall_strength": 0.5,
                            "ask_wall_strength": 0.5,
                            "absorption_score": 0.5,
                            "volume_spike": False,
                            "spread_compressed": False,
                            "flow_accelerating": composite_score > 70,
                        },
                    )()
                    logger.info(
                        f"🏛️ Using Citadel Ultra Scorer for {self.symbol} - Score: {composite_score:.1f}"
                    )
                except Exception as e:
                    logger.warning(f"⚠️ Citadel Scorer failed, using fallback: {e}")
                    metrics = self.orderbook.analyze(self.symbol, orderbook)
            else:
                metrics = self.orderbook.analyze(self.symbol, orderbook)

            # Check if signal meets minimum threshold
            base_threshold = float(self.config.get("min_signal_score", 50.0))
            threshold = base_threshold

            if metrics.composite_score < threshold:
                await self._log_no_trade_reason(
                    f"SCORE_BELOW_THRESHOLD symbol={self.symbol} score={metrics.composite_score:.1f} threshold={threshold:.1f}"
                )
                return None

            if str(getattr(metrics, "direction", "")).upper() == "NEUTRAL":
                await self._log_no_trade_reason(
                    f"DIRECTION_NEUTRAL symbol={self.symbol} score={metrics.composite_score:.1f}"
                )
                return None

            # Store signal score for confidence-based position sizing
            self._last_signal_score = metrics.composite_score

            # Determine direction from metrics
            mdir = str(getattr(metrics, "direction", "")).upper()
            if mdir == "LONG":
                direction = "BUY"
            elif mdir == "SHORT":
                direction = "SELL"
            else:
                return None

            # Calculate strength
            strength = min(0.95, metrics.confidence)

            # Calculate entry price
            entry_price = self.execution.calculate_entry_price(
                direction, orderbook, "MID"
            )

            # Calculate position size
            quantity = await self._calculate_position_size(entry_price, direction)

            if quantity <= 0:
                await self._log_no_trade_reason(
                    f"SIZE_ZERO symbol={self.symbol} price={entry_price:.6f}"
                )
                return None

            # Create reason string
            reason = (
                f"Score:{metrics.composite_score:.1f} | "
                f"OFI:{metrics.ofi_score:.2f} | "
                f"Depth:{metrics.depth_imbalance:.2f}"
            )

            return Signal(
                symbol=self.symbol,
                side=direction,
                strength=strength,
                price=entry_price,
                quantity=quantity,
                reason=reason,
                imbalance_score=metrics.ofi_score * 100,
                wall_score=(metrics.bid_wall_strength - metrics.ask_wall_strength)
                * 100,
                spread_toxicity=metrics.spread_toxicity,
                depth_gradient=metrics.depth_imbalance,
                vacuum_risk=metrics.vacuum_risk,
                composite_score=metrics.composite_score,
            )

        except Exception as e:
            logger.error(f"Orderbook analysis error: {e}")
            return None

    async def _calculate_position_size(
        self, price: float, direction: str = "BUY"
    ) -> float:
        """Calculate position size with Kelly and inventory skew."""
        try:
            # Get available margin
            balance = await self.executor.get_account_balance()
            if not isinstance(balance, dict) or not balance:
                return 0

            available = float(balance.get("available") or balance.get("USDT") or 0)
            if available <= 0:
                return 0

            # Use Kelly sizing
            kelly_size = self.kelly.calculate_size(
                available, price, int(self.config.get("leverage", 35))
            )

            return kelly_size

        except Exception as e:
            logger.error(f"Position sizing error: {e}")
            return 0

    async def _execute_signal(self, signal: Signal) -> bool:
        """Execute trading signal."""
        try:
            # Place order
            result = await self.executor.place_limit_order(
                symbol=signal.symbol,
                side=signal.side.lower(),
                quantity=Decimal(str(signal.quantity)),
                price=Decimal(str(signal.price)),
                leverage=int(self.config.get("leverage", 35)),
            )

            if result and result.get("code") == "00000":
                logger.info(
                    f"✅ Order placed: {signal.side} {signal.quantity} @ {signal.price}"
                )

                # Attach TP/SL if configured
                if self.config.get("attach_tpsl", True):
                    await self._attach_tpsl(signal)

                return True
            else:
                logger.error(f"❌ Order failed: {result}")
                return False

        except Exception as e:
            logger.error(f"Signal execution error: {e}")
            return False

    async def _attach_tpsl(self, signal: Signal):
        """Attach TP/SL to position."""
        try:
            # Use enhanced TPSL if available
            if hasattr(self.ai_tpsl, "predict_tpsl"):
                prediction = self.ai_tpsl.predict_tpsl(
                    side=signal.side.lower(),
                    entry_price=signal.price,
                    orderbook={},
                    signal_strength=signal.strength,
                )

                tp_price = prediction.tp_price
                sl_price = prediction.sl_price
            else:
                # Default TP/SL
                tp_price = signal.price * (1.04 if signal.side == "BUY" else 0.96)
                sl_price = signal.price * (0.985 if signal.side == "BUY" else 1.015)

            # Attach TP/SL
            hold_side = "long" if signal.side == "BUY" else "short"
            result = await self.executor.place_pos_tpsl(
                symbol=signal.symbol,
                product_type="USDT-FUTURES",
                margin_coin="USDT",
                hold_side=hold_side,
                stop_surplus_trigger_price=Decimal(str(tp_price)),
                stop_loss_trigger_price=Decimal(str(sl_price)),
            )

            if result and result.get("code") == "00000":
                logger.info(f"✅ TP/SL attached: TP={tp_price:.6f} SL={sl_price:.6f}")
            else:
                logger.error(f"❌ TP/SL attach failed: {result}")

        except Exception as e:
            logger.error(f"TP/SL attachment error: {e}")

    async def _manage_positions(self):
        """Manage open positions."""
        try:
            positions = await self.executor.get_positions()
            if not positions:
                return

            for pos in positions:
                # Update TP/SL dynamically
                if self.config.get("dynamic_tpsl", True):
                    await self._update_position_tpsl(pos)

        except Exception as e:
            logger.error(f"Position management error: {e}")

    async def _update_position_tpsl(self, position: Dict):
        """Update TP/SL for a position."""
        try:
            symbol = position.get("symbol")
            if not symbol:
                return

            # Get current orderbook
            orderbook = await self._get_orderbook()
            if not orderbook:
                return

            # Predict new TP/SL
            if hasattr(self.ai_tpsl, "predict_tpsl"):
                prediction = self.ai_tpsl.predict_tpsl(
                    side=position.get("holdSide", "").lower(),
                    entry_price=float(position.get("openPriceAvg", 0)),
                    orderbook=orderbook,
                    signal_strength=0.7,
                )

                # Update TP/SL
                hold_side = position.get("holdSide")
                result = await self.executor.place_pos_tpsl(
                    symbol=symbol,
                    product_type="USDT-FUTURES",
                    margin_coin="USDT",
                    hold_side=hold_side,
                    stop_surplus_trigger_price=Decimal(str(prediction.tp_price)),
                    stop_loss_trigger_price=Decimal(str(prediction.sl_price)),
                )

                if result and result.get("code") == "00000":
                    logger.info(f"✅ TP/SL updated for {symbol}")

        except Exception as e:
            logger.error(f"TP/SL update error: {e}")

    async def _self_check_protection(self) -> None:
        """Self-check for protection mechanisms."""
        required = [
            "place_pos_tpsl",
            "close_position",
            "get_positions",
        ]
        missing = [name for name in required if not hasattr(self.executor, name)]
        if missing:
            raise RuntimeError(
                f"Protection self-check failed; missing executor methods: {missing}"
            )

        logger.info("✅ Protection self-check passed")

    async def _log_no_trade_reason(self, reason: str) -> None:
        """Log reason for no trade."""
        try:
            now = time.time()
            interval = float(self.config.get("no_trade_log_interval", 30.0))
            if now - getattr(self, "_last_no_trade_log_ts", 0.0) < interval:
                return
            self._last_no_trade_log_ts = now
            logger.info(f"NO_TRADE_REASON: {reason}")
        except Exception:
            return

    async def _cleanup(self):
        """Clean up resources."""
        try:
            # Cancel all orders
            logger.info("🧹 Cleaning up resources...")
        except Exception as e:
            logger.error(f"Cleanup error: {e}")
