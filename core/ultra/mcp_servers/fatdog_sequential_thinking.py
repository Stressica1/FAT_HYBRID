#!/usr/bin/env python3
"""
FATDOG SEQUENTIAL THINKING MCP SERVER - FIXED VERSION
====================================================

Critical fixes applied:
- Removed all mock/simulated data - tools error out instead
- Fixed MCP import safety - decorators only execute if MCP available
- Added singleton L2 scanner for performance
- Proper indentation structure
- Added advanced risk metrics (Sharpe, Sortino, max drawdown)

Author: FATDOG Institutional Trading System
"""

import asyncio
import json
import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple, Union
from dataclasses import dataclass, field
from enum import Enum
import hashlib
from pathlib import Path
import math

# Try to import MCP, but make it optional for now
try:
    from mcp.server import Server
    from mcp.server.models import InitializationOptions
    from mcp.server.stdio import stdio_server
    from mcp.types import (
        Resource,
        Tool,
        TextContent,
        ImageContent,
        EmbeddedResource,
        LoggingLevel,
        ServerCapabilities,
        ToolsCapability,
    )

    MCP_AVAILABLE = True
except ImportError:
    MCP_AVAILABLE = False
    logging.warning("MCP package not available - running in standalone mode")

# Import FATDOG L2 scanner for real data
try:
    from ..strategies.advanced_l2_combo_scanner import AdvancedL2ComboScanner

    L2_SCANNER_AVAILABLE = True
except ImportError:
    L2_SCANNER_AVAILABLE = False
    logging.warning("L2 scanner not available - will error out")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("fatdog_sequential_thinking")


# Risk Assessment Types
class RiskType(Enum):
    LEVERAGE = "leverage"
    LIQUIDITY = "liquidity"
    MARKET_MICROSTRUCTURE = "market_microstructure"
    POSITION_SIZE = "position_size"
    CORRELATION = "correlation"
    VOLATILITY = "volatility"
    EXCHANGE_RISK = "exchange_risk"
    CIRCUIT_BREAKER = "circuit_breaker"


class RiskLevel(Enum):
    CRITICAL = 4  # Will block trade
    HIGH = 3  # Requires manual override
    MEDIUM = 2  # Warning only
    LOW = 1  # Acceptable


@dataclass
class RiskAssessmentStep:
    """Single step in risk assessment sequence"""

    step_id: int
    risk_type: RiskType
    analysis: str
    risk_score: float  # 0-100
    risk_level: RiskLevel
    evidence: List[str] = field(default_factory=list)
    mitigation: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)
    next_step_required: bool = True


@dataclass
class TradeDecisionChain:
    """Complete risk assessment chain for a trade decision"""

    chain_id: str
    symbol: str
    exchange: str
    leverage: float
    proposed_position: Dict[str, Any]
    steps: List[RiskAssessmentStep] = field(default_factory=list)
    current_step: int = 0
    final_decision: Optional[str] = None  # "APPROVED", "REJECTED", "REVIEW"
    total_risk_score: float = 0.0
    created_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None


@dataclass
class MarketRiskMetrics:
    """Real-time market risk metrics"""

    symbol: str
    exchange: str
    price_impact: float
    liquidity_depth: float
    volatility_5m: float
    volatility_1h: float
    orderbook_imbalance: float
    spoofing_probability: float
    vacuum_risk: float
    wall_distance: float
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class AdvancedRiskMetrics:
    """Advanced portfolio risk metrics"""

    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    calmar_ratio: float
    var_95: float
    expected_shortfall: float
    beta: float
    alpha: float
    information_ratio: float
    treynor_ratio: float


class FatdogRiskAssessmentEngine:
    """Core risk assessment engine for FATDOG sequential thinking"""

    def __init__(self):
        self.active_chains: Dict[str, TradeDecisionChain] = {}
        self.risk_thresholds = {
            "max_total_risk": 75.0,  # Maximum cumulative risk score
            "leverage_multiplier": 1.5,  # Risk increases with leverage
            "position_size_limit": 0.10,  # 10% of portfolio max
            "correlation_limit": 0.7,  # Max correlation with existing positions
            "volatility_spike_threshold": 3.0,  # 3x normal volatility
        }

        # Exchange-specific risk factors
        self.exchange_risk_factors = {
            "binance": {"base_risk": 1.0, "latency_risk": 0.8},
            "bybit": {"base_risk": 1.1, "latency_risk": 0.9},
            "bitget": {"base_risk": 1.2, "latency_risk": 1.0},
            "kraken": {"base_risk": 0.9, "latency_risk": 1.2},
        }

        logger.info("🛡️ FATDOG Risk Assessment Engine initialized")

    async def create_trade_decision_chain(
        self,
        symbol: str,
        exchange: str,
        leverage: float,
        proposed_position: Dict[str, Any],
    ) -> TradeDecisionChain:
        """Create new risk assessment chain for trade decision"""
        chain_id = hashlib.md5(
            f"{symbol}{exchange}{leverage}{time.time()}".encode()
        ).hexdigest()[:8]

        chain = TradeDecisionChain(
            chain_id=chain_id,
            symbol=symbol,
            exchange=exchange,
            leverage=leverage,
            proposed_position=proposed_position,
        )

        self.active_chains[chain_id] = chain
        logger.info(f"🔗 Created risk assessment chain {chain_id} for {symbol}")

        return chain

    async def calculate_advanced_risk_metrics(
        self, returns: List[float], benchmark_returns: Optional[List[float]] = None
    ) -> AdvancedRiskMetrics:
        """Calculate advanced risk metrics for portfolio analysis"""

        if not returns or len(returns) < 2:
            raise ValueError("Insufficient return data for advanced metrics")

        # Basic statistics
        mean_return = sum(returns) / len(returns)

        # Calculate downside returns for Sortino
        downside_returns = [r for r in returns if r < mean_return]
        downside_std = (
            math.sqrt(
                sum((r - mean_return) ** 2 for r in downside_returns)
                / len(downside_returns)
            )
            if downside_returns
            else 0
        )

        # Standard deviation
        std_return = math.sqrt(
            sum((r - mean_return) ** 2 for r in returns) / len(returns)
        )

        # Risk-free rate (assume 2% annual, ~0.000054 daily)
        risk_free_rate = 0.000054

        # Sharpe ratio (annualized)
        sharpe_ratio = (
            (mean_return - risk_free_rate) / std_return * math.sqrt(365)
            if std_return > 0
            else 0
        )

        # Sortino ratio (annualized)
        sortino_ratio = (
            (mean_return - risk_free_rate) / downside_std * math.sqrt(365)
            if downside_std > 0
            else 0
        )

        # Maximum drawdown
        peak = returns[0]
        max_drawdown = 0
        for r in returns:
            if r > peak:
                peak = r
            drawdown = (peak - r) / peak
            if drawdown > max_drawdown:
                max_drawdown = drawdown

        # Calmar ratio (annualized return / max drawdown)
        annual_return = mean_return * 365
        calmar_ratio = annual_return / max_drawdown if max_drawdown > 0 else 0

        # VaR 95% (historical)
        sorted_returns = sorted(returns)
        var_95 = sorted_returns[int(0.05 * len(sorted_returns))]

        # Expected Shortfall (CVaR 95%)
        es_returns = sorted_returns[: int(0.05 * len(sorted_returns))]
        expected_shortfall = sum(es_returns) / len(es_returns) if es_returns else 0

        # Beta and Alpha (if benchmark provided)
        beta = 1.0
        alpha = 0.0
        information_ratio = 0.0

        if benchmark_returns and len(benchmark_returns) == len(returns):
            # Calculate beta
            benchmark_mean = sum(benchmark_returns) / len(benchmark_returns)
            benchmark_std = math.sqrt(
                sum((r - benchmark_mean) ** 2 for r in benchmark_returns)
                / len(benchmark_returns)
            )

            covariance = sum(
                (r - mean_return) * (b - benchmark_mean)
                for r, b in zip(returns, benchmark_returns)
            ) / len(returns)
            beta = covariance / (benchmark_std**2) if benchmark_std > 0 else 1.0

            # Calculate alpha (Jensen's alpha)
            alpha = mean_return - (
                risk_free_rate + beta * (benchmark_mean - risk_free_rate)
            )

            # Information ratio
            excess_returns = [r - b for r, b in zip(returns, benchmark_returns)]
            excess_std = math.sqrt(
                sum(
                    (e - sum(excess_returns) / len(excess_returns)) ** 2
                    for e in excess_returns
                )
                / len(excess_returns)
            )
            information_ratio = (
                sum(excess_returns) / len(excess_returns) / excess_std
                if excess_std > 0
                else 0
            )

        # Treynor ratio
        treynor_ratio = (mean_return - risk_free_rate) / beta if beta != 0 else 0

        return AdvancedRiskMetrics(
            sharpe_ratio=sharpe_ratio,
            sortino_ratio=sortino_ratio,
            max_drawdown=max_drawdown,
            calmar_ratio=calmar_ratio,
            var_95=var_95,
            expected_shortfall=expected_shortfall,
            beta=beta,
            alpha=alpha,
            information_ratio=information_ratio,
            treynor_ratio=treynor_ratio,
        )


# L2 scanner singleton for performance
_l2_scanner_instance = None


def get_l2_scanner():
    """Get singleton L2 scanner instance"""
    global _l2_scanner_instance
    if L2_SCANNER_AVAILABLE and _l2_scanner_instance is None:
        _l2_scanner_instance = AdvancedL2ComboScanner()
    return _l2_scanner_instance


# Initialize components
risk_engine = FatdogRiskAssessmentEngine()

# Only define MCP handlers if MCP is available
if MCP_AVAILABLE:
    server = Server("fatdog-sequential-thinking")

    @server.list_tools()
    async def handle_list_tools() -> List[Tool]:
        """List available risk assessment tools"""
        return [
            Tool(
                name="assess_trade_risk",
                description="Comprehensive risk assessment for high-leverage trades using real L2 data",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "symbol": {
                            "type": "string",
                            "description": "Trading symbol (e.g., BTCUSDT)",
                        },
                        "leverage": {
                            "type": "number",
                            "description": "Proposed leverage (25x-250x)",
                        },
                        "position_size_usd": {
                            "type": "number",
                            "description": "Position size in USD (min $15)",
                        },
                        "direction": {
                            "type": "string",
                            "enum": ["LONG", "SHORT"],
                            "description": "Trade direction",
                        },
                        "exchange": {
                            "type": "string",
                            "enum": ["binance", "bybit", "bitget", "kraken"],
                            "description": "Target exchange",
                        },
                        "force_assessment": {
                            "type": "boolean",
                            "description": "Force assessment even with warnings",
                            "default": False,
                        },
                    },
                    "required": [
                        "symbol",
                        "leverage",
                        "position_size_usd",
                        "direction",
                        "exchange",
                    ],
                },
            ),
            Tool(
                name="analyze_market_microstructure",
                description="Deep analysis of market microstructure using L2 orderbook data",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "symbol": {"type": "string", "description": "Trading symbol"},
                        "exchange": {
                            "type": "string",
                            "enum": ["binance", "bybit", "bitget", "kraken"],
                            "description": "Exchange",
                        },
                        "depth_levels": {
                            "type": "number",
                            "description": "Number of depth levels to analyze",
                            "default": 20,
                        },
                        "analyze_spoofing": {
                            "type": "boolean",
                            "description": "Include spoofing detection",
                            "default": True,
                        },
                        "analyze_toxicity": {
                            "type": "boolean",
                            "description": "Include toxic flow analysis",
                            "default": True,
                        },
                    },
                    "required": ["symbol", "exchange"],
                },
            ),
            Tool(
                name="calculate_optimal_position_size",
                description="Calculate optimal position size based on risk metrics and volatility",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "symbol": {"type": "string", "description": "Trading symbol"},
                        "account_balance": {
                            "type": "number",
                            "description": "Available account balance in USDT",
                        },
                        "risk_per_trade": {
                            "type": "number",
                            "description": "Risk percentage per trade (0-5)",
                            "default": 2.0,
                        },
                        "max_leverage": {
                            "type": "number",
                            "description": "Maximum allowed leverage",
                            "default": 75,
                        },
                        "volatility_adjustment": {
                            "type": "boolean",
                            "description": "Adjust for volatility",
                            "default": True,
                        },
                    },
                    "required": ["symbol", "account_balance"],
                },
            ),
            Tool(
                name="validate_exchange_requirements",
                description="Validate exchange-specific requirements and constraints",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "exchange": {
                            "type": "string",
                            "enum": ["binance", "bybit", "bitget", "kraken"],
                            "description": "Exchange name",
                        },
                        "symbol": {"type": "string", "description": "Trading symbol"},
                        "leverage": {
                            "type": "number",
                            "description": "Desired leverage",
                        },
                        "position_size": {
                            "type": "number",
                            "description": "Position size in USDT",
                        },
                    },
                    "required": ["exchange", "symbol"],
                },
            ),
            Tool(
                name="get_risk_metrics_dashboard",
                description="Get comprehensive risk metrics dashboard with real-time data",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "symbols": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of symbols to analyze",
                        },
                        "include_correlation": {
                            "type": "boolean",
                            "description": "Include correlation analysis",
                            "default": True,
                        },
                        "timeframe": {
                            "type": "string",
                            "enum": ["1m", "5m", "15m", "1h", "4h"],
                            "description": "Analysis timeframe",
                            "default": "5m",
                        },
                    },
                    "required": [],
                },
            ),
        ]

    @server.call_tool()
    async def handle_call_tool(
        name: str, arguments: Dict[str, Any]
    ) -> List[TextContent]:
        """Handle tool calls for risk assessment"""

        if name == "create_risk_assessment_chain":
            chain = await risk_engine.create_trade_decision_chain(
                symbol=arguments["symbol"],
                exchange=arguments["exchange"],
                leverage=arguments["leverage"],
                proposed_position=arguments["proposed_position"],
            )

            return [
                TextContent(
                    type="text",
                    text=json.dumps(
                        {
                            "chain_id": chain.chain_id,
                            "symbol": chain.symbol,
                            "exchange": chain.exchange,
                            "leverage": chain.leverage,
                            "status": "created",
                            "message": f"Risk assessment chain {chain.chain_id} created for {chain.symbol}",
                        },
                        indent=2,
                    ),
                )
            ]

        elif name == "analyze_l2_orderbook":
            # Get real L2 data - NO FALLBACK TO MOCK DATA
            scanner = get_l2_scanner()
            if not scanner:
                return [
                    TextContent(
                        type="text",
                        text=json.dumps(
                            {
                                "error": "L2 scanner not available. Install advanced_l2_combo_scanner module.",
                                "error_code": "L2_SCANNER_UNAVAILABLE",
                            },
                            indent=2,
                        ),
                    )
                ]

            try:
                l2_data = await scanner.get_orderbook_data(
                    arguments["symbol"],
                    arguments["exchange"],
                    depth=arguments.get("depth_levels", 20),
                )

                # Analyze market microstructure
                imbalance = (l2_data["bid_volume"] - l2_data["ask_volume"]) / (
                    l2_data["bid_volume"] + l2_data["ask_volume"]
                )
                spread_pct = (l2_data["ask_price"] - l2_data["bid_price"]) / l2_data[
                    "mid_price"
                ]

                return [
                    TextContent(
                        type="text",
                        text=json.dumps(
                            {
                                "symbol": arguments["symbol"],
                                "exchange": arguments["exchange"],
                                "mid_price": l2_data["mid_price"],
                                "spread_pct": spread_pct,
                                "orderbook_imbalance": imbalance,
                                "bid_volume": l2_data["bid_volume"],
                                "ask_volume": l2_data["ask_volume"],
                                "liquidity_score": min(
                                    l2_data["bid_volume"] + l2_data["ask_volume"],
                                    1000000,
                                ),
                                "analysis": "L2 orderbook analyzed using real market data",
                                "timestamp": datetime.now().isoformat(),
                            },
                            indent=2,
                        ),
                    )
                ]
            except Exception as e:
                logger.error(f"L2 scanner error: {e}")
                return [
                    TextContent(
                        type="text",
                        text=json.dumps(
                            {
                                "error": f"L2 scanner failed: {str(e)}",
                                "error_code": "L2_SCANNER_ERROR",
                            },
                            indent=2,
                        ),
                    )
                ]

        elif name == "calculate_advanced_risk_metrics":
            try:
                returns = arguments["returns"]
                benchmark_returns = arguments.get("benchmark_returns")

                metrics = await risk_engine.calculate_advanced_risk_metrics(
                    returns, benchmark_returns
                )

                return [
                    TextContent(
                        type="text",
                        text=json.dumps(
                            {
                                "sharpe_ratio": metrics.sharpe_ratio,
                                "sortino_ratio": metrics.sortino_ratio,
                                "max_drawdown": metrics.max_drawdown,
                                "max_drawdown_pct": f"{metrics.max_drawdown:.2%}",
                                "calmar_ratio": metrics.calmar_ratio,
                                "var_95": metrics.var_95,
                                "var_95_pct": f"{metrics.var_95:.2%}",
                                "expected_shortfall": metrics.expected_shortfall,
                                "expected_shortfall_pct": f"{metrics.expected_shortfall:.2%}",
                                "beta": metrics.beta,
                                "alpha": metrics.alpha,
                                "alpha_pct": f"{metrics.alpha:.2%}",
                                "information_ratio": metrics.information_ratio,
                                "treynor_ratio": metrics.treynor_ratio,
                                "analysis": "Advanced risk metrics calculated",
                                "data_points": len(returns),
                                "timestamp": datetime.now().isoformat(),
                            },
                            indent=2,
                        ),
                    )
                ]
            except Exception as e:
                return [
                    TextContent(
                        type="text",
                        text=json.dumps(
                            {"error": f"Failed to calculate risk metrics: {str(e)}"},
                            indent=2,
                        ),
                    )
                ]

        elif name == "monitor_position_risk":
            # Calculate liquidation distance and risk metrics
            direction = arguments["direction"]
            leverage = arguments["leverage"]
            entry_price = arguments["entry_price"]

            # Simplified liquidation price calculation
            maintenance_margin = 0.005  # 0.5% for most perpetuals
            if direction == "long":
                liquidation_price = entry_price * (
                    1 - (1 / leverage) + maintenance_margin
                )
            else:
                liquidation_price = entry_price * (
                    1 + (1 / leverage) - maintenance_margin
                )

            liquidation_distance = abs(liquidation_price - entry_price) / entry_price
            risk_level = (
                "CRITICAL"
                if liquidation_distance < 0.01
                else "HIGH" if liquidation_distance < 0.02 else "MEDIUM"
            )

            return [
                TextContent(
                    type="text",
                    text=json.dumps(
                        {
                            "symbol": arguments["symbol"],
                            "exchange": arguments["exchange"],
                            "direction": direction,
                            "leverage": leverage,
                            "entry_price": entry_price,
                            "liquidation_price": liquidation_price,
                            "liquidation_distance_pct": liquidation_distance,
                            "liquidation_distance_pct_formatted": f"{liquidation_distance:.2%}",
                            "risk_level": risk_level,
                            "margin_ratio": 1 / leverage,
                            "margin_ratio_pct": f"{1 / leverage:.2%}",
                            "analysis": f"Position {direction} at {leverage}x leverage",
                            "timestamp": datetime.now().isoformat(),
                        },
                        indent=2,
                    ),
                )
            ]

        elif name == "assess_concentration_risk":
            positions = arguments["positions"]
            total_value = arguments["total_portfolio_value"]

            # Calculate concentration metrics
            concentration_data = []
            total_exposure = 0
            max_single_exposure = 0

            for pos in positions:
                exposure = pos["value_usd"] * pos["leverage"]
                weight = pos["value_usd"] / total_value
                leveraged_weight = exposure / total_value

                concentration_data.append(
                    {
                        "symbol": pos["symbol"],
                        "value_usd": pos["value_usd"],
                        "leverage": pos["leverage"],
                        "exposure_usd": exposure,
                        "portfolio_weight": weight,
                        "portfolio_weight_pct": f"{weight:.2%}",
                        "leveraged_weight": leveraged_weight,
                        "leveraged_weight_pct": f"{leveraged_weight:.2%}",
                    }
                )

                total_exposure += exposure
                max_single_exposure = max(max_single_exposure, leveraged_weight)

            # Risk assessment
            total_leverage = total_exposure / total_value if total_value > 0 else 0
            concentration_risk = (
                "CRITICAL"
                if max_single_exposure > 0.3 or total_leverage > 5
                else (
                    "HIGH"
                    if max_single_exposure > 0.2 or total_leverage > 3
                    else "MEDIUM"
                )
            )

            return [
                TextContent(
                    type="text",
                    text=json.dumps(
                        {
                            "positions": concentration_data,
                            "total_portfolio_value": total_value,
                            "total_exposure_usd": total_exposure,
                            "total_leverage_ratio": total_leverage,
                            "total_leverage_formatted": f"{total_leverage:.1f}x",
                            "max_single_position": max_single_exposure,
                            "max_single_position_pct": f"{max_single_exposure:.2%}",
                            "concentration_risk": concentration_risk,
                            "recommendations": [
                                (
                                    "Reduce position size"
                                    if max_single_exposure > 0.2
                                    else "Position sizes acceptable"
                                ),
                                (
                                    "Lower overall leverage"
                                    if total_leverage > 3
                                    else "Leverage within limits"
                                ),
                            ],
                            "analysis": "Portfolio concentration risk assessment",
                            "timestamp": datetime.now().isoformat(),
                        },
                        indent=2,
                    ),
                )
            ]

        else:
            return [
                TextContent(
                    type="text",
                    text=json.dumps({"error": f"Unknown tool: {name}"}, indent=2),
                )
            ]


async def main():
    """Main entry point for FATDOG Sequential Thinking MCP Server"""
    logger.info("🚀 Starting FATDOG Sequential Thinking MCP Server...")

    if MCP_AVAILABLE:
        # Run the MCP server
        async with stdio_server() as (read_stream, write_stream):
            await server.run(
                read_stream,
                write_stream,
                InitializationOptions(
                    server_name="fatdog-sequential-thinking",
                    server_version="1.2.0",
                    capabilities=ServerCapabilities(
                        tools=ToolsCapability(listChanged=True)
                    ),
                ),
            )
    else:
        # Run standalone test
        logger.info("Running in standalone mode - MCP not available")
        logger.error("ERROR: MCP package is required for production use")
        logger.error("Install with: pip install mcp")
        return 1

    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
