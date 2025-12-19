#!/usr/bin/env python3
"""
OPPORTUNISTIC PROFIT MANAGER

Dynamic profit-taking system that captures profits immediately instead of waiting for grid levels.
Implements the user's strategy: short to green line, reverse, capture multiple profits.

Key Features:
- Immediate profit capture when price targets hit
- Position reversal on profit opportunities
- Multi-profit capture (take all available profits)
- No waiting for specific grid levels
- Dynamic opportunistic execution
"""

import asyncio
import logging
from decimal import Decimal
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
from datetime import datetime, timedelta
import json

logger = logging.getLogger(__name__)


@dataclass
class ProfitOpportunity:
    """Represents an immediate profit opportunity"""

    symbol: str
    current_direction: str  # LONG or SHORT
    target_price: Decimal
    profit_pct: float
    reversal_direction: str  # Opposite direction for immediate reversal
    urgency: str  # HIGH, MEDIUM, LOW
    timestamp: datetime


@dataclass
class ProfitCapture:
    """Represents a captured profit"""

    symbol: str
    entry_price: Decimal
    exit_price: Decimal
    profit_pct: float
    profit_usdt: float
    capture_time: datetime
    was_reversed: bool


class OpportunisticProfitManager:
    """
    Dynamic profit manager that captures opportunities immediately
    instead of waiting for static grid levels.
    """

    def __init__(self, trade_executor, config: Dict[str, Any]):
        self.executor = trade_executor
        self.config = config

        # Opportunistic settings
        self.min_profit_threshold = Decimal(
            str(config.get("min_profit_threshold", 0.005))
        )  # 0.5%
        self.max_wait_time_seconds = config.get(
            "max_wait_time_seconds", 30
        )  # Don't wait more than 30s
        self.immediate_reversal_enabled = config.get("immediate_reversal_enabled", True)
        self.multi_profit_capture = config.get("multi_profit_capture", True)

        # Tracking
        self.active_positions: Dict[str, Dict] = {}
        self.profit_opportunities: List[ProfitOpportunity] = []
        self.captured_profits: List[ProfitCapture] = []
        self.last_check_time = datetime.now()

        logger.info("🎯 Opportunistic Profit Manager initialized")
        logger.info(
            f"   ├─ Min profit threshold: {float(self.min_profit_threshold)*100:.1f}%"
        )
        logger.info(f"   ├─ Max wait time: {self.max_wait_time_seconds}s")
        logger.info(
            f"   ├─ Immediate reversal: {'✅' if self.immediate_reversal_enabled else '❌'}"
        )
        logger.info(
            f"   └─ Multi-profit capture: {'✅' if self.multi_profit_capture else '❌'}"
        )

    async def scan_for_opportunities(
        self, market_data: Dict[str, Any]
    ) -> List[ProfitOpportunity]:
        """
        Scan current market for immediate profit opportunities

        Args:
            market_data: Current market data with prices

        Returns:
            List of profit opportunities
        """
        opportunities = []
        current_time = datetime.now()

        for symbol, position in self.active_positions.items():
            if symbol not in market_data:
                continue

            current_price = Decimal(str(market_data[symbol]["price"]))
            entry_price = Decimal(str(position["entry_price"]))
            direction = position["direction"]
            quantity = position["quantity"]

            # Calculate current profit
            if direction == "LONG":
                profit_pct = float((current_price - entry_price) / entry_price)
                # Short opportunity: take profit and reverse
                if profit_pct >= float(self.min_profit_threshold):
                    reversal_direction = "SHORT"
                    opportunity = ProfitOpportunity(
                        symbol=symbol,
                        current_direction=direction,
                        target_price=current_price,
                        profit_pct=profit_pct,
                        reversal_direction=reversal_direction,
                        urgency=self._calculate_urgency(profit_pct),
                        timestamp=current_time,
                    )
                    opportunities.append(opportunity)

            elif direction == "SHORT":
                profit_pct = float((entry_price - current_price) / entry_price)
                # Long opportunity: take profit and reverse
                if profit_pct >= float(self.min_profit_threshold):
                    reversal_direction = "LONG"
                    opportunity = ProfitOpportunity(
                        symbol=symbol,
                        current_direction=direction,
                        reversal_direction=reversal_direction,
                        target_price=current_price,
                        profit_pct=profit_pct,
                        urgency=self._calculate_urgency(profit_pct),
                        timestamp=current_time,
                    )
                    opportunities.append(opportunity)

        # Sort by urgency and profit percentage
        opportunities.sort(key=lambda x: (x.urgency, x.profit_pct), reverse=True)

        if opportunities:
            logger.info(
                f"🎯 Found {len(opportunities)} immediate profit opportunities:"
            )
            for i, opp in enumerate(opportunities[:3]):  # Show top 3
                logger.info(
                    f"   {i+1}. {opp.symbol}: {opp.profit_pct*100:.2f}% profit - {opp.reversal_direction} reversal"
                )

        return opportunities

    def _calculate_urgency(self, profit_pct: float) -> str:
        """Calculate urgency based on profit percentage"""
        if profit_pct >= 0.01:  # 1% or more
            return "HIGH"
        elif profit_pct >= 0.007:  # 0.7% or more
            return "MEDIUM"
        else:
            return "LOW"

    async def capture_immediate_profits(
        self, opportunities: List[ProfitOpportunity]
    ) -> List[ProfitCapture]:
        """
        Capture profits immediately without waiting

        Args:
            opportunities: List of profit opportunities

        Returns:
            List of captured profits
        """
        captured = []

        for opportunity in opportunities:
            try:
                # Capture the profit immediately
                profit_capture = await self._execute_profit_capture(opportunity)
                if profit_capture:
                    captured.append(profit_capture)

                    # If immediate reversal is enabled, execute reversal
                    if self.immediate_reversal_enabled:
                        await self._execute_immediate_reversal(
                            opportunity, profit_capture
                        )

            except Exception as e:
                logger.error(
                    f"❌ Failed to capture profit for {opportunity.symbol}: {e}"
                )
                continue

        return captured

    async def _execute_profit_capture(
        self, opportunity: ProfitOpportunity
    ) -> Optional[ProfitCapture]:
        """Execute the profit capture"""
        symbol = opportunity.symbol
        current_direction = opportunity.current_direction
        target_price = opportunity.target_price

        logger.info(f"💰 Capturing immediate profit for {symbol}")
        logger.info(f"   ├─ Direction: {current_direction}")
        logger.info(f"   ├─ Target: ${target_price}")
        logger.info(f"   └─ Profit: {opportunity.profit_pct*100:.2f}%")

        try:
            # Close current position
            position = self.active_positions.get(symbol)
            if not position:
                logger.warning(f"⚠️ No active position found for {symbol}")
                return None

            entry_price = Decimal(str(position["entry_price"]))
            quantity = Decimal(str(position["quantity"]))

            # Calculate profit
            if current_direction == "LONG":
                profit_usdt = float(quantity * (target_price - entry_price))
            else:  # SHORT
                profit_usdt = float(quantity * (entry_price - target_price))

            # Execute close order
            close_result = await self.executor.close_position(
                symbol, quantity, target_price
            )

            if close_result.get("success"):
                # Record the profit capture
                profit_capture = ProfitCapture(
                    symbol=symbol,
                    entry_price=entry_price,
                    exit_price=target_price,
                    profit_pct=opportunity.profit_pct,
                    profit_usdt=profit_usdt,
                    capture_time=datetime.now(),
                    was_reversed=False,  # Will be updated if reversal happens
                )

                # Remove from active positions
                del self.active_positions[symbol]

                logger.info(
                    f"✅ Profit captured: ${profit_usdt:.2f} ({opportunity.profit_pct*100:.2f}%)"
                )
                return profit_capture
            else:
                logger.error(
                    f"❌ Failed to close position: {close_result.get('error')}"
                )
                return None

        except Exception as e:
            logger.error(f"❌ Profit capture failed: {e}")
            return None

    async def _execute_immediate_reversal(
        self, opportunity: ProfitOpportunity, profit_capture: ProfitCapture
    ):
        """Execute immediate position reversal"""
        symbol = opportunity.symbol
        reversal_direction = opportunity.reversal_direction
        reversal_price = opportunity.target_price

        logger.info(f"🔄 Executing immediate reversal for {symbol}")
        logger.info(f"   ├─ New direction: {reversal_direction}")
        logger.info(f"   └─ Entry price: ${reversal_price}")

        try:
            # Calculate new position size (can use same quantity or adjust)
            original_quantity = Decimal(str(profit_capture.entry_price)) * Decimal(
                str(opportunity.profit_pct)
            )
            new_quantity = original_quantity  # Keep same position size

            # Set stop loss for reversal
            if reversal_direction == "LONG":
                stop_loss_price = reversal_price * Decimal("0.985")  # 1.5% SL
                take_profit_price = reversal_price * Decimal("1.008")  # 0.8% TP
            else:  # SHORT
                stop_loss_price = reversal_price * Decimal("1.015")  # 1.5% SL
                take_profit_price = reversal_price * Decimal("0.992")  # 0.8% TP

            # Execute reversal order
            reversal_result = await self.executor.execute_signal(
                symbol=symbol,
                direction=reversal_direction,
                entry_price=reversal_price,
                stop_loss_price=stop_loss_price,
                take_profit_price=take_profit_price,
                confidence_score=75.0,  # High confidence for reversal
            )

            if reversal_result.get("success"):
                # Update profit capture to show it was reversed
                profit_capture.was_reversed = True

                # Add to active positions
                self.active_positions[symbol] = {
                    "direction": reversal_direction,
                    "entry_price": float(reversal_price),
                    "quantity": float(new_quantity),
                    "stop_loss": float(stop_loss_price),
                    "take_profit": float(take_profit_price),
                    "timestamp": datetime.now().isoformat(),
                }

                logger.info(
                    f"✅ Reversal executed: {reversal_direction} {symbol} at ${reversal_price}"
                )
            else:
                logger.error(f"❌ Reversal failed: {reversal_result.get('error')}")

        except Exception as e:
            logger.error(f"❌ Reversal execution failed: {e}")

    def update_position(self, symbol: str, position_data: Dict[str, Any]):
        """Update active position tracking"""
        self.active_positions[symbol] = position_data

    def remove_position(self, symbol: str):
        """Remove position from tracking"""
        if symbol in self.active_positions:
            del self.active_positions[symbol]

    def get_profit_summary(self) -> Dict[str, Any]:
        """Get summary of captured profits"""
        total_profits = len(self.captured_profits)
        total_usdt = sum(p.profit_usdt for p in self.captured_profits)
        avg_profit_pct = (
            sum(p.profit_pct for p in self.captured_profits) / total_profits
            if total_profits > 0
            else 0
        )
        reversed_positions = sum(1 for p in self.captured_profits if p.was_reversed)

        return {
            "total_captures": total_profits,
            "total_profit_usdt": total_usdt,
            "average_profit_pct": avg_profit_pct * 100,
            "reversed_positions": reversed_positions,
            "reversal_rate": (
                (reversed_positions / total_profits * 100) if total_profits > 0 else 0
            ),
            "active_positions": len(self.active_positions),
            "pending_opportunities": len(self.profit_opportunities),
        }

    async def run_opportunistic_cycle(self, market_data: Dict[str, Any]):
        """Run one complete opportunistic profit cycle"""
        logger.info("🎯 Running opportunistic profit cycle...")

        # Step 1: Scan for opportunities
        opportunities = await self.scan_for_opportunities(market_data)

        # Step 2: Capture immediate profits
        if opportunities:
            captured = await self.capture_immediate_profits(opportunities)
            self.captured_profits.extend(captured)

            # Log results
            if captured:
                total_usdt = sum(p.profit_usdt for p in captured)
                logger.info(f"💰 Captured {len(captured)} profits: ${total_usdt:.2f}")

                # Show summary
                summary = self.get_profit_summary()
                logger.info(f"   ├─ Today's total: ${summary['total_profit_usdt']:.2f}")
                logger.info(f"   ├─ Avg profit: {summary['average_profit_pct']:.2f}%")
                logger.info(f"   └─ Reversal rate: {summary['reversal_rate']:.1f}%")

        self.last_check_time = datetime.now()
