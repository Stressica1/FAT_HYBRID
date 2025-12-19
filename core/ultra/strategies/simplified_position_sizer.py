#!/usr/bin/env python3
"""
Simplified Position Sizer for FATDOG V2
=======================================
Position sizing that works with available futures data and integrates with the validated scoring system.
Uses account balance, risk per trade, leverage, and stop-loss distance for optimal sizing.
"""

import logging
from typing import Dict, Optional, Tuple
from decimal import Decimal, ROUND_DOWN
from dataclasses import dataclass

from ..data.futures_data_structures import FuturesTickerData, FuturesOHLCVData
from ..weights.bulletproof_weights_system import WeightCalculator

logger = logging.getLogger(__name__)


@dataclass
class PositionSize:
    """Position size calculation result"""

    quantity: Decimal  # Contract quantity
    notional_value: Decimal  # USD value of position
    initial_margin: Decimal  # Required margin
    liquidation_price: Decimal  # Estimated liquidation price
    risk_amount: Decimal  # Amount at risk (stop loss * quantity)
    risk_percent: Decimal  # Risk as % of account balance
    leverage: int  # Applied leverage

    def to_dict(self) -> Dict:
        return {
            "quantity": float(self.quantity),
            "notional_value": float(self.notional_value),
            "initial_margin": float(self.initial_margin),
            "liquidation_price": float(self.liquidation_price),
            "risk_amount": float(self.risk_amount),
            "risk_percent": float(self.risk_percent),
            "leverage": self.leverage,
        }


class SimplifiedPositionSizer:
    """
    Simplified position sizing for futures trading using available data.

    Core formula:
    position_size = (account_balance * risk_per_trade) / (stop_loss_distance * leverage)
    """

    def __init__(
        self,
        base_risk_per_trade: Decimal = Decimal("0.02"),  # 2% risk per trade
        max_risk_per_trade: Decimal = Decimal("0.05"),  # 5% max risk
        min_margin_ratio: Decimal = Decimal("0.05"),  # 5% minimum margin
        max_leverage: int = 125,  # Bitget max leverage
        default_leverage: int = 20,  # Default safe leverage
    ):
        """
        Initialize the simplified position sizer.

        Args:
            base_risk_per_trade: Default risk percentage per trade
            max_risk_per_trade: Maximum allowed risk per trade
            min_margin_ratio: Minimum margin ratio requirement
            max_leverage: Maximum allowed leverage
            default_leverage: Default leverage to use
        """
        self.base_risk_per_trade = base_risk_per_trade
        self.max_risk_per_trade = max_risk_per_trade
        self.min_margin_ratio = min_margin_ratio
        self.max_leverage = max_leverage
        self.default_leverage = default_leverage

        # Initialize scoring system
        self.scorer = WeightCalculator()

    def calculate_position_size(
        self,
        symbol: str,
        account_balance: Decimal,
        ticker_data: FuturesTickerData,
        ohlcv_data: Optional[list] = None,
        custom_risk_percent: Optional[Decimal] = None,
        custom_leverage: Optional[int] = None,
        side: str = "long",
    ) -> PositionSize:
        """
        Calculate optimal position size based on account balance, risk, and market conditions.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            account_balance: Available account balance in USDT
            ticker_data: Current ticker data
            ohlcv_data: Recent OHLCV data for volatility calculation
            custom_risk_percent: Override default risk per trade
            custom_leverage: Override default leverage
            side: "long" or "short"

        Returns:
            PositionSize with calculated values
        """
        try:
            # Use custom values if provided, otherwise use defaults
            risk_percent = custom_risk_percent or self.base_risk_per_trade
            leverage = custom_leverage or self.default_leverage

            # Ensure leverage is within limits
            leverage = min(max(leverage, 1), self.max_leverage)

            # Calculate score for confidence-based adjustments
            score_result = self.scorer.calculate_composite_score(
                symbol=symbol, ticker_data=ticker_data, ohlcv_data=ohlcv_data or []
            )

            # Adjust risk based on confidence
            confidence = score_result["confidence_level"]
            risk_adjustment = Decimal(str(confidence)).quantize(Decimal("0.01"))
            adjusted_risk = risk_percent * risk_adjustment

            # Ensure we don't exceed max risk
            adjusted_risk = min(adjusted_risk, self.max_risk_per_trade)

            # Calculate stop loss distance based on volatility
            stop_loss_pct = self._calculate_stop_loss_pct(ohlcv_data, side)

            # Calculate position size using core formula
            # position_size = (account_balance * risk_percent) / (stop_loss_distance * leverage)
            risk_amount = account_balance * adjusted_risk
            notional_value = risk_amount / stop_loss_pct

            # Apply leverage to get initial margin requirement
            initial_margin = notional_value / leverage

            # Calculate contract quantity
            current_price = (
                ticker_data.last_price if side == "long" else ticker_data.mark_price
            )
            if current_price <= 0:
                raise ValueError(f"Invalid price for {symbol}: {current_price}")

            quantity = notional_value / current_price

            # Calculate liquidation price (simplified)
            liquidation_price = self._calculate_liquidation_price(
                entry_price=current_price,
                leverage=leverage,
                side=side,
                margin_ratio=self.min_margin_ratio,
            )

            # Apply minimum margin requirement check
            if initial_margin < account_balance * self.min_margin_ratio:
                logger.warning(
                    f"Position size below minimum margin for {symbol}. "
                    f"Adjusting to minimum margin requirement."
                )
                initial_margin = account_balance * self.min_margin_ratio
                notional_value = initial_margin * leverage
                quantity = notional_value / current_price
                risk_amount = notional_value * stop_loss_pct

            # Create result object
            result = PositionSize(
                quantity=quantity.quantize(Decimal("0.001"), rounding=ROUND_DOWN),
                notional_value=notional_value.quantize(
                    Decimal("0.01"), rounding=ROUND_DOWN
                ),
                initial_margin=initial_margin.quantize(
                    Decimal("0.01"), rounding=ROUND_DOWN
                ),
                liquidation_price=liquidation_price.quantize(
                    Decimal("0.0001"), rounding=ROUND_DOWN
                ),
                risk_amount=risk_amount.quantize(Decimal("0.01"), rounding=ROUND_DOWN),
                risk_percent=adjusted_risk.quantize(
                    Decimal("0.0001"), rounding=ROUND_DOWN
                ),
                leverage=leverage,
            )

            logger.info(
                f"Position sized for {symbol}: "
                f"Quantity={result.quantity}, "
                f"Notional=${result.notional_value}, "
                f"Margin=${result.initial_margin}, "
                f"Risk={result.risk_percent:.2%}, "
                f"Leverage={result.leverage}x"
            )

            return result

        except Exception as e:
            logger.error(f"Position sizing failed for {symbol}: {e}")
            # Return minimal position as fallback
            return PositionSize(
                quantity=Decimal("0"),
                notional_value=Decimal("0"),
                initial_margin=Decimal("0"),
                liquidation_price=Decimal("0"),
                risk_amount=Decimal("0"),
                risk_percent=Decimal("0"),
                leverage=1,
            )

    def _calculate_stop_loss_pct(
        self, ohlcv_data: Optional[list], side: str
    ) -> Decimal:
        """
        Calculate stop loss percentage based on volatility.

        Args:
            ohlcv_data: Recent OHLCV data
            side: "long" or "short"

        Returns:
            Stop loss percentage as Decimal
        """
        if not ohlcv_data or len(ohlcv_data) < 14:
            # Default 2% stop if insufficient data
            return Decimal("0.02")

        try:
            # Calculate ATR (Average True Range) for volatility
            atr_sum = Decimal("0")
            for i in range(1, min(15, len(ohlcv_data))):
                high = ohlcv_data[i].high_price
                low = ohlcv_data[i].low_price
                prev_close = ohlcv_data[i - 1].close_price

                true_range = max(
                    high - low, abs(high - prev_close), abs(low - prev_close)
                )
                atr_sum += true_range

            atr = atr_sum / min(14, len(ohlcv_data) - 1)
            current_price = ohlcv_data[-1].close_price

            # Convert ATR to percentage
            atr_pct = (atr / current_price).quantize(Decimal("0.001"))

            # Use 2x ATR for stop loss (common practice)
            stop_loss_pct = atr_pct * Decimal("2")

            # Ensure minimum and maximum stop distances
            stop_loss_pct = max(stop_loss_pct, Decimal("0.01"))  # Min 1%
            stop_loss_pct = min(stop_loss_pct, Decimal("0.05"))  # Max 5%

            return stop_loss_pct

        except Exception as e:
            logger.error(f"Stop loss calculation failed: {e}")
            return Decimal("0.02")  # Fallback to 2%

    def _calculate_liquidation_price(
        self, entry_price: Decimal, leverage: int, side: str, margin_ratio: Decimal
    ) -> Decimal:
        """
        Calculate estimated liquidation price.

        Formula (simplified):
        Long:  liquidation_price = entry_price * (1 - (1 / leverage) + margin_ratio)
        Short: liquidation_price = entry_price * (1 + (1 / leverage) - margin_ratio)

        Args:
            entry_price: Entry price of position
            leverage: Applied leverage
            side: "long" or "short"
            margin_ratio: Maintenance margin ratio

        Returns:
            Estimated liquidation price
        """
        try:
            leverage_decimal = Decimal(str(leverage))

            if side.lower() == "long":
                liquidation_price = entry_price * (
                    Decimal("1") - (Decimal("1") / leverage_decimal) + margin_ratio
                )
            else:  # short
                liquidation_price = entry_price * (
                    Decimal("1") + (Decimal("1") / leverage_decimal) - margin_ratio
                )

            return liquidation_price

        except Exception as e:
            logger.error(f"Liquidation price calculation failed: {e}")
            # Return conservative estimate
            if side.lower() == "long":
                return entry_price * Decimal("0.9")  # 10% below entry
            else:
                return entry_price * Decimal("1.1")  # 10% above entry

    def get_optimal_leverage(
        self,
        symbol: str,
        ticker_data: FuturesTickerData,
        ohlcv_data: Optional[list] = None,
        max_allowed_leverage: Optional[int] = None,
    ) -> int:
        """
        Determine optimal leverage based on market conditions.

        Args:
            symbol: Trading symbol
            ticker_data: Current ticker data
            ohlcv_data: Recent OHLCV data
            max_allowed_leverage: Maximum leverage allowed for this symbol

        Returns:
            Recommended leverage
        """
        try:
            # Get symbol-specific max leverage
            symbol_max_leverage = max_allowed_leverage or self.max_leverage

            # Calculate score to assess market conditions
            score_result = self.scorer.calculate_composite_score(
                symbol=symbol, ticker_data=ticker_data, ohlcv_data=ohlcv_data or []
            )

            volatility_score = score_result["scores"]["volatility"]
            volume_score = score_result["scores"]["volume"]

            # Adjust leverage based on volatility and volume
            if volatility_score < Decimal("0.3"):  # Low volatility
                base_leverage = min(50, symbol_max_leverage)
            elif volatility_score < Decimal("0.7"):  # Medium volatility
                base_leverage = min(25, symbol_max_leverage)
            else:  # High volatility
                base_leverage = min(10, symbol_max_leverage)

            # Further adjust based on volume
            if volume_score < Decimal("0.3"):  # Low volume
                base_leverage = min(base_leverage, 10)
            elif volume_score > Decimal("0.8"):  # High volume
                base_leverage = min(base_leverage * 2, symbol_max_leverage)

            # Ensure leverage is at least 1 and within limits
            optimal_leverage = max(1, min(base_leverage, symbol_max_leverage))

            logger.info(
                f"Optimal leverage for {symbol}: {optimal_leverage}x "
                f"(volatility={volatility_score:.2f}, volume={volume_score:.2f})"
            )

            return optimal_leverage

        except Exception as e:
            logger.error(f"Leverage optimization failed for {symbol}: {e}")
            return self.default_leverage
