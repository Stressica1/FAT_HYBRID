#!/usr/bin/env python3
"""
Real-time Error Alerting System

Provides real-time notifications for critical errors via:
- Discord webhook alerts
- Telegram bot alerts
- Email alerts (optional)
- Custom webhook alerts

Author: FATDOG Institutional Trading System
"""

import asyncio
import json
import logging
import os
import smtplib
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, List, Optional, Any
import aiohttp
from pathlib import Path


class ErrorAlerter:
    """Real-time error alerting system"""

    def __init__(self):
        self.logger = logging.getLogger("error_alerter")
        self.alert_counts = {}
        self.last_alerts = {}
        self.rate_limit_minutes = 5  # Minimum time between same error alerts

        # Load alert configuration
        self.config = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        """Load alerting configuration from environment or config file"""
        config = {
            "discord": {
                "enabled": os.getenv("DISCORD_ALERTS_ENABLED", "false").lower()
                == "true",
                "webhook_url": os.getenv("DISCORD_WEBHOOK_URL", ""),
                "mention_role": os.getenv("DISCORD_MENTION_ROLE", ""),
                "mention_users": (
                    os.getenv("DISCORD_MENTION_USERS", "").split(",")
                    if os.getenv("DISCORD_MENTION_USERS")
                    else []
                ),
            },
            "telegram": {
                "enabled": os.getenv("TELEGRAM_ALERTS_ENABLED", "false").lower()
                == "true",
                "bot_token": os.getenv("TELEGRAM_BOT_TOKEN", ""),
                "chat_ids": (
                    os.getenv("TELEGRAM_CHAT_IDS", "").split(",")
                    if os.getenv("TELEGRAM_CHAT_IDS")
                    else []
                ),
            },
            "email": {
                "enabled": os.getenv("EMAIL_ALERTS_ENABLED", "false").lower() == "true",
                "smtp_server": os.getenv("EMAIL_SMTP_SERVER", ""),
                "smtp_port": int(os.getenv("EMAIL_SMTP_PORT", "587")),
                "username": os.getenv("EMAIL_USERNAME", ""),
                "password": os.getenv("EMAIL_PASSWORD", ""),
                "to_addresses": (
                    os.getenv("EMAIL_TO_ADDRESSES", "").split(",")
                    if os.getenv("EMAIL_TO_ADDRESSES")
                    else []
                ),
            },
            "webhook": {
                "enabled": os.getenv("WEBHOOK_ALERTS_ENABLED", "false").lower()
                == "true",
                "url": os.getenv("WEBHOOK_ALERT_URL", ""),
                "headers": json.loads(os.getenv("WEBHOOK_HEADERS", "{}")),
            },
        }

        # Validate configuration
        for service, cfg in config.items():
            if cfg["enabled"]:
                if service == "discord" and not cfg["webhook_url"]:
                    self.logger.warning(
                        f"Discord alerts enabled but webhook URL missing"
                    )
                    cfg["enabled"] = False
                elif service == "telegram" and (
                    not cfg["bot_token"] or not cfg["chat_ids"]
                ):
                    self.logger.warning(
                        f"Telegram alerts enabled but bot token or chat IDs missing"
                    )
                    cfg["enabled"] = False
                elif service == "email" and not all(
                    [
                        cfg["smtp_server"],
                        cfg["username"],
                        cfg["password"],
                        cfg["to_addresses"],
                    ]
                ):
                    self.logger.warning(
                        f"Email alerts enabled but configuration incomplete"
                    )
                    cfg["enabled"] = False
                elif service == "webhook" and not cfg["url"]:
                    self.logger.warning(f"Webhook alerts enabled but URL missing")
                    cfg["enabled"] = False

        return config

    async def send_critical_alert(
        self, error: Exception, context: Dict[str, Any], correlation_id: str
    ):
        """Send real-time alerts for critical errors"""

        error_key = f"{type(error).__name__}:{str(error)[:100]}"
        now = datetime.utcnow()

        # Check rate limiting
        if error_key in self.last_alerts:
            time_since_last = (now - self.last_alerts[error_key]).total_seconds()
            if time_since_last < self.rate_limit_minutes * 60:
                self.logger.debug(f"Rate limiting alert for {error_key}")
                return

        self.last_alerts[error_key] = now
        self.alert_counts[error_key] = self.alert_counts.get(error_key, 0) + 1

        # Prepare alert message
        alert_msg = self._format_alert_message(error, context, correlation_id)

        # Send alerts concurrently
        tasks = []

        if self.config["discord"]["enabled"]:
            tasks.append(self._send_discord_alert(alert_msg, error, correlation_id))

        if self.config["telegram"]["enabled"]:
            tasks.append(self._send_telegram_alert(alert_msg, error, correlation_id))

        if self.config["email"]["enabled"]:
            tasks.append(self._send_email_alert(alert_msg, error, correlation_id))

        if self.config["webhook"]["enabled"]:
            tasks.append(self._send_webhook_alert(alert_msg, error, correlation_id))

        if tasks:
            try:
                await asyncio.gather(*tasks, return_exceptions=True)
            except Exception as e:
                self.logger.error(f"Failed to send alerts: {e}")

    def _format_alert_message(
        self, error: Exception, context: Dict[str, Any], correlation_id: str
    ) -> str:
        """Format error message for alerts"""

        # Build message
        msg = f"🚨 CRITICAL TRADING ERROR 🚨\n\n"
        msg += f"**Error:** {type(error).__name__}\n"
        msg += f"**Message:** {str(error)[:200]}\n"
        msg += f"**Correlation ID:** {correlation_id}\n"
        msg += f"**Time:** {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}\n\n"

        if context:
            msg += "**Context:**\n"
            for key, value in context.items():
                msg += f"- {key}: {str(value)[:100]}\n"

        # Add count if this is a repeat error
        error_key = f"{type(error).__name__}:{str(error)[:100]}"
        if self.alert_counts.get(error_key, 0) > 1:
            msg += f"\n⚠️ This error has occurred {self.alert_counts[error_key]} times"

        return msg

    async def _send_discord_alert(
        self, message: str, error: Exception, correlation_id: str
    ):
        """Send alert to Discord via webhook"""
        try:
            webhook_url = self.config["discord"]["webhook_url"]

            # Add mentions if configured
            if self.config["discord"]["mention_role"]:
                message = f"@{self.config['discord']['mention_role']} " + message

            if self.config["discord"]["mention_users"]:
                mentions = " ".join(
                    [f"<@{uid}>" for uid in self.config["discord"]["mention_users"]]
                )
                message = mentions + " " + message

            # Prepare Discord payload
            payload = {
                "content": message[:2000],  # Discord limit
                "username": "FATDOG Error Alert",
                "avatar_url": "https://i.imgur.com/6QqQhZg.png",  # Red alert icon
                "embeds": [
                    {
                        "title": "Critical Trading System Error",
                        "description": f"**Correlation ID:** `{correlation_id}`",
                        "color": 0xFF0000,  # Red
                        "timestamp": datetime.utcnow().isoformat(),
                    }
                ],
            }

            async with aiohttp.ClientSession() as session:
                async with session.post(webhook_url, json=payload) as response:
                    if response.status != 204:
                        self.logger.error(f"Discord alert failed: {response.status}")
                    else:
                        self.logger.info("Discord alert sent successfully")

        except Exception as e:
            self.logger.error(f"Failed to send Discord alert: {e}")

    async def _send_telegram_alert(
        self, message: str, error: Exception, correlation_id: str
    ):
        """Send alert to Telegram"""
        try:
            bot_token = self.config["telegram"]["bot_token"]
            chat_ids = self.config["telegram"]["chat_ids"]

            # Telegram has 4096 character limit
            if len(message) > 4000:
                message = message[:4000] + "\n... (truncated)"

            tasks = []
            for chat_id in chat_ids:
                url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
                payload = {
                    "chat_id": chat_id,
                    "text": message,
                    "parse_mode": "Markdown",
                }
                tasks.append(self._send_telegram_message(url, payload))

            await asyncio.gather(*tasks)
            self.logger.info("Telegram alerts sent successfully")

        except Exception as e:
            self.logger.error(f"Failed to send Telegram alert: {e}")

    async def _send_telegram_message(self, url: str, payload: Dict):
        """Send individual Telegram message"""
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload) as response:
                if response.status != 200:
                    data = await response.json()
                    self.logger.error(f"Telegram message failed: {data}")

    async def _send_email_alert(
        self, message: str, error: Exception, correlation_id: str
    ):
        """Send alert via email"""
        try:
            cfg = self.config["email"]

            # Create message
            msg = MimeMultipart()
            msg["From"] = cfg["username"]
            msg["To"] = ", ".join(cfg["to_addresses"])
            msg["Subject"] = f"🚨 FATDOG Critical Error - {correlation_id}"

            # Convert markdown to plain text for email
            email_body = message.replace("**", "").replace("*", "").replace("`", "")
            msg.attach(MimeText(email_body, "plain"))

            # Send email
            with smtplib.SMTP(cfg["smtp_server"], cfg["smtp_port"]) as server:
                server.starttls()
                server.login(cfg["username"], cfg["password"])
                server.send_message(msg)

            self.logger.info("Email alert sent successfully")

        except Exception as e:
            self.logger.error(f"Failed to send email alert: {e}")

    async def _send_webhook_alert(
        self, message: str, error: Exception, correlation_id: str
    ):
        """Send alert to custom webhook"""
        try:
            cfg = self.config["webhook"]

            payload = {
                "error_type": type(error).__name__,
                "error_message": str(error),
                "correlation_id": correlation_id,
                "timestamp": datetime.utcnow().isoformat(),
                "message": message,
            }

            headers = {"Content-Type": "application/json", **cfg["headers"]}

            async with aiohttp.ClientSession() as session:
                async with session.post(
                    cfg["url"], json=payload, headers=headers
                ) as response:
                    if response.status not in [200, 201, 204]:
                        self.logger.error(f"Webhook alert failed: {response.status}")
                    else:
                        self.logger.info("Webhook alert sent successfully")

        except Exception as e:
            self.logger.error(f"Failed to send webhook alert: {e}")

    def get_alert_stats(self) -> Dict[str, Any]:
        """Get alert statistics"""
        return {
            "total_alerts": sum(self.alert_counts.values()),
            "unique_errors": len(self.alert_counts),
            "error_counts": dict(self.alert_counts),
            "last_alerts": {k: v.isoformat() for k, v in self.last_alerts.items()},
        }


# Global alerter instance
error_alerter = ErrorAlerter()

# Export for use
__all__ = ["ErrorAlerter", "error_alerter"]
