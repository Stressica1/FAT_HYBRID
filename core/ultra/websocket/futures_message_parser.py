"""
FATDOG V2 FUTURES WEBSOCKET MESSAGE PARSER
===========================================

Extracted from realtime_websocket_trader.py to fill critical gap in FATDOG.py
Handles Bitget V2 WebSocket messages for USDT-FUTURES trading.
"""

import json
import logging
from datetime import datetime
from typing import Dict, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class FuturesTickerData:
    """Futures ticker data from Bitget WebSocket"""
    symbol: str
    last_price: float = 0.0
    bid_price: float = 0.0
    ask_price: float = 0.0
    volume_24h: float = 0.0
    change_24h: float = 0.0
    change_pct_24h: float = 0.0
    high_24h: float = 0.0
    low_24h: float = 0.0
    open_interest: float = 0.0
    funding_rate: float = 0.0
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()

class FuturesWebSocketParser:
    """
    Parser for Bitget V2 WebSocket futures messages.
    Extracts ticker and OHLCV data for real-time trading.
    """

    def __init__(self):
        self.tickers: Dict[str, FuturesTickerData] = {}

    def parse_message(self, message: str) -> Optional[FuturesTickerData]:
        """
        Parse incoming WebSocket message and extract ticker data.

        Args:
            message: Raw WebSocket message string

        Returns:
            FuturesTickerData if valid ticker data, None otherwise
        """
        try:
            data = json.loads(message)

            # Handle different message types
            if data.get('action') in ['snapshot', 'update']:
                return self._parse_ticker_data(data)
            elif data.get('event') == 'subscribe':
                logger.debug(f"Subscription confirmation: {data}")
                return None
            elif data.get('arg', {}).get('channel') == 'ticker':
                return self._parse_ticker_data(data)
            else:
                logger.debug(f"Ignoring message type: {data.get('action', 'unknown')}")
                return None

        except json.JSONDecodeError as e:
            logger.error(f"JSON decode error: {e}")
            return None
        except Exception as e:
            logger.error(f"Error parsing message: {e}")
            return None

    def _parse_ticker_data(self, data: Dict[str, Any]) -> Optional[FuturesTickerData]:
        """Extract ticker data from WebSocket message"""
        try:
            if 'data' not in data or not data['data']:
                return None

            ticker_data = data['data'][0]
            symbol = ticker_data.get('instId', '')

            if not symbol:
                return None

            # Create or update ticker
            if symbol not in self.tickers:
                self.tickers[symbol] = FuturesTickerData(symbol=symbol)

            # Update with real data
            ticker = self.tickers[symbol]
            ticker.last_price = float(ticker_data.get('lastPr', 0))
            ticker.bid_price = float(ticker_data.get('bidPr', 0))
            ticker.ask_price = float(ticker_data.get('askPr', 0))
            ticker.volume_24h = float(ticker_data.get('baseVolume', 0))
            ticker.change_24h = float(ticker_data.get('change24h', 0))
            ticker.change_pct_24h = float(ticker_data.get('change24h', 0)) * 100
            ticker.high_24h = float(ticker_data.get('high24h', 0))
            ticker.low_24h = float(ticker_data.get('low24h', 0))
            ticker.open_interest = float(ticker_data.get('holdingAmount', 0))
            ticker.funding_rate = float(ticker_data.get('fundingRate', 0))
            ticker.timestamp = datetime.now()

            return ticker

        except Exception as e:
            logger.error(f"Error parsing ticker data: {e}")
            return None

    def parse_candlestick_data(self, message: str) -> Optional[Dict[str, Any]]:
        """
        Parse OHLCV candlestick data from WebSocket.

        Args:
            message: Raw WebSocket message string

        Returns:
            Dictionary with OHLCV data if valid, None otherwise
        """
        try:
            data = json.loads(message)

            if data.get('arg', {}).get('channel') == 'candle1m':
                if 'data' in data and data['data']:
                    candle_data = data['data'][0]
                    return {
                        'symbol': data['arg'].get('instId'),
                        'timestamp': int(candle_data[0]),
                        'open': float(candle_data[1]),
                        'high': float(candle_data[2]),
                        'low': float(candle_data[3]),
                        'close': float(candle_data[4]),
                        'volume': float(candle_data[5]),
                        'volume_ccy': float(candle_data[6])
                    }

            return None

        except Exception as e:
            logger.error(f"Error parsing candlestick data: {e}")
            return None

    def get_ticker(self, symbol: str) -> Optional[FuturesTickerData]:
        """Get current ticker data for a symbol"""
        return self.tickers.get(symbol)

    def get_all_tickers(self) -> Dict[str, FuturesTickerData]:
        """Get all current ticker data"""
        return self.tickers.copy()

    def clear_old_data(self, max_age_minutes: int = 5):
        """Clear ticker data older than specified minutes"""
        cutoff_time = datetime.now().timestamp() - (max_age_minutes * 60)

        symbols_to_remove = []
        for symbol, ticker in self.tickers.items():
            if ticker.timestamp.timestamp() < cutoff_time:
                symbols_to_remove.append(symbol)

        for symbol in symbols_to_remove:
            del self.tickers[symbol]
            logger.debug(f"Removed stale ticker data for {symbol}")
