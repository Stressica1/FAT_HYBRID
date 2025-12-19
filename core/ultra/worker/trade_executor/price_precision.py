import logging
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)


class PricePrecisionManager:
    """Handle Bitget's strict price precision requirements"""

    def __init__(self, executor) -> None:
        self.executor = executor
        self._precision_cache: Dict[str, Dict[str, float]] = {}

    async def get_symbol_precision(self, symbol: str) -> Dict[str, float]:
        """Fetch symbol precision rules from Bitget contracts endpoint."""
        bitget_symbol = symbol.replace("/", "").replace(":", "")

        if bitget_symbol in self._precision_cache:
            return self._precision_cache[bitget_symbol]

        endpoint = "/api/v2/mix/market/contracts"
        params = {"productType": "usdt-futures"}

        try:
            response = await self.executor._make_request("GET", endpoint, params=params)

            if not response or "data" not in response:
                logger.error(
                    "Invalid contracts response when fetching precision for %s",
                    bitget_symbol,
                )
                return self._default_precision()

            for contract in response["data"]:
                if contract.get("symbol") == bitget_symbol:
                    price_precision = int(contract.get("pricePlace", 5))
                    quantity_precision = int(contract.get("volumePlace", 0))

                    precision_data: Dict[str, float] = {
                        "price_precision": price_precision,
                        "quantity_precision": quantity_precision,
                        "min_quantity": float(contract.get("minTradeNum", 1)),
                        "quantity_step": float(contract.get("sizeMultiplier", 1)),
                        "tick_size": float(Decimal(10) ** -price_precision),
                        "min_notional": float(contract.get("minTradeUSDT", 5)),
                    }

                    self._precision_cache[bitget_symbol] = precision_data

                    logger.info(
                        "Precision rules for %s: price=%s, qty=%s, tick_size=%s",
                        bitget_symbol,
                        price_precision,
                        quantity_precision,
                        precision_data["tick_size"],
                    )

                    return precision_data

            logger.warning(
                "Symbol %s not found in contracts, using default precision",
                bitget_symbol,
            )
            return self._default_precision()

        except Exception as exc:  # defensive: never propagate precision issues
            logger.error(
                "Failed to fetch precision for %s: %s",
                bitget_symbol,
                exc,
                exc_info=True,
            )
            return self._default_precision()

    @staticmethod
    def _default_precision() -> Dict[str, float]:
        """Conservative default precision when exchange data is unavailable."""
        return {
            "price_precision": 5,
            "quantity_precision": 0,
            "min_quantity": 1.0,
            "quantity_step": 1.0,
            "tick_size": 0.00001,
            "min_notional": 5.0,
        }

    def format_price(self, price: float, precision: int, round_up: bool = False) -> str:
        """Format price to exact decimal places required by exchange."""
        decimal_price = Decimal(str(price))
        quantizer = Decimal(10) ** -precision
        rounding_mode = ROUND_UP if round_up else ROUND_DOWN
        formatted = decimal_price.quantize(quantizer, rounding=rounding_mode)
        return str(formatted)

    def format_quantity(self, quantity: float, precision: int) -> str:
        """Format quantity to exchange precision using ROUND_DOWN."""
        decimal_qty = Decimal(str(quantity))
        quantizer = Decimal(10) ** -precision
        formatted = decimal_qty.quantize(quantizer, rounding=ROUND_DOWN)
        return str(formatted)

    async def format_tpsl_prices(
        self,
        symbol: str,
        entry_price: float,
        tp_price: float,
        sl_price: float,
        side: str,
    ) -> Tuple[str, str]:
        """Format TP/SL prices according to Bitget's precision requirements."""
        precision_info = await self.get_symbol_precision(symbol)
        price_precision = int(precision_info["price_precision"])

        side_lower = side.lower()

        if side_lower == "short":
            # Short: TP below entry (profit) -> round down; SL above entry (loss) -> round up
            formatted_tp = self.format_price(tp_price, price_precision, round_up=False)
            formatted_sl = self.format_price(sl_price, price_precision, round_up=True)
        else:
            # Long: TP above entry (profit) -> round up; SL below entry (loss) -> round down
            formatted_tp = self.format_price(tp_price, price_precision, round_up=True)
            formatted_sl = self.format_price(sl_price, price_precision, round_up=False)

        logger.debug(
            "Formatted TP/SL for %s %s: TP %0.12f -> %s, SL %0.12f -> %s (precision=%s)",
            side,
            symbol,
            tp_price,
            formatted_tp,
            sl_price,
            formatted_sl,
            price_precision,
        )

        return formatted_tp, formatted_sl

    def validate_price_precision(
        self,
        price: float,
        precision: int,
        label: str = "price",
    ) -> Tuple[bool, Optional[str]]:
        """Validate that price does not exceed the allowed number of decimal places."""
        price_str = f"{price:.20f}".rstrip("0").rstrip(".")

        if "." in price_str:
            decimal_places = len(price_str.split(".")[1])
            if decimal_places > precision:
                return (
                    False,
                    f"{label} has {decimal_places} decimals but exchange requires {precision} (value: {price})",
                )

        return True, None
