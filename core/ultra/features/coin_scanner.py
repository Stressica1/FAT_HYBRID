"""
Institutional Coin Scanner Feature

Scans for high-volatility coins with 50x+ leverage.
Uses only institutional methods - no retail indicators.
"""

from typing import List, Dict, Optional
import time
import logging
import numpy as np

logger = logging.getLogger(__name__)


class CoinScanner:
    """
    Institutional coin scanner for high-volatility opportunities.

    Scoring factors:
    - Volatility (high/low range)
    - Momentum (24h change)
    - Leverage bonus (higher leverage = higher score)
    - NO retail indicators (RSI, MACD, etc.)
    """

    def __init__(self, config: Dict):
        """Initialize coin scanner with configuration parameters."""
        self.leverage_min = int(config.get("leverage_min", 50))
        self.max_coin_price = float(config.get("max_coin_price", 50.0))
        self.scan_interval = int(config.get("scan_interval", 60))
        self.top_n = int(config.get("top_n", 10))
        self.grid_mode = config.get("grid_mode", False)
        raw_excludes = config.get("exclude_symbols", []) or []
        self.exclude_symbols = {
            str(s).strip().upper() for s in raw_excludes if str(s).strip()
        }
        self.last_scan_time = 0
        self.top_coins: List[Dict] = []
        self.coin_rotation_index = 0

    async def scan_coins(self, exchange) -> Optional[List[Dict]]:
        """
        Scan for high-volatility coins with 50x+ leverage and price <= $50.

        Returns:
            List of qualified coins sorted by score
        """
        current_time = time.time()
        if current_time - self.last_scan_time < self.scan_interval:
            return self.top_coins

        self.last_scan_time = current_time

        try:
            # Get all markets
            markets = await exchange.load_markets()

            # Filter USDT perpetual futures
            futures = {
                sym: mkt
                for sym, mkt in markets.items()
                if mkt.get("swap") and sym.endswith("/USDT:USDT") and mkt.get("active")
            }

            logger.info(f"📊 SCANNING: Found {len(futures)} total USDT futures markets")

            if not futures:
                logger.warning("No USDT futures markets found during scan")
                return []

            # Get tickers for all symbols
            tickers = await exchange.fetch_tickers(list(futures.keys()))

            qualified = []
            for symbol, market in futures.items():
                if str(symbol).strip().upper() in self.exclude_symbols:
                    continue
                ticker = tickers.get(symbol)
                if not ticker:
                    continue

                # Check leverage requirement
                max_lev = market.get("limits", {}).get("leverage", {}).get("max", 20)
                if max_lev < self.leverage_min:
                    continue

                # Check price limit
                price = ticker.get("last", 0)
                if price > self.max_coin_price or price <= 0:
                    continue

                # Calculate volatility score (institutional method)
                high = ticker.get("high", price)
                low = ticker.get("low", price)
                change = ticker.get("percentage", 0) or 0

                # Volatility as price range percentage
                volatility = ((high - low) / low * 100) if low > 0 else 0

                # Get tick size and calculate tick percentage
                tick_size = market.get("precision", {}).get("price", 0.0001)
                tick_pct = (tick_size / price * 100) if price > 0 else 0

                # Use ticker change as momentum proxy (faster than OHLCV)
                momentum_15m = abs(change)  # Use ticker percentage as proxy
                momentum_1h = abs(change)  # Use ticker percentage as proxy

                # TODO: Add parallel OHLCV fetching later if needed
                # For now, use faster ticker-based momentum to avoid hanging

                # Leverage bonus for higher leverage
                lev_bonus = (
                    max(0, (max_lev - self.leverage_min) / self.leverage_min) * 5
                )

                # Composite score using all 4 metrics (edge mode weighting)
                # Volatility (45%), 15m momentum (20%), 1h momentum (20%), tick size (25%)
                score = (
                    volatility * 0.45 * 2.5  # Volatility weighted heavily
                    + momentum_15m * 0.20 * 2  # Short-term momentum
                    + momentum_1h * 0.20 * 2  # Medium-term momentum
                    + tick_pct
                    * 0.25
                    * 15  # Tick size weighted much higher for edge mode
                    + lev_bonus  # Leverage bonus
                )

                qualified.append(
                    {
                        "symbol": symbol,
                        "price": price,
                        "max_leverage": max_lev,
                        "volatility": volatility,
                        "score": round(score, 2),
                    }
                )

            logger.info(
                f"🔍 FILTERED: {len(qualified)} coins passed all filters from {len(futures)} total markets"
            )

            if not qualified:
                logger.warning("Coin scan completed, but no coins passed filters")
                return []

            # Sort by score
            qualified.sort(key=lambda x: x["score"], reverse=True)

            # Grid mode uses top 50 for edge mode, regular mode uses top 10
            if self.grid_mode:
                self.top_coins = qualified[:50]  # Increased to 50 for edge mode
                logger.info(
                    "🔥 EDGE MODE: Trading top 50 coins by volatility & momentum"
                )
            else:
                self.top_coins = qualified[: self.top_n]

            # Rotate selection for variety
            if self.top_coins:
                rotation_pool = (
                    self.top_coins[:15] if self.grid_mode else self.top_coins[:5]
                )
                self.coin_rotation_index = (self.coin_rotation_index + 1) % len(
                    rotation_pool
                )

                logger.info(f"✅ Top {len(self.top_coins)} coins scanned")
                for coin in self.top_coins:
                    logger.info(
                        f"  {coin['symbol']}: score={coin['score']}, vol={coin['volatility']:.1f}%"
                    )

            return self.top_coins

        except Exception as e:
            logger.error(f"❌ Coin scan error: {e}")
            return []

    def get_selected_coin(self) -> Optional[str]:
        """
        Get the currently selected coin for trading.

        Returns:
            Symbol string or None if no coins available
        """
        if not self.top_coins:
            return None

        rotation_pool = self.top_coins[:6] if self.grid_mode else self.top_coins[:5]
        if not rotation_pool:
            return None

        # Ensure index is within bounds
        if self.coin_rotation_index >= len(rotation_pool):
            self.coin_rotation_index = 0

        selected = rotation_pool[self.coin_rotation_index]

        return selected["symbol"]

    def get_top_coins(self) -> List[Dict]:
        """Get the current list of top coins."""
        return self.top_coins.copy()

    def update_config(self, config: Dict):
        """Update scanner configuration."""
        self.leverage_min = int(config.get("leverage_min", self.leverage_min))
        self.max_coin_price = float(config.get("max_coin_price", self.max_coin_price))
        self.scan_interval = int(config.get("scan_interval", self.scan_interval))
        self.top_n = int(config.get("top_n", self.top_n))
        self.grid_mode = config.get("grid_mode", self.grid_mode)
        raw_excludes = config.get("exclude_symbols", list(self.exclude_symbols)) or []
        self.exclude_symbols = {
            str(s).strip().upper() for s in raw_excludes if str(s).strip()
        }
