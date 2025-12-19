#!/usr/bin/env python3
"""
Advanced Quantitative Finance Methods - Part 2
==============================================

This module completes the implementation of 10 sophisticated quantitative
finance methods with the remaining 5 methods:

6. High-Frequency Factor Models - Statistical arbitrage factors within grid framework
7. Optimal Stopping Theory - When to exit grid positions based on mathematical optimality
8. Information Theory Entropy Measures - Market uncertainty quantification for position sizing
9. Game Theory Strategic Interaction - Modeling other market participants' behavior
10. Integrated Analysis Framework - Combining all methods for comprehensive trading decisions

Continues from advanced_quantitative_methods.py
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple, Any, Union
from dataclasses import dataclass
from scipy import stats, optimize, integrate
from scipy.stats import entropy, gaussian_kde
import logging
from datetime import datetime, timedelta
import warnings

warnings.filterwarnings("ignore")

logger = logging.getLogger(__name__)

from .advanced_quantitative_methods import QuantitativeAnalysisResult


class HighFrequencyFactorModeler:
    """
    METHOD 7: High-Frequency Factor Models

    Implements statistical arbitrage factors within the grid trading framework
    using high-frequency market microstructure data.
    """

    def __init__(self, lookback_period: int = 100, n_factors: int = 5):
        self.lookback_period = lookback_period
        self.n_factors = n_factors
        self.factor_loadings = None
        self.factor_returns = None

    def calculate_microstructure_factors(
        self,
        price_data: np.ndarray,
        volume_data: np.ndarray,
        orderbook_data: Optional[Dict] = None,
    ) -> Dict[str, np.ndarray]:
        """Calculate high-frequency market microstructure factors"""

        try:
            factors = {}

            # Factor 1: Price Momentum Factor
            returns = np.diff(np.log(price_data))
            momentum_factor = pd.Series(returns).rolling(window=20).mean().fillna(0)
            factors["momentum"] = momentum_factor.values

            # Factor 2: Mean Reversion Factor
            short_ma = pd.Series(price_data).rolling(window=5).mean()
            long_ma = pd.Series(price_data).rolling(window=20).mean()
            mean_reversion_factor = (short_ma - long_ma) / long_ma
            factors["mean_reversion"] = mean_reversion_factor.fillna(0).values

            # Factor 3: Volume Pressure Factor
            volume_ma = pd.Series(volume_data).rolling(window=20).mean()
            volume_pressure = volume_data / volume_ma - 1
            factors["volume_pressure"] = volume_pressure.fillna(0).values

            # Factor 4: Volatility Risk Factor
            volatility_factor = pd.Series(returns).rolling(window=10).std().fillna(0)
            factors["volatility_risk"] = volatility_factor.values

            # Factor 5: Liquidity Factor (if orderbook data available)
            if orderbook_data and "bids" in orderbook_data and "asks" in orderbook_data:
                bid_prices = [bid[0] for bid in orderbook_data["bids"][:5]]
                ask_prices = [ask[0] for ask in orderbook_data["asks"][:5]]
                spread = np.mean(ask_prices) - np.mean(bid_prices)
                mid_price = (np.mean(ask_prices) + np.mean(bid_prices)) / 2
                liquidity_factor = (
                    -spread / mid_price
                )  # Negative because tighter spread = better liquidity
                factors["liquidity"] = np.full(len(price_data), liquidity_factor)
            else:
                factors["liquidity"] = np.zeros(len(price_data))

            return factors

        except Exception as e:
            logger.error(f"Factor calculation failed: {e}")
            return {}

    def perform_factor_analysis(
        self,
        price_data: np.ndarray,
        volume_data: np.ndarray,
        orderbook_data: Optional[Dict] = None,
    ) -> QuantitativeAnalysisResult:
        """Perform comprehensive factor analysis for grid trading"""

        try:
            if len(price_data) < self.lookback_period:
                return QuantitativeAnalysisResult(
                    method_name="High-Frequency Factor Models",
                    signal_strength=0.0,
                    confidence=0.0,
                    recommendations=["Insufficient data for factor analysis"],
                    metrics={"error": "insufficient_data"},
                    timestamp=datetime.now().timestamp(),
                )

            # Calculate factors
            factors = self.calculate_microstructure_factors(
                price_data, volume_data, orderbook_data
            )

            if not factors:
                return QuantitativeAnalysisResult(
                    method_name="High-Frequency Factor Models",
                    signal_strength=0.0,
                    confidence=0.0,
                    recommendations=["Factor calculation failed"],
                    metrics={"error": "factor_calculation_failed"},
                    timestamp=datetime.now().timestamp(),
                )

            # Calculate factor z-scores
            factor_zscores = {}
            for name, values in factors.items():
                if len(values) > 0 and np.std(values) > 0:
                    factor_zscores[name] = (values[-1] - np.mean(values)) / np.std(
                        values
                    )
                else:
                    factor_zscores[name] = 0.0

            # Calculate composite factor signal
            momentum_signal = factor_zscores.get("momentum", 0.0)
            mean_reversion_signal = -factor_zscores.get(
                "mean_reversion", 0.0
            )  # Invert for contrarian
            volume_signal = factor_zscores.get("volume_pressure", 0.0)
            volatility_signal = -factor_zscores.get(
                "volatility_risk", 0.0
            )  # Invert (lower vol = better)
            liquidity_signal = factor_zscores.get("liquidity", 0.0)

            # Weighted composite signal
            composite_signal = (
                0.3 * momentum_signal
                + 0.25 * mean_reversion_signal
                + 0.2 * volume_signal
                + 0.15 * volatility_signal
                + 0.1 * liquidity_signal
            )

            # Normalize to 0-1
            signal_strength = max(min((composite_signal + 2) / 4, 1.0), 0.0)

            # Generate recommendations
            recommendations = []
            if abs(momentum_signal) > 1.0:
                recommendations.append(f"Strong momentum signal: {momentum_signal:.2f}")
            if abs(mean_reversion_signal) > 1.0:
                recommendations.append(
                    f"Mean reversion opportunity: {mean_reversion_signal:.2f}"
                )
            if abs(volume_signal) > 1.0:
                recommendations.append(f"Volume pressure detected: {volume_signal:.2f}")
            if liquidity_signal > 0.5:
                recommendations.append(
                    f"Favorable liquidity conditions: {liquidity_signal:.2f}"
                )

            if not recommendations:
                recommendations.append(
                    "Neutral factor signals - monitor market conditions"
                )

            return QuantitativeAnalysisResult(
                method_name="High-Frequency Factor Models",
                signal_strength=signal_strength,
                confidence=0.8,
                recommendations=recommendations,
                metrics={
                    "composite_signal": composite_signal,
                    "momentum_zscore": momentum_signal,
                    "mean_reversion_zscore": mean_reversion_signal,
                    "volume_zscore": volume_signal,
                    "volatility_zscore": volatility_signal,
                    "liquidity_zscore": liquidity_signal,
                },
                timestamp=datetime.now().timestamp(),
            )

        except Exception as e:
            logger.error(f"High-frequency factor analysis failed: {e}")
            return QuantitativeAnalysisResult(
                method_name="High-Frequency Factor Models",
                signal_strength=0.0,
                confidence=0.0,
                recommendations=[f"Error: {str(e)}"],
                metrics={"error": str(e)},
                timestamp=datetime.now().timestamp(),
            )


class OptimalStoppingAnalyzer:
    """
    METHOD 8: Optimal Stopping Theory

    Determines when to exit grid positions based on mathematical optimality
    using optimal stopping theory and dynamic programming.
    """

    def __init__(self, transaction_cost: float = 0.001, discount_factor: float = 0.95):
        self.transaction_cost = transaction_cost
        self.discount_factor = discount_factor

    def solve_optimal_stopping(
        self, price_process: np.ndarray, position_value: float, time_horizon: int = 50
    ) -> Dict[str, Any]:
        """
        Solve optimal stopping problem using dynamic programming

        Finds the optimal time to exit a position to maximize expected value
        considering transaction costs and time discounting.
        """

        try:
            n_steps = min(len(price_process), time_horizon)
            if n_steps < 10:
                return {
                    "optimal_exit_time": n_steps - 1,
                    "optimal_value": position_value,
                }

            # Initialize value function
            value_function = np.zeros(n_steps)
            stopping_region = np.zeros(n_steps, dtype=bool)

            # Calculate returns and volatility
            returns = np.diff(np.log(price_process[:n_steps]))
            volatility = np.std(returns) if len(returns) > 0 else 0.01
            drift = np.mean(returns) if len(returns) > 0 else 0.0

            # Backward induction for optimal stopping
            value_function[-1] = position_value  # Terminal value

            for t in range(n_steps - 2, -1, -1):
                # Continuation value (expected value if we continue)
                if t < n_steps - 1:
                    # Simple expectation using drift and volatility
                    expected_future_value = value_function[t + 1] * (1 + drift)
                    continuation_value = expected_future_value * self.discount_factor
                else:
                    continuation_value = position_value

                # Stopping value (value if we exit now)
                # Account for transaction costs
                current_price = price_process[t]
                price_change = (current_price - price_process[0]) / price_process[0]
                stopping_value = (
                    position_value * (1 + price_change) * (1 - self.transaction_cost)
                )

                # Optimal value is the maximum of continuation and stopping
                if stopping_value > continuation_value:
                    value_function[t] = stopping_value
                    stopping_region[t] = True
                else:
                    value_function[t] = continuation_value
                    stopping_region[t] = False

            # Find optimal stopping time (first time in stopping region)
            if np.any(stopping_region):
                optimal_exit_time = np.argmax(stopping_region)
                optimal_value = value_function[optimal_exit_time]
            else:
                optimal_exit_time = n_steps - 1
                optimal_value = value_function[-1]

            return {
                "optimal_exit_time": optimal_exit_time,
                "optimal_value": optimal_value,
                "value_function": value_function,
                "stopping_region": stopping_region,
                "expected_improvement": (optimal_value - position_value)
                / position_value,
            }

        except Exception as e:
            logger.error(f"Optimal stopping solution failed: {e}")
            return {
                "optimal_exit_time": 0,
                "optimal_value": position_value,
                "error": str(e),
            }

    def get_exit_recommendation(
        self,
        price_history: np.ndarray,
        current_position_value: float,
        time_in_position: int,
    ) -> QuantitativeAnalysisResult:
        """Get optimal exit recommendation using stopping theory"""

        try:
            # Solve optimal stopping problem
            solution = self.solve_optimal_stopping(
                price_history, current_position_value
            )

            optimal_exit_time = solution.get("optimal_exit_time", 0)
            optimal_value = solution.get("optimal_value", current_position_value)
            expected_improvement = solution.get("expected_improvement", 0.0)

            # Determine if should exit now
            should_exit = time_in_position >= optimal_exit_time

            # Calculate signal strength
            if expected_improvement > 0.01:
                signal_strength = min(expected_improvement * 10, 1.0)
            elif expected_improvement < -0.01:
                signal_strength = max(expected_improvement * 10, -1.0)
            else:
                signal_strength = 0.5

            # Generate recommendations
            recommendations = []
            if should_exit:
                recommendations.append(
                    f"EXIT NOW: Optimal exit time reached ({optimal_exit_time})"
                )
                recommendations.append(
                    f"Expected improvement: {expected_improvement:.2%}"
                )
            else:
                recommendations.append(
                    f"HOLD: Optimal exit time is {optimal_exit_time - time_in_position} periods away"
                )
                recommendations.append(
                    f"Expected improvement if held: {expected_improvement:.2%}"
                )

            if abs(expected_improvement) > 0.05:
                recommendations.append(
                    f"Strong signal: {expected_improvement:.2%} expected improvement"
                )

            return QuantitativeAnalysisResult(
                method_name="Optimal Stopping Theory",
                signal_strength=abs(signal_strength),
                confidence=0.75,
                recommendations=recommendations,
                metrics={
                    "optimal_exit_time": optimal_exit_time,
                    "optimal_value": optimal_value,
                    "expected_improvement": expected_improvement,
                    "should_exit": should_exit,
                    "time_in_position": time_in_position,
                },
                timestamp=datetime.now().timestamp(),
            )

        except Exception as e:
            logger.error(f"Optimal stopping analysis failed: {e}")
            return QuantitativeAnalysisResult(
                method_name="Optimal Stopping Theory",
                signal_strength=0.0,
                confidence=0.0,
                recommendations=[f"Error: {str(e)}"],
                metrics={"error": str(e)},
                timestamp=datetime.now().timestamp(),
            )


class InformationTheoryAnalyzer:
    """
    METHOD 9: Information Theory Entropy Measures

    Quantifies market uncertainty using entropy measures for optimal position sizing.
    """

    def __init__(self):
        self.entropy_history = []

    def calculate_shannon_entropy(self, data: np.ndarray, n_bins: int = 50) -> float:
        """Calculate Shannon entropy of data distribution"""

        try:
            # Create histogram
            hist, bin_edges = np.histogram(data, bins=n_bins, density=True)

            # Remove zero probabilities
            hist = hist[hist > 0]

            # Calculate Shannon entropy
            shannon_entropy = -np.sum(hist * np.log2(hist))

            return shannon_entropy

        except Exception as e:
            logger.error(f"Shannon entropy calculation failed: {e}")
            return 0.0

    def calculate_mutual_information(
        self, x: np.ndarray, y: np.ndarray, n_bins: int = 20
    ) -> float:
        """Calculate mutual information between two variables"""

        try:
            # Create 2D histogram
            hist_2d, x_edges, y_edges = np.histogram2d(x, y, bins=n_bins)

            # Calculate joint and marginal probabilities
            p_xy = hist_2d / np.sum(hist_2d)
            p_x = np.sum(p_xy, axis=1)
            p_y = np.sum(p_xy, axis=0)

            # Remove zero probabilities
            mask = p_xy > 0
            p_xy = p_xy[mask]
            p_x = p_x[np.sum(p_xy > 0, axis=0) > 0]
            p_y = p_y[np.sum(p_xy > 0, axis=1) > 0]

            # Calculate mutual information
            mutual_info = 0.0
            for i, p_xy_i in enumerate(p_xy):
                p_x_i = p_x[i // n_bins]
                p_y_i = p_y[i % n_bins]
                if p_xy_i > 0 and p_x_i > 0 and p_y_i > 0:
                    mutual_info += p_xy_i * np.log2(p_xy_i / (p_x_i * p_y_i))

            return mutual_info

        except Exception as e:
            logger.error(f"Mutual information calculation failed: {e}")
            return 0.0

    def calculate_approximate_entropy(
        self, data: np.ndarray, m: int = 2, r: float = 0.2
    ) -> float:
        """Calculate approximate entropy for time series complexity"""

        try:
            N = len(data)
            if N < m + 1:
                return 0.0

            # Standard deviation for tolerance
            std_data = np.std(data)
            if std_data == 0:
                return 0.0

            tolerance = r * std_data

            # Create patterns of length m and m+1
            def _phi(m_val):
                patterns = []
                for i in range(N - m_val + 1):
                    pattern = data[i : i + m_val]
                    patterns.append(pattern)

                # Calculate similarity count
                similarity_count = 0
                for i, pattern_i in enumerate(patterns):
                    for j, pattern_j in enumerate(patterns):
                        if np.max(np.abs(pattern_i - pattern_j)) <= tolerance:
                            similarity_count += 1

                if similarity_count == 0:
                    return 0.0

                return np.log(similarity_count / (N - m_val + 1))

            # Calculate approximate entropy
            apen = _phi(m) - _phi(m + 1)

            return apen

        except Exception as e:
            logger.error(f"Approximate entropy calculation failed: {e}")
            return 0.0

    def get_uncertainty_analysis(
        self, price_data: np.ndarray, volume_data: np.ndarray
    ) -> QuantitativeAnalysisResult:
        """Analyze market uncertainty using information theory measures"""

        try:
            if len(price_data) < 20:
                return QuantitativeAnalysisResult(
                    method_name="Information Theory Entropy Measures",
                    signal_strength=0.0,
                    confidence=0.0,
                    recommendations=["Insufficient data for entropy analysis"],
                    metrics={"error": "insufficient_data"},
                    timestamp=datetime.now().timestamp(),
                )

            # Calculate returns
            returns = np.diff(np.log(price_data))

            # Calculate entropy measures
            price_entropy = self.calculate_shannon_entropy(price_data)
            return_entropy = self.calculate_shannon_entropy(returns)
            volume_entropy = self.calculate_shannon_entropy(volume_data)

            # Calculate mutual information between price and volume
            price_volume_mi = self.calculate_mutual_information(price_data, volume_data)

            # Calculate approximate entropy for complexity
            approx_entropy = self.calculate_approximate_entropy(price_data)

            # Store entropy history
            current_entropy = return_entropy
            self.entropy_history.append(current_entropy)
            if len(self.entropy_history) > 100:
                self.entropy_history = self.entropy_history[-100:]

            # Calculate entropy trend
            if len(self.entropy_history) > 5:
                recent_entropy = self.entropy_history[-5:]
                entropy_trend = np.polyfit(range(5), recent_entropy, 1)[0]
            else:
                entropy_trend = 0.0

            # Determine uncertainty level
            if return_entropy > 5.0:
                uncertainty_level = "High"
                signal_strength = 0.8
            elif return_entropy > 3.0:
                uncertainty_level = "Medium"
                signal_strength = 0.5
            else:
                uncertainty_level = "Low"
                signal_strength = 0.2

            # Position sizing recommendation based on uncertainty
            if uncertainty_level == "High":
                position_size_factor = 0.5  # Reduce position size in high uncertainty
            elif uncertainty_level == "Medium":
                position_size_factor = 0.75
            else:
                position_size_factor = 1.0

            return QuantitativeAnalysisResult(
                method_name="Information Theory Entropy Measures",
                signal_strength=signal_strength,
                confidence=0.7,
                recommendations=[
                    f"Market uncertainty: {uncertainty_level}",
                    f"Return entropy: {return_entropy:.3f}",
                    f"Price-volume mutual information: {price_volume_mi:.3f}",
                    f"Position size factor: {position_size_factor:.2f}",
                    f"Entropy trend: {'increasing' if entropy_trend > 0 else 'decreasing'}",
                ],
                metrics={
                    "price_entropy": price_entropy,
                    "return_entropy": return_entropy,
                    "volume_entropy": volume_entropy,
                    "price_volume_mi": price_volume_mi,
                    "approximate_entropy": approx_entropy,
                    "uncertainty_level": uncertainty_level,
                    "position_size_factor": position_size_factor,
                    "entropy_trend": entropy_trend,
                },
                timestamp=datetime.now().timestamp(),
            )

        except Exception as e:
            logger.error(f"Information theory analysis failed: {e}")
            return QuantitativeAnalysisResult(
                method_name="Information Theory Entropy Measures",
                signal_strength=0.0,
                confidence=0.0,
                recommendations=[f"Error: {str(e)}"],
                metrics={"error": str(e)},
                timestamp=datetime.now().timestamp(),
            )


class GameTheoryAnalyzer:
    """
    METHOD 10: Game Theory Strategic Interaction

    Models other market participants' behavior using game theory
    for strategic trading decisions.
    """

    def __init__(self):
        # Institutional players only - no retail
        self.player_types = ["institutional", "market_maker", "arbitrageur"]
        self.strategy_payoffs = None

    def estimate_player_distribution(
        self, volume_data: np.ndarray, trade_sizes: np.ndarray
    ) -> Dict[str, float]:
        """Estimate distribution of player types in the market"""

        try:
            # Simple heuristic classification based on trade sizes
            large_trades = trade_sizes > np.percentile(trade_sizes, 90)
            small_trades = trade_sizes < np.percentile(trade_sizes, 50)
            medium_trades = ~large_trades & ~small_trades

            # Estimate player distribution (institutional players only)
            total_trades = len(trade_sizes)
            institutional_share = np.sum(large_trades) / total_trades
            market_maker_share = (
                (total_trades - np.sum(large_trades)) / total_trades * 0.7
            )
            arbitrageur_share = (
                (total_trades - np.sum(large_trades)) / total_trades * 0.3
            )

            return {
                "institutional": institutional_share,
                "market_maker": market_maker_share,
                "arbitrageur": arbitrageur_share,
            }

        except Exception as e:
            logger.error(f"Player distribution estimation failed: {e}")
            return {player: 0.25 for player in self.player_types}

    def calculate_nash_equilibrium(
        self, player_distribution: Dict[str, float]
    ) -> Dict[str, Any]:
        """Calculate Nash equilibrium for trading strategies"""

        try:
            # Simplified game: each player can choose 'aggressive', 'neutral', or 'passive'
            strategies = ["aggressive", "neutral", "passive"]

            # Payoff matrix (simplified)
            # Rows: our strategy, Columns: market condition
            payoffs = {
                "aggressive": {"bullish": 0.8, "neutral": 0.2, "bearish": -0.6},
                "neutral": {"bullish": 0.3, "neutral": 0.1, "bearish": -0.1},
                "passive": {"bullish": 0.1, "neutral": 0.05, "bearish": 0.0},
            }

            # Estimate market condition based on player distribution
            institutional_weight = player_distribution.get("institutional", 0.25)

            if institutional_weight > 0.4:
                market_condition = "bullish"  # Institutions driving market up
            else:
                market_condition = "bearish"  # Mixed signals, potential downturn

            # Find best response to market condition
            best_strategy = max(strategies, key=lambda s: payoffs[s][market_condition])
            best_payoff = payoffs[best_strategy][market_condition]

            # Calculate equilibrium mixed strategy (simplified)
            equilibrium_strategy = {
                "aggressive": 0.3 if market_condition == "bullish" else 0.1,
                "neutral": 0.4,
                "passive": 0.3 if market_condition == "bearish" else 0.3,
            }

            return {
                "market_condition": market_condition,
                "best_strategy": best_strategy,
                "best_payoff": best_payoff,
                "equilibrium_strategy": equilibrium_strategy,
                "player_distribution": player_distribution,
            }

        except Exception as e:
            logger.error(f"Nash equilibrium calculation failed: {e}")
            return {"error": str(e)}

    def get_strategic_recommendations(
        self, volume_data: np.ndarray, trade_sizes: np.ndarray, price_trend: float
    ) -> QuantitativeAnalysisResult:
        """Get strategic recommendations using game theory analysis"""

        try:
            # Estimate player distribution
            player_distribution = self.estimate_player_distribution(
                volume_data, trade_sizes
            )

            # Calculate Nash equilibrium
            equilibrium = self.calculate_nash_equilibrium(player_distribution)

            market_condition = equilibrium.get("market_condition", "neutral")
            best_strategy = equilibrium.get("best_strategy", "neutral")
            best_payoff = equilibrium.get("best_payoff", 0.0)

            # Calculate signal strength based on payoff
            signal_strength = max(min((best_payoff + 1) / 2, 1.0), 0.0)

            # Generate strategic recommendations
            recommendations = []
            recommendations.append(f"Market condition: {market_condition}")
            recommendations.append(f"Optimal strategy: {best_strategy}")
            recommendations.append(f"Expected payoff: {best_payoff:.3f}")

            # Player-specific recommendations
            institutional_share = player_distribution.get("institutional", 0.25)
            if institutional_share > 0.4:
                recommendations.append(
                    "High institutional activity - follow institutional flow"
                )
            elif institutional_share < 0.2:
                recommendations.append(
                    "Low institutional activity - mixed market dynamics"
                )

            # Strategy-specific advice
            if best_strategy == "aggressive":
                recommendations.append(
                    "Consider larger position sizes and tighter spreads"
                )
            elif best_strategy == "neutral":
                recommendations.append(
                    "Maintain current position sizing and grid parameters"
                )
            elif best_strategy == "passive":
                recommendations.append("Reduce position sizes and widen spreads")

            return QuantitativeAnalysisResult(
                method_name="Game Theory Strategic Interaction",
                signal_strength=signal_strength,
                confidence=0.65,
                recommendations=recommendations,
                metrics={
                    "market_condition": market_condition,
                    "best_strategy": best_strategy,
                    "best_payoff": best_payoff,
                    "player_distribution": player_distribution,
                    "price_trend": price_trend,
                },
                timestamp=datetime.now().timestamp(),
            )

        except Exception as e:
            logger.error(f"Game theory analysis failed: {e}")
            return QuantitativeAnalysisResult(
                method_name="Game Theory Strategic Interaction",
                signal_strength=0.0,
                confidence=0.0,
                recommendations=[f"Error: {str(e)}"],
                metrics={"error": str(e)},
                timestamp=datetime.now().timestamp(),
            )


class IntegratedQuantitativeAnalyzer:
    """
    METHOD 10+: Integrated Analysis Framework

    Combines all 10 quantitative methods for comprehensive trading decisions
    with weighted signal aggregation and confidence calibration.
    """

    def __init__(self):
        # Initialize all method analyzers
        from .advanced_quantitative_methods import (
            StochasticControlOptimizer,
            ReinforcementLearningOptimizer,
            NeuralNetworkRegimeClassifier,
            MonteCarloOptionPricer,
            LevyProcessModeler,
        )

        self.stochastic_control = StochasticControlOptimizer()
        self.rl_optimizer = ReinforcementLearningOptimizer()
        self.nn_classifier = NeuralNetworkRegimeClassifier()
        self.mc_pricer = MonteCarloOptionPricer()
        self.levy_modeler = LevyProcessModeler()
        self.hf_factor_modeler = HighFrequencyFactorModeler()
        self.optimal_stopping = OptimalStoppingAnalyzer()
        self.info_theory = InformationTheoryAnalyzer()
        self.game_theory = GameTheoryAnalyzer()

        # Method weights (can be adjusted based on performance)
        self.method_weights = {
            "Stochastic Control": 0.15,
            "Reinforcement Learning": 0.10,
            "Neural Network Classification": 0.10,
            "Monte Carlo Option Pricing": 0.10,
            "Levy Process Modeling": 0.10,
            "High-Frequency Factor Models": 0.15,
            "Optimal Stopping Theory": 0.10,
            "Information Theory Entropy": 0.10,
            "Game Theory Strategic Interaction": 0.10,
        }

    def analyze_market_comprehensive(
        self, market_data: Dict[str, Any]
    ) -> Dict[str, QuantitativeAnalysisResult]:
        """Run comprehensive analysis using all quantitative methods"""

        results = {}

        try:
            # Extract market data
            price_data = market_data.get("price_data", np.array([]))
            volume_data = market_data.get("volume_data", np.array([]))
            orderbook_data = market_data.get("orderbook_data", {})
            trade_sizes = market_data.get("trade_sizes", np.array([]))
            current_price = market_data.get("current_price", 0.0)
            volatility = market_data.get("volatility", 0.01)
            portfolio_delta = market_data.get("portfolio_delta", 0.0)

            # Run each method
            results["stochastic_control"] = (
                self.stochastic_control.get_optimal_grid_parameters(
                    current_price, volatility, price_data
                )
            )

            results["reinforcement_learning"] = (
                self.rl_optimizer.get_optimal_parameters(
                    {"volatility": volatility, "trend": 0.0, "volume_ratio": 1.0}, 0.5
                )
            )

            results["neural_network"] = self.nn_classifier.classify_regime(
                price_data, volume_data
            )

            results["monte_carlo"] = self.mc_pricer.get_hedging_recommendations(
                current_price, portfolio_delta, volatility
            )

            returns = (
                np.diff(np.log(price_data)) if len(price_data) > 1 else np.array([0.0])
            )
            results["levy_process"] = self.levy_modeler.get_extreme_event_risk(returns)

            results["hf_factors"] = self.hf_factor_modeler.perform_factor_analysis(
                price_data, volume_data, orderbook_data
            )

            results["optimal_stopping"] = self.optimal_stopping.get_exit_recommendation(
                price_data, 1.0, 10
            )

            results["information_theory"] = self.info_theory.get_uncertainty_analysis(
                price_data, volume_data
            )

            results["game_theory"] = self.game_theory.get_strategic_recommendations(
                volume_data, trade_sizes, 0.0
            )

        except Exception as e:
            logger.error(f"Comprehensive analysis failed: {e}")

        return results

    def aggregate_signals(
        self, results: Dict[str, QuantitativeAnalysisResult]
    ) -> QuantitativeAnalysisResult:
        """Aggregate signals from all methods into final recommendation"""

        try:
            if not results:
                return QuantitativeAnalysisResult(
                    method_name="Integrated Quantitative Analysis",
                    signal_strength=0.0,
                    confidence=0.0,
                    recommendations=["No analysis results available"],
                    metrics={"error": "no_results"},
                    timestamp=datetime.now().timestamp(),
                )

            # Calculate weighted signal strength
            weighted_signal = 0.0
            total_weight = 0.0
            all_recommendations = []
            method_signals = {}

            for method_name, result in results.items():
                weight = self.method_weights.get(method_name, 0.1)
                signal = result.signal_strength
                confidence = result.confidence

                # Weight by both method weight and confidence
                adjusted_weight = weight * confidence
                weighted_signal += signal * adjusted_weight
                total_weight += adjusted_weight

                # Collect recommendations
                all_recommendations.extend(
                    result.recommendations[:2]
                )  # Top 2 recommendations per method
                method_signals[method_name] = signal

            # Normalize weighted signal
            final_signal_strength = (
                weighted_signal / total_weight if total_weight > 0 else 0.0
            )
            final_confidence = np.mean([r.confidence for r in results.values()])

            # Generate final recommendations
            final_recommendations = []

            # Top consensus recommendations
            if final_signal_strength > 0.7:
                final_recommendations.append(
                    "STRONG BUY signal across multiple quantitative methods"
                )
            elif final_signal_strength > 0.5:
                final_recommendations.append("MODERATE BUY signal with good consensus")
            elif final_signal_strength > 0.3:
                final_recommendations.append("WEAK BUY signal - proceed with caution")
            elif final_signal_strength < 0.3:
                final_recommendations.append(
                    "HOLD signal - insufficient quantitative support"
                )
            else:
                final_recommendations.append(
                    "REDUCE exposure - quantitative methods indicate risk"
                )

            # Top individual method insights
            top_methods = sorted(
                method_signals.items(), key=lambda x: x[1], reverse=True
            )[:3]
            final_recommendations.append(
                f"Strongest signals: {', '.join([m[0] for m in top_methods])}"
            )

            # Add key insights from high-confidence methods
            high_confidence_results = [
                r for r in results.values() if r.confidence > 0.7
            ]
            if high_confidence_results:
                final_recommendations.append(
                    f"High-confidence insights: {len(high_confidence_results)} methods agree"
                )

            return QuantitativeAnalysisResult(
                method_name="Integrated Quantitative Analysis",
                signal_strength=final_signal_strength,
                confidence=final_confidence,
                recommendations=final_recommendations[:5],  # Top 5 recommendations
                metrics={
                    "weighted_signal": weighted_signal,
                    "total_weight": total_weight,
                    "method_signals": method_signals,
                    "n_methods_analyzed": len(results),
                    "high_confidence_methods": len(high_confidence_results),
                },
                timestamp=datetime.now().timestamp(),
            )

        except Exception as e:
            logger.error(f"Signal aggregation failed: {e}")
            return QuantitativeAnalysisResult(
                method_name="Integrated Quantitative Analysis",
                signal_strength=0.0,
                confidence=0.0,
                recommendations=[f"Error: {str(e)}"],
                metrics={"error": str(e)},
                timestamp=datetime.now().timestamp(),
            )


# Export all classes for easy import
__all__ = [
    "HighFrequencyFactorModeler",
    "OptimalStoppingAnalyzer",
    "InformationTheoryAnalyzer",
    "GameTheoryAnalyzer",
    "IntegratedQuantitativeAnalyzer",
]
