"""
Grid Trading Feature

Institutional grid trading with dynamic spacing and exponential sizing.
Uses L2 orderbook metrics for intelligent grid placement.
"""

from typing import Dict, List, Optional
import logging
import numpy as np

logger = logging.getLogger(__name__)


class GridTrader:
    """
    Grid trading system with institutional features.

    Implements:
    - Dynamic grid spacing based on L2 metrics
    - Exponential position sizing
    - Grid level management
    - Trailing stops for filled positions
    """

    def __init__(self, config: Dict):
        """Initialize grid trader with configuration parameters."""
        self.grid_enabled = config.get("grid_enabled", True)
        self.grid_levels = int(config.get("grid_levels", 5))
        self.grid_spacing_pct = float(config.get("grid_spacing_pct", 0.35))
        self.grid_spacing_atr = bool(config.get("grid_spacing_atr", False))
        self.grid_spacing_multiplier = float(config.get("grid_spacing_multiplier", 0.2))
        self.min_grid_spacing = float(config.get("min_grid_spacing", 0.1))
        self.max_grid_spacing = float(config.get("max_grid_spacing", 1.0))
        self.grid_order_size_pct = float(config.get("grid_order_size_pct", 2.0))
        self.grid_exponential_sizing = config.get("grid_exponential_sizing", True)
        self.grid_trailing_stop = config.get("grid_trailing_stop", True)
        self.grid_orders: Dict = {}
        self.grid_filled_positions: Dict = {}

    async def calculate_dynamic_spacing(self, orderbook: Dict) -> float:
        """
        Calculate dynamic grid spacing based on L2 orderbook metrics.

        Args:
            orderbook: Current orderbook with bids and asks

        Returns:
            Grid spacing percentage
        """
        if not self.grid_spacing_atr or not orderbook:
            return self.grid_spacing_pct

        try:
            bids = orderbook.get("bids", [])
            asks = orderbook.get("asks", [])

            if not bids or not asks:
                return self.grid_spacing_pct

            # Calculate wall distance (nearest significant support/resistance)
            wall_sizes = []
            wall_distances = []

            for i in range(min(10, len(bids))):
                wall_sizes.append(bids[i][1])
                wall_distances.append(abs(bids[0][0] - bids[i][0]) / bids[0][0] * 100)

            for i in range(min(10, len(asks))):
                wall_sizes.append(asks[i][1])
                wall_distances.append(abs(asks[i][0] - asks[0][0]) / asks[0][0] * 100)

            if wall_sizes and wall_distances:
                total_size = sum(wall_sizes)
                weighted_distance = (
                    sum(d * s for d, s in zip(wall_distances, wall_sizes)) / total_size
                )

                # Calculate vacuum risk
                best_bid_size = bids[0][1]
                best_ask_size = asks[0][1]
                avg_size = sum(wall_sizes) / len(wall_sizes)
                vacuum_risk = 1.0 - min(best_bid_size, best_ask_size) / avg_size

                # INSTITUTIONAL formula: wall_distance * multiplier * risk_adjustment
                spacing = weighted_distance * self.grid_spacing_multiplier
                spacing *= 1 - vacuum_risk * 0.5  # Reduce spacing if high vacuum risk

                # Clamp between min and max
                spacing = max(
                    self.min_grid_spacing, min(self.max_grid_spacing, spacing)
                )

                logger.debug(
                    f"Dynamic grid spacing: {spacing:.3f}% (wall: {weighted_distance:.3f}%, vacuum: {vacuum_risk:.2f})"
                )
                return spacing

        except Exception as e:
            logger.error(f"Failed to calculate dynamic grid spacing: {e}")

        return self.grid_spacing_pct

    def calculate_grid_prices(
        self, center_price: float, grid_spacing: float
    ) -> Dict[str, List[float]]:
        """
        Calculate grid price levels.

        Args:
            center_price: Current center price
            grid_spacing: Grid spacing percentage

        Returns:
            Dictionary with 'buy' and 'sell' price levels
        """
        buy_levels = []
        sell_levels = []

        # Generate buy levels below center
        for i in range(1, self.grid_levels + 1):
            price = center_price * (1 - (i * grid_spacing / 100))
            buy_levels.append(price)

        # Generate sell levels above center
        for i in range(1, self.grid_levels + 1):
            price = center_price * (1 + (i * grid_spacing / 100))
            sell_levels.append(price)

        return {"buy": buy_levels, "sell": sell_levels}

    def calculate_position_sizes(self, base_value: float) -> List[float]:
        """
        Calculate position sizes for grid levels with exponential sizing.

        Args:
            base_value: Base order value in USD

        Returns:
            List of position sizes for each level
        """
        if not self.grid_exponential_sizing:
            # Equal sizing
            return [base_value] * self.grid_levels

        # Exponential sizing - larger positions farther from center
        sizes = []
        for i in range(1, self.grid_levels + 1):
            # Exponential growth factor
            size_multiplier = (1.5 ** (i - 1)) / (1.5 ** (self.grid_levels - 1))
            # Normalize so total doesn't exceed base allocation
            size_multiplier = size_multiplier * (
                self.grid_levels
                / sum(1.5 ** (j - 1) for j in range(1, self.grid_levels + 1))
            )
            sizes.append(base_value * size_multiplier)

        return sizes

    def should_skip_level(
        self, level: int, side: str, imbalance: float, toxicity: float
    ) -> bool:
        """
        Determine if a grid level should be skipped based on market conditions.

        Args:
            level: Grid level number
            side: "BUY" or "SELL"
            imbalance: Orderbook imbalance
            toxicity: Flow toxicity

        Returns:
            True if level should be skipped
        """
        # Skip buy orders if strong sell pressure
        if side == "BUY" and imbalance < -0.3:
            return True

        # Skip sell orders if strong buy pressure
        if side == "SELL" and imbalance > 0.3:
            return True

        # Skip if toxic flow detected
        if side == "BUY" and toxicity < -0.5:
            return True
        if side == "SELL" and toxicity > 0.5:
            return True

        return False

    def update_grid_order(self, key: str, order_info: Dict):
        """Update grid order information."""
        self.grid_orders[key] = order_info

    def remove_grid_order(self, key: str):
        """Remove grid order from tracking."""
        self.grid_orders.pop(key, None)

    def clear_all_orders(self):
        """Clear all grid orders."""
        self.grid_orders.clear()

    def add_filled_position(self, key: str, position_info: Dict):
        """Add filled grid position."""
        self.grid_filled_positions[key] = position_info

    def get_filled_positions(self) -> Dict:
        """Get all filled grid positions."""
        return self.grid_filled_positions
