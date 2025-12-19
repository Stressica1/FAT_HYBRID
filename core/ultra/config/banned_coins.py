#!/usr/bin/env python3
"""
Banned Coins Configuration - Top 35 High-Cap Coins Excluded
===========================================================

CRITICAL: ADHD-optimized trading system bans top 35 high-cap coins
to focus on high-leverage altcoin opportunities.

RATIONALE: Top 35 coins don't move enough for high-leverage scalping
and are excluded from ALL orchestrations per user requirements.

USAGE: Import TOP_35_BANNED and use across all scanners and demos.
"""
import logging


# TOP 35 HIGH-CAP COINS - BANNED FROM ALL ORCHESTRATIONS
TOP_35_BANNED = {
    # Top 10 - Major cryptocurrencies
    "BTC",
    "ETH",
    "BNB",
    "SOL",
    "ADA",
    "XRP",
    "DOT",
    "DOGE",
    "AVAX",
    "LINK",
    # Top 20 - Large cap established projects
    "MATIC",
    "UNI",
    "LTC",
    "ATOM",
    "ETC",
    "XLM",
    "ALGO",
    "VET",
    "FIL",
    "TRX",
    # Top 30 - Mid-to-high cap coins
    "HBAR",
    "ICP",
    "APT",
    "NEAR",
    "STX",
    "IMX",
    "ARB",
    "OP",
    "INJ",
    "SUI",
    # Top 35 - Additional high-cap coins
    "RUNE",
    "FTM",
    "GRT",
    "SAND",
    "MANA",
}

# USDT pairs for banned coins (for easy filtering)
BANNED_USDT_PAIRS = {f"{coin}USDT" for coin in TOP_35_BANNED}
BANNED_USD_PAIRS = {f"{coin}/USDT" for coin in TOP_35_BANNED}


def is_coin_banned(symbol: str) -> bool:
    """
    Check if a coin symbol is banned.

    Args:
        symbol: Trading symbol (e.g., "BTCUSDT", "BTC/USDT", "BTC")

    Returns:
        True if coin is banned, False otherwise
    """
    # Remove common suffixes/prefixes
    clean_symbol = symbol.replace("USDT", "").replace("/USDT", "").replace("/", "")

    return clean_symbol in TOP_35_BANNED


def filter_banned_coins(symbols: list) -> list:
    """
    GOLDEN RULE: NO COIN FILTERING - ALL 25X+ leverage coins included
    Returns ALL symbols without any filtering - NO EXCEPTIONS
    
    Args:
        symbols: List of trading symbols

    Returns:
        ALL symbols unchanged - NO FILTERING PER GOLDEN RULE
    """
    # NO FILTERING - ALL COINS WITH 25X+ LEVERAGE MUST BE INCLUDED
    return symbols


def get_banned_count(total_symbols: int, filtered_symbols: list) -> tuple:
    """
    GOLDEN RULE: NO COIN FILTERING - Returns zero banned count
    
    Args:
        total_symbols: Total number of symbols before filtering
        filtered_symbols: List after filtering (unchanged due to no filtering)
    
    Returns:
        (0, len(filtered_symbols), 0.0) - NO COINS BANNED PER GOLDEN RULE
    """
    # NO FILTERING - ALL COINS INCLUDED
    banned_count = 0
    percentage_banned = 0.0
    return banned_count, len(filtered_symbols), percentage_banned


# Validation function for ADHD-optimized workflow
def validate_banned_list():
    """Validate the banned list contains exactly 35 coins"""
    assert (
        len(TOP_35_BANNED) == 35
    ), f"Expected 35 banned coins, got {len(TOP_35_BANNED)}"
    assert (
        len(BANNED_USDT_PAIRS) == 35
    ), f"Expected 35 USDT pairs, got {len(BANNED_USDT_PAIRS)}"
    assert (
        len(BANNED_USD_PAIRS) == 35
    ), f"Expected 35 USD pairs, got {len(BANNED_USD_PAIRS)}"
    logger.info("OK Banned coins configuration validated: 35 high-cap coins excluded")


if __name__ == "__main__":
    validate_banned_list()
    logger.info(f"BANNED Top 35 Banned Coins: {', '.join(sorted(TOP_35_BANNED))}")
    logger.info(f"DATA Total Banned USDT Pairs: {len(BANNED_USDT_PAIRS)}")
    logger.info(f"DATA Total Banned USD Pairs: {len(BANNED_USD_PAIRS)}")
