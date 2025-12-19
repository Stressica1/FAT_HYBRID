#!/usr/bin/env python3
"""
CONFIG LOADER - Centralized Configuration Management
==================================================

Centralized configuration management for the MAIN2 Institutional Trading System.
Loads and validates all trading parameters, API keys, and system settings.

FEATURES:
- Environment variable loading (.env.local -> .env)
- API key validation and multi-key support
- Trading parameter validation
- Risk management configuration
- Market data settings

USAGE:
from src.ultra.strategies.config_loader import get_config
config = get_config()
"""

import os
import logging
import yaml
from typing import Dict, List, Any, Optional
from pathlib import Path

# UTF-8 encoding enforcement for cross-platform compatibility
import os
import sys

os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

logger = logging.getLogger(__name__)


class ConfigError(Exception):
    """Configuration validation error"""

    pass


class Config:
    """Configuration object with helper methods"""

    def __init__(self, config_dict: Dict[str, Any]):
        self._config = config_dict

    def get(self, key: str, default: Any = None) -> Any:
        """Get configuration value"""
        return self._config.get(key, default)

    def get_api_keys(self, exchange: str = "bitget") -> Dict[str, Any]:
        """
        Get API keys for specified exchange in expected format

        FORTIFIED: Returns credentials from centralized manager

        Returns:
            Dict with 'primary' key containing API credentials
        """
        if exchange.lower() == "bitget":
            return {
                "primary": {
                    "api_key": self._config.get("BITGET_API_KEY", ""),
                    "secret_key": self._config.get("BITGET_SECRET_KEY", ""),
                    "passphrase": self._config.get("BITGET_PASSPHRASE", ""),
                }
            }
        return {}

    def __getattr__(self, name: str) -> Any:
        """Allow attribute-style access to config"""
        if name in self._config:
            return self._config[name]
        return None

    def __getitem__(self, key: str) -> Any:
        """Allow dict-style access to config"""
        return self._config[key]

    def __contains__(self, key: str) -> bool:
        """Support 'in' operator"""
        return key in self._config


class SignalConfigLoader:
    """Loads and manages signal configuration from YAML files"""

    def __init__(self, config_dir: str = "config"):
        self.config_dir = Path(config_dir)
        self.current_signal_config = None
        self.signal_config_name = None

    def load_signal_config(self, config_name: str) -> Dict[str, Any]:
        """Load signal configuration from YAML file"""
        config_path = self.config_dir / f"{config_name}.yaml"

        if not config_path.exists():
            logger.error(f"Signal config file not found: {config_path}")
            return self.get_default_signal_config()

        try:
            with open(config_path, "r") as f:
                config = yaml.safe_load(f)

            self.current_signal_config = config
            self.signal_config_name = config_name

            logger.info(f"Loaded signal configuration: {config_name}")
            return config

        except Exception as e:
            logger.error(f"Failed to load signal config {config_name}: {e}")
            return self.get_default_signal_config()

    def get_signal_weights(self) -> Dict[str, float]:
        """Get signal weights from current config"""
        if not self.current_signal_config:
            return self.get_default_signal_weights()

        return self.current_signal_config.get("SIGNAL_WEIGHTS", {})

    def get_signal_thresholds(self) -> Dict[str, Any]:
        """Get signal thresholds from current config"""
        if not self.current_signal_config:
            return self.get_default_signal_thresholds()

        return self.current_signal_config.get("THRESHOLDS", {})

    def get_default_signal_config(self) -> Dict[str, Any]:
        """Get default signal configuration"""
        return {
            "SIGNAL_WEIGHTS": {
                "liquidity": 0.12,
                "execution": 0.15,
                "order_flow": 0.22,
                "volatility": 0.16,
                "momentum": 0.10,
                "institutional": 0.10,
                "ai_prediction": 0.08,
                "mean_reversion": 0.05,
                "risk": 0.02,
            },
            "THRESHOLDS": {
                "min_composite_score": 0.40,
                "min_confluence": 2,
                "min_executability": 0.60,
                "max_spread_bps": 20,
                "min_entry_quality": 0.50,
                "momentum_bullish": 55,
                "momentum_bearish": 45,
                "order_flow_bullish": 55,
                "order_flow_bearish": 45,
            },
        }

    def get_default_signal_weights(self) -> Dict[str, float]:
        """Get default signal weights"""
        return self.get_default_signal_config()["SIGNAL_WEIGHTS"]

    def get_default_signal_thresholds(self) -> Dict[str, Any]:
        """Get default signal thresholds"""
        return self.get_default_signal_config()["THRESHOLDS"]

    def list_signal_configs(self) -> list:
        """List all available signal configuration files"""
        configs = []
        for file in self.config_dir.glob("*.yaml"):
            configs.append(file.stem)
        return configs


# Global config instances
_global_config: Optional[Config] = None
_global_signal_config: Optional[SignalConfigLoader] = None


def get_signal_config() -> SignalConfigLoader:
    """Get global signal configuration loader"""
    global _global_signal_config
    if _global_signal_config is None:
        _global_signal_config = SignalConfigLoader()
    return _global_signal_config


def get_config() -> Config:
    """
    Load and validate complete system configuration

    Returns:
        Config object containing all validated configuration parameters
    """
    # Load environment variables
    # Fix path resolution: __file__ is src/ultra/strategies/config_loader.py
    # Need to go up 3 levels: strategies -> ultra -> src -> root
    project_root = Path(__file__).parent.parent.parent.parent
    env_local_path = project_root / ".env.local"
    env_path = project_root / ".env"

    from dotenv import load_dotenv

    # Load .env first (base config), then .env.local as override (if exists)
    # This allows .env.local to override .env for local development
    loaded_files = []

    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)  # Load base config first
        loaded_files.append(".env")
        logger.debug(f"✅ Loaded base configuration from {env_path}")

    if env_local_path.exists():
        load_dotenv(
            dotenv_path=env_local_path, override=True
        )  # Override with local config
        loaded_files.append(".env.local")
        logger.debug(f"✅ Loaded local overrides from {env_local_path}")

    if not loaded_files:
        logger.warning(
            f"⚠️ No .env or .env.local file found at {project_root} - using environment defaults"
        )
    else:
        logger.info(f"✅ Configuration loaded from: {', '.join(loaded_files)}")

    # API Keys Configuration
    api_keys = _load_api_keys()

    # Trading Configuration
    trading_config = _load_trading_config()

    # Risk Management Configuration
    risk_config = _load_risk_config()

    # System Configuration
    system_config = _load_system_config()

    # Combine all configurations
    config_dict = {**api_keys, **trading_config, **risk_config, **system_config}

    # Validate configuration
    _validate_config(config_dict)

    logger.info("✅ Configuration loaded and validated successfully")
    return Config(config_dict)


def _load_api_keys() -> Dict[str, Any]:
    """
    Load and validate API keys

    FORTIFIED: Now uses centralized credential manager when available
    """
    api_keys = {}

    # Try using centralized credential manager (PREFERRED)
    try:
        from src.ultra.utils.api_credential_manager import get_credential_manager

        manager = get_credential_manager()
        credentials = manager.get_credentials()

        api_keys["BITGET_API_KEY"] = credentials.api_key
        api_keys["BITGET_SECRET_KEY"] = credentials.secret_key
        api_keys["BITGET_PASSPHRASE"] = credentials.passphrase

        logger.info("✅ API credentials loaded via centralized credential manager")

    except Exception as e:
        # Fallback to legacy environment variable loading
        logger.warning(
            f"⚠️ Centralized credential manager not available, using legacy loading: {e}"
        )

        api_keys["BITGET_API_KEY"] = os.getenv("BITGET_API_KEY", "")
        api_keys["BITGET_SECRET_KEY"] = os.getenv("BITGET_SECRET_KEY", "")
        api_keys["BITGET_PASSPHRASE"] = os.getenv("BITGET_PASSPHRASE", "")

    # DISABLED: Multi-key support - only using primary Jordan key
    # api_keys_list = [api_keys['BITGET_API_KEY']]
    # secret_keys_list = [api_keys['BITGET_SECRET_KEY']]
    # passphrases_list = [api_keys['BITGET_PASSPHRASE']]

    # for i in range(2, 6):
    #     api_key = os.getenv(f'BITGET_API_KEY_{i}', '')
    #     secret_key = os.getenv(f'BITGET_SECRET_KEY_{i}', '')
    #     passphrase = os.getenv(f'BITGET_PASSPHRASE_{i}', '')

    #     if api_key and secret_key and passphrase:
    #         api_keys_list.append(api_key)
    #         secret_keys_list.append(secret_key)
    #         passphrases_list.append(passphrase)

    # Only use primary Jordan key
    api_keys["BITGET_API_KEYS"] = [api_keys["BITGET_API_KEY"]]
    api_keys["BITGET_SECRET_KEYS"] = [api_keys["BITGET_SECRET_KEY"]]
    api_keys["BITGET_PASSPHRASES"] = [api_keys["BITGET_PASSPHRASE"]]

    return api_keys


def _load_trading_config() -> Dict[str, Any]:
    """Load trading parameters"""
    return {
        # Core trading parameters
        "MAX_SYMBOLS": int(os.getenv("MAX_SYMBOLS", "500")),
        "CONFIDENCE_THRESHOLD": float(os.getenv("CONFIDENCE_THRESHOLD", "60.0")),
        "LEVERAGE_RANGE": (
            int(os.getenv("MIN_LEVERAGE", "25")),
            int(os.getenv("MAX_LEVERAGE", "34")),
        ),
        # Capital allocation
        "MAX_CAPITAL_PER_TRADE_PCT": float(
            os.getenv("MAX_CAPITAL_PER_TRADE_PCT", "3.0")
        ),
        "MAX_STACKED_CAPITAL_PCT": float(os.getenv("MAX_STACKED_CAPITAL_PCT", "5.0")),
        "MAX_TOTAL_CAPITAL_IN_PLAY_PCT": float(
            os.getenv("MAX_TOTAL_CAPITAL_IN_PLAY_PCT", "60.0")
        ),
        # Margin mode (CROSS MARGIN ONLY)
        "MARGIN_MODE": os.getenv("MARGIN_MODE", "cross"),
        # Data ingestion
        "WEBSOCKET_ONLY": os.getenv("WEBSOCKET_ONLY", "true").lower() == "true",
        "REST_FALLBACK_RETRIES": int(os.getenv("REST_FALLBACK_RETRIES", "5")),
        "WEBSOCKET_FRESHNESS_THRESHOLD": float(
            os.getenv("WEBSOCKET_FRESHNESS_THRESHOLD", "5.0")
        ),
        # Altcoin universe constraints
        "MIN_ACTIVE_ALTCOINS": int(os.getenv("MIN_ACTIVE_ALTCOINS", "25")),
        "MAX_ACTIVE_ALTCOINS": int(os.getenv("MAX_ACTIVE_ALTCOINS", "50")),
        "BTC_ETH_SOL_EXCEPTIONS": os.getenv("BTC_ETH_SOL_EXCEPTIONS", "true").lower()
        == "true",
    }


def _load_risk_config() -> Dict[str, Any]:
    """Load risk management parameters"""
    return {
        # Leverage bounds
        "MIN_LEVERAGE": int(os.getenv("MIN_LEVERAGE", "25")),
        "MAX_LEVERAGE": int(os.getenv("MAX_LEVERAGE", "34")),
        # Liquidation buffers
        "MIN_MAINTENANCE_MARGIN_BUFFER": float(
            os.getenv("MIN_MAINTENANCE_MARGIN_BUFFER", "0.15")
        ),
        "PARTIAL_DERISK_THRESHOLD": float(
            os.getenv("PARTIAL_DERISK_THRESHOLD", "0.25")
        ),
        "PARTIAL_DERISK_PCT": float(os.getenv("PARTIAL_DERISK_PCT", "0.33")),
        # Stop loss configuration
        "ENABLE_STOP_LOSSES": os.getenv("ENABLE_STOP_LOSSES", "true").lower() == "true",
        "TRAILING_STOP_LOSS": os.getenv("TRAILING_STOP_LOSS", "true").lower() == "true",
    }


def _load_system_config() -> Dict[str, Any]:
    """Load system-level parameters"""
    return {
        # Update intervals
        "UPDATE_INTERVAL": float(os.getenv("UPDATE_INTERVAL", "1.0")),
        "BATCH_UPDATE_INTERVAL": float(os.getenv("BATCH_UPDATE_INTERVAL", "5.0")),
        # Performance monitoring
        "ENABLE_PERFORMANCE_MONITORING": os.getenv(
            "ENABLE_PERFORMANCE_MONITORING", "true"
        ).lower()
        == "true",
        "LOG_LEVEL": os.getenv("LOG_LEVEL", "INFO"),
        # Fallback options
        "ALLOW_FALLBACK_SYMBOLS": os.getenv("ALLOW_FALLBACK_SYMBOLS", "0") == "1",
        # Advanced features
        "ENABLE_GPU_ACCELERATION": os.getenv("ENABLE_GPU_ACCELERATION", "false").lower()
        == "true",
        "ENABLE_COMPRESSION": os.getenv("ENABLE_COMPRESSION", "true").lower() == "true",
        "ENABLE_DB_CACHE": os.getenv("ENABLE_DB_CACHE", "true").lower() == "true",
    }


def _validate_config(config: Dict[str, Any]) -> None:
    """Validate configuration parameters"""
    errors = []

    # Validate API keys
    if not config.get("BITGET_API_KEY"):
        errors.append("BITGET_API_KEY is required")
    if not config.get("BITGET_SECRET_KEY"):
        errors.append("BITGET_SECRET_KEY is required")
    if not config.get("BITGET_PASSPHRASE"):
        errors.append("BITGET_PASSPHRASE is required")

    # Validate trading parameters
    if not (0 < config.get("CONFIDENCE_THRESHOLD", 0) <= 100):
        errors.append("CONFIDENCE_THRESHOLD must be between 1 and 100")

    leverage_min, leverage_max = config.get("LEVERAGE_RANGE", (25, 34))
    if not (1 <= leverage_min <= leverage_max <= 100):
        errors.append("Invalid LEVERAGE_RANGE")

    # Validate capital allocation
    max_capital = config.get("MAX_CAPITAL_PER_TRADE_PCT", 0)
    if not (0 < max_capital <= 10):
        errors.append("MAX_CAPITAL_PER_TRADE_PCT must be between 0.1 and 10.0")

    if errors:
        error_msg = "Configuration validation failed:\n" + "\n".join(
            f"  - {error}" for error in errors
        )
        raise ConfigError(error_msg)

    logger.debug("Configuration validation passed")
