#!/usr/bin/env python3
"""
Bitget Native WebSocket Manager - Ultra High Impact Upgrade #1-5
================================================================

Native Bitget WebSocket integration WITHOUT CCXT for:
1. Real-time position tracking via WebSocket
2. Real-time P&L streaming
3. Account balance streaming
4. Efficient symbol scanning with WebSocket batching

Author: FATDOG Trading System
Version: 1.0.0
"""

import asyncio
import json
import time
import hmac
import base64
import hashlib
from typing import Dict, List, Optional, Any, Callable, Set
from decimal import Decimal
from dataclasses import dataclass, field
from collections import deque
import logging

# Import TPS tracker
from ..utils.tps_tracker import get_tps_tracker

logger = logging.getLogger("BitgetWebSocketManager")

# Try to import websockets
try:
    import websockets

    WEBSOCKETS_AVAILABLE = True
except ImportError:
    WEBSOCKETS_AVAILABLE = False
    logger.warning("websockets package not installed - WebSocket features disabled")


@dataclass
class Position:
    """Real-time position data"""

    symbol: str
    side: str  # 'long' or 'short'
    size: float
    entry_price: float
    mark_price: float
    unrealized_pnl: float
    realized_pnl: float
    leverage: int
    margin_mode: str  # 'cross' or 'isolated'
    timestamp: float = field(default_factory=time.time)

    @property
    def total_pnl(self) -> float:
        return self.unrealized_pnl + self.realized_pnl

    @property
    def pnl_percent(self) -> float:
        if self.entry_price == 0:
            return 0.0
        notional = self.size * self.entry_price
        return (self.unrealized_pnl / notional) * 100 if notional > 0 else 0.0


@dataclass
class AccountBalance:
    """Real-time account balance"""

    coin: str
    available: float
    frozen: float
    equity: float
    unrealized_pnl: float
    timestamp: float = field(default_factory=time.time)

    @property
    def total(self) -> float:
        return self.available + self.frozen


@dataclass
class PnLSnapshot:
    """Point-in-time P&L snapshot"""

    timestamp: float
    total_unrealized_pnl: float
    total_realized_pnl: float
    total_equity: float
    positions_count: int


class BitgetWebSocketManager:
    """
    Native Bitget WebSocket Manager - No CCXT dependency

    Upgrades Implemented:
    - #1: Native Bitget WebSocket without CCXT
    - #2: Real-time position tracking
    - #3: Real-time P&L streaming
    - #4: Account balance streaming
    - #5: Efficient symbol scanning with batching
    """

    # Bitget WebSocket endpoints
    PUBLIC_WS_URL = "wss://ws.bitget.com/v2/ws/public"
    PRIVATE_WS_URL = "wss://ws.bitget.com/v2/ws/private"

    def __init__(
        self,
        api_key: str = "",
        api_secret: str = "",
        passphrase: str = "",
        product_type: str = "USDT-FUTURES",
    ):
        self.api_key = api_key
        self.api_secret = api_secret
        self.passphrase = passphrase
        self.product_type = product_type

        # Connection state
        self.public_ws = None
        self.private_ws = None
        self.connected_public = False
        self.connected_private = False

        # Real-time data storage
        self.positions: Dict[str, Position] = {}
        self.balances: Dict[str, AccountBalance] = {}
        self.tickers: Dict[str, Dict] = {}
        self.orderbooks: Dict[str, Dict] = {}

        # P&L tracking
        self.pnl_history: deque = deque(maxlen=1000)
        self.last_pnl_snapshot: Optional[PnLSnapshot] = None
        self.session_start_equity: float = 0.0
        self.session_start_time: float = time.time()

        # Symbol batching for efficient scanning
        self.subscribed_symbols: Set[str] = set()
        self.pending_subscriptions: List[str] = []
        self.batch_size = 50  # Subscribe 50 symbols at a time

        # Callbacks
        self.on_position_update: Optional[Callable] = None
        self.on_balance_update: Optional[Callable] = None
        self.on_pnl_update: Optional[Callable] = None
        self.on_ticker_update: Optional[Callable] = None
        self.on_orderbook_update: Optional[Callable] = None

        # TPS Tracker
        self.tps_tracker = get_tps_tracker()

        # Connection management
        self.reconnect_attempts = 0
        self.max_reconnect_attempts = 10
        self.heartbeat_interval = 30

        # Background tasks
        self._tasks: List[asyncio.Task] = []

        # Supported quote currencies for symbol conversion
        self._quote_currencies = ["USDT", "USDC", "USD", "BTC", "ETH"]

    def _convert_bitget_to_standard_symbol(self, inst_id: str) -> str:
        """
        Convert Bitget instrument ID to standard CCXT-like format.

        Examples:
        - BTCUSDT -> BTC/USDT:USDT
        - ETHUSDC -> ETH/USDC:USDC
        - BTCUSD -> BTC/USD:USD

        Args:
            inst_id: Bitget instrument ID (e.g., BTCUSDT)

        Returns:
            Standard format symbol (e.g., BTC/USDT:USDT)
        """
        if not inst_id:
            return inst_id

        # Try to find the quote currency
        for quote in self._quote_currencies:
            if inst_id.endswith(quote):
                base = inst_id[: -len(quote)]
                return f"{base}/{quote}:{quote}"

        # Fallback: return as-is if no known quote currency found
        return inst_id

    def _convert_standard_to_bitget_symbol(self, symbol: str) -> str:
        """
        Convert standard CCXT-like format to Bitget instrument ID.

        Examples:
        - BTC/USDT:USDT -> BTCUSDT
        - ETH/USDC:USDC -> ETHUSDC

        Args:
            symbol: Standard format symbol (e.g., BTC/USDT:USDT)

        Returns:
            Bitget instrument ID (e.g., BTCUSDT)
        """
        if not symbol:
            return symbol

        # Remove perpetual marker and separators
        # BTC/USDT:USDT -> BTCUSDT
        result = (
            symbol.replace("/", "")
            .replace(":USDT", "")
            .replace(":USDC", "")
            .replace(":USD", "")
        )
        return result

    def _generate_signature(self, method: str, endpoint: str, body: str = "") -> tuple:
        """Generate working HMAC signature for Bitget API"""
        import time
        import hmac
        import base64
        import hashlib

        timestamp = str(int(time.time() * 1000))
        message = timestamp + method.upper() + endpoint + body

        mac = hmac.new(
            bytes(self.secret_key, encoding='utf-8'),
            bytes(message, encoding='utf-8'),
            digestmod=hashlib.sha256
        )

        signature = base64.b64encode(mac.digest()).decode('utf-8')
        return timestamp, signature

    async def connect_public(self) -> bool:
        """Connect to public WebSocket"""
        if not WEBSOCKETS_AVAILABLE:
            logger.error("websockets package not available")
            return False

        try:
            self.public_ws = await asyncio.wait_for(
                websockets.connect(
                    self.PUBLIC_WS_URL,
                    ping_interval=20,
                    ping_timeout=10,
                    close_timeout=10,
                ),
                timeout=15.0,
            )
            self.connected_public = True
            logger.info("✅ Connected to Bitget public WebSocket")

            # Start listening task
            task = asyncio.create_task(self._listen_public())
            self._tasks.append(task)

            return True

        except Exception as e:
            logger.error(f"❌ Public WebSocket connection failed: {e}")
            return False

    async def connect_private(self) -> bool:
        """Connect to private WebSocket with authentication"""
        if not WEBSOCKETS_AVAILABLE:
            logger.error("websockets package not available")
            return False

        if not self.api_key or not self.api_secret:
            logger.warning("⚠️ API credentials not provided, private WebSocket disabled")
            return False

        try:
            self.private_ws = await asyncio.wait_for(
                websockets.connect(
                    self.PRIVATE_WS_URL,
                    ping_interval=20,
                    ping_timeout=10,
                    close_timeout=10,
                ),
                timeout=15.0,
            )

            # Authenticate
            timestamp = str(int(time.time()))
            signature = self._generate_signature(timestamp)

            auth_message = {
                "op": "login",
                "args": [
                    {
                        "apiKey": self.api_key,
                        "passphrase": self.passphrase,
                        "timestamp": timestamp,
                        "sign": signature,
                    }
                ],
            }

            await self.private_ws.send(json.dumps(auth_message))

            # Wait for auth response
            response = await asyncio.wait_for(self.private_ws.recv(), timeout=10.0)

            auth_result = json.loads(response)
            if auth_result.get("event") == "login" and auth_result.get("code") == "0":
                self.connected_private = True
                logger.info("✅ Authenticated to Bitget private WebSocket")

                # Start listening task
                task = asyncio.create_task(self._listen_private())
                self._tasks.append(task)

                # Subscribe to account updates
                await self._subscribe_private_channels()

                return True
            else:
                logger.error(f"❌ Authentication failed: {auth_result}")
                return False

        except Exception as e:
            logger.error(f"❌ Private WebSocket connection failed: {e}")
            return False

    async def _subscribe_private_channels(self):
        """Subscribe to private channels for positions and balance"""
        if not self.connected_private:
            return

        # Subscribe to positions
        positions_sub = {
            "op": "subscribe",
            "args": [{"instType": self.product_type, "channel": "positions"}],
        }

        # Subscribe to account
        account_sub = {
            "op": "subscribe",
            "args": [{"instType": self.product_type, "channel": "account"}],
        }

        # Subscribe to orders
        orders_sub = {
            "op": "subscribe",
            "args": [{"instType": self.product_type, "channel": "orders"}],
        }

        await self.private_ws.send(json.dumps(positions_sub))
        await self.private_ws.send(json.dumps(account_sub))
        await self.private_ws.send(json.dumps(orders_sub))

        logger.info("📡 Subscribed to private channels: positions, account, orders")

    async def subscribe_symbols(self, symbols: List[str], channels: List[str] = None):
        """
        UPGRADE #5: Efficient symbol scanning with WebSocket batching

        Subscribe to multiple symbols efficiently using batching
        """
        if not self.connected_public:
            await self.connect_public()

        if not self.connected_public:
            logger.error("Cannot subscribe - public WebSocket not connected")
            return

        channels = channels or ["ticker", "books5", "trades"]

        # Convert symbols to Bitget format
        bitget_symbols = []
        for symbol in symbols:
            # Convert from CCXT format (BTC/USDT:USDT) to Bitget format (BTCUSDT)
            bitget_symbol = symbol.replace("/", "").replace(":USDT", "")
            bitget_symbols.append(bitget_symbol)

        # Batch subscriptions
        for i in range(0, len(bitget_symbols), self.batch_size):
            batch = bitget_symbols[i : i + self.batch_size]

            for channel in channels:
                args = []
                for sym in batch:
                    args.append(
                        {
                            "instType": self.product_type,
                            "channel": channel,
                            "instId": sym,
                        }
                    )

                sub_message = {"op": "subscribe", "args": args}

                await self.public_ws.send(json.dumps(sub_message))

            self.subscribed_symbols.update(batch)

            # Small delay between batches
            if i + self.batch_size < len(bitget_symbols):
                await asyncio.sleep(0.1)

        logger.info(
            f"📡 Subscribed to {len(symbols)} symbols ({len(channels)} channels)"
        )

    async def _listen_public(self):
        """Listen to public WebSocket messages"""
        while self.connected_public and self.public_ws:
            try:
                message = await self.public_ws.recv()
                data = json.loads(message)
                await self._handle_public_message(data)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Public WebSocket error: {e}")
                self.connected_public = False
                break

    async def _listen_private(self):
        """Listen to private WebSocket messages"""
        while self.connected_private and self.private_ws:
            try:
                message = await self.private_ws.recv()
                data = json.loads(message)
                await self._handle_private_message(data)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Private WebSocket error: {e}")
                self.connected_private = False
                break

    async def _handle_public_message(self, data: Dict):
        """Handle public WebSocket messages"""
        if "event" in data:
            # Subscription confirmation
            if data["event"] == "subscribe":
                logger.debug(f"Subscription confirmed: {data.get('arg', {})}")
            return

        if "arg" not in data or "data" not in data:
            return

        channel = data["arg"].get("channel")
        inst_id = data["arg"].get("instId", "")

        # Convert back to standard format with robust parsing
        symbol = self._convert_bitget_to_standard_symbol(inst_id)

        if channel == "ticker":
            await self._handle_ticker_update(symbol, data["data"])
        elif channel in ["books", "books5", "books15"]:
            await self._handle_orderbook_update(symbol, data["data"])
        elif channel == "trades":
            await self._handle_trade_update(symbol, data["data"])

    async def _handle_private_message(self, data: Dict):
        """
        UPGRADES #2, #3, #4: Handle private WebSocket messages
        - Position tracking
        - P&L streaming
        - Balance streaming
        """
        if "event" in data:
            if data["event"] == "subscribe":
                logger.debug(f"Private subscription confirmed: {data.get('arg', {})}")
            return

        if "arg" not in data or "data" not in data:
            return

        channel = data["arg"].get("channel")

        if channel == "positions":
            await self._handle_position_update(data["data"])
        elif channel == "account":
            await self._handle_balance_update(data["data"])
        elif channel == "orders":
            await self._handle_order_update(data["data"])

    async def _handle_ticker_update(self, symbol: str, data: List[Dict]):
        """Handle ticker updates"""
        if not data:
            return

        ticker_data = data[0]
        self.tickers[symbol] = {
            "symbol": symbol,
            "last": float(ticker_data.get("lastPr", 0)),
            "bid": float(ticker_data.get("bidPr", 0)),
            "ask": float(ticker_data.get("askPr", 0)),
            "high24h": float(ticker_data.get("high24h", 0)),
            "low24h": float(ticker_data.get("low24h", 0)),
            "volume24h": float(ticker_data.get("baseVolume", 0)),
            "change24h": float(ticker_data.get("change24h", 0)),
            "timestamp": time.time(),
        }

        if self.on_ticker_update:
            await self.on_ticker_update(symbol, self.tickers[symbol])

    async def _handle_orderbook_update(self, symbol: str, data: List[Dict]):
        """Handle orderbook updates"""
        if not data:
            return

        ob_data = data[0]
        self.orderbooks[symbol] = {
            "symbol": symbol,
            "bids": [[float(b[0]), float(b[1])] for b in ob_data.get("bids", [])],
            "asks": [[float(a[0]), float(a[1])] for a in ob_data.get("asks", [])],
            "timestamp": time.time(),
        }

        if self.on_orderbook_update:
            await self.on_orderbook_update(symbol, self.orderbooks[symbol])

    async def _handle_trade_update(self, symbol: str, data: List[Dict]):
        """Handle trade updates and track TPS"""
        if not data:
            return

        # Add each trade tick to the TPS tracker
        for trade_data in data:
            # Get trade timestamp or use current time
            trade_timestamp = (
                float(trade_data.get("timestamp", time.time() * 1000)) / 1000
            )
            self.tps_tracker.add_trade_tick(symbol, trade_timestamp)

        # Optional: Store latest trade data
        if data:
            latest_trade = data[0]
            if "trades" not in self.__dict__:
                self.trades = {}
            self.trades[symbol] = {
                "symbol": symbol,
                "price": float(latest_trade.get("price", 0)),
                "size": float(latest_trade.get("size", 0)),
                "side": latest_trade.get("side", ""),
                "timestamp": time.time(),
            }

    async def _handle_position_update(self, data: List[Dict]):
        """
        UPGRADE #2: Real-time position tracking
        """
        for pos_data in data:
            inst_id = pos_data.get("instId", "")
            symbol = self._convert_bitget_to_standard_symbol(inst_id)

            hold_side = pos_data.get("holdSide", "")
            size = float(pos_data.get("total", 0))

            if size == 0:
                # Position closed
                if symbol in self.positions:
                    del self.positions[symbol]
                continue

            position = Position(
                symbol=symbol,
                side=hold_side,
                size=size,
                entry_price=float(pos_data.get("averageOpenPrice", 0)),
                mark_price=float(pos_data.get("markPrice", 0)),
                unrealized_pnl=float(pos_data.get("unrealizedPL", 0)),
                realized_pnl=float(pos_data.get("achievedProfits", 0)),
                leverage=int(pos_data.get("leverage", 1)),
                margin_mode=pos_data.get("marginMode", "cross"),
            )

            self.positions[symbol] = position

        # Update P&L snapshot
        await self._update_pnl_snapshot()

        if self.on_position_update:
            await self.on_position_update(self.positions)

    async def _handle_balance_update(self, data: List[Dict]):
        """
        UPGRADE #4: Account balance streaming
        """
        for bal_data in data:
            coin = bal_data.get("marginCoin", "USDT")

            balance = AccountBalance(
                coin=coin,
                available=float(bal_data.get("available", 0)),
                frozen=float(bal_data.get("frozen", 0)),
                equity=float(bal_data.get("equity", 0)),
                unrealized_pnl=float(bal_data.get("unrealizedPL", 0)),
            )

            self.balances[coin] = balance

            # Set session start equity on first update
            if self.session_start_equity == 0:
                self.session_start_equity = balance.equity

        # Update P&L snapshot
        await self._update_pnl_snapshot()

        if self.on_balance_update:
            await self.on_balance_update(self.balances)

    async def _handle_order_update(self, data: List[Dict]):
        """Handle order updates (for future use)"""
        pass  # Can be extended for order tracking

    async def _update_pnl_snapshot(self):
        """
        UPGRADE #3: Real-time P&L streaming
        """
        total_unrealized = sum(p.unrealized_pnl for p in self.positions.values())
        total_realized = sum(p.realized_pnl for p in self.positions.values())

        # Get equity from balance
        usdt_balance = self.balances.get("USDT")
        total_equity = usdt_balance.equity if usdt_balance else 0.0

        snapshot = PnLSnapshot(
            timestamp=time.time(),
            total_unrealized_pnl=total_unrealized,
            total_realized_pnl=total_realized,
            total_equity=total_equity,
            positions_count=len(self.positions),
        )

        self.last_pnl_snapshot = snapshot
        self.pnl_history.append(snapshot)

        if self.on_pnl_update:
            await self.on_pnl_update(snapshot)

    # =========================================================================
    # PUBLIC API: Getters for Dashboard
    # =========================================================================

    def get_total_pnl(self) -> Dict[str, float]:
        """Get total P&L for dashboard display"""
        if not self.last_pnl_snapshot:
            return {
                "unrealized_pnl": 0.0,
                "realized_pnl": 0.0,
                "total_pnl": 0.0,
                "session_pnl": 0.0,
                "session_pnl_percent": 0.0,
            }

        session_pnl = self.last_pnl_snapshot.total_equity - self.session_start_equity
        session_pnl_percent = (
            (session_pnl / self.session_start_equity * 100)
            if self.session_start_equity > 0
            else 0.0
        )

        return {
            "unrealized_pnl": self.last_pnl_snapshot.total_unrealized_pnl,
            "realized_pnl": self.last_pnl_snapshot.total_realized_pnl,
            "total_pnl": self.last_pnl_snapshot.total_unrealized_pnl
            + self.last_pnl_snapshot.total_realized_pnl,
            "session_pnl": session_pnl,
            "session_pnl_percent": session_pnl_percent,
        }

    def get_positions_for_display(self) -> List[Dict]:
        """Get positions formatted for dashboard display"""
        positions_list = []

        for symbol, pos in self.positions.items():
            positions_list.append(
                {
                    "symbol": symbol.replace("/USDT:USDT", ""),
                    "side": pos.side.upper(),
                    "size": pos.size,
                    "entry_price": pos.entry_price,
                    "current_price": pos.mark_price,
                    "unrealized_pnl": pos.unrealized_pnl,
                    "pnl_percent": pos.pnl_percent,
                    "leverage": pos.leverage,
                }
            )

        return sorted(
            positions_list, key=lambda x: abs(x["unrealized_pnl"]), reverse=True
        )

    def get_balance_for_display(self) -> Dict[str, float]:
        """Get balance formatted for dashboard display"""
        usdt_balance = self.balances.get("USDT")

        if not usdt_balance:
            return {"available": 0.0, "frozen": 0.0, "equity": 0.0, "total": 0.0}

        return {
            "available": usdt_balance.available,
            "frozen": usdt_balance.frozen,
            "equity": usdt_balance.equity,
            "total": usdt_balance.total,
        }

    def get_hourly_projection(self) -> Dict[str, float]:
        """Calculate hourly profit projection based on current performance"""
        if len(self.pnl_history) < 2:
            return {"hourly_projection": 0.0, "daily_projection": 0.0}

        # Get PnL change over time
        oldest = self.pnl_history[0]
        newest = self.pnl_history[-1]

        time_diff = newest.timestamp - oldest.timestamp
        if time_diff < 60:  # Need at least 1 minute of data
            return {"hourly_projection": 0.0, "daily_projection": 0.0}

        pnl_change = (newest.total_unrealized_pnl + newest.total_realized_pnl) - (
            oldest.total_unrealized_pnl + oldest.total_realized_pnl
        )

        # Project to hourly
        hourly_projection = (pnl_change / time_diff) * 3600
        daily_projection = hourly_projection * 24

        return {
            "hourly_projection": hourly_projection,
            "daily_projection": daily_projection,
        }

    def get_ticker(self, symbol: str) -> Optional[Dict]:
        """Get ticker data for a symbol"""
        return self.tickers.get(symbol)

    def get_orderbook(self, symbol: str) -> Optional[Dict]:
        """Get orderbook data for a symbol"""
        return self.orderbooks.get(symbol)

    async def disconnect(self):
        """Disconnect all WebSocket connections"""
        self.connected_public = False
        self.connected_private = False

        # Cancel all tasks
        for task in self._tasks:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        # Close connections
        if self.public_ws:
            await self.public_ws.close()
            self.public_ws = None

        if self.private_ws:
            await self.private_ws.close()
            self.private_ws = None

        logger.info("🔌 Disconnected from Bitget WebSockets")


# Factory function
def create_bitget_ws_manager(
    api_key: str = "",
    api_secret: str = "",
    passphrase: str = "",
    product_type: str = "USDT-FUTURES",
) -> BitgetWebSocketManager:
    """Create a configured Bitget WebSocket manager"""
    return BitgetWebSocketManager(
        api_key=api_key,
        api_secret=api_secret,
        passphrase=passphrase,
        product_type=product_type,
    )
