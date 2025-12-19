#!/usr/bin/env python3
"""
Balance Manager using Universal Working Client
=============================================
Replaces broken API client with working universal client.
"""

import asyncio
import logging
import os
import time
from typing import Dict, Optional, Tuple
from decimal import Decimal
from universal_working_client import UniversalBitgetClient

logger = logging.getLogger(__name__)


class BalanceManager:
    """Balance manager using working universal client"""

    def __init__(self, base_client):
        """Initialize with base client"""
        self.client = base_client
        self.API_VERSION = "v2"

        self._cache_ttl_seconds = float(os.getenv("FATDOG_BALANCE_CACHE_TTL", "10"))
        self._stale_ok_seconds = float(os.getenv("FATDOG_BALANCE_STALE_OK", "300"))
        self._min_retry_interval_seconds = float(
            os.getenv("FATDOG_BALANCE_MIN_RETRY", "10")
        )
        self._last_balance: Optional[Dict[str, Decimal]] = None
        self._last_balance_ts: float = 0.0
        self._next_allowed_fetch_ts: float = 0.0

        # Use universal client if base_client is not the universal one
        if not hasattr(base_client, "universal_client"):
            from universal_working_client import UniversalBitgetClient

            self.universal_client = UniversalBitgetClient()
        else:
            self.universal_client = base_client.universal_client

        logger.info("✅ BalanceManager initialized with universal working client")

    async def get_account_balance(
        self, product_type: str = "USDT-FUTURES", margin_coin: str = "USDT"
    ) -> Dict[str, Decimal]:
        """Get account balance using working client"""
        try:
            now = time.time()

            # Fresh cache
            if (
                self._last_balance is not None
                and (now - self._last_balance_ts) <= self._cache_ttl_seconds
            ):
                return dict(self._last_balance)

            # Avoid spamming API after failures
            if now < self._next_allowed_fetch_ts and self._last_balance is not None:
                age = now - self._last_balance_ts
                if age <= self._stale_ok_seconds:
                    logger.warning(
                        "⚠️ Balance fetch throttled (backoff active). Using cached balance (age=%.1fs)",
                        age,
                    )
                    return dict(self._last_balance)

            balance_dict = await self.client.get_account_balance(product_type)

            # Convert to Decimal for compatibility
            decimal_balance = {}
            for coin, amount in balance_dict.items():
                decimal_balance[coin] = Decimal(str(amount))

            self._last_balance = dict(decimal_balance)
            self._last_balance_ts = time.time()
            self._next_allowed_fetch_ts = 0.0

            logger.info(f"✅ Account balance retrieved: {decimal_balance}")
            return decimal_balance

        except Exception as e:
            now = time.time()
            self._next_allowed_fetch_ts = max(
                self._next_allowed_fetch_ts, now + self._min_retry_interval_seconds
            )

            if self._last_balance is not None:
                age = now - self._last_balance_ts
                if age <= self._stale_ok_seconds:
                    logger.error(
                        "❌ Balance retrieval failed: %s | using cached balance (age=%.1fs)",
                        e,
                        age,
                    )
                    return dict(self._last_balance)

            logger.error(f"❌ Balance retrieval failed: {e}")
            raise
