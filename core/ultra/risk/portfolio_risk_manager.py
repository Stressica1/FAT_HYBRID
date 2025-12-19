"""
Portfolio Risk Manager for FATDOG Trading System
Implements VaR, correlation, and other portfolio-level risk metrics
"""

import asyncio
import numpy as np
import pandas as pd
from decimal import Decimal
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
import logging
from dataclasses import dataclass
import json

logger = logging.getLogger(__name__)

@dataclass
class PositionData:
    """Position data for risk calculations"""
    symbol: str
    side: str
    size: Decimal
    entry_price: Decimal
    current_price: Decimal
    unrealized_pnl: Decimal
    leverage: int
    margin_used: Decimal

@dataclass
class RiskMetrics:
    """Portfolio risk metrics"""
    total_value: Decimal
    total_pnl: Decimal
    var_95_1d: Decimal  # 95% VaR for 1 day
    var_99_1d: Decimal  # 99% VaR for 1 day
    max_drawdown: Decimal
    sharpe_ratio: float
    correlation_matrix: Dict[str, Dict[str, float]]
    beta_values: Dict[str, float]
    position_concentration: Dict[str, Decimal]
    leverage_ratio: float
    margin_ratio: float

class PortfolioRiskManager:
    """
    Portfolio-level risk management with VaR, correlation, and concentration metrics
    """

    def __init__(self, lookback_days: int = 30):
        self.lookback_days = lookback_days
        self.price_history: Dict[str, List[Tuple[datetime, Decimal]]] = {}
        self.returns_history: Dict[str, List[float]] = {}
        self.risk_free_rate = 0.02  # 2% annual risk-free rate

    async def update_price_history(
        self,
        symbol: str,
        price: Decimal,
        timestamp: Optional[datetime] = None
    ):
        """Update price history for a symbol"""
        if timestamp is None:
            timestamp = datetime.utcnow()

        if symbol not in self.price_history:
            self.price_history[symbol] = []

        self.price_history[symbol].append((timestamp, price))

        # Keep only lookback period
        cutoff_time = timestamp - timedelta(days=self.lookback_days)
        self.price_history[symbol] = [
            (t, p) for t, p in self.price_history[symbol] if t > cutoff_time
        ]

        # Calculate returns
        if len(self.price_history[symbol]) > 1:
            prices = [float(p) for _, p in self.price_history[symbol]]
            returns = np.diff(prices) / prices[:-1]
            self.returns_history[symbol] = returns.tolist()

    async def calculate_var(
        self,
        portfolio_value: Decimal,
        confidence_level: float = 0.95,
        time_horizon_days: int = 1
    ) -> Decimal:
        """
        Calculate Value at Risk (VaR) using historical simulation

        Args:
            portfolio_value: Total portfolio value
            confidence_level: Confidence level (0.95 for 95% VaR)
            time_horizon_days: Time horizon in days

        Returns:
            VaR value (positive number representing potential loss)
        """
        if not self.returns_history:
            return Decimal("0")

        # Get all portfolio returns
        all_returns = []
        for returns in self.returns_history.values():
            all_returns.extend(returns)

        if len(all_returns) < 30:  # Need sufficient data
            logger.warning("Insufficient data for VaR calculation")
            return portfolio_value * Decimal("0.05")  # Conservative 5%

        # Calculate portfolio returns (weighted average)
        # This is simplified - in reality would use position weights
        portfolio_returns = all_returns

        # Scale returns for time horizon
        scaled_returns = [r * np.sqrt(time_horizon_days) for r in portfolio_returns]

        # Calculate VaR percentile
        var_percentile = (1 - confidence_level) * 100
        var_return = np.percentile(scaled_returns, var_percentile)

        # Convert to monetary value
        var_value = abs(portfolio_value * Decimal(str(var_return)))

        return var_value

    async def calculate_correlation_matrix(self) -> Dict[str, Dict[str, float]]:
        """
        Calculate correlation matrix for all symbols

        Returns:
            Dictionary of correlation values
        """
        symbols = list(self.returns_history.keys())
        if len(symbols) < 2:
            return {}

        # Create returns DataFrame
        df_data = {}
        min_length = min(len(self.returns_history[s]) for s in symbols)

        for symbol in symbols:
            df_data[symbol] = self.returns_history[symbol][-min_length:]

        df = pd.DataFrame(df_data)

        # Calculate correlation matrix
        corr_matrix = df.corr()

        # Convert to dictionary format
        result = {}
        for symbol1 in symbols:
            result[symbol1] = {}
            for symbol2 in symbols:
                result[symbol1][symbol2] = float(corr_matrix.loc[symbol1, symbol2])

        return result

    async def calculate_beta(
        self,
        symbol_returns: List[float],
        market_returns: List[float]
    ) -> float:
        """
        Calculate beta coefficient for a symbol relative to market

        Args:
            symbol_returns: Returns for the symbol
            market_returns: Market returns (e.g., BTC)

        Returns:
            Beta coefficient
        """
        if len(symbol_returns) != len(market_returns) or len(symbol_returns) < 2:
            return 1.0  # Default beta

        # Calculate covariance and variance
        covariance = np.cov(symbol_returns, market_returns)[0][1]
        market_variance = np.var(market_returns)

        if market_variance == 0:
            return 1.0

        beta = covariance / market_variance
        return float(beta)

    async def calculate_sharpe_ratio(
        self,
        returns: List[float],
        risk_free_rate: float = None
    ) -> float:
        """
        Calculate Sharpe ratio

        Args:
            returns: List of returns
            risk_free_rate: Annual risk-free rate (default 2%)

        Returns:
            Sharpe ratio
        """
        if risk_free_rate is None:
            risk_free_rate = self.risk_free_rate

        if not returns or len(returns) < 2:
            return 0.0

        # Convert annual rate to daily
        daily_rf_rate = risk_free_rate / 365

        # Calculate excess returns
        excess_returns = [r - daily_rf_rate for r in returns]

        # Calculate Sharpe ratio
        mean_excess = np.mean(excess_returns)
        std_excess = np.std(excess_returns)

        if std_excess == 0:
            return 0.0

        # Annualize
        sharpe = (mean_excess / std_excess) * np.sqrt(365)

        return float(sharpe)

    async def calculate_max_drawdown(
        self,
        portfolio_values: List[float]
    ) -> Decimal:
        """
        Calculate maximum drawdown

        Args:
            portfolio_values: List of portfolio values over time

        Returns:
            Maximum drawdown as percentage
        """
        if len(portfolio_values) < 2:
            return Decimal("0")

        # Calculate running maximum
        running_max = np.maximum.accumulate(portfolio_values)

        # Calculate drawdown
        drawdown = (portfolio_values - running_max) / running_max

        # Maximum drawdown
        max_dd = np.min(drawdown)

        return Decimal(str(abs(max_dd)))

    async def calculate_position_concentration(
        self,
        positions: List[PositionData]
    ) -> Dict[str, Decimal]:
        """
        Calculate position concentration metrics

        Args:
            positions: List of positions

        Returns:
            Dictionary with concentration metrics
        """
        total_value = sum(abs(p.size * p.current_price) for p in positions)

        if total_value == 0:
            return {}

        concentration = {}
        for pos in positions:
            position_value = abs(pos.size * pos.current_price)
            concentration[pos.symbol] = position_value / total_value

        return concentration

    async def calculate_portfolio_risk(
        self,
        positions: List[PositionData],
        portfolio_history: Optional[List[float]] = None
    ) -> RiskMetrics:
        """
        Calculate comprehensive portfolio risk metrics

        Args:
            positions: List of current positions
            portfolio_history: Historical portfolio values

        Returns:
            RiskMetrics object with all calculated metrics
        """
        # Calculate basic metrics
        total_value = sum(abs(p.size * p.current_price) for p in positions)
        total_pnl = sum(p.unrealized_pnl for p in positions)

        # Calculate VaR
        var_95 = await self.calculate_var(total_value, 0.95, 1)
        var_99 = await self.calculate_var(total_value, 0.99, 1)

        # Calculate correlation matrix
        correlation_matrix = await self.calculate_correlation_matrix()

        # Calculate beta values (using BTC as market proxy if available)
        beta_values = {}
        if "BTCUSDT" in self.returns_history and len(self.returns_history) > 1:
            market_returns = self.returns_history["BTCUSDT"]
            for symbol, returns in self.returns_history.items():
                if symbol != "BTCUSDT":
                    beta = await self.calculate_beta(returns, market_returns)
                    beta_values[symbol] = beta

        # Calculate position concentration
        concentration = await self.calculate_position_concentration(positions)

        # Calculate leverage and margin ratios
        total_margin = sum(p.margin_used for p in positions)
        leverage_ratio = float(total_value / total_margin) if total_margin > 0 else 0
        margin_ratio = float(total_margin / total_value) if total_value > 0 else 0

        # Calculate Sharpe ratio and max drawdown if history available
        sharpe_ratio = 0.0
        max_drawdown = Decimal("0")

        if portfolio_history and len(portfolio_history) > 1:
            # Calculate returns from portfolio history
            portfolio_returns = np.diff(portfolio_history) / portfolio_history[:-1]
            sharpe_ratio = await self.calculate_sharpe_ratio(portfolio_returns.tolist())
            max_drawdown = await self.calculate_max_drawdown(portfolio_history)

        return RiskMetrics(
            total_value=total_value,
            total_pnl=total_pnl,
            var_95_1d=var_95,
            var_99_1d=var_99,
            max_drawdown=max_drawdown,
            sharpe_ratio=sharpe_ratio,
            correlation_matrix=correlation_matrix,
            beta_values=beta_values,
            position_concentration=concentration,
            leverage_ratio=leverage_ratio,
            margin_ratio=margin_ratio
        )

    async def get_risk_report(self, risk_metrics: RiskMetrics) -> Dict[str, Any]:
        """
        Generate a formatted risk report

        Args:
            risk_metrics: Calculated risk metrics

        Returns:
            Formatted risk report
        """
        # Risk level assessment
        var_ratio = float(risk_metrics.var_95_1d / risk_metrics.total_value) if risk_metrics.total_value > 0 else 0
        if var_ratio < 0.02:
            risk_level = "LOW"
        elif var_ratio < 0.05:
            risk_level = "MEDIUM"
        else:
            risk_level = "HIGH"

        # Top concentrated positions
        sorted_concentration = sorted(
            risk_metrics.position_concentration.items(),
            key=lambda x: x[1],
            reverse=True
        )[:5]

        report = {
            "timestamp": datetime.utcnow().isoformat(),
            "portfolio_value": float(risk_metrics.total_value),
            "total_pnl": float(risk_metrics.total_pnl),
            "pnl_percentage": float(risk_metrics.total_pnl / risk_metrics.total_value * 100) if risk_metrics.total_value > 0 else 0,
            "risk_metrics": {
                "var_95_1d": float(risk_metrics.var_95_1d),
                "var_95_percentage": var_ratio * 100,
                "var_99_1d": float(risk_metrics.var_99_1d),
                "max_drawdown": float(risk_metrics.max_drawdown),
                "sharpe_ratio": risk_metrics.sharpe_ratio,
                "leverage_ratio": risk_metrics.leverage_ratio,
                "margin_ratio": risk_metrics.margin_ratio,
                "risk_level": risk_level,
            },
            "position_concentration": {
                symbol: {
                    "percentage": float(conc * 100),
                    "value": float(conc * risk_metrics.total_value)
                }
                for symbol, conc in sorted_concentration
            },
            "correlation_heatmap": risk_metrics.correlation_matrix,
            "beta_values": risk_metrics.beta_values,
        }

        return report

    def save_risk_data(self, filepath: str, risk_metrics: RiskMetrics):
        """Save risk metrics to file"""
        data = {
            "timestamp": datetime.utcnow().isoformat(),
            "total_value": float(risk_metrics.total_value),
            "total_pnl": float(risk_metrics.total_pnl),
            "var_95_1d": float(risk_metrics.var_95_1d),
            "var_99_1d": float(risk_metrics.var_99_1d),
            "max_drawdown": float(risk_metrics.max_drawdown),
            "sharpe_ratio": risk_metrics.sharpe_ratio,
            "leverage_ratio": risk_metrics.leverage_ratio,
            "margin_ratio": risk_metrics.margin_ratio,
            "correlation_matrix": risk_metrics.correlation_matrix,
            "beta_values": risk_metrics.beta_values,
            "position_concentration": {
                k: float(v) for k, v in risk_metrics.position_concentration.items()
            }
        }

        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)

        logger.info(f"Risk data saved to {filepath}")
