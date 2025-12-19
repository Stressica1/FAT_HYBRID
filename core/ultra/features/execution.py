"""
Order Execution Feature

Tick-level execution with maker rebate optimization.
Institutional order placement with spread capture.
"""

from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)


class OrderExecutor:
    """
    Order execution system with institutional features.

    Features:
    - Tick-level execution at spread edges
    - Maker rebate optimization
    - Optimal limit price calculation
    """

    def __init__(self, config: Dict):
        """Initialize order executor with configuration parameters."""
        self.trade_at_spread_edges = bool(config.get("trade_at_spread_edges", False))
        self.join_best_bid = bool(config.get("join_best_bid", False))
        self.join_best_ask = bool(config.get("join_best_ask", False))
        self.spread_capture_pct = float(config.get("spread_capture_pct", 0.3))
        self.prefer_maker_orders = bool(config.get("prefer_maker_orders", False))
        self.post_only_mode = bool(config.get("post_only_mode", False))
        self.maker_rebate_pct = float(config.get("maker_rebate_pct", 0.0002))

    def should_use_limit_order(self, side: str) -> bool:
        """
        Decide whether to use limit order for maker rebates.

        Args:
            side: "BUY" or "SELL"

        Returns:
            True if limit order should be used
        """
        if not self.prefer_maker_orders:
            return False

        # Always use limit orders to capture rebates
        return True

    def get_optimal_limit_price(self, side: str, orderbook: Dict) -> Optional[float]:
        """
        Get optimal limit price that captures spread while ensuring execution.

        Args:
            side: "BUY" or "SELL"
            orderbook: Current orderbook

        Returns:
            Optimal limit price or None if unavailable
        """
        try:
            bids = orderbook.get("bids", [])
            asks = orderbook.get("asks", [])

            if not bids or not asks:
                return None

            best_bid = bids[0][0]
            best_ask = asks[0][0]
            spread = best_ask - best_bid

            if side == "BUY":
                # Place bid at best_bid + spread_capture_pct * spread
                return best_bid + (spread * self.spread_capture_pct)
            else:
                # Place ask at best_ask - spread_capture_pct * spread
                return best_ask - (spread * self.spread_capture_pct)

        except Exception as e:
            logger.error(f"Failed to calculate optimal limit price: {e}")
            return None

    def calculate_entry_price(
        self, side: str, orderbook: Dict, aggression_level: str
    ) -> float:
        """
        Calculate optimal entry price based on aggression level.

        Args:
            side: "BUY" or "SELL"
            orderbook: Current orderbook
            aggression_level: "AGGRESSIVE", "MID", or "PASSIVE"

        Returns:
            Entry price
        """
        try:
            bids = orderbook.get("bids", [])
            asks = orderbook.get("asks", [])

            if not bids or not asks:
                return 0.0

            best_bid = bids[0][0]
            best_ask = asks[0][0]
            spread = best_ask - best_bid
            mid_price = (best_bid + best_ask) / 2

            if side == "BUY":
                if aggression_level == "AGGRESSIVE":
                    return best_ask  # Hit the ask
                elif aggression_level == "MID":
                    return mid_price + spread * 0.3
                else:  # PASSIVE
                    tick = spread * 0.1 if spread > 0 else 0.0001
                    return best_bid + tick
            else:  # SELL
                if aggression_level == "AGGRESSIVE":
                    return best_bid  # Hit the bid
                elif aggression_level == "MID":
                    return mid_price - spread * 0.3
                else:  # PASSIVE
                    tick = spread * 0.1 if spread > 0 else 0.0001
                    return best_ask - tick

        except Exception as e:
            logger.error(f"Entry price calculation error: {e}")
            return 0.0

    def should_join_best(self, side: str) -> bool:
        """
        Check if we should join best bid/ask.

        Args:
            side: "BUY" or "SELL"

        Returns:
            True if should join best price
        """
        if side == "BUY":
            return self.join_best_bid
        else:
            return self.join_best_ask

    def calculate_maker_rebate_value(self, notional: float) -> float:
        """
        Calculate expected maker rebate value.

        Args:
            notional: Trade notional value

        Returns:
            Expected rebate in USD
        """
        return notional * self.maker_rebate_pct
