# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

#!/usr/bin/env python3
"""
Altcoin Universe Configuration - 50+ Tradable Altcoins
=======================================================

CRITICAL: Realistic altcoin universe for VolatilityFortress testing.
Excludes top 35 high-cap coins, focuses on mid-cap altcoins
with 25x+ leverage availability.

RATIONALE: ADHD-optimized testing needs realistic market conditions
with sufficient volatility for meaningful protection demonstrations.
"""
import logging


from typing import List, Dict, Any
from .banned_coins import TOP_35_BANNED, is_coin_banned

# REALISTIC ALTCOIN UNIVERSE - 50+ MID-CAP COINS WITH HIGH LEVERAGE
# These coins typically have 25x-75x leverage on major exchanges
ALTCOIN_UNIVERSE = [
    # Layer 1 & Layer 2 alternatives
    "FTM",
    "KAVA",
    "CRO",
    "HNT",
    "AR",
    "ROSE",
    "MINA",
    "CELO",
    "FLR",
    "TIA",
    # DeFi tokens (high volatility)
    "1INCH",
    "SUSHI",
    "CAKE",
    "DYDX",
    "LDO",
    "FXS",
    "GMX",
    "GNS",
    "JOE",
    "SPELL",
    # Gaming & Metaverse
    "AXS",
    "SAND",
    "MANA",
    "GALA",
    "ENJ",
    "IMX",
    "CHZ",
    "RNDR",
    "APE",
    "BLUR",
    # AI & Data tokens
    "FET",
    "AGIX",
    "OCEAN",
    "RNDR",
    "TAO",
    "ARKM",
    "NMR",
    "Bittensor",
    "Worldcoin",
    # Infrastructure & Oracle
    "THETA",
    "LRC",
    "ZRX",
    "BAND",
    "API3",
    "TRB",
    "STORJ",
    "SCRT",
    "AKRO",
    "PHA",
    # Privacy & Security
    "XMR",
    "ZEC",
    "DASH",
    "SCRT",
    "MASK",
    "TORN",
    "FEI",
    "RAI",
    "LUNA",
    "USTC",
    # Emerging ecosystems
    "SEI",
    "INJ",
    "STRK",
    "MANTA",
    "DYM",
    "JUP",
    "BONK",
    "WIF",
    "PEPE",
    "SHIB",
    # Additional high-volatility altcoins (excluding banned DeFi blue chips)
    "QNT",
    "SNX",
    "CRV",
    "BAL",
    "LDO",
]


def get_test_universe(min_coins: int = 50) -> List[str]:
    """
    Get a realistic test universe of altcoins.

    Args:
        min_coins: Minimum number of coins to return

    Returns:
        List of altcoin symbols for testing
    """
    # Filter out any accidentally included banned coins
    filtered_universe = [coin for coin in ALTCOIN_UNIVERSE if not is_coin_banned(coin)]

    # Ensure we have enough coins
    if len(filtered_universe) < min_coins:
        raise ValueError(
            f"Only {len(filtered_universe)} coins available, need {min_coins}"
        )

    return filtered_universe[:min_coins]


def generate_test_scenarios(num_coins: int = 50) -> List[Dict[str, Any]]:
    """
    Generate realistic test scenarios for VolatilityFortress testing.

    Args:
        num_coins: Number of coins to generate scenarios for

    Returns:
        List of test scenario dictionaries
    """
    universe = get_test_universe(min_coins=num_coins)
    scenarios = []

    # Base prices for realistic simulation (approximate current prices)
    base_prices = {
        # Layer 1/2
        "FTM": 0.8,
        "KAVA": 0.9,
        "CRO": 0.15,
        "HNT": 8.0,
        "AR": 12.0,
        "ROSE": 0.12,
        "MINA": 0.8,
        "CELO": 0.6,
        "FLR": 0.02,
        "TIA": 15.0,
        # DeFi
        "1INCH": 0.6,
        "SUSHI": 1.2,
        "CAKE": 2.5,
        "DYDX": 3.0,
        "LDO": 2.0,
        "FXS": 6.0,
        "GMX": 2.0,
        "GNS": 1.5,
        "JOE": 0.3,
        "SPELL": 0.001,
        # Gaming
        "AXS": 8.0,
        "GALA": 0.03,
        "ENJ": 0.3,
        "CHZ": 0.15,
        "RNDR": 5.0,
        "APE": 1.5,
        "BLUR": 0.4,
        # AI
        "FET": 1.2,
        "AGIX": 0.8,
        "OCEAN": 0.6,
        "TAO": 450.0,
        # Infrastructure
        "THETA": 1.5,
        "LRC": 0.3,
        "ZRX": 0.4,
        "BAND": 1.8,
        "API3": 2.5,
        "TRB": 15.0,
        "STORJ": 0.8,
        # Privacy
        "XMR": 165.0,
        "ZEC": 35.0,
        "DASH": 40.0,
        "MASK": 3.0,
        # Emerging
        "SEI": 0.8,
        "INJ": 35.0,
        "STRK": 1.2,
        "MANTA": 2.5,
        "DYM": 2.0,
        "JUP": 0.8,
        "BONK": 0.00003,
        "WIF": 1.5,
        "PEPE": 0.0000015,
        "SHIB": 0.000009,
        # DeFi Blue Chips
        "QNT": 120.0,
        "AAVE": 100.0,
        "MKR": 1800.0,
        "COMP": 70.0,
        "YFI": 8000.0,
        "SNX": 3.0,
        "CRV": 0.8,
        "BAL": 5.0,
        "UNI": 8.0,
    }

    for coin in universe[:num_coins]:
        # Get base price or default to $1.0
        base_price = base_prices.get(coin, 1.0)

        # Generate realistic volatility characteristics
        scenario = {
            "symbol": coin,
            "base_price": base_price,
            "leverage": 25,  # Minimum required leverage
            "volatility_multiplier": 3.0 + (hash(coin) % 5),  # 3x-7x volatility
            "market_cap_rank": 100 + (hash(coin) % 400),  # Rank 100-500
            "volume_24h": base_price
            * 1000000
            * (1 + hash(coin) % 10),  # Realistic volume
            "atr_ratio": 1.5 + (hash(coin) % 3) * 0.5,  # 1.5x-3.0x ATR
        }
        scenarios.append(scenario)

    return scenarios


def validate_universe():
    """Validate the altcoin universe meets requirements"""
    universe = get_test_universe(min_coins=50)

    # Check no banned coins
    banned_found = [coin for coin in universe if is_coin_banned(coin)]
    assert len(banned_found) == 0, f"Banned coins found: {banned_found}"

    # Check minimum size
    assert len(universe) >= 50, f"Need 50+ coins, got {len(universe)}"

    # Check diversity
    price_ranges = [scenario["base_price"] for scenario in generate_test_scenarios(50)]
    assert min(price_ranges) < 0.01, "Need ultra-low price coins"
    assert max(price_ranges) > 1000, "Need high-price coins"

    logger.info(f"✅ Altcoin universe validated: {len(universe)} coins")
    logger.info(f"💰 Price range: ${min(price_ranges):.6f} - ${max(price_ranges):.0f}")
    logger.info(f"🚫 No banned coins: {len(banned_found) == 0}")


if __name__ == "__main__":
    validate_universe()

    # Show sample universe
    universe = get_test_universe(50)
    logger.info(f"\n🪙 SAMPLE ALTCOIN UNIVERSE (50 coins):")
    for i, coin in enumerate(universe[:10], 1):
        logger.info(f"   {i:2d}. {coin}")
    logger.info(f"   ... and {len(universe) - 10} more")

    # Show sample scenarios
    scenarios = generate_test_scenarios(5)
    logger.info(f"\n📊 SAMPLE TEST SCENARIOS:")
    for scenario in scenarios:
        print(
            f"   {scenario['symbol']:6s}: ${scenario['base_price']:8.2f}, "
            f"{scenario['volatility_multiplier']:.1f}x vol, "
            f"{scenario['leverage']}x leverage"
        )
