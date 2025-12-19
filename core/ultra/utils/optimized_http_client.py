"""
Optimized HTTP Client for Bitget API
=====================================

Provides optimized HTTP client functionality for Bitget API interactions.
"""

import aiohttp
import asyncio
from typing import Optional, Dict, Any

class BitgetAPIClient:
    """
    Optimized Bitget API client with connection pooling and async support.
    """

    def __init__(self, api_key: Optional[str] = None, secret_key: Optional[str] = None, passphrase: Optional[str] = None):
        self.api_key = api_key
        self.secret_key = secret_key
        self.passphrase = passphrase
        self.session: Optional[aiohttp.ClientSession] = None

    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def get(self, url: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Make GET request"""
        if not self.session:
            raise RuntimeError("Client not initialized. Use async context manager.")

        async with self.session.get(url, params=params) as response:
            return await response.json()

    async def post(self, url: str, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Make POST request"""
        if not self.session:
            raise RuntimeError("Client not initialized. Use async context manager.")

        async with self.session.post(url, json=data) as response:
            return await response.json()

def get_bitget_client(api_key: Optional[str] = None, secret_key: Optional[str] = None, passphrase: Optional[str] = None) -> BitgetAPIClient:
    """
    Factory function to get a Bitget API client instance.
    """
    return BitgetAPIClient(api_key, secret_key, passphrase)
