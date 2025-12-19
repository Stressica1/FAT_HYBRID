"""
Bitget Precision Adapter - Enforces checkBDScale compliance for all symbols

This adapter ensures that all prices sent to Bitget match both:
1. Tick size requirements (minimum price movement)
2. Decimal scale requirements (number of decimal places)

Error code 40808 (checkBDScale) occurs when trigger prices don't match the
allowed scale for a symbol. This adapter prevents that error.
"""

from decimal import Decimal, ROUND_FLOOR, getcontext
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class BitgetPrecisionAdapter:
    """
    Unified adapter for Bitget price and quantity precision enforcement.

    Handles the checkBDScale error by ensuring all prices match the exact
    decimal format required by Bitget for each symbol.
    """

    def __init__(self):
        # Cache for symbol precision info
        self._price_precision: Dict[str, int] = {}  # symbol -> decimal places
        self._tick_size: Dict[str, Decimal] = {}  # symbol -> minimum tick
        self._qty_precision: Dict[str, int] = {}  # symbol -> quantity decimal places
        self._qty_step: Dict[str, Decimal] = {}  # symbol -> minimum quantity step

        # Hardcoded precision mappings for known problematic symbols
        # These are fallbacks if API data is missing
        self._fallback_precisions = {
            # Format: symbol: (price_decimals, qty_decimals)
            "LRCUSDT": (5, 1),
            "ATOMUSDT": (4, 1),
            "AVAXUSDT": (3, 1),
            "BTCUSDT": (2, 3),
            "ETHUSDT": (2, 2),
            "BNBUSDT": (3, 2),
            "SOLUSDT": (3, 1),
            "ADAUSDT": (5, 0),
            "DOGEUSDT": (6, 0),
            "SHIBUSDT": (8, 0),
            "PEPEUSDT": (8, 0),
            "XRPUSDT": (4, 0),
            "DOTUSDT": (3, 0),
            "MATICUSDT": (4, 0),
            "LINKUSDT": (3, 1),
            "UNIUSDT": (3, 1),
            "LTCUSDT": (2, 2),
            "BCHUSDT": (2, 3),
            "FILUSDT": (4, 1),
            "ETCUSDT": (3, 1),
            "XLMUSDT": (5, 0),
            "VETUSDT": (5, 0),
            "THETAUSDT": (4, 1),
            "ICPUSDT": (3, 1),
            "TRXUSDT": (5, 0),
            "EOSUSDT": (4, 1),
            "XMRUSDT": (2, 3),
            "AAVEUSDT": (2, 3),
            "MKRUSDT": (2, 3),
            "COMPUSDT": (2, 3),
        }

    def update_symbol_info(
        self,
        symbol: str,
        price_place: Optional[str] = None,
        price_tick: Optional[str] = None,
        volume_place: Optional[str] = None,
        size_multiplier: Optional[str] = None,
    ) -> None:
        """
        Update precision information for a symbol from API data.

        Args:
            symbol: Bitget symbol format (e.g., "BTCUSDT")
            price_place: Number of decimal places for price (string from API)
            price_tick: Minimum tick size for price
            volume_place: Number of decimal places for quantity
            size_multiplier: Minimum step size for quantity
        """
        # Handle price precision
        if price_place and price_place.isdigit():
            price_decimals = int(price_place)
            self._price_precision[symbol] = price_decimals

            # Calculate tick size from decimal places
            if price_decimals == 0:
                tick = Decimal("1")
            else:
                tick = Decimal(f"0.{'0' * (price_decimals - 1)}1")
            self._tick_size[symbol] = tick
        elif price_tick:
            # Derive decimals from tick size
            tick = Decimal(str(price_tick))
            self._tick_size[symbol] = tick
            # Count decimal places in tick
            tick_str = format(tick, "f")
            if "." in tick_str:
                decimals = len(tick_str.split(".")[1].rstrip("0"))
                self._price_precision[symbol] = decimals
            else:
                self._price_precision[symbol] = 0
        else:
            # Use fallback
            self._apply_fallback_precision(symbol)

        # Handle quantity precision
        if volume_place and volume_place.isdigit():
            self._qty_precision[symbol] = int(volume_place)
            # Calculate step from decimal places
            if int(volume_place) == 0:
                step = Decimal("1")
            else:
                step = Decimal(f"0.{'0' * (int(volume_place) - 1)}1")
            self._qty_step[symbol] = step
        elif size_multiplier:
            step = Decimal(str(size_multiplier))
            self._qty_step[symbol] = step
            # Derive precision from step
            step_str = format(step, "f")
            if "." in step_str:
                decimals = len(step_str.split(".")[1].rstrip("0"))
                self._qty_precision[symbol] = decimals
            else:
                self._qty_precision[symbol] = 0
        else:
            # Use fallback
            if symbol in self._fallback_precisions:
                self._qty_precision[symbol] = self._fallback_precisions[symbol][1]
                self._qty_step[symbol] = (
                    Decimal(f"0.{'0' * (self._fallback_precisions[symbol][1] - 1)}1")
                    if self._fallback_precisions[symbol][1] > 0
                    else Decimal("1")
                )

    def _apply_fallback_precision(self, symbol: str) -> None:
        """Apply fallback precision for symbol if API data is missing."""
        if symbol in self._fallback_precisions:
            price_decimals, qty_decimals = self._fallback_precisions[symbol]
            self._price_precision[symbol] = price_decimals

            # Calculate tick size
            if price_decimals == 0:
                tick = Decimal("1")
            else:
                tick = Decimal(f"0.{'0' * (price_decimals - 1)}1")
            self._tick_size[symbol] = tick
        else:
            # Generic fallback
            base_symbol = symbol.replace("USDT", "")
            if base_symbol in ["BTC", "ETH"]:
                self._price_precision[symbol] = 2
                self._tick_size[symbol] = Decimal("0.01")
            elif base_symbol in ["SHIB", "PEPE", "BONK"]:
                self._price_precision[symbol] = 8
                self._tick_size[symbol] = Decimal("0.00000001")
            else:
                self._price_precision[symbol] = 4
                self._tick_size[symbol] = Decimal("0.0001")

    def normalize_price(self, symbol: str, price: float | Decimal | str) -> Decimal:
        """
        Normalize price to match Bitget's checkBDScale requirements.

        This method:
        1. Snaps price to valid tick size
        2. Formats to exact decimal places

        Args:
            symbol: Bitget symbol format (e.g., "BTCUSDT")
            price: Price to normalize

        Returns:
            Normalized price as Decimal with correct precision
        """
        # Convert to Decimal
        if isinstance(price, str):
            price = Decimal(price)
        elif isinstance(price, float):
            price = Decimal(str(price))
        else:
            price = Decimal(price)

        # Ensure we have precision info
        if symbol not in self._tick_size:
            self._apply_fallback_precision(symbol)

        # Get tick size and precision
        tick = self._tick_size[symbol]
        precision = self._price_precision[symbol]

        # Snap to tick size (floor)
        steps = (price / tick).to_integral_value(rounding=ROUND_FLOOR)
        snapped = steps * tick

        # Quantize to exact decimal places
        if precision == 0:
            quantized = snapped.quantize(Decimal("1"), rounding=ROUND_FLOOR)
        else:
            quantize_str = f"0.{'0' * precision}"
            quantized = snapped.quantize(Decimal(quantize_str), rounding=ROUND_FLOOR)

        # Log significant adjustments
        if abs(quantized - price) / price > Decimal("0.001"):
            logger.info(
                f"Price normalized for {symbol}: {price} -> {quantized} "
                f"(tick: {tick}, precision: {precision})"
            )

        return quantized

    def normalize_quantity(
        self, symbol: str, quantity: float | Decimal | str
    ) -> Decimal:
        """
        Normalize quantity to match Bitget's requirements.

        Args:
            symbol: Bitget symbol format
            quantity: Quantity to normalize

        Returns:
            Normalized quantity as Decimal
        """
        # Convert to Decimal
        if isinstance(quantity, str):
            quantity = Decimal(quantity)
        elif isinstance(quantity, float):
            quantity = Decimal(str(quantity))
        else:
            quantity = Decimal(quantity)

        # Ensure we have precision info
        if symbol not in self._qty_step:
            if symbol in self._fallback_precisions:
                _, qty_decimals = self._fallback_precisions[symbol]
                self._qty_precision[symbol] = qty_decimals
                if qty_decimals == 0:
                    step = Decimal("1")
                else:
                    step = Decimal(f"0.{'0' * (qty_decimals - 1)}1")
                self._qty_step[symbol] = step
            else:
                # Default fallback
                self._qty_step[symbol] = Decimal("1")
                self._qty_precision[symbol] = 0

        # Get step and precision
        step = self._qty_step[symbol]
        precision = self._qty_precision[symbol]

        # Snap to step size (floor)
        steps = (quantity / step).to_integral_value(rounding=ROUND_FLOOR)
        snapped = steps * step

        # Quantize to exact decimal places
        if precision == 0:
            quantized = snapped.quantize(Decimal("1"), rounding=ROUND_FLOOR)
        else:
            quantize_str = f"0.{'0' * precision}"
            quantized = snapped.quantize(Decimal(quantize_str), rounding=ROUND_FLOOR)

        return quantized

    def format_price(self, symbol: str, price: float | Decimal | str) -> str:
        """
        Format price to string with correct decimal places.

        This is the key method that prevents checkBDScale errors.

        Args:
            symbol: Bitget symbol format
            price: Price to format

        Returns:
            Price formatted as string with exact decimal places
        """
        normalized = self.normalize_price(symbol, price)
        precision = self._price_precision.get(symbol, 4)

        # Format with exact decimal places
        if precision == 0:
            return format(normalized, "f")
        else:
            return f"{normalized:.{precision}f}"

    def format_quantity(self, symbol: str, quantity: float | Decimal | str) -> str:
        """
        Format quantity to string with correct decimal places.
        """
        normalized = self.normalize_quantity(symbol, quantity)
        precision = self._qty_precision.get(symbol, 0)

        # Format with exact decimal places
        if precision == 0:
            return format(normalized, "f")
        else:
            return f"{normalized:.{precision}f}"

    def get_symbol_info(self, symbol: str) -> Dict:
        """Get precision info for a symbol."""
        if symbol not in self._tick_size:
            self._apply_fallback_precision(symbol)

        return {
            "price_precision": self._price_precision.get(symbol, 4),
            "tick_size": self._tick_size.get(symbol, Decimal("0.0001")),
            "qty_precision": self._qty_precision.get(symbol, 0),
            "qty_step": self._qty_step.get(symbol, Decimal("1")),
        }


# Global instance for use across the system
precision_adapter = BitgetPrecisionAdapter()
