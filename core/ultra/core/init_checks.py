# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

"""
FATDOG Trading System - Initialization Checks
Provides clear, user-friendly error messages for missing dependencies
"""
import logging


import sys
import importlib
import platform
from typing import List, Tuple, Optional


class InitializationError(Exception):
    """Raised when system initialization fails with user guidance"""

    def __init__(self, message: str, fix_steps: List[str]):
        super().__init__(message)
        self.fix_steps = fix_steps


def check_python_version():
    """Check if Python version is supported"""
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 8):
        raise InitializationError(
            f"Python {version.major}.{version.minor} detected. Python 3.8+ is required.",
            [
                "1. Install Python 3.8 or higher from python.org",
                "2. Update your virtual environment: python -m venv .venv",
                "3. Activate the new environment: .venv\\Scripts\\activate",
                "4. Reinstall dependencies: pip install -r requirements.txt",
            ],
        )


def check_required_packages() -> List[Tuple[str, bool, str]]:
    """
    Check all required packages and return list of (package, installed, fix_command)
    """
    required_packages = [
        ("ccxt", "pip install ccxt"),
        ("pandas", "pip install pandas"),
        ("numpy", "pip install numpy"),
        ("aiohttp", "pip install aiohttp"),
        ("websockets", "pip install websockets"),
        ("psutil", "pip install psutil"),
        ("python-dotenv", "pip install python-dotenv"),
        ("asyncio", "Built-in module - should be available", True),
        ("logging", "Built-in module - should be available", True),
        ("decimal", "Built-in module - should be available", True),
    ]

    results = []
    for package, fix_command in required_packages:
        try:
            importlib.import_module(package)
            results.append((package, True, fix_command))
        except ImportError:
            results.append((package, False, fix_command))

    return results


def check_environment_files():
    """Check if required environment files exist"""
    import os
    from pathlib import Path

    required_files = [".env", "config/accounts.json", "config/TRADING_RULES.json"]

    missing_files = []
    for file_path in required_files:
        if not Path(file_path).exists():
            missing_files.append(file_path)

    return missing_files


def run_all_checks():
    """Run all initialization checks and provide comprehensive feedback"""
    logger.info("🔍 FATDOG Trading System - Initialization Checks")
    logger.info("=" * 60)

    # Check Python version
    try:
        check_python_version()
        logger.info("✅ Python version check passed")
    except InitializationError as e:
        logger.info(f"❌ {e}")
        logger.info("\nFix steps:")
        for step in e.fix_steps:
            logger.info(f"   {step}")
        return False

    # Check required packages
    logger.info("\n📦 Checking required packages...")
    package_results = check_required_packages()
    missing_packages = [p for p in p if not p[1]]

    if missing_packages:
        logger.info(f"❌ Missing {len(missing_packages)} required packages:")
        for package, _, fix_command in missing_packages:
            logger.info(f"   - {package}: {fix_command}")

        logger.info("\n🔧 Quick fix command:")
        all_fixes = " ".join(
            set(cmd for _, _, cmd in missing_packages if not cmd.startswith("Built-in"))
        )
        logger.info(f"   {all_fixes}")
        return False
    else:
        logger.info("✅ All required packages installed")

    # Check environment files
    logger.info("\n📁 Checking configuration files...")
    missing_files = check_environment_files()
    if missing_files:
        logger.info(f"❌ Missing {len(missing_files)} configuration files:")
        for file_path in missing_files:
            if file_path == ".env":
                print(
                    f"   - {file_path}: Copy from .env.example and fill in your API keys"
                )
            else:
                logger.info(f"   - {file_path}: Create or restore this configuration file")
        return False
    else:
        logger.info("✅ All configuration files present")

    # Check system resources
    logger.info("\n💻 Checking system resources...")
    try:
        import psutil

        memory_gb = psutil.virtual_memory().total / (1024**3)
        if memory_gb < 4:
            logger.info(f"⚠️ Low memory detected: {memory_gb:.1f}GB (8GB+ recommended)")
        else:
            logger.info(f"✅ Memory: {memory_gb:.1f}GB")
    except:
        logger.info("⚠️ Could not check memory usage")

    logger.info("\n✅ All initialization checks passed!")
    logger.info("🚀 FATDOG Trading System is ready to start.")
    return True


def check_imports_safely():
    """
    Attempt all critical imports with helpful error messages
    This should be called before any other imports
    """
    critical_imports = {
        "ccxt": "Core exchange library - pip install ccxt",
        "pandas": "Data analysis - pip install pandas",
        "numpy": "Numerical operations - pip install numpy",
        "aiohttp": "Async HTTP client - pip install aiohttp",
        "websockets": "WebSocket support - pip install websockets",
        "psutil": "System monitoring - pip install psutil",
        "dotenv": "Environment variables - pip install python-dotenv",
    }

    failed_imports = []

    for module, fix_command in critical_imports.items():
        try:
            importlib.import_module(module)
        except ImportError as e:
            failed_imports.append((module, fix_command, str(e)))

    if failed_imports:
        logger.info("\n❌ CRITICAL: Failed to import required modules:")
        for module, fix_command, error in failed_imports:
            logger.info(f"\n📦 Module: {module}")
            logger.error(f"   Error: {error}")
            logger.info(f"   Fix: {fix_command}")

        logger.info("\n🔧 Run this command to fix all missing packages:")
        logger.info("   pip install " + " ".join(m.split()[2] for m, _, _ in failed_imports))
        return False

    return True


# Export key functions for easy import
__all__ = [
    "run_all_checks",
    "check_imports_safely",
    "InitializationError",
    "check_python_version",
    "check_required_packages",
    "check_environment_files",
]
