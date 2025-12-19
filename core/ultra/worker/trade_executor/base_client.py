#!/usr/bin/env python3
"""
Base Client using Universal Working Client
=========================================
Replaces broken signature implementation with working universal client.
"""

import asyncio
import logging
import random
import time
import traceback
from typing import Dict, Any, Optional
from universal_working_client import UniversalBitgetClient

logger = logging.getLogger(__name__)


class BitgetBaseClient:
    """Base client using working universal client"""

    BASE_URL = "https://api.bitget.com"
    API_VERSION = "v2"

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        passphrase: str,
        timeout: int = 30,
        max_retries: int = 3,
        retry_delay: float = 1.0,
        **kwargs,
    ):
        # Initialize universal client (it will get credentials from env)
        self.universal_client = UniversalBitgetClient(
            api_key=api_key,
            secret_key=secret_key,
            passphrase=passphrase,
        )
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.session = None
        self._failure_count = 0
        self._circuit_open_until = 0.0
        self._circuit_fail_threshold = 5
        self._circuit_reset_seconds = 60.0
        logger.info("✅ BitgetBaseClient initialized with universal working client")

    async def __aenter__(self):
        """Async context manager entry"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        pass

    async def _make_request(
        self, method: str, endpoint: str, params: Optional[Dict] = None, **kwargs
    ) -> Dict[str, Any]:
        """Make request using working universal client"""
        now = time.time()
        if now < self._circuit_open_until:
            raise RuntimeError(
                f"Circuit open for BitgetBaseClient (until {self._circuit_open_until:.0f})"
            )

        try:
            json_data = kwargs.get("json_data")
            last_exc: Exception | None = None
            for attempt in range(max(1, int(self.max_retries))):
                try:
                    result = await self.universal_client.make_request(
                        method,
                        endpoint,
                        params=params,
                        json_data=json_data,
                    )
                    self._failure_count = 0
                    return result
                except Exception as e:
                    last_exc = e
                    msg = str(e).lower()
                    non_retryable = any(
                        s in msg
                        for s in [
                            "missing api credentials",
                            "invalid",
                            "unauthorized",
                            "forbidden",
                            "http 401",
                            "http 403",
                            "code=401",
                            "code=403",
                            "cloudflare",
                            'cloudflare":"block',
                            "signature",
                            "passphrase",
                            "40034",
                            "does not exist",
                        ]
                    )
                    if non_retryable:
                        self._failure_count += 1
                        raise

                    self._failure_count += 1
                    if self._failure_count >= self._circuit_fail_threshold:
                        self._circuit_open_until = (
                            time.time() + self._circuit_reset_seconds
                        )

                    if attempt >= int(self.max_retries) - 1:
                        break

                    base = float(self.retry_delay) * (2**attempt)
                    jitter = base * (0.25 * (random.random() * 2 - 1))
                    delay = max(0.0, min(base + jitter, 60.0))
                    logger.warning(
                        f"Request failed (attempt {attempt + 1}/{self.max_retries}), retrying in {delay:.2f}s: {e}"
                    )
                    await asyncio.sleep(delay)

            if last_exc is not None:
                raise last_exc
            raise RuntimeError("Request failed with unknown error")
        except Exception as e:
            logger.error(f"❌ Request failed: {e}")
            logger.error(traceback.format_exc())
            raise

    async def get_account_balance(self, product_type: str = "USDT-FUTURES"):
        """Get account balance using working client"""
        return await self.universal_client.get_account_balance(product_type)

    async def get_pending_orders(self, symbol: str = None):
        """Get pending orders using working client"""
        return await self.universal_client.get_pending_orders(symbol)
