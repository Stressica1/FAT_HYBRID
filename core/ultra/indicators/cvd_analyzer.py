"""
Cumulative Volume Delta Analyzer
The single most predictive institutional signal for short-term price movement
"""

import asyncio
import websockets
import json
import numpy as np
from collections import deque
from typing import Dict, List, Optional, Tuple
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class CVDAnalyzer:
    """
    Analyzes Cumulative Volume Delta from real-time trade stream
    CVD = (Buy Volume - Sell Volume) / Total Volume

    Professional insight:
    - Positive CVD with price down = accumulation (bullish signal)
    - Negative CVD with price up = distribution (bearish signal)
    - Divergence between CVD and price = highest alpha setup
    """

    def __init__(self):
        self.trade_buffer: deque = deque(maxlen=1000)
        self.cvd_history: deque = deque(maxlen=100)
        self.price_history: deque = deque(maxlen=100)
        self.is_connected = False

    async def connect_bitget_trades(self, symbol: str):
        """Connect to Bitget WebSocket trade stream"""
        try:
            # Convert symbol for WebSocket
            ws_symbol = symbol.replace("/", "").lower()
            ws_url = f"wss://ws.bitget.com/spot/v1/stream"

            # Subscribe to trades
            subscribe_msg = {
                "op": "subscribe",
                "args": [{"instType": "SP", "channel": "trade", "instId": ws_symbol}],
            }

            async with websockets.connect(ws_url) as ws:
                await ws.send(json.dumps(subscribe_msg))
                self.is_connected = True
                logger.info(f"✅ CVD Analyzer connected to {symbol} trades")

                while self.is_connected:
                    try:
                        message = await ws.recv()
                        data = json.loads(message)

                        if data.get("data") and data["data"].get("trade"):
                            for trade in data["data"]["trade"]:
                                self._process_trade(trade)

                    except Exception as e:
                        logger.error(f"CVD processing error: {e}")

        except Exception as e:
            logger.error(f"Failed to connect CVD analyzer: {e}")
            self.is_connected = False

    def _process_trade(self, trade: Dict):
        """Process individual trade for CVD calculation"""
        try:
            price = float(trade.get("price", 0))
            size = float(trade.get("size", 0))
            side = trade.get("side")  # 'buy' or 'sell'

            if price > 0 and size > 0:
                # Calculate delta contribution
                delta = size if side == "buy" else -size

                # Store trade
                self.trade_buffer.append(
                    {
                        "price": price,
                        "size": size,
                        "delta": delta,
                        "time": datetime.now(),
                    }
                )

                # Update CVD
                if len(self.trade_buffer) > 1:
                    recent_trades = list(self.trade_buffer)[-100:]  # Last 100 trades
                    total_volume = sum(t["size"] for t in recent_trades)
                    cvd = sum(t["delta"] for t in recent_trades)

                    # Normalize CVD (-1 to +1)
                    normalized_cvd = cvd / max(total_volume, 1)

                    self.cvd_history.append(normalized_cvd)
                    self.price_history.append(price)

        except Exception as e:
            logger.error(f"Trade processing error: {e}")

    def get_cvd_signal(self) -> Dict:
        """Get current CVD signal with divergence detection"""
        if len(self.cvd_history) < 10:
            return {
                "cvd_value": 0,
                "signal": "NEUTRAL",
                "divergence": False,
                "strength": 0,
            }

        current_cvd = self.cvd_history[-1]
        cvd_trend = np.mean(list(self.cvd_history)[-5:]) - np.mean(
            list(self.cvd_history)[-20:-5]
        )
        price_trend = np.mean(list(self.price_history)[-5:]) - np.mean(
            list(self.price_history)[-20:-5]
        )

        # Detect divergence (highest alpha signal)
        divergence = False
        if cvd_trend > 0.01 and price_trend < -0.005:
            # CVD rising but price falling = accumulation
            divergence = True
            signal = "STRONG_BULL"
            strength = abs(cvd_trend) * 100
        elif cvd_trend < -0.01 and price_trend > 0.005:
            # CVD falling but price rising = distribution
            divergence = True
            signal = "STRONG_BEAR"
            strength = abs(cvd_trend) * 100
        elif current_cvd > 0.1:
            signal = "BULL"
            strength = current_cvd * 50
        elif current_cvd < -0.1:
            signal = "BEAR"
            strength = abs(current_cvd) * 50
        else:
            signal = "NEUTRAL"
            strength = 0

        return {
            "cvd_value": current_cvd,
            "signal": signal,
            "divergence": divergence,
            "strength": strength,
            "cvd_trend": cvd_trend,
            "price_trend": price_trend,
        }

    def disconnect(self):
        """Disconnect from trade stream"""
        self.is_connected = False
