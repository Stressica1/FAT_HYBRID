# -*- coding: utf-8 -*-
#!/usr/bin/env python3
"""
LIVE ULTRA REGULAR BOT - REAL TRADING EXECUTION
===============================================
Runs the MAIN2 worker in LIVE TRADING mode with ULTRA_REGULAR_WEIGHTS

WARNING: This executes REAL TRADES with REAL MONEY!
- Ensure API keys are configured correctly
- Ensure sufficient account balance
- Monitor positions closely
- Use at your own risk
"""

import asyncio
import logging
import os
from pathlib import Path
import sys
import warnings
from typing import Any, Dict, Optional, TYPE_CHECKING

from dotenv import load_dotenv

# Add current directory to Python path so we can import local modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath('.'))  # Also add current working directory

# Suppress aiohttp unclosed connector warnings
warnings.filterwarnings("ignore", message=".*unclosed.*", category=ResourceWarning)
warnings.filterwarnings("ignore", message=".*connector.*", category=ResourceWarning)
warnings.filterwarnings("ignore", message=".*bitget.*close.*", category=UserWarning)
logging.getLogger("aiohttp").setLevel(logging.ERROR)
logging.getLogger("ccxt").setLevel(logging.WARNING)

# Force UTF-8 encoding
os.environ['PYTHONIOENCODING'] = 'utf-8'
os.environ['PYTHONUTF8'] = '1'

# Load environment variables from .env.local first, then .env as fallback
env_local_path = Path(__file__).parent / '.env.local'
env_path = Path(__file__).parent / '.env'

if env_local_path.exists():
    load_dotenv(dotenv_path=env_local_path, override=True)
    logger.info("Loaded environment from .env.local")
elif env_path.exists():
    load_dotenv(dotenv_path=env_path, override=True)
    logger.info("Loaded environment from .env")
else:
    logger.warning("WARNING: No .env.local or .env file found")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - LIVE ULTRA - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('live_ultra_bot.log', encoding='utf-8')
    ]
)
logging.raiseExceptions = False
logger = logging.getLogger(__name__)

try:
    from worker.mcp_worker import MCPWorker, WorkerConfig
except ImportError as exc:
    logger.error("Failed to import worker: %s", exc)
    logger.error("Current directory: %s", os.getcwd())
    logger.error("Python path: %s", sys.path)
    raise

# Forward declaration for type checking without importing heavy modules globally
if TYPE_CHECKING:  # pragma: no cover - for typing only
    from worker.live_trader import LiveTrader

# TEMPORARILY DISABLED WebSocket for debugging enhanced scorer
# Active LiveTrader instance (kept global so WebSocket callbacks stay alive)
# live_trader_instance: Optional["LiveTrader"] = None

async def _initialize_live_trader_ws(config: "WorkerConfig") -> Dict[str, Any]:
    """DISABLED: Return empty dict for REST-only mode to test enhanced scorer."""
    logger.info("[WS] WebSocket disabled for debugging - using REST API only")
    return {}

# async def _initialize_live_trader_ws(config: "WorkerConfig") -> Dict[str, Any]:
#     """Spin up LiveTrader WebSocket pipeline and share its orderbook cache."""
#     global live_trader_instance

#     try:
#         from worker.live_trader import LiveTrader  # Import lazily to reduce startup cost
#     except ImportError as exc:
#         logger.warning("[WS] LiveTrader unavailable: %s", exc)
#         return {}

#     if live_trader_instance is None:
#         logger.info("[WS] Bootstrapping LiveTrader for shared WebSocket cache…")
#         live_trader_instance = LiveTrader()

#     ws_cache: Dict[str, Any] = live_trader_instance.ws_orderbooks

#     try:
#         await live_trader_instance._setup_websocket()
#     except Exception as exc:
#         logger.warning("[WS] Unable to initialize Bitget WebSocket: %s", exc)
#         return ws_cache

#     ws_client = getattr(live_trader_instance, "ws_client", None)
#     if not ws_client or not getattr(ws_client, "connected", False):
#         logger.warning("[WS] Bitget WebSocket not connected; continuing without live cache")
#         return ws_cache

#     try:
#         symbols = await live_trader_instance._get_leverage_eligible_symbols_async()
#         if config.max_symbols:
#             symbols = symbols[: config.max_symbols]
#         await live_trader_instance._subscribe_symbols_ws(symbols)
#         prime_delay = max(0.0, float(os.getenv('ULTRA_WS_PRIME_DELAY', '3')))
#         if prime_delay:
#             logger.info("[WS] Waiting %.1fs for initial orderbook snapshots…", prime_delay)
#             await asyncio.sleep(prime_delay)
#     except Exception as exc:
#         logger.warning("[WS] Symbol subscription priming issue: %s", exc)

#     logger.info("[WS] LiveTrader cache primed (%d symbols)", len(ws_cache))
#     return ws_cache


async def _shutdown_live_trader():
    """DISABLED: No WebSocket to close."""
    pass

# async def _shutdown_live_trader():
#     """Close LiveTrader WebSocket resources on exit."""
#     global live_trader_instance
#     if not live_trader_instance:
#         return

#     try:
#         ws_client = getattr(live_trader_instance, "ws_client", None)
#         if ws_client:
#             await ws_client.close()
#             logger.info("[WS] LiveTrader WebSocket closed")
#     except Exception as exc:
#         logger.warning("[WS] LiveTrader shutdown warning: %s", exc)
#     finally:
#         live_trader_instance = None


async def run_live_ultra_bot():
    """Run the worker in live trading mode with ULTRA_REGULAR_WEIGHTS"""
    # Import worker AFTER environment is loaded
    try:
        # Add the current directory to path for imports
        current_dir = os.path.dirname(os.path.abspath(__file__))
        if current_dir not in sys.path:
            sys.path.insert(0, current_dir)

        from worker.mcp_worker import MCPWorker, WorkerConfig
        logger.info("Worker import successful")
    except ImportError as e:
        logger.error(f"Failed to import worker: {e}")
        logger.error(f"Current directory: {os.getcwd()}")
        logger.error(f"Python path: {sys.path}")
        raise
    
    # Create configuration for LIVE TRADING
    config = WorkerConfig()
    # Override the default values
    config.paper_trading = False  # LIVE TRADING MODE
    config.execute_trades = True  # ENABLE REAL TRADE EXECUTION
    config.max_symbols = 500  # Scan all altcoins
    config.confidence_threshold = 78.0  # Core minimum confidence (matches 78% requirement)
    config.leverage_range = (20, 50)  # 20x-50x dynamic leverage (matches requirement)
    config.margin_mode = "cross"  # Cross margin mode
    
    # Verify API keys are configured - check all possible key sets
    api_key_sets = [
        ('BITGET_API_KEY', 'BITGET_SECRET_KEY', 'BITGET_PASSPHRASE'),
        ('BITGET_API_KEY_2', 'BITGET_SECRET_KEY_2', 'BITGET_PASSPHRASE_2'),
        ('BITGET_API_KEY_3', 'BITGET_SECRET_KEY_3', 'BITGET_PASSPHRASE_3'),
        ('BITGET_API_KEY_4', 'BITGET_SECRET_KEY_4', 'BITGET_PASSPHRASE_4'),
    ]
    
    found_keys = []
    for api_key, secret_key, passphrase in api_key_sets:
        if all([os.getenv(api_key), os.getenv(secret_key), os.getenv(passphrase)]):
            found_keys.append(f"{api_key} (set)")
    
    if not found_keys:
        logger.error("No API keys found in environment variables!")
        logger.error("Please configure at least one set of API keys in .env.local:")
        logger.error("  BITGET_API_KEY=your_key")
        logger.error("  BITGET_SECRET_KEY=your_secret")
        logger.error("  BITGET_PASSPHRASE=your_passphrase")
        sys.exit(1)
    
    logger.info(f"Found {len(found_keys)} API key set(s): {', '.join(found_keys)}")

    # DEBUG: Log the actual config values
    logger.info(f"[CONFIG_DEBUG] Config object - confidence_threshold: {config.confidence_threshold}")
    logger.info(f"[CONFIG_DEBUG] Config object - paper_trading: {config.paper_trading}")
    logger.info(f"[CONFIG_DEBUG] Config object - execute_trades: {config.execute_trades}")

    logger.info("=" * 70)
    logger.info("LIVE ULTRA REGULAR BOT - STARTING")
    logger.info("=" * 70)
    logger.info("Configuration:")
    logger.info(f"  Mode: LIVE TRADING (real money)")
    logger.info(f"  Weights: ULTRA_REGULAR_WEIGHTS")
    logger.info(f"  Confidence Threshold: {config.confidence_threshold}%")
    logger.info(f"  Leverage Range: {config.leverage_range[0]}x-{config.leverage_range[1]}x")
    logger.info(f"  Max Symbols: {config.max_symbols}")
    logger.info(f"  Margin Mode: {config.margin_mode}")
    logger.info(f"  Capital per Trade: 3% (up to 5% max)")
    logger.info(f"  Max Total Capital: 60%")
    logger.info("=" * 70)
    logger.info("")
    
    # Initialize worker
    # Bootstrap shared WebSocket L2 cache (best-effort; falls back to REST)
    try:
        ws_orderbooks = await _initialize_live_trader_ws(config)
    except Exception as exc:
        logger.warning("[WS] Bootstrap failure (continuing with REST-only data): %s", exc)
        ws_orderbooks = {}

    logger.info(f"[CONFIG_CHECK] Before MCPWorker - confidence_threshold: {config.confidence_threshold}")
    worker = MCPWorker(config)
    logger.info(f"[CONFIG_CHECK] After MCPWorker - worker.config.confidence_threshold: {worker.config.confidence_threshold}")

    # Share WebSocket cache reference even if currently empty so future updates propagate
    worker.ws_orderbooks = ws_orderbooks if ws_orderbooks is not None else {}
    if ws_orderbooks:
        logger.info(f"[WS] Injected {len(ws_orderbooks)} cached orderbooks before analysis")
    else:
        logger.info("[WS] No cached orderbooks yet – worker will fallback to REST until WS fills")
    
    # Setup signal handling for graceful shutdown
    import signal
    shutdown_requested = False
    
    def signal_handler(signum, frame):
        nonlocal shutdown_requested
        try:
            logger.info(f"Received signal {signum}, initiating graceful shutdown...")
        except Exception:
            # Never allow logging failures to break signal handling
            pass
        shutdown_requested = True
        try:
            worker.stop()
        except Exception:
            # Worker shutdown should never raise from within a signal handler
            pass
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # Run worker
        logger.info("Starting worker in LIVE TRADING mode...")
        await worker.run_worker_loop()
        
    except KeyboardInterrupt:
        logger.info("Worker interrupted by user")
        worker.stop()
    except Exception as e:
        logger.error(f"Worker fatal error: {e}", exc_info=True)
        worker.stop()
        sys.exit(1)
    
    logger.info("LIVE ULTRA BOT shutdown complete")
    return worker

async def main():
    """Main entry point"""
    worker = None
    try:
        # Auto-start live trading (no confirmation required)
        worker = await run_live_ultra_bot()

    except Exception as e:
        logger.error(f"Fatal error in main: {e}", exc_info=True)
        # Try to cleanup if worker exists
        if worker:
            try:
                await worker.cleanup_resources()
            except Exception as cleanup_error:
                logger.warning(f"Cleanup error: {cleanup_error}")
        raise
    finally:
        # Ensure cleanup happens even on normal exit
        if worker:
            try:
                logger.info("Performing final cleanup...")
                await worker.cleanup_resources()
                logger.info("Final cleanup completed")
                # Small delay to ensure cleanup takes effect
                await asyncio.sleep(0.5)
            except Exception as cleanup_error:
                logger.warning(f"Final cleanup warning: {cleanup_error}")
        await _shutdown_live_trader()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutdown requested")
        # Give a moment for cleanup to complete
        import time
        time.sleep(0.1)
        sys.exit(0)
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        # Give a moment for cleanup to complete
        import time
        time.sleep(0.1)
        sys.exit(1)
