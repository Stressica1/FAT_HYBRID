#!/usr/bin/env python3
"""
Position Sizing Integration for FATDOG V2
==========================================
Integrates the simplified position sizer with the main trading system.
Provides a unified interface for position sizing decisions.
"""

import logging
from typing import Dict, List, Optional, Any, Tuple
from decimal import Decimal
from datetime import datetime

from ..strategies.simplified_position_sizer import SimplifiedPositionSizer, PositionSize
from ..data.futures_data_structures import FuturesTickerData, FuturesOHLCVData
from ..weights.bulletproof_weights_system import WeightCalculator

logger = logging.getLogger(__name__)


class PositionSizingManager:
    """
    Manages position sizing for the FATDOG trading system.
    Integrates with the scoring system and provides risk-adjusted sizing.
    """

    def __init__(
        self,
        base_risk_per_trade: float = 0.02,
        max_risk_per_trade: float = 0.05,
        max_total_risk: float = 0.20,  # Maximum total portfolio risk
        max_positions: int = 5,
        default_leverage: int = 20,
    ):
        """
        Initialize position sizing manager.

        Args:
            base_risk_per_trade: Default risk per trade (2%)
            max_risk_per_trade: Maximum risk per trade (5%)
            max_total_risk: Maximum total portfolio risk (20%)
            max_positions: Maximum number of open positions
            default_leverage: Default leverage to use
        """
        self.base_risk_per_trade = Decimal(str(base_risk_per_trade))
        self.max_risk_per_trade = Decimal(str(max_risk_per_trade))
        self.max_total_risk = Decimal(str(max_total_risk))
        self.max_positions = max_positions
        self.default_leverage = default_leverage

        # Initialize position sizer
        self.position_sizer = SimplifiedPositionSizer(
            base_risk_per_trade=self.base_risk_per_trade,
            max_risk_per_trade=self.max_risk_per_trade,
            default_leverage=default_leverage,
        )

        # Track current positions and risk
        self.current_positions: Dict[str, Dict] = {}
        self.current_total_risk = Decimal("0")

        # Initialize scoring system
        self.scorer = WeightCalculator()

    def calculate_trade_position_size(
        self,
        symbol: str,
        side: str,
        account_balance: float,
        ticker_data: FuturesTickerData,
        ohlcv_data: Optional[List[FuturesOHLCVData]] = None,
        custom_risk_percent: Optional[float] = None,
        custom_leverage: Optional[int] = None,
        force_trade: bool = False,
    ) -> Tuple[Optional[PositionSize], Dict[str, Any]]:
        """
        Calculate position size for a new trade with portfolio-level risk management.

        Args:
            symbol: Trading symbol
            side: "long" or "short"
            account_balance: Available account balance
            ticker_data: Current ticker data
            ohlcv_data: Recent OHLCV data
            custom_risk_percent: Override risk percentage
            custom_leverage: Override leverage
            force_trade: Force trade even if risk limits exceeded

        Returns:
            Tuple of (PositionSize or None, metadata dict)
        """
        metadata = {
            "symbol": symbol,
            "side": side,
            "account_balance": account_balance,
            "timestamp": datetime.utcnow().isoformat(),
            "warnings": [],
            "rejected": False,
            "rejection_reason": None,
        }

        try:
            # Convert to Decimal for precision
            balance = Decimal(str(account_balance))

            # Check if we already have a position for this symbol
            if symbol in self.current_positions and not force_trade:
                metadata["rejected"] = True
                metadata["rejection_reason"] = f"Position already exists for {symbol}"
                return None, metadata

            # Check position count limit
            if len(self.current_positions) >= self.max_positions and not force_trade:
                metadata["rejected"] = True
                metadata["rejection_reason"] = (
                    f"Maximum positions ({self.max_positions}) reached"
                )
                return None, metadata

            # Calculate composite score for confidence
            score_result = self.scorer.calculate_composite_score(
                symbol=symbol, ticker_data=ticker_data, ohlcv_data=ohlcv_data or []
            )

            confidence = score_result["confidence_level"]

            # Skip trades with low confidence unless forced
            if confidence < 0.3 and not force_trade:
                metadata["rejected"] = True
                metadata["rejection_reason"] = f"Low confidence score: {confidence:.3f}"
                return None, metadata

            # Get optimal leverage if not provided
            if custom_leverage is None:
                optimal_leverage = self.position_sizer.get_optimal_leverage(
                    symbol=symbol, ticker_data=ticker_data, ohlcv_data=ohlcv_data
                )
            else:
                optimal_leverage = custom_leverage

            # Adjust risk based on portfolio risk
            available_risk = self._calculate_available_risk()

            if custom_risk_percent is not None:
                risk_percent = Decimal(str(custom_risk_percent))
            else:
                # Base risk adjusted by confidence and portfolio risk
                risk_percent = self.base_risk_per_trade * Decimal(str(confidence))
                risk_percent = min(risk_percent, available_risk)

            # Calculate position size
            position_size = self.position_sizer.calculate_position_size(
                symbol=symbol,
                account_balance=balance,
                ticker_data=ticker_data,
                ohlcv_data=ohlcv_data,
                custom_risk_percent=risk_percent,
                custom_leverage=optimal_leverage,
                side=side,
            )

            # Additional checks
            if position_size.quantity <= 0:
                metadata["rejected"] = True
                metadata["rejection_reason"] = (
                    "Calculated position size is zero or negative"
                )
                return None, metadata

            # Check if position fits within portfolio risk
            trade_risk = position_size.risk_percent
            total_risk_after = self.current_total_risk + trade_risk

            if total_risk_after > self.max_total_risk and not force_trade:
                metadata["warnings"].append(
                    f"Trade would exceed total portfolio risk: "
                    f"{total_risk_after:.2%} > {self.max_total_risk:.2%}"
                )
                # Reduce position size to fit within risk limits
                max_allowed_risk = self.max_total_risk - self.current_total_risk
                if max_allowed_risk > 0:
                    position_size = self.position_sizer.calculate_position_size(
                        symbol=symbol,
                        account_balance=balance,
                        ticker_data=ticker_data,
                        ohlcv_data=ohlcv_data,
                        custom_risk_percent=max_allowed_risk,
                        custom_leverage=optimal_leverage,
                        side=side,
                    )
                    metadata["warnings"].append(
                        f"Position size reduced to fit portfolio risk limits"
                    )
                else:
                    metadata["rejected"] = True
                    metadata["rejection_reason"] = "Portfolio risk limit reached"
                    return None, metadata

            # Add metadata
            metadata.update(
                {
                    "position_size": position_size.to_dict(),
                    "score_result": score_result,
                    "optimal_leverage": optimal_leverage,
                    "trade_risk": float(trade_risk),
                    "portfolio_risk_before": float(self.current_total_risk),
                    "portfolio_risk_after": float(self.current_total_risk + trade_risk),
                }
            )

            logger.info(
                f"Position size calculated for {symbol}: "
                f"Quantity={position_size.quantity}, "
                f"Risk={position_size.risk_percent:.2%}, "
                f"Leverage={position_size.leverage}x"
            )

            return position_size, metadata

        except Exception as e:
            logger.error(f"Position sizing calculation failed for {symbol}: {e}")
            metadata["rejected"] = True
            metadata["rejection_reason"] = f"Calculation error: {str(e)}"
            return None, metadata

    def add_position(
        self, symbol: str, position_size: PositionSize, side: str, entry_price: float
    ) -> None:
        """
        Add a new position to the tracking system.

        Args:
            symbol: Trading symbol
            position_size: Calculated position size
            side: "long" or "short"
            entry_price: Entry price
        """
        self.current_positions[symbol] = {
            "quantity": float(position_size.quantity),
            "notional_value": float(position_size.notional_value),
            "initial_margin": float(position_size.initial_margin),
            "risk_percent": float(position_size.risk_percent),
            "leverage": position_size.leverage,
            "side": side,
            "entry_price": entry_price,
            "entry_time": datetime.utcnow().isoformat(),
            "liquidation_price": float(position_size.liquidation_price),
        }

        self.current_total_risk += position_size.risk_percent

        logger.info(
            f"Position added: {symbol} {side} "
            f"Quantity={position_size.quantity} @ {entry_price}, "
            f"Portfolio risk={self.current_total_risk:.2%}"
        )

    def remove_position(self, symbol: str) -> None:
        """
        Remove a position from the tracking system.

        Args:
            symbol: Trading symbol to remove
        """
        if symbol in self.current_positions:
            position = self.current_positions[symbol]
            self.current_total_risk -= Decimal(str(position["risk_percent"]))
            del self.current_positions[symbol]

            logger.info(
                f"Position removed: {symbol}, "
                f"Portfolio risk={self.current_total_risk:.2%}"
            )

    def update_position_pnl(self, symbol: str, current_price: float) -> Optional[float]:
        """
        Update position P&L based on current price.

        Args:
            symbol: Trading symbol
            current_price: Current market price

        Returns:
            Current P&L as percentage or None if position not found
        """
        if symbol not in self.current_positions:
            return None

        position = self.current_positions[symbol]
        entry_price = position["entry_price"]
        side = position["side"]

        if side.lower() == "long":
            pnl_pct = (current_price - entry_price) / entry_price
        else:  # short
            pnl_pct = (entry_price - current_price) / entry_price

        position["current_price"] = current_price
        position["pnl_percent"] = pnl_pct
        position["last_updated"] = datetime.utcnow().isoformat()

        return pnl_pct

    def _calculate_available_risk(self) -> Decimal:
        """
        Calculate available risk for new trades.

        Returns:
            Available risk percentage as Decimal
        """
        if self.current_total_risk >= self.max_total_risk:
            return Decimal("0")

        remaining_risk = self.max_total_risk - self.current_total_risk

        # Divide remaining risk by remaining position slots
        remaining_slots = self.max_positions - len(self.current_positions)
        if remaining_slots <= 0:
            return Decimal("0")

        return remaining_risk / remaining_slots

    def get_portfolio_summary(self) -> Dict[str, Any]:
        """
        Get summary of current positions and portfolio risk.

        Returns:
            Portfolio summary dict
        """
        total_notional = sum(
            p["notional_value"] for p in self.current_positions.values()
        )
        total_margin = sum(p["initial_margin"] for p in self.current_positions.values())

        return {
            "total_positions": len(self.current_positions),
            "max_positions": self.max_positions,
            "total_portfolio_risk": float(self.current_total_risk),
            "max_portfolio_risk": float(self.max_total_risk),
            "total_notional_value": total_notional,
            "total_margin_used": total_margin,
            "positions": list(self.current_positions.values()),
            "risk_utilization": float(self.current_total_risk / self.max_total_risk),
            "position_utilization": len(self.current_positions) / self.max_positions,
        }

    def should_reduce_position(
        self,
        symbol: str,
        current_price: float,
        ticker_data: FuturesTickerData,
        ohlcv_data: Optional[List[FuturesOHLCVData]] = None,
    ) -> Tuple[bool, str, float]:
        """
        Determine if a position should be reduced based on current conditions.

        Args:
            symbol: Trading symbol
            current_price: Current market price
            ticker_data: Current ticker data
            ohlcv_data: Recent OHLCV data

        Returns:
            Tuple of (should_reduce, reason, confidence)
        """
        if symbol not in self.current_positions:
            return False, "Position not found", 0.0

        position = self.current_positions[symbol]
        side = position["side"]
        entry_price = position["entry_price"]

        # Calculate current P&L
        if side.lower() == "long":
            pnl_pct = (current_price - entry_price) / entry_price
        else:
            pnl_pct = (entry_price - current_price) / entry_price

        reasons = []
        confidence = 0.0

        # Check for stop loss conditions
        if pnl_pct < -0.05:  # 5% loss
            reasons.append("stop_loss_triggered")
            confidence += 0.8

        # Check for take profit conditions
        if pnl_pct > 0.10:  # 10% profit
            reasons.append("take_profit_opportunity")
            confidence += 0.6

        # Check score deterioration
        try:
            score_result = self.scorer.calculate_composite_score(
                symbol=symbol, ticker_data=ticker_data, ohlcv_data=ohlcv_data or []
            )

            if score_result["confidence_level"] < 0.3:
                reasons.append("score_deteriorated")
                confidence += 0.4
        except Exception as e:
            logger.warning(f"Failed to check score for {symbol}: {e}")

        should_reduce = len(reasons) >= 1 or confidence > 0.6
        reason = ", ".join(reasons) if reasons else "none"

        return should_reduce, reason, min(confidence, 1.0)
