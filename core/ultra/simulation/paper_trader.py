#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
                        FATDOG PAPER TRADING SYSTEM
                    REALISTIC TRADE SIMULATION ENGINE
═══════════════════════════════════════════════════════════════════════════════

FEATURES:
- Real-time paper trading with live market data
- Comprehensive P&L tracking and statistics
- Detailed trade logging with timestamps
- Real-time dashboard display
- Position management with TP/SL/TSL
- Risk management and circuit breakers
- Portfolio analytics and performance metrics
"""

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import pandas as pd
import numpy as np
from dataclasses import dataclass, asdict
import uuid

# Configure logging
logger = logging.getLogger(__name__)

@dataclass
class PaperPosition:
    """Paper trading position data structure"""
    symbol: str
    side: str  # 'buy' or 'sell'
    size: Decimal
    entry_price: Decimal
    current_price: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    fees: Decimal
    timestamp: datetime
    tp_price: Optional[Decimal] = None
    sl_price: Optional[Decimal] = None
    tsl_price: Optional[Decimal] = None
    trailing_offset: Optional[Decimal] = None
    status: str = 'open'  # 'open', 'closed', 'partial'

    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization"""
        data = asdict(self)
        data['entry_price'] = float(self.entry_price)
        data['current_price'] = float(self.current_price)
        data['unrealized_pnl'] = float(self.unrealized_pnl)
        data['realized_pnl'] = float(self.realized_pnl)
        data['fees'] = float(self.fees)
        data['size'] = float(self.size)
        data['timestamp'] = self.timestamp.isoformat()
        if self.tp_price:
            data['tp_price'] = float(self.tp_price)
        if self.sl_price:
            data['sl_price'] = float(self.sl_price)
        if self.tsl_price:
            data['tsl_price'] = float(self.tsl_price)
        if self.trailing_offset:
            data['trailing_offset'] = float(self.trailing_offset)
        return data

@dataclass
class PaperTrade:
    """Completed paper trade record"""
    trade_id: str
    symbol: str
    side: str
    size: Decimal
    entry_price: Decimal
    exit_price: Decimal
    entry_time: datetime
    exit_time: datetime
    fees: Decimal
    pnl: Decimal
    pnl_percentage: float
    exit_reason: str  # 'tp', 'sl', 'tsl', 'manual', 'timeout'

    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization"""
        data = asdict(self)
        data['size'] = float(self.size)
        data['entry_price'] = float(self.entry_price)
        data['exit_price'] = float(self.exit_price)
        data['fees'] = float(self.fees)
        data['pnl'] = float(self.pnl)
        data['entry_time'] = self.entry_time.isoformat()
        data['exit_time'] = self.exit_time.isoformat()
        return data

@dataclass
class PortfolioStats:
    """Portfolio performance statistics"""
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate: float = 0.0
    total_pnl: Decimal = Decimal('0')
    total_fees: Decimal = Decimal('0')
    net_pnl: Decimal = Decimal('0')
    max_drawdown: Decimal = Decimal('0')
    max_profit: Decimal = Decimal('0')
    sharpe_ratio: float = 0.0
    avg_trade_duration: float = 0.0  # in seconds
    current_positions: int = 0
    open_exposure: Decimal = Decimal('0')

    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization"""
        data = asdict(self)
        data['total_pnl'] = float(self.total_pnl)
        data['total_fees'] = float(self.total_fees)
        data['net_pnl'] = float(self.net_pnl)
        data['max_drawdown'] = float(self.max_drawdown)
        data['max_profit'] = float(self.max_profit)
        data['open_exposure'] = float(self.open_exposure)
        return data

class PaperTrader:
    """
    Realistic paper trading engine that simulates all trading operations
    using live market data but without placing actual orders.
    """

    def __init__(self, initial_balance: Decimal = Decimal('10000'), fee_rate: Decimal = Decimal('0.0005')):
        self.initial_balance = initial_balance
        self.current_balance = initial_balance
        self.available_balance = initial_balance
        self.fee_rate = fee_rate  # 0.05% typical trading fee

        # Position tracking
        self.positions: Dict[str, PaperPosition] = {}
        self.closed_trades: List[PaperTrade] = []

        # Performance tracking
        self.stats = PortfolioStats()
        self.balance_history: List[Tuple[datetime, Decimal]] = []
        self.pnl_history: List[Tuple[datetime, Decimal]] = []

        # Logging
        self.log_file = Path("logs") / f"paper_trades_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        self.log_file.parent.mkdir(exist_ok=True)

        # Real-time updates
        self.last_update = datetime.now(timezone.utc)
        self.update_interval = 1.0  # seconds

        logger.info(f"[DRY RUN] 📊 Paper Trader initialized with balance: ${initial_balance}")

    async def place_order(self, symbol: str, side: str, size: Decimal, price: Decimal,
                         tp_price: Optional[Decimal] = None, sl_price: Optional[Decimal] = None,
                         tsl_offset: Optional[Decimal] = None) -> Dict[str, Any]:
        """
        Simulate placing an order

        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            side: 'buy' or 'sell'
            size: Position size in USDT (margin used)
            price: Entry price
            tp_price: Take profit price
            sl_price: Stop loss price
            tsl_offset: Trailing stop loss offset

        Returns:
            Order execution result
        """
        try:
            # Calculate fees (based on position size in USDT)
            fees = size * self.fee_rate

            # Calculate actual quantity (size in USDT / price)
            quantity = size / price

            # Check available balance
            if side == 'buy' and size + fees > self.available_balance:
                return {
                    'success': False,
                    'error': 'Insufficient balance',
                    'required': float(size + fees),
                    'available': float(self.available_balance)
                }

            # Create position
            position_id = str(uuid.uuid4())[:8]
            position = PaperPosition(
                symbol=symbol,
                side=side,
                size=size,  # Store USDT size
                entry_price=price,
                current_price=price,
                unrealized_pnl=Decimal('0'),
                realized_pnl=Decimal('0'),
                fees=fees,
                timestamp=datetime.now(timezone.utc),
                tp_price=tp_price,
                sl_price=sl_price,
                trailing_offset=tsl_offset,
                status='open'
            )

            # Update balance
            self.available_balance -= (size + fees)

            # Store position
            self.positions[position_id] = position

            # Log the trade
            await self._log_trade('OPEN', position_id, position)

            # Update stats
            self.stats.current_positions = len(self.positions)
            self.stats.open_exposure = sum(p.size for p in self.positions.values())

            logger.info(f"[DRY RUN] ✅ OPENED {side.upper()} {symbol} | Size: ${size} | Price: ${price} | Fees: ${fees}")

            return {
                'success': True,
                'position_id': position_id,
                'symbol': symbol,
                'side': side,
                'size': float(size),
                'price': float(price),
                'quantity': float(quantity),
                'fees': float(fees),
                'available_balance': float(self.available_balance)
            }

        except Exception as e:
            logger.error(f"[DRY RUN] ❌ Order placement failed: {e}")
            return {'success': False, 'error': str(e)}

    async def close_position(self, position_id: str, exit_price: Decimal, reason: str = 'manual') -> Dict[str, Any]:
        """
        Close a position at specified price

        Args:
            position_id: Position identifier
            exit_price: Exit price
            reason: Reason for closing ('tp', 'sl', 'tsl', 'manual', 'timeout')

        Returns:
            Position closure result
        """
        try:
            if position_id not in self.positions:
                return {'success': False, 'error': 'Position not found'}

            position = self.positions[position_id]

            # Calculate P&L (size is USDT, so calculate based on price change percentage)
            price_change_pct = (exit_price - position.entry_price) / position.entry_price

            if position.side == 'buy':
                pnl = position.size * price_change_pct  # USDT size * price change percentage
            else:
                pnl = position.size * (-price_change_pct)  # Short position profit from price drop

            # Calculate exit fees (based on position size in USDT)
            exit_fees = position.size * self.fee_rate
            total_fees = position.fees + exit_fees
            net_pnl = pnl - exit_fees

            # Calculate P&L percentage (relative to position size)
            pnl_percentage = float((pnl / position.size) * 100)

            # Update balance (return position size + profit/loss)
            self.current_balance += net_pnl
            self.available_balance += position.size + net_pnl

            # Create trade record
            trade = PaperTrade(
                trade_id=str(uuid.uuid4())[:8],
                symbol=position.symbol,
                side=position.side,
                size=position.size,
                entry_price=position.entry_price,
                exit_price=exit_price,
                entry_time=position.timestamp,
                exit_time=datetime.now(timezone.utc),
                fees=total_fees,
                pnl=net_pnl,
                pnl_percentage=pnl_percentage,
                exit_reason=reason
            )

            # Update position
            position.current_price = exit_price
            position.realized_pnl = net_pnl
            position.status = 'closed'

            # Store trade and remove position
            self.closed_trades.append(trade)
            del self.positions[position_id]

            # Update statistics
            self._update_statistics()

            # Log the trade
            await self._log_trade('CLOSE', position_id, position, trade)

            # Update history
            self.balance_history.append((datetime.now(timezone.utc), self.current_balance))
            self.pnl_history.append((datetime.now(timezone.utc), net_pnl))

            result_msg = f"PROFIT" if net_pnl > 0 else "LOSS"
            logger.info(f"[DRY RUN] ✅ CLOSED {position.symbol} | Price: ${exit_price} | P&L: ${net_pnl:.2f} ({result_msg})")

            return {
                'success': True,
                'trade_id': trade.trade_id,
                'symbol': position.symbol,
                'exit_price': float(exit_price),
                'pnl': float(net_pnl),
                'pnl_percentage': pnl_percentage,
                'fees': float(total_fees),
                'current_balance': float(self.current_balance),
                'reason': reason
            }

        except Exception as e:
            logger.error(f"[DRY RUN] ❌ Position closure failed: {e}")
            return {'success': False, 'error': str(e)}

    async def update_prices(self, price_updates: Dict[str, Decimal]):
        """
        Update current prices for all positions

        Args:
            price_updates: Dictionary of symbol -> current price
        """
        for position_id, position in self.positions.items():
            if position.symbol in price_updates:
                old_price = position.current_price
                position.current_price = price_updates[position.symbol]

                # Calculate unrealized P&L (size is USDT, so calculate based on price change percentage)
                price_change_pct = (position.current_price - position.entry_price) / position.entry_price

                if position.side == 'buy':
                    position.unrealized_pnl = position.size * price_change_pct
                else:
                    position.unrealized_pnl = position.size * (-price_change_pct)

                # Check for TP/SL triggers
                await self._check_exit_conditions(position_id, position)

                # Log significant price changes
                price_change_pct = abs((position.current_price - old_price) / old_price) * 100
                if price_change_pct > 0.1:  # Log if price changed more than 0.1%
                    logger.debug(f"[DRY RUN] 📈 {position.symbol} | Price: ${position.current_price} | Unrealized P&L: ${position.unrealized_pnl:.2f}")

    async def _check_exit_conditions(self, position_id: str, position: PaperPosition):
        """Check if TP/SL/TSL conditions are met"""
        current_price = position.current_price

        # Check Take Profit
        if position.tp_price:
            if position.side == 'buy' and current_price >= position.tp_price:
                await self.close_position(position_id, current_price, 'tp')
                return
            elif position.side == 'sell' and current_price <= position.tp_price:
                await self.close_position(position_id, current_price, 'tp')
                return

        # Check Stop Loss
        if position.sl_price:
            if position.side == 'buy' and current_price <= position.sl_price:
                await self.close_position(position_id, current_price, 'sl')
                return
            elif position.side == 'sell' and current_price >= position.sl_price:
                await self.close_position(position_id, current_price, 'sl')
                return

        # Check Trailing Stop Loss
        if position.trailing_offset and position.side == 'buy':
            # For long positions, trail price upward
            new_tsl = current_price - position.trailing_offset
            if position.tsl_price is None or new_tsl > position.tsl_price:
                position.tsl_price = new_tsl
                logger.debug(f"[DRY RUN] 🔄 Updated TSL for {position.symbol} to ${position.tsl_price}")

            # Check if TSL triggered
            if position.tsl_price and current_price <= position.tsl_price:
                await self.close_position(position_id, current_price, 'tsl')
                return

    def _update_statistics(self):
        """Update portfolio statistics"""
        self.stats.total_trades = len(self.closed_trades)
        self.stats.winning_trades = sum(1 for t in self.closed_trades if t.pnl > 0)
        self.stats.losing_trades = sum(1 for t in self.closed_trades if t.pnl < 0)

        if self.stats.total_trades > 0:
            self.stats.win_rate = (self.stats.winning_trades / self.stats.total_trades) * 100

        self.stats.total_pnl = sum(t.pnl for t in self.closed_trades)
        self.stats.total_fees = sum(t.fees for t in self.closed_trades)
        self.stats.net_pnl = self.stats.total_pnl - self.stats.total_fees

        # Calculate max drawdown and profit
        if len(self.balance_history) > 1:
            balances = [b[1] for b in self.balance_history]
            peak = max(balances)
            trough = min(balances)
            self.stats.max_profit = peak - self.initial_balance
            self.stats.max_drawdown = peak - trough if peak > trough else Decimal('0')

        # Calculate average trade duration
        if self.closed_trades:
            durations = [(t.exit_time - t.entry_time).total_seconds() for t in self.closed_trades]
            self.stats.avg_trade_duration = sum(durations) / len(durations)

        # Update current positions and exposure
        self.stats.current_positions = len(self.positions)
        self.stats.open_exposure = sum(p.size for p in self.positions.values())

    async def _log_trade(self, action: str, position_id: str, position: PaperPosition, trade: Optional[PaperTrade] = None):
        """Log trade to file"""
        log_entry = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'action': action,
            'position_id': position_id,
            'position': position.to_dict()
        }

        if trade:
            log_entry['trade'] = trade.to_dict()

        try:
            with open(self.log_file, 'a') as f:
                json.dump(log_entry, f)
                f.write('\n')
        except Exception as e:
            logger.error(f"[DRY RUN] Failed to log trade: {e}")

    def get_realtime_stats(self) -> Dict[str, Any]:
        """Get real-time trading statistics"""
        self._update_statistics()

        # Calculate current unrealized P&L
        unrealized_pnl = sum(p.unrealized_pnl for p in self.positions.values())

        # Portfolio value
        portfolio_value = self.current_balance + unrealized_pnl

        # Today's performance
        today = datetime.now(timezone.utc).date()
        today_trades = [t for t in self.closed_trades if t.exit_time.date() == today]
        today_pnl = sum(t.pnl for t in today_trades)

        return {
            'mode': 'DRY RUN (Paper Trading)',
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'balance': {
                'initial': float(self.initial_balance),
                'current': float(self.current_balance),
                'available': float(self.available_balance),
                'portfolio_value': float(portfolio_value)
            },
            'positions': {
                'open': len(self.positions),
                'closed': len(self.closed_trades),
                'exposure': float(self.stats.open_exposure),
                'unrealized_pnl': float(unrealized_pnl)
            },
            'performance': {
                'total_trades': self.stats.total_trades,
                'winning_trades': self.stats.winning_trades,
                'losing_trades': self.stats.losing_trades,
                'win_rate': round(self.stats.win_rate, 2),
                'total_pnl': float(self.stats.total_pnl),
                'total_fees': float(self.stats.total_fees),
                'net_pnl': float(self.stats.net_pnl),
                'max_drawdown': float(self.stats.max_drawdown),
                'max_profit': float(self.stats.max_profit),
                'avg_duration_seconds': round(self.stats.avg_trade_duration, 2),
                'today_pnl': float(today_pnl)
            },
            'open_positions': [
                {
                    'symbol': p.symbol,
                    'side': p.side,
                    'size': float(p.size),
                    'entry_price': float(p.entry_price),
                    'current_price': float(p.current_price),
                    'unrealized_pnl': float(p.unrealized_pnl),
                    'tp': float(p.tp_price) if p.tp_price else None,
                    'sl': float(p.sl_price) if p.sl_price else None,
                    'tsl': float(p.tsl_price) if p.tsl_price else None,
                    'duration_seconds': (datetime.now(timezone.utc) - p.timestamp).total_seconds()
                }
                for p in self.positions.values()
            ]
        }

    def print_dashboard(self):
        """Print real-time dashboard to console"""
        stats = self.get_realtime_stats()

        # Clear screen (works on most terminals)
        os.system('cls' if os.name == 'nt' else 'clear')

        # Header
        print("=" * 80)
        print(f"📊 FATDOG PAPER TRADING DASHBOARD - {stats['mode']}")
        print(f"⏰ Last Update: {stats['timestamp']}")
        print("=" * 80)

        # Balance Section
        print("\n💰 BALANCE:")
        print(f"   Initial:    ${stats['balance']['initial']:,.2f}")
        print(f"   Current:    ${stats['balance']['current']:,.2f}")
        print(f"   Available:  ${stats['balance']['available']:,.2f}")
        print(f"   Portfolio:  ${stats['balance']['portfolio_value']:,.2f}")

        # Performance Section
        perf = stats['performance']
        pnl_color = "🟢" if perf['net_pnl'] >= 0 else "🔴"
        print(f"\n📈 PERFORMANCE:")
        print(f"   {pnl_color} Net P&L:     ${perf['net_pnl']:,.2f}")
        print(f"   Total Fees:   ${perf['total_fees']:,.2f}")
        print(f"   Win Rate:     {perf['win_rate']:.1f}%")
        print(f"   Total Trades: {perf['total_trades']}")
        print(f"   Today P&L:    ${perf['today_pnl']:,.2f}")

        # Positions Section
        pos = stats['positions']
        print(f"\n📊 POSITIONS:")
        print(f"   Open:         {pos['open']}")
        print(f"   Closed:       {pos['closed']}")
        print(f"   Exposure:     ${pos['exposure']:,.2f}")
        print(f"   Unrealized:   ${pos['unrealized_pnl']:,.2f}")

        # Open Positions Details
        if stats['open_positions']:
            print(f"\n📋 OPEN POSITIONS:")
            for p in stats['open_positions']:
                side_icon = "🟢" if p['side'] == 'buy' else "🔴"
                pnl_color = "🟢" if p['unrealized_pnl'] >= 0 else "🔴"
                print(f"   {side_icon} {p['symbol']} | Size: ${p['size']:,.0f} | "
                      f"Entry: ${p['entry_price']:.4f} | Current: ${p['current_price']:.4f} | "
                      f"{pnl_color} P&L: ${p['unrealized_pnl']:.2f}")
                if p['tp']:
                    print(f"      TP: ${p['tp']:.4f}")
                if p['sl']:
                    print(f"      SL: ${p['sl']:.4f}")
                if p['tsl']:
                    print(f"      TSL: ${p['tsl']:.4f}")

        # Recent Trades
        if len(self.closed_trades) > 0:
            print(f"\n📜 RECENT TRADES (Last 5):")
            for trade in self.closed_trades[-5:]:
                result_icon = "✅" if trade.pnl > 0 else "❌"
                print(f"   {result_icon} {trade.symbol} | "
                      f"Entry: ${trade.entry_price:.4f} | Exit: ${trade.exit_price:.4f} | "
                      f"P&L: ${trade.pnl:.2f} ({trade.pnl_percentage:+.2f}%) | "
                      f"Reason: {trade.exit_reason.upper()}")

        print("\n" + "=" * 80)
        print("Press Ctrl+C to exit paper trading mode")

    async def start_dashboard(self, update_interval: float = 2.0):
        """Start real-time dashboard display"""
        logger.info("[DRY RUN] 📊 Starting real-time paper trading dashboard...")

        try:
            while True:
                self.print_dashboard()
                await asyncio.sleep(update_interval)
        except KeyboardInterrupt:
            logger.info("[DRY RUN] 📊 Dashboard stopped by user")

    def export_trades(self, filename: Optional[str] = None) -> str:
        """Export all trades to CSV file"""
        if filename is None:
            filename = f"paper_trades_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        filepath = Path("exports") / filename
        filepath.parent.mkdir(exist_ok=True)

        # Convert trades to DataFrame
        trades_data = [t.to_dict() for t in self.closed_trades]
        df = pd.DataFrame(trades_data)

        # Save to CSV
        df.to_csv(filepath, index=False)

        logger.info(f"[DRY RUN] 📁 Exported {len(self.closed_trades)} trades to {filepath}")
        return str(filepath)
