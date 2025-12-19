#!/usr/bin/env python3
"""
FATDOG V2 SCANNER DASHBOARD
===========================
Real-time web dashboard for the advanced futures scanner.
Displays live scanning results with sorting, filtering, and detailed metrics.
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Dict, List, Any, Optional
from pathlib import Path

import aiohttp
from aiohttp import web, WSMsgType

from src.ultra.scanning.advanced_futures_scanner import (
    FuturesScanner,
    ScannerConfig,
    ScannerResult,
    SortCriteria,
    FilterCriteria,
    get_scanner,
)

logger = logging.getLogger(__name__)


class ScannerDashboard:
    """Real-time scanner dashboard"""

    def __init__(self, host: str = "localhost", port: int = 8081):
        self.host = host
        self.port = port
        self.app = web.Application()
        self.scanner: Optional[FuturesScanner] = None

        # WebSocket connections
        self.websockets: List[web.WebSocketResponse] = []

        # Setup routes
        self._setup_routes()

        # Dashboard state
        self.is_running = False
        self.start_time = datetime.utcnow()

    def _setup_routes(self):
        """Setup HTTP routes"""
        self.app.router.add_get("/", self.index_handler)
        self.app.router.add_get("/api/results", self.get_results_handler)
        self.app.router.add_get("/api/summary", self.get_summary_handler)
        self.app.router.add_post("/api/sort", self.sort_results_handler)
        self.app.router.add_post("/api/filter", self.filter_results_handler)
        self.app.router.add_get("/ws", self.websocket_handler)
        self.app.router.add_static(
            "/", path=Path(__file__).parent / "static", name="static"
        )

    async def start(self, scanner: FuturesScanner = None):
        """Start the dashboard"""
        if self.is_running:
            logger.warning("Dashboard already running")
            return

        self.scanner = scanner or await get_scanner()
        self.is_running = True

        # Start web server
        runner = web.AppRunner(self.app)
        await runner.setup()
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()

        logger.info(f"Scanner dashboard started at http://{self.host}:{self.port}")
        logger.info(f"WebSocket endpoint: ws://{self.host}:{self.port}/ws")

    async def stop(self):
        """Stop the dashboard"""
        self.is_running = False

        # Close all WebSocket connections
        for ws in self.websockets:
            await ws.close()
        self.websockets.clear()

        logger.info("Scanner dashboard stopped")

    async def index_handler(self, request: web.Request) -> web.Response:
        """Serve main dashboard page"""
        html_content = self._generate_dashboard_html()
        return web.Response(text=html_content, content_type="text/html")

    async def get_results_handler(self, request: web.Request) -> web.Response:
        """Get current scanner results"""
        try:
            limit = int(request.query.get("limit", 50))
            sort_by = request.query.get("sort", "score")

            sort_criteria = (
                SortCriteria(sort_by)
                if sort_by in [s.value for s in SortCriteria]
                else SortCriteria.SCORE
            )

            if not self.scanner:
                return web.json_response({"error": "Scanner not available"}, status=503)

            results = self.scanner.get_top_results(limit, sort_criteria)

            # Convert to JSON-serializable format
            json_results = []
            for result in results:
                result_dict = {
                    "symbol": result.symbol,
                    "last_price": float(result.ticker.last_price),
                    "change_24h": float(result.ticker.change_24h),
                    "change_pct_24h": float(result.ticker.change_pct_24h),
                    "volume_24h": float(result.ticker.volume_24h_usdt),
                    "bid_price": (
                        float(result.ticker.bid_price)
                        if result.ticker.bid_price
                        else None
                    ),
                    "ask_price": (
                        float(result.ticker.ask_price)
                        if result.ticker.ask_price
                        else None
                    ),
                    "max_leverage": (
                        float(result.leverage_info.max_leverage)
                        if result.leverage_info
                        else None
                    ),
                    "volatility_24h": float(result.volatility_24h),
                    "liquidity_score": float(result.liquidity_score),
                    "momentum_score": float(result.momentum_score),
                    "overall_score": float(result.overall_score),
                    "funding_rate": (
                        float(result.funding_rate.funding_rate)
                        if result.funding_rate
                        else None
                    ),
                    "last_updated": result.last_updated.isoformat(),
                }
                json_results.append(result_dict)

            return web.json_response(
                {
                    "results": json_results,
                    "total": len(json_results),
                    "sort_by": sort_by,
                    "timestamp": datetime.utcnow().isoformat(),
                }
            )

        except Exception as e:
            logger.error(f"Error getting results: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def get_summary_handler(self, request: web.Request) -> web.Response:
        """Get scanner summary"""
        try:
            if not self.scanner:
                return web.json_response({"error": "Scanner not available"}, status=503)

            summary = self.scanner.get_scan_summary()
            summary["dashboard_uptime"] = str(datetime.utcnow() - self.start_time)

            return web.json_response(summary)

        except Exception as e:
            logger.error(f"Error getting summary: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def sort_results_handler(self, request: web.Request) -> web.Response:
        """Handle sort request"""
        try:
            data = await request.json()
            sort_by = data.get("sort_by", "score")
            limit = data.get("limit", 50)

            sort_criteria = (
                SortCriteria(sort_by)
                if sort_by in [s.value for s in SortCriteria]
                else SortCriteria.SCORE
            )

            if not self.scanner:
                return web.json_response({"error": "Scanner not available"}, status=503)

            results = self.scanner.get_top_results(limit, sort_criteria)

            # Broadcast update to all WebSocket clients
            await self._broadcast_update(
                {"type": "sort_update", "sort_by": sort_by, "results": len(results)}
            )

            return web.json_response(
                {"message": f"Sorted by {sort_by}", "results_count": len(results)}
            )

        except Exception as e:
            logger.error(f"Error sorting results: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def filter_results_handler(self, request: web.Request) -> web.Response:
        """Handle filter request"""
        try:
            data = await request.json()

            # Update scanner config with new filters
            if self.scanner:
                config = self.scanner.config

                if "min_leverage" in data:
                    config.min_leverage = float(data["min_leverage"])
                if "max_leverage" in data:
                    config.max_leverage = float(data["max_leverage"])
                if "min_volume" in data:
                    config.min_volume_24h = float(data["min_volume"])
                if "min_price_change" in data:
                    config.min_price_change = float(data["min_price_change"])
                if "max_funding_rate" in data:
                    config.max_funding_rate = float(data["max_funding_rate"])

            # Broadcast update
            await self._broadcast_update({"type": "filter_update", "filters": data})

            return web.json_response({"message": "Filters applied"})

        except Exception as e:
            logger.error(f"Error applying filters: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def websocket_handler(self, request: web.Request) -> web.WebSocketResponse:
        """Handle WebSocket connections for real-time updates"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)

        self.websockets.append(ws)
        logger.info(f"WebSocket client connected (total: {len(self.websockets)})")

        try:
            # Send initial data
            await self._send_initial_data(ws)

            # Keep connection alive and handle messages
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                        await self._handle_websocket_message(ws, data)
                    except json.JSONDecodeError:
                        await ws.send_str(json.dumps({"error": "Invalid JSON"}))
                elif msg.type == WSMsgType.ERROR:
                    logger.error(f"WebSocket error: {ws.exception()}")

        except Exception as e:
            logger.error(f"WebSocket handler error: {e}")
        finally:
            if ws in self.websockets:
                self.websockets.remove(ws)
            logger.info(
                f"WebSocket client disconnected (total: {len(self.websockets)})"
            )

        return ws

    async def _send_initial_data(self, ws: web.WebSocketResponse):
        """Send initial data to new WebSocket client"""
        try:
            # Send current results
            if self.scanner:
                results = self.scanner.get_top_results(20)
                json_results = []

                for result in results:
                    result_dict = {
                        "symbol": result.symbol,
                        "last_price": float(result.ticker.last_price),
                        "change_pct_24h": float(result.ticker.change_pct_24h),
                        "volume_24h": float(result.ticker.volume_24h_usdt),
                        "max_leverage": (
                            float(result.leverage_info.max_leverage)
                            if result.leverage_info
                            else None
                        ),
                        "overall_score": float(result.overall_score),
                    }
                    json_results.append(result_dict)

                await ws.send_str(
                    json.dumps(
                        {
                            "type": "initial_data",
                            "results": json_results,
                            "summary": self.scanner.get_scan_summary(),
                        }
                    )
                )

        except Exception as e:
            logger.error(f"Error sending initial data: {e}")

    async def _handle_websocket_message(self, ws: web.WebSocketResponse, data: Dict):
        """Handle WebSocket message"""
        message_type = data.get("type")

        if message_type == "subscribe":
            # Client wants real-time updates
            await ws.send_str(json.dumps({"type": "subscribed"}))

        elif message_type == "get_details":
            # Get detailed info for a specific symbol
            symbol = data.get("symbol")
            if symbol and self.scanner and symbol in self.scanner.results:
                result = self.scanner.results[symbol]
                details = {
                    "symbol": result.symbol,
                    "ticker": {
                        "last_price": float(result.ticker.last_price),
                        "bid_price": (
                            float(result.ticker.bid_price)
                            if result.ticker.bid_price
                            else None
                        ),
                        "ask_price": (
                            float(result.ticker.ask_price)
                            if result.ticker.ask_price
                            else None
                        ),
                        "volume_24h": float(result.ticker.volume_24h_usdt),
                        "change_24h": float(result.ticker.change_24h),
                        "change_pct_24h": float(result.ticker.change_pct_24h),
                        "high_24h": float(result.ticker.high_24h),
                        "low_24h": float(result.ticker.low_24h),
                    },
                    "leverage": {
                        "max_leverage": (
                            float(result.leverage_info.max_leverage)
                            if result.leverage_info
                            else None
                        ),
                        "current_leverage": (
                            float(result.leverage_info.current_leverage)
                            if result.leverage_info
                            else None
                        ),
                        "margin_mode": (
                            result.leverage_info.margin_mode
                            if result.leverage_info
                            else None
                        ),
                    },
                    "metrics": {
                        "volatility_24h": float(result.volatility_24h),
                        "liquidity_score": float(result.liquidity_score),
                        "momentum_score": float(result.momentum_score),
                        "overall_score": float(result.overall_score),
                    },
                    "funding_rate": (
                        float(result.funding_rate.funding_rate)
                        if result.funding_rate
                        else None
                    ),
                    "last_updated": result.last_updated.isoformat(),
                }

                await ws.send_str(
                    json.dumps({"type": "symbol_details", "data": details})
                )

        elif message_type == "ping":
            await ws.send_str(json.dumps({"type": "pong"}))

    async def _broadcast_update(self, data: Dict):
        """Broadcast update to all connected WebSocket clients"""
        if not self.websockets:
            return

        message = json.dumps(data)
        disconnected = []

        for ws in self.websockets:
            try:
                await ws.send_str(message)
            except Exception:
                disconnected.append(ws)

        # Remove disconnected clients
        for ws in disconnected:
            if ws in self.websockets:
                self.websockets.remove(ws)

    async def broadcast_scan_update(self):
        """Broadcast scan update to all clients"""
        if not self.scanner or not self.websockets:
            return

        top_results = self.scanner.get_top_results(10)
        json_results = []

        for result in top_results:
            result_dict = {
                "symbol": result.symbol,
                "last_price": float(result.ticker.last_price),
                "change_pct_24h": float(result.ticker.change_pct_24h),
                "volume_24h": float(result.ticker.volume_24h_usdt),
                "max_leverage": (
                    float(result.leverage_info.max_leverage)
                    if result.leverage_info
                    else None
                ),
                "overall_score": float(result.overall_score),
            }
            json_results.append(result_dict)

        await self._broadcast_update(
            {
                "type": "scan_update",
                "results": json_results,
                "summary": self.scanner.get_scan_summary(),
            }
        )

    def _generate_dashboard_html(self) -> str:
        """Generate dashboard HTML"""
        return """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>FATDOG V2 Futures Scanner Dashboard</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
            color: #fff;
            min-height: 100vh;
        }

        .container {
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
        }

        .header {
            text-align: center;
            margin-bottom: 30px;
        }

        .header h1 {
            font-size: 2.5em;
            margin-bottom: 10px;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
        }

        .header p {
            font-size: 1.2em;
            opacity: 0.9;
        }

        .controls {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin-bottom: 30px;
            background: rgba(255,255,255,0.1);
            padding: 20px;
            border-radius: 10px;
            backdrop-filter: blur(10px);
        }

        .control-group {
            display: flex;
            flex-direction: column;
        }

        .control-group label {
            margin-bottom: 5px;
            font-weight: bold;
        }

        .control-group select,
        .control-group input {
            padding: 8px;
            border: none;
            border-radius: 5px;
            background: rgba(255,255,255,0.9);
            color: #333;
        }

        .btn {
            padding: 10px 20px;
            background: linear-gradient(45deg, #ff6b6b, #ee5a24);
            color: white;
            border: none;
            border-radius: 5px;
            cursor: pointer;
            font-weight: bold;
            transition: transform 0.2s;
        }

        .btn:hover {
            transform: translateY(-2px);
        }

        .summary {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin-bottom: 30px;
        }

        .summary-card {
            background: rgba(255,255,255,0.1);
            padding: 20px;
            border-radius: 10px;
            backdrop-filter: blur(10px);
            text-align: center;
        }

        .summary-card h3 {
            font-size: 2em;
            margin-bottom: 5px;
        }

        .summary-card p {
            opacity: 0.8;
        }

        .results-table {
            background: rgba(255,255,255,0.1);
            border-radius: 10px;
            overflow: hidden;
            backdrop-filter: blur(10px);
        }

        .table-header {
            display: grid;
            grid-template-columns: 2fr 1fr 1fr 1fr 1fr 1fr 1fr;
            padding: 15px;
            background: rgba(255,255,255,0.2);
            font-weight: bold;
        }

        .table-row {
            display: grid;
            grid-template-columns: 2fr 1fr 1fr 1fr 1fr 1fr 1fr;
            padding: 15px;
            border-bottom: 1px solid rgba(255,255,255,0.1);
            transition: background 0.2s;
        }

        .table-row:hover {
            background: rgba(255,255,255,0.1);
        }

        .symbol {
            font-weight: bold;
            color: #4ecdc4;
        }

        .positive {
            color: #2ecc71;
        }

        .negative {
            color: #e74c3c;
        }

        .score {
            font-weight: bold;
            color: #f39c12;
        }

        .status {
            position: fixed;
            top: 20px;
            right: 20px;
            background: rgba(0,0,0,0.8);
            padding: 10px 15px;
            border-radius: 5px;
            font-size: 0.9em;
        }

        .status.scanning {
            background: rgba(46, 204, 113, 0.8);
        }

        .status.error {
            background: rgba(231, 76, 60, 0.8);
        }

        @media (max-width: 768px) {
            .table-header, .table-row {
                grid-template-columns: 2fr 1fr 1fr 1fr;
            }

            .table-header > :nth-child(5),
            .table-header > :nth-child(6),
            .table-header > :nth-child(7),
            .table-row > :nth-child(5),
            .table-row > :nth-child(6),
            .table-row > :nth-child(7) {
                display: none;
            }
        }
    </style>
</head>
<body>
    <div class="status" id="status">Connecting...</div>

    <div class="container">
        <div class="header">
            <h1>🚀 FATDOG V2 Futures Scanner</h1>
            <p>Real-time market scanning with leverage sorting and advanced filtering</p>
        </div>

        <div class="controls">
            <div class="control-group">
                <label for="sortBy">Sort By:</label>
                <select id="sortBy">
                    <option value="score">Overall Score</option>
                    <option value="leverage">Max Leverage</option>
                    <option value="volume">Volume (24h)</option>
                    <option value="price_change">Price Change (24h)</option>
                    <option value="volatility">Volatility (24h)</option>
                    <option value="liquidity">Liquidity Score</option>
                </select>
            </div>

            <div class="control-group">
                <label for="minLeverage">Min Leverage:</label>
                <input type="number" id="minLeverage" value="5" min="1" max="75">
            </div>

            <div class="control-group">
                <label for="maxLeverage">Max Leverage:</label>
                <input type="number" id="maxLeverage" value="75" min="1" max="75">
            </div>

            <div class="control-group">
                <label for="minVolume">Min Volume ($):</label>
                <input type="number" id="minVolume" value="1000000" min="0" step="100000">
            </div>

            <div class="control-group">
                <label for="minPriceChange">Min Price Change (%):</label>
                <input type="number" id="minPriceChange" value="1" min="0" max="100" step="0.1">
            </div>

            <div class="control-group">
                <label>&nbsp;</label>
                <button class="btn" onclick="applyFilters()">Apply Filters</button>
            </div>
        </div>

        <div class="summary" id="summary">
            <div class="summary-card">
                <h3 id="symbolsScanned">-</h3>
                <p>Symbols Scanned</p>
            </div>
            <div class="summary-card">
                <h3 id="avgLeverage">-</h3>
                <p>Avg Max Leverage</p>
            </div>
            <div class="summary-card">
                <h3 id="avgVolume">-</h3>
                <p>Avg Volume (24h)</p>
            </div>
            <div class="summary-card">
                <h3 id="scanCount">-</h3>
                <p>Total Scans</p>
            </div>
        </div>

        <div class="results-table">
            <div class="table-header">
                <div>Symbol</div>
                <div>Price</div>
                <div>Change 24h</div>
                <div>Volume 24h</div>
                <div>Max Leverage</div>
                <div>Volatility</div>
                <div>Score</div>
            </div>
            <div id="resultsBody">
                <!-- Results will be populated here -->
            </div>
        </div>
    </div>

    <script>
        let ws;
        let currentSort = 'score';

        function connectWebSocket() {
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            const wsUrl = protocol + '//' + window.location.host + '/ws';

            ws = new WebSocket(wsUrl);

            ws.onopen = function() {
                updateStatus('Connected', 'scanning');
                console.log('WebSocket connected');
            };

            ws.onmessage = function(event) {
                const data = JSON.parse(event.data);
                handleWebSocketMessage(data);
            };

            ws.onclose = function() {
                updateStatus('Disconnected', 'error');
                console.log('WebSocket disconnected');
                // Try to reconnect after 5 seconds
                setTimeout(connectWebSocket, 5000);
            };

            ws.onerror = function(error) {
                updateStatus('Connection Error', 'error');
                console.error('WebSocket error:', error);
            };
        }

        function handleWebSocketMessage(data) {
            switch(data.type) {
                case 'initial_data':
                    updateResults(data.results);
                    updateSummary(data.summary);
                    break;
                case 'scan_update':
                    updateResults(data.results);
                    updateSummary(data.summary);
                    break;
                case 'sort_update':
                    console.log('Results sorted by:', data.sort_by);
                    break;
                case 'filter_update':
                    console.log('Filters applied:', data.filters);
                    break;
            }
        }

        function updateResults(results) {
            const resultsBody = document.getElementById('resultsBody');
            resultsBody.innerHTML = '';

            results.forEach(result => {
                const row = document.createElement('div');
                row.className = 'table-row';

                const changeClass = result.change_pct_24h >= 0 ? 'positive' : 'negative';
                const changeSymbol = result.change_pct_24h >= 0 ? '+' : '';

                row.innerHTML = `
                    <div class="symbol">${result.symbol}</div>
                    <div>$${result.last_price.toFixed(4)}</div>
                    <div class="${changeClass}">${changeSymbol}${result.change_pct_24h.toFixed(2)}%</div>
                    <div>$${(result.volume_24h / 1000000).toFixed(1)}M</div>
                    <div>${result.max_leverage ? result.max_leverage.toFixed(1) + 'x' : 'N/A'}</div>
                    <div>${result.volatility_24h.toFixed(2)}%</div>
                    <div class="score">${result.overall_score.toFixed(1)}</div>
                `;

                row.onclick = () => showSymbolDetails(result.symbol);
                resultsBody.appendChild(row);
            });
        }

        function updateSummary(summary) {
            document.getElementById('symbolsScanned').textContent = summary.symbols_scanned || 0;
            document.getElementById('avgLeverage').textContent = summary.avg_max_leverage ? summary.avg_max_leverage.toFixed(1) + 'x' : '-';
            document.getElementById('avgVolume').textContent = summary.avg_volume_24h ? '$' + (summary.avg_volume_24h / 1000000).toFixed(1) + 'M' : '-';
            document.getElementById('scanCount').textContent = summary.scan_count || 0;
        }

        function updateStatus(message, type = '') {
            const status = document.getElementById('status');
            status.textContent = message;
            status.className = 'status ' + type;
        }

        function applyFilters() {
            const filters = {
                min_leverage: parseFloat(document.getElementById('minLeverage').value),
                max_leverage: parseFloat(document.getElementById('maxLeverage').value),
                min_volume: parseFloat(document.getElementById('minVolume').value),
                min_price_change: parseFloat(document.getElementById('minPriceChange').value)
            };

            fetch('/api/filter', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify(filters)
            })
            .then(response => response.json())
            .then(data => {
                console.log('Filters applied:', data);
                refreshResults();
            })
            .catch(error => {
                console.error('Error applying filters:', error);
            });
        }

        function sortResults() {
            const sortBy = document.getElementById('sortBy').value;
            currentSort = sortBy;

            fetch('/api/sort', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ sort_by: sortBy })
            })
            .then(response => response.json())
            .then(data => {
                console.log('Results sorted:', data);
                refreshResults();
            })
            .catch(error => {
                console.error('Error sorting results:', error);
            });
        }

        function refreshResults() {
            const limit = 50;
            fetch(`/api/results?limit=${limit}&sort=${currentSort}`)
            .then(response => response.json())
            .then(data => {
                updateResults(data.results);
            })
            .catch(error => {
                console.error('Error refreshing results:', error);
            });
        }

        function showSymbolDetails(symbol) {
            if (ws && ws.readyState === WebSocket.OPEN) {
                ws.send(JSON.stringify({
                    type: 'get_details',
                    symbol: symbol
                }));
            }
        }

        // Event listeners
        document.getElementById('sortBy').addEventListener('change', sortResults);

        // Initialize
        connectWebSocket();

        // Refresh results every 30 seconds
        setInterval(refreshResults, 30000);
    </script>
</body>
</html>
        """


# Global dashboard instance
_dashboard: Optional[ScannerDashboard] = None


async def get_dashboard() -> ScannerDashboard:
    """Get or create dashboard instance"""
    global _dashboard
    if _dashboard is None:
        _dashboard = ScannerDashboard()
    return _dashboard


async def start_scanner_dashboard(
    host: str = "localhost", port: int = 8081, scanner: FuturesScanner = None
) -> ScannerDashboard:
    """Start scanner dashboard"""
    global _dashboard
    _dashboard = ScannerDashboard(host, port)
    await _dashboard.start(scanner)
    return _dashboard


# Export main classes
__all__ = ["ScannerDashboard", "get_dashboard", "start_scanner_dashboard"]
