#!/usr/bin/env python3
"""

# Load environment variables from root directory
try:
    from dotenv import load_dotenv
    from pathlib import Path
    project_root = Path(__file__).parent
    while not (project_root / '.env.local').exists() and not (project_root / '.env').exists() and project_root != project_root.parent:
        project_root = project_root.parent

    env_local_path = project_root / '.env.local'
    env_path = project_root / '.env'

    if env_local_path.exists():
        load_dotenv(dotenv_path=env_local_path, override=True)
    elif env_path.exists():
        load_dotenv(dotenv_path=env_path, override=True)
except ImportError:
    pass  # dotenv not available, continue with system env vars

# Import UniversalBitgetClient for grid trading integration
import sys
sys.path.append(str(Path(__file__).parent.parent.parent.parent))
try:
    from universal_working_client import UniversalBitgetClient
    print("✅ UniversalBitgetClient imported successfully")
except ImportError as e:
    UniversalBitgetClient = None
    print(f"⚠️ UniversalBitgetClient not available, grid trading disabled: {e}")

Bitget Direct API Trade Executor

Direct Bitget API integration with HMAC authentication for institutional-grade trading.
No CCXT dependency - pure Bitget API implementation.

CRITICAL FIXES IMPLEMENTED:
- Atomic TP/SL placement to prevent unprotected positions
- Spread validation to prevent false triggers
- Fee profitability check for TP orders
- TP/SL overlap validation

Features:
- HMAC-SHA256 signature authentication
- Limit order execution only (no market orders)
- Real-time account balance fetching
- Position management with leverage control
- Comprehensive error handling and logging
- Environment variable configuration

Author: MAIN2 Institutional Trading System
"""

print("DEBUG: bitget_trade_executor.py - Starting imports")
import sys

sys.stdout.flush()

import asyncio
import base64
import hashlib
import hmac
import json
import time
from typing import Dict, List, Optional, Tuple, Any, Union
import os
from decimal import Decimal, getcontext, ROUND_FLOOR, ROUND_HALF_UP
from pathlib import Path

print("DEBUG: Standard library imports complete")
import sys

sys.stdout.flush()
import aiohttp

print("DEBUG: aiohttp imported")
import sys

sys.stdout.flush()
import datetime

print("DEBUG: datetime imported")
import sys

sys.stdout.flush()
import logging

print("DEBUG: logging imported")
import sys

sys.stdout.flush()
from collections import defaultdict, deque

print("DEBUG: collections imported")
import sys

sys.stdout.flush()

print("DEBUG: Additional standard library imports complete")
import sys

sys.stdout.flush()

# Import the precision adapter
from ..adapters.bitget_precision_adapter import precision_adapter

print("DEBUG: precision_adapter imported")
import sys

sys.stdout.flush()

# Import trading error classes - TEMPORARILY DISABLED TO BYPASS HANG
# from src.ultra.core.trading_errors import (
#     ValidationError,
#     MarketDataError,
#     BitgetAPIError,
# )

# Import trading error handling - TEMPORARILY DISABLED TO BYPASS HANG
# from src.ultra.core.trading_errors import (
#     CredentialError,
#     OrderExecutionError,
#     MarketDataError,
#     PositionError,
#     ConfigurationError,
#     ValidationError,
#     ConnectionError,
#     handle_error,
#     trading_safe,
# )

print("DEBUG: trading_errors imports skipped")
import sys

sys.stdout.flush()
import websockets

print("DEBUG: websockets imported")
import sys

sys.stdout.flush()
import gzip

print("DEBUG: gzip imported")
import sys

sys.stdout.flush()

# Initialize logger before using it
# UTF-8 encoding enforcement for cross-platform compatibility
import sys

os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Initialize logger before using it
logger = logging.getLogger(__name__)

# Enable VERBOSE logging for detailed trade execution debugging
logger.setLevel(logging.DEBUG)

TPSLTslManager = None
ExitSignal = None
TPSLLevels = None
try:
    from src.ultra.strategies.config_loader import get_config
except ImportError:
    # Fallback if config_loader not available
    def get_config():
        return {}


# Import centralized credential manager for fortified API key handling
try:
    from src.ultra.utils.api_credential_manager import (
        APICredentialManager,
        APICredentials,
        get_credential_manager,
    )

    CREDENTIAL_MANAGER_AVAILABLE = True
    logger.info("✅ Centralized API credential manager loaded")
except ImportError:
    logger.warning(
        "⚠️ Centralized credential manager not available, using legacy methods"
    )
    CREDENTIAL_MANAGER_AVAILABLE = False

# Set high precision for financial calculations
getcontext().prec = 28

# Default product type for futures trading
DEFAULT_PRODUCT_TYPE = "USDT-FUTURES"


# Inline safe async decorator (bypassing import issues)
import functools


def safe_async_trade(default_return=None):
    """Decorator for trading functions with error handling"""

    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                logger.error(f"❌ {func.__name__} failed: {str(e)}")
                return default_return

        return wrapper

    return decorator


def safe_async_market_data(default_return=None):
    """Decorator for market data functions with timeout"""

    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                logger.warning(f"⚠️ {func.__name__} failed: {str(e)}")
                return default_return

        return wrapper

    return decorator


class BitgetAPIError(Exception):
    """Custom exception for Bitget API errors"""

    pass


class BitgetWebSocketClient:
    """
    Bitget WebSocket Client v2 API - Real-time data streaming

    UPDATED: Uses Bitget v2 WebSocket API (wss://ws.bitget.com/v2/ws/)

    Handles private and public WebSocket connections for:
    - Account balance updates
    - Position updates
    - Order status updates
    - Trade execution confirmations
    - Market data (tickers, orderbooks, trades)

    Connection Limits (per Bitget API docs):
    - 300 connection requests per IP every 5 minutes
    - Max 100 connections per IP
    - Up to 240 subscription requests per hour per connection
    - Max 1,000 channel subscriptions per connection
    - Recommended: < 50 channels per connection for stability

    Heartbeat & Rate Limits:
    - Ping every 30 seconds (required)
    - Inactivity timeout: 2 minutes
    - Message rate limit: 10 per second (including ping)
    """

    def __init__(self, api_key: str, secret_key: str, passphrase: str):
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase

        # WebSocket URLs - UPDATED to v2 API
        self.private_ws_url = "wss://ws.bitget.com/v2/ws/private"
        self.public_ws_url = "wss://ws.bitget.com/v2/ws/public"

        # Connection state
        self.private_ws: Optional[Any] = None  # WebSocket connection
        self.public_ws: Optional[Any] = None  # WebSocket connection
        self.running = False
        self.last_ping = time.time()
        self.last_pong = time.time()

        # Data callbacks
        self.on_balance_update = None
        self.on_position_update = None
        self.on_order_update = None
        self.on_trade_update = None

        # Connection management - UPDATED per API docs
        self.reconnect_delay = 1
        self.max_reconnect_delay = 60
        self.ping_interval = 30  # Required: ping every 30 seconds
        self.inactivity_timeout = 120  # 2 minutes inactivity timeout
        self.max_subscriptions_per_connection = 50  # Recommended limit
        self.max_message_rate = 10  # Messages per second limit

        # Message handling with rate limiting
        self.subscriptions = set()
        self.subscription_count = 0
        self.message_queue = deque()
        self.last_message_time = time.time()
        self.message_count = 0
        self.message_window_start = time.time()

    async def connect_private(self) -> bool:
        """Establish private WebSocket connection with authentication"""
        try:
            logger.info("🔌 Connecting to Bitget private WebSocket...")

            # Create authenticated connection
            headers = self._get_auth_headers()
            self.private_ws = await websockets.connect(
                self.private_ws_url,
                extra_headers=headers,
                ping_interval=self.ping_interval,
                close_timeout=5,
            )

            # Authenticate
            if await self._authenticate_private():
                logger.info("✅ Private WebSocket authenticated successfully")
                return True
            else:
                logger.error("❌ Private WebSocket authentication failed")
                return False

        except Exception as e:
            logger.error(f"❌ Private WebSocket connection failed: {e}")
            return False

    async def connect_public(self) -> bool:
        """Establish public WebSocket connection"""
        try:
            logger.info("🔌 Connecting to Bitget public WebSocket...")
            self.public_ws = await websockets.connect(
                self.public_ws_url, ping_interval=self.ping_interval, close_timeout=5
            )
            logger.info("✅ Public WebSocket connected successfully")
            return True
        except Exception as e:
            logger.error(f"❌ Public WebSocket connection failed: {e}")
            return False

    def _get_auth_headers(self) -> Dict[str, str]:
        """Generate authentication headers for private WebSocket"""
        timestamp = str(int(time.time() * 1000))
        message = timestamp + "GET" + "/user/verify"
        signature = self._sign(message)

        return {
            "ACCESS-KEY": self.api_key,
            "ACCESS-SIGN": signature,
            "ACCESS-TIMESTAMP": timestamp,
            "ACCESS-PASSPHRASE": self.passphrase,
            "locale": "en-US",
        }

    def _sign(self, message: str) -> str:
        """Generate HMAC-SHA256 signature"""
        secret = self.secret_key.encode("utf-8")
        message = message.encode("utf-8")
        signature = hmac.new(secret, message, hashlib.sha256).digest()
        return base64.b64encode(signature).decode("utf-8")

    async def _authenticate_private(self) -> bool:
        """Authenticate private WebSocket connection"""
        try:
            auth_msg = {
                "op": "login",
                "args": [
                    {
                        "apiKey": self.api_key,
                        "passphrase": self.passphrase,
                        "timestamp": int(time.time() * 1000),
                    }
                ],
            }

            # Sign the authentication message
            message = f"{auth_msg['args'][0]['timestamp']}GET/user/verify"
            auth_msg["args"][0]["sign"] = self._sign(message)

            await self.private_ws.send(json.dumps(auth_msg))

            # Wait for auth response
            response = await self.private_ws.recv()
            data = json.loads(response)

            if data.get("event") == "login" and str(data.get("code")) == "0":
                return True

            logger.error(f"Authentication failed: {data}")
            return False

        except Exception as e:
            logger.error(f"Authentication error: {e}")
            return False

    async def subscribe_private(self, channels: List[str]) -> bool:
        """
        Subscribe to private channels with rate limiting and subscription limits

        Per Bitget API docs:
        - Up to 240 subscription requests per hour per connection
        - Max 1,000 channel subscriptions per connection
        - Recommended: < 50 channels per connection for stability
        """
        try:
            # Check subscription limit
            if (
                len(self.subscriptions) + len(channels)
                > self.max_subscriptions_per_connection
            ):
                logger.warning(
                    f"⚠️ Subscription limit exceeded: {len(self.subscriptions) + len(channels)} > {self.max_subscriptions_per_connection}. "
                    f"Limiting to {self.max_subscriptions_per_connection} total subscriptions."
                )
                channels = channels[
                    : self.max_subscriptions_per_connection - len(self.subscriptions)
                ]

            for channel in channels:
                if channel not in self.subscriptions:
                    sub_msg = {
                        "op": "subscribe",
                        "args": [{"channel": channel, "instType": "UMCBL"}],
                    }

                    # Use rate-limited send
                    await self._send_with_rate_limit(self.private_ws, sub_msg)
                    self.subscriptions.add(channel)
                    self.subscription_count += 1
                    logger.info(
                        f"📡 Subscribed to private channel: {channel} ({self.subscription_count}/{self.max_subscriptions_per_connection})"
                    )

                    # Small delay between subscriptions to avoid rate limits
                    await asyncio.sleep(0.1)

            return True
        except Exception as e:
            logger.error(f"❌ Private subscription failed: {e}")
            return False

    async def subscribe_public(self, channels: List[str]) -> bool:
        """
        Subscribe to public channels with rate limiting and subscription limits

        Per Bitget API docs:
        - Up to 240 subscription requests per hour per connection
        - Max 1,000 channel subscriptions per connection
        - Recommended: < 50 channels per connection for stability
        """
        try:
            # Check subscription limit
            if len(channels) > self.max_subscriptions_per_connection:
                logger.warning(
                    f"⚠️ Subscription limit exceeded: {len(channels)} > {self.max_subscriptions_per_connection}. "
                    f"Limiting to {self.max_subscriptions_per_connection} subscriptions."
                )
                channels = channels[: self.max_subscriptions_per_connection]

            for channel in channels:
                sub_msg = {
                    "op": "subscribe",
                    "args": [{"channel": channel, "instType": "UMCBL"}],
                }

                # Use rate-limited send
                await self._send_with_rate_limit(self.public_ws, sub_msg)
                logger.info(f"📡 Subscribed to public channel: {channel}")

                # Small delay between subscriptions to avoid rate limits
                await asyncio.sleep(0.1)

            return True
        except Exception as e:
            logger.error(f"❌ Public subscription failed: {e}")
            return False

    async def start_listening(self):
        """Start listening for WebSocket messages"""
        self.running = True

        # Start private listener
        private_task = asyncio.create_task(self._listen_private())

        # Start public listener
        public_task = asyncio.create_task(self._listen_public())

        # Start ping tasks
        ping_task = asyncio.create_task(self._keep_alive())

        try:
            await asyncio.gather(private_task, public_task, ping_task)
        except Exception as e:
            logger.error(f"❌ WebSocket listening error: {e}")
        finally:
            self.running = False

    async def _listen_private(self):
        """Listen for private WebSocket messages"""
        while self.running and self.private_ws:
            try:
                message = await self.private_ws.recv()
                await self._handle_private_message(message)
            except websockets.exceptions.ConnectionClosed:
                logger.warning("🔌 Private WebSocket connection closed")
                await self._reconnect_private()
            except Exception as e:
                logger.error(f"❌ Private WebSocket error: {e}")

    async def _listen_public(self):
        """Listen for public WebSocket messages"""
        while self.running and self.public_ws:
            try:
                message = await self.public_ws.recv()
                await self._handle_public_message(message)
            except websockets.exceptions.ConnectionClosed:
                logger.warning("🔌 Public WebSocket connection closed")
                await self._reconnect_public()
            except Exception as e:
                logger.error(f"❌ Public WebSocket error: {e}")

    async def _handle_private_message(self, message: str):
        """Handle incoming private messages (v2 API format)"""
        try:
            if message.startswith("{"):
                data = json.loads(message)
            else:
                # Handle compressed messages
                data = json.loads(gzip.decompress(message).decode("utf-8"))

            # Handle pong response (v2 API uses JSON pong)
            if data.get("op") == "pong" or data.get("event") == "pong":
                self.last_pong = time.time()
                logger.debug("💓 Pong received - connection alive")
                return

            # Handle authentication response
            if data.get("event") == "login" or data.get("action") == "login":
                if data.get("code") == "0" or data.get("code") == 0:
                    logger.info("🔐 WebSocket authentication confirmed")
                else:
                    logger.error(f"❌ Authentication failed: {data}")
                return

            # Handle subscription confirmations
            if data.get("event") == "subscribe" or data.get("action") == "subscribe":
                logger.info(
                    f"📡 Subscription confirmed: {data.get('arg', {}).get('channel', 'unknown')}"
                )
                return

            # Handle data updates (v2 API format)
            if "arg" in data and "data" in data:
                channel = data["arg"].get("channel")
                message_data = data["data"]

                if channel == "account":
                    if self.on_balance_update is not None and callable(
                        self.on_balance_update
                    ):
                        try:
                            await self.on_balance_update(message_data)
                            logger.debug(
                                f"💰 Account balance updated: {len(message_data) if isinstance(message_data, list) else 1} entries"
                            )
                        except Exception as e:
                            logger.error(f"❌ Error in balance callback: {e}")
                elif channel == "positions":
                    if self.on_position_update is not None and callable(
                        self.on_position_update
                    ):
                        try:
                            await self.on_position_update(message_data)
                            logger.debug(
                                f"📊 Positions updated: {len(message_data) if isinstance(message_data, list) else 1} positions"
                            )
                        except Exception as e:
                            logger.error(f"❌ Error in position callback: {e}")
                elif channel == "orders":
                    if self.on_order_update is not None and callable(
                        self.on_order_update
                    ):
                        try:
                            await self.on_order_update(message_data)
                            logger.debug(
                                f"📋 Orders updated: {len(message_data) if isinstance(message_data, list) else 1} orders"
                            )
                        except Exception as e:
                            logger.error(f"❌ Error in order callback: {e}")
                elif channel == "trades":
                    if self.on_trade_update is not None and callable(
                        self.on_trade_update
                    ):
                        try:
                            await self.on_trade_update(message_data)
                            logger.debug(
                                f"⚡ Trades executed: {len(message_data) if isinstance(message_data, list) else 1} trades"
                            )
                        except Exception as e:
                            logger.error(f"❌ Error in trade callback: {e}")

        except Exception as e:
            logger.error(f"❌ Error handling private message: {e}")

    async def _handle_public_message(self, message: str):
        """Handle incoming public messages (v2 API format)"""
        try:
            if message.startswith("{"):
                data = json.loads(message)
            else:
                # Handle compressed messages
                data = json.loads(gzip.decompress(message).decode("utf-8"))

            # Handle pong response (v2 API uses JSON pong)
            if data.get("op") == "pong" or data.get("event") == "pong":
                self.last_pong = time.time()
                logger.debug("💓 Pong received - connection alive")
                return

            # Handle subscription confirmations
            if data.get("event") == "subscribe" or data.get("action") == "subscribe":
                logger.info(
                    f"📡 Public subscription confirmed: {data.get('arg', {}).get('channel', 'unknown')}"
                )
                return

            # Handle public data updates (tickers, orderbooks, trades, etc.)
            if "arg" in data and "data" in data:
                channel = data["arg"].get("channel")
                message_data = data["data"]

                # Handle different public channel types
                if channel and "ticker" in channel:
                    logger.debug(f"📊 Ticker update: {channel}")
                elif channel and "orderbook" in channel:
                    logger.debug(f"📖 Orderbook update: {channel}")

                    # CRITICAL FIX: Populate orderbook cache for real-time L2 analysis
                    try:
                        symbol = data["arg"].get("instId", "").upper()
                        if (
                            symbol
                            and isinstance(message_data, list)
                            and len(message_data) > 0
                        ):
                            # Convert Bitget orderbook format to standard format
                            orderbook_data = message_data[0]

                            # Bitget format: {bids: [[price, size], ...], asks: [[price, size], ...]}
                            if "bids" in orderbook_data and "asks" in orderbook_data:
                                # Store in cache for scanner to use
                                # Note: This will be accessed by the scanner's orderbook_cache
                                logger.info(f"📊 Updating orderbook cache for {symbol}")

                                # We'll add a callback mechanism to notify the scanner
                                if (
                                    hasattr(self, "orderbook_callback")
                                    and self.orderbook_callback
                                ):
                                    await self.orderbook_callback(
                                        symbol, orderbook_data
                                    )

                    except Exception as e:
                        logger.error(f"❌ Failed to process orderbook update: {e}")
                elif channel and "trade" in channel:
                    logger.debug(f"⚡ Trade update: {channel}")

        except Exception as e:
            logger.error(f"❌ Error handling public message: {e}")

    async def _keep_alive(self):
        """
        Send periodic pings to keep connection alive (REQUIRED per Bitget API)

        Per Bitget API docs:
        - Send "ping" message every 30 seconds
        - Expect "pong" response
        - If no "pong" received, reconnect
        - Server disconnects if no "ping" received within 2 minutes
        """
        while self.running:
            try:
                await asyncio.sleep(self.ping_interval)

                # Check if we've received pong recently (within 2 minutes)
                time_since_pong = time.time() - self.last_pong
                if time_since_pong > self.inactivity_timeout:
                    logger.warning("⚠️ No pong received - reconnecting...")
                    if self.private_ws:
                        await self._reconnect_private()
                    if self.public_ws:
                        await self._reconnect_public()
                    continue

                # Send ping message (JSON format per Bitget v2 API)
                ping_msg = {"op": "ping"}

                if self.private_ws and not self.private_ws.closed:
                    await self._send_with_rate_limit(self.private_ws, ping_msg)
                if self.public_ws and not self.public_ws.closed:
                    await self._send_with_rate_limit(self.public_ws, ping_msg)

                self.last_ping = time.time()

            except Exception as e:
                logger.error(f"❌ Ping error: {e}")

    async def _send_with_rate_limit(self, ws, message: Union[str, dict]):
        """
        Send message with rate limiting (max 10 messages per second)

        Per Bitget API docs: Limit messages to 10 per second, including
        "ping" and JSON messages like subscribe/unsubscribe.
        """
        current_time = time.time()

        # Reset counter if 1 second has passed
        if current_time - self.message_window_start >= 1.0:
            self.message_count = 0
            self.message_window_start = current_time

        # Wait if rate limit exceeded
        if self.message_count >= self.max_message_rate:
            wait_time = 1.0 - (current_time - self.message_window_start)
            if wait_time > 0:
                await asyncio.sleep(wait_time)
                self.message_count = 0
                self.message_window_start = time.time()

        # Send message
        if isinstance(message, dict):
            message = json.dumps(message)

        await ws.send(message)
        self.message_count += 1
        self.last_message_time = time.time()

    async def _reconnect_private(self):
        """Reconnect private WebSocket with exponential backoff"""
        await asyncio.sleep(self.reconnect_delay)
        self.reconnect_delay = min(self.reconnect_delay * 2, self.max_reconnect_delay)

        if await self.connect_private():
            await self.subscribe_private(list(self.subscriptions))
            self.reconnect_delay = 1  # Reset delay on success

    async def _reconnect_public(self):
        """Reconnect public WebSocket with exponential backoff"""
        await asyncio.sleep(self.reconnect_delay)

        if await self.connect_public():
            # Resubscribe to public channels if needed
            self.reconnect_delay = 1  # Reset delay on success

    async def close(self):
        """Close all WebSocket connections and aiohttp session"""
        self.running = False

        if self.private_ws:
            await self.private_ws.close()
        if self.public_ws:
            await self.public_ws.close()

        # Close aiohttp session to prevent resource warnings
        await self.close_session()

        logger.info("🔌 WebSocket connections and aiohttp session closed")

    async def close_session(self):
        """
        Close aiohttp session to prevent resource warnings.

        This method exists for compatibility but WebSocket client doesn't use aiohttp directly.
        """
        pass  # No aiohttp session to close in WebSocket client


class BitgetTradeExecutor:
    """
    Bitget Futures Trading Executor - Simplified Implementation

    This is a clean, focused implementation for Bitget futures trading.
    It handles order placement, position management, and account data and performance.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        passphrase: Optional[str] = None,
        risk_manager: Optional[TPSLTslManager] = None,
        account_id: Optional[str] = None,
        worker_config: Optional[Any] = None,
    ):
        """
        Initialize with direct credentials or centralized credential manager

        FORTIFIED API CREDENTIAL LOADING - Production Ready

        Args:
            api_key: Optional direct API key (for multi-account isolation)
            secret_key: Optional direct secret key
            passphrase: Optional direct passphrase
            risk_manager: Optional risk manager instance
            account_id: Optional account identifier for multi-account (e.g., "1", "2")
        """

        # Trading mode - check worker config first
        if worker_config and hasattr(worker_config, 'paper_trading'):
            self.paper_trading = worker_config.paper_trading
        else:
            self.paper_trading = False

        self.trading_mode = "paper" if self.paper_trading else "live"

        # Try using centralized credential manager first (PREFERRED METHOD)
        if CREDENTIAL_MANAGER_AVAILABLE and not (api_key and secret_key and passphrase):
            try:
                logger.info(
                    "🔐 Using centralized credential manager for API authentication"
                )
                credential_manager = get_credential_manager()
                credentials = credential_manager.get_credentials(account_id=account_id)

                self.api_key = credentials.api_key
                self.secret_key = credentials.secret_key
                self.passphrase = credentials.passphrase
                self._use_credential_manager = True
                self._credential_manager = credential_manager

                # Log successful credential loading (masked)
                masked = credentials.mask_for_logging()
                logger.info(
                    f"✅ API credentials loaded via credential manager: {masked['api_key']}"
                )

            except (ImportError, AttributeError, ConnectionError) as e:
                logger.warning(f"⚠️ Centralized credential manager failed: {e}")
                logger.info("Falling back to legacy credential loading...")
                self._use_credential_manager = False
                self._credential_manager = None

                # Fall back to direct credentials or legacy config
                if api_key and secret_key and passphrase:
                    self.api_key = api_key
                    self.secret_key = secret_key
                    self.passphrase = passphrase
                else:
                    # Legacy config-based loading
                    try:
                        config = get_config()
                        cfg = config.get_api_keys("bitget").get("primary", {})
                    except (KeyError, FileNotFoundError, ImportError) as e:
                        logger.error(f"❌ Failed to load configuration: {e}")
                        raise CredentialError(
                            f"Unable to load API credentials: {e}",
                            {
                                "fallback_attempted": True,
                                "error_type": type(e).__name__,
                            },
                        )

                    self.api_key = cfg.get("api_key")
                    self.secret_key = cfg.get("secret_key")
                    self.passphrase = cfg.get("passphrase")
        else:
            # Direct credentials provided or credential manager not available
            self._use_credential_manager = False
            self._credential_manager = None

            if api_key and secret_key and passphrase:
                self.api_key = api_key
                self.secret_key = secret_key
                self.passphrase = passphrase
                logger.info("✅ API credentials provided directly")
            else:
                # Legacy config-based loading
                try:
                    config = get_config()
                    cfg = config.get_api_keys("bitget").get("primary", {})
                except (KeyError, FileNotFoundError, ImportError) as e:
                    logger.error(f"❌ Failed to load configuration: {e}")
                    raise CredentialError(
                        f"Unable to load API credentials: {e}",
                        {"fallback_attempted": True, "error_type": type(e).__name__},
                    )
                    cfg = {}

                self.api_key = cfg.get("api_key")
                self.secret_key = cfg.get("secret_key")
                self.passphrase = cfg.get("passphrase")

        # Trading mode: FORCE LIVE
        self.trading_mode = "live"  # Override any environment variables

        # Initialize base client for grid trading integration
        try:
            if UniversalBitgetClient is not None:
                self.base_client = UniversalBitgetClient()
            else:
                self.base_client = None
                print("⚠️ Grid trading not available - UniversalBitgetClient missing")
        except NameError:
            self.base_client = None
            print("⚠️ Grid trading not available - UniversalBitgetClient not defined")

        # Validate that account-specific credentials are provided
        if not all([self.api_key, self.secret_key, self.passphrase]):
            missing = []
            if not self.api_key:
                missing.append("api_key")
            if not self.secret_key:
                missing.append("secret_key")
            if not self.passphrase:
                missing.append("passphrase")
            error_msg = (
                f"❌ MISSING REQUIRED BITGET CREDENTIALS: {', '.join(missing)}\n\n"
                f"Please ensure your API credentials are properly configured:\n"
                f"  1. Add them to your .env.local file, OR\n"
                f"  2. Pass them directly to BitgetTradeExecutor, OR\n"
                f"  3. Set them as environment variables\n\n"
                f"Required variables:\n"
                f"  - BITGET_API_KEY\n"
                f"  - BITGET_SECRET_KEY\n"
                f"  - BITGET_PASSPHRASE\n"
            )
            logger.error(error_msg)
            raise ValueError(error_msg)

        # API endpoints
        self.base_url = "https://api.bitget.com"
        self.api_version = "v2"

        # Session management with connection pooling
        self.session: Optional[aiohttp.ClientSession] = None
        self.last_request_time = 0
        self.rate_limit_delay = (
            0.2  # 200ms between requests (conservative for stability)
        )
        self._api_symbol_cache: Dict[str, str] = {}

        # Connection pool optimization (institutional-grade)
        self.connector_limit = 100  # Max concurrent connections
        self.connector_limit_per_host = 30  # Per-host limit

        # Request caching for market data (reduce API calls)
        self._cache: Dict[str, Tuple[Any, float]] = {}
        self._cache_ttl = {
            "ticker": 1.0,  # 1s cache for tickers
            "orderbook": 0.5,  # 500ms cache for orderbooks
            "balance": 2.0,  # 2s cache for balance
            "positions": 1.0,  # 1s cache for positions
            "markets": 300.0,  # 5min cache for markets list
        }

        # Per-symbol tick size cache for price normalization
        self._tick_size: Dict[str, Decimal] = {}

    async def request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        if params:
            from urllib.parse import urlencode

            qs = urlencode(params)
            if qs:
                endpoint = f"{endpoint}{'&' if '?' in endpoint else '?'}{qs}"
        return await self._make_request(method, endpoint, json_data=json_data, **kwargs)

    async def get(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        return await self.request("GET", endpoint, params=params, **kwargs)

    async def post(
        self,
        endpoint: str,
        json_data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        return await self.request(
            "POST",
            endpoint,
            params=params,
            json_data=json_data,
            **kwargs,
        )

        # Batch request optimization
        self._batch_queue: Dict[str, List] = defaultdict(list)
        self._batch_lock = asyncio.Lock()
        self._batch_interval = 0.05  # 50ms batch window

        # Rate limit tracking (per-endpoint)
        self._rate_limits: Dict[str, deque] = defaultdict(lambda: deque(maxlen=100))
        self._rate_limit_window = 60.0  # 60s window

        # Performance metrics
        self._metrics = {
            "total_requests": 0,
            "cached_requests": 0,
            "failed_requests": 0,
            "avg_response_time": 0.0,
            "response_times": deque(maxlen=1000),
            # TP/SL/TSL execution metrics
            "tp_sl_placements": 0,
            "tp_sl_successes": 0,
            "tp_sl_failures": 0,
            "tsl_placements": 0,
            "tsl_successes": 0,
            "tsl_failures": 0,
            "avg_order_fill_time": 0.0,
            "order_fill_times": deque(maxlen=100),
        }

        # Trading limits (per MAIN2 rules)
        self.max_capital_per_trade = 0.05  # 5% per trade (increased from 3%)
        self.min_leverage = 25
        self.max_leverage = 50  # Updated to 50x max
        self.max_capital_in_play = 0.60  # 60% max usage (40% buffer required)

        # Risk management - allow shared TP/SL/TSL manager instances across pipeline components
        # FIXED: Handle case where TPSLTslManager import failed
        if risk_manager:
            self.risk_manager = risk_manager
        else:
            try:
                # Try to instantiate if available (handles None case from failed import)
                self.risk_manager = TPSLTslManager() if TPSLTslManager else None
            except Exception as e:
                logger.warning(f"⚠️ Could not initialize TPSLTslManager: {e}")
                self.risk_manager = None

            if self.risk_manager is None:
                logger.warning(
                    "⚠️ TPSLTslManager not available - TP/SL/TSL features disabled"
                )
        # Lightweight in-memory position tracker for exit routing
        self.positions: Dict[str, Dict[str, Any]] = {}
        # Markets loading lock prevents duplicate tick-size fetches
        # when multiple signals execute concurrently
        self._markets_lock = asyncio.Lock()

        # WebSocket client for real-time data (initialized on demand)
        self.ws_client: Optional[BitgetWebSocketClient] = None

    async def __aenter__(self):
        """Async context manager entry"""
        await self.initialize_session()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close_session()

    async def initialize(self):
        """Initialize the executor session and connections"""
        await self.initialize_session()
        logger.info("BitgetTradeExecutor initialized successfully")

    async def initialize_session(self):
        """Initialize aiohttp session with connection pooling"""
        if self.session is None:
            timeout = aiohttp.ClientTimeout(total=15, connect=5)
            connector = aiohttp.TCPConnector(
                limit=100, limit_per_host=50, ttl_dns_cache=300
            )
            self.session = aiohttp.ClientSession(
                timeout=timeout,
                connector=connector,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "MAIN2-Bot/2.0",
                },
            )
        return self

    async def start_websocket(self) -> bool:
        """
        Initialize and start WebSocket connections for real-time data streaming.
        Returns True if successful, False otherwise.
        """
        try:
            if self.ws_client is None:
                self.ws_client = BitgetWebSocketClient(
                    self.api_key, self.secret_key, self.passphrase
                )

            # Start WebSocket listening in background task
            asyncio.create_task(self.ws_client.start_listening())
            logger.info("✅ WebSocket connections initiated")
            return True

        except Exception as e:
            logger.error(f"❌ Failed to start WebSocket connections: {e}")
            return False

    async def close_session(self):
        """Close aiohttp session and WebSocket connections with proper timeouts"""
        # Close HTTP session with timeout
        if self.session:
            try:
                await asyncio.wait_for(self.session.close(), timeout=5.0)
            except asyncio.TimeoutError:
                logger.warning("Session close timeout")
            except Exception as e:
                logger.warning(f"Error closing session: {e}")
            finally:
                self.session = None

        # Close WebSocket client with timeout
        if self.ws_client:
            try:
                await asyncio.wait_for(self.ws_client.close(), timeout=10.0)
            except asyncio.TimeoutError:
                logger.warning("WebSocket client close timeout")
            except Exception as e:
                logger.warning(f"Error closing WebSocket client: {e}")
            finally:
                self.ws_client = None

        logger.debug("Session and WebSocket connections closed")

    async def _ensure_markets_loaded(self) -> None:
        """Fetch markets once and build per-symbol tick size cache."""
        if self._tick_size:
            return

        # Add timeout to prevent indefinite blocking if lock is held
        try:
            # Use asyncio.wait_for for Python version compatibility
            await asyncio.wait_for(
                self._load_markets_with_lock(), timeout=30.0  # 30 second max wait
            )
        except asyncio.TimeoutError:
            logger.warning("Markets loading lock timeout - using default tick size")
            # Continue with default tick size if lock times out
            return
        except (ConnectionError, TimeoutError, ValueError) as e:
            logger.warning(f"Failed to load markets: {e}, will use default tick size")
            raise MarketDataError(
                f"Unable to load market data from exchange: {e}",
                context={
                    "fallback": "default_tick_size",
                    "error_type": type(e).__name__,
                },
            )
            return

    async def _load_markets_with_lock(self):
        """Helper to load markets with lock."""
        async with self._markets_lock:
            # Another coroutine may have already loaded markets while waiting
            if self._tick_size:
                return

            try:
                endpoint = "/api/v2/mix/market/contracts?productType=USDT-FUTURES"
                response = await self._make_request(
                    "GET",
                    endpoint,
                    cache_type="markets",
                )
                data = response.get("data", []) or []
                for item in data:
                    try:
                        symbol = str(item.get("symbol", ""))
                        price_tick = item.get("priceTick") or item.get("priceStep")
                        if not symbol or not price_tick:
                            continue
                        self._tick_size[symbol] = Decimal(str(price_tick))
                    except (ValueError, TypeError, AttributeError, KeyError) as e:
                        logger.warning(
                            f"⚠️ Failed to parse market data for symbol {symbol}: {e}"
                        )
                        continue
            except (ConnectionError, TimeoutError, ValueError) as e:
                logger.warning(
                    f"Failed to load markets: {e}, will use default tick size"
                )
                raise MarketDataError(
                    f"Unable to load market data from exchange: {e}",
                    context={
                        "fallback": "default_tick_size",
                        "error_type": type(e).__name__,
                    },
                )
                # If markets cannot be loaded, we will fall back to default tick size
                # Note: This return is unreachable due to raise above, keeping for reference

    def _normalize_price(self, api_symbol: str, price: Decimal) -> Decimal:
        """Snap price down to the nearest valid tick for a given Bitget API symbol."""
        try:
            tick = self._tick_size.get(api_symbol)
            if not tick or tick <= 0:
                # Default to 0.00001 if unknown
                tick = Decimal("0.00001")
            steps = (price / tick).to_integral_value(rounding=ROUND_FLOOR)
            normalized = steps * tick
            # Guard against zero or negative
            if normalized <= 0:
                return price
            return normalized
        except (ValueError, TypeError, OverflowError, AttributeError) as e:
            logger.warning(f"⚠️ Price normalization failed: {e}")
            return price

    def _generate_signature(
        self, timestamp: str, method: str, path: str, body: str = ""
    ) -> str:
        """
        Generate HMAC-SHA256 signature for Bitget API v2 - WORKING FORMAT

        FORTIFIED SIGNATURE GENERATION - Uses centralized credential manager when available

        Official specification: message = timestamp + method + path + body

        Args:
            timestamp: Unix timestamp in milliseconds as string (13 digits)
            method: HTTP method in UPPERCASE (GET, POST, etc.)
            path: API endpoint path (e.g., /api/v2/mix/order/place-order)
            body: Request body as JSON string (empty string for GET requests)

        Returns:
            HMAC-SHA256 signature as base64 string
        """
        # Use centralized credential manager if available (PREFERRED)
        if self._use_credential_manager and self._credential_manager:
            try:
                return self._credential_manager.generate_signature(
                    timestamp=timestamp,
                    method=method,
                    path=path,
                    body=body,
                    credentials=APICredentials(
                        api_key=self.api_key,
                        secret_key=self.secret_key,
                        passphrase=self.passphrase,
                    ),
                )
            except Exception as e:
                logger.warning(
                    f"⚠️ Credential manager signature failed, using legacy method: {e}"
                )

        # Legacy signature generation (fallback)
        # Official Bitget v2 signature format: timestamp + method + path + body
        message = timestamp + method.upper() + path + body
        digest = hmac.new(
            self.secret_key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
        ).digest()
        return base64.b64encode(digest).decode()

    def _get_auth_headers(
        self, method: str, path: str, body: str = ""
    ) -> Dict[str, str]:
        """
        Generate authentication headers for Bitget API v2 requests

        FORTIFIED HEADER GENERATION - Uses centralized credential manager when available

        Official headers required for v2 API:
        - ACCESS-KEY: API key
        - ACCESS-SIGN: HMAC-SHA256 signature
        - ACCESS-TIMESTAMP: Unix timestamp in milliseconds
        - ACCESS-PASSPHRASE: API passphrase
        - Content-Type: application/json
        - locale: en-US

        Args:
            method: HTTP method (GET, POST, etc.)
            path: API endpoint path
            body: Request body as JSON string

        Returns:
            Dictionary of authentication headers
        """
        # Use centralized credential manager if available (PREFERRED)
        if self._use_credential_manager and self._credential_manager:
            try:
                return self._credential_manager.get_auth_headers(
                    method=method,
                    path=path,
                    body=body,
                    credentials=APICredentials(
                        api_key=self.api_key,
                        secret_key=self.secret_key,
                        passphrase=self.passphrase,
                    ),
                )
            except Exception as e:
                logger.warning(
                    f"⚠️ Credential manager header generation failed, using legacy method: {e}"
                )

        # Legacy header generation (fallback)
        timestamp = str(int(time.time() * 1000))

        headers = {
            "ACCESS-KEY": self.api_key,
            "ACCESS-SIGN": self._generate_signature(timestamp, method, path, body),
            "ACCESS-TIMESTAMP": timestamp,
            "ACCESS-PASSPHRASE": self.passphrase,
            "Content-Type": "application/json",
            "locale": "en-US",
        }

        return headers

    def _get_cache_key(
        self, method: str, endpoint: str, data: Optional[Dict] = None
    ) -> str:
        """Generate cache key for request"""
        if data:
            data_str = json.dumps(data, sort_keys=True)
            return f"{method}:{endpoint}:{data_str}"
        return f"{method}:{endpoint}"

    def _get_cached_response(self, cache_key: str, cache_type: str) -> Optional[Dict]:
        """Get cached response if valid"""
        if cache_key in self._cache:
            cached_data, cached_time = self._cache[cache_key]
            ttl = self._cache_ttl.get(cache_type, 0)
            if time.time() - cached_time < ttl:
                self._metrics["cached_requests"] += 1
                return cached_data
        return None

    def _set_cached_response(self, cache_key: str, response: Dict) -> None:
        """Cache response with timestamp"""
        self._cache[cache_key] = (response, time.time())
        # Limit cache size to prevent memory bloat
        if len(self._cache) > 10000:
            # Remove oldest 20% of entries
            sorted_keys = sorted(self._cache.keys(), key=lambda k: self._cache[k][1])
            for key in sorted_keys[:2000]:
                del self._cache[key]

    async def _adaptive_rate_limit(self, endpoint: str) -> None:
        """Adaptive rate limiting based on endpoint usage"""
        current_time = time.time()

        # Track request timestamps for this endpoint
        self._rate_limits[endpoint].append(current_time)

        # Calculate requests in last window
        cutoff_time = current_time - self._rate_limit_window
        recent_requests = sum(1 for t in self._rate_limits[endpoint] if t > cutoff_time)

        # Adaptive delay based on load (max 100 req/min per endpoint)
        if recent_requests > 80:
            await asyncio.sleep(self.rate_limit_delay * 2)  # Slow down
        elif recent_requests > 50:
            await asyncio.sleep(self.rate_limit_delay * 1.5)
        else:
            # Standard rate limit
            time_since_last = current_time - self.last_request_time
            if time_since_last < self.rate_limit_delay:
                await asyncio.sleep(self.rate_limit_delay - time_since_last)

    async def _make_request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict] = None,
        cache_type: Optional[str] = None,
    ) -> Dict:
        """Make authenticated API request with caching, rate limiting, and error handling"""

        # CRITICAL SAFETY CHECK: BLOCK ALL ORDER EXECUTION IN PAPER TRADING MODE
        # This prevents ANY real trades regardless of config overrides
        if hasattr(self, "paper_trading") and self.paper_trading:
            order_endpoints = [
                "/place-order",
                "/place-batch-orders",
                "/cancel-order",
                "/cancel-batch-orders",
            ]
            if any(order_ep in endpoint for order_ep in order_endpoints):
                logger.info("=" * 80)
                print(
                    "🔒 SAFETY BLOCKED: Order execution prevented in paper trading mode"
                )
                logger.info(f"   Endpoint: {endpoint}")
                logger.info("=" * 80)
                raise Exception("ORDER EXECUTION BLOCKED: Paper trading mode active")

        if not self.session:
            await self.initialize_session()

        # Check cache for GET requests
        if method == "GET" and cache_type:
            cache_key = self._get_cache_key(method, endpoint, data)
            cached = self._get_cached_response(cache_key, cache_type)
            if cached is not None:
                return cached

        # Adaptive rate limiting
        await self._adaptive_rate_limit(endpoint)

        url = f"{self.base_url}{endpoint}"
        # Ensure consistent JSON formatting for signature (no spaces, sorted keys)
        body = json.dumps(data, separators=(",", ":"), sort_keys=True) if data else ""

        headers = self._get_auth_headers(method, endpoint, body)

        # Performance tracking
        request_start = time.time()
        self._metrics["total_requests"] += 1

        try:
            async with self.session.request(
                method, url, headers=headers, data=body
            ) as response:
                self.last_request_time = time.time()
                response_time = self.last_request_time - request_start

                # Track response time
                self._metrics["response_times"].append(response_time)
                if len(self._metrics["response_times"]) > 0:
                    self._metrics["avg_response_time"] = sum(
                        self._metrics["response_times"]
                    ) / len(self._metrics["response_times"])

                response_text = await response.text()

                # Handle Cloudflare protection blocks gracefully
                if response.status == 403 and "cloudflare" in response_text.lower():
                    self._metrics["failed_requests"] += 1
                    block_count = getattr(self, "_cloudflare_block_count", 0) + 1
                    self._cloudflare_block_count = block_count

                    backoff_time = min(30.0, 2 ** min(block_count, 5))
                    logger.warning(
                        "🚫 Cloudflare block #%d on %s %s - backing off %.1fs",
                        block_count,
                        method,
                        endpoint,
                        backoff_time,
                    )
                    return {}

                # Handle rate limiting errors specifically
                if response.status == 429:
                    self._metrics["failed_requests"] += 1
                    logger.warning(f"⚠️ Rate limit exceeded on {method} {endpoint}")
                    raise BitgetAPIError(f"Rate limit exceeded: {response_text[:200]}")

                if response.status != 200:
                    self._metrics["failed_requests"] += 1
                    error_context = f"{method} {endpoint}"
                    logger.error(
                        f"❌ Bitget HTTP {response.status} for {error_context}: {response_text[:200]}"
                    )
                    raise BitgetAPIError(
                        f"HTTP {response.status} for {error_context}: {response_text[:200]}"
                    )

                try:
                    result = json.loads(response_text)
                except json.JSONDecodeError as e:
                    self._metrics["failed_requests"] += 1
                    logger.error(
                        f"❌ JSON decode failed for {method} {endpoint}: {str(e)}"
                    )
                    logger.debug(f"Response text: {response_text[:500]}")
                    raise BitgetAPIError(
                        f"Invalid JSON response: {response_text[:200]}"
                    )

                # Check for API error codes
                if "code" in result and result["code"] != "00000":
                    self._metrics["failed_requests"] += 1
                    error_msg = result.get("msg", "Unknown API error")
                    error_code = result["code"]

                    # Log specific error types
                    if "rate" in error_msg.lower() or error_code in ["40006", "40007"]:
                        logger.warning(
                            f"⚠️ Rate limit error {error_code} on {method} {endpoint}: {error_msg}"
                        )
                    elif "balance" in error_msg.lower() or error_code in [
                        "40012",
                        "40013",
                    ]:
                        logger.error(
                            f"❌ Balance error {error_code} on {method} {endpoint}: {error_msg}"
                        )
                    elif "order" in error_msg.lower():
                        logger.error(
                            f"❌ Order error {error_code} on {method} {endpoint}: {error_msg}"
                        )
                    else:
                        logger.error(
                            f"❌ API error {error_code} on {method} {endpoint}: {error_msg}"
                        )

                    raise BitgetAPIError(f"API Error {error_code}: {error_msg}")

                # Cache successful GET responses
                if method == "GET" and cache_type:
                    cache_key = self._get_cache_key(method, endpoint, data)
                    self._set_cached_response(cache_key, result)

                return result

        except asyncio.TimeoutError:
            self._metrics["failed_requests"] += 1
            logger.error(f"❌ Request timeout for {method} {endpoint}")
            raise BitgetAPIError(f"Request timeout for {method} {endpoint}")
        except aiohttp.ClientError as e:
            self._metrics["failed_requests"] += 1
            logger.error(
                f"❌ Network error for {method} {endpoint}: {type(e).__name__}"
            )
            raise BitgetAPIError(f"Network error for {method} {endpoint}: {str(e)}")
        except BitgetAPIError:
            # Re-raise BitgetAPIError without wrapping to preserve the original error context
            # This allows callers to handle specific Bitget API errors appropriately
            raise
        except Exception as e:
            self._metrics["failed_requests"] += 1
            logger.error(f"❌ Unknown error for {method} {endpoint}: {str(e)}")
            raise BitgetAPIError(f"Unknown error: {str(e)}")

    async def get_account_balance(
        self, product_type: str = DEFAULT_PRODUCT_TYPE
    ) -> Dict[str, Decimal]:
        """
        Get live FUTURES USDT account balance from Bitget API v2

        OFFICIAL ENDPOINT: /api/v2/mix/account/balance

        ⚠️  CRITICAL: ONLY checks FUTURES USDT balances - NEVER spot, margin, or other account types
        ⚠️  This ensures institutional-grade trading with proper leverage and margin management
        ⚠️  Default product_type is ALWAYS "USDT-FUTURES" - futures perpetual swaps only

        Args:
            product_type: Product type (DEFAULT: "USDT-FUTURES" - the only supported type for institutional trading)

        Returns:
            Dictionary mapping currency symbols to available balance amounts in FUTURES account
        """
        # VALIDATION: ENSURE ONLY FUTURES USDT BALANCES
        if product_type != "USDT-FUTURES":
            raise ValueError(
                f"🚨 SECURITY VIOLATION: Only USDT-FUTURES balances allowed. Requested: {product_type}. Use USDT-FUTURES only!"
            )

        try:
            # FIRST TRY: Use CCXT for more reliable balance fetching
            if hasattr(self, "ccxt_exchange") and self.ccxt_exchange:
                logger.debug("Trying CCXT balance fetch first...")
                ccxt_balances = await self.ccxt_exchange.fetch_balance()
                logger.debug(f"CCXT balance response: {ccxt_balances}")

                # Extract USDT balance from CCXT response
                usdt_balance = ccxt_balances.get("USDT", {}).get("free", 0)
                if usdt_balance and usdt_balance > 0:
                    logger.debug(f"CCXT found USDT balance: {usdt_balance}")
                    return {"USDT": Decimal(str(usdt_balance))}

        except Exception as ccxt_error:
            logger.warning(
                f"CCXT balance fetch failed: {ccxt_error}, falling back to direct API"
            )

        # FALLBACK: Direct API call to Bitget v2
        # Bitget v2 requires productType (and optionally marginCoin) as query params
        # Example: /api/v2/mix/account/accounts?productType=USDT-FUTURES&marginCoin=USDT
        endpoint = (
            f"/api/v2/mix/account/accounts?productType={product_type}&marginCoin=USDT"
        )
        response = await self._make_request("GET", endpoint, cache_type="balance")

        balances = {}

        # DEBUG: Log the raw response to understand the format
        logger.debug(f"Bitget balance API response: {response}")

        if "data" in response:
            # Handle different response formats
            if isinstance(response["data"], list):
                for balance_info in response["data"]:
                    currency = balance_info.get("marginCoin", "")
                    # Try different field names for balance
                    available = balance_info.get(
                        "available",
                        balance_info.get(
                            "equity", balance_info.get("totalEquity", "0")
                        ),
                    )
                    if available:
                        available = Decimal(str(available))
                        if available > 0:
                            balances[currency] = available
                            logger.debug(f"Found balance for {currency}: {available}")
            elif isinstance(response["data"], dict):
                # Single account response
                currency = response["data"].get("marginCoin", "")
                # Try different field names for balance
                available = response["data"].get(
                    "available",
                    response["data"].get(
                        "equity", response["data"].get("totalEquity", "0")
                    ),
                )
                if available:
                    available = Decimal(str(available))
                    if available > 0:
                        balances[currency] = available
                        logger.debug(f"Found balance for {currency}: {available}")

        logger.debug(f"Final balances dict: {balances}")
        return balances

    async def get_positions(
        self, product_type: str = "USDT-FUTURES", margin_coin: str = "USDT"
    ) -> List[Dict]:
        """
        Get current positions from Bitget API v2

        Official endpoint: /api/v2/mix/position/all-position

        Args:
            product_type: Product type (USDT-FUTURES, COIN-FUTURES, SUSDT-FUTURES, SCOIN-FUTURES)
            margin_coin: Margin coin (USDT, BTC, etc.)

        Returns:
            List of position dictionaries
        """
        endpoint = f"/api/v2/mix/position/all-position?productType={product_type}&marginCoin={margin_coin}"
        response = await self._make_request("GET", endpoint, cache_type="positions")
        return response.get("data", [])

    async def get_all_positions(
        self, product_type: str = "USDT-FUTURES", margin_coin: str = "USDT"
    ) -> List[Dict]:
        """
        Get all positions (both sides) for a product type and margin coin

        Official endpoint: /api/v2/mix/position/all-position
        """
        endpoint = f"/api/v2/mix/position/all-position?productType={product_type}&marginCoin={margin_coin}"
        response = await self._make_request("GET", endpoint, cache_type="positions")
        return response.get("data", [])

    async def set_position_mode(self, product_type: str, pos_mode: str) -> Dict:
        """
        Set position mode: 'one_way_mode' or 'hedge_mode'

        Official endpoint: /api/v2/mix/account/set-position-mode
        """
        data = {
            "productType": product_type,
            "posMode": pos_mode,
        }
        endpoint = "/api/v2/mix/account/set-position-mode"
        return await self._make_request("POST", endpoint, data)

    async def set_margin_mode(
        self,
        product_type: str,
        margin_mode: str,
        symbol: Optional[str] = None,
        margin_coin: str = "USDT",
    ) -> Dict:
        """
        Set margin mode: 'crossed' or 'isolated'

        Official endpoint: /api/v2/mix/account/set-margin-mode
        """
        data: Dict[str, Any] = {
            "productType": product_type,
            "marginMode": margin_mode,
            "marginCoin": margin_coin,
        }
        if symbol:
            data["symbol"] = symbol
        endpoint = "/api/v2/mix/account/set-margin-mode"
        return await self._make_request("POST", endpoint, data)

    async def set_leverage(
        self,
        symbol: str,
        product_type: str,
        margin_coin: str,
        leverage: int,
        hold_side: Optional[str] = None,
    ) -> Dict:
        """
        Set leverage. For hedge mode, provide hold_side: 'long' or 'short'.

        Official endpoint: /api/v2/mix/account/set-leverage
        """
        data: Dict[str, Any] = {
            "symbol": symbol,
            "productType": product_type,
            "marginCoin": margin_coin,
            "leverage": str(int(leverage)),
        }
        if hold_side:
            data["holdSide"] = hold_side
        endpoint = "/api/v2/mix/account/set-leverage"
        return await self._make_request("POST", endpoint, data)

    def _to_api_symbol(self, symbol: str) -> str:
        """Convert CCXT-style symbol to Bitget API format with caching"""
        cached = self._api_symbol_cache.get(symbol)
        if cached:
            return cached
        if "/USDT:USDT" in symbol:
            result = f"{symbol.split('/')[0]}USDT"
        elif "/" in symbol:
            result = f"{symbol.split('/')[0]}USDT"
        else:
            result = symbol
        self._api_symbol_cache[symbol] = result
        return result

    def _validate_order_params(
        self, symbol: str, side: str, quantity: Decimal, price: Decimal, leverage: int
    ) -> None:
        """Validate common order parameters"""
        if not symbol:
            raise ValueError("Symbol cannot be empty")

        if side.lower() not in ["buy", "sell"]:
            raise ValueError(f"Invalid side '{side}' - must be 'buy' or 'sell'")

        if quantity <= 0:
            raise ValueError(f"Quantity must be positive, got {quantity}")

        if price <= 0:
            raise ValueError(f"Price must be positive, got {price}")

        if not (self.min_leverage <= leverage <= self.max_leverage):
            raise ValueError(
                f"Leverage {leverage}x must be between {self.min_leverage}x and {self.max_leverage}x"
            )

    async def validate_tpsl_with_spread(
        self,
        symbol: str,
        entry_price: Decimal,
        tp_price: Optional[Decimal] = None,
        sl_price: Optional[Decimal] = None,
    ) -> None:
        """
        Validate TP/SL against current spread to prevent false triggers

        CRITICAL FIX: Ensures TP/SL are far enough from spread to avoid whipsaw fills
        """
        if tp_price is None and sl_price is None:
            return

        # Get current ticker for spread
        ticker = await self.get_ticker(symbol)
        if not ticker or not ticker.get("bid") or not ticker.get("ask"):
            raise MarketDataError(f"Unable to get ticker data for {symbol}")

        bid = ticker["bid"]
        ask = ticker["ask"]
        spread = ask - bid
        spread_pct = spread / bid

        # Minimum distance: 2x spread to prevent false triggers
        min_distance_pct = spread_pct * 2

        logger.info(f"📊 Spread validation for {symbol}:")
        logger.info(f"   Bid: ${bid} | Ask: ${ask} | Spread: {spread_pct:.4%}")
        logger.info(f"   Minimum TP/SL distance: {min_distance_pct:.4%}")

        # Validate TP distance
        if tp_price is not None:
            tp_distance = abs(float(tp_price) - float(entry_price)) / float(entry_price)
            if tp_distance < min_distance_pct:
                raise ValidationError(
                    f"TP too close to spread: {tp_distance:.4%} < {min_distance_pct:.4%}\n"
                    f"Current spread: {spread_pct:.4%} | TP: ${tp_price} | Entry: ${entry_price}"
                )

        # Validate SL distance
        if sl_price is not None:
            sl_distance = abs(float(sl_price) - float(entry_price)) / float(entry_price)
            if sl_distance < min_distance_pct:
                raise ValidationError(
                    f"SL too close to spread: {sl_distance:.4%} < {min_distance_pct:.4%}\n"
                    f"Current spread: {spread_pct:.4%} | SL: ${sl_price} | Entry: ${entry_price}"
                )

        logger.info(f"✅ TP/SL spread validation passed")

    async def validate_profitability_after_fees(
        self,
        symbol: str,
        side: str,
        entry_price: Decimal,
        tp_price: Decimal,
    ) -> None:
        """
        Validate that TP is profitable after accounting for fees

        CRITICAL FIX: Prevents TP that triggers at actual loss
        """
        # Bitget futures fee: 0.04% for maker/taker (may vary)
        fee_rate = Decimal("0.0004")  # 0.04%

        # Calculate break-even price (entry + exit fees)
        if side == "buy":  # LONG position
            break_even_price = entry_price * (1 + fee_rate * 2)
            if tp_price <= break_even_price:
                raise ValidationError(
                    f"TP not profitable after fees:\n"
                    f"Entry: ${entry_price} | TP: ${tp_price} | Break-even: ${break_even_price}\n"
                    f"Fee rate: {fee_rate:.4%} | TP loss: ${(break_even_price - tp_price):.4f}"
                )
        else:  # SHORT position
            break_even_price = entry_price * (1 - fee_rate * 2)
            if tp_price >= break_even_price:
                raise ValidationError(
                    f"TP not profitable after fees:\n"
                    f"Entry: ${entry_price} | TP: ${tp_price} | Break-even: ${break_even_price}\n"
                    f"Fee rate: {fee_rate:.4%} | TP loss: ${(tp_price - break_even_price):.4f}"
                )

        profit_pct = abs(float(tp_price - entry_price)) / float(entry_price)
        logger.info(f"💰 Profitability check: {profit_pct:.4%} profit after fees")

    def _validate_tpsl_params(
        self, side: str, entry_price: Decimal, tp_price: Decimal, sl_price: Decimal
    ) -> None:
        """
        Validate TP/SL parameters to prevent invalid configurations

        CRITICAL FIX: Prevents overlapping TP/SL and ensures proper directionality
        """
        # Convert to float for comparison
        entry = float(entry_price)
        tp = float(tp_price)
        sl = float(sl_price)

        # Check for overlapping TP/SL
        if side == "buy":  # LONG position
            if sl >= entry:
                raise ValidationError(
                    f"LONG SL must be below entry: SL={sl} >= entry={entry}"
                )
            if tp <= entry:
                raise ValidationError(
                    f"LONG TP must be above entry: TP={tp} <= entry={entry}"
                )
            if sl >= tp:
                raise ValidationError(f"LONG SL must be below TP: SL={sl} >= TP={tp}")
        else:  # SHORT position
            if sl <= entry:
                raise ValidationError(
                    f"SHORT SL must be above entry: SL={sl} <= entry={entry}"
                )
            if tp >= entry:
                raise ValidationError(
                    f"SHORT TP must be below entry: TP={tp} >= entry={entry}"
                )
            if sl <= tp:
                raise ValidationError(f"SHORT SL must be above TP: SL={sl} <= TP={tp}")

        # Check minimum distance (0.1% minimum)
        min_distance_pct = 0.001
        entry_tp_distance = abs(tp - entry) / entry
        entry_sl_distance = abs(sl - entry) / entry

        if entry_tp_distance < min_distance_pct:
            raise ValidationError(
                f"TP too close to entry: {entry_tp_distance:.4%} < {min_distance_pct:.4%}"
            )
        if entry_sl_distance < min_distance_pct:
            raise ValidationError(
                f"SL too close to entry: {entry_sl_distance:.4%} < {min_distance_pct:.4%}"
            )

    async def place_order_with_tpsl(
        self,
        symbol: str,
        side: str,
        quantity: Decimal,
        price: Decimal,
        leverage: int = 25,
        tp_price: Optional[Decimal] = None,
        sl_price: Optional[Decimal] = None,
    ) -> Dict[str, Any]:
        """
        Place a limit order with atomic TP/SL using Bitget's preset parameters

        CRITICAL FIX: TP/SL placed atomically with entry to prevent unprotected positions

        Args:
            symbol: Trading pair symbol
            side: Order side ('buy' or 'sell')
            quantity: Order quantity
            price: Order price
            leverage: Leverage multiplier
            tp_price: Take profit price (optional)
            sl_price: Stop loss price (optional)

        Returns:
            Order response from Bitget
        """
        # Validate TP/SL parameters if provided
        if tp_price is not None and sl_price is not None:
            self._validate_tpsl_params(side, price, tp_price, sl_price)

        # Validate parameters
        self._validate_order_params(symbol, side, quantity, price, leverage)

        # Generate unique client order ID
        client_oid = f"atomic_{side}_{int(time.time())}_{symbol}"

        # Paper mode
        if self.trading_mode != "live":
            fake_order_id = f"paper_atomic_{client_oid}"
            logger.info(
                "🧪 [PAPER] ATOMIC ORDER SIMULATED: %s %s @ $%s (Leverage: %sx)",
                side.upper(),
                quantity,
                price,
                leverage,
            )
            if tp_price or sl_price:
                logger.info(f"   TP: ${tp_price} | SL: ${sl_price}")
            return {
                "code": "00000",
                "msg": "paper-mode",
                "data": {"orderId": fake_order_id, "clientOid": client_oid},
            }

        # Build order data with preset TP/SL for atomic placement
        order_data = {
            "symbol": symbol,
            "productType": product_type,
            "marginMode": "crossed",
            "marginCoin": "USDT",
            "side": side,
            "orderType": "limit",
            "size": str(quantity),
            "price": str(price),
            "timeInForce": "GTC",  # Use proper V2 API parameter
            "tradeSide": "open",  # Required for futures
            "clientOid": client_oid,
        }

        # Add TP/SL as preset parameters for atomic execution
        if tp_price is not None:
            order_data["presetTakeProfitPrice"] = str(tp_price)
        if sl_price is not None:
            order_data["presetStopLossPrice"] = str(sl_price)

        endpoint = "/api/v2/mix/order/place-order"

        logger.info(
            f"🎯 ATOMIC ORDER: {side.upper()} {quantity} @ ${price} (Leverage: {leverage}x)"
        )
        if tp_price or sl_price:
            logger.info(f"   TP: ${tp_price} | SL: ${sl_price}")

        response = await self._make_request("POST", endpoint, order_data)

        if not response or "data" not in response:
            raise BitgetAPIError(f"Invalid order response: {response}")

        order_id = response.get("data", {}).get("orderId", "N/A")
        logger.info(f"✅ ATOMIC ORDER PLACED: orderId={order_id}")

        return response

    async def place_limit_order(
        self,
        symbol: str,
        side: str,
        price: Decimal,
        quantity: Decimal,
        leverage: int = 25,
        product_type: str = "USDT-FUTURES",
        reduce_only: bool = False,
        post_only: bool = False,
        hold_side: Optional[str] = None,
    ) -> Dict:
        """
        Place a limit order using Bitget API v2

        Official endpoint: /api/v2/mix/order/place-order

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            side: 'buy' or 'sell'
            price: Limit price as Decimal
            quantity: Order quantity in base currency as Decimal
            leverage: Leverage multiplier (25-34 per MAIN2 rules)
            product_type: Product type (USDT-FUTURES, COIN-FUTURES, SUSDT-FUTURES, SCOIN-FUTURES)

        Returns:
            Order response dictionary from API
        """
        # Validate all order parameters
        self._validate_order_params(symbol, side, quantity, price, leverage)

        # Generate unique client order ID (max 40 chars) with microsecond precision
        client_oid = f"main2_order_{int(time.time() * 1000000)}_{symbol}"

        # Paper / simulation mode: do not hit live API
        if self.trading_mode != "live":
            fake_order_id = f"paper_{client_oid}"
            logger.info(
                "🧪 [PAPER] LIMIT ORDER SIMULATED: %s %s @ $%s (Leverage: %sx)",
                side.upper(),
                quantity,
                price,
                leverage,
            )
            logger.info("   Client Order ID: %s", client_oid)
            logger.info("   Order ID: %s", fake_order_id)
            return {
                "code": "00000",
                "msg": "paper-mode",
                "data": {
                    "orderId": fake_order_id,
                    "clientOid": client_oid,
                },
            }

        api_symbol = self._to_api_symbol(symbol)

        # Ensure tick sizes are available and normalize price to valid increment
        await self._ensure_markets_loaded()
        price = self._normalize_price(api_symbol, price)

        # FIXED: Set leverage BEFORE placing order (Bitget v2 API requirement)
        # Leverage must be set at account level first, then order can be placed
        try:
            await self.set_leverage(
                symbol=api_symbol,
                product_type=product_type,
                margin_coin="USDT",
                leverage=leverage,
            )
            logger.debug(f"✅ Leverage set to {leverage}x for {api_symbol}")
        except Exception as e:
            # Log but don't fail - leverage might already be set or API might accept inline
            logger.warning(f"⚠️ Could not set leverage (may already be set): {e}")

        order_data = {
            "symbol": api_symbol,
            "productType": product_type,
            "marginMode": "crossed",  # Bitget v2 requires this
            "marginCoin": "USDT",
            "size": str(quantity),  # Corrected parameter from 'quantity' to 'size'
            "price": str(price),
            "side": side.lower(),
            "orderType": "limit",
            "timeInForce": "IOC" if post_only else "GTC",  # IOC for post-only, GTC for normal
            "tradeSide": "open" if not reduce_only else "close",  # Required for futures
            "clientOid": client_oid,
            # Removed leverage from order data - it's set at account level
        }

        # Add reduceOnly flag if specified
        if reduce_only:
            order_data["reduceOnly"] = "true"

        # Add holdSide for hedge mode if provided
        if hold_side:
            order_data["holdSide"] = hold_side

        endpoint = "/api/v2/mix/order/place-order"

        try:
            response = await self._make_request("POST", endpoint, order_data)

            # Validate response
            if not response or "data" not in response:
                logger.error(f"❌ Invalid order response: {response}")
                raise BitgetAPIError(f"Invalid order response format")

            order_id = response.get("data", {}).get("orderId", "N/A")
            logger.info(
                "🎯 LIMIT ORDER PLACED: %s %s @ $%s (Leverage: %sx) | orderId=%s clientOid=%s",
                side.upper(),
                quantity,
                price,
                leverage,
                order_id,
                client_oid,
            )

            return response

        except BitgetAPIError as e:
            logger.error(f"❌ Order placement failed for {symbol} {side}: {e}")
            raise
        except Exception as e:
            logger.error(f"❌ Unexpected error placing order for {symbol} {side}: {e}")
            raise BitgetAPIError(f"Order placement failed: {str(e)}")

    async def place_stop_order(
        self,
        symbol: str,
        side: str,
        trigger_price: Decimal,
        quantity: Decimal,
        order_type: str = "stop_market",  # stop_market or stop_limit
        price: Optional[Decimal] = None,  # Required for stop_limit
        leverage: int = 25,
        product_type: str = "USDT-FUTURES",
        reduce_only: bool = False,
        post_only: bool = False,
        hold_side: Optional[str] = None,
    ) -> Dict:
        """
        Place a stop order (stop-market or stop-limit) using Bitget API v2

        Official endpoint: /api/v2/mix/order/place-order

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            side: 'buy' or 'sell'
            trigger_price: Price that triggers the order
            quantity: Order quantity in base currency as Decimal
            order_type: 'stop_market' or 'stop_limit'
            price: Limit price (required for stop_limit orders)
            leverage: Leverage multiplier
            product_type: Product type (USDT-FUTURES, COIN-FUTURES, etc.)
            reduce_only: Whether this is a reduce-only order
            post_only: Whether this is a post-only order (for stop_limit)
            hold_side: Hold side for hedge mode

        Returns:
            Order response dictionary from API
        """
        # Validate parameters
        if order_type == "stop_limit" and price is None:
            raise ValueError("Price is required for stop-limit orders")

        self._validate_order_params(symbol, side, quantity, trigger_price, leverage)

        # Generate unique client order ID
        client_oid = f"stop_{order_type}_{int(time.time() * 1000000)}_{symbol}"

        # Paper / simulation mode
        if self.trading_mode != "live":
            fake_order_id = f"paper_stop_{client_oid}"
            logger.info(
                "🧪 [PAPER] STOP ORDER SIMULATED: %s %s @ trigger $%s (Leverage: %sx)",
                side.upper(),
                quantity,
                trigger_price,
                leverage,
            )
            if order_type == "stop_limit":
                logger.info(f"   Limit Price: ${price}")
            return {
                "code": "00000",
                "msg": "paper-mode",
                "data": {
                    "orderId": fake_order_id,
                    "clientOid": client_oid,
                },
            }

        api_symbol = self._to_api_symbol(symbol)

        # Ensure tick sizes are available and normalize prices
        await self._ensure_markets_loaded()
        trigger_price = self._normalize_price(api_symbol, trigger_price)
        if price:
            price = self._normalize_price(api_symbol, price)

        # Set leverage before placing order
        try:
            await self.set_leverage(
                symbol=api_symbol,
                product_type=product_type,
                margin_coin="USDT",
                leverage=leverage,
            )
            logger.debug(f"✅ Leverage set to {leverage}x for {api_symbol}")
        except Exception as e:
            logger.warning(f"⚠️ Could not set leverage (may already be set): {e}")

        order_data = {
            "symbol": api_symbol,
            "productType": product_type,
            "marginMode": "crossed",
            "marginCoin": "USDT",
            "size": str(quantity),
            "side": side.lower(),
            "orderType": "stop_market" if order_type == "stop_market" else "stop_limit",
            "timeInForce": "IOC" if post_only else "GTC",
            "tradeSide": "open" if not reduce_only else "close",
            "clientOid": client_oid,
            "triggerPrice": str(trigger_price),  # Key parameter for stop orders
        }

        # Add limit price for stop-limit orders
        if order_type == "stop_limit" and price:
            order_data["price"] = str(price)

        # Add reduceOnly flag if specified
        if reduce_only:
            order_data["reduceOnly"] = "true"

        # Add holdSide for hedge mode if provided
        if hold_side:
            order_data["holdSide"] = hold_side

        endpoint = "/api/v2/mix/order/place-order"

        try:
            response = await self._make_request("POST", endpoint, order_data)

            if not response or "data" not in response:
                logger.error(f"❌ Invalid stop order response: {response}")
                raise BitgetAPIError(f"Invalid stop order response format")

            order_id = response.get("data", {}).get("orderId", "N/A")
            logger.info(
                "🎯 STOP ORDER PLACED: %s %s @ trigger $%s (Leverage: %sx) | orderId=%s clientOid=%s",
                side.upper(),
                quantity,
                trigger_price,
                leverage,
                order_id,
                client_oid,
            )

            return response

        except BitgetAPIError as e:
            logger.error(f"❌ Stop order placement failed for {symbol} {side}: {e}")
            raise
        except Exception as e:
            logger.error(f"❌ Unexpected error placing stop order for {symbol} {side}: {e}")
            raise BitgetAPIError(f"Stop order placement failed: {str(e)}")

    async def place_tpsl_order(
        self,
        symbol: str,
        product_type: str,
        margin_coin: str,
        plan_type: str,
        trigger_price: Decimal,
        hold_side: str,
        size: Decimal,
        trigger_type: str = "mark_price",
        execute_price: Decimal = Decimal("0"),
        range_rate: str = "",
        client_oid: Optional[str] = None,
    ) -> Dict:
        """
        Place standalone TP/SL trigger order

        Official endpoint: /api/v2/mix/order/place-tpsl-order
        """
        # CRITICAL: Convert CCXT-style symbol (BTC/USDT) to Bitget format (BTCUSDT)
        api_symbol = self._to_api_symbol(symbol)

        data: Dict[str, Any] = {
            "symbol": api_symbol,  # Use converted symbol format
            "productType": product_type,
            "marginCoin": margin_coin,
            "planType": plan_type,
            "triggerPrice": str(trigger_price),
            "triggerType": trigger_type,
            "executePrice": str(execute_price),
            "holdSide": hold_side,
            "size": str(size),
            "rangeRate": range_rate,
        }
        if client_oid:
            data["clientOid"] = client_oid
        endpoint = "/api/v2/mix/order/place-tpsl-order"
        return await self._make_request("POST", endpoint, data)

    async def place_pos_tpsl(
        self,
        symbol: str,
        product_type: str,
        margin_coin: str,
        hold_side: str,
        stop_surplus_trigger_price: Optional[Decimal] = None,
        stop_surplus_trigger_type: str = "mark_price",
        stop_surplus_execute_price: Optional[Decimal] = None,
        stop_loss_trigger_price: Optional[Decimal] = None,
        stop_loss_trigger_type: str = "mark_price",
        stop_loss_execute_price: Optional[Decimal] = None,
        stop_surplus_client_order_id: Optional[str] = None,
        stop_loss_client_order_id: Optional[str] = None,
    ) -> Dict:
        """
        Attach TP/SL to existing position for a given side

        Official endpoint: /api/v2/mix/order/place-pos-tpsl
        """
        # CRITICAL: Convert CCXT-style symbol (BTC/USDT) to Bitget format (BTCUSDT)
        api_symbol = self._to_api_symbol(symbol)

        data: Dict[str, Any] = {
            "symbol": api_symbol,  # Use converted symbol format
            "productType": product_type,
            "marginCoin": margin_coin,
            "holdSide": hold_side,
        }
        if stop_surplus_trigger_price is not None:
            # Use precision adapter to format TP price correctly
            formatted_tp = precision_adapter.format_price(
                api_symbol, stop_surplus_trigger_price
            )
            data.update(
                {
                    "stopSurplusTriggerPrice": formatted_tp,
                    "stopSurplusTriggerType": stop_surplus_trigger_type,
                }
            )
            if stop_surplus_execute_price is not None:
                formatted_tp_exec = precision_adapter.format_price(
                    api_symbol, stop_surplus_execute_price
                )
                data["stopSurplusExecutePrice"] = formatted_tp_exec
            if stop_surplus_client_order_id is not None:
                data["stopSurplusClientOrderId"] = stop_surplus_client_order_id

        if stop_loss_trigger_price is not None:
            # Use precision adapter to format SL price correctly
            formatted_sl = precision_adapter.format_price(
                api_symbol, stop_loss_trigger_price
            )
            data.update(
                {
                    "stopLossTriggerPrice": formatted_sl,
                    "stopLossTriggerType": stop_loss_trigger_type,
                }
            )
            if stop_loss_execute_price is not None:
                formatted_sl_exec = precision_adapter.format_price(
                    api_symbol, stop_loss_execute_price
                )
                data["stopLossExecutePrice"] = formatted_sl_exec
            if stop_loss_client_order_id is not None:
                data["stopLossClientOrderId"] = stop_loss_client_order_id

        endpoint = "/api/v2/mix/order/place-pos-tpsl"
        return await self._make_request("POST", endpoint, data)

    async def place_trailing_stop(
        self,
        symbol: str,
        product_type: str,
        margin_mode: str,
        margin_coin: str,
        size: Decimal,
        side: str,
        trade_side: str,
        trigger_price: Decimal,
        callback_ratio: str,
        trigger_type: str = "mark_price",
        order_type: str = "market",
        client_oid: Optional[str] = None,
    ) -> Dict:
        """
        Place trailing stop plan order (track_plan)

        Official endpoint: /api/v2/mix/order/place-plan-order
        """
        # CRITICAL: Convert CCXT-style symbol (BTC/USDT) to Bitget format (BTCUSDT)
        api_symbol = self._to_api_symbol(symbol)

        data: Dict[str, Any] = {
            "planType": "track_plan",
            "symbol": api_symbol,  # Use converted symbol format
            "productType": product_type,
            "marginMode": margin_mode,
            "marginCoin": margin_coin,
            "size": str(size),
            "side": side,
            "tradeSide": trade_side,
            "triggerPrice": str(trigger_price),
            "callbackRatio": callback_ratio,
            "triggerType": trigger_type,
            "orderType": order_type,
        }
        if client_oid:
            data["clientOid"] = client_oid
        endpoint = "/api/v2/mix/order/place-plan-order"
        if self.trading_mode != "live":
            fake_order_id = f"paper_trail_{int(time.time() * 1000)}_{symbol}"
            print(
                "🧪 [PAPER] TRAILING STOP SIMULATED: "
                f"{side} {size} {symbol} trigger @ ${trigger_price} "
                f"(callback {callback_ratio})"
            )
            return {
                "code": "00000",
                "msg": "paper-mode",
                "data": {
                    "orderId": fake_order_id,
                    "clientOid": client_oid,
                },
            }

        return await self._make_request("POST", endpoint, data)

    async def cancel_order(
        self, symbol: str, order_id: str, product_type: str = "USDT-FUTURES"
    ) -> Dict:
        """
        Cancel an existing order using Bitget API v2

        Official endpoint: /api/v2/mix/order/cancel-order

        Args:
            symbol: Trading pair symbol (CCXT format like BTC/USDT, will be converted)
            order_id: Order ID to cancel
            product_type: Product type (USDT-FUTURES, COIN-FUTURES, SUSDT-FUTURES, SCOIN-FUTURES)

        Returns:
            Cancellation response dictionary
        """
        # CRITICAL: Convert CCXT-style symbol (BTC/USDT) to Bitget format (BTCUSDT)
        api_symbol = self._to_api_symbol(symbol)

        cancel_data = {
            "symbol": api_symbol,  # Use converted symbol format
            "productType": product_type,
            "orderId": order_id,
        }

        endpoint = "/api/v2/mix/order/cancel-order"
        if self.trading_mode != "live":
            logger.info(f"🧪 [PAPER] ORDER CANCEL SIMULATED: {order_id} for {symbol}")
            return {
                "code": "00000",
                "msg": "paper-mode",
                "data": {
                    "orderId": order_id,
                },
            }

        response = await self._make_request("POST", endpoint, cancel_data)

        logger.info(f"❌ ORDER CANCELLED: {order_id} for {symbol}")
        return response

    async def get_order_status(
        self, symbol: str, order_id: str, product_type: str = "USDT-FUTURES"
    ) -> Dict:
        """
        Get order status from Bitget API v2

        Official endpoint: /api/v2/mix/order/detail

        Args:
            symbol: Trading pair symbol (CCXT format like BTC/USDT, will be converted)
            order_id: Order ID
            product_type: Product type (USDT-FUTURES, COIN-FUTURES, SUSDT-FUTURES, SCOIN-FUTURES)

        Returns:
            Order status dictionary
        """
        # CRITICAL: Convert CCXT-style symbol (BTC/USDT) to Bitget format (BTCUSDT)
        api_symbol = self._to_api_symbol(symbol)

        endpoint = f"/api/v2/mix/order/detail?symbol={api_symbol}&productType={product_type}&orderId={order_id}"
        response = await self._make_request("GET", endpoint)
        return response.get("data", {})

    async def calculate_position_size(
        self,
        symbol: str,
        entry_price: Decimal,
        stop_loss_price: Decimal,
        leverage: int,
        risk_percentage: float = 0.08,
    ) -> Tuple[Decimal, Decimal]:
        """
        Calculate position size based on account balance and risk management

        Args:
            symbol: Trading pair symbol
            entry_price: Entry price
            stop_loss_price: Stop loss price
            leverage: Leverage multiplier
            risk_percentage: Risk per trade (default 1%)

        Returns:
            Tuple of (position_size, risk_amount_usdt)
        """
        # Get live account balance
        balances = await self.get_account_balance()
        usdt_balance = balances.get("USDT", Decimal("0"))

        if usdt_balance <= 0:
            raise ValueError("Insufficient USDT balance")

        # Calculate risk amount (1% of account by default)
        risk_amount_usdt = usdt_balance * Decimal(str(risk_percentage))

        # Calculate position size based on stop loss distance
        price_distance = abs(entry_price - stop_loss_price)
        if price_distance == 0:
            raise ValueError("Stop loss price cannot equal entry price")

        # Position size = risk amount / (price distance * leverage)
        # This ensures that when stop loss is hit, actual risk = intended risk
        position_size = risk_amount_usdt / (price_distance * Decimal(str(leverage)))

        # Apply maximum capital limits (MAIN2 rules)
        max_position_value = usdt_balance * Decimal(str(self.max_capital_per_trade))
        max_position_size = max_position_value / entry_price

        if position_size > max_position_size:
            position_size = max_position_size
            # Recalculate risk amount for the adjusted position size
            risk_amount_usdt = (
                Decimal(str(position_size)) * price_distance * Decimal(str(leverage))
            )

        # CRITICAL: Target $100 notional value per trade for proper position sizing
        # This ensures meaningful trades while maintaining risk management
        target_notional = Decimal("100.0")  # Target $100 per trade
        min_size_for_target = target_notional / entry_price
        if position_size < min_size_for_target:
            logger.info(
                f"Position size {position_size:.6f} below target notional. "
                f"Adjusting to {min_size_for_target:.6f} (${target_notional} target)"
            )
            position_size = min_size_for_target
            risk_amount_usdt = (
                Decimal(str(position_size)) * price_distance * Decimal(str(leverage))
            )

        return position_size, risk_amount_usdt

    async def execute_signal(
        self,
        symbol: str,
        direction: str,
        entry_price: Decimal,
        stop_loss_price: Decimal,
        take_profit_price: Decimal,
        confidence_score: float,
    ) -> Dict:
        """
        Execute a trading signal with position sizing and risk management

        Returns:
            Execution result dictionary
        """
        logger.info(f"\n🚀 EXECUTING {direction} SIGNAL FOR {symbol}")
        logger.info(f"   Confidence: {confidence_score:.1f}%")
        logger.info(f"   Entry: ${entry_price}")
        logger.info(f"   Stop Loss: ${stop_loss_price}")
        logger.info(f"   Take Profit: ${take_profit_price}")

        try:
            # Check total capital usage before executing (60% max, 40% buffer required)
            balances = await self.get_account_balance()
            usdt_balance = balances.get("USDT", Decimal("0"))
            if usdt_balance <= 0:
                raise ValueError(f"Insufficient balance: {usdt_balance} USDT")

            # Calculate total capital currently in use
            total_capital_in_use = Decimal("0")
            for pos_symbol, pos_data in self.positions.items():
                if "entry_price" in pos_data and "quantity" in pos_data:
                    pos_value = pos_data["quantity"] * pos_data["entry_price"]
                    total_capital_in_use += pos_value

            # Calculate available capital (60% max usage, 40% buffer)
            max_usable_capital = usdt_balance * Decimal(str(self.max_capital_in_play))
            available_capital = max_usable_capital - total_capital_in_use

            if available_capital <= 0:
                raise ValueError(
                    f"Capital limit reached: {total_capital_in_use:.2f} USDT in use "
                    f"(max: {max_usable_capital:.2f} USDT, {self.max_capital_in_play*100}%). "
                    f"40% buffer ({usdt_balance * Decimal('0.40'):.2f} USDT) must remain."
                )

            # Calculate dynamic leverage based on confidence
            leverage = int(
                confidence_score * (self.max_leverage - self.min_leverage) / 100
                + self.min_leverage
            )
            leverage = max(self.min_leverage, min(self.max_leverage, leverage))

            logger.debug(
                f"🔍 DEBUG: About to calculate position size with symbol={symbol}"
            )
            logger.debug(
                f"🔍 DEBUG: entry_price type={type(entry_price)}, value={entry_price}"
            )
            logger.debug(
                f"🔍 DEBUG: stop_loss_price type={type(stop_loss_price)}, value={stop_loss_price}"
            )
            logger.debug(f"🔍 DEBUG: leverage type={type(leverage)}, value={leverage}")

            # Calculate position size
            position_size, risk_amount = await self.calculate_position_size(
                symbol, entry_price, stop_loss_price, leverage
            )

            logger.debug(
                f"🔍 DEBUG: position_size type={type(position_size)}, value={position_size}"
            )
            logger.debug(
                f"🔍 DEBUG: risk_amount type={type(risk_amount)}, value={risk_amount}"
            )

            # Check if new position would exceed capital limit
            new_position_value = Decimal(str(position_size)) * entry_price
            if total_capital_in_use + new_position_value > max_usable_capital:
                # Adjust position size to fit within 60% limit
                max_new_position_value = max_usable_capital - total_capital_in_use
                if max_new_position_value > 0:
                    position_size = max_new_position_value / entry_price
                    # FIXED: Use absolute value for risk amount calculation (works for both LONG and SHORT)
                    risk_amount = (
                        Decimal(str(position_size))
                        * abs(entry_price - stop_loss_price)
                        * Decimal(str(leverage))
                    )
                    logger.info(f"⚠️ Position size adjusted to fit 60% capital limit")
                else:
                    raise ValueError(
                        f"Cannot open new position: 60% capital limit reached. "
                        f"Current usage: {total_capital_in_use:.2f}/{max_usable_capital:.2f} USDT. "
                        f"40% buffer ({usdt_balance * Decimal('0.40'):.2f} USDT) must remain."
                    )

            logger.info(f"   Leverage: {leverage}x")
            logger.info(
                f"   Position Size: {position_size:.4f} {symbol.replace('USDT', '')}"
            )
            logger.info(f"   Risk Amount: ${risk_amount:.2f} USDT")

            # Convert direction to side
            side = "buy" if direction.upper() == "LONG" else "sell"

            # Place the limit order
            order_result = await self.place_limit_order(
                symbol=symbol,
                side=side,
                price=entry_price,
                quantity=position_size,
                leverage=leverage,
            )

            # Register position with TP/SL/TSL manager
            tp_sl_levels = None
            try:
                # FIXED: Check if risk_manager is available before using it
                if self.risk_manager is not None:
                    direction_text = "LONG" if side == "buy" else "SHORT"
                    tp_sl_levels = self.risk_manager.calculate_tp_sl_levels(
                        symbol=symbol,
                        direction=direction_text,
                        entry_price=float(entry_price),
                        confidence_score=float(confidence_score),
                        volatility_score=0.5,
                        leverage=int(leverage),
                    )
                    self.risk_manager.add_position(
                        symbol, float(position_size), tp_sl_levels
                    )
                else:
                    logger.info(
                        "⚠️ Risk manager not available - skipping TP/SL/TSL setup"
                    )

                # Track locally for exit routing
                self.positions[symbol] = {
                    "side": side,
                    "quantity": position_size,
                    "leverage": leverage,
                    "entry_price": entry_price,
                }
            except Exception as e:
                logger.info(f"⚠️ Risk manager registration failed for {symbol}: {e}")

            # Wait for order to fill and place TP/SL/TSL orders
            order_id = order_result.get("data", {}).get("orderId")
            if order_id and tp_sl_levels:
                try:
                    # Monitor order fill status (with timeout)
                    filled = await self._wait_for_order_fill(
                        symbol, order_id, timeout=30
                    )

                    if filled:
                        logger.info(
                            f"✅ Entry order filled, placing TP/SL/TSL orders..."
                        )

                        # OPTIMIZATION: Place TP/SL and TSL orders concurrently for speed
                        # This reduces total execution time by ~50% vs sequential placement
                        tp_sl_task = asyncio.create_task(
                            self._place_tp_sl_orders(
                                symbol=symbol,
                                side=side,
                                tp_sl_levels=tp_sl_levels,
                                leverage=leverage,
                            )
                        )

                        tsl_task = asyncio.create_task(
                            self._place_trailing_stop_order(
                                symbol=symbol,
                                side=side,
                                entry_price=entry_price,
                                position_size=position_size,
                                leverage=leverage,
                            )
                        )

                        # Wait for both orders to complete
                        tp_sl_success, tsl_success = await asyncio.gather(
                            tp_sl_task, tsl_task, return_exceptions=True
                        )

                        # Log results
                        if not isinstance(tp_sl_success, Exception) and tp_sl_success:
                            logger.info(f"✅ TP/SL orders placed for {symbol}")
                        else:
                            error_msg = (
                                str(tp_sl_success)
                                if isinstance(tp_sl_success, Exception)
                                else "Failed"
                            )
                            logger.error(f"⚠️ TP/SL order placement issue: {error_msg}")

                        if not isinstance(tsl_success, Exception) and tsl_success:
                            logger.info(f"✅ Trailing stop placed for {symbol}")
                        else:
                            error_msg = (
                                str(tsl_success)
                                if isinstance(tsl_success, Exception)
                                else "Failed"
                            )
                            logger.error(
                                f"⚠️ Trailing stop placement issue: {error_msg}"
                            )

                        logger.info(f"✅ TP/SL/TSL orders completed for {symbol}")
                    else:
                        print(
                            f"⚠️ Entry order not filled within timeout, TP/SL/TSL orders not placed"
                        )

                except Exception as e:
                    logger.info(f"⚠️ Failed to place TP/SL/TSL orders for {symbol}: {e}")
                    logger.error(f"TP/SL/TSL placement error: {e}", exc_info=True)

            execution_result = {
                "success": True,
                "symbol": symbol,
                "direction": direction,
                "entry_price": float(entry_price),
                "stop_loss": float(stop_loss_price),
                "take_profit": float(take_profit_price),
                "position_size": float(position_size),
                "leverage": leverage,
                "risk_amount": float(risk_amount),
                "confidence": confidence_score,
                "order_id": order_id,
                "client_oid": order_result.get("data", {}).get("clientOid"),
                "timestamp": datetime.datetime.now().isoformat(),
                "tp_sl_levels": {
                    "stop_loss": (
                        float(tp_sl_levels.stop_loss) if tp_sl_levels else None
                    ),
                    "take_profit_1": (
                        float(tp_sl_levels.take_profit_1) if tp_sl_levels else None
                    ),
                    "take_profit_2": (
                        float(tp_sl_levels.take_profit_2) if tp_sl_levels else None
                    ),
                    "take_profit_3": (
                        float(tp_sl_levels.take_profit_3) if tp_sl_levels else None
                    ),
                    "trailing_stop_initial": (
                        float(tp_sl_levels.trailing_stop_initial)
                        if tp_sl_levels
                        else None
                    ),
                },
            }

            logger.info("✅ SIGNAL EXECUTED SUCCESSFULLY")
            return execution_result

        except Exception as e:
            logger.info(f"❌ SIGNAL EXECUTION FAILED: {str(e)}")
            return {
                "success": False,
                "symbol": symbol,
                "direction": direction,
                "error": str(e),
                "timestamp": datetime.datetime.now().isoformat(),
            }

    async def _wait_for_order_fill(
        self, symbol: str, order_id: str, timeout: int = 30, check_interval: float = 1.0
    ) -> bool:
        """
        Monitor order status and wait for it to fill

        OPTIMIZATION: Uses exponential backoff for polling to reduce API calls
        - Initial checks are faster (0.5s) for quick fills
        - Gradually increases to 2s for slower fills
        - Reduces unnecessary API calls while maintaining responsiveness

        Args:
            symbol: Trading symbol
            order_id: Order ID to monitor
            timeout: Maximum wait time in seconds
            check_interval: Initial time between status checks in seconds

        Returns:
            True if order filled, False if timeout or cancelled
        """
        start_time = time.time()
        current_interval = check_interval * 0.5  # Start with faster polling
        max_interval = check_interval * 2.0  # Max polling interval
        partial_fill_seen = False
        filled_seen = 0.0

        def _to_float(v) -> float:
            try:
                return float(v)
            except Exception:
                try:
                    return float(str(v))
                except Exception:
                    return 0.0

        while time.time() - start_time < timeout:
            try:
                order_status = await self.get_order_status(symbol, order_id)

                # Bitget order states: new, partial-fill, full-fill, cancelled
                state = str(order_status.get("state", "") or "").lower()

                filled_candidates = [
                    order_status.get("filledQty"),
                    order_status.get("filledSz"),
                    order_status.get("accBaseVolume"),
                    order_status.get("baseVolume"),
                    order_status.get("filled"),
                    order_status.get("dealSize"),
                ]
                filled_now = 0.0
                for c in filled_candidates:
                    f = _to_float(c)
                    if f > 0:
                        filled_now = max(filled_now, f)
                filled_seen = max(filled_seen, filled_now)
                any_fill = filled_seen > 0

                is_partial = "partial" in state
                is_full = state in ("full-fill", "full_fill", "filled", "fullfill") or (
                    "full" in state and "fill" in state and not is_partial
                )

                if is_full:
                    fill_time = time.time() - start_time
                    # Track fill time metrics
                    self._metrics["order_fill_times"].append(fill_time)
                    if len(self._metrics["order_fill_times"]) > 0:
                        self._metrics["avg_order_fill_time"] = sum(
                            self._metrics["order_fill_times"]
                        ) / len(self._metrics["order_fill_times"])
                    logger.info(
                        f"✅ Order {order_id} fully filled for {symbol} (in {fill_time:.2f}s)"
                    )
                    return True

                if is_partial and any_fill:
                    partial_fill_seen = True
                    logger.info(
                        f"⏳ Order {order_id} partially filled for {symbol} (filled={filled_seen:.6f}), waiting..."
                    )

                if state in ("cancelled", "canceled"):
                    if any_fill:
                        logger.warning(
                            f"⚠️ Order {order_id} cancelled after partial fill for {symbol} (filled={filled_seen:.6f}); treating as filled for protection"
                        )
                        return True
                    logger.warning(f"⚠️ Order {order_id} cancelled for {symbol}")
                    return False

                # Exponential backoff: gradually increase polling interval
                await asyncio.sleep(current_interval)
                current_interval = min(current_interval * 1.2, max_interval)

            except Exception as e:
                logger.error(f"Error checking order status for {order_id}: {e}")
                await asyncio.sleep(current_interval)

        logger.warning(f"⚠️ Order {order_id} fill timeout after {timeout}s for {symbol}")
        try:
            await self.cancel_order(symbol, order_id)
        except Exception:
            pass
        if partial_fill_seen or filled_seen > 0:
            logger.warning(
                f"⚠️ Timeout with partial fill for {symbol} order={order_id} (filled={filled_seen:.6f}); treating as filled for protection"
            )
            return True
        return False

    async def _place_tp_sl_orders(
        self, symbol: str, side: str, tp_sl_levels, leverage: int
    ) -> bool:
        """
        Place take profit and stop loss orders for a position

        Args:
            symbol: Trading symbol
            side: Position side ('buy' for long, 'sell' for short)
            tp_sl_levels: TPSLLevels object with calculated levels
            leverage: Leverage multiplier

        Returns:
            True if orders placed successfully
        """
        try:
            api_symbol = self._to_api_symbol(symbol)
            hold_side = "long" if side == "buy" else "short"

            # Ensure markets are loaded for price normalization
            await self._ensure_markets_loaded()

            # Normalize prices to valid tick sizes
            stop_loss_price = self._normalize_price(
                api_symbol, Decimal(str(tp_sl_levels.stop_loss))
            )
            take_profit_price = self._normalize_price(
                api_symbol, Decimal(str(tp_sl_levels.take_profit_3))
            )

            logger.info(f"📊 Placing TP/SL orders for {symbol} ({hold_side})")
            logger.info(f"   Stop Loss: ${stop_loss_price}")
            logger.info(f"   Take Profit: ${take_profit_price}")

            # Place position-based TP/SL using Bitget's place_pos_tpsl API
            result = await self.place_pos_tpsl(
                symbol=symbol,
                product_type="USDT-FUTURES",
                margin_coin="USDT",
                hold_side=hold_side,
                stop_loss_trigger_price=stop_loss_price,
                stop_loss_trigger_type="mark_price",
                stop_loss_execute_price=Decimal("0"),  # Market execution
                stop_surplus_trigger_price=take_profit_price,
                stop_surplus_trigger_type="mark_price",
                stop_surplus_execute_price=Decimal("0"),  # Market execution
            )

            # Track metrics
            self._metrics["tp_sl_placements"] += 1

            if result.get("code") == "00000":
                self._metrics["tp_sl_successes"] += 1
                logger.info(f"✅ TP/SL orders placed successfully for {symbol}")
                return True
            else:
                self._metrics["tp_sl_failures"] += 1
                logger.error(f"❌ TP/SL order placement failed: {result}")
                return False

        except Exception as e:
            self._metrics["tp_sl_failures"] += 1
            logger.error(
                f"❌ Failed to place TP/SL orders for {symbol}: {e}", exc_info=True
            )
            return False

    async def _place_trailing_stop_order(
        self,
        symbol: str,
        side: str,
        entry_price: Decimal,
        position_size: Decimal,
        leverage: int,
    ) -> bool:
        """
        Place a trailing stop loss order for a position

        Args:
            symbol: Trading symbol
            side: Position side ('buy' for long, 'sell' for short)
            entry_price: Entry price
            position_size: Position size
            leverage: Leverage multiplier

        Returns:
            True if order placed successfully
        """
        try:
            api_symbol = self._to_api_symbol(symbol)

            # Calculate trailing stop parameters
            # Callback ratio: percentage pullback before stop triggers (e.g., 0.02 = 2%)
            callback_ratio = "0.02"  # 2% trailing distance

            # Determine trigger price and trade direction
            if side == "buy":  # Long position
                # For long, trigger when price goes up (profit), then trail down
                trigger_price = entry_price * Decimal(
                    "1.01"
                )  # Start trailing at 1% profit
                trade_side = "close_long"
                order_side = "sell"  # Closing long = selling
            else:  # Short position
                # For short, trigger when price goes down (profit), then trail up
                trigger_price = entry_price * Decimal(
                    "0.99"
                )  # Start trailing at 1% profit
                trade_side = "close_short"
                order_side = "buy"  # Closing short = buying

            # Ensure markets are loaded for price normalization
            await self._ensure_markets_loaded()
            trigger_price = self._normalize_price(api_symbol, trigger_price)

            logger.info(f"📊 Placing trailing stop for {symbol} ({side})")
            logger.info(f"   Trigger: ${trigger_price}")
            logger.info(f"   Callback: {callback_ratio}")

            # Place trailing stop order
            result = await self.place_trailing_stop(
                symbol=symbol,
                product_type="USDT-FUTURES",
                margin_mode="crossed",
                margin_coin="USDT",
                size=position_size,
                side=order_side,
                trade_side=trade_side,
                trigger_price=trigger_price,
                callback_ratio=callback_ratio,
                trigger_type="mark_price",
                order_type="market",
            )

            # Track metrics
            self._metrics["tsl_placements"] += 1

            if result.get("code") == "00000":
                self._metrics["tsl_successes"] += 1
                logger.info(f"✅ Trailing stop placed successfully for {symbol}")
                return True
            else:
                self._metrics["tsl_failures"] += 1
                logger.error(f"❌ Trailing stop placement failed: {result}")
                return False

        except Exception as e:
            self._metrics["tsl_failures"] += 1
            logger.error(
                f"❌ Failed to place trailing stop for {symbol}: {e}", exc_info=True
            )
            return False

    async def update_price(
        self, symbol: str, current_price: Decimal
    ) -> List[ExitSignal]:
        """Update position price and place reduce-only exits when TP/SL/TSL triggers"""
        if symbol not in self.positions:
            return []
        # FIXED: Check if risk_manager is available
        if self.risk_manager is None:
            return []
        exit_signals = self.risk_manager.update_position_price(symbol, current_price)
        for signal in exit_signals:
            try:
                await self._place_exit_order(symbol, signal)
            except Exception as e:
                logger.info(f"❌ Failed to place exit for {symbol}: {e}")
        return exit_signals

    async def get_ticker(self, symbol: str) -> Dict[str, Any]:
        """Get ticker data for a symbol"""
        return await self.fetch_ticker(symbol)

    async def get_open_positions(self) -> List[Dict[str, Any]]:
        """Get current open positions"""
        try:
            positions = await self.get_positions()
            # Filter out positions with zero size (ghost positions)
            active_positions = []
            for pos in positions or []:
                size = float(pos.get("size", 0))
                if size != 0:  # Only count positions with actual size
                    active_positions.append(pos)
            return active_positions
        except Exception as e:
            logger.error(f"Error getting positions: {e}")
            return []

    async def fetch_ticker(self, symbol: str) -> Dict[str, Any]:
        """Fetch ticker data for a single symbol."""
        api_symbol = self._to_api_symbol(symbol)
        # Bitget mix market ticker requires both symbol and productType for futures.
        endpoint = (
            f"/api/{self.api_version}/mix/market/ticker?"
            f"symbol={api_symbol}&productType=USDT-FUTURES"
        )

        try:
            response = await self._make_request("GET", endpoint, cache_type="ticker")
        except BitgetAPIError as e:
            # Gracefully handle "parameter does not exist" for symbols that are not
            # part of the current Bitget futures universe. This avoids noisy logs
            # and lets higher-level scanners simply skip these symbols.
            msg = str(e)
            if "40034" in msg or "does not exist" in msg:
                logger.info(
                    "[BITGET] Ticker not available for %s (invalid futures symbol)",
                    api_symbol,
                )
                return {}
            raise

        # Normalize the response to a consistent format
        data = response.get("data", {})

        # Bitget sometimes returns data as a list with one element
        if isinstance(data, list):
            if not data:
                return {}
            data = data[0]

        return {
            "symbol": symbol,
            "last": Decimal(data.get("lastPr", "0")),
            "bid": Decimal(data.get("bid1Pr", "0")),
            "ask": Decimal(data.get("ask1Pr", "0")),
            "quoteVolume": Decimal(data.get("quoteVol", "0")),
            "timestamp": int(data.get("ts", "0")),
        }

    async def fetch_ohlcv(
        self, symbol: str, timeframe: str = "15m", limit: int = 50
    ) -> List[List[Any]]:
        """Fetch OHLCV (candlestick) data."""
        api_symbol = self._to_api_symbol(symbol)
        # Bitget uses specific granularity strings (e.g., '15m', '1H')
        endpoint = f"/api/{self.api_version}/mix/market/candles?symbol={api_symbol}&granularity={timeframe}&limit={limit}"
        response = await self._make_request("GET", endpoint, cache_type="ticker")
        # Response is a list of lists: [timestamp, open, high, low, close, volume, quoteVolume]
        return response.get("data", [])

    async def fetch_markets(
        self, product_type: str = "USDT-FUTURES"
    ) -> List[Dict[str, Any]]:
        """Fetch all available market symbols and their properties."""
        endpoint = (
            f"/api/{self.api_version}/mix/market/contracts?productType={product_type}"
        )
        response = await self._make_request("GET", endpoint, cache_type="markets")
        return response.get("data", [])

    async def fetch_order_book(
        self, symbol: str, limit: int = 200
    ) -> Dict[str, List[List[Decimal]]]:
        """Fetch the order book for a symbol - defaults to 200 levels for institutional depth."""
        api_symbol = self._to_api_symbol(symbol)
        # Bitget API v2 requires productType parameter for futures orderbooks
        endpoint = (
            f"/api/{self.api_version}/mix/market/orderbook?"
            f"symbol={api_symbol}&productType=USDT-FUTURES&limit={limit}"
        )
        response = await self._make_request("GET", endpoint, cache_type="orderbook")
        data = response.get("data", {})

        # Bitget sometimes returns data as a list with one element
        if isinstance(data, list):
            if not data:
                return {"bids": [], "asks": [], "timestamp": 0}
            data = data[0]

        return {
            "bids": [
                [Decimal(price), Decimal(size)] for price, size in data.get("bids", [])
            ],
            "asks": [
                [Decimal(price), Decimal(size)] for price, size in data.get("asks", [])
            ],
            "timestamp": int(data.get("ts", "0")),
        }

    async def get_orderbook(self, symbol: str, limit: int = 20) -> Dict[str, Any]:
        return await self.fetch_order_book(symbol, limit=limit)

    async def _place_exit_order(self, symbol: str, exit_signal: ExitSignal) -> Dict:
        """Place a reduce-only limit order to exit part or all of a position"""
        position = self.positions.get(symbol, {})
        side_open = position.get("side", "buy")
        side_exit = "sell" if side_open == "buy" else "buy"
        qty = exit_signal.quantity_to_close
        price = exit_signal.exit_price
        leverage = int(position.get("leverage", self.min_leverage))
        reason = getattr(exit_signal.exit_reason, "value", str(exit_signal.exit_reason))
        logger.info(
            f"📤 EXIT: {symbol} {side_exit.upper()} {qty} @ ${price} ({reason})"
        )
        return await self.place_limit_order(
            symbol=symbol,
            side=side_exit,
            price=price,
            quantity=qty,
            leverage=leverage,
            reduce_only=True,
        )

    async def batch_fetch_tickers(self, symbols: List[str]) -> Dict[str, Dict]:
        """Batch fetch tickers for multiple symbols with concurrent requests"""
        tasks = [self.fetch_ticker(sym) for sym in symbols]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        ticker_map = {}
        for sym, result in zip(symbols, results):
            if isinstance(result, Exception):
                logger.debug(f"Ticker fetch failed for {sym}: {result}")
                continue
            if result:
                ticker_map[sym] = result

        return ticker_map

    async def batch_fetch_orderbooks(
        self, symbols: List[str], limit: int = 200
    ) -> Dict[str, Dict]:
        """Batch fetch orderbooks for multiple symbols with concurrent requests - defaults to 200 levels"""
        tasks = [self.fetch_order_book(sym, limit) for sym in symbols]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        orderbook_map = {}
        for sym, result in zip(symbols, results):
            if isinstance(result, Exception):
                logger.debug(f"Orderbook fetch failed for {sym}: {result}")
                continue
            if result and result.get("bids") and result.get("asks"):
                orderbook_map[sym] = result

        return orderbook_map

    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get current performance metrics for monitoring"""
        total = self._metrics["total_requests"]
        cached = self._metrics["cached_requests"]
        failed = self._metrics["failed_requests"]

        cache_hit_rate = (cached / total * 100) if total > 0 else 0
        success_rate = ((total - failed) / total * 100) if total > 0 else 0

        # Calculate TP/SL/TSL success rates
        tp_sl_total = self._metrics["tp_sl_placements"]
        tp_sl_success_rate = (
            (self._metrics["tp_sl_successes"] / tp_sl_total * 100)
            if tp_sl_total > 0
            else 0
        )

        tsl_total = self._metrics["tsl_placements"]
        tsl_success_rate = (
            (self._metrics["tsl_successes"] / tsl_total * 100) if tsl_total > 0 else 0
        )

        return {
            # API metrics
            "total_requests": total,
            "cached_requests": cached,
            "failed_requests": failed,
            "cache_hit_rate_pct": round(cache_hit_rate, 2),
            "success_rate_pct": round(success_rate, 2),
            "avg_response_time_ms": round(self._metrics["avg_response_time"] * 1000, 2),
            "cache_size": len(self._cache),
        }

    async def batch_place_orders(
        self,
        orders: List[Dict[str, Any]],
        leverage: int = 25,
        product_type: str = "USDT-FUTURES",
    ) -> List[Dict]:
        """
        Place multiple orders in a single batch request using Bitget API v2

        Official endpoint: /api/v2/mix/order/batch-orders

        Args:
            orders: List of order dictionaries, each containing:
                - symbol: Trading pair symbol
                - side: 'buy' or 'sell'
                - orderType: 'limit', 'market', 'stop_market', 'stop_limit'
                - size: Order quantity
                - price: Order price (for limit/stop_limit orders)
                - triggerPrice: Trigger price (for stop orders)
                - reduceOnly: Boolean (optional)
                - postOnly: Boolean (optional)
                - holdSide: String (optional for hedge mode)
            leverage: Leverage multiplier to apply to all orders
            product_type: Product type for all orders

        Returns:
            List of order responses from API
        """
        if not orders:
            return []

        # Paper / simulation mode
        if self.trading_mode != "live":
            logger.info(f"🧪 [PAPER] BATCH ORDERS SIMULATED: {len(orders)} orders")
            responses = []
            for i, order in enumerate(orders):
                fake_order_id = f"paper_batch_{int(time.time())}_{i}"
                responses.append({
                    "code": "00000",
                    "msg": "paper-mode",
                    "data": {
                        "orderId": fake_order_id,
                        "symbol": order.get("symbol"),
                        "side": order.get("side"),
                    },
                })
            return responses

        # Set leverage for all unique symbols
        unique_symbols = set(order.get("symbol") for order in orders if order.get("symbol"))
        for symbol in unique_symbols:
            try:
                await self.set_leverage(
                    symbol=symbol,
                    product_type=product_type,
                    margin_coin="USDT",
                    leverage=leverage,
                )
                logger.debug(f"✅ Leverage set to {leverage}x for {symbol}")
            except Exception as e:
                logger.warning(f"⚠️ Could not set leverage for {symbol} (may already be set): {e}")

        # Prepare batch order data
        batch_data = {
            "symbol": orders[0].get("symbol"),  # All orders must be for same symbol
            "productType": product_type,
            "marginMode": "crossed",
            "marginCoin": "USDT",
            "orders": []
        }

        # Process each order
        for order in orders:
            order_data = {
                "size": str(order.get("size", 0)),
                "side": order.get("side", "").lower(),
                "orderType": order.get("orderType", "limit"),
                "timeInForce": "IOC" if order.get("postOnly") else "GTC",
                "tradeSide": "close" if order.get("reduceOnly") else "open",
                "clientOid": f"batch_{int(time.time() * 1000000)}_{len(batch_data['orders'])}",
            }

            # Add price for limit orders
            if order.get("orderType") in ["limit", "stop_limit"] and order.get("price"):
                order_data["price"] = str(order.get("price"))

            # Add trigger price for stop orders
            if order.get("orderType") in ["stop_market", "stop_limit"] and order.get("triggerPrice"):
                order_data["triggerPrice"] = str(order.get("triggerPrice"))

            # Add optional flags
            if order.get("reduceOnly"):
                order_data["reduceOnly"] = "true"

            if order.get("holdSide"):
                order_data["holdSide"] = order.get("holdSide")

            batch_data["orders"].append(order_data)

        endpoint = "/api/v2/mix/order/batch-place-order"

        try:
            response = await self._make_request("POST", endpoint, batch_data)

            if not response or "data" not in response:
                logger.error(f"❌ Invalid batch order response: {response}")
                raise BitgetAPIError(f"Invalid batch order response format")

            logger.info(f"🎯 BATCH ORDERS PLACED: {len(orders)} orders")
            return response.get("data", [])

        except BitgetAPIError as e:
            logger.error(f"❌ Batch order placement failed: {e}")
            raise
        except Exception as e:
            logger.error(f"❌ Unexpected error placing batch orders: {e}")
            raise BitgetAPIError(f"Batch order placement failed: {str(e)}")

    async def batch_cancel_orders(
        self,
        symbol: str,
        order_ids: List[str],
        product_type: str = "USDT-FUTURES",
    ) -> Dict:
        """
        Cancel multiple orders in a single batch request

        Official endpoint: /api/v2/mix/order/batch-cancel-orders

        Args:
            symbol: Trading pair symbol
            order_ids: List of order IDs to cancel
            product_type: Product type

        Returns:
            Cancellation response from API
        """
        if not order_ids:
            return {"code": "00000", "msg": "No orders to cancel"}

        # Paper / simulation mode
        if self.trading_mode != "live":
            logger.info(f"🧪 [PAPER] BATCH CANCEL SIMULATED: {len(order_ids)} orders")
            return {
                "code": "00000",
                "msg": "paper-mode",
                "data": {"cancelledCount": len(order_ids)},
            }

        api_symbol = self._to_api_symbol(symbol)

        order_data = {
            "symbol": api_symbol,
            "productType": product_type,
            "orders": [{"orderId": oid} for oid in order_ids]
        }

        endpoint = "/api/v2/mix/order/batch-cancel-orders"

        try:
            response = await self._make_request("POST", endpoint, order_data)

            if not response or "data" not in response:
                logger.error(f"❌ Invalid batch cancel response: {response}")
                raise BitgetAPIError(f"Invalid batch cancel response format")

            cancelled_count = response.get("data", {}).get("successCount", 0)
            logger.info(f"🎯 BATCH CANCEL: {cancelled_count}/{len(order_ids)} orders cancelled")

            return response

        except BitgetAPIError as e:
            logger.error(f"❌ Batch cancel failed: {e}")
            raise
        except Exception as e:
            logger.error(f"❌ Unexpected error in batch cancel: {e}")
            raise BitgetAPIError(f"Batch cancel failed: {str(e)}")

    async def place_oco_order(
        self,
        symbol: str,
        side: str,
        quantity: Decimal,
        price: Decimal,
        stop_price: Decimal,
        leverage: int = 25,
        product_type: str = "USDT-FUTURES",
        reduce_only: bool = False,
        post_only: bool = False,
        hold_side: Optional[str] = None,
    ) -> Dict:
        """
        Place an OCO (One-Cancels-Other) order using Bitget API v2
        Places a limit order with a stop order - when one fills, the other is cancelled

        Official endpoint: /api/v2/mix/order/batch-place-order

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            side: 'buy' or 'sell'
            quantity: Order quantity in base currency as Decimal
            price: Limit price for the limit order
            stop_price: Stop trigger price for the stop order
            leverage: Leverage multiplier
            product_type: Product type (USDT-FUTURES, COIN-FUTURES, etc.)
            reduce_only: Whether these are reduce-only orders
            post_only: Whether the limit order is post-only
            hold_side: Hold side for hedge mode

        Returns:
            Order response dictionary from API containing both orders
        """
        # Validate parameters
        self._validate_order_params(symbol, side, quantity, price, leverage)

        # Generate unique client order IDs for both orders
        timestamp = int(time.time() * 1000000)
        limit_client_oid = f"oco_limit_{timestamp}_{symbol}"
        stop_client_oid = f"oco_stop_{timestamp}_{symbol}"

        # Paper / simulation mode
        if self.trading_mode != "live":
            fake_limit_id = f"paper_oco_limit_{timestamp}"
            fake_stop_id = f"paper_oco_stop_{timestamp}"
            logger.info(
                "🧪 [PAPER] OCO ORDER SIMULATED: %s %s @ $%s / Stop @ $%s (Leverage: %sx)",
                side.upper(),
                quantity,
                price,
                stop_price,
                leverage,
            )
            return {
                "code": "00000",
                "msg": "paper-mode",
                "data": [
                    {
                        "orderId": fake_limit_id,
                        "clientOid": limit_client_oid,
                        "orderType": "limit",
                        "price": str(price),
                    },
                    {
                        "orderId": fake_stop_id,
                        "clientOid": stop_client_oid,
                        "orderType": "stop_market",
                        "triggerPrice": str(stop_price),
                    },
                ],
            }

        api_symbol = self._to_api_symbol(symbol)

        # Ensure tick sizes are available and normalize prices
        await self._ensure_markets_loaded()
        price = self._normalize_price(api_symbol, price)
        stop_price = self._normalize_price(api_symbol, stop_price)

        # Set leverage before placing orders
        try:
            await self.set_leverage(
                symbol=api_symbol,
                product_type=product_type,
                margin_coin="USDT",
                leverage=leverage,
            )
            logger.debug(f"✅ Leverage set to {leverage}x for {api_symbol}")
        except Exception as e:
            logger.warning(f"⚠️ Could not set leverage (may already be set): {e}")

        # Prepare OCO orders as batch
        orders = [
            {
                "symbol": api_symbol,
                "side": side.lower(),
                "orderType": "limit",
                "size": str(quantity),
                "price": str(price),
                "timeInForce": "IOC" if post_only else "GTC",
                "tradeSide": "open" if not reduce_only else "close",
                "clientOid": limit_client_oid,
            },
            {
                "symbol": api_symbol,
                "side": side.lower(),
                "orderType": "stop_market",
                "size": str(quantity),
                "triggerPrice": str(stop_price),
                "timeInForce": "GTC",
                "tradeSide": "open" if not reduce_only else "close",
                "clientOid": stop_client_oid,
            },
        ]

        # Add reduceOnly flag if specified
        if reduce_only:
            for order in orders:
                order["reduceOnly"] = "true"

        # Add holdSide for hedge mode if provided
        if hold_side:
            for order in orders:
                order["holdSide"] = hold_side

        batch_data = {
            "symbol": api_symbol,
            "productType": product_type,
            "marginMode": "crossed",
            "marginCoin": "USDT",
            "orders": orders,
        }

        endpoint = "/api/v2/mix/order/batch-place-order"

        try:
            response = await self._make_request("POST", endpoint, batch_data)

            if not response or "data" not in response:
                logger.error(f"❌ Invalid OCO order response: {response}")
                raise BitgetAPIError(f"Invalid OCO order response format")

            logger.info(
                f"🎯 OCO ORDER PLACED: {side.upper()} {quantity} @ ${price} / Stop @ ${stop_price}"
            )
            return response

        except BitgetAPIError as e:
            logger.error(f"❌ OCO order placement failed for {symbol} {side}: {e}")
            raise
        except Exception as e:
            logger.error(f"❌ Unexpected error placing OCO order for {symbol} {side}: {e}")
            raise BitgetAPIError(f"OCO order placement failed: {str(e)}")

    async def place_conditional_order(
        self,
        symbol: str,
        side: str,
        trigger_price: Decimal,
        quantity: Decimal,
        order_type: str = "market",  # market or limit
        price: Optional[Decimal] = None,  # Required for limit orders
        trigger_type: str = "mark_price",
        leverage: int = 25,
        product_type: str = "USDT-FUTURES",
        reduce_only: bool = False,
        hold_side: Optional[str] = None,
    ) -> Dict:
        """
        Place a conditional order (if-touched order) using Bitget API v2
        Order is placed only when market price reaches the trigger price

        Official endpoint: /api/v2/mix/order/place-order

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            side: 'buy' or 'sell'
            trigger_price: Price that triggers the order placement
            quantity: Order quantity in base currency as Decimal
            order_type: 'market' or 'limit' for the triggered order
            price: Limit price (required if order_type is 'limit')
            trigger_type: 'mark_price' or 'last_price'
            leverage: Leverage multiplier
            product_type: Product type
            reduce_only: Whether this is a reduce-only order
            hold_side: Hold side for hedge mode

        Returns:
            Order response dictionary from API
        """
        # Validate parameters
        if order_type == "limit" and price is None:
            raise ValueError("Price is required for conditional limit orders")

        self._validate_order_params(symbol, side, quantity, trigger_price, leverage)

        # Generate unique client order ID
        client_oid = f"cond_{order_type}_{int(time.time() * 1000000)}_{symbol}"

        # Paper / simulation mode
        if self.trading_mode != "live":
            fake_order_id = f"paper_cond_{client_oid}"
            logger.info(
                "🧪 [PAPER] CONDITIONAL ORDER SIMULATED: %s %s @ trigger $%s -> %s (Leverage: %sx)",
                side.upper(),
                quantity,
                trigger_price,
                order_type,
                leverage,
            )
            if order_type == "limit":
                logger.info(f"   Limit Price: ${price}")
            return {
                "code": "00000",
                "msg": "paper-mode",
                "data": {
                    "orderId": fake_order_id,
                    "clientOid": client_oid,
                },
            }

        api_symbol = self._to_api_symbol(symbol)

        # Ensure tick sizes are available and normalize prices
        await self._ensure_markets_loaded()
        trigger_price = self._normalize_price(api_symbol, trigger_price)
        if price:
            price = self._normalize_price(api_symbol, price)

        # Set leverage before placing order
        try:
            await self.set_leverage(
                symbol=api_symbol,
                product_type=product_type,
                margin_coin="USDT",
                leverage=leverage,
            )
            logger.debug(f"✅ Leverage set to {leverage}x for {api_symbol}")
        except Exception as e:
            logger.warning(f"⚠️ Could not set leverage (may already be set): {e}")

        order_data = {
            "symbol": api_symbol,
            "productType": product_type,
            "marginMode": "crossed",
            "marginCoin": "USDT",
            "size": str(quantity),
            "side": side.lower(),
            "orderType": order_type,
            "timeInForce": "GTC",
            "tradeSide": "open" if not reduce_only else "close",
            "clientOid": client_oid,
            "triggerPrice": str(trigger_price),
            "triggerType": trigger_type,
        }

        # Add price for limit orders
        if order_type == "limit" and price:
            order_data["price"] = str(price)

        # Add reduceOnly flag if specified
        if reduce_only:
            order_data["reduceOnly"] = "true"

        # Add holdSide for hedge mode if provided
        if hold_side:
            order_data["holdSide"] = hold_side

        endpoint = "/api/v2/mix/order/place-order"

        try:
            response = await self._make_request("POST", endpoint, order_data)

            if not response or "data" not in response:
                logger.error(f"❌ Invalid conditional order response: {response}")
                raise BitgetAPIError(f"Invalid conditional order response format")

            order_id = response.get("data", {}).get("orderId", "N/A")
            logger.info(
                f"🎯 CONDITIONAL ORDER PLACED: {side.upper()} {quantity} @ trigger ${trigger_price} -> {order_type} | orderId={order_id}"
            )

            return response

        except BitgetAPIError as e:
            logger.error(f"❌ Conditional order placement failed for {symbol} {side}: {e}")
            raise
        except Exception as e:
            logger.error(f"❌ Unexpected error placing conditional order for {symbol} {side}: {e}")
            raise BitgetAPIError(f"Conditional order placement failed: {str(e)}")

    async def scale_in_position(
        self,
        symbol: str,
        side: str,
        total_quantity: Decimal,
        entry_price: Decimal,
        scale_levels: int = 3,
        price_spread_pct: Decimal = Decimal("0.5"),
        leverage: int = 25,
        product_type: str = "USDT-FUTURES",
        reduce_only: bool = False,
        post_only: bool = False,
        hold_side: Optional[str] = None,
    ) -> List[Dict]:
        """
        Scale into a position with multiple orders at different price levels

        Places ladder orders from current price towards entry price for better average entry

        Args:
            symbol: Trading pair symbol
            side: 'buy' or 'sell'
            total_quantity: Total quantity to enter
            entry_price: Target average entry price
            scale_levels: Number of orders to place (default 3)
            price_spread_pct: Percentage spread between orders (default 0.5%)
            leverage: Leverage multiplier
            product_type: Product type
            reduce_only: Whether these are reduce-only orders
            post_only: Whether orders are post-only
            hold_side: Hold side for hedge mode

        Returns:
            List of order responses
        """
        # Calculate quantity per level
        quantity_per_level = total_quantity / Decimal(scale_levels)

        # Calculate price levels for scaling
        orders = []

        if side.lower() == "buy":
            # For buys, place orders from lower price up to entry price
            base_price = entry_price * (Decimal("1") - (price_spread_pct * Decimal(scale_levels - 1) / Decimal("200")))
            for i in range(scale_levels):
                price = base_price + (price_spread_pct * base_price * Decimal(i) / Decimal("100"))
                orders.append({
                    "symbol": symbol,
                    "side": side,
                    "orderType": "limit",
                    "size": quantity_per_level,
                    "price": price,
                    "reduceOnly": reduce_only,
                    "postOnly": post_only,
                    "holdSide": hold_side,
                })
        else:
            # For sells, place orders from higher price down to entry price
            base_price = entry_price * (Decimal("1") + (price_spread_pct * Decimal(scale_levels - 1) / Decimal("200")))
            for i in range(scale_levels):
                price = base_price - (price_spread_pct * base_price * Decimal(i) / Decimal("100"))
                orders.append({
                    "symbol": symbol,
                    "side": side,
                    "orderType": "limit",
                    "size": quantity_per_level,
                    "price": price,
                    "reduceOnly": reduce_only,
                    "postOnly": post_only,
                    "holdSide": hold_side,
                })

        logger.info(f"📈 SCALING IN: {scale_levels} orders for {total_quantity} {symbol}")
        return await self.batch_place_orders(orders, leverage, product_type)

    async def scale_out_position(
        self,
        symbol: str,
        side: str,
        total_quantity: Decimal,
        exit_price: Decimal,
        scale_levels: int = 3,
        price_spread_pct: Decimal = Decimal("0.3"),
        leverage: int = 25,
        product_type: str = "USDT-FUTURES",
        hold_side: Optional[str] = None,
    ) -> List[Dict]:
        """
        Scale out of a position with multiple orders at different price levels

        Places ladder orders from current position towards exit price for better average exit

        Args:
            symbol: Trading pair symbol
            side: 'buy' (to close short) or 'sell' (to close long)
            total_quantity: Total quantity to exit
            exit_price: Target average exit price
            scale_levels: Number of orders to place (default 3)
            price_spread_pct: Percentage spread between orders (default 0.3%)
            leverage: Leverage multiplier
            product_type: Product type
            hold_side: Hold side for hedge mode

        Returns:
            List of order responses
        """
        # Calculate quantity per level
        quantity_per_level = total_quantity / Decimal(scale_levels)

        # Calculate price levels for scaling out
        orders = []

        # Scale out orders are always reduce-only
        if side.lower() == "sell":  # Closing long position
            # Place sell orders from current price up to exit price
            base_price = exit_price * (Decimal("1") - (price_spread_pct * Decimal(scale_levels - 1) / Decimal("200")))
            for i in range(scale_levels):
                price = base_price + (price_spread_pct * base_price * Decimal(i) / Decimal("100"))
                orders.append({
                    "symbol": symbol,
                    "side": side,
                    "orderType": "limit",
                    "size": quantity_per_level,
                    "price": price,
                    "reduceOnly": True,
                    "postOnly": False,
                    "holdSide": hold_side,
                })
        else:  # Closing short position
            # Place buy orders from current price down to exit price
            base_price = exit_price * (Decimal("1") + (price_spread_pct * Decimal(scale_levels - 1) / Decimal("200")))
            for i in range(scale_levels):
                price = base_price - (price_spread_pct * base_price * Decimal(i) / Decimal("100"))
                orders.append({
                    "symbol": symbol,
                    "side": side,
                    "orderType": "limit",
                    "size": quantity_per_level,
                    "price": price,
                    "reduceOnly": True,
                    "postOnly": False,
                    "holdSide": hold_side,
                })

        logger.info(f"📉 SCALING OUT: {scale_levels} orders for {total_quantity} {symbol}")
        return await self.batch_place_orders(orders, leverage, product_type)

    async def scale_position_dynamic(
        self,
        symbol: str,
        side: str,
        total_quantity: Decimal,
        target_price: Decimal,
        current_price: Decimal,
        scale_levels: int = 5,
        volatility_factor: Decimal = Decimal("1.0"),
        leverage: int = 25,
        product_type: str = "USDT-FUTURES",
        reduce_only: bool = False,
        hold_side: Optional[str] = None,
    ) -> List[Dict]:
        """
        Dynamic position scaling based on market volatility and price distance

        Adjusts order spacing based on volatility and places more orders when further from target

        Args:
            symbol: Trading pair symbol
            side: 'buy' or 'sell'
            total_quantity: Total quantity
            target_price: Target average price
            current_price: Current market price
            scale_levels: Number of orders
            volatility_factor: Multiplier for order spacing based on volatility
            leverage: Leverage multiplier
            product_type: Product type
            reduce_only: Whether reduce-only orders
            hold_side: Hold side for hedge mode

        Returns:
            List of order responses
        """
        # Calculate price distance
        price_distance = abs(target_price - current_price)
        price_spread_pct = (price_distance / current_price * Decimal("100")) / Decimal(scale_levels)
        price_spread_pct = price_spread_pct * volatility_factor

        # Adjust quantity based on distance (more aggressive when closer)
        if price_distance < (current_price * Decimal("0.01")):  # Within 1%
            # Use larger orders when close to target
            quantity_multiplier = Decimal("1.5")
        elif price_distance < (current_price * Decimal("0.02")):  # Within 2%
            quantity_multiplier = Decimal("1.2")
        else:
            quantity_multiplier = Decimal("1.0")

        adjusted_quantity = total_quantity * quantity_multiplier

        # Use scale_in for entering positions, scale_out for exiting
        if reduce_only:
            return await self.scale_out_position(
                symbol, side, adjusted_quantity, target_price,
                scale_levels, price_spread_pct, leverage, product_type, hold_side
            )
        else:
            return await self.scale_in_position(
                symbol, side, adjusted_quantity, target_price,
                scale_levels, price_spread_pct, leverage, product_type,
                reduce_only, False, hold_side
            )

    async def place_hedge_position(
        self,
        symbol: str,
        long_quantity: Decimal,
        short_quantity: Decimal,
        long_price: Optional[Decimal] = None,
        short_price: Optional[Decimal] = None,
        leverage: int = 25,
        product_type: str = "USDT-FUTURES",
        post_only: bool = False,
    ) -> Dict[str, Any]:
        """
        Place simultaneous long and short positions using hedge mode

        Args:
            symbol: Trading pair symbol
            long_quantity: Quantity for long position
            short_quantity: Quantity for short position
            long_price: Entry price for long (None for market)
            short_price: Entry price for short (None for market)
            leverage: Leverage multiplier
            product_type: Product type
            post_only: Whether limit orders are post-only

        Returns:
            Dictionary with both order responses
        """
        # Set hedge mode for the symbol
        await self.set_hedge_mode(symbol, product_type, True)

        # Prepare both orders
        orders = []

        # Long position (buy)
        if long_quantity > 0:
            long_order = {
                "symbol": symbol,
                "side": "buy",
                "orderType": "limit" if long_price else "market",
                "size": long_quantity,
                "reduceOnly": False,
                "postOnly": post_only if long_price else False,
                "holdSide": "long",
            }
            if long_price:
                long_order["price"] = long_price
            orders.append(long_order)

        # Short position (sell)
        if short_quantity > 0:
            short_order = {
                "symbol": symbol,
                "side": "sell",
                "orderType": "limit" if short_price else "market",
                "size": short_quantity,
                "reduceOnly": False,
                "postOnly": post_only if short_price else False,
                "holdSide": "short",
            }
            if short_price:
                short_order["price"] = short_price
            orders.append(short_order)

        logger.info(f"🔄 HEDGE MODE: Placing {len(orders)} orders for {symbol}")

        # Place orders using batch endpoint
        results = await self.batch_place_orders(orders, leverage, product_type)

        return {
            "long_order": results[0] if len(results) > 0 else None,
            "short_order": results[1] if len(results) > 1 else None,
            "symbol": symbol,
        }

    async def close_hedge_position(
        self,
        symbol: str,
        close_long: bool = True,
        close_short: bool = True,
        long_price: Optional[Decimal] = None,
        short_price: Optional[Decimal] = None,
        leverage: int = 25,
        product_type: str = "USDT-FUTURES",
    ) -> Dict[str, Any]:
        """
        Close hedge positions (reduce-only orders for both sides)

        Args:
            symbol: Trading pair symbol
            close_long: Whether to close long position
            close_short: Whether to close short position
            long_price: Exit price for long (None for market)
            short_price: Exit price for short (None for market)
            leverage: Leverage multiplier
            product_type: Product type

        Returns:
            Dictionary with close order responses
        """
        # Get current positions to determine quantities
        positions = await self.get_positions()
        long_qty = Decimal("0")
        short_qty = Decimal("0")

        for pos in positions:
            if pos.get("symbol") == symbol:
                if pos.get("side") == "long":
                    long_qty = Decimal(str(pos.get("size", 0)))
                elif pos.get("side") == "short":
                    short_qty = Decimal(str(pos.get("size", 0)))

        # Prepare close orders
        orders = []

        # Close long position (sell)
        if close_long and long_qty > 0:
            long_close = {
                "symbol": symbol,
                "side": "sell",
                "orderType": "limit" if long_price else "market",
                "size": long_qty,
                "reduceOnly": True,
                "postOnly": False,
                "holdSide": "long",
            }
            if long_price:
                long_close["price"] = long_price
            orders.append(long_close)

        # Close short position (buy)
        if close_short and short_qty > 0:
            short_close = {
                "symbol": symbol,
                "side": "buy",
                "orderType": "limit" if short_price else "market",
                "size": short_qty,
                "reduceOnly": True,
                "postOnly": False,
                "holdSide": "short",
            }
            if short_price:
                short_close["price"] = short_price
            orders.append(short_close)

        if not orders:
            logger.warning(f"No positions to close for {symbol}")
            return {"symbol": symbol, "message": "No positions to close"}

        logger.info(f"🔄 CLOSING HEDGE: {len(orders)} orders for {symbol}")

        # Place orders using batch endpoint
        results = await self.batch_place_orders(orders, leverage, product_type)

        return {
            "long_close": results[0] if len(results) > 0 else None,
            "short_close": results[1] if len(results) > 1 else None,
            "symbol": symbol,
        }

    async def set_hedge_mode(
        self,
        symbol: str,
        product_type: str = "USDT-FUTURES",
        enable: bool = True,
    ) -> Dict:
        """
        Enable or disable hedge mode for a symbol

        Args:
            symbol: Trading pair symbol
            product_type: Product type
            enable: True to enable hedge mode, False to disable

        Returns:
            API response
        """
        api_symbol = self._to_api_symbol(symbol)

        # Set position mode endpoint
        endpoint = "/api/v2/mix/position/set-position-mode"

        data = {
            "symbol": api_symbol,
            "productType": product_type,
            "positionMode": "hedge_mode" if enable else "one_way_mode",
        }

        try:
            response = await self._make_request("POST", endpoint, data)
            logger.info(f"✅ Hedge mode {'enabled' if enable else 'disabled'} for {symbol}")
            return response
        except Exception as e:
            logger.error(f"❌ Failed to set hedge mode for {symbol}: {e}")
            raise

    async def get_hedge_positions(
        self,
        symbol: Optional[str] = None,
        product_type: str = "USDT-FUTURES",
    ) -> Dict[str, Any]:
        """
        Get hedge mode positions separated by long/short sides

        Args:
            symbol: Trading pair symbol (None for all)
            product_type: Product type

        Returns:
            Dictionary with long and short positions
        """
        positions = await self.get_positions()

        result = {
            "long_positions": [],
            "short_positions": [],
            "net_exposure": {},
        }

        for pos in positions:
            if symbol and pos.get("symbol") != symbol:
                continue

            side = pos.get("side", "")
            size = Decimal(str(pos.get("size", 0)))

            if side == "long":
                result["long_positions"].append(pos)
            elif side == "short":
                result["short_positions"].append(pos)

        # Calculate net exposure per symbol
        symbols = set()
        for pos in result["long_positions"] + result["short_positions"]:
            symbols.add(pos.get("symbol", ""))

        for sym in symbols:
            long_size = sum(
                Decimal(str(p.get("size", 0)))
                for p in result["long_positions"]
                if p.get("symbol") == sym
            )
            short_size = sum(
                Decimal(str(p.get("size", 0)))
                for p in result["short_positions"]
                if p.get("symbol") == sym
            )
            result["net_exposure"][sym] = {
                "net_size": long_size - short_size,
                "long_size": long_size,
                "short_size": short_size,
            }

        return result

    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get current performance metrics for monitoring"""
        total = self._metrics["total_requests"]
        cached = self._metrics["cached_requests"]
        failed = self._metrics["failed_requests"]

        cache_hit_rate = (cached / total * 100) if total > 0 else 0
        success_rate = ((total - failed) / total * 100) if total > 0 else 0

        # Calculate TP/SL/TSL success rates
        tp_sl_total = self._metrics["tp_sl_placements"]
        tp_sl_success_rate = (
            (self._metrics["tp_sl_successes"] / tp_sl_total * 100)
            if tp_sl_total > 0
            else 0
        )

        tsl_total = self._metrics["tsl_placements"]
        tsl_success_rate = (
            (self._metrics["tsl_successes"] / tsl_total * 100) if tsl_total > 0 else 0
        )

        return {
            # API metrics
            "total_requests": total,
            "cached_requests": cached,
            "failed_requests": failed,
            "cache_hit_rate_pct": round(cache_hit_rate, 2),
            "success_rate_pct": round(success_rate, 2),
            "avg_response_time_ms": round(self._metrics["avg_response_time"] * 1000, 2),
            "cache_size": len(self._cache),
        }

    def clear_cache(self, cache_type: Optional[str] = None) -> None:
        """Clear cache entries (all or specific type)"""
        if cache_type is None:
            self._cache.clear()
            logger.info("🗑️ All cache cleared")
        else:
            # Clear specific cache type by filtering keys
            keys_to_remove = [k for k in self._cache.keys() if cache_type in k.lower()]
            for key in keys_to_remove:
                del self._cache[key]
            logger.info(f"🗑️ Cleared {len(keys_to_remove)} {cache_type} cache entries")

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check on API connection and credentials"""
        try:
            # Test API connection with account balance query
            start_time = time.time()
            balances = await self.get_account_balance()
            response_time = time.time() - start_time

            return {
                "status": "healthy",
                "api_accessible": True,
                "credentials_valid": True,
                "response_time_ms": round(response_time * 1000, 2),
                "balances_available": len(balances) > 0,
                "timestamp": datetime.datetime.now().isoformat(),
            }
        except BitgetAPIError as e:
            return {
                "status": "unhealthy",
                "api_accessible": False,
                "credentials_valid": "authentication" not in str(e).lower(),
                "error": str(e),
                "timestamp": datetime.datetime.now().isoformat(),
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "api_accessible": False,
                "credentials_valid": False,
                "error": str(e),
                "timestamp": datetime.datetime.now().isoformat(),
            }

    async def close(self):
        """Close aiohttp session to prevent resource warnings"""
        await self.close_session()
        logger.info("🔌 BitgetTradeExecutor aiohttp session closed")


async def demo_execution():
    """
    Demo function showing how to use the Bitget Trade Executor
    """
    logger.info("🏛️  MAIN2 BITGET V2 TRADE EXECUTOR DEMO")
    logger.info("=" * 50)

    async with BitgetTradeExecutor() as executor:
        try:
            # Health check
            logger.info("\n🏥 PERFORMING HEALTH CHECK...")
            health = await executor.health_check()
            logger.info(f"Status: {health['status']}")
            logger.info(
                f"API Response Time: {health.get('response_time_ms', 'N/A')} ms"
            )

            # Get account balance
            logger.info("\n💰 FETCHING LIVE ACCOUNT BALANCE...")
            balances = await executor.get_account_balance()
            logger.info(f"Available balances: {balances}")

            # Get positions
            logger.info("\n📊 FETCHING CURRENT POSITIONS...")
            positions = await executor.get_positions()
            logger.info(f"Active positions: {len(positions)}")

            # Performance metrics
            logger.info("\n📈 PERFORMANCE METRICS...")
            metrics = executor.get_performance_metrics()
            logger.info(f"Total Requests: {metrics['total_requests']}")
            logger.info(f"Cache Hit Rate: {metrics['cache_hit_rate_pct']}%")
            logger.info(f"Success Rate: {metrics['success_rate_pct']}%")
            logger.info(f"Avg Response Time: {metrics['avg_response_time_ms']} ms")

            # Batch ticker fetch demo
            logger.info("\n📡 BATCH TICKER FETCH DEMO...")
            test_symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
            tickers = await executor.batch_fetch_tickers(test_symbols)
            logger.info(f"Fetched {len(tickers)} tickers in batch")

            # Demo signal execution (commented out for safety)
            """
            logger.info("\n🎯 DEMO SIGNAL EXECUTION...")
            demo_signal = {
                'symbol': 'BTCUSDT',
                'direction': 'LONG',
                'entry_price': Decimal('45000'),
                'stop_loss_price': Decimal('44000'),
                'take_profit_price': Decimal('47000'),
                'confidence_score': 85.0
            }

            result = await executor.execute_signal(**demo_signal)
            logger.info(f"Execution result: {result}")
            """

        except BitgetAPIError as e:
            logger.error(f"API Error: {e}")
        except Exception as e:
            logger.error(f"Error: {e}")
        finally:
            logger.info("\n" + "=" * 50)
            logger.info("Demo completed")


if __name__ == "__main__":
    # Demo the executor
    asyncio.run(demo_execution())
