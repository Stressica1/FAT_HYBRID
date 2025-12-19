"""
Institutional Trading Signals - Enhanced Market Intelligence
Implements high-impact indicators using Bitget API data only
"""

import asyncio
import numpy as np
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import logging
from datetime import datetime, timedelta
import json

logger = logging.getLogger(__name__)


@dataclass
class InstitutionalSignals:
    """Container for all institutional trading signals"""

    # Funding Rate Analysis
    funding_velocity: float  # Rate of change in funding rate
    funding_acceleration: float  # Second derivative of funding rate
    funding_signal: str  # "BULLISH", "BEARISH", or "NEUTRAL"

    # Open Interest Analysis
    oi_delta_1h: float  # OI change in last hour (%)
    oi_delta_4h: float  # OI change in last 4 hours (%)
    oi_volume_ratio: float  # OI to Volume ratio
    oi_signal: str  # "ACCUMULATION", "DISTRIBUTION", or "NEUTRAL"

    # Liquidation Cascade
    cascade_probability: float  # Probability of liquidation cascade (0-1)
    cascade_strength: float  # Expected cascade strength (0-1)
    cascade_signal: str  # "CASCADE_RISK", "CLEAR", or "REVERSAL_POINT"

    # Order Flow Persistence
    flow_persistence: float  # Persistence of large orders (0-1)
    iceberg_detected: bool  # Iceberg order presence
    flow_signal: str  # "INSTITUTIONAL_BUY", "INSTITUTIONAL_SELL", or "RETAIL"

    # Overall Signal
    composite_institutional_score: float  # Overall score (0-100)
    institutional_bias: str  # "STRONG_BULL", "BULL", "NEUTRAL", "BEAR", "STRONG_BEAR"


class InstitutionalSignalAnalyzer:
    """
    Analyzes institutional signals using Bitget API data
    Provides edge through advanced metrics not available to retail traders
    """

    def __init__(self, executor):
        self.executor = executor
        self.funding_history = {}  # Store funding rate history
        self.oi_history = {}  # Store open interest history
        self.trade_flow_cache = {}  # Cache for trade flow analysis

    async def get_institutional_signals(self, symbol: str) -> InstitutionalSignals:
        """
        Get all institutional signals for a symbol

        Args:
            symbol: Trading symbol (e.g., "BTC/USDT:USDT")

        Returns:
            InstitutionalSignals with all calculated metrics
        """
        try:
            # Get all signals concurrently
            funding_vel, funding_acc, funding_sig = (
                await self._analyze_funding_velocity(symbol)
            )
            oi_1h, oi_4h, oi_ratio, oi_sig = await self._analyze_open_interest_deltas(
                symbol
            )
            cascade_prob, cascade_str, cascade_sig = (
                await self._detect_liquidation_cascade(symbol)
            )
            flow_persist, iceberg, flow_sig = (
                await self._analyze_order_flow_persistence(symbol)
            )

            # Calculate composite score
            comp_score, bias = self._calculate_composite_score(
                funding_sig, oi_sig, cascade_sig, flow_sig
            )

            return InstitutionalSignals(
                funding_velocity=funding_vel,
                funding_acceleration=funding_acc,
                funding_signal=funding_sig,
                oi_delta_1h=oi_1h,
                oi_delta_4h=oi_4h,
                oi_volume_ratio=oi_ratio,
                oi_signal=oi_sig,
                cascade_probability=cascade_prob,
                cascade_strength=cascade_str,
                cascade_signal=cascade_sig,
                flow_persistence=flow_persist,
                iceberg_detected=iceberg,
                flow_signal=flow_sig,
                composite_institutional_score=comp_score,
                institutional_bias=bias,
            )

        except Exception as e:
            logger.error(f"Failed to get institutional signals for {symbol}: {e}")
            import traceback

            traceback.print_exc()
            # Return neutral signals on error
            return InstitutionalSignals(
                funding_velocity=0.0,
                funding_acceleration=0.0,
                funding_signal="NEUTRAL",
                oi_delta_1h=0.0,
                oi_delta_4h=0.0,
                oi_volume_ratio=0.0,
                oi_signal="NEUTRAL",
                cascade_probability=0.0,
                cascade_strength=0.0,
                cascade_signal="CLEAR",
                flow_persistence=0.0,
                iceberg_detected=False,
                flow_signal="MIXED_INSTITUTIONAL",
                composite_institutional_score=50.0,
                institutional_bias="NEUTRAL",
            )

    async def _analyze_funding_velocity(self, symbol: str) -> Tuple[float, float, str]:
        """Analyze funding rate velocity and acceleration"""
        try:
            # Get ticker data which includes funding rate
            # Convert symbol to API format (BTC/USDT:USDT -> BTCUSDT)
            base_symbol = symbol.replace("/USDT:USDT", "").replace("/USDT", "")
            api_symbol = f"{base_symbol}USDT"

            # Get ticker data (includes funding rate)
            ticker_data = await self.executor._make_request(
                "GET",
                f"/api/v2/mix/market/ticker?symbol={api_symbol}&productType=USDT-FUTURES",
            )

            # DEBUG: Print raw response
            logger.debug(f"[DEBUG] Ticker API response for {api_symbol}: {ticker_data}")

            # Bitget wraps data in 'data' field
            if isinstance(ticker_data, dict) and "data" in ticker_data:
                ticker_data = ticker_data["data"]
                # If data is a list, take first element
                if isinstance(ticker_data, list) and ticker_data:
                    ticker_data = ticker_data[0]

            # Extract funding rate from ticker data
            current_rate = float(
                ticker_data.get("fundingRate", 0)
                if isinstance(ticker_data, dict)
                else 0
            )

            # Store in history
            if symbol not in self.funding_history:
                self.funding_history[symbol] = []

            self.funding_history[symbol].append(
                {"rate": current_rate, "timestamp": datetime.now()}
            )

            # Keep only last 24 hours of data
            cutoff = datetime.now() - timedelta(hours=24)
            self.funding_history[symbol] = [
                h for h in self.funding_history[symbol] if h["timestamp"] > cutoff
            ]

            # Calculate velocity and acceleration
            if len(self.funding_history[symbol]) >= 3:
                # Get last 3 rates
                rates = [h["rate"] for h in self.funding_history[symbol][-3:]]

                # Velocity (first derivative)
                velocity = rates[-1] - rates[-2]

                # Acceleration (second derivative)
                acceleration = rates[-1] - 2 * rates[-2] + rates[-3]

                # Generate signal
                if velocity > 0.0001 and acceleration > 0:
                    signal = "BULLISH"
                elif velocity < -0.0001 and acceleration < 0:
                    signal = "BEARISH"
                else:
                    signal = "NEUTRAL"

                return velocity, acceleration, signal

            # Return current rate as velocity for first run
            if len(self.funding_history[symbol]) >= 1:
                current_rate = self.funding_history[symbol][-1]["rate"]
                # Use current rate as proxy for velocity on first run
                return current_rate * 100000, 0.0, "NEUTRAL"  # Scale for display

            return 0.0, 0.0, "NEUTRAL"

        except Exception as e:
            logger.error(f"[DEBUG] Funding velocity error for {symbol}: {e}")
            logger.error(f"Funding velocity analysis failed: {e}")
            return 0.0, 0.0, "NEUTRAL"

    async def _analyze_open_interest_deltas(
        self, symbol: str
    ) -> Tuple[float, float, float, str]:
        """Analyze open interest changes and OI/Volume ratio"""
        try:
            # Convert symbol to API format (BTC/USDT:USDT -> BTCUSDT)
            api_symbol = symbol.replace("/USDT:USDT", "USDT")

            # Get current open interest
            oi_data = await self.executor._make_request(
                "GET",
                f"/api/v2/mix/market/open-interest?symbol={api_symbol}&productType=USDT-FUTURES",
            )

            # DEBUG: Print raw response
            logger.debug(f"[DEBUG] OI API response for {api_symbol}: {oi_data}")

            # Bitget wraps data in 'data' field, may be list or dict
            if isinstance(oi_data, dict) and "data" in oi_data:
                oi_data = oi_data["data"]
                # OI data uses openInterestList structure
                if isinstance(oi_data, dict) and "openInterestList" in oi_data:
                    oi_list = oi_data["openInterestList"]
                    if oi_list and len(oi_list) > 0:
                        oi_data = oi_list[0]
                # If data is a list, take first element
                elif isinstance(oi_data, list) and oi_data:
                    oi_data = oi_data[0]

            current_oi = float(
                oi_data.get("size", oi_data.get("openInterest", 0))
                if isinstance(oi_data, dict)
                else 0
            )

            # Get 24h volume for ratio
            ticker_data = await self.executor._make_request(
                "GET",
                f"/api/v2/mix/market/ticker?symbol={api_symbol}&productType=USDT-FUTURES",
            )

            # DEBUG: Print raw response
            logger.debug(f"[DEBUG] Ticker API response for {api_symbol}: {ticker_data}")

            # Bitget wraps data in 'data' field, may be list or dict
            if isinstance(ticker_data, dict) and "data" in ticker_data:
                ticker_data = ticker_data["data"]
                # If data is a list, take first element
                if isinstance(ticker_data, list) and ticker_data:
                    ticker_data = ticker_data[0]

            volume_24h = float(
                ticker_data.get("volume", 0) if isinstance(ticker_data, dict) else 0
            )
            oi_volume_ratio = current_oi / max(volume_24h, 1)

            # Store OI history
            if symbol not in self.oi_history:
                self.oi_history[symbol] = []

            self.oi_history[symbol].append(
                {"oi": current_oi, "timestamp": datetime.now()}
            )

            # Keep last 4 hours
            cutoff = datetime.now() - timedelta(hours=4)
            self.oi_history[symbol] = [
                h for h in self.oi_history[symbol] if h["timestamp"] > cutoff
            ]

            # Calculate deltas
            if len(self.oi_history[symbol]) >= 2:
                current_oi = float(self.oi_history[symbol][-1]["oi"])
                oi_1h_ago = (
                    float(self.oi_history[symbol][-2]["oi"])
                    if len(self.oi_history[symbol]) > 1
                    else current_oi
                )

                # Calculate 1h and 4h deltas
                oi_delta_1h = ((current_oi - oi_1h_ago) / max(oi_1h_ago, 1)) * 100

                # For 4h, we need more history
                oi_4h_ago = (
                    float(self.oi_history[symbol][0]["oi"])
                    if len(self.oi_history[symbol]) > 0
                    else current_oi
                )
                oi_delta_4h = ((current_oi - oi_4h_ago) / max(oi_4h_ago, 1)) * 100

                # Generate signal
                if oi_delta_1h > 2 and oi_delta_4h > 5:
                    signal = "ACCUMULATION"
                elif oi_delta_1h < -2 and oi_delta_4h < -5:
                    signal = "DISTRIBUTION"
                else:
                    signal = "NEUTRAL"

                return oi_delta_1h, oi_delta_4h, oi_volume_ratio, signal

            # Return current OI as delta for first run
            if len(self.oi_history[symbol]) >= 1:
                current_oi = float(self.oi_history[symbol][-1]["oi"])
                # Use current OI as proxy for delta on first run
                return (
                    current_oi / 1000000,
                    0.0,
                    oi_volume_ratio,
                    "NEUTRAL",
                )  # Scale to % for display

            return 0.0, 0.0, oi_volume_ratio, "NEUTRAL"

        except Exception as e:
            logger.error(f"[DEBUG] OI delta error for {symbol}: {e}")
            logger.error(f"OI delta analysis failed: {e}")
            return 0.0, 0.0, 0.0, "NEUTRAL"

    async def _detect_liquidation_cascade(
        self, symbol: str
    ) -> Tuple[float, float, str]:
        """Detect potential liquidation cascades"""
        try:
            # Get recent price data with timeout protection
            # Use executor's fetch_ohlcv method instead of exchange
            candles = await asyncio.wait_for(
                self.executor.fetch_ohlcv(symbol, "5m", limit=12), timeout=15.0
            )  # Last 1 hour of 5-minute candles

            if len(candles) < 12:
                return 0.0, 0.0, "CLEAR"

            # Calculate price drops and OI changes
            price_changes = []
            for i in range(1, len(candles)):
                # Convert prices to float (API returns strings)
                current_price = float(candles[i][4])
                previous_price = float(candles[i - 1][4])
                price_change = (current_price - previous_price) / previous_price
                price_changes.append(price_change)

            # Get OI history for correlation
            if symbol in self.oi_history and len(self.oi_history[symbol]) >= 2:
                oi_current = float(self.oi_history[symbol][-1]["oi"])
                oi_previous = float(self.oi_history[symbol][-2]["oi"])
                oi_change = oi_current - oi_previous
                oi_change_pct = (oi_change / max(oi_previous, 1)) * 100
            else:
                oi_change_pct = 0

            # Cascade detection logic
            # Look for rapid price drops with OI decrease
            max_drop = min(price_changes)
            sudden_drops = sum(
                1 for change in price_changes if change < -0.01
            )  # >1% drops

            cascade_probability = 0.0
            cascade_strength = 0.0

            if sudden_drops >= 3 and max_drop < -0.02:  # Multiple 1%+ drops
                cascade_probability = 0.7
                cascade_strength = abs(max_drop) * 10

                # Stronger signal if OI also dropping
                if oi_change_pct < -5:
                    cascade_probability = 0.9
                    cascade_strength *= 1.5

            # Generate signal
            if cascade_probability > 0.8:
                signal = "CASCADE_RISK"
            elif cascade_probability > 0.5 and max_drop < -0.03:
                signal = "REVERSAL_POINT"
            else:
                signal = "CLEAR"

            return cascade_probability, min(cascade_strength, 1.0), signal

        except Exception as e:
            logger.error(f"[DEBUG] Liquidation cascade error for {symbol}: {e}")
            logger.error(f"Liquidation cascade detection failed: {e}")
            return 0.0, 0.0, "CLEAR"

    async def _analyze_order_flow_persistence(
        self, symbol: str
    ) -> Tuple[float, bool, str]:
        """Analyze order flow for institutional activity"""
        try:
            # This would require WebSocket trade data
            # For now, use available orderbook metrics as proxy

            # Get orderbook with timeout protection
            # Use executor's fetch_order_book method instead of exchange
            orderbook = await asyncio.wait_for(
                self.executor.fetch_order_book(symbol, limit=20), timeout=15.0
            )

            bids = orderbook["bids"]
            asks = orderbook["asks"]

            # Analyze bid/ask wall persistence
            # Look for large orders that persist

            # Calculate average order size at top 5 levels
            bid_sizes = [float(bid[1]) for bid in bids[:5]]
            ask_sizes = [float(ask[1]) for ask in asks[:5]]

            avg_bid_size = np.mean(bid_sizes)
            avg_ask_size = np.mean(ask_sizes)

            # Detect potential iceberg orders
            # Look for similar-sized orders at multiple levels
            bid_size_variance = np.var(bid_sizes)
            ask_size_variance = np.var(ask_sizes)

            # Low variance with large size suggests iceberg orders
            iceberg_detected = (avg_bid_size > 100 and bid_size_variance < 50) or (
                avg_ask_size > 100 and ask_size_variance < 50
            )

            # Calculate flow persistence
            # Higher persistence when large orders dominate
            total_volume = sum(bid_sizes) + sum(ask_sizes)
            large_order_ratio = max(bid_sizes + ask_sizes) / max(total_volume, 1)
            flow_persistence = min(large_order_ratio * 2, 1.0)

            # Generate signal
            if iceberg_detected:
                if avg_bid_size > avg_ask_size:
                    signal = "INSTITUTIONAL_BUY"
                else:
                    signal = "INSTITUTIONAL_SELL"
            elif flow_persistence > 0.5:
                signal = (
                    "INSTITUTIONAL_BUY"
                    if avg_bid_size > avg_ask_size
                    else "INSTITUTIONAL_SELL"
                )
            else:
                signal = "MIXED_INSTITUTIONAL"

            return flow_persistence, iceberg_detected, signal

        except Exception as e:
            logger.error(f"[DEBUG] Order flow persistence error for {symbol}: {e}")
            logger.error(f"Order flow persistence analysis failed: {e}")
            return 0.0, False, "MIXED_INSTITUTIONAL"

    def _calculate_composite_score(
        self, funding_sig: str, oi_sig: str, cascade_sig: str, flow_sig: str
    ) -> Tuple[float, str]:
        """Calculate overall institutional signal score"""

        # Signal weights
        weights = {
            "BULLISH": 20,
            "BEARISH": -20,
            "ACCUMULATION": 25,
            "DISTRIBUTION": -25,
            "CASCADE_RISK": -30,
            "REVERSAL_POINT": 15,
            "INSTITUTIONAL_BUY": 20,
            "INSTITUTIONAL_SELL": -20,
            "NEUTRAL": 0,
            "CLEAR": 0,
            "RETAIL": 0,
        }

        # Calculate weighted score
        score = 50  # Base score
        score += weights.get(funding_sig, 0)
        score += weights.get(oi_sig, 0)
        score += weights.get(cascade_sig, 0)
        score += weights.get(flow_sig, 0)

        # Convert to 0-100 scale
        score = max(0, min(100, score))

        # Determine bias
        if score >= 80:
            bias = "STRONG_BULL"
        elif score >= 60:
            bias = "BULL"
        elif score <= 20:
            bias = "STRONG_BEAR"
        elif score <= 40:
            bias = "BEAR"
        else:
            bias = "NEUTRAL"

        return score, bias
