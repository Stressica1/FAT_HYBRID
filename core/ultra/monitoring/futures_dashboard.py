#!/usr/bin/env python3
"""
FATDOG V2 MONITORING DASHBOARD
=============================
Real-time monitoring dashboard for futures trading system.
Features WebSocket data visualization, position tracking, risk metrics.
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
import aiohttp
from aiohttp import web, WSMsgType
import aiofiles
from pathlib import Path

# Import futures data structures
from ..data.futures_data_structures import (
    FuturesTickerData,
    FuturesPositionData,
    FuturesFundingRateData,
    FuturesOrderData,
)

logger = logging.getLogger(__name__)


@dataclass
class DashboardMetrics:
    """Dashboard metrics structure"""

    total_positions: int = 0
    active_orders: int = 0
    total_pnl: float = 0.0
    total_margin: float = 0.0
    open_interest: float = 0.0
    funding_rates: Dict[str, float] = None
    price_alerts: List[Dict] = None
    system_health: Dict[str, str] = None
    last_update: datetime = None

    def __post_init__(self):
        if self.funding_rates is None:
            self.funding_rates = {}
        if self.price_alerts is None:
            self.price_alerts = []
        if self.system_health is None:
            self.system_health = {
                "websocket": "connected",
                "api": "healthy",
                "risk_manager": "active",
                "trading": "enabled",
            }
        if self.last_update is None:
            self.last_update = datetime.utcnow()


class FuturesMonitoringDashboard:
    """Real-time futures monitoring dashboard"""

    def __init__(self, host: str = "localhost", port: int = 8080):
        self.host = host
        self.port = port
        self.app = web.Application()
        self.websockets: List[web.WebSocketResponse] = []

        # Data storage
        self.tickers: Dict[str, FuturesTickerData] = {}
        self.positions: Dict[str, FuturesPositionData] = {}
        self.orders: Dict[str, FuturesOrderData] = {}
        self.funding_rates: Dict[str, FuturesFundingRateData] = {}

        # Metrics
        self.metrics = DashboardMetrics()

        # Setup routes
        self._setup_routes()

        # Background tasks
        self._background_tasks: List[asyncio.Task] = []

    def _setup_routes(self):
        """Setup dashboard routes"""
        self.app.router.add_get("/", self._serve_dashboard)
        self.app.router.add_get("/api/metrics", self._get_metrics)
        self.app.router.add_get("/api/positions", self._get_positions)
        self.app.router.add_get("/api/tickers", self._get_tickers)
        self.app.router.add_get("/api/orders", self._get_orders)
        self.app.router.add_get("/api/funding-rates", self._get_funding_rates)
        self.app.router.add_get("/ws", self._websocket_handler)
        self.app.router.add_static(
            "/", path=str(Path(__file__).parent / "static"), name="static"
        )

    async def _serve_dashboard(self, request: web.Request) -> web.Response:
        """Serve main dashboard HTML"""
        html_content = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>FATDOG V2 Futures Dashboard</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        .metric-card { @apply bg-gray-800 rounded-lg p-6 shadow-lg; }
        .metric-value { @apply text-2xl font-bold text-white; }
        .metric-label { @apply text-sm text-gray-400; }
        .status-online { @apply text-green-400; }
        .status-offline { @apply text-red-400; }
        .alert-critical { @apply bg-red-900 border-red-600; }
        .alert-warning { @apply bg-yellow-900 border-yellow-600; }
    </style>
</head>
<body class="bg-gray-900 text-white">
    <div class="container mx-auto px-4 py-8">
        <!-- Header -->
        <header class="mb-8">
            <h1 class="text-4xl font-bold mb-2">FATDOG V2 Futures Dashboard</h1>
            <div class="flex items-center space-x-4">
                <span id="connection-status" class="status-online">● WebSocket Connected</span>
                <span id="last-update">Last Update: --</span>
            </div>
        </header>

        <!-- Metrics Grid -->
        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
            <div class="metric-card">
                <div class="metric-value" id="total-positions">0</div>
                <div class="metric-label">Active Positions</div>
            </div>
            <div class="metric-card">
                <div class="metric-value" id="total-pnl">$0.00</div>
                <div class="metric-label">Total P&L</div>
            </div>
            <div class="metric-card">
                <div class="metric-value" id="active-orders">0</div>
                <div class="metric-label">Active Orders</div>
            </div>
            <div class="metric-card">
                <div class="metric-value" id="total-margin">$0.00</div>
                <div class="metric-label">Total Margin</div>
            </div>
        </div>

        <!-- System Health -->
        <div class="grid grid-cols-1 md:grid-cols-2 gap-6 mb-8">
            <div class="metric-card">
                <h3 class="text-lg font-semibold mb-4">System Health</h3>
                <div class="space-y-2">
                    <div class="flex justify-between">
                        <span>WebSocket</span>
                        <span id="health-websocket" class="status-online">● Online</span>
                    </div>
                    <div class="flex justify-between">
                        <span>API</span>
                        <span id="health-api" class="status-online">● Healthy</span>
                    </div>
                    <div class="flex justify-between">
                        <span>Risk Manager</span>
                        <span id="health-risk" class="status-online">● Active</span>
                    </div>
                    <div class="flex justify-between">
                        <span>Trading</span>
                        <span id="health-trading" class="status-online">● Enabled</span>
                    </div>
                </div>
            </div>

            <div class="metric-card">
                <h3 class="text-lg font-semibold mb-4">Price Alerts</h3>
                <div id="price-alerts" class="space-y-2 max-h-32 overflow-y-auto">
                    <div class="text-gray-400">No active alerts</div>
                </div>
            </div>
        </div>

        <!-- Data Tables -->
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8">
            <!-- Positions Table -->
            <div class="metric-card">
                <h3 class="text-lg font-semibold mb-4">Active Positions</h3>
                <div class="overflow-x-auto">
                    <table class="w-full text-sm">
                        <thead>
                            <tr class="border-b border-gray-700">
                                <th class="text-left py-2">Symbol</th>
                                <th class="text-right py-2">Size</th>
                                <th class="text-right py-2">P&L</th>
                                <th class="text-right py-2">Margin</th>
                            </tr>
                        </thead>
                        <tbody id="positions-table">
                            <tr>
                                <td colspan="4" class="text-center py-4 text-gray-400">No positions</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- Orders Table -->
            <div class="metric-card">
                <h3 class="text-lg font-semibold mb-4">Recent Orders</h3>
                <div class="overflow-x-auto">
                    <table class="w-full text-sm">
                        <thead>
                            <tr class="border-b border-gray-700">
                                <th class="text-left py-2">Symbol</th>
                                <th class="text-left py-2">Type</th>
                                <th class="text-right py-2">Size</th>
                                <th class="text-left py-2">Status</th>
                            </tr>
                        </thead>
                        <tbody id="orders-table">
                            <tr>
                                <td colspan="4" class="text-center py-4 text-gray-400">No orders</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>
        </div>

        <!-- Funding Rates -->
        <div class="metric-card">
            <h3 class="text-lg font-semibold mb-4">Funding Rates</h3>
            <div class="overflow-x-auto">
                <table class="w-full text-sm">
                    <thead>
                        <tr class="border-b border-gray-700">
                            <th class="text-left py-2">Symbol</th>
                            <th class="text-right py-2">Rate</th>
                            <th class="text-right py-2">Next Funding</th>
                        </tr>
                    </thead>
                    <tbody id="funding-table">
                        <tr>
                            <td colspan="3" class="text-center py-4 text-gray-400">No funding data</td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </div>
    </div>

    <script>
        // WebSocket connection for real-time updates
        const ws = new WebSocket(`ws://${window.location.host}/ws`);

        ws.onmessage = function(event) {
            const data = JSON.parse(event.data);
            updateDashboard(data);
        };

        function updateDashboard(data) {
            // Update metrics
            document.getElementById('total-positions').textContent = data.total_positions || 0;
            document.getElementById('total-pnl').textContent = `$${(data.total_pnl || 0).toFixed(2)}`;
            document.getElementById('active-orders').textContent = data.active_orders || 0;
            document.getElementById('total-margin').textContent = `$${(data.total_margin || 0).toFixed(2)}`;

            // Update system health
            if (data.system_health) {
                document.getElementById('health-websocket').className = data.system_health.websocket === 'connected' ? 'status-online' : 'status-offline';
                document.getElementById('health-api').className = data.system_health.api === 'healthy' ? 'status-online' : 'status-offline';
                document.getElementById('health-risk').className = data.system_health.risk_manager === 'active' ? 'status-online' : 'status-offline';
                document.getElementById('health-trading').className = data.system_health.trading === 'enabled' ? 'status-online' : 'status-offline';
            }

            // Update last update time
            document.getElementById('last-update').textContent = `Last Update: ${new Date().toLocaleTimeString()}`;

            // Update tables if data provided
            if (data.positions) {
                updatePositionsTable(data.positions);
            }
            if (data.orders) {
                updateOrdersTable(data.orders);
            }
            if (data.funding_rates) {
                updateFundingTable(data.funding_rates);
            }
        }

        function updatePositionsTable(positions) {
            const tbody = document.getElementById('positions-table');
            if (positions.length === 0) {
                tbody.innerHTML = '<tr><td colspan="4" class="text-center py-4 text-gray-400">No positions</td></tr>';
                return;
            }

            tbody.innerHTML = positions.map(pos => `
                <tr class="border-b border-gray-800">
                    <td class="py-2">${pos.symbol}</td>
                    <td class="text-right py-2">${pos.size}</td>
                    <td class="text-right py-2 ${pos.unrealized_pnl >= 0 ? 'text-green-400' : 'text-red-400'}">
                        $${parseFloat(pos.unrealized_pnl).toFixed(2)}
                    </td>
                    <td class="text-right py-2">$${parseFloat(pos.margin).toFixed(2)}</td>
                </tr>
            `).join('');
        }

        function updateOrdersTable(orders) {
            const tbody = document.getElementById('orders-table');
            if (orders.length === 0) {
                tbody.innerHTML = '<tr><td colspan="4" class="text-center py-4 text-gray-400">No orders</td></tr>';
                return;
            }

            tbody.innerHTML = orders.slice(0, 10).map(order => `
                <tr class="border-b border-gray-800">
                    <td class="py-2">${order.symbol}</td>
                    <td class="py-2">${order.order_type}</td>
                    <td class="text-right py-2">${order.size}</td>
                    <td class="py-2">
                        <span class="px-2 py-1 rounded text-xs ${
                            order.status === 'filled' ? 'bg-green-900 text-green-300' :
                            order.status === 'open' ? 'bg-blue-900 text-blue-300' :
                            'bg-gray-700 text-gray-300'
                        }">${order.status}</span>
                    </td>
                </tr>
            `).join('');
        }

        function updateFundingTable(fundingRates) {
            const tbody = document.getElementById('funding-table');
            const rates = Object.entries(fundingRates).slice(0, 10);

            if (rates.length === 0) {
                tbody.innerHTML = '<tr><td colspan="3" class="text-center py-4 text-gray-400">No funding data</td></tr>';
                return;
            }

            tbody.innerHTML = rates.map(([symbol, rate]) => `
                <tr class="border-b border-gray-800">
                    <td class="py-2">${symbol}</td>
                    <td class="text-right py-2 ${(rate >= 0 ? 'text-green-400' : 'text-red-400')}">
                        ${(rate * 100).toFixed(4)}%
                    </td>
                    <td class="text-right py-2">8h</td>
                </tr>
            `).join('');
        }

        // Initial data load
        fetch('/api/metrics').then(r => r.json()).then(updateDashboard);
    </script>
</body>
</html>
        """
        return web.Response(text=html_content, content_type="text/html")

    async def _get_metrics(self, request: web.Request) -> web.Response:
        """Get dashboard metrics"""
        self._update_metrics()
        return web.json_response(asdict(self.metrics))

    async def _get_positions(self, request: web.Request) -> web.Response:
        """Get positions data"""
        positions_data = [asdict(pos) for pos in self.positions.values()]
        return web.json_response(positions_data)

    async def _get_tickers(self, request: web.Request) -> web.Response:
        """Get tickers data"""
        tickers_data = {
            symbol: asdict(ticker) for symbol, ticker in self.tickers.items()
        }
        return web.json_response(tickers_data)

    async def _get_orders(self, request: web.Request) -> web.Response:
        """Get orders data"""
        orders_data = [asdict(order) for order in self.orders.values()]
        return web.json_response(orders_data)

    async def _get_funding_rates(self, request: web.Request) -> web.Response:
        """Get funding rates data"""
        funding_data = {
            symbol: asdict(rate) for symbol, rate in self.funding_rates.items()
        }
        return web.json_response(funding_data)

    async def _websocket_handler(self, request: web.Request) -> web.WebSocketResponse:
        """Handle WebSocket connections for real-time updates"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)

        self.websockets.append(ws)

        try:
            # Send initial data
            await ws.send_str(json.dumps(asdict(self.metrics)))

            # Keep connection alive
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    # Handle client messages if needed
                    pass
                elif msg.type == WSMsgType.ERROR:
                    logger.error(f"WebSocket error: {ws.exception()}")

        except Exception as e:
            logger.error(f"WebSocket handler error: {e}")
        finally:
            if ws in self.websockets:
                self.websockets.remove(ws)

        return ws

    def _update_metrics(self):
        """Update dashboard metrics"""
        self.metrics.total_positions = len(self.positions)
        self.metrics.active_orders = len(self.orders)
        self.metrics.total_pnl = sum(
            float(pos.unrealized_pnl) for pos in self.positions.values()
        )
        self.metrics.total_margin = sum(
            float(pos.margin) for pos in self.positions.values()
        )
        self.metrics.funding_rates = {
            symbol: float(rate.funding_rate)
            for symbol, rate in self.funding_rates.items()
        }
        self.metrics.last_update = datetime.utcnow()

        # Check for alerts
        self._check_alerts()

    def _check_alerts(self):
        """Check for price and risk alerts"""
        alerts = []

        # Check for significant P&L changes
        for symbol, position in self.positions.items():
            pnl = float(position.unrealized_pnl)
            if abs(pnl) > 100:  # Alert on large P&L
                alerts.append(
                    {
                        "type": "pnl",
                        "symbol": symbol,
                        "value": pnl,
                        "severity": "critical" if abs(pnl) > 500 else "warning",
                    }
                )

        # Check for high funding rates
        for symbol, rate in self.funding_rates.items():
            funding_rate = float(rate.funding_rate)
            if abs(funding_rate) > 0.01:  # Alert on high funding rates
                alerts.append(
                    {
                        "type": "funding",
                        "symbol": symbol,
                        "value": funding_rate,
                        "severity": "warning",
                    }
                )

        self.metrics.price_alerts = alerts

    async def update_ticker(self, ticker: FuturesTickerData):
        """Update ticker data"""
        self.tickers[ticker.symbol] = ticker
        await self._broadcast_update()

    async def update_position(self, position: FuturesPositionData):
        """Update position data"""
        if position.size != 0:  # Only keep non-zero positions
            self.positions[position.symbol] = position
        elif position.symbol in self.positions:
            del self.positions[position.symbol]
        await self._broadcast_update()

    async def update_order(self, order: FuturesOrderData):
        """Update order data"""
        if order.status in ["open", "partially_filled"]:
            self.orders[order.order_id] = order
        elif order.order_id in self.orders:
            del self.orders[order.order_id]
        await self._broadcast_update()

    async def update_funding_rate(self, funding_rate: FuturesFundingRateData):
        """Update funding rate data"""
        self.funding_rates[funding_rate.symbol] = funding_rate
        await self._broadcast_update()

    async def _broadcast_update(self):
        """Broadcast updates to all connected WebSocket clients"""
        if not self.websockets:
            return

        self._update_metrics()
        message = json.dumps(asdict(self.metrics))

        # Send to all connected clients
        disconnected = []
        for ws in self.websockets:
            try:
                await ws.send_str(message)
            except Exception as e:
                logger.error(f"Failed to send update to client: {e}")
                disconnected.append(ws)

        # Remove disconnected clients
        for ws in disconnected:
            if ws in self.websockets:
                self.websockets.remove(ws)

    async def start(self):
        """Start the dashboard server"""
        runner = web.AppRunner(self.app)
        await runner.setup()
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()

        logger.info(f"FATDOG Dashboard started at http://{self.host}:{self.port}")

        # Start background tasks
        self._background_tasks.append(asyncio.create_task(self._cleanup_task()))

    async def stop(self):
        """Stop the dashboard server"""
        # Cancel background tasks
        for task in self._background_tasks:
            task.cancel()

        # Close WebSocket connections
        for ws in self.websockets[:]:
            await ws.close()

        logger.info("FATDOG Dashboard stopped")

    async def _cleanup_task(self):
        """Background cleanup task"""
        while True:
            try:
                await asyncio.sleep(60)  # Run every minute

                # Clean up old data
                cutoff_time = datetime.utcnow() - timedelta(hours=1)

                # Clean up old orders
                old_orders = [
                    order_id
                    for order_id, order in self.orders.items()
                    if order.updated_time < cutoff_time
                    and order.status not in ["open", "partially_filled"]
                ]
                for order_id in old_orders:
                    del self.orders[order_id]

                # Clean up old tickers
                old_tickers = [
                    symbol
                    for symbol, ticker in self.tickers.items()
                    if ticker.timestamp < cutoff_time
                ]
                for symbol in old_tickers:
                    del self.tickers[symbol]

                if old_orders or old_tickers:
                    logger.debug(
                        f"Cleaned up {len(old_orders)} old orders, {len(old_tickers)} old tickers"
                    )
                    await self._broadcast_update()

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Cleanup task error: {e}")


# Global dashboard instance
_dashboard: Optional[FuturesMonitoringDashboard] = None


async def get_dashboard() -> FuturesMonitoringDashboard:
    """Get or create dashboard instance"""
    global _dashboard
    if _dashboard is None:
        _dashboard = FuturesMonitoringDashboard()
        await _dashboard.start()
    return _dashboard


async def update_dashboard_data(data_type: str, data: Any):
    """Update dashboard with new data"""
    dashboard = await get_dashboard()

    if data_type == "ticker" and isinstance(data, FuturesTickerData):
        await dashboard.update_ticker(data)
    elif data_type == "position" and isinstance(data, FuturesPositionData):
        await dashboard.update_position(data)
    elif data_type == "order" and isinstance(data, FuturesOrderData):
        await dashboard.update_order(data)
    elif data_type == "funding_rate" and isinstance(data, FuturesFundingRateData):
        await dashboard.update_funding_rate(data)


# Export main classes
__all__ = [
    "FuturesMonitoringDashboard",
    "DashboardMetrics",
    "get_dashboard",
    "update_dashboard_data",
]
