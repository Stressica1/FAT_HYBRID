#!/usr/bin/env python3
"""
Unified Trading Mode System - SINGLE SOURCE OF TRUTH
====================================================
Prevents conflicting trading modes and ensures consistent behavior.
"""

import os
import sys
from enum import Enum
from typing import Optional, Dict, Any
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


class TradingModeType(Enum):
    """Trading mode enumeration - ONLY TWO VALID STATES"""

    LIVE = "live"
    PAPER = "paper"


@dataclass(frozen=True)
class TradingConfig:
    """Immutable trading configuration"""

    mode: TradingModeType
    dry_run_env: bool
    dry_run_flag: bool
    api_credentials_present: bool
    source: str  # How this mode was determined


class TradingModeError(Exception):
    """Raised when trading mode validation fails"""

    pass


class TradingMode:
    """
    SINGLE SOURCE OF TRUTH for trading mode.

    This class is initialized once at first access and CANNOT be changed.
    All other parts of the system MUST read from this class.
    """

    _instance: Optional["TradingMode"] = None
    _locked: bool = False

    def __new__(cls) -> "TradingMode":
        """Singleton pattern - only one instance ever"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        """Initialize once and lock forever"""
        if hasattr(self, "_initialized") or self._locked:
            return

        self._config = self._determine_mode()
        self._locked = True
        self._initialized = True

        # Log the resolved mode IMMEDIATELY
        logger.info("=" * 60)
        logger.info(f"🔥 TRADING MODE RESOLVED: {self.mode.value.upper()}")
        logger.info(f"   Source: {self._config.source}")
        logger.info(
            f"   API Credentials: {'✅ Present' if self._config.api_credentials_present else '❌ Missing'}"
        )
        if self.mode == TradingModeType.LIVE:
            logger.warning("⚠️  LIVE TRADING MODE - REAL MONEY AT RISK!")
        else:
            logger.info("📝 PAPER TRADING MODE - No real trades")
        logger.info("=" * 60)

    def _determine_mode(self) -> TradingConfig:
        """Determine trading mode from environment and flags"""
        from ..utils.env_loader import EnvLoader

        # CRITICAL: Load environment FIRST before checking anything
        EnvLoader.load_env()

        # Check DRY_RUN environment variable
        dry_run_env = EnvLoader.get_bool("DRY_RUN", True)

        # Check command line --dry-run flag
        dry_run_flag = "--dry-run" in sys.argv

        # Check API credentials
        api_creds = self._check_api_credentials()

        # DETERMINE MODE - Single source of truth logic
        if dry_run_flag:
            # Command line flag overrides everything
            mode = TradingModeType.PAPER
            source = "Command line --dry-run flag"
        elif not dry_run_env:
            # DRY_RUN=false means live trading
            if not api_creds:
                raise TradingModeError(
                    "❌ LIVE TRADING requested but API credentials missing!\n"
                    "   Set BITGET_API_KEY, BITGET_SECRET, BITGET_PASSWORD in .env"
                )
            mode = TradingModeType.LIVE
            source = "DRY_RUN=false in environment"
        else:
            # Default to paper trading
            mode = TradingModeType.PAPER
            source = "DRY_RUN=true or not set (default)"

        return TradingConfig(
            mode=mode,
            dry_run_env=dry_run_env,
            dry_run_flag=dry_run_flag,
            api_credentials_present=api_creds,
            source=source,
        )

    def _check_api_credentials(self) -> bool:
        """Check if required API credentials are present"""
        from ..utils.env_loader import EnvLoader

        # Check both legacy and new credential formats
        required_vars = ["BITGET_API_KEY", "BITGET_SECRET", "BITGET_PASSWORD"]

        # Also check ACCOUNT format for completeness
        account_vars = [
            "ACCOUNT_1_API_KEY",
            "ACCOUNT_1_SECRET_KEY",
            "ACCOUNT_1_PASSPHRASE",
        ]

        # API keys should be long, but passwords/passphrases can be short
        legacy_present = (
            EnvLoader.get("BITGET_API_KEY")
            and len(EnvLoader.get("BITGET_API_KEY").strip()) > 10
            and EnvLoader.get("BITGET_SECRET")
            and len(EnvLoader.get("BITGET_SECRET").strip()) > 10
            and EnvLoader.get("BITGET_PASSWORD")
            and len(EnvLoader.get("BITGET_PASSWORD").strip()) > 0
        )

        account_present = (
            EnvLoader.get("ACCOUNT_1_API_KEY")
            and len(EnvLoader.get("ACCOUNT_1_API_KEY").strip()) > 10
            and EnvLoader.get("ACCOUNT_1_SECRET_KEY")
            and len(EnvLoader.get("ACCOUNT_1_SECRET_KEY").strip()) > 10
            and EnvLoader.get("ACCOUNT_1_PASSPHRASE")
            and len(EnvLoader.get("ACCOUNT_1_PASSPHRASE").strip()) > 0
        )

        return legacy_present or account_present

    @property
    def mode(self) -> TradingModeType:
        """Get the current trading mode"""
        return self._config.mode

    @property
    def is_live(self) -> bool:
        """Convenient check for live mode"""
        return self.mode == TradingModeType.LIVE

    @property
    def is_paper(self) -> bool:
        """Convenient check for paper mode"""
        return self.mode == TradingModeType.PAPER

    @property
    def config(self) -> TradingConfig:
        """Get full configuration (read-only)"""
        return self._config

    def validate_live_trading_prerequisites(self) -> None:
        """Validate all prerequisites for live trading"""
        if not self.is_live:
            return

        errors = []

        # Check API credentials
        if not self._config.api_credentials_present:
            errors.append("❌ API credentials missing or incomplete")

        # Check minimum balance
        from ..utils.env_loader import EnvLoader

        min_balance = EnvLoader.get_float("MIN_POSITION_SIZE", 50.0)
        if min_balance < 50:
            errors.append(
                f"❌ Minimum position size too low: ${min_balance} (must be >= $50)"
            )

        # Check test mode
        test_mode = EnvLoader.get_bool("BITGET_TEST_MODE", False)
        if test_mode:
            errors.append(
                "❌ BITGET_TEST_MODE=true - Cannot trade live with test mode enabled"
            )

        if errors:
            raise TradingModeError(
                "❌ LIVE TRADING PREREQUISITES FAILED:\n" + "\n".join(errors)
            )

    def __setattr__(self, name, value):
        """Prevent modification after initialization"""
        if self._locked and name not in ("_instance", "_locked", "_initialized"):
            raise AttributeError(" TradingMode is immutable after initialization")
        super().__setattr__(name, value)


# GLOBAL INSTANCE - Created on first access, not at import
def get_trading_mode_instance() -> TradingMode:
    """Get the global TradingMode instance (lazy initialization)"""
    if TradingMode._instance is None:
        TradingMode()
    return TradingMode._instance


def validate_trading_prerequisites() -> None:
    """
    Validate all trading prerequisites at startup.
    Call this function early in your main() or __init__.
    """
    try:
        # Get the trading mode instance (will initialize if needed)
        mode = get_trading_mode_instance()

        # Validate mode consistency
        mode.validate_live_trading_prerequisites()

        # Log success
        logger.info("✅ Trading prerequisites validated successfully")

        # Additional checks for live mode
        if mode.is_live:
            logger.warning("⚠️  SYSTEM READY FOR LIVE TRADING")
            logger.warning("   Real money will be used!")

        return True

    except TradingModeError as e:
        logger.error(f"❌ Trading validation failed: {e}")
        raise
    except Exception as e:
        logger.error(f"❌ Unexpected validation error: {e}")
        raise TradingModeError(f"Validation failed: {e}")


# Convenience functions for backward compatibility
def is_live_trading() -> bool:
    """Check if in live trading mode"""
    return get_trading_mode_instance().is_live


def is_paper_trading() -> bool:
    """Check if in paper trading mode"""
    return get_trading_mode_instance().is_paper


def get_trading_mode() -> str:
    """Get trading mode as string"""
    return get_trading_mode_instance().mode.value
