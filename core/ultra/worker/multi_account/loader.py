"""
Loader
"""

import os
from typing import List, Optional
from pathlib import Path

from .config import AccountConfig
from .logging_utils import debug
from .constants import SUPPORTED_WORKER_TYPES
import traceback
import logging

logger = logging.getLogger(__name__)


def load_accounts_from_env() -> List[AccountConfig]:
    """
    AUTOMATICALLY load account configurations from multiple sources - NO PROMPTS.

    Sources checked in order:
    1. .env.local file (project root)
    2. .env file (project root)
    3. System environment variables
    4. Cursor secrets/environment variables

    Supports multiple naming conventions:
    - ACCOUNT_1_NAME, ACCOUNT_1_API_KEY, ACCOUNT_1_SECRET_KEY, ACCOUNT_1_PASSPHRASE
    - ACCOUNT_2_NAME, ACCOUNT_2_API_KEY, ACCOUNT_2_SECRET_KEY, ACCOUNT_2_PASSPHRASE
    OR
    - BITGET_API_KEY (Account 1), BITGET_SECRET_KEY, BITGET_PASSPHRASE
    - BITGET_API_KEY_2 (Account 2), BITGET_SECRET_KEY_2, BITGET_PASSPHRASE_2
    """
    logger.debug("🔍 DEBUG: load_accounts_from_env() called")
    try:
        from dotenv import load_dotenv
        from pathlib import Path

        try:
            project_root = Path(__file__).resolve().parents[4]
        except Exception:
            project_root = Path.cwd()
        logger.debug(f"🔍 DEBUG: Using resolved project_root = {project_root}")

        # AUTOMATIC LOADING - Check all sources silently
        # 1. Load .env.local (highest priority)
        env_local = project_root / ".env.local"
        logger.debug(
            f"🔍 DEBUG: env_local path = {env_local}, exists = {env_local.exists()}"
        )
        if env_local.exists():
            load_dotenv(dotenv_path=env_local, override=True)
            logger.debug(f"🔍 DEBUG: Loaded .env.local from {env_local}")
            if debug:
                debug.info(f"✅ Loaded .env.local from {env_local}")

        # 2. Load .env (fallback)
        env_file = project_root / ".env"
        if env_file.exists():
            load_dotenv(
                dotenv_path=env_file, override=False
            )  # Don't override .env.local
            if debug:
                debug.info(f"✅ Loaded .env from {env_file}")

        # 3. System environment variables are already loaded
        # 4. Cursor secrets are in environment variables (already accessible via os.getenv)

        accounts = []

        try:
            # Helper function to get env var from multiple sources
            def get_env_var(*keys, default=""):
                """Get environment variable from multiple possible keys."""
                for key in keys:
                    value = os.getenv(key, "")
                    if value:
                        logger.debug(f"🔍 DEBUG: Found {key} = {value[:20]}...")
                        return value
                logger.debug(f"🔍 DEBUG: No value found for keys: {keys}")
                return default

            # Try Account 1 - Check ALL naming conventions automatically
            logger.debug("🔍 DEBUG: Checking Account 1...")
            account_1_name = get_env_var(
                "ACCOUNT_1_NAME", "BITGET_ACCOUNT_1_NAME", default="Account 1"
            )
            logger.debug(f"🔍 DEBUG: account_1_name = '{account_1_name}'")
            account_1_api = get_env_var("ACCOUNT_1_API_KEY", "BITGET_API_KEY")
            account_1_secret = get_env_var("ACCOUNT_1_SECRET_KEY", "BITGET_SECRET_KEY")
            account_1_passphrase = get_env_var(
                "ACCOUNT_1_PASSPHRASE", "BITGET_PASSPHRASE"
            )
            account_1_worker_type = get_env_var(
                "ACCOUNT_1_WORKER_TYPE", default="TradingWorker"
            )

            print(
                f"🔍 DEBUG: Account 1 credentials - API: {'YES' if account_1_api else 'NO'}, Secret: {'YES' if account_1_secret else 'NO'}, Passphrase: {'YES' if account_1_passphrase else 'NO'}"
            )

            if account_1_api and account_1_secret and account_1_passphrase:
                accounts.append(
                    AccountConfig(
                        account_id="account_1",
                        account_name=account_1_name,
                        api_key=account_1_api,
                        secret_key=account_1_secret,
                        passphrase=account_1_passphrase,
                        worker_type=account_1_worker_type,
                    )
                )
                if debug:
                    debug.info(
                        f"✅ Auto-loaded Account 1: {account_1_name} (Worker: {account_1_worker_type})"
                    )

            # Try Account 2 - Check ALL naming conventions automatically
            account_2_name = get_env_var(
                "ACCOUNT_2_NAME", "BITGET_ACCOUNT_2_NAME", default="Account 2"
            )
            account_2_api = get_env_var("ACCOUNT_2_API_KEY", "BITGET_API_KEY_2")
            account_2_secret = get_env_var(
                "ACCOUNT_2_SECRET_KEY", "BITGET_SECRET_KEY_2"
            )
            account_2_passphrase = get_env_var(
                "ACCOUNT_2_PASSPHRASE", "BITGET_PASSPHRASE_2"
            )
            account_2_worker_type = get_env_var(
                "ACCOUNT_2_WORKER_TYPE", default="TradingWorker"
            )

            if account_2_api and account_2_secret and account_2_passphrase:
                accounts.append(
                    AccountConfig(
                        account_id="account_2",
                        account_name=account_2_name,
                        api_key=account_2_api,
                        secret_key=account_2_secret,
                        passphrase=account_2_passphrase,
                        worker_type=account_2_worker_type,
                    )
                )
                if debug:
                    debug.info(
                        f"✅ Auto-loaded Account 2: {account_2_name} (Worker: {account_2_worker_type})"
                    )

            # Try Account 3-5 if they exist
            for i in range(3, 6):
                account_name = get_env_var(
                    f"ACCOUNT_{i}_NAME",
                    f"BITGET_ACCOUNT_{i}_NAME",
                    default=f"Account {i}",
                )
                account_api = get_env_var(f"ACCOUNT_{i}_API_KEY", f"BITGET_API_KEY_{i}")
                account_secret = get_env_var(
                    f"ACCOUNT_{i}_SECRET_KEY", f"BITGET_SECRET_KEY_{i}"
                )
                account_passphrase = get_env_var(
                    f"ACCOUNT_{i}_PASSPHRASE", f"BITGET_PASSPHRASE_{i}"
                )
                account_worker_type = get_env_var(
                    f"ACCOUNT_{i}_WORKER_TYPE", default="TradingWorker"
                )

                if account_api and account_secret and account_passphrase:
                    accounts.append(
                        AccountConfig(
                            account_id=f"account_{i}",
                            account_name=account_name,
                            api_key=account_api,
                            secret_key=account_secret,
                            passphrase=account_passphrase,
                            worker_type=account_worker_type,
                        )
                    )
                    if debug:
                        debug.info(
                            f"✅ Auto-loaded Account {i}: {account_name} (Worker: {account_worker_type})"
                        )

            # SILENT FAILURE - Return empty list if no accounts found (don't raise error)
            if not accounts:
                if debug:
                    debug.warning(
                        "⚠️  No accounts found in .env.local, .env, or environment variables"
                    )
                # Return empty list - let the caller handle it gracefully

            return accounts

        except Exception as e:
            import traceback

            traceback.print_exc()
            return []

    except Exception as e:
        import traceback

        traceback.print_exc()
        return []
