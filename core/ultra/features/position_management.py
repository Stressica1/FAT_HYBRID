"""
Position Management Feature

Handles position tracking, inventory risk management, and PnL calculations.
Institutional position sizing with inventory skew adjustments.
"""

from typing import Dict, List, Optional
import time
import logging

logger = logging.getLogger(__name__)


class PositionManager:
    """
    Position management system with inventory risk controls.

    Features:
    - Position tracking and PnL calculation
    - Inventory-based position skewing
    - Risk management and exposure limits
    """

    def __init__(self, config: Dict):
        """Initialize position manager with configuration parameters."""
        self.positions: Dict = {}
        self.inventory_skew = bool(config.get("inventory_skew", False))
        self.max_inventory_usd = float(config.get("max_inventory_usd", 10000))
        self.skew_intensity = float(config.get("skew_intensity", 0.5))
        self.inventory_half_life = float(config.get("inventory_half_life", 300))
        self.max_positions = int(config.get("max_positions", 3))
        self.daily_trade_count = 0
        self.last_trade_date = None
        self.max_daily_trades = int(config.get("max_daily_trades", 50))

    def add_position(self, position_info: Dict):
        """Add a new position to tracking."""
        key = f"{position_info['symbol']}_{position_info['side']}"
        self.positions[key] = position_info

    def remove_position(self, symbol: str, side: str):
        """Remove a position from tracking."""
        key = f"{symbol}_{side}"
        self.positions.pop(key, None)

    def get_position(self, symbol: str, side: str) -> Optional[Dict]:
        """Get position information."""
        key = f"{symbol}_{side}"
        return self.positions.get(key)

    def get_all_positions(self) -> Dict:
        """Get all tracked positions."""
        return self.positions.copy()

    def get_positions(self) -> Dict:
        return self.get_all_positions()

    def calculate_inventory_skew(self, direction: str) -> float:
        """
        Calculate position skew based on current inventory.

        Args:
            direction: "BUY" or "SELL"

        Returns:
            Skew multiplier between 0.5 and 1.5
        """
        if not self.inventory_skew:
            return 1.0

        try:
            # Calculate current inventory value
            total_inventory = 0.0
            for position in self.positions.values():
                position_value = position.get("quantity", 0) * position.get(
                    "entry_price", 0
                )
                if position.get("side") == "BUY":
                    total_inventory += position_value
                else:
                    total_inventory -= position_value

            # Calculate skew factor
            inventory_ratio = total_inventory / self.max_inventory_usd
            skew_factor = 1.0 - (inventory_ratio * self.skew_intensity)

            # Clamp between 0.5 and 1.5
            skew_factor = max(0.5, min(1.5, skew_factor))

            # Apply opposite skew for opposite direction
            if direction == "SELL" and inventory_ratio > 0:
                skew_factor = 2.0 - skew_factor  # Increase short size when long
            elif direction == "BUY" and inventory_ratio < 0:
                skew_factor = 2.0 - skew_factor  # Increase long size when short

            logger.debug(
                f"Inventory skew: {skew_factor:.2f} (inventory: ${total_inventory:.0f})"
            )
            return skew_factor

        except Exception as e:
            logger.error(f"Failed to calculate inventory skew: {e}")
            return 1.0

    def check_position_limits(self, symbol: str, direction: str) -> bool:
        """
        Check if adding a new position would exceed limits.

        Args:
            symbol: Trading symbol
            direction: "BUY" or "SELL"

        Returns:
            True if position can be added
        """
        # Check max positions
        if len(self.positions) >= self.max_positions:
            logger.debug(f"Max positions reached: {self.max_positions}")
            return False

        # Check if opposite position exists
        opposite_side = "SELL" if direction == "BUY" else "BUY"
        if self.get_position(symbol, opposite_side):
            logger.debug(f"Opposite position exists for {symbol}")
            return False

        # Check daily trade limits
        today = time.strftime("%Y-%m-%d")
        if self.last_trade_date != today:
            self.daily_trade_count = 0
            self.last_trade_date = today

        if self.daily_trade_count >= self.max_daily_trades:
            logger.debug(f"Max daily trades reached: {self.max_daily_trades}")
            return False

        return True

    def increment_trade_count(self):
        """Increment daily trade count."""
        self.daily_trade_count += 1

    def calculate_pnl(self, position: Dict, current_price: float) -> Dict:
        """
        Calculate PnL for a position.

        Args:
            position: Position information
            current_price: Current market price

        Returns:
            PnL information with realized and unrealized values
        """
        try:
            entry_price = position.get("entry_price", 0)
            quantity = position.get("quantity", 0)
            side = position.get("side", "BUY")
            leverage = position.get("leverage", 1)

            if entry_price <= 0 or quantity <= 0:
                return {"pnl": 0, "pnl_pct": 0, "unrealized": 0}

            if side == "BUY":
                price_change = (current_price - entry_price) / entry_price
            else:
                price_change = (entry_price - current_price) / entry_price

            # Calculate leveraged PnL
            pnl_pct = price_change * 100
            pnl = quantity * price_change * entry_price * leverage

            return {
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "unrealized": pnl,
                "leverage": leverage,
            }

        except Exception as e:
            logger.error(f"PnL calculation error: {e}")
            return {"pnl": 0, "pnl_pct": 0, "unrealized": 0}

    def get_inventory_exposure(self) -> Dict:
        """
        Get current inventory exposure by side.

        Returns:
            Dictionary with exposure information
        """
        long_exposure = 0.0
        short_exposure = 0.0

        for position in self.positions.values():
            value = position.get("quantity", 0) * position.get("entry_price", 0)
            if position.get("side") == "BUY":
                long_exposure += value
            else:
                short_exposure += value

        return {
            "long_exposure": long_exposure,
            "short_exposure": short_exposure,
            "net_exposure": long_exposure - short_exposure,
            "total_exposure": long_exposure + short_exposure,
        }
