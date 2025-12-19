"""
Real-time Trading Dashboard for FATDOG Trading System
Provides live monitoring of positions, P&L, risk metrics, and trading activity
"""

import asyncio
import json
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Any, Optional
import logging
from dataclasses import dataclass, asdict
import aiohttp
from aiohttp import web
import aiofiles

from ..worker.bitget_trade_executor import BitgetTradeExecutor
from ..risk.portfolio_risk_manager import PortfolioRiskManager, PositionData, RiskMetrics

logger = logging.getLogger(__name__)

@dataclass
class DashboardData:
    """Dashboard data structure"""
    timestamp: str
    account_info: Dict[str, Any]
    positions: List[Dict[str, Any]]
    open_orders: List[Dict[str, Any]]
    recent_trades: List[Dict[str, Any]]
    risk_metrics: Dict[str, Any]
    performance_stats: Dict[str, Any]
    system_status: Dict[str, Any]

class RealtimeDashboard:
    """
    Real-time web dashboard for FATDOG trading system
    """

    def __init__(
        self,
        trade_executor: BitgetTradeExecutor,
        risk_manager: PortfolioRiskManager,
        host: str = "localhost",
        port: int = 8080,
        update_interval: int = 5
    ):
        self.trade_executor = trade_executor
        self.risk_manager = risk_manager
        self.host = host
        self.port = port
        self.update_interval = update_interval

        self.app = web.Application()
        self.setup_routes()

        self.dashboard_data: Optional[DashboardData] = None
        self.is_running = False
        self.last_update = None

        # Performance tracking
        self.trade_history = []
        self.pnl_history = []
        self.equity_curve = []

    def setup_routes(self):
        """Setup web routes"""
        self.app.router.add_get('/', self.index_handler)
        self.app.router.add_get('/api/dashboard', self.dashboard_api)
        self.app.router.add_get('/api/positions', self.positions_api)
        self.app.router.add_get('/api/risk', self.risk_api)
        self.app.router.add_get('/api/trades', self.trades_api)
        self.app.router.add_get('/ws', self.websocket_handler)

        # Static files
        self.app.router.add_static('/', path='static', name='static')

    async def index_handler(self, request):
        """Serve main dashboard page"""
        html = self._get_dashboard_html()
        return web.Response(text=html, content_type='text/html')

    async def dashboard_api(self, request):
        """API endpoint for dashboard data"""
        if not self.dashboard_data:
            await self.update_dashboard_data()

        return web.json_response(asdict(self.dashboard_data))

    async def positions_api(self, request):
        """API endpoint for positions"""
        try:
            positions = await self.trade_executor.get_open_positions()
            return web.json_response({"positions": positions})
        except Exception as e:
            logger.error(f"Error fetching positions: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def risk_api(self, request):
        """API endpoint for risk metrics"""
        if self.dashboard_data and self.dashboard_data.risk_metrics:
            return web.json_response(self.dashboard_data.risk_metrics)
        return web.json_response({})

    async def trades_api(self, request):
        """API endpoint for recent trades"""
        limit = int(request.query.get('limit', 50))
        trades = self.trade_history[-limit:] if self.trade_history else []
        return web.json_response({"trades": trades})

    async def websocket_handler(self, request):
        """WebSocket handler for real-time updates"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)

        logger.info("Dashboard WebSocket client connected")

        try:
            while self.is_running:
                # Send updates every interval
                if self.dashboard_data:
                    await ws.send_str(json.dumps(asdict(self.dashboard_data)))
                await asyncio.sleep(self.update_interval)
        except Exception as e:
            logger.error(f"WebSocket error: {e}")
        finally:
            await ws.close()
            logger.info("Dashboard WebSocket client disconnected")

        return ws

    async def update_dashboard_data(self):
        """Update all dashboard data"""
        try:
            timestamp = datetime.utcnow().isoformat()

            # Get account info
            account_info = await self._get_account_info()

            # Get positions
            positions = await self.trade_executor.get_open_positions()

            # Get open orders
            open_orders = await self.trade_executor.get_open_orders()

            # Get recent trades
            recent_trades = self.trade_history[-20:] if self.trade_history else []

            # Calculate risk metrics
            risk_metrics = await self._calculate_risk_metrics(positions)

            # Get performance stats
            performance_stats = self._calculate_performance_stats()

            # System status
            system_status = await self._get_system_status()

            self.dashboard_data = DashboardData(
                timestamp=timestamp,
                account_info=account_info,
                positions=positions,
                open_orders=open_orders,
                recent_trades=recent_trades,
                risk_metrics=risk_metrics,
                performance_stats=performance_stats,
                system_status=system_status
            )

            self.last_update = datetime.utcnow()

        except Exception as e:
            logger.error(f"Error updating dashboard data: {e}")

    async def _get_account_info(self) -> Dict[str, Any]:
        """Get account information"""
        try:
            account = await self.trade_executor.get_account()
            return {
                "total_equity": float(account.get("totalEquity", 0)),
                "available_balance": float(account.get("available", 0)),
                "used_balance": float(account.get("used", 0)),
                "margin_ratio": float(account.get("marginRatio", 0)),
                "margin_mode": account.get("marginMode", "crossed"),
                "leverage": account.get("leverage", 1)
            }
        except Exception as e:
            logger.error(f"Error getting account info: {e}")
            return {}

    async def _calculate_risk_metrics(self, positions: List[Dict]) -> Dict[str, Any]:
        """Calculate risk metrics"""
        try:
            # Convert to PositionData objects
            position_data = []
            total_pnl = Decimal("0")

            for pos in positions:
                size = Decimal(str(pos.get("size", 0)))
                if size == 0:
                    continue

                position = PositionData(
                    symbol=pos.get("symbol", ""),
                    side=pos.get("side", ""),
                    size=size,
                    entry_price=Decimal(str(pos.get("avgPrice", 0))),
                    current_price=Decimal(str(pos.get("markPrice", 0))),
                    unrealized_pnl=Decimal(str(pos.get("unrealizedPnl", 0))),
                    leverage=int(pos.get("leverage", 1)),
                    margin_used=Decimal(str(pos.get("initialMargin", 0)))
                )
                position_data.append(position)
                total_pnl += position.unrealized_pnl

                # Update price history for risk calculations
                await self.risk_manager.update_price_history(
                    position.symbol,
                    position.current_price
                )

            # Calculate portfolio risk
            risk_metrics = await self.risk_manager.calculate_portfolio_risk(
                position_data,
                self.equity_curve
            )

            # Generate risk report
            risk_report = await self.risk_manager.get_risk_report(risk_metrics)

            return risk_report

        except Exception as e:
            logger.error(f"Error calculating risk metrics: {e}")
            return {}

    def _calculate_performance_stats(self) -> Dict[str, Any]:
        """Calculate performance statistics"""
        try:
            if not self.trade_history:
                return {}

            # Basic stats
            total_trades = len(self.trade_history)
            winning_trades = sum(1 for t in self.trade_history if t.get("pnl", 0) > 0)
            losing_trades = total_trades - winning_trades

            win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0

            # P&L stats
            total_pnl = sum(t.get("pnl", 0) for t in self.trade_history)
            avg_win = sum(t.get("pnl", 0) for t in self.trade_history if t.get("pnl", 0) > 0) / winning_trades if winning_trades > 0 else 0
            avg_loss = sum(t.get("pnl", 0) for t in self.trade_history if t.get("pnl", 0) < 0) / losing_trades if losing_trades > 0 else 0

            # Today's performance
            today = datetime.utcnow().date()
            today_trades = [t for t in self.trade_history if datetime.fromisoformat(t["timestamp"]).date() == today]
            today_pnl = sum(t.get("pnl", 0) for t in today_trades)

            return {
                "total_trades": total_trades,
                "winning_trades": winning_trades,
                "losing_trades": losing_trades,
                "win_rate": round(win_rate, 2),
                "total_pnl": round(total_pnl, 4),
                "avg_win": round(avg_win, 4),
                "avg_loss": round(avg_loss, 4),
                "profit_factor": abs(avg_win / avg_loss) if avg_loss != 0 else 0,
                "today_trades": len(today_trades),
                "today_pnl": round(today_pnl, 4)
            }

        except Exception as e:
            logger.error(f"Error calculating performance stats: {e}")
            return {}

    async def _get_system_status(self) -> Dict[str, Any]:
        """Get system status"""
        try:
            metrics = self.trade_executor.get_performance_metrics()

            return {
                "api_status": "connected" if metrics.get("success_rate_pct", 0) > 90 else "degraded",
                "last_update": self.last_update.isoformat() if self.last_update else None,
                "uptime": (datetime.utcnow() - self.last_update).total_seconds() if self.last_update else 0,
                "api_metrics": metrics,
                "websocket_connected": True,  # Would check actual WS status
                "memory_usage": "N/A",  # Would check actual memory
                "cpu_usage": "N/A"  # Would check actual CPU
            }

        except Exception as e:
            logger.error(f"Error getting system status: {e}")
            return {}

    def add_trade(self, trade_data: Dict[str, Any]):
        """Add a new trade to history"""
        trade_data["timestamp"] = datetime.utcnow().isoformat()
        self.trade_history.append(trade_data)

        # Keep only last 1000 trades
        if len(self.trade_history) > 1000:
            self.trade_history = self.trade_history[-1000:]

    def update_equity(self, equity: float):
        """Update equity curve"""
        self.equity_curve.append(equity)

        # Keep only last 1000 points
        if len(self.equity_curve) > 1000:
            self.equity_curve = self.equity_curve[-1000:]

    async def start(self):
        """Start the dashboard server"""
        if self.is_running:
            logger.warning("Dashboard is already running")
            return

        self.is_running = True

        # Start background update task
        asyncio.create_task(self._update_loop())

        # Start web server
        runner = web.AppRunner(self.app)
        await runner.setup()
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()

        logger.info(f"📊 Dashboard started at http://{self.host}:{self.port}")

    async def stop(self):
        """Stop the dashboard server"""
        self.is_running = False
        logger.info("Dashboard stopped")

    async def _update_loop(self):
        """Background update loop"""
        while self.is_running:
            await self.update_dashboard_data()
            await asyncio.sleep(self.update_interval)

    def _get_dashboard_html(self) -> str:
        """Generate dashboard HTML"""
        return """
<!DOCTYPE html>
<html>
<head>
    <title>FATDOG Trading Dashboard</title>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        .positive { color: #10b981; }
        .negative { color: #ef4444; }
        .card { @apply bg-gray-800 rounded-lg p-4 shadow-lg; }
    </style>
</head>
<body class="bg-gray-900 text-white">
    <div class="container mx-auto p-4">
        <header class="mb-6">
            <h1 class="text-3xl font-bold">FATDOG Trading Dashboard</h1>
            <p class="text-gray-400">Real-time monitoring and risk management</p>
        </header>

        <!-- Account Overview -->
        <div class="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
            <div class="card">
                <h3 class="text-sm text-gray-400 mb-1">Total Equity</h3>
                <p id="total-equity" class="text-2xl font-bold">$0.00</p>
            </div>
            <div class="card">
                <h3 class="text-sm text-gray-400 mb-1">Available Balance</h3>
                <p id="available-balance" class="text-2xl font-bold">$0.00</p>
            </div>
            <div class="card">
                <h3 class="text-sm text-gray-400 mb-1">Total P&L</h3>
                <p id="total-pnl" class="text-2xl font-bold">$0.00</p>
            </div>
            <div class="card">
                <h3 class="text-sm text-gray-400 mb-1">Margin Ratio</h3>
                <p id="margin-ratio" class="text-2xl font-bold">0%</p>
            </div>
        </div>

        <!-- Risk Metrics -->
        <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
            <div class="card">
                <h3 class="text-lg mb-2">Risk Metrics</h3>
                <div class="space-y-2">
                    <div class="flex justify-between">
                        <span class="text-gray-400">VaR 95% (1d)</span>
                        <span id="var-95">$0.00</span>
                    </div>
                    <div class="flex justify-between">
                        <span class="text-gray-400">Max Drawdown</span>
                        <span id="max-drawdown">0%</span>
                    </div>
                    <div class="flex justify-between">
                        <span class="text-gray-400">Sharpe Ratio</span>
                        <span id="sharpe-ratio">0.00</span>
                    </div>
                    <div class="flex justify-between">
                        <span class="text-gray-400">Risk Level</span>
                        <span id="risk-level" class="font-bold">-</span>
                    </div>
                </div>
            </div>

            <div class="card">
                <h3 class="text-lg mb-2">Performance</h3>
                <div class="space-y-2">
                    <div class="flex justify-between">
                        <span class="text-gray-400">Total Trades</span>
                        <span id="total-trades">0</span>
                    </div>
                    <div class="flex justify-between">
                        <span class="text-gray-400">Win Rate</span>
                        <span id="win-rate">0%</span>
                    </div>
                    <div class="flex justify-between">
                        <span class="text-gray-400">Today P&L</span>
                        <span id="today-pnl" class="font-bold">$0.00</span>
                    </div>
                    <div class="flex justify-between">
                        <span class="text-gray-400">Profit Factor</span>
                        <span id="profit-factor">0.00</span>
                    </div>
                </div>
            </div>

            <div class="card">
                <h3 class="text-lg mb-2">System Status</h3>
                <div class="space-y-2">
                    <div class="flex justify-between">
                        <span class="text-gray-400">API Status</span>
                        <span id="api-status" class="font-bold">-</span>
                    </div>
                    <div class="flex justify-between">
                        <span class="text-gray-400">Success Rate</span>
                        <span id="success-rate">0%</span>
                    </div>
                    <div class="flex justify-between">
                        <span class="text-gray-400">Last Update</span>
                        <span id="last-update">-</span>
                    </div>
                    <div class="flex justify-between">
                        <span class="text-gray-400">WebSocket</span>
                        <span id="ws-status" class="text-green-400">Connected</span>
                    </div>
                </div>
            </div>
        </div>

        <!-- Positions Table -->
        <div class="card mb-6">
            <h3 class="text-lg mb-4">Open Positions</h3>
            <div class="overflow-x-auto">
                <table class="w-full text-sm">
                    <thead>
                        <tr class="border-b border-gray-700">
                            <th class="text-left py-2">Symbol</th>
                            <th class="text-right py-2">Side</th>
                            <th class="text-right py-2">Size</th>
                            <th class="text-right py-2">Entry Price</th>
                            <th class="text-right py-2">Mark Price</th>
                            <th class="text-right py-2">P&L</th>
                            <th class="text-right py-2">Leverage</th>
                        </tr>
                    </thead>
                    <tbody id="positions-table">
                        <tr>
                            <td colspan="7" class="text-center py-4 text-gray-400">No positions</td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Recent Trades -->
        <div class="card">
            <h3 class="text-lg mb-4">Recent Trades</h3>
            <div class="overflow-x-auto">
                <table class="w-full text-sm">
                    <thead>
                        <tr class="border-b border-gray-700">
                            <th class="text-left py-2">Time</th>
                            <th class="text-left py-2">Symbol</th>
                            <th class="text-right py-2">Side</th>
                            <th class="text-right py-2">Quantity</th>
                            <th class="text-right py-2">Price</th>
                            <th class="text-right py-2">P&L</th>
                        </tr>
                    </thead>
                    <tbody id="trades-table">
                        <tr>
                            <td colspan="6" class="text-center py-4 text-gray-400">No trades</td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </div>
    </div>

    <script>
        let ws;

        function connectWebSocket() {
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

            ws.onmessage = function(event) {
                const data = JSON.parse(event.data);
                updateDashboard(data);
            };

            ws.onclose = function() {
                setTimeout(connectWebSocket, 5000);
            };
        }

        function updateDashboard(data) {
            // Update account info
            document.getElementById('total-equity').textContent =
                `$${data.account_info.total_equity?.toFixed(2) || '0.00'}`;
            document.getElementById('available-balance').textContent =
                `$${data.account_info.available_balance?.toFixed(2) || '0.00'}`;

            const totalPnl = data.risk_metrics.total_pnl || 0;
            const pnlElement = document.getElementById('total-pnl');
            pnlElement.textContent = `$${totalPnl.toFixed(2)}`;
            pnlElement.className = totalPnl >= 0 ? 'text-2xl font-bold positive' : 'text-2xl font-bold negative';

            document.getElementById('margin-ratio').textContent =
                `${(data.account_info.margin_ratio * 100 || 0).toFixed(2)}%`;

            // Update risk metrics
            const riskMetrics = data.risk_metrics.risk_metrics || {};
            document.getElementById('var-95').textContent =
                `$${(riskMetrics.var_95_1d || 0).toFixed(2)}`;
            document.getElementById('max-drawdown').textContent =
                `${(riskMetrics.max_drawdown * 100 || 0).toFixed(2)}%`;
            document.getElementById('sharpe-ratio').textContent =
                (riskMetrics.sharpe_ratio || 0).toFixed(2);

            const riskLevel = document.getElementById('risk-level');
            riskLevel.textContent = riskMetrics.risk_level || 'UNKNOWN';
            riskLevel.className = `font-bold ${
                riskMetrics.risk_level === 'LOW' ? 'text-green-400' :
                riskMetrics.risk_level === 'MEDIUM' ? 'text-yellow-400' :
                'text-red-400'
            }`;

            // Update performance
            const perf = data.performance_stats || {};
            document.getElementById('total-trades').textContent = perf.total_trades || 0;
            document.getElementById('win-rate').textContent = `${perf.win_rate || 0}%`;

            const todayPnl = perf.today_pnl || 0;
            const todayPnlElement = document.getElementById('today-pnl');
            todayPnlElement.textContent = `$${todayPnl.toFixed(2)}`;
            todayPnlElement.className = todayPnl >= 0 ? 'font-bold positive' : 'font-bold negative';

            document.getElementById('profit-factor').textContent = (perf.profit_factor || 0).toFixed(2);

            // Update system status
            const status = data.system_status || {};
            const apiStatus = document.getElementById('api-status');
            apiStatus.textContent = status.api_status || 'UNKNOWN';
            apiStatus.className = `font-bold ${
                status.api_status === 'connected' ? 'text-green-400' :
                status.api_status === 'degraded' ? 'text-yellow-400' :
                'text-red-400'
            }`;

            document.getElementById('success-rate').textContent =
                `${(status.api_metrics?.success_rate_pct || 0).toFixed(1)}%`;
            document.getElementById('last-update').textContent =
                new Date(status.last_update).toLocaleTimeString();

            // Update positions table
            const positionsTable = document.getElementById('positions-table');
            if (data.positions && data.positions.length > 0) {
                positionsTable.innerHTML = data.positions.map(pos => `
                    <tr class="border-b border-gray-800">
                        <td class="py-2">${pos.symbol}</td>
                        <td class="text-right py-2">
                            <span class="${pos.side === 'long' ? 'text-green-400' : 'text-red-400'}">
                                ${pos.side.toUpperCase()}
                            </span>
                        </td>
                        <td class="text-right py-2">${pos.size}</td>
                        <td class="text-right py-2">$${parseFloat(pos.avgPrice || 0).toFixed(4)}</td>
                        <td class="text-right py-2">$${parseFloat(pos.markPrice || 0).toFixed(4)}</td>
                        <td class="text-right py-2 ${pos.unrealizedPnl >= 0 ? 'positive' : 'negative'}">
                            $${parseFloat(pos.unrealizedPnl || 0).toFixed(2)}
                        </td>
                        <td class="text-right py-2">${pos.leverage}x</td>
                    </tr>
                `).join('');
            } else {
                positionsTable.innerHTML = '<tr><td colspan="7" class="text-center py-4 text-gray-400">No positions</td></tr>';
            }

            // Update trades table
            const tradesTable = document.getElementById('trades-table');
            if (data.recent_trades && data.recent_trades.length > 0) {
                tradesTable.innerHTML = data.recent_trades.map(trade => `
                    <tr class="border-b border-gray-800">
                        <td class="py-2">${new Date(trade.timestamp).toLocaleTimeString()}</td>
                        <td class="py-2">${trade.symbol}</td>
                        <td class="text-right py-2">
                            <span class="${trade.side === 'buy' ? 'text-green-400' : 'text-red-400'}">
                                ${trade.side.toUpperCase()}
                            </span>
                        </td>
                        <td class="text-right py-2">${trade.quantity}</td>
                        <td class="text-right py-2">$${parseFloat(trade.price || 0).toFixed(4)}</td>
                        <td class="text-right py-2 ${trade.pnl >= 0 ? 'positive' : 'negative'}">
                            $${parseFloat(trade.pnl || 0).toFixed(2)}
                        </td>
                    </tr>
                `).join('');
            } else {
                tradesTable.innerHTML = '<tr><td colspan="6" class="text-center py-4 text-gray-400">No trades</td></tr>';
            }
        }

        // Initialize
        connectWebSocket();

        // Fallback API polling
        setInterval(async () => {
            if (!ws || ws.readyState !== WebSocket.OPEN) {
                try {
                    const response = await fetch('/api/dashboard');
                    const data = await response.json();
                    updateDashboard(data);
                } catch (e) {
                    console.error('Failed to fetch dashboard data:', e);
                }
            }
        }, 5000);
    </script>
</body>
</html>
        """
