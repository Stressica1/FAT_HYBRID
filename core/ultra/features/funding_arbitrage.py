"""
Funding Rate Arbitrage Feature

Detects extreme funding rates and trades against retail funding frenzy.
Institutional strategy to extract profits from funding inefficiencies.
"""

from typing import Dict, Optional
import time
import logging

logger = logging.getLogger(__name__)


class FundingArbitrage:
    """
    Funding rate arbitrage detector and signal generator.

    When funding is extreme (>1%), fade the crowd for immediate profit.
    """

    def __init__(self, config: Dict):
        """Initialize funding arbitrage with configuration parameters."""
        self.funding_arbitrage = bool(config.get("funding_arbitrage", False))
        self.extreme_funding_threshold = float(
            config.get("extreme_funding_threshold", 0.01)
        )
        self.fade_extreme_funding = bool(config.get("fade_extreme_funding", True))
        self.collect_funding = bool(config.get("collect_funding", False))
        self.funding_cache: Dict[str, tuple] = {}  # symbol -> (timestamp, rate)

    async def check_funding_arbitrage(
        self, symbol: str, get_funding_rate_func
    ) -> Optional[str]:
        """
        Check for funding rate arbitrage opportunities.

        When funding is extreme (>1%), fade the crowd:
        - High positive funding: SHORT (crowd is long)
        - High negative funding: LONG (crowd is short)

        Args:
            symbol: Trading symbol to check
            get_funding_rate_func: Async function to get funding rate

        Returns:
            "BUY" or "SELL" if arbitrage opportunity, None otherwise
        """
        if not self.funding_arbitrage:
            return None

        try:
            # Get funding rate for current symbol
            funding_rate = await get_funding_rate_func(symbol)

            if funding_rate is None:
                return None

            # Check if funding is extreme
            if abs(funding_rate) > self.extreme_funding_threshold:
                if self.fade_extreme_funding:
                    # High positive funding = crowd long = we short
                    if funding_rate > 0:
                        logger.info(
                            f"💸 FUNDING ARBITRAGE: {symbol} funding={funding_rate:.2%} > "
                            f"{self.extreme_funding_threshold:.2%} -> SHORT"
                        )
                        return "SELL"
                    # High negative funding = crowd short = we long
                    else:
                        logger.info(
                            f"💸 FUNDING ARBITRAGE: {symbol} funding={funding_rate:.2%} < "
                            f"-{self.extreme_funding_threshold:.2%} -> LONG"
                        )
                        return "BUY"

        except Exception as e:
            logger.error(f"Funding arbitrage check failed: {e}")

        return None

    async def get_funding_rate(self, symbol: str, exchange) -> Optional[float]:
        """
        Get current funding rate for a symbol with caching.

        Args:
            symbol: Trading symbol
            exchange: Exchange instance for fetching data

        Returns:
            Funding rate as decimal (e.g., 0.001 = 0.1%)
        """
        try:
            # Check cache first (funding rates update every 8 hours)
            now = time.time()
            if symbol in self.funding_cache:
                cached_time, cached_rate = self.funding_cache[symbol]
                if now - cached_time < 3600:  # 1 hour cache
                    return cached_rate

            # Fetch from exchange
            markets = await exchange.load_markets()
            market_info = markets.get(symbol, {})
            funding_rate = market_info.get("fundingRate", 0)

            # Cache the result
            self.funding_cache[symbol] = (now, funding_rate)

            return funding_rate

        except Exception as e:
            logger.debug(f"Failed to get funding rate for {symbol}: {e}")
            return None
