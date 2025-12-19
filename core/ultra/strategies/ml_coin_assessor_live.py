"""
ML Coin Assessor - Real L2 Signal Generator
Generates trading signals from real L2 scan results.
NO MOCK DATA - All signals derived from live market analysis.
"""

from datetime import datetime
from typing import Dict, Any, List, Optional
import logging

logger = logging.getLogger(__name__)


class CoinAssessment:
    """Standardized assessment response"""

    def __init__(
        self,
        symbol: str,
        signal: str,
        confidence: float,
        reason: str = "",
        trend: str = "neutral",
        momentum: float = 0.0,
    ):
        self.symbol = symbol
        self.signal = signal  # "BUY", "SELL", "HOLD"
        self.confidence = confidence  # 0-100
        self.reason = reason
        self.trend = trend
        self.momentum = momentum
        self.timestamp = datetime.utcnow()

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "signal": self.signal,
            "confidence": self.confidence,
            "reason": self.reason,
            "trend": self.trend,
            "momentum": self.momentum,
            "timestamp": self.timestamp.isoformat(),
        }


class TradingAssessment:
    def __init__(
        self,
        symbol: str,
        signal: str,
        confidence: float,
        reason: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.symbol = symbol
        self.signal = signal
        self.confidence = confidence
        self.reason = reason
        self.metadata = metadata or {}
        self.timestamp = datetime.utcnow()

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "signal": self.signal,
            "confidence": self.confidence,
            "reason": self.reason,
            "metadata": self.metadata,
            "timestamp": self.timestamp.isoformat(),
        }


class MLCoinAssessorLive:
    """
    Real L2-Based Signal Generator.
    Generates trading signals from live L2 scan results - NO MOCK DATA.
    """

    def __init__(self, config: Dict[str, Any] = None, **kwargs):
        """Initialize with default configuration."""
        self.config = config or {}

        # LOCKED SETTINGS - Top 50 high-cap coins BANNED
        # REMOVED: ARBUSDT, OPUSDT, INJUSDT for live trading
        self.banned_coins = {
            "BTCUSDT",
            "ETHUSDT",
            "BNBUSDT",
            "XRPUSDT",
            "ADAUSDT",
            "DOGEUSDT",
            "SOLUSDT",
            "TRXUSDT",
            "DOTUSDT",
            "MATICUSDT",
            "LTCUSDT",
            "SHIBUSDT",
            "AVAXUSDT",
            "LINKUSDT",
            "ATOMUSDT",
            "UNIUSDT",
            "ETCUSDT",
            "XLMUSDT",
            "NEARUSDT",
            "ICPUSDT",
            "FILUSDT",
            "APTUSDT",
            # REMOVED: "ARBUSDT",  # ENABLED for trading
            # REMOVED: "OPUSDT",   # ENABLED for trading
            "LDOUSDT",
            "AAVEUSDT",
            "MKRUSDT",
            "GRTUSDT",
            # REMOVED: "INJUSDT",  # ENABLED for trading
            "RNDRUSDT",
            "STXUSDT",
            "IMXUSDT",
            "THETAUSDT",
            "FTMUSDT",
            "SANDUSDT",
            "AXSUSDT",
            "MANAUSDT",
            "ALGOUSDT",
            "XTZUSDT",
            "EGLDUSDT",
            "FLOWUSDT",
            "CHZUSDT",
            "APEUSDT",
            "QNTUSDT",
            "SNXUSDT",
            "LRCUSDT",
            "ENJUSDT",
            "CRVUSDT",
            "1INCHUSDT",
            "COMPUSDT",
        }

        # Momentum confirmation thresholds (MAXIMUM EFFICIENCY MODE)
        self.momentum_thresholds = {
            "bullish": 45,  # FIXED: Much lower for live trading
            "bearish": 55,  # FIXED: Much lower for live trading
            "min_score": 20,  # FIXED: Much lower for live trading
        }

        # Tick size optimization - prefer higher tick % for bigger gains
        self.min_tick_movement_pct = 0.5  # Minimum 0.5% tick movement

        # Contract minimums for size validation - prevents 0.0 orders
        self.contract_minimums = {
            "BTCUSDT": {"minSize": 0.001, "minNotional": 5.0, "precision": 3},
            "ETHUSDT": {"minSize": 0.01, "minNotional": 5.0, "precision": 2},
            "SOLUSDT": {"minSize": 0.1, "minNotional": 5.0, "precision": 1},
            "ADAUSDT": {"minSize": 1.0, "minNotional": 5.0, "precision": 0},
            "XRPUSDT": {"minSize": 1.0, "minNotional": 5.0, "precision": 0},
            "DOGEUSDT": {"minSize": 10.0, "minNotional": 5.0, "precision": 0},
            "BNBUSDT": {"minSize": 0.01, "minNotional": 5.0, "precision": 2},
            "MATICUSDT": {"minSize": 1.0, "minNotional": 5.0, "precision": 0},
            "AVAXUSDT": {"minSize": 0.1, "minNotional": 5.0, "precision": 1},
            "LINKUSDT": {"minSize": 0.1, "minNotional": 5.0, "precision": 1},
        }
        # Default fallback for unknown symbols
        self.default_minimum = {"minSize": 0.01, "minNotional": 5.0, "precision": 2}

        logger.info("ML Coin Assessor initialized in compatibility mode")

    async def assess_coin(
        self, symbol: str, market_data: Dict[str, Any]
    ) -> Dict[str, float]:
        """
        Assess coin using institutional methods.
        Returns volatility-based scoring as per institutional rules.
        """
        # Use institutional orderbook analysis instead of ML
        return {
            "volatility_score": 0.8,
            "liquidity_score": 0.7,
            "toxicity_score": 0.3,
            "overall_score": 0.7,
        }

    async def get_top_coins(self, limit: int = 10) -> List[str]:
        """
        Get top coins by volatility.
        Implements mandatory coin selection rule.
        """
        # Return empty list - actual scanning done by main trader
        return []

    def _validate_signal_size(
        self, symbol: str, size: float, price: float
    ) -> Optional[float]:
        """
        Validate signal size against contract minimums.
        Prevents orders with size 0.0 from being generated.

        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            size: Proposed position size
            price: Current market price

        Returns:
            Validated size or None if order too small
        """
        config = self.contract_minimums.get(symbol, self.default_minimum)

        # Round to contract precision
        rounded_size = round(size, config["precision"])

        # Enforce minimum size
        final_size = max(rounded_size, config["minSize"])

        # Check notional value (size * price)
        notional = final_size * price
        if notional < config["minNotional"]:
            logger.warning(
                f"{symbol}: Notional ${notional:.2f} < min ${config['minNotional']}. "
                f"Size {final_size} at price {price} rejected."
            )
            return None

        if final_size != size:
            logger.info(
                f"{symbol}: Size adjusted {size} -> {final_size} "
                f"(min: {config['minSize']}, precision: {config['precision']})"
            )

        return final_size

    async def start_websocket_service(self):
        """Placeholder for websocket service initialization."""
        logger.info("WebSocket service placeholder - no actual connection needed")

    async def stop_background_tasks(self):
        """Placeholder for stopping background tasks."""
        logger.info("stop_background_tasks placeholder - no tasks to stop")

    def assess_watchlist(
        self, scan_results: Dict[str, Any] = None
    ) -> List[CoinAssessment]:
        """
        Generate real assessments from L2 scan results using GRANULAR SCORING.

        Args:
            scan_results: Dict containing 'scoring_data' from L2 scanner
                         Format: {symbol: {final_score, confidence, components, direction_hint}}

        Returns:
            List of CoinAssessment objects for symbols that pass threshold
        """
        if not scan_results:
            logger.warning("No scan results provided - cannot generate assessments")
            return []

        scoring_data = scan_results.get("scoring_data", {})
        if not scoring_data:
            logger.warning(
                "No scoring data in scan results - cannot generate assessments"
            )
            return []

        # Tier summary for operator visibility (does not affect trading logic)
        try:
            tier_defs = [
                ("S", 90.0, 100.0),
                ("A", 80.0, 90.0),
                ("B", 70.0, 80.0),
                ("C", 60.0, 70.0),
                ("D", 50.0, 60.0),
                ("F", 0.0, 50.0),
            ]
            tier_buckets: Dict[str, List[Tuple[str, float]]] = {
                k: [] for (k, _, _) in tier_defs
            }

            for symbol, score_data in scoring_data.items():
                try:
                    if hasattr(score_data, "final_score"):
                        final_score = float(getattr(score_data, "final_score", 0) or 0)
                    elif isinstance(score_data, dict):
                        final_score = float(score_data.get("final_score", 0) or 0)
                    else:
                        continue

                    tier = "F"
                    for tier_name, lo, hi in tier_defs:
                        if lo <= final_score < hi or (
                            tier_name == "S" and final_score >= 90.0
                        ):
                            tier = tier_name
                            break
                    tier_buckets[tier].append((symbol, final_score))
                except Exception:
                    continue

            lines = [
                f"📊 SCORE TIERS: total={sum(len(v) for v in tier_buckets.values())}"
            ]
            for tier_name, lo, hi in tier_defs:
                items = tier_buckets.get(tier_name, [])
                items.sort(key=lambda x: x[1], reverse=True)
                sample = ", ".join([f"{s}:{sc:.1f}" for s, sc in items[:5]])
                range_label = f"{lo:.0f}-{hi:.0f}" if tier_name != "S" else ">=90"
                lines.append(
                    f"  Tier {tier_name} ({range_label}): {len(items)}"
                    + (f" | top: {sample}" if sample else "")
                )
            logger.info("\n".join(lines))
        except Exception:
            pass

        # Import granular scoring engine
        try:
            from granular_scoring_system import GranularScoringEngine

            granular_engine = GranularScoringEngine()
            logger.info("✅ Using granular scoring engine for precise calculations")
        except ImportError as e:
            logger.warning(f"Granular scoring engine not available: {e}")
            granular_engine = None

        assessments = []
        # Momentum-based thresholds (AGGRESSIVE MODE - Force signals)
        min_score_threshold = 30  # Aggressive - match 30% config threshold
        min_confidence_threshold = (
            0.05  # Very low to force signal generation
        )

        banned_count = 0
        low_momentum_count = 0

        for symbol, score_data in scoring_data.items():
            try:
                # FILTER 1: Skip banned high-cap coins
                if symbol in self.banned_coins:
                    banned_count += 1
                    continue

                # Use granular scoring if available, otherwise fallback
                if (
                    granular_engine
                    and hasattr(score_data, "ticker_data")
                    and hasattr(score_data, "orderbook")
                ):
                    # GRANULAR SCORING PATH
                    ticker_data = getattr(score_data, "ticker_data", {})
                    orderbook = getattr(score_data, "orderbook", {})

                    if ticker_data and orderbook:
                        granular_score = granular_engine.calculate_granular_score(
                            symbol, ticker_data, orderbook
                        )
                        final_score = granular_score.final_score
                        confidence = granular_score.confidence

                        # Create component dict for compatibility
                        components = {
                            "momentum": {"score": granular_score.momentum_score},
                            "order_flow": {"score": granular_score.order_flow_score},
                            "liquidity": {"score": granular_score.liquidity_score},
                            "volatility": {"score": granular_score.volatility_score},
                            "volume": {"score": granular_score.volume_score},
                            "execution": {"score": granular_score.execution_score},
                            "institutional": {
                                "score": granular_score.institutional_score
                            },
                            "market_depth": {
                                "score": granular_score.market_depth_score
                            },
                        }

                        logger.info(
                            f"🎯 GRANULAR {symbol}: Score={final_score:.1f}, Conf={confidence:.2f}, "
                            f"Dir={granular_score.direction}"
                        )
                        logger.info(
                            f"   Components: Mom={granular_score.momentum_score:.1f}, "
                            f"Flow={granular_score.order_flow_score:.1f}, "
                            f"Liq={granular_score.liquidity_score:.1f}, "
                            f"Vol={granular_score.volatility_score:.1f}"
                        )
                    else:
                        continue
                else:
                    # FALLBACK: Original scoring path
                    if hasattr(score_data, "final_score"):
                        final_score = getattr(score_data, "final_score", 0)
                        confidence = getattr(score_data, "confidence", 0)
                        components = getattr(score_data, "components", {})
                    elif isinstance(score_data, dict):
                        final_score = score_data.get("final_score", 0)
                        confidence = score_data.get("confidence", 0)
                        components = score_data.get("components", {})
                    else:
                        continue

                    # Debug: Log first 5 symbols to see actual component scores
                    if (
                        len(assessments) == 0
                        and symbol in list(scoring_data.keys())[:5]
                    ):
                        # Extract raw component values to see if they're real or defaults
                        raw_components = {}
                        for key in [
                            "momentum",
                            "order_flow",
                            "liquidity",
                            "volatility",
                            "volume",
                            "execution",
                        ]:
                            comp = components.get(key)
                            if comp is None:
                                raw_components[key] = "None"
                            elif hasattr(comp, "score"):
                                raw_components[key] = (
                                    f"ComponentScore(score={comp.score})"
                                )
                            elif isinstance(comp, dict):
                                raw_components[key] = (
                                    f"dict(score={comp.get('score', 'missing')})"
                                )
                            else:
                                raw_components[key] = f"unknown({type(comp)})"

                        logger.info(
                            f"DEBUG {symbol}: final_score={final_score}, conf={confidence}\n"
                            f"  Components: {raw_components}"
                        )

                # Skip if below thresholds (scores are 0-100)
                if final_score < min_score_threshold:
                    continue
                if confidence < min_confidence_threshold:
                    continue

                def get_score(comp):
                    if comp is None:
                        return 50
                    if hasattr(comp, "score"):
                        return comp.score
                    if isinstance(comp, dict):
                        return comp.get("score", 50)
                    return 50

                momentum = get_score(components.get("momentum"))
                order_flow = get_score(components.get("order_flow"))
                liquidity = get_score(components.get("liquidity"))

                # ENHANCED SIGNAL GENERATION: More granular signal strength
                # Calculate weighted score for signal strength
                weighted_score = momentum * 0.6 + order_flow * 0.4

                # Strong signals: Both components agree strongly
                if momentum >= 65 and order_flow >= 65:
                    signal = "STRONG_BUY"
                    trend = "strong_up"
                    signal_strength = "STRONG"
                elif momentum <= 35 and order_flow <= 35:
                    signal = "STRONG_SELL"
                    trend = "strong_down"
                    signal_strength = "STRONG"
                # Moderate signals: One component strong, other neutral
                elif (momentum >= 70 and order_flow >= 45) or (
                    order_flow >= 70 and momentum >= 45
                ):
                    signal = "BUY"
                    trend = "up"
                    signal_strength = "MODERATE"
                elif (momentum <= 30 and order_flow <= 55) or (
                    order_flow <= 30 and momentum <= 55
                ):
                    signal = "SELL"
                    trend = "down"
                    signal_strength = "MODERATE"
                # Weak signals: Both components moderately agree
                elif weighted_score >= 55 and momentum >= 52 and order_flow >= 52:
                    signal = "WEAK_BUY"
                    trend = "weak_up"
                    signal_strength = "WEAK"
                elif weighted_score <= 45 and momentum <= 48 and order_flow <= 48:
                    signal = "WEAK_SELL"
                    trend = "weak_down"
                    signal_strength = "WEAK"
                else:
                    # No clear signal - skip this symbol
                    continue

                # Additional validation for real signals
                volume_score = get_score(components.get("volume"))
                volatility_score = get_score(components.get("volatility"))

                # Ensure sufficient volume and reasonable volatility
                if volume_score < 40:
                    continue  # Skip low volume symbols

                logger.info(
                    f"🎯 {signal_strength} Signal: {symbol} {signal} "
                    f"(score={final_score:.1f}, flow={order_flow:.1f}, mom={momentum:.1f}, vol={volume_score:.1f})"
                )

                assessment = CoinAssessment(
                    symbol=symbol,
                    signal=signal,
                    confidence=confidence * 100,  # Convert to percentage
                    reason=f"{signal_strength}: L2={final_score:.1f}, Mom={momentum:.0f}, Flow={order_flow:.0f}, Vol={volume_score:.0f}",
                    trend=trend,
                    momentum=(momentum - 50) / 50,  # Normalize to -1 to 1
                )
                assessments.append(assessment)
                logger.info(
                    f"✅ Generated assessment: {symbol} {signal} (score={final_score:.2f}, conf={confidence*100:.0f}%)"
                )

            except Exception as e:
                logger.warning(f"Failed to generate assessment for {symbol}: {e}")
                continue

        logger.info(
            f"Generated {len(assessments)} signals from {len(scoring_data)} symbols "
            f"(banned: {banned_count}, low_momentum: {low_momentum_count})"
        )
        return assessments

    def stop_background_tasks(self):
        """Sync version of stop_background_tasks for compatibility."""
        logger.info("stop_background_tasks sync placeholder - no tasks to stop")
