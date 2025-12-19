#!/usr/bin/env python3
"""
FUTURES DATA STRUCTURES - FATDOG V2
==================================
Complete futures-specific data structures for USDT-FUTURES trading.
Includes ticker data, OHLCV data, position tracking, and funding rates.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Any
from decimal import Decimal
from datetime import datetime
from enum import Enum


class PositionSide(Enum):
    """Position side for futures trading"""

    LONG = "long"
    SHORT = "short"
    NET = "net"


class OrderType(Enum):
    """Futures order types"""

    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_MARKET = "stop_market"
    TAKE_PROFIT = "take_profit"
    TAKE_PROFIT_MARKET = "take_profit_market"
    TRAILING_STOP = "trailing_stop"


@dataclass
class FuturesTickerData:
    """Futures ticker data structure"""

    symbol: str
    last_price: Decimal
    bid_price: Decimal
    ask_price: Decimal
    bid_size: Decimal
    ask_size: Decimal
    volume_24h: Decimal
    volume_24h_usdt: Decimal
    high_24h: Decimal
    low_24h: Decimal
    open_24h: Decimal
    change_24h: Decimal
    change_pct_24h: Decimal
    open_interest: Decimal
    funding_rate: Optional[Decimal] = None
    next_funding_time: Optional[datetime] = None
    mark_price: Optional[Decimal] = None
    index_price: Optional[Decimal] = None
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()

    @classmethod
    def from_bitget_data(cls, data: Dict[str, Any]) -> "FuturesTickerData":
        """Create from Bitget WebSocket ticker data"""
        return cls(
            symbol=data.get("instId", ""),
            last_price=Decimal(str(data.get("last", "0"))),
            bid_price=Decimal(str(data.get("bidPx", "0"))),
            ask_price=Decimal(str(data.get("askPx", "0"))),
            bid_size=Decimal(str(data.get("bidSz", "0"))),
            ask_size=Decimal(str(data.get("askSz", "0"))),
            volume_24h=Decimal(str(data.get("baseVolume", "0"))),
            volume_24h_usdt=Decimal(str(data.get("quoteVolume", "0"))),
            high_24h=Decimal(str(data.get("high24h", "0"))),
            low_24h=Decimal(str(data.get("low24h", "0"))),
            open_24h=Decimal(str(data.get("open24h", "0"))),
            change_24h=Decimal(str(data.get("change24h", "0"))),
            change_pct_24h=Decimal(str(data.get("changePct24h", "0"))),
            open_interest=Decimal(str(data.get("openInt", "0"))),
            funding_rate=(
                Decimal(str(data.get("fundingRate", "0")))
                if data.get("fundingRate")
                else None
            ),
            mark_price=(
                Decimal(str(data.get("markPx", "0"))) if data.get("markPx") else None
            ),
            index_price=(
                Decimal(str(data.get("indexPx", "0"))) if data.get("indexPx") else None
            ),
        )


@dataclass
class FuturesOHLCVData:
    """Futures OHLCV (candlestick) data structure"""

    symbol: str
    interval: str
    open_time: datetime
    close_time: datetime
    open_price: Decimal
    high_price: Decimal
    low_price: Decimal
    close_price: Decimal
    volume: Decimal
    volume_usdt: Decimal
    is_closed: bool = True
    trades_count: int = 0

    @classmethod
    def from_bitget_candle(
        cls, data: List[str], symbol: str, interval: str
    ) -> "FuturesOHLCVData":
        """Create from Bitget candlestick data"""
        # Bitget format: [timestamp, open, high, low, close, volume, volume_usdt, confirm]
        return cls(
            symbol=symbol,
            interval=interval,
            open_time=datetime.fromtimestamp(int(data[0]) / 1000),
            close_time=datetime.fromtimestamp(
                int(data[0]) / 1000
            ),  # Same as open for klines
            open_price=Decimal(str(data[1])),
            high_price=Decimal(str(data[2])),
            low_price=Decimal(str(data[3])),
            close_price=Decimal(str(data[4])),
            volume=Decimal(str(data[5])),
            volume_usdt=Decimal(str(data[6])),
            is_closed=data[7] == "1" if len(data) > 7 else True,
        )


@dataclass
class FuturesPositionData:
    """Futures position tracking data"""

    symbol: str
    position_side: PositionSide
    size: Decimal
    notional_value: Decimal
    entry_price: Decimal
    mark_price: Decimal
    unrealized_pnl: Decimal
    percentage_pnl: Decimal
    margin: Decimal
    margin_ratio: Decimal
    leverage: Decimal
    liquidation_price: Decimal
    bankrupt_price: Decimal
    adl_ranking: int
    is_auto_add_margin: bool
    position_value: Decimal
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()

    @classmethod
    def from_bitget_position(cls, data: Dict[str, Any]) -> "FuturesPositionData":
        """Create from Bitget position data"""
        return cls(
            symbol=data.get("instId", ""),
            position_side=PositionSide(data.get("posSide", "net")),
            size=Decimal(str(data.get("pos", "0"))),
            notional_value=Decimal(str(data.get("notionalUsd", "0"))),
            entry_price=Decimal(str(data.get("avgPx", "0"))),
            mark_price=Decimal(str(data.get("markPx", "0"))),
            unrealized_pnl=Decimal(str(data.get("upl", "0"))),
            percentage_pnl=Decimal(str(data.get("uplRatio", "0"))),
            margin=Decimal(str(data.get("margin", "0"))),
            margin_ratio=Decimal(str(data.get("mgnRatio", "0"))),
            leverage=Decimal(str(data.get("leverage", "0"))),
            liquidation_price=Decimal(str(data.get("liqPx", "0"))),
            bankrupt_price=Decimal(str(data.get("bkrPx", "0"))),
            adl_ranking=int(data.get("adlRank", 0)),
            is_auto_add_margin=data.get("autoAddPos", "0") == "1",
            position_value=Decimal(str(data.get("positionValue", "0"))),
        )


@dataclass
class FuturesFundingRateData:
    """Futures funding rate data"""

    symbol: str
    funding_rate: Decimal
    funding_rate_percentage: Decimal
    next_funding_time: datetime
    mark_price: Decimal
    index_price: Decimal
    interval: int = 8  # Hours between funding
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()

    @classmethod
    def from_bitget_funding(cls, data: Dict[str, Any]) -> "FuturesFundingRateData":
        """Create from Bitget funding rate data"""
        funding_rate = Decimal(str(data.get("fundingRate", "0")))
        return cls(
            symbol=data.get("instId", ""),
            funding_rate=funding_rate,
            funding_rate_percentage=funding_rate * 100,
            next_funding_time=datetime.fromtimestamp(
                int(data.get("nextFundingTime", "0")) / 1000
            ),
            mark_price=Decimal(str(data.get("fundingMarkPx", "0"))),
            index_price=Decimal(str(data.get("indexPx", "0"))),
        )


@dataclass
class FuturesOrderData:
    """Futures order data structure"""

    symbol: str
    order_id: str
    client_order_id: str
    order_type: OrderType
    side: str  # buy/sell
    position_side: PositionSide
    size: Decimal
    price: Optional[Decimal]
    filled_size: Decimal
    remaining_size: Decimal
    average_fill_price: Decimal
    status: str
    leverage: Optional[Decimal] = None
    time_in_force: str = "GTC"
    reduce_only: bool = False
    close_position: bool = False
    price_protect: bool = False
    created_time: datetime = None
    updated_time: datetime = None

    @classmethod
    def from_bitget_order(cls, data: Dict[str, Any]) -> "FuturesOrderData":
        """Create from Bitget order data"""
        return cls(
            symbol=data.get("instId", ""),
            order_id=data.get("orderId", ""),
            client_order_id=data.get("clOrdId", ""),
            order_type=OrderType(data.get("ordType", "market")),
            side=data.get("side", ""),
            position_side=PositionSide(data.get("posSide", "net")),
            size=Decimal(str(data.get("sz", "0"))),
            price=Decimal(str(data.get("px", "0"))) if data.get("px") else None,
            filled_size=Decimal(str(data.get("fillSz", "0"))),
            remaining_size=Decimal(str(data.get("remainSz", "0"))),
            average_fill_price=Decimal(str(data.get("avgPx", "0"))),
            status=data.get("state", ""),
            leverage=(
                Decimal(str(data.get("leverage", "0")))
                if data.get("leverage")
                else None
            ),
            time_in_force=data.get("tdMode", "GTC"),
            reduce_only=data.get("reduceOnly", "0") == "1",
            close_position=data.get("closeOrder", "0") == "1",
            price_protect=data.get("priceProtect", "0") == "1",
            created_time=(
                datetime.fromtimestamp(int(data.get("cTime", "0")) / 1000)
                if data.get("cTime")
                else None
            ),
            updated_time=(
                datetime.fromtimestamp(int(data.get("uTime", "0")) / 1000)
                if data.get("uTime")
                else None
            ),
        )


class FuturesDataProcessor:
    """Processor for futures WebSocket data"""

    @staticmethod
    def process_ticker_message(data: Dict[str, Any]) -> FuturesTickerData:
        """Process ticker WebSocket message"""
        if "data" in data:
            # Bitget WebSocket format
            ticker_data = (
                data["data"][0] if isinstance(data["data"], list) else data["data"]
            )
            return FuturesTickerData.from_bitget_data(ticker_data)
        else:
            # Direct ticker data
            return FuturesTickerData.from_bitget_data(data)

    @staticmethod
    def process_candle_message(data: Dict[str, Any]) -> List[FuturesOHLCVData]:
        """Process candlestick WebSocket message"""
        candles = []
        if "data" in data:
            for candle in data["data"]:
                symbol = data.get("arg", {}).get("instId", "")
                channel = data.get("arg", {}).get("channel", "")
                interval = channel.replace("candle", "")
                candles.append(
                    FuturesOHLCVData.from_bitget_candle(candle, symbol, interval)
                )
        return candles

    @staticmethod
    def process_position_message(data: Dict[str, Any]) -> List[FuturesPositionData]:
        """Process position WebSocket message"""
        positions = []
        if "data" in data:
            for pos_data in data["data"]:
                positions.append(FuturesPositionData.from_bitget_position(pos_data))
        return positions

    @staticmethod
    def process_funding_message(data: Dict[str, Any]) -> FuturesFundingRateData:
        """Process funding rate WebSocket message"""
        if "data" in data:
            funding_data = (
                data["data"][0] if isinstance(data["data"], list) else data["data"]
            )
            return FuturesFundingRateData.from_bitget_funding(funding_data)
        else:
            return FuturesFundingRateData.from_bitget_funding(data)

    @staticmethod
    def process_order_message(data: Dict[str, Any]) -> List[FuturesOrderData]:
        """Process order WebSocket message"""
        orders = []
        if "data" in data:
            for order_data in data["data"]:
                orders.append(FuturesOrderData.from_bitget_order(order_data))
        return orders


# Symbol validation for USDT-FUTURES
def validate_futures_symbol(symbol: str) -> bool:
    """Validate USDT-FUTURES symbol format"""
    return symbol.endswith("_UMCBL") and len(symbol) > 8


def normalize_symbol(symbol: str) -> str:
    """Normalize symbol to USDT-FUTURES format"""
    if not symbol.endswith("_UMCBL"):
        if symbol.endswith("USDT"):
            return f"{symbol}_UMCBL"
    return symbol


# Batch processing utilities
def process_ticker_batch(
    ticker_data_list: List[Dict[str, Any]],
) -> List[FuturesTickerData]:
    """Process multiple ticker data points"""
    return [
        FuturesDataProcessor.process_ticker_message({"data": [data]})
        for data in ticker_data_list
    ]


def process_candle_batch(
    candle_data_list: List[Dict[str, Any]],
) -> List[FuturesOHLCVData]:
    """Process multiple candlestick data points"""
    all_candles = []
    for candle_data in candle_data_list:
        all_candles.extend(FuturesDataProcessor.process_candle_message(candle_data))
    return all_candles


# Export all structures
__all__ = [
    "FuturesTickerData",
    "FuturesOHLCVData",
    "FuturesPositionData",
    "FuturesFundingRateData",
    "FuturesOrderData",
    "FuturesDataProcessor",
    "PositionSide",
    "OrderType",
    "validate_futures_symbol",
    "normalize_symbol",
    "process_ticker_batch",
    "process_candle_batch",
]
