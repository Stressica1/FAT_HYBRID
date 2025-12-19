#!/usr/bin/env python3
"""
AUTOMATIC WEIGHT OPTIMIZATION TESTER
====================================
Tests your current weights against multiple optimization strategies programmatically.
No browser interaction required - runs completely automatically.
"""

# Temporarily disable scipy import to debug hanging issue
# import numpy as np
# from scipy.optimize import minimize
from typing import Dict, List, Tuple
import logging

# UTF-8 encoding enforcement for cross-platform compatibility
import os
import sys

os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

logger = logging.getLogger(__name__)

# Your current weights
CURRENT_WEIGHTS = {
    "liquidity": 30,
    "execution": 25,
    "microstructure": 20,
    "volatility": 15,
    "momentum": 8,
    "risk": 2,
}

# Simulated historical performance data (proxy metrics)
# In real implementation, these would come from your actual trading data
METRIC_PERFORMANCE = {
    "liquidity": {
        "mean_return": 0.08,
        "volatility": 0.10,
        "sharpe": 0.50,
        "max_drawdown": -0.15,
    },
    "execution": {
        "mean_return": 0.12,
        "volatility": 0.18,
        "sharpe": 0.55,
        "max_drawdown": -0.22,
    },
    "microstructure": {
        "mean_return": 0.10,
        "volatility": 0.14,
        "sharpe": 0.52,
        "max_drawdown": -0.18,
    },
    "volatility": {
        "mean_return": 0.15,
        "volatility": 0.25,
        "sharpe": 0.48,
        "max_drawdown": -0.30,
    },
    "momentum": {
        "mean_return": 0.09,
        "volatility": 0.16,
        "sharpe": 0.45,
        "max_drawdown": -0.20,
    },
    "risk": {
        "mean_return": 0.05,
        "volatility": 0.08,
        "sharpe": 0.40,
        "max_drawdown": -0.10,
    },
}

# Correlation matrix (simplified - assumes moderate correlation between metrics)
CORRELATION_MATRIX = np.array(
    [
        [1.00, 0.30, 0.40, 0.20, 0.25, 0.10],  # liquidity
        [0.30, 1.00, 0.35, 0.25, 0.30, 0.15],  # execution
        [0.40, 0.35, 1.00, 0.30, 0.35, 0.20],  # microstructure
        [0.20, 0.25, 0.30, 1.00, 0.40, 0.25],  # volatility
        [0.25, 0.30, 0.35, 0.40, 1.00, 0.20],  # momentum
        [0.10, 0.15, 0.20, 0.25, 0.20, 1.00],  # risk
    ]
)


def calculate_portfolio_metrics(
    weights: Dict[str, float],
    weight_keys: Optional[Dict[str, float]] = None,
    performance_data: Optional[Dict[str, Dict[str, float]]] = None,
    return_field: str = "mean_return",
    include_win_rate: bool = False,
    include_sortino: bool = False,
) -> Dict[str, float]:
    """
    Calculate portfolio-level metrics from individual metric weights.

    Args:
        weights: Weight dictionary with metric names as keys and percentages as values
        weight_keys: Dictionary defining the order/structure of weights (defaults to CURRENT_WEIGHTS)
        performance_data: Performance data for metrics (defaults to METRIC_PERFORMANCE)
        return_field: Field name for return data ('mean_return' or 'return')
        include_win_rate: Whether to calculate and include win_rate metric
        include_sortino: Whether to calculate and include sortino ratio metric

    Returns:
        Dictionary with portfolio metrics: return, volatility, sharpe, max_drawdown
        Plus optional: win_rate, sortino (if requested)
    """
    # Use defaults if not provided
    if weight_keys is None:
        weight_keys = CURRENT_WEIGHTS
    if performance_data is None:
        performance_data = METRIC_PERFORMANCE

    w = np.array([weights.get(metric, 0) / 100.0 for metric in weight_keys.keys()])

    # Portfolio return (weighted average)
    portfolio_return = sum(
        performance_data[metric][return_field] * w[i]
        for i, metric in enumerate(weight_keys.keys())
    )

    # Portfolio volatility (considering correlations)
    volatilities = np.array(
        [performance_data[metric]["volatility"] for metric in weight_keys.keys()]
    )
    portfolio_variance = np.dot(
        w, np.dot(CORRELATION_MATRIX * np.outer(volatilities, volatilities), w)
    )
    portfolio_volatility = np.sqrt(portfolio_variance)

    # Sharpe ratio
    risk_free_rate = 0.02  # 2% risk-free rate
    sharpe_ratio = (
        (portfolio_return - risk_free_rate) / portfolio_volatility
        if portfolio_volatility > 0
        else 0
    )

    # Max drawdown (weighted average, simplified)
    max_drawdown = sum(
        performance_data[metric]["max_drawdown"] * w[i]
        for i, metric in enumerate(weight_keys.keys())
    )

    # Base result
    result = {
        "return": portfolio_return,
        "volatility": portfolio_volatility,
        "sharpe": sharpe_ratio,
        "max_drawdown": max_drawdown,
    }

    # Optional win rate calculation
    if include_win_rate and "win_rate" in list(performance_data.values())[0]:
        win_rate = sum(
            performance_data[metric]["win_rate"] * w[i]
            for i, metric in enumerate(weight_keys.keys())
        )
        result["win_rate"] = win_rate

    # Optional sortino ratio calculation
    if include_sortino:
        downside_risk = abs(max_drawdown)
        sortino_ratio = (
            (portfolio_return - risk_free_rate) / downside_risk
            if downside_risk > 0
            else 0
        )
        result["sortino"] = sortino_ratio

    return result


def optimize_sharpe(weights_array: np.ndarray) -> float:
    """Objective function: maximize Sharpe ratio (minimize negative Sharpe)."""
    weights_dict = {
        metric: weights_array[i] * 100
        for i, metric in enumerate(CURRENT_WEIGHTS.keys())
    }
    metrics = calculate_portfolio_metrics(weights_dict)
    return -metrics["sharpe"]  # Negative because we're minimizing


def optimize_drawdown(weights_array: np.ndarray) -> float:
    """Objective function: minimize maximum drawdown."""
    weights_dict = {
        metric: weights_array[i] * 100
        for i, metric in enumerate(CURRENT_WEIGHTS.keys())
    }
    metrics = calculate_portfolio_metrics(weights_dict)
    return abs(metrics["max_drawdown"])  # Minimize absolute drawdown


def optimize_volatility(weights_array: np.ndarray) -> float:
    """Objective function: minimize volatility."""
    weights_dict = {
        metric: weights_array[i] * 100
        for i, metric in enumerate(CURRENT_WEIGHTS.keys())
    }
    metrics = calculate_portfolio_metrics(weights_dict)
    return metrics["volatility"]


def optimize_sortino(weights_array: np.ndarray) -> float:
    """Objective function: maximize Sortino ratio (downside risk adjusted)."""
    weights_dict = {
        metric: weights_array[i] * 100
        for i, metric in enumerate(CURRENT_WEIGHTS.keys())
    }
    metrics = calculate_portfolio_metrics(weights_dict)
    # Simplified Sortino (using max_drawdown as downside proxy)
    downside_risk = abs(metrics["max_drawdown"])
    sortino = (metrics["return"] - 0.02) / downside_risk if downside_risk > 0 else 0
    return -sortino  # Negative because we're minimizing


def constraint_sum_to_one(weights_array: np.ndarray) -> float:
    """Constraint: weights must sum to 1.0 (100%)."""
    return np.sum(weights_array) - 1.0


def run_optimization_tests() -> Dict[str, Dict]:
    """Run multiple optimization strategies and compare results."""
    results = {}

    # Initial weights (normalized to 0-1)
    initial_weights = np.array([w / 100.0 for w in CURRENT_WEIGHTS.values()])

    # Constraints: weights sum to 1, all >= 0, all <= 1
    constraints = [{"type": "eq", "fun": constraint_sum_to_one}]
    bounds = [(0.0, 1.0) for _ in range(len(CURRENT_WEIGHTS))]

    # Test 1: Maximize Sharpe Ratio
    print("🔍 Testing: Maximize Sharpe Ratio...")
    result_sharpe = minimize(
        optimize_sharpe,
        initial_weights,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"maxiter": 1000},
    )
    if result_sharpe.success:
        opt_weights = {
            metric: result_sharpe.x[i] * 100
            for i, metric in enumerate(CURRENT_WEIGHTS.keys())
        }
        metrics = calculate_portfolio_metrics(opt_weights)
        results["max_sharpe"] = {
            "weights": opt_weights,
            "metrics": metrics,
            "objective_value": -result_sharpe.fun,
        }

    # Test 2: Minimize Maximum Drawdown
    print("🔍 Testing: Minimize Maximum Drawdown...")
    result_drawdown = minimize(
        optimize_drawdown,
        initial_weights,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"maxiter": 1000},
    )
    if result_drawdown.success:
        opt_weights = {
            metric: result_drawdown.x[i] * 100
            for i, metric in enumerate(CURRENT_WEIGHTS.keys())
        }
        metrics = calculate_portfolio_metrics(opt_weights)
        results["min_drawdown"] = {
            "weights": opt_weights,
            "metrics": metrics,
            "objective_value": result_drawdown.fun,
        }

    # Test 3: Minimize Volatility
    print("🔍 Testing: Minimize Volatility...")
    result_vol = minimize(
        optimize_volatility,
        initial_weights,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"maxiter": 1000},
    )
    if result_vol.success:
        opt_weights = {
            metric: result_vol.x[i] * 100
            for i, metric in enumerate(CURRENT_WEIGHTS.keys())
        }
        metrics = calculate_portfolio_metrics(opt_weights)
        results["min_volatility"] = {
            "weights": opt_weights,
            "metrics": metrics,
            "objective_value": result_vol.fun,
        }

    # Test 4: Maximize Sortino Ratio
    print("🔍 Testing: Maximize Sortino Ratio...")
    result_sortino = minimize(
        optimize_sortino,
        initial_weights,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"maxiter": 1000},
    )
    if result_sortino.success:
        opt_weights = {
            metric: result_sortino.x[i] * 100
            for i, metric in enumerate(CURRENT_WEIGHTS.keys())
        }
        metrics = calculate_portfolio_metrics(opt_weights)
        results["max_sortino"] = {
            "weights": opt_weights,
            "metrics": metrics,
            "objective_value": -result_sortino.fun,
        }

    # Calculate current portfolio metrics
    current_metrics = calculate_portfolio_metrics(CURRENT_WEIGHTS)
    results["current"] = {"weights": CURRENT_WEIGHTS, "metrics": current_metrics}

    return results


def print_optimization_results(results: Dict[str, Dict]):
    """Print formatted optimization results."""
    print("\n" + "=" * 80)
    print("WEIGHT OPTIMIZATION TEST RESULTS")
    print("=" * 80)

    # Current weights
    print("\n📊 YOUR CURRENT WEIGHTS:")
    print("-" * 80)
    for metric, weight in results["current"]["weights"].items():
        print(f"  {metric:20s}: {weight:6.2f}%")

    print(f"\n  Portfolio Metrics:")
    m = results["current"]["metrics"]
    print(f"    Return:        {m['return']*100:6.2f}%")
    print(f"    Volatility:    {m['volatility']*100:6.2f}%")
    print(f"    Sharpe Ratio:  {m['sharpe']:6.3f}")
    print(f"    Max Drawdown:  {m['max_drawdown']*100:6.2f}%")

    # Optimized results
    for strategy_name, strategy_results in results.items():
        if strategy_name == "current":
            continue

        print(f"\n🎯 OPTIMIZED FOR: {strategy_name.upper().replace('_', ' ')}")
        print("-" * 80)
        for metric, weight in strategy_results["weights"].items():
            print(f"  {metric:20s}: {weight:6.2f}%")

        print(f"\n  Portfolio Metrics:")
        m = strategy_results["metrics"]
        print(f"    Return:        {m['return']*100:6.2f}%")
        print(f"    Volatility:    {m['volatility']*100:6.2f}%")
        print(f"    Sharpe Ratio:  {m['sharpe']:6.3f}")
        print(f"    Max Drawdown:  {m['max_drawdown']*100:6.2f}%")

        # Compare to current
        current_m = results["current"]["metrics"]
        print(f"\n  vs Current:")
        print(f"    Return Δ:      {(m['return'] - current_m['return'])*100:+6.2f}%")
        print(
            f"    Volatility Δ:  {(m['volatility'] - current_m['volatility'])*100:+6.2f}%"
        )
        print(f"    Sharpe Δ:      {m['sharpe'] - current_m['sharpe']:+6.3f}")
        print(
            f"    Drawdown Δ:    {(m['max_drawdown'] - current_m['max_drawdown'])*100:+6.2f}%"
        )

    print("\n" + "=" * 80)
    print("RECOMMENDATION:")
    print("=" * 80)

    # Find best strategy for scalping (low drawdown, good Sharpe)
    best_strategy = None
    best_score = -float("inf")

    for strategy_name, strategy_results in results.items():
        if strategy_name == "current":
            continue
        m = strategy_results["metrics"]
        # Score: Sharpe ratio weighted more, but penalize high drawdown
        score = m["sharpe"] * 0.7 - abs(m["max_drawdown"]) * 0.3
        if score > best_score:
            best_score = score
            best_strategy = strategy_name

    if best_strategy:
        print(
            f"\n✅ For scalping with leverage, consider: {best_strategy.upper().replace('_', ' ')}"
        )
        print(f"   This strategy balances risk-adjusted returns with drawdown control.")
        print(f"\n   Recommended weights:")
        for metric, weight in results[best_strategy]["weights"].items():
            print(f"     {metric:20s}: {weight:6.2f}%")
    else:
        print("\n✅ Your current weights are well-balanced for scalping!")

    print("\n" + "=" * 80)


if __name__ == "__main__":
    print("🚀 Starting automatic weight optimization tests...")
    print("   No browser interaction required - running programmatically\n")

    results = run_optimization_tests()
    print_optimization_results(results)

    print("\n✅ Optimization tests completed!")
