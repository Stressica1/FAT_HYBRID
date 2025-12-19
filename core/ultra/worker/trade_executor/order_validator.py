import logging
import asyncio
from typing import Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta
import json

logger = logging.getLogger(__name__)


@dataclass
class OrderValidationResult:
    is_valid: bool
    error_msg: str = ""
    corrected_size: Optional[float] = None
    notional_value: float = 0.0
    required_size: Optional[float] = None


class OrderValidator:
    """Validates orders against Bitget contract minimums with caching and retry logic."""

    def __init__(self, contract_config: dict = None, cache_ttl: int = 3600):
        """
        Initialize validator.

        Args:
            contract_config: Dict of symbol -> config with minTradeNum, minTradeUSDT, volumePlace
            cache_ttl: Contract config cache TTL in seconds
        """
        self.contract_config = contract_config or {}
        self.cache_ttl = cache_ttl
        self.config_cache_time = {}
        self.validation_history = {}  # Track rejections to adjust future signals

    def get_contract_config(self, symbol: str) -> dict:
        """Get contract config with caching, fetching fresh if needed."""
        # Check cache validity
        if symbol in self.config_cache_time:
            if datetime.now() - self.config_cache_time[symbol] < timedelta(
                seconds=self.cache_ttl
            ):
                return self.contract_config.get(symbol, {})

        # For this example, return stored config
        return self.contract_config.get(symbol, {})

    async def validate_order(
        self,
        symbol: str,
        side: str,
        size: float,
        price: float,
        account_id: str = "default",
    ) -> OrderValidationResult:
        """
        Validate order against contract minimums.

        Returns OrderValidationResult with validation status and corrections if applicable.
        """
        try:
            config = self.get_contract_config(symbol)

            # Extract minimums with safe defaults (Bitget standard)
            min_trade_num = float(config.get("minTradeNum", 0.01))
            min_trade_usdt = float(config.get("minTradeUSDT", 5.0))
            volume_place = int(config.get("volumePlace", 2))
            price_place = int(config.get("pricePlace", 1))

            # Round price and size to contract precision
            rounded_price = round(price, price_place)
            rounded_size = round(size, volume_place)
            notional_value = rounded_size * rounded_price

            # Validation 1: Minimum contract size
            if rounded_size < min_trade_num:
                required_size = min_trade_num
                error_msg = (
                    f"{symbol}: Size {rounded_size} < minimum {min_trade_num} "
                    f"(precision: {volume_place} decimals). "
                    f"Minimum order: {required_size} units"
                )
                logger.warning(f"[{account_id}] {error_msg}")

                # Track for signal adjustment
                self._record_rejection(
                    symbol, account_id, "min_size", size, min_trade_num
                )

                return OrderValidationResult(
                    is_valid=False,
                    error_msg=error_msg,
                    required_size=required_size,
                    notional_value=notional_value,
                )

            # Validation 2: Minimum notional value in USDT
            if notional_value < min_trade_usdt:
                required_size = min_trade_usdt / rounded_price
                required_size = round(required_size, volume_place)

                error_msg = (
                    f"{symbol}: Notional value ${notional_value:.2f} < minimum ${min_trade_usdt} "
                    f"(at price {rounded_price}). "
                    f"Need ~{required_size} {symbol.split('USDT')[0]} "
                    f"(~${required_size * rounded_price:.2f})"
                )
                logger.warning(f"[{account_id}] {error_msg}")

                # Track for signal adjustment
                self._record_rejection(
                    symbol, account_id, "min_usdt", notional_value, min_trade_usdt
                )

                return OrderValidationResult(
                    is_valid=False,
                    error_msg=error_msg,
                    corrected_size=required_size,
                    notional_value=notional_value,
                    required_size=required_size,
                )

            logger.debug(
                f"[{account_id}] Order valid: {symbol} {side} {rounded_size} @ "
                f"{rounded_price} = ${notional_value:.2f}"
            )

            return OrderValidationResult(
                is_valid=True,
                corrected_size=rounded_size,
                notional_value=notional_value,
            )

        except Exception as e:
            logger.error(f"[{account_id}] Validation error for {symbol}: {str(e)}")
            return OrderValidationResult(
                is_valid=False, error_msg=f"Validation exception: {str(e)}"
            )

    def _record_rejection(
        self,
        symbol: str,
        account_id: str,
        reason: str,
        attempted_value: float,
        minimum_value: float,
    ):
        """Record rejection for analysis and signal adjustment."""
        key = f"{account_id}:{symbol}"
        if key not in self.validation_history:
            self.validation_history[key] = {
                "rejections": 0,
                "reasons": {},
                "last_rejection": None,
            }

        history = self.validation_history[key]
        history["rejections"] += 1
        history["last_rejection"] = datetime.now().isoformat()

        if reason not in history["reasons"]:
            history["reasons"][reason] = {
                "count": 0,
                "last_attempted": attempted_value,
                "minimum_required": minimum_value,
            }

        history["reasons"][reason]["count"] += 1
        history["reasons"][reason]["last_attempted"] = attempted_value

    def get_rejection_stats(self, account_id: str = None) -> dict:
        """Get rejection statistics for diagnostics."""
        if account_id:
            return {
                k: v
                for k, v in self.validation_history.items()
                if k.startswith(f"{account_id}:")
            }
        return self.validation_history

    def set_contract_config(self, symbol: str, config: dict):
        """Update contract configuration (typically from Bitget API)."""
        self.contract_config[symbol] = config
        self.config_cache_time[symbol] = datetime.now()
        logger.debug(
            f"Updated config for {symbol}: min={config.get('minTradeNum')}, "
            f"minUSDT={config.get('minTradeUSDT')}, volumePlace={config.get('volumePlace')}"
        )

    def update_configs_batch(self, configs: dict):
        """Batch update multiple symbols (from /api/v2/mix/market/config endpoint)."""
        for symbol, config in configs.items():
            self.set_contract_config(symbol, config)
        logger.info(f"Updated {len(configs)} contract configurations")


class OrderSizeCalculator:
    """Calculate optimal order sizes respecting minimums."""

    def __init__(self, validator: OrderValidator):
        self.validator = validator

    async def calculate_size(
        self,
        symbol: str,
        capital_allocated: float,  # USD to allocate
        current_price: float,
        target_position_pct: float = 1.0,  # % of capital to use
        account_id: str = "default",
    ) -> Tuple[float, bool, str]:
        """
        Calculate position size respecting contract minimums.

        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            capital_allocated: USD amount to allocate
            current_price: Current market price
            target_position_pct: % of capital to actually use (0-1)
            account_id: Account identifier for logging

        Returns:
            (calculated_size, is_valid, status_message)
        """
        try:
            config = self.validator.get_contract_config(symbol)

            min_trade_num = float(config.get("minTradeNum", 0.01))
            min_trade_usdt = float(config.get("minTradeUSDT", 5.0))
            volume_place = int(config.get("volumePlace", 2))

            # Apply position % allocation
            usable_capital = capital_allocated * target_position_pct

            # Calculate ideal size
            ideal_size = usable_capital / current_price
            ideal_size = round(ideal_size, volume_place)

            # Check against minimum contract size
            if ideal_size < min_trade_num:
                msg = (
                    f"[{account_id}] {symbol}: Calculated size {ideal_size} "
                    f"< minimum {min_trade_num}. Need ${min_trade_usdt} minimum. "
                    f"Current allocation: ${usable_capital:.2f}"
                )
                logger.warning(msg)
                return ideal_size, False, msg

            # Check notional value
            notional = ideal_size * current_price
            if notional < min_trade_usdt:
                required_size = round(min_trade_usdt / current_price, volume_place)
                msg = (
                    f"[{account_id}] {symbol}: Notional ${notional:.2f} "
                    f"< minimum ${min_trade_usdt}. Need {required_size} {symbol.split('USDT')[0]}"
                )
                logger.warning(msg)
                return required_size, False, msg

            logger.info(
                f"[{account_id}] {symbol} size calculated: {ideal_size} "
                f"(${notional:.2f}) from ${usable_capital:.2f}"
            )
            return ideal_size, True, "Valid"

        except Exception as e:
            msg = f"[{account_id}] Size calculation error for {symbol}: {str(e)}"
            logger.error(msg)
            return 0.0, False, msg


class BatchOrderValidator:
    """Validate multiple orders in parallel with circuit breaker."""

    def __init__(self, validator: OrderValidator, max_concurrent: int = 10):
        self.validator = validator
        self.max_concurrent = max_concurrent
        self.circuit_open = False
        self.consecutive_failures = 0
        self.failure_threshold = 5

    async def validate_batch(
        self,
        orders: list,  # [{'symbol': 'BTCUSDT', 'side': 'buy', 'size': 0.01, 'price': 40000, 'account_id': 'acct1'}, ...]
        account_id: str = "default",
    ) -> dict:
        """
        Validate multiple orders with semaphore to respect rate limits.

        Returns dict with {'valid': [...], 'invalid': [...], 'circuit_open': bool}
        """
        if self.circuit_open:
            logger.error(f"[{account_id}] Circuit breaker OPEN - rejecting batch")
            return {
                "valid": [],
                "invalid": orders,
                "circuit_open": True,
                "reason": f"Circuit open after {self.consecutive_failures} consecutive failures",
            }

        semaphore = asyncio.Semaphore(self.max_concurrent)

        async def validate_with_limit(order):
            async with semaphore:
                return await self.validator.validate_order(
                    symbol=order["symbol"],
                    side=order["side"],
                    size=order["size"],
                    price=order["price"],
                    account_id=order.get("account_id", account_id),
                )

        results = await asyncio.gather(
            *[validate_with_limit(order) for order in orders], return_exceptions=True
        )

        valid_orders = []
        invalid_orders = []

        for order, result in zip(orders, results):
            if isinstance(result, Exception):
                logger.error(
                    f"[{account_id}] Validation exception for {order['symbol']}: {result}"
                )
                invalid_orders.append({**order, "error": str(result)})
                self.consecutive_failures += 1
            elif result.is_valid:
                valid_orders.append({**order, "corrected_size": result.corrected_size})
                self.consecutive_failures = 0
            else:
                invalid_orders.append({**order, "error": result.error_msg})
                self.consecutive_failures += 1

        # Check circuit breaker
        if self.consecutive_failures >= self.failure_threshold:
            self.circuit_open = True
            logger.error(
                f"[{account_id}] Circuit breaker OPEN - {self.consecutive_failures} failures"
            )

        return {
            "valid": valid_orders,
            "invalid": invalid_orders,
            "circuit_open": self.circuit_open,
            "valid_count": len(valid_orders),
            "invalid_count": len(invalid_orders),
        }

    def reset_circuit(self):
        """Reset circuit breaker after issue is resolved."""
        self.circuit_open = False
        self.consecutive_failures = 0
        logger.info("Circuit breaker RESET")
