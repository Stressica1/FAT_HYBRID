#!/usr/bin/env python3
"""
Shared Environment Loader for FATDOG Trading System
==================================================
Centralizes dotenv loading and environment variable access
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from typing import Optional, Dict, Any


class EnvLoader:
    """
    Centralized environment variable loader for the FATDOG trading system.

    Ensures consistent loading of .env files across all trading modules.
    """

    _loaded = False
    _project_root: Optional[Path] = None

    @classmethod
    def load_env(cls, env_file: Optional[str] = None) -> None:
        """
        Load environment variables from .env file.

        Args:
            env_file: Optional custom .env file path. If None, searches for .env.local then .env
        """
        if cls._loaded:
            return

        # Determine project root (src/utils/env_loader.py -> 2 levels up to project root)
        cls._project_root = Path(__file__).parent.parent.parent

        # Set up Python encoding
        os.environ["PYTHONIOENCODING"] = "utf-8"
        os.environ["PYTHONUTF8"] = "1"

        # Load .env file(s)
        if env_file:
            load_dotenv(env_file, override=False)
        else:
            # Load both .env.local and .env when present.
            # .env.local has higher priority; .env fills in missing values.
            env_local = cls._project_root / ".env.local"
            env_default = cls._project_root / ".env"

            if env_local.exists():
                load_dotenv(env_local, override=True)
            if env_default.exists():
                load_dotenv(env_default, override=False)

        # Normalize/mirror credential variable names so validators have a single source of truth.
        # Try secure keyring first, then fallback to environment variables
        try:
            from ..ultra.utils.secure_credentials import SecureCredentials

            # Try to get credentials from secure storage
            api_key = SecureCredentials.get_api_key("bitget")
            secret_key = SecureCredentials.get_secret_key("bitget")
            passphrase = SecureCredentials.get_passphrase("bitget")

            if api_key and not os.getenv("BITGET_API_KEY"):
                os.environ["BITGET_API_KEY"] = api_key
            if secret_key and not os.getenv("BITGET_SECRET"):
                os.environ["BITGET_SECRET"] = secret_key
            if passphrase and not os.getenv("BITGET_PASSWORD"):
                os.environ["BITGET_PASSWORD"] = passphrase

        except ImportError:
            # Secure credentials not available, use environment variables
            pass
        except Exception as e:
            # Error accessing secure storage, use environment variables
            import logging
            logging.getLogger(__name__).warning(f"Failed to load secure credentials: {e}")

        # Fallback to environment variable normalization
        if os.getenv("BITGET_SECRET_KEY") and not os.getenv("BITGET_SECRET"):
            os.environ["BITGET_SECRET"] = os.getenv("BITGET_SECRET_KEY")
        if os.getenv("BITGET_PASSPHRASE") and not os.getenv("BITGET_PASSWORD"):
            os.environ["BITGET_PASSWORD"] = os.getenv("BITGET_PASSPHRASE")
        if os.getenv("ACCOUNT_1_API_KEY") and not os.getenv("BITGET_API_KEY"):
            os.environ["BITGET_API_KEY"] = os.getenv("ACCOUNT_1_API_KEY")
        if os.getenv("ACCOUNT_1_SECRET_KEY") and not os.getenv("BITGET_SECRET"):
            os.environ["BITGET_SECRET"] = os.getenv("ACCOUNT_1_SECRET_KEY")
        if os.getenv("ACCOUNT_1_PASSPHRASE") and not os.getenv("BITGET_PASSWORD"):
            os.environ["BITGET_PASSWORD"] = os.getenv("ACCOUNT_1_PASSPHRASE")

        cls._loaded = True

    @classmethod
    def get(cls, key: str, default: Optional[str] = None) -> Optional[str]:
        """
        Get environment variable with automatic loading.

        Args:
            key: Environment variable name
            default: Default value if not found

        Returns:
            Environment variable value or default
        """
        if not cls._loaded:
            cls.load_env()
        return os.getenv(key, default)

    @classmethod
    def get_bool(cls, key: str, default: bool = False) -> bool:
        """
        Get boolean environment variable.

        Args:
            key: Environment variable name
            default: Default boolean value

        Returns:
            True if value is "1", "true", "yes", "on" (case-insensitive)
        """
        value = cls.get(key, "").lower()
        if not value:
            return default
        return value in ("1", "true", "yes", "on")

    @classmethod
    def get_int(cls, key: str, default: int = 0) -> int:
        """
        Get integer environment variable.

        Args:
            key: Environment variable name
            default: Default integer value

        Returns:
            Integer value or default
        """
        try:
            return int(cls.get(key, str(default)))
        except ValueError:
            return default

    @classmethod
    def get_float(cls, key: str, default: float = 0.0) -> float:
        """
        Get float environment variable.

        Args:
            key: Environment variable name
            default: Default float value

        Returns:
            Float value or default
        """
        try:
            return float(cls.get(key, str(default)))
        except ValueError:
            return default

    @classmethod
    def get_bitget_credentials(cls, account_prefix: str = "BITGET") -> Dict[str, str]:
        """
        Get Bitget API credentials.

        Args:
            account_prefix: Prefix for environment variables (BITGET or ACCOUNT_1)

        Returns:
            Dictionary with api_key, secret_key, passphrase
        """
        if account_prefix.startswith("ACCOUNT"):
            suffix = account_prefix.split("_")[1]
            return {
                "api_key": cls.get(f"{account_prefix}_API_KEY", ""),
                "secret_key": cls.get(f"{account_prefix}_SECRET_KEY", ""),
                "passphrase": cls.get(f"{account_prefix}_PASSPHRASE", ""),
            }
        else:
            # Try multiple naming conventions
            secret = (
                cls.get(f"{account_prefix}_API_SECRET", "")
                or cls.get(f"{account_prefix}_SECRET_KEY", "")
                or cls.get(f"{account_prefix}_SECRET", "")
            )
            passphrase = (
                cls.get(f"{account_prefix}_PASSPHRASE", "")
                or cls.get(f"{account_prefix}_API_PASSPHRASE", "")
                or cls.get(f"{account_prefix}_PASSWORD", "")
            )
            return {
                "api_key": cls.get(f"{account_prefix}_API_KEY", ""),
                "secret_key": secret,
                "passphrase": passphrase,
            }

    @classmethod
    def get_trading_config(cls) -> Dict[str, Any]:
        """
        Get trading configuration from environment variables.

        Returns:
            Dictionary with trading parameters
        """
        return {
            "dry_run": not cls.get_bool("DRY_RUN", True),
            "min_position_size": cls.get_float("MIN_POSITION_SIZE", 10.0),
            "stop_loss_pct": cls.get_float("STOP_LOSS", 2.0),
            "take_profit_pct": cls.get_float("TAKE_PROFIT", 4.0),
            "confidence_threshold": cls.get_float("CONFIDENCE_THRESHOLD", 87.0),
            "scan_interval": cls.get_int("SCAN_INTERVAL", 30),
            "max_workers": cls.get_int("MAX_WORKERS", 4),
            "log_level": cls.get("LOG_LEVEL", "INFO"),
            "metrics_enabled": cls.get_bool("METRICS_ENABLED", True),
            "health_check_interval": cls.get_int("HEALTH_CHECK_INTERVAL", 60),
            "circuit_breaker_threshold": cls.get_int("CIRCUIT_BREAKER_THRESHOLD", 5),
        }


# Convenience functions for backward compatibility
def load_env(env_file: Optional[str] = None) -> None:
    """Load environment variables."""
    EnvLoader.load_env(env_file)


def get_env(key: str, default: Optional[str] = None) -> Optional[str]:
    """Get environment variable."""
    return EnvLoader.get(key, default)


def get_bitget_credentials(account_prefix: str = "BITGET") -> Dict[str, str]:
    """Get Bitget credentials."""
    return EnvLoader.get_bitget_credentials(account_prefix)
