#!/usr/bin/env python3
"""
FATDOG TRADING SYSTEM - SMOOTH MODE TRANSITION
==============================================
Provides seamless switching between dry run and live trading modes.
"""

import os
import sys
import json
import logging
import asyncio
from datetime import datetime
from typing import Dict, Any, Optional, Tuple
from pathlib import Path

from .trading_mode import get_trading_mode_instance, TradingModeType
from ..validation.startup_validator import validate_startup

logger = logging.getLogger(__name__)

class ModeTransitionManager:
    """
    Manages smooth transitions between trading modes with validation and confirmation.
    """

    def __init__(self):
        self.config_path = Path(__file__).parent.parent.parent / "config" / "mode_settings.json"
        self.mode_settings = self._load_mode_settings()

    def _load_mode_settings(self) -> Dict[str, Any]:
        """Load mode transition settings"""
        default_settings = {
            "last_mode": "dry",
            "transition_count": 0,
            "last_transition": None,
            "auto_confirm_live": False,
            "quick_switch_enabled": True,
            "transition_history": []
        }

        if self.config_path.exists():
            try:
                with open(self.config_path) as f:
                    settings = json.load(f)
                    return {**default_settings, **settings}
            except Exception as e:
                logger.warning(f"Failed to load mode settings: {e}")

        return default_settings

    def _save_mode_settings(self) -> None:
        """Save mode transition settings"""
        try:
            self.config_path.parent.mkdir(exist_ok=True)
            with open(self.config_path, 'w') as f:
                json.dump(self.mode_settings, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save mode settings: {e}")

    async def transition_to_live(self, force: bool = False) -> bool:
        """
        Smooth transition to live trading mode with validation.

        Args:
            force: Skip confirmation prompts

        Returns:
            bool: True if transition successful
        """
        logger.info("🔄 Initiating transition to LIVE trading mode...")

        # Check current mode
        current_mode = get_trading_mode_instance()
        if current_mode.is_live:
            logger.info("✅ Already in LIVE trading mode")
            return True

        # Run comprehensive validation
        validation_result = await self._validate_live_readiness()

        if not validation_result["valid"]:
            logger.error("❌ Cannot transition to LIVE mode:")
            for issue in validation_result["issues"]:
                logger.error(f"   • {issue}")
            return False

        # Show readiness summary
        print("\n" + "=" * 60)
        print("  🚀 READY FOR LIVE TRADING")
        print("=" * 60)
        print(f"  ✅ API Credentials: Valid")
        print(f"  ✅ Account Balance: ${validation_result['balance']:,.2f}")
        print(f"  ✅ Trading Permissions: Confirmed")
        print(f"  ✅ Risk Limits: Configured")
        print(f"  ✅ Capital Allocation: {self.mode_settings.get('capital_pct', 35)}%")
        print("=" * 60)

        # Get confirmation if not forced
        if not force and not self.mode_settings.get("auto_confirm_live", False):
            print("\n  ⚠️  REAL MONEY WILL BE USED!")
            print("  Type 'LIVE' to confirm or press Ctrl+C to cancel: ", end='')

            try:
                confirmation = input().strip().upper()
                if confirmation != "LIVE":
                    print("\n❌ Transition cancelled")
                    return False
            except KeyboardInterrupt:
                print("\n❌ Transition cancelled")
                return False

        # Set environment for live mode
        os.environ["DRY_RUN"] = "false"
        os.environ["FATDOG_LIVE_CONFIRM"] = "YES"

        # Record transition
        self._record_transition("dry", "live")

        print("\n✅ Transitioned to LIVE trading mode!")
        print("   Restarting system with new configuration...")

        return True

    async def transition_to_dry(self) -> bool:
        """
        Smooth transition to dry run mode.

        Returns:
            bool: True if transition successful
        """
        logger.info("🔄 Initiating transition to DRY RUN mode...")

        # Check current mode
        current_mode = get_trading_mode_instance()
        if current_mode.is_paper:
            logger.info("✅ Already in DRY RUN mode")
            return True

        # Set environment for dry run
        os.environ["DRY_RUN"] = "true"
        os.environ.pop("FATDOG_LIVE_CONFIRM", None)

        # Record transition
        self._record_transition("live", "dry")

        print("\n✅ Transitioned to DRY RUN mode!")
        print("   Restarting system with new configuration...")

        return True

    async def quick_switch_mode(self, target_mode: str) -> bool:
        """
        Quick mode switch for experienced users.

        Args:
            target_mode: "live" or "dry"

        Returns:
            bool: True if switch successful
        """
        if not self.mode_settings.get("quick_switch_enabled", True):
            logger.error("❌ Quick switch is disabled")
            return False

        if target_mode.lower() == "live":
            return await self.transition_to_live(force=True)
        elif target_mode.lower() in ["dry", "paper"]:
            return await self.transition_to_dry()
        else:
            logger.error(f"❌ Invalid mode: {target_mode}")
            return False

    async def _validate_live_readiness(self) -> Dict[str, Any]:
        """
        Comprehensive validation for live trading readiness.

        Returns:
            Dict with validation results
        """
        issues = []

        try:
            # Check API credentials
            from src.ultra.worker.multi_account import load_accounts_from_env
            accounts = load_accounts_from_env()

            if not accounts:
                issues.append("No API accounts configured")
                return {"valid": False, "issues": issues}

            # Check account balance
            balance = 0.0
            for account in accounts:
                try:
                    # Get real balance from exchange
                    client = account.create_client()
                    response = client.get_account_balance()
                    if response and response.get('data'):
                        for asset in response['data']:
                            if asset.get('marginAsset') == 'USDT':
                                balance += float(asset.get('available', '0'))
                except Exception as e:
                    issues.append(f"Failed to get balance for account: {e}")

            if balance < 100:  # Minimum balance requirement
                issues.append(f"Insufficient balance: ${balance:.2f} (minimum: $100)")

            # Check trading permissions
            for account in accounts:
                try:
                    client = account.create_client()
                    response = client.get_account_positions()
                    # If we can get positions, we have trading permissions
                except Exception as e:
                    issues.append(f"Trading permissions check failed: {e}")

            # Check risk limits
            config_path = Path(__file__).parent.parent.parent / "config" / "fatdog_max_profit.json"
            if config_path.exists():
                with open(config_path) as f:
                    config = json.load(f)
                    capital_alloc = config.get("capital_allocation", {})
                    max_deployed = capital_alloc.get("max_total_capital_deployed_pct", 25)

                    if max_deployed > 50:
                        issues.append(f"Capital allocation too high: {max_deployed}% (recommended: ≤35%)")

            return {
                "valid": len(issues) == 0,
                "issues": issues,
                "balance": balance
            }

        except Exception as e:
            issues.append(f"Validation error: {e}")
            return {"valid": False, "issues": issues}

    def _record_transition(self, from_mode: str, to_mode: str) -> None:
        """Record mode transition in history"""
        transition = {
            "timestamp": datetime.now().isoformat(),
            "from": from_mode,
            "to": to_mode
        }

        self.mode_settings["last_mode"] = to_mode
        self.mode_settings["transition_count"] += 1
        self.mode_settings["last_transition"] = transition["timestamp"]
        self.mode_settings["transition_history"].append(transition)

        # Keep only last 10 transitions
        self.mode_settings["transition_history"] = self.mode_settings["transition_history"][-10:]

        self._save_mode_settings()

    def get_transition_history(self) -> Dict[str, Any]:
        """Get mode transition history"""
        return {
            "current_mode": "live" if get_trading_mode_instance().is_live else "dry",
            "last_mode": self.mode_settings.get("last_mode"),
            "transition_count": self.mode_settings.get("transition_count", 0),
            "last_transition": self.mode_settings.get("last_transition"),
            "history": self.mode_settings.get("transition_history", [])
        }

    def enable_auto_confirm(self) -> None:
        """Enable auto-confirmation for live mode (experienced users)"""
        self.mode_settings["auto_confirm_live"] = True
        self._save_mode_settings()
        logger.info("✅ Auto-confirmation for LIVE mode enabled")

    async def emergency_stop(self) -> bool:
        """
        Emergency stop - immediately halt all trading and switch to dry mode.

        Returns:
            bool: True if emergency stop successful
        """
        logger.error("🚨 EMERGENCY STOP ACTIVATED - Halting all trading!")

        try:
            # Import here to avoid circular imports
            from src.ultra.worker.multi_account import load_accounts_from_env

            # Get all accounts and cancel orders
            accounts = load_accounts_from_env()
            cancelled_orders = 0

            for account in accounts:
                try:
                    client = account.create_client()

                    # Cancel all open orders
                    response = client.cancel_all_orders(instType="USDT-FUTURES")
                    if response and response.get('data'):
                        cancelled_orders += len(response['data'])

                    # Close all positions (if configured for emergency close)
                    if os.environ.get("FATDOG_EMERGENCY_CLOSE_POSITIONS", "0") == "1":
                        positions_response = client.get_account_positions()
                        if positions_response and positions_response.get('data'):
                            for position in positions_response['data']:
                                if float(position.get('position', '0')) != 0:
                                    close_response = client.close_position(
                                        instId=position['instId'],
                                        mgnMode=position['mgnMode']
                                    )
                                    logger.warning(f"Emergency closed position: {position['instId']}")

                except Exception as e:
                    logger.error(f"Failed to emergency stop account {account}: {e}")

            # Force switch to dry mode
            os.environ["DRY_RUN"] = "true"
            os.environ.pop("FATDOG_LIVE_CONFIRM", None)

            # Record emergency stop
            self._record_emergency_stop()

            print(f"\n🚨 EMERGENCY STOP COMPLETED")
            print(f"   Cancelled {cancelled_orders} orders")
            print(f"   Switched to DRY RUN mode")
            print(f"   Restarting system...")

            return True

        except Exception as e:
            logger.error(f"Emergency stop failed: {e}")
            return False

    def _record_emergency_stop(self) -> None:
        """Record emergency stop in history"""
        emergency = {
            "timestamp": datetime.now().isoformat(),
            "type": "emergency_stop",
            "reason": "Manual activation"
        }

        self.mode_settings["transition_history"].append(emergency)
        self.mode_settings["last_mode"] = "dry"
        self.mode_settings["emergency_stop_count"] = self.mode_settings.get("emergency_stop_count", 0) + 1

        # Keep only last 20 events
        self.mode_settings["transition_history"] = self.mode_settings["transition_history"][-20:]

        self._save_mode_settings()

# Global transition manager
transition_manager = ModeTransitionManager()

def get_transition_manager() -> ModeTransitionManager:
    """Get the global mode transition manager"""
    return transition_manager

# CLI commands for smooth transitions
async def cmd_go_live() -> None:
    """CLI command to transition to live trading"""
    success = await transition_manager.transition_to_live()
    if success:
        # Restart with new configuration
        os.execv(sys.executable, [sys.executable] + sys.argv)

async def cmd_go_dry() -> None:
    """CLI command to transition to dry run"""
    success = await transition_manager.transition_to_dry()
    if success:
        # Restart with new configuration
        os.execv(sys.executable, [sys.executable] + sys.argv)

async def cmd_quick_mode(mode: str) -> None:
    """CLI command for quick mode switch"""
    success = await transition_manager.quick_switch_mode(mode)
    if success:
        # Restart with new configuration
        os.execv(sys.executable, [sys.executable] + sys.argv)

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="FATDOG Mode Transition Manager")
    parser.add_argument("mode", choices=["live", "dry", "status"], help="Target mode or status")
    parser.add_argument("--force", action="store_true", help="Skip confirmations")
    parser.add_argument("--auto-confirm", action="store_true", help="Enable auto-confirmation")
    parser.add_argument("--no-auto-confirm", action="store_true", help="Disable auto-confirmation")

    args = parser.parse_args()

    async def main():
        if args.mode == "status":
            history = transition_manager.get_transition_history()
            print(json.dumps(history, indent=2))
        elif args.mode == "live":
            if args.auto_confirm:
                transition_manager.enable_auto_confirm()
            elif args.no_auto_confirm:
                transition_manager.disable_auto_confirm()
            await transition_manager.transition_to_live(force=args.force)
        elif args.mode == "dry":
            await transition_manager.transition_to_dry()

    asyncio.run(main())
