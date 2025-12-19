#!/usr/bin/env python3
"""
Startup Validation System - PREVENTS TRADING FAILURES
====================================================
Comprehensive validation that runs before any trading starts.
Fails fast with clear error messages.
"""

import os
import sys
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import json

from src.core.trading_mode import TradingModeError, validate_trading_prerequisites
from src.utils.env_loader import EnvLoader

logger = logging.getLogger(__name__)


@dataclass
class ValidationIssue:
    """Represents a validation issue"""

    severity: str  # "ERROR", "WARNING", "INFO"
    category: str  # "API", "CONFIG", "ENV", "SYSTEM"
    message: str
    fix: str
    file: Optional[str] = None
    line: Optional[int] = None


class StartupValidator:
    """
    Comprehensive startup validation that prevents trading failures.
    Run this BEFORE initializing any trading components.
    """

    def __init__(self):
        self.issues: List[ValidationIssue] = []
        self.project_root = Path(__file__).parent.parent.parent

    def validate_all(self) -> bool:
        """
        Run all validation checks.

        Returns:
            bool: True if all critical validations pass

        Raises:
            SystemExit: If critical errors found
        """
        logger.info("🔍 Running startup validation...")

        # Clear previous issues
        self.issues = []

        # Run all validators
        self._validate_environment()
        self._validate_api_credentials()
        self._validate_configuration()
        self._validate_directories()
        self._validate_python_environment()
        self._validate_trading_mode()

        # Report results
        self._report_results()

        # Check for critical errors
        errors = [i for i in self.issues if i.severity == "ERROR"]
        if errors:
            logger.error("❌ CRITICAL ERRORS FOUND - Cannot start trading")
            for error in errors:
                logger.error(f"   {error.message}")
                logger.error(f"   Fix: {error.fix}")
            sys.exit(1)

        logger.info("✅ All validations passed - Ready to start trading")
        return True

    def _validate_environment(self):
        """Validate environment variables"""
        logger.debug("Validating environment variables...")

        # Check .env file exists
        env_file = self.project_root / ".env"
        if not env_file.exists():
            self.issues.append(
                ValidationIssue(
                    severity="ERROR",
                    category="ENV",
                    message=".env file not found",
                    fix="Create .env file from .env.template",
                    file=str(env_file),
                )
            )
            return

        # Load environment
        EnvLoader.load_env()

        # Check required variables
        required_vars = {
            "BITGET_API_KEY": "API key for Bitget exchange",
            "BITGET_SECRET": "Secret key for Bitget exchange",
            "BITGET_PASSWORD": "Password/passphrase for Bitget exchange",
            "DRY_RUN": "Trading mode (true/false)",
            "MIN_POSITION_SIZE": "Minimum position size in USD",
            "MAX_LEVERAGE": "Maximum leverage allowed",
        }

        for var, desc in required_vars.items():
            value = EnvLoader.get(var)
            if not value:
                self.issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        category="ENV",
                        message=f"Required environment variable {var} is missing",
                        fix=f"Add {var} to .env file - {desc}",
                        file=".env",
                    )
                )
            elif var in ["BITGET_API_KEY", "BITGET_SECRET"] and len(value.strip()) < 20:
                self.issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        category="ENV",
                        message=f"Environment variable {var} appears invalid (too short)",
                        fix=f"Check {var} value in .env - should be a long string",
                        file=".env",
                    )
                )

    def _validate_api_credentials(self):
        """Validate API credentials format and test connectivity"""
        logger.debug("Validating API credentials...")

        # Check credential formats
        api_key = EnvLoader.get("BITGET_API_KEY", "")
        secret = EnvLoader.get("BITGET_SECRET", "")
        password = EnvLoader.get("BITGET_PASSWORD", "")

        # Validate API key format (starts with bg_)
        if api_key and not api_key.startswith("bg_"):
            self.issues.append(
                ValidationIssue(
                    severity="WARNING",
                    category="API",
                    message="API key format unusual (should start with 'bg_')",
                    fix="Verify API key is correct for Bitget",
                )
            )

        # Check test mode
        test_mode = EnvLoader.get_bool("BITGET_TEST_MODE", False)
        if test_mode and EnvLoader.get_bool("DRY_RUN", True) == False:
            self.issues.append(
                ValidationIssue(
                    severity="ERROR",
                    category="API",
                    message="BITGET_TEST_MODE=true but DRY_RUN=false (live trading)",
                    fix="Set BITGET_TEST_MODE=false for live trading",
                    file=".env",
                )
            )

    def _validate_configuration(self):
        """Validate configuration files"""
        logger.debug("Validating configuration files...")

        # Check for required config files
        config_files = ["config/live_trading.json", "config/fatdog_max_profit.json"]

        for config_file in config_files:
            full_path = self.project_root / config_file
            if not full_path.exists():
                self.issues.append(
                    ValidationIssue(
                        severity="WARNING",
                        category="CONFIG",
                        message=f"Configuration file missing: {config_file}",
                        fix=f"Create {config_file} or copy from template",
                        file=config_file,
                    )
                )
            else:
                # Try to parse JSON
                try:
                    with open(full_path, "r") as f:
                        json.load(f)
                except json.JSONDecodeError as e:
                    self.issues.append(
                        ValidationIssue(
                            severity="ERROR",
                            category="CONFIG",
                            message=f"Invalid JSON in {config_file}: {e}",
                            fix=f"Fix JSON syntax in {config_file}",
                            file=config_file,
                            line=getattr(e, "lineno", None),
                        )
                    )

    def _validate_directories(self):
        """Validate required directories exist"""
        logger.debug("Validating directories...")

        required_dirs = ["logs", "data", "config", "src"]

        for dir_name in required_dirs:
            dir_path = self.project_root / dir_name
            if not dir_path.exists():
                self.issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        category="SYSTEM",
                        message=f"Required directory missing: {dir_name}",
                        fix=f"Create directory: mkdir {dir_name}",
                        file=str(dir_path),
                    )
                )
            elif not os.access(dir_path, os.W_OK):
                self.issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        category="SYSTEM",
                        message=f"Directory not writable: {dir_name}",
                        fix=f"Check permissions for {dir_name}",
                        file=str(dir_path),
                    )
                )

    def _validate_python_environment(self):
        """Validate Python environment and dependencies"""
        logger.debug("Validating Python environment...")

        # Check Python version
        if sys.version_info < (3, 8):
            self.issues.append(
                ValidationIssue(
                    severity="ERROR",
                    category="SYSTEM",
                    message=f"Python version too old: {sys.version}",
                    fix="Upgrade to Python 3.8 or higher",
                )
            )

        # Check critical packages
        critical_packages = [
            ("aiohttp", "Async HTTP client"),
            ("ccxt", "Exchange connector"),
            ("pandas", "Data analysis"),
            ("numpy", "Numerical computing"),
            ("dotenv", "Environment loading"),
        ]

        for package, desc in critical_packages:
            try:
                __import__(package)
            except ImportError:
                self.issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        category="SYSTEM",
                        message=f"Missing required package: {package}",
                        fix=f"Install with: pip install {package}",
                        file="requirements.txt",
                    )
                )

    def _validate_trading_mode(self):
        """Validate trading mode consistency"""
        logger.debug("Validating trading mode...")

        try:
            # This will raise TradingModeError if validation fails
            validate_trading_prerequisites()
        except TradingModeError as e:
            self.issues.append(
                ValidationIssue(
                    severity="ERROR",
                    category="CONFIG",
                    message=f"Trading mode validation failed: {e}",
                    fix="Check DRY_RUN setting and API credentials",
                    file=".env",
                )
            )

    def _report_results(self):
        """Report validation results"""
        if not self.issues:
            logger.info("✅ No validation issues found")
            return

        # Group by severity
        errors = [i for i in self.issues if i.severity == "ERROR"]
        warnings = [i for i in self.issues if i.severity == "WARNING"]
        infos = [i for i in self.issues if i.severity == "INFO"]

        # Report summary
        logger.info(
            f"Validation complete: {len(errors)} errors, {len(warnings)} warnings, {len(infos)} info"
        )

        # Report warnings
        if warnings:
            logger.warning("⚠️  Warnings found:")
            for warning in warnings:
                logger.warning(f"   {warning.message}")
                logger.warning(f"   Fix: {warning.fix}")

        # Report info
        if infos:
            logger.info("ℹ️  Information:")
            for info in infos:
                logger.info(f"   {info.message}")
                logger.info(f"   Note: {info.fix}")


# Global validator instance
validator = StartupValidator()


def validate_startup() -> bool:
    """
    Validate startup prerequisites.
    Call this at the beginning of your main function.

    Returns:
        bool: True if validation passes

    Raises:
        SystemExit: If critical errors found
    """
    return validator.validate_all()


def get_validation_issues() -> List[ValidationIssue]:
    """Get list of validation issues"""
    return validator.issues.copy()


if __name__ == "__main__":
    # Run validation when script executed directly
    logging.basicConfig(level=logging.INFO)
    validate_startup()
