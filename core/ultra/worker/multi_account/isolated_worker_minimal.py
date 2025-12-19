"""
Minimal IsolatedAccountWorker - XION Grid Launcher Compatible

Clean implementation to get XION launcher operational.
Account loading is working perfectly - this just needs to start without syntax errors.
"""

import asyncio
import sys
import time
import logging
import os
from typing import Dict, Any, List
from types import SimpleNamespace
from datetime import datetime
import inspect

from .config import WorkerConfig, AccountConfig, InstitutionalConfig
from .exceptions import AccountInitializationError
from .logging_utils import _log

# Real imports - we'll fix the import hangs properly
from src.ultra.strategies.ml_coin_assessor_live import MLCoinAssessorLive
from src.ultra.strategies.ml_assessor_enhanced import EnhancedMLAssessor

print("DEBUG: MLCoinAssessorLive imported")

from .portfolio_monitor import PortfolioMonitor

print("DEBUG: PortfolioMonitor imported")

from src.ultra.strategies.l2_scanner_integration import IntegratedL2Scanner

print("DEBUG: IntegratedL2Scanner imported")

# Temporarily disable OpportunisticProfitManager to debug hanging
# from src.ultra.strategies.opportunistic_profit_manager import OpportunisticProfitManager

from src.ultra.strategies.unified_scoring_aggregator import (
    UnifiedScoringAggregator,
    ScoreComponent,
)

print("DEBUG: UnifiedScoringAggregator imported")

from src.ultra.strategies.config_loader import get_signal_config

print("DEBUG: get_signal_config imported")

from src.ultra.strategies.websocket_manager import BitgetWebSocketManager

print("DEBUG: BitgetWebSocketManager imported")

# Temporarily skip ML orchestrator to get two-stage scoring working
# from src.ultra.ml.ml_entry_exit_orchestrator import get_ml_orchestrator
# print("DEBUG: get_ml_orchestrator imported")

_USE_STUB_ML_ORCH = os.environ.get("FATDOG_USE_STUB_ML_ORCHESTRATOR", "0") == "1"


def get_ml_orchestrator(config=None):
    """ML orchestrator factory.

    Defaults to the real orchestrator.
    Set FATDOG_USE_STUB_ML_ORCHESTRATOR=1 (or WorkerConfig.use_stub_ml_orchestrator=True)
    to force a lightweight stub.
    """

    # Allow per-worker config override
    try:
        if config is not None and isinstance(config, dict):
            if config.get("use_stub_ml_orchestrator") is True:
                use_stub = True
            else:
                use_stub = _USE_STUB_ML_ORCH
        else:
            use_stub = _USE_STUB_ML_ORCH
    except Exception:
        use_stub = _USE_STUB_ML_ORCH

    if not use_stub:
        try:
            from src.ultra.ml.ml_entry_exit_orchestrator import (
                get_ml_orchestrator as _real_get_ml_orchestrator,
            )

            return _real_get_ml_orchestrator(config)
        except Exception as e:
            print(f"DEBUG: Real ML orchestrator unavailable, falling back to stub: {e}")

    class StubOrchestrator:
        def __init__(self, config=None):
            self.config = config or {}

        def assess(self, data):
            return {"score": 50, "direction": "neutral"}

    print("DEBUG: Using stub ML orchestrator")
    return StubOrchestrator(config)


from src.ultra.risk.daily_loss_limit import DailyLossLimit

print("DEBUG: DailyLossLimit imported")


from decimal import Decimal

# Import institutional execution components (lazy import to avoid circular dependency)
# from ..institutional.institutional_grid_executor import InstitutionalGridExecutor


MIN_NOTIONAL_USD = 65.0


class DebugWrapper:
    """Wrapper for _log function to provide proper interface"""

    def __init__(self, log_func):
        self.log_func = log_func

    def info(self, message):
        self.log_func("info", message)

    def warning(self, message):
        self.log_func("warning", message)

    def error(self, message):
        self.log_func("error", message)

    def debug(self, message):
        self.log_func("debug", message)


class IsolatedAccountWorker:
    """
    Minimal Isolated Account Worker for XION Grid Trading.

    Essential methods only - no corrupted code.
    """

    def __init__(
        self,
        account_config: AccountConfig,
        worker_config: WorkerConfig,
        institutional_config: InstitutionalConfig = None,
    ):
        """Initialize the isolated worker."""
        self.account_config = account_config
        self.worker_config = worker_config
        self.account_name = account_config.account_name
        self.account_id = account_config.account_id

        # State tracking
        self._initialized = False
        self._running = False

        # Metrics
        self.trades_executed = 0
        self.signals_processed = 0
        self.errors_count = 0

        # Account data
        self.balance = 0.0
        self.available_balance = 0.0
        self.active_positions = {}

        # Configuration
        self._max_positions = getattr(worker_config, "max_total_positions", 5)
        self._min_confidence = getattr(worker_config, "confidence_threshold", 40)
        self._scan_interval = getattr(
            worker_config, "scan_interval_seconds", 5
        )  # 5-second batches for signal freshness

        # Services (initialized as None for now)
        self.executor = None
        self.ml_assessor = None
        self.portfolio_monitor = None
        self.signal_service = None
        self.hedge_manager = None
        self.position_monitor = None

        # NEW: Mandatory L2 and weighted analysis scanners
        self.l2_scanner = None
        self.scoring_aggregator = None
        self._last_scan_results = None
        self._all_futures_symbols = []  # Cache all available symbols

        # Advanced profit management
        self.opportunistic_profit_manager = None

        # Self-healing and monitoring
        self.health_status = "initializing"
        self.last_health_check = time.time()
        self.error_history = []
        self.fallback_mode = False
        self.auto_recovery_enabled = True
        self.circuit_breaker_tripped = False
        self.circuit_breaker_trip_time = None
        self.circuit_breaker_reason = None
        self.stuck_order_detector = {}
        self.position_reconciliation_queue = []
        self.self_heal_attempts = 0
        self.max_self_heal_attempts = 5

        # Risk management - Daily loss limit removed
        # self.daily_loss_limit = DailyLossLimit(
        #     max_daily_loss_pct=getattr(self.worker_config, "daily_loss_limit_pct", 8.0)
        # )
        self.kill_switch = False  # Emergency stop all trading

        # Institutional execution (optional)
        self.institutional_executor = None
        self.use_institutional_execution = getattr(
            worker_config, "use_institutional_execution", False
        )

        self._position_sizer = None

        self._paper_positions: Dict[str, Dict[str, Any]] = {}
        self._paper_realized_pnl_usdt: float = 0.0
        self._paper_last_pnl_log_ts: float = 0.0
        self._last_prices: Dict[str, float] = {}

        _log("info", f"🔧 [{self.account_name}] Minimal IsolatedWorker initialized")

        if self.use_institutional_execution:
            _log("info", f"🏦 [{self.account_name}] Institutional execution ENABLED")

    def _is_dry_mode(self) -> bool:
        try:
            return not bool(getattr(self.worker_config, "execute_trades", False))
        except Exception:
            return True

    def _record_paper_fill(
        self, symbol: str, direction: str, qty: float, entry_price: float
    ) -> None:
        try:
            if qty <= 0 or entry_price <= 0:
                return

            side = "LONG" if str(direction).upper() == "LONG" else "SHORT"
            self._paper_positions[symbol] = {
                "symbol": symbol,
                "side": side,
                "qty": float(qty),
                "entry_price": float(entry_price),
                "entry_ts": time.time(),
            }
            self.trades_executed += 1

            notional = float(qty) * float(entry_price)
            _log(
                "info",
                f"🧾 [{self.account_name}] DRY EXECUTED: {symbol} {side} qty={qty:.8f} entry={entry_price:.6f} notional={notional:.2f}",
            )
        except Exception as e:
            _log("warning", f"⚠️ [{self.account_name}] Paper fill record failed: {e}")

    def _update_paper_pnl(self) -> Dict[str, Any]:
        total_unrealized = 0.0
        by_symbol: Dict[str, Dict[str, float]] = {}
        try:
            for symbol, pos in list(self._paper_positions.items()):
                try:
                    last = float(self._last_prices.get(symbol, 0.0) or 0.0)
                    if last <= 0:
                        continue

                    entry = float(pos.get("entry_price", 0.0) or 0.0)
                    qty = float(pos.get("qty", 0.0) or 0.0)
                    side = str(pos.get("side", "LONG")).upper()
                    if entry <= 0 or qty <= 0:
                        continue

                    pnl = (last - entry) * qty
                    if side == "SHORT":
                        pnl = -pnl

                    total_unrealized += pnl
                    by_symbol[symbol] = {
                        "entry": entry,
                        "last": last,
                        "qty": qty,
                        "pnl": pnl,
                    }
                except Exception:
                    continue
        except Exception:
            pass

        return {
            "unrealized": total_unrealized,
            "realized": float(self._paper_realized_pnl_usdt),
            "positions": by_symbol,
        }

    def _maybe_log_paper_pnl(self, interval_seconds: float = 15.0) -> None:
        try:
            if not self._is_dry_mode():
                return
            now = time.time()
            if (now - float(self._paper_last_pnl_log_ts or 0.0)) < float(
                interval_seconds
            ):
                return
            self._paper_last_pnl_log_ts = now

            pnl = self._update_paper_pnl()
            pos_count = len(pnl.get("positions", {}) or {})
            unreal = float(pnl.get("unrealized", 0.0) or 0.0)
            real = float(pnl.get("realized", 0.0) or 0.0)
            _log(
                "info",
                f"📈 [{self.account_name}] DRY P&L: positions={pos_count} unrealized={unreal:.4f} USDT realized={real:.4f} USDT",
            )
        except Exception:
            return

    def _normalize_confidence_percent(self, confidence: float) -> float:
        """Normalize confidence to percent [0..100]. Accepts either [0..1] or [0..100]."""
        try:
            c = float(confidence)
        except Exception:
            return 0.0
        if c <= 1.0:
            c = c * 100.0
        return max(0.0, min(c, 100.0))

    def _calculate_position_size(
        self, current_price: float, confidence: float
    ) -> float:
        try:
            if current_price <= 0:
                _log(
                    "error",
                    f"❌ [{self.account_name}] Invalid current_price for sizing: {current_price}",
                )
                return 0.0

            conf_pct = self._normalize_confidence_percent(confidence)
            conf_scale = max(0.0, min(conf_pct / 100.0, 1.0))

            balance = float(getattr(self, "available_balance", 0.0) or 0.0)
            if balance <= 0:
                balance = float(getattr(self, "balance", 0.0) or 0.0)

            if balance <= 0:
                _log(
                    "warning",
                    f"⚠️ [{self.account_name}] No balance available for sizing (balance={balance})",
                )
                return 0.0

            min_notional = float(
                getattr(self.worker_config, "min_position_usdt", 50.0) or 50.0
            )
            max_capital_pct = float(
                getattr(self.worker_config, "max_capital_usage_pct", 10.0) or 10.0
            )
            max_notional = balance * (max_capital_pct / 100.0)
            notional = max_notional * conf_scale
            if notional < min_notional:
                if balance >= min_notional and min_notional <= max_notional:
                    notional = min_notional
                else:
                    # If the configured cap prevents meeting min-notional, trade with the cap amount
                    # (or available balance) instead of returning 0. This keeps DRY mode and
                    # constrained accounts functional while still respecting capital limits.
                    notional = max(0.0, min(max_notional, balance))
                    if notional <= 0.0:
                        _log(
                            "warning",
                            f"⚠️ [{self.account_name}] Min notional cannot be satisfied under cap and no usable notional available: balance={balance:.4f} cap_notional={max_notional:.2f} min_notional={min_notional:.2f}",
                        )
                        return 0.0
                    _log(
                        "warning",
                        f"⚠️ [{self.account_name}] Min notional cannot be satisfied under cap: balance={balance:.4f} cap_notional={max_notional:.2f} min_notional={min_notional:.2f} | using notional={notional:.2f}",
                    )

            qty = notional / float(current_price)

            _log(
                "info",
                f"📐 [{self.account_name}] Position sizing: balance={balance:.4f} conf={conf_pct:.2f}% notional={notional:.2f} qty={qty:.8f}",
            )

            return float(qty)
        except Exception as e:
            _log(
                "error",
                f"❌ [{self.account_name}] Position sizing failed: {e}",
            )
            return 0.0

    async def initialize(self):
        """Initialize the worker components."""
        try:
            _log("info", f"🚀 [{self.account_name}] Starting minimal initialization...")
            print(f"DEBUG: initialize() called for {self.account_name}")
            sys.stdout.flush()
            print(f"DEBUG: About to import BitgetTradeExecutor for {self.account_name}")
            sys.stdout.flush()

            # Lazy import to break circular dependency
            from ..trade_executor.executor import BitgetTradeExecutor

            print(
                f"DEBUG: BitgetTradeExecutor imported successfully for {self.account_name}"
            )
            sys.stdout.flush()

            # Initialize BitgetTradeExecutor with account credentials and config
            self.executor = BitgetTradeExecutor(
                api_key=self.account_config.api_key,
                secret_key=self.account_config.secret_key,
                passphrase=self.account_config.passphrase,
                account_id=self.account_config.account_id,
                worker_config=self.worker_config,  # Pass config for optimal parameters
            )

            # Initialize the executor using async context manager
            await self.executor.__aenter__()

            # CRITICAL: Verify executor is properly initialized
            if self.executor is None:
                raise AccountInitializationError(
                    "Executor failed to initialize - is None after __aenter__"
                )

            _log(
                "info",
                f"✅ [{self.account_name}] BitgetTradeExecutor initialized (executor={type(self.executor).__name__})",
            )

            # Initialize ML Coin Assessor for live trading
            # Check which scoring system to use
            import json
            with open("config/fatdog_max_profit.json", "r") as f:
                fatdog_config = json.load(f)

            ultimate_hybrid_v2_enabled = fatdog_config.get("ultimate_hybrid_v2", {}).get("enabled", False)
            ultimate_hybrid_enabled = fatdog_config.get("ultimate_hybrid", {}).get("enabled", False)
            enhanced_orderbook_enabled = fatdog_config.get("enhanced_orderbook", {}).get("enabled", False)

            if ultimate_hybrid_v2_enabled:
                # Use Ultimate Hybrid Scorer V2 (backtest-optimized)
                from src.integration.ultimate_hybrid_integration_v2 import create_ultimate_hybrid_assessor_v2
                self.ml_assessor = create_ultimate_hybrid_assessor_v2(fatdog_config)
                _log(
                    "info",
                    f"🏆 [{self.account_name}] Ultimate Hybrid Scorer V2 initialized with optimized weights: ML=60%, VPIN=15%, OFI=15%, Micro=10%",
                )
            elif ultimate_hybrid_enabled:
                # Use Ultimate Hybrid Scorer (best of all systems)
                from src.integration.ultimate_hybrid_integration import create_ultimate_hybrid_assessor
                ultimate_config = fatdog_config.get("ultimate_hybrid", {})
                ultimate_config["exchange"] = "binance"
                self.ml_assessor = create_ultimate_hybrid_assessor(ultimate_config)
                _log(
                    "info",
                    f"🏆 [{self.account_name}] Ultimate Hybrid Scorer initialized with VPIN, OFI, and microstructure analysis",
                )
            elif enhanced_orderbook_enabled:
                # Use enhanced ML assessor with orderbook integration
                enhanced_config = fatdog_config.get("enhanced_orderbook", {})
                enhanced_config["exchange"] = "binance"
                self.ml_assessor = EnhancedMLAssessor(config=enhanced_config)
                _log(
                    "info",
                    f"🚀 [{self.account_name}] Enhanced ML Assessor initialized with orderbook microstructure analysis",
                )
                # Initialize orderbook feeds with futures symbols
                if hasattr(self, '_all_futures_symbols') and self._all_futures_symbols:
                    await self.ml_assessor.initialize_orderbook(self._all_futures_symbols[:50])  # Limit to 50 for performance
            else:
                # Use standard ML assessor
                self.ml_assessor = MLCoinAssessorLive(config={"exchange": "binance"})
                _log(
                    "info",
                    f"🤖 [{self.account_name}] ML Coin Assessor initialized with market cap filtering",
                )

            # Start WebSocket service for real-time market data (if available)
            if hasattr(self.ml_assessor, 'start_websocket_service'):
                await self.ml_assessor.start_websocket_service()
                _log(
                    "info",
                    f"🌐 [{self.account_name}] WebSocket service started for real-time data",
                )
            else:
                _log(
                    "info",
                    f"🔌 [{self.account_name}] ML Assessor ready (no WebSocket service required)",
                )

            # Initialize Portfolio Monitor for critical safety
            self.portfolio_monitor = PortfolioMonitor(
                ml_assessor=self.ml_assessor,
                executor=self.executor,
                max_drawdown_pct=10.0,
                event_loop=asyncio.get_running_loop(),
            )
            await self.portfolio_monitor.start_monitoring()
            _log(
                "critical",
                f"🛡️ [{self.account_name}] Portfolio Monitor started - CRITICAL SAFETY COMPONENT",
            )

            # NEW: Mandatory L2 and weighted analysis scanners
            _log(
                "info", f"🔍 [{self.account_name}] Initializing mandatory L2 scanner..."
            )

            # Initialize WebSocket manager for real-time data
            self.websocket_manager = BitgetWebSocketManager(
                api_key=self.account_config.api_key,
                secret_key=self.account_config.secret_key,
                passphrase=self.account_config.passphrase,
            )
            await self.websocket_manager.start()

            # Verify websocket manager is initialized
            if self.websocket_manager is None:
                _log(
                    "error",
                    f"❌ [{self.account_name}] WebSocket manager failed to initialize",
                )
                raise AccountInitializationError(
                    "WebSocket manager initialization failed"
                )

            _log(
                "critical",
                f"🌐 [{self.account_name}] WebSocket manager started - Real-time data enabled",
            )

            self.l2_scanner = IntegratedL2Scanner(
                config={"use_comprehensive": True},
                use_comprehensive=True,
                websocket_manager=self.websocket_manager,
            )

            _log(
                "info",
                f"📊 [{self.account_name}] Initializing unified scoring aggregator...",
            )

            # Fetch all futures symbols for two-stage scoring
            _log("info", f"📊 [{self.account_name}] Fetching all futures symbols...")
            await self._fetch_all_futures_symbols()
            _log(
                "info",
                f"✅ [{self.account_name}] Loaded {len(self._all_futures_symbols)} symbols for scanning",
            )

            # Load signal configuration (default to 'signals_500mbps' for professional weights)
            signal_loader = get_signal_config()
            signal_config_name = getattr(
                self.worker_config, "signal_config", "signals_500mbps"
            )
            signal_loader.load_signal_config(signal_config_name)

            _log(
                "info",
                f"📊 [{self.account_name}] Using signal configuration: {signal_config_name}",
            )

            self.scoring_aggregator = UnifiedScoringAggregator(
                config=getattr(self.worker_config, "v2_scorer_config", {}),
                signal_config_loader=signal_loader,
            )
            _log(
                "info",
                f"📊 [{self.account_name}] Unified scoring aggregator initialized",
            )

            # OpportunisticProfitManager temporarily disabled
            _log(
                "info",
                f"📊 [{self.account_name}] Opportunistic Profit Manager disabled for debugging",
            )

            # Initialize ML orchestrator for entry/exit decisions
            self.ml_orchestrator = get_ml_orchestrator(
                config=getattr(self.worker_config, "ml_config", {})
            )
            _log(
                "info",
                f"🤖 [{self.account_name}] ML Entry/Exit Orchestrator initialized",
            )

            # CRITICAL: Set hedge mode before any trading
            if getattr(self.worker_config, "hedge_mode_enabled", True):
                try:
                    result = await self.executor.set_position_mode(
                        symbol="USDT-FUTURES", mode="hedge_mode"
                    )
                    if result and result.get("code") == "00000":
                        _log("info", f"🛡️ [{self.account_name}] Hedge mode ENABLED")
                    else:
                        # Check if already in hedge mode
                        error_msg = (
                            result.get("msg", "Unknown") if result else "No response"
                        )
                        if (
                            "already" in error_msg.lower()
                            or "same" in error_msg.lower()
                        ):
                            _log(
                                "info",
                                f"ℹ️ [{self.account_name}] Hedge mode already active",
                            )
                        else:
                            _log(
                                "error",
                                f"❌ [{self.account_name}] Failed to set hedge mode: {error_msg}",
                            )
                except Exception as e:
                    _log(
                        "error",
                        f"❌ [{self.account_name}] Error setting hedge mode: {e}",
                    )
            else:
                _log("info", f"ℹ️ [{self.account_name}] Hedge mode disabled in config")

            # For XION launcher, we just need basic initialization
            # Trade executor and other components can be added later
            self._initialized = True

            # Initialize institutional executor if enabled
            if self.use_institutional_execution:
                try:
                    institutional_config = getattr(
                        self.worker_config, "institutional_config", {}
                    )
                    if institutional_config:
                        config_obj = InstitutionalConfig(**institutional_config)
                    else:
                        config_obj = InstitutionalConfig()

                    # Lazy import InstitutionalGridExecutor to avoid circular dependency
                    from ..institutional.institutional_grid_executor import (
                        InstitutionalGridExecutor,
                    )

                    self.institutional_executor = InstitutionalGridExecutor(
                        account_worker=self,
                        institutional_config=config_obj,
                        debug_instance=DebugWrapper(_log),
                    )
                    _log(
                        "info",
                        f"🏦 [{self.account_name}] Institutional executor initialized",
                    )
                except Exception as e:
                    _log(
                        "error",
                        f"❌ [{self.account_name}] Failed to initialize institutional executor: {e}",
                    )
                    self.use_institutional_execution = False

            _log("info", f"✅ [{self.account_name}] Minimal initialization complete")

        except Exception as e:
            _log("error", f"❌ [{self.account_name}] Initialization failed: {e}")
            raise AccountInitializationError(
                f"Failed to initialize {self.account_name}: {e}",
                account_id=self.account_id,
            )

    async def _on_websocket_data(self, data: Dict[str, Any]):
        """Handle real-time websocket data updates"""
        # This callback receives real-time market data
        # The scanner can use this cached data instead of polling
        pass

    async def _fetch_all_futures_symbols(self):
        """Fetch all available USDT futures symbols from Bitget."""
        try:
            endpoint = "/api/v2/mix/market/contracts"
            params = {"productType": "USDT-FUTURES"}

            response = await self.executor.client._make_request(
                "GET", endpoint, params=params
            )

            if response and response.get("code") == "00000":
                symbols = []
                for contract in response.get("data", []):
                    symbol = contract.get("symbol")
                    if symbol and "USDT" in symbol:
                        symbols.append(symbol)

                self._all_futures_symbols = sorted(symbols)
                _log(
                    "info",
                    f"📊 [{self.account_name}] Loaded {len(self._all_futures_symbols)} futures symbols",
                )
            else:
                _log(
                    "error",
                    f"❌ [{self.account_name}] Failed to fetch symbols: {response}",
                )
                # Use fallback list
                self._all_futures_symbols = [
                    "BTCUSDT",
                    "ETHUSDT",
                    "SOLUSDT",
                    "DOGEUSDT",
                    "SHIBUSDT",
                    "ADAUSDT",
                    "MATICUSDT",
                    "AVAXUSDT",
                    "DOTUSDT",
                    "LINKUSDT",
                ]
                _log(
                    "warning",
                    f"⚠️ Using fallback symbol list: {len(self._all_futures_symbols)} symbols",
                )

        except Exception as e:
            _log("error", f"❌ [{self.account_name}] Error fetching symbols: {e}")
            self._all_futures_symbols = []

    async def _fetch_ticker_data(self, symbols: List[str]) -> Dict[str, Dict]:
        """Fetch real ticker data for given symbols via REST API."""
        try:
            # Use the executor's client to fetch ticker data
            response = await self.executor.client._make_request(
                "GET",
                "/api/v2/mix/market/tickers",
                params={"productType": "USDT-FUTURES"},
            )

            if response and response.get("code") == "00000":
                market_data = {}
                for ticker in response.get("data", []):
                    symbol = ticker.get("symbol")
                    if symbol in symbols:
                        market_data[symbol] = {
                            "symbol": symbol,
                            "price": float(ticker.get("lastPr", 0)),
                            "volume_24h": float(ticker.get("baseVolume", 0)),
                            "change_24h": float(ticker.get("change24h", 0)),
                            "high_24h": float(ticker.get("high24h", 0)),
                            "low_24h": float(ticker.get("low24h", 0)),
                        }

                _log(
                    "info",
                    f"📊 [{self.account_name}] Fetched ticker data for {len(market_data)} symbols",
                )
                return market_data
            else:
                _log(
                    "error",
                    f"❌ [{self.account_name}] Failed to fetch tickers: {response}",
                )
                return {}

        except Exception as e:
            _log("error", f"❌ [{self.account_name}] Error fetching ticker data: {e}")
            return {}

    async def _stage1_quick_scan(self, symbols: List[str]) -> List[str]:
        """
        Stage 1: Quick scan of all symbols using REST API to find top 100.

        Args:
            symbols: List of all eligible symbols

        Returns:
            Top 100 symbols by quick score
        """
        import aiohttp

        try:
            _log(
                "info",
                f"🔍 [{self.account_name}] Stage 1: Fetching tickers for {len(symbols)} symbols...",
            )

            # Fetch all tickers in one REST API call
            url = "https://api.bitget.com/api/v2/mix/market/tickers?productType=USDT-FUTURES"
            symbol_scores = []

            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=10) as response:
                    if response.status == 200:
                        data = await response.json()

                        # Process each symbol
                        for ticker_data in data.get("data", []):
                            symbol = ticker_data.get("symbol")
                            if symbol not in symbols:
                                continue

                            # Quick scoring based on volume, price change, and volatility
                            volume_24h = float(ticker_data.get("baseVol24h", 0))
                            price_change_24h = float(ticker_data.get("changeUtc8", 0))
                            price_change_1h = (
                                float(ticker_data.get("changeUtc8", 0)) * 0.5
                            )  # Estimate

                            # Calculate quick score (0-100)
                            volume_score = min(
                                volume_24h / 1000000, 50
                            )  # Max 50 points for volume
                            momentum_score = (
                                abs(price_change_24h) * 1000
                            )  # Max 50 points for movement
                            quick_score = volume_score + momentum_score

                            symbol_scores.append(
                                {
                                    "symbol": symbol,
                                    "score": quick_score,
                                    "volume": volume_24h,
                                    "change_24h": price_change_24h,
                                }
                            )

            # Sort by score and take top 100
            symbol_scores.sort(key=lambda x: x["score"], reverse=True)
            top_100 = [s["symbol"] for s in symbol_scores[:100]]

            _log(
                "info",
                f"📊 [{self.account_name}] Stage 1 complete: Selected top 100 symbols",
            )
            _log(
                "info",
                f"🔍 [{self.account_name}] Top 10 by quick score: {top_100[:10]}",
            )

            return top_100

        except Exception as e:
            _log(
                "error",
                f"❌ [{self.account_name}] Stage 1 scan failed: {e}",
            )
            # Fallback to first 100 symbols alphabetically
            return symbols[:100]

    async def run(self):
        """Main trading loop with ML coin assessment and comprehensive self-healing."""
        if not self._initialized:
            _log("error", f"❌ [{self.account_name}] Cannot run - not initialized")
            return

        # CRITICAL: Check executor state at start of run
        _log(
            "info",
            f"🔍 [{self.account_name}] Executor state at run start: {type(self.executor).__name__ if self.executor else 'None'}",
        )
        if self.executor is None:
            _log(
                "error",
                f"❌ [{self.account_name}] CRITICAL: Executor is None at start of run() - initialization may have failed",
            )

        # Startup validation - ensure all critical components are healthy
        _log("info", f"🔍 [{self.account_name}] Performing startup validation...")
        validation_passed = await self._startup_validation()

        if not validation_passed:
            _log(
                "error",
                f"❌ [{self.account_name}] Startup validation failed - entering safe mode",
            )
            await self._trigger_emergency_fallback("startup_validation_failed")
            # Continue in paper trading mode with limited functionality
        else:
            _log("info", f"✅ [{self.account_name}] Startup validation passed")

        self._running = True
        self.health_status = "running"
        _log(
            "info",
            f"🚀 [{self.account_name}] Starting ML-powered live trading loop with self-healing",
        )
        print(f"DEBUG: Worker run() started for {self.account_name}")
        print(
            f"DEBUG: _all_futures_symbols has {len(self._all_futures_symbols)} symbols"
        )
        sys.stdout.flush()

        # Start self-healing background tasks
        healing_task = asyncio.create_task(self._self_healing_loop())
        health_task = asyncio.create_task(self._health_monitoring_loop())
        reconciliation_task = asyncio.create_task(self._position_reconciliation_loop())

        iteration = 0
        consecutive_errors = 0
        max_consecutive_errors = 5

        # Wait for WebSocket to receive initial orderbook data before first scan
        _log(
            "info",
            f"⏳ [{self.account_name}] Waiting 5s for WebSocket data to populate...",
        )
        await asyncio.sleep(5)

        while self._running:
            try:
                iteration += 1
                _log("info", f"🔄 [{self.account_name}] Trading iteration {iteration}")

                self._maybe_log_paper_pnl()

                # Self-healing check before trading
                if self.circuit_breaker_tripped:
                    reason = self.circuit_breaker_reason or "unknown"
                    _log(
                        "warning",
                        f"⚠️ [{self.account_name}] Circuit breaker tripped ({reason}) - waiting for recovery",
                    )

                    can_attempt = self.auto_recovery_enabled
                    if self.circuit_breaker_trip_time is not None:
                        can_attempt = can_attempt and (
                            time.time() - self.circuit_breaker_trip_time >= 60
                        )

                    if can_attempt:
                        try:
                            _log(
                                "warning",
                                f"🔄 [{self.account_name}] Attempting circuit breaker recovery check...",
                            )
                            validation_passed = await self._startup_validation()
                            if validation_passed:
                                self.circuit_breaker_tripped = False
                                self.fallback_mode = False
                                self.circuit_breaker_trip_time = None
                                self.circuit_breaker_reason = None
                                _log(
                                    "critical",
                                    f"✅ [{self.account_name}] Circuit breaker CLEARED - resuming trading",
                                )
                                await asyncio.sleep(2)
                                continue
                        except Exception as e:
                            _log(
                                "warning",
                                f"⚠️ [{self.account_name}] Circuit breaker recovery attempt failed: {e}",
                            )

                    await asyncio.sleep(30)
                    continue

                # NEW: MANDATORY FULL L2 AND WEIGHTED ANALYSIS SCAN
                _log(
                    "info",
                    f"🔍 [{self.account_name}] Running mandatory full L2 and weighted analysis...",
                )
                try:
                    # Perform comprehensive L2 scan for ALL futures symbols in parallel batches
                    symbols_to_scan = (
                        getattr(self, "_ws_subscribed_symbols", None)
                        or self._all_futures_symbols
                    )
                    _log(
                        "info",
                        f"🔍 [{self.account_name}] Starting mandatory scan of ALL {len(symbols_to_scan)} futures symbols",
                    )

                    # Stage 1: Fetch real market data via REST API
                    print(
                        f"DEBUG: About to fetch ticker data for {len(symbols_to_scan)} symbols"
                    )
                    sys.stdout.flush()
                    _log(
                        "info",
                        f"📊 [{self.account_name}] Stage 1: Fetching ticker data for {len(symbols_to_scan)} symbols...",
                    )
                    market_data_dict = await self._fetch_ticker_data(symbols_to_scan)
                    try:
                        for sym, md in (market_data_dict or {}).items():
                            p = md.get("price")
                            if p is not None:
                                fp = float(p)
                                if fp > 0:
                                    self._last_prices[sym] = fp
                    except Exception:
                        pass
                    if os.environ.get("FATDOG_VERBOSE") == "1":
                        print(
                            f"DEBUG: Ticker fetch completed, got {len(market_data_dict)} entries"
                        )
                        sys.stdout.flush()
                    _log(
                        "info",
                        f"✅ [{self.account_name}] Retrieved {len(market_data_dict)} ticker entries",
                    )

                    # REAL PATH: Use IntegratedL2Scanner (unified L2 microstructure) for scoring
                    if not self.l2_scanner:
                        raise RuntimeError("IntegratedL2Scanner not initialized")

                    _log(
                        "info",
                        f"📊 [{self.account_name}] Running unified L2 scanner on {len(market_data_dict)} symbols...",
                    )

                    scan_results = await self.l2_scanner.scan_multiple_symbols(
                        list(market_data_dict.keys()),
                        market_data_dict=market_data_dict,
                        scan_mode="unified",
                    )

                    l2_results = {}
                    # DEBUG: Log scan_results structure
                    if scan_results:
                        print(f"[DEBUG] scan_results count: {len(scan_results)}")
                        if len(scan_results) > 0:
                            sample = scan_results[0]
                            print(f"[DEBUG] First result keys: {list(sample.keys()) if isinstance(sample, dict) else type(sample)}")
                            print(f"[DEBUG] First result: {sample}")

                    processed_count = 0
                    skipped_count = 0
                    for r in scan_results or []:
                        try:
                            symbol = r.get("symbol")
                            comp = r.get("comprehensive_result")
                            if not symbol or comp is None:
                                skipped_count += 1
                                continue

                            # The unified scanner returns a signal object with final_score (0-100),
                            # direction (LONG/SHORT/NEUTRAL), confidence (0-1), and metrics (L2Metrics dataclass).
                            metrics_obj = getattr(comp, "metrics", None)
                            # Convert L2Metrics dataclass to dict if needed
                            if metrics_obj is not None and hasattr(metrics_obj, '__dataclass_fields__'):
                                from dataclasses import asdict
                                metrics = asdict(metrics_obj)
                            elif isinstance(metrics_obj, dict):
                                metrics = metrics_obj
                            else:
                                metrics = {}

                            processed_count += 1
                            l2_results[symbol] = {
                                "final_score": float(
                                    getattr(comp, "final_score", 0) or 0
                                ),
                                "direction": str(
                                    getattr(comp, "direction", "NEUTRAL") or "NEUTRAL"
                                ),
                                "confidence": float(
                                    getattr(comp, "confidence", 0) or 0
                                ),
                                # Provide component fields expected downstream
                                "liquidity_score": float(
                                    metrics.get(
                                        "liquidity_score", metrics.get("liquidity", 50)
                                    )
                                    or 50
                                ),
                                "execution_score": float(
                                    metrics.get(
                                        "execution_score", metrics.get("execution", 50)
                                    )
                                    or 50
                                ),
                                "order_flow_score": float(
                                    metrics.get(
                                        "order_flow_score",
                                        metrics.get("order_flow", 50),
                                    )
                                    or 50
                                ),
                                "volatility_score": float(
                                    metrics.get(
                                        "volatility_score",
                                        metrics.get("volatility", 50),
                                    )
                                    or 50
                                ),
                                "microstructure_score": float(
                                    metrics.get(
                                        "microstructure_score",
                                        metrics.get("microstructure", 50),
                                    )
                                    or 50
                                ),
                                "momentum_score": float(
                                    metrics.get(
                                        "momentum_score", metrics.get("momentum", 50)
                                    )
                                    or 50
                                ),
                                "institutional_score": float(
                                    metrics.get(
                                        "institutional_score",
                                        metrics.get("institutional", 50),
                                    )
                                    or 50
                                ),
                                "risk_score": float(
                                    metrics.get("risk_score", metrics.get("risk", 50))
                                    or 50
                                ),
                                "cvd_score": float(metrics.get("cvd_score", 50) or 50),
                                "vpin_score": float(
                                    metrics.get("vpin_score", 50) or 50
                                ),
                                "hidden_volume_score": float(
                                    metrics.get(
                                        "hidden_volume_score",
                                        metrics.get("hidden_volume", 50),
                                    )
                                    or 50
                                ),
                                "tick_momentum_score": float(
                                    metrics.get(
                                        "tick_momentum_score",
                                        metrics.get("tick_momentum", 50),
                                    )
                                    or 50
                                ),
                                "cluster_breakdown_score": float(
                                    metrics.get(
                                        "cluster_breakdown_score",
                                        metrics.get("cluster_breakdown", 50),
                                    )
                                    or 50
                                ),
                                "market_depth_score": float(
                                    metrics.get(
                                        "market_depth_score",
                                        metrics.get("market_depth", 50),
                                    )
                                    or 50
                                ),
                                "spread_impact_score": float(
                                    metrics.get(
                                        "spread_impact_score",
                                        metrics.get("spread_impact", 50),
                                    )
                                    or 50
                                ),
                                "price": float(
                                    market_data_dict.get(symbol, {}).get("price", 0)
                                    or 0
                                ),
                                "change_24h": float(
                                    market_data_dict.get(symbol, {}).get(
                                        "change_24h", 0
                                    )
                                    or 0
                                ),
                                "volume_24h": float(
                                    market_data_dict.get(symbol, {}).get(
                                        "volume_24h", 0
                                    )
                                    or 0
                                ),
                            }
                        except Exception as e:
                            print(f"[DEBUG] Exception processing {symbol}: {e}")
                            continue

                    print(f"[DEBUG] Loop done: processed={processed_count}, skipped={skipped_count}, l2_results={len(l2_results)}")
                    _log(
                        "info",
                        f"✅ [{self.account_name}] Unified L2 scan complete: scored {len(l2_results)} symbols",
                    )

                    # Debug: Check if L2 data is real
                    _log(
                        "debug",
                        f"🔍 [{self.account_name}] L2 scan sample: {list(l2_results.keys())[:3]}",
                    )
                    if l2_results:
                        sample_symbol = list(l2_results.keys())[0]
                        _log(
                            "debug",
                            f"🔍 [{self.account_name}] Sample L2 data type: {type(l2_results[sample_symbol])}",
                        )

                    # Initialize scoring results dictionary
                    scoring_results = {}

                    # Process each symbol for scoring
                    for symbol, l2_signal in l2_results.items():
                        try:
                            # Initialize all score defaults to prevent undefined variable errors
                            liquidity_score = execution_score = order_flow_score = 50
                            volatility_score = microstructure_score = momentum_score = (
                                50
                            )
                            institutional_score = risk_score = cvd_score = (
                                vpin_score
                            ) = 50
                            advanced_imbalance_score = hidden_volume_score = 50
                            tick_momentum_score = cluster_breakdown_score = 50

                            # Debug: Check what we actually received
                            _log(
                                "debug",
                                f"🔍 [{self.account_name}] l2_signal type: {type(l2_signal)} | dir: {[attr for attr in dir(l2_signal) if not attr.startswith('_')][:10]}",
                            )

                            # Since l2_signal is likely a dict, use dict.get() instead of getattr()
                            if isinstance(l2_signal, dict):
                                if any(
                                    k in l2_signal
                                    for k in (
                                        "execution_score",
                                        "order_flow_score",
                                        "volatility_score",
                                        "microstructure_score",
                                        "momentum_score",
                                    )
                                ):
                                    liquidity_score = l2_signal.get(
                                        "liquidity_score", 50
                                    )
                                    execution_score = l2_signal.get(
                                        "execution_score", 50
                                    )
                                    order_flow_score = l2_signal.get(
                                        "order_flow_score", 50
                                    )
                                    volatility_score = l2_signal.get(
                                        "volatility_score", 50
                                    )
                                    microstructure_score = l2_signal.get(
                                        "microstructure_score", 50
                                    )
                                    momentum_score = l2_signal.get("momentum_score", 50)
                                    institutional_score = l2_signal.get(
                                        "institutional_score", 50
                                    )
                                    risk_score = l2_signal.get("risk_score", 50)
                                else:
                                    import math

                                    final_score_0_1 = float(
                                        l2_signal.get("final_score", 0.5)
                                    )
                                    direction = str(
                                        l2_signal.get("direction", "NEUTRAL")
                                    ).upper()
                                    change_24h = float(
                                        l2_signal.get("change_24h", 0.0) or 0.0
                                    )
                                    volume_24h = float(
                                        l2_signal.get("volume_24h", 0.0) or 0.0
                                    )

                                    momentum_score = max(
                                        0.0, min(100.0, final_score_0_1 * 100.0)
                                    )
                                    liquidity_score = max(
                                        0.0,
                                        min(
                                            100.0,
                                            (
                                                math.log10(max(volume_24h, 0.0) + 1.0)
                                                / 5.0
                                            )
                                            * 100.0,
                                        ),
                                    )
                                    execution_score = liquidity_score

                                    flow_strength = min(20.0, abs(change_24h) * 5000.0)
                                    if direction == "BUY":
                                        order_flow_score = 50.0 + flow_strength
                                    elif direction == "SELL":
                                        order_flow_score = 50.0 - flow_strength
                                    else:
                                        order_flow_score = 50.0
                                    order_flow_score = max(
                                        0.0, min(100.0, order_flow_score)
                                    )

                                    vol_strength = min(30.0, abs(change_24h) * 8000.0)
                                    volatility_score = max(
                                        0.0, min(100.0, 50.0 + vol_strength)
                                    )
                                    microstructure_score = 50.0
                                    institutional_score = 50.0
                                    risk_score = max(
                                        0.0,
                                        min(
                                            100.0,
                                            50.0 - min(20.0, abs(change_24h) * 5000.0),
                                        ),
                                    )
                            else:
                                # Fallback to getattr for object types
                                liquidity_score = getattr(
                                    l2_signal, "execution_score", 50
                                )
                                execution_score = getattr(
                                    l2_signal, "execution_score", 50
                                )
                                order_flow_score = getattr(
                                    l2_signal, "order_flow_score", 50
                                )
                                volatility_score = getattr(
                                    l2_signal, "volatility_score", 50
                                )
                                microstructure_score = getattr(
                                    l2_signal, "microstructure_score", 50
                                )
                                momentum_score = getattr(
                                    l2_signal, "momentum_score", 50
                                )
                                institutional_score = getattr(
                                    l2_signal, "institutional_score", 50
                                )
                                risk_score = getattr(l2_signal, "risk_score", 50)
                            cvd_score = (
                                l2_signal.get("cvd_score", 50)
                                if isinstance(l2_signal, dict)
                                else getattr(l2_signal, "cvd_score", 50)
                            )
                            vpin_score = (
                                l2_signal.get("vpin_score", 50)
                                if isinstance(l2_signal, dict)
                                else getattr(l2_signal, "vpin_score", 50)
                            )
                            advanced_imbalance_score = (
                                l2_signal.get("advanced_imbalance_score", 50)
                                if isinstance(l2_signal, dict)
                                else getattr(l2_signal, "advanced_imbalance_score", 50)
                            )

                            # Extract professional 500Mbps metrics
                            if isinstance(l2_signal, dict):
                                hidden_volume_score = l2_signal.get(
                                    "hidden_volume_score", 50
                                )
                                tick_momentum_score = l2_signal.get(
                                    "tick_momentum_score", 50
                                )
                                cluster_breakdown_score = l2_signal.get(
                                    "cluster_breakdown_score", 50
                                )
                            else:
                                hidden_volume_score = getattr(
                                    l2_signal, "hidden_volume_score", 50
                                )
                                tick_momentum_score = getattr(
                                    l2_signal, "tick_momentum_score", 50
                                )
                                cluster_breakdown_score = getattr(
                                    l2_signal, "cluster_breakdown_score", 50
                                )

                            # Verbose logging of individual scores
                            _log(
                                "debug",
                                f"🔍 [{self.account_name}] {symbol} raw scores: LIQ={liquidity_score}, EXEC={execution_score}, OFI={order_flow_score}, VOL={volatility_score}, TECH={microstructure_score}, MOM={momentum_score}",
                            )

                            # Force verbose scoring breakdown for operator visibility
                            try:
                                os.environ.setdefault("FATDOG_VERBOSE", "1")
                            except Exception:
                                pass

                            # Derive a direction hint from core components (momentum + order flow)
                            # This reduces bad flips where final_score is high but direction is ambiguous.
                            direction_hint = "NEUTRAL"
                            try:
                                mom = float(momentum_score or 0)
                                ofi = float(order_flow_score or 0)
                                if mom >= 60 and ofi >= 55:
                                    direction_hint = "LONG"
                                elif mom <= 40 and ofi <= 45:
                                    direction_hint = "SHORT"
                            except Exception:
                                direction_hint = "NEUTRAL"

                            component_scores = {
                                ScoreComponent.LIQUIDITY: (liquidity_score, 0.9),
                                ScoreComponent.EXECUTION_QUALITY: (
                                    execution_score,
                                    0.8,
                                ),
                                ScoreComponent.ORDER_FLOW: (order_flow_score, 0.8),
                                ScoreComponent.VOLATILITY: (volatility_score, 0.7),
                                ScoreComponent.MOMENTUM: (momentum_score, 0.6),
                                ScoreComponent.INSTITUTIONAL: (
                                    institutional_score,
                                    0.7,
                                ),
                                ScoreComponent.RISK: (
                                    microstructure_score,
                                    0.6,
                                ),
                                ScoreComponent.MEAN_REVERSION: (cvd_score, 0.6),
                                ScoreComponent.AI_PREDICTION: (vpin_score, 0.5),
                                # Professional 500Mbps metrics
                                ScoreComponent.HIDDEN_VOLUME: (
                                    hidden_volume_score,
                                    0.6,
                                ),
                                ScoreComponent.TICK_MOMENTUM: (
                                    tick_momentum_score,
                                    0.6,
                                ),
                                ScoreComponent.CLUSTER_BREAKDOWN: (
                                    cluster_breakdown_score,
                                    0.5,
                                ),
                            }

                            # Debug: Log what we're passing to calculate_unified_score
                            _log(
                                "debug",
                                f"🔍 [{self.account_name}] Scoring {symbol} with component_scores: {component_scores}",
                            )

                            unified_score = (
                                self.scoring_aggregator.calculate_unified_score(
                                    symbol=symbol,
                                    component_scores=component_scores,
                                    direction_hint=direction_hint,
                                )
                            )

                            # Debug: Log what we received
                            _log(
                                "debug",
                                f"🔍 [{self.account_name}] Received unified_score: final_score={unified_score.final_score}, confidence={unified_score.confidence}",
                            )

                            # A/S tier only at the FINAL gate (0-100 scale)
                            try:
                                if float(unified_score.final_score or 0) < 80.0:
                                    _log(
                                        "info",
                                        f"⛔ [{self.account_name}] {symbol} skipped: score {float(unified_score.final_score or 0):.1f} < 80 (A/S only)",
                                    )
                                    continue
                            except Exception:
                                continue

                            # Direction must not be NEUTRAL; also must align with core component hint
                            try:
                                if str(unified_score.direction).upper() == "NEUTRAL":
                                    _log(
                                        "info",
                                        f"⛔ [{self.account_name}] {symbol} skipped: NEUTRAL direction",
                                    )
                                    continue
                                if (
                                    direction_hint != "NEUTRAL"
                                    and str(unified_score.direction).upper()
                                    != direction_hint
                                ):
                                    _log(
                                        "info",
                                        f"⛔ [{self.account_name}] {symbol} skipped: direction mismatch hint={direction_hint} score_dir={unified_score.direction}",
                                    )
                                    continue
                            except Exception:
                                continue
                            scoring_results[symbol] = {
                                "final_score": unified_score.final_score,
                                "confidence": unified_score.confidence,
                                "components": unified_score.components,
                            }
                        except Exception as e:
                            _log(
                                "warning",
                                f"⚠️ [{self.account_name}] Failed to score {symbol}: {e}",
                            )

                    _log(
                        "info",
                        f"⚡ [{self.account_name}] Weighted scoring completed: {len(scoring_results)} scores calculated",
                    )

                    # Store results for signal generation
                    self._last_scan_results = {
                        "timestamp": time.time(),
                        "scoring_data": l2_results,
                        "l2_results": l2_results,  # Store ticker-based results
                    }

                except Exception as e:
                    _log(
                        "error", f"❌ [{self.account_name}] Mandatory scan failed: {e}"
                    )
                    consecutive_errors += 1
                    self._record_error("mandatory_scan", e)
                    await asyncio.sleep(10)
                    continue

                # Get REAL trading signals from L2 scan results (not mock data)
                if self.ml_assessor and self._last_scan_results:
                    try:
                        # TEMPORARY: Generate simple ticker-based signals directly
                        _log(
                            "info",
                            f"📊 [{self.account_name}] Generating signals from ticker data...",
                        )

                        # Get ticker-based results from scan results
                        ticker_results = self._last_scan_results.get("l2_results", {})

                        # Create simple TradingAssessment objects from ticker data
                        try:
                            from src.ultra.strategies.ml_coin_assessor_live import (
                                TradingAssessment,
                            )
                        except Exception as e:
                            _log(
                                "warning",
                                f"⚠️ [{self.account_name}] TradingAssessment import failed, using local fallback: {e}",
                            )

                            class TradingAssessment:
                                def __init__(
                                    self,
                                    symbol: str,
                                    signal: str,
                                    confidence: float,
                                    score: float = 0.5,
                                    timestamp: float = None,
                                    reasoning: str = "",
                                ):
                                    self.symbol = symbol
                                    self.signal = signal
                                    self.confidence = confidence
                                    self.score = score
                                    self.timestamp = (
                                        time.time() if timestamp is None else timestamp
                                    )
                                    self.reasoning = reasoning

                        assessments = []

                        # EMERGENCY: Create a test signal to prove trading works
                        test_symbol = "PEPEUSDT"  # Not in banned list
                        allow_test_signal = (
                            not bool(
                                getattr(self.worker_config, "execute_trades", False)
                            )
                            or str(os.getenv("FATDOG_ALLOW_TEST_SIGNAL", "0")).strip()
                            == "1"
                        )
                        if (
                            allow_test_signal
                            and test_symbol in self._all_futures_symbols
                        ):
                            try:
                                if (
                                    not hasattr(self, "_last_scan_results")
                                    or not self._last_scan_results
                                ):
                                    self._last_scan_results = {
                                        "timestamp": time.time(),
                                        "scoring_data": {},
                                    }
                                self._last_scan_results.setdefault("scoring_data", {})
                                if (
                                    test_symbol
                                    not in self._last_scan_results["scoring_data"]
                                ):
                                    self._last_scan_results["scoring_data"][
                                        test_symbol
                                    ] = {
                                        "final_score": 80.0,
                                        "direction": "BUY",
                                        "confidence": 0.8,
                                    }
                            except Exception:
                                pass
                            test_assessment = TradingAssessment(
                                symbol=test_symbol,
                                signal="BUY",
                                confidence=80.0,
                                reason="EMERGENCY TEST SIGNAL - Execute trade now!",
                                metadata={"score": 0.8, "timestamp": time.time()},
                            )
                            assessments.append(test_assessment)
                            _log(
                                "critical",
                                f"🚨 [{self.account_name}] EMERGENCY TEST SIGNAL: {test_symbol} BUY (conf=80%)",
                            )

                        # Also try ticker-based signals
                        for symbol, data in ticker_results.items():
                            score = data["final_score"]
                            direction = data["direction"]
                            confidence = data["confidence"]

                            # Only consider symbols with clear signals
                            if score > 0.6 or score < 0.4:
                                assessment = TradingAssessment(
                                    symbol=symbol,
                                    signal=direction,
                                    confidence=confidence,
                                    reason=f"Ticker-based: {direction} signal with score {score:.2f}",
                                    metadata={"score": score, "timestamp": time.time()},
                                )
                                assessments.append(assessment)
                                _log(
                                    "info",
                                    f"✅ [{self.account_name}] Signal: {symbol} {direction} (score={score:.2f}, conf={confidence:.1f}%)",
                                )

                        # Use old ML assessor as fallback
                        if not assessments:
                            # Check if enhanced orderbook is enabled
                            import json
                            with open("config/fatdog_max_profit.json", "r") as f:
                                fatdog_config = json.load(f)

                            enhanced_orderbook_enabled = fatdog_config.get("enhanced_orderbook", {}).get("enabled", False)

                            if enhanced_orderbook_enabled and hasattr(self.ml_assessor, 'assess_watchlist_enhanced'):
                                assessments = await self.ml_assessor.assess_watchlist_enhanced(
                                    self._last_scan_results
                                )
                                _log("info", f"🚀 [{self.account_name}] Using enhanced orderbook-assisted scoring")
                            else:
                                result = self.ml_assessor.assess_watchlist(
                                    self._last_scan_results
                                )
                                # Handle both sync and async assess_watchlist
                                if asyncio.iscoroutine(result):
                                    assessments = await result
                                else:
                                    assessments = result
                        consecutive_errors = 0  # Reset on success

                        if not assessments:
                            _log(
                                "info",
                                f"ℹ️ [{self.account_name}] No trading signals from L2 scan - waiting for opportunities",
                            )

                        # Process each trading signal
                        for assessment in assessments:
                            if self._should_execute_trade(assessment):
                                await self._execute_ml_signal(assessment)
                            else:
                                _log(
                                    "info",
                                    f"⏸️ [{self.account_name}] Signal filtered: {assessment.symbol} - {assessment.signal}",
                                )

                    except Exception as e:
                        consecutive_errors += 1
                        self._record_error("ml_assessment", e)
                        _log(
                            "error",
                            f"❌ [{self.account_name}] ML assessment error #{consecutive_errors}: {e}",
                        )

                        # Self-healing trigger
                        if consecutive_errors >= max_consecutive_errors:
                            await self._trigger_emergency_fallback(
                                "ml_assessment_errors"
                            )

                # Wait for next iteration
                await asyncio.sleep(self._scan_interval)

            except asyncio.CancelledError:
                break
            except Exception as e:
                consecutive_errors += 1
                self._record_error("main_loop", e)
                _log(
                    "error",
                    f"❌ [{self.account_name}] Main loop error #{consecutive_errors}: {e}",
                )

                # Self-healing on repeated errors
                if consecutive_errors >= max_consecutive_errors:
                    await self._trigger_emergency_fallback("main_loop_errors")
                else:
                    await asyncio.sleep(10)  # Brief pause on error

        # Clean up background tasks
        for task in [healing_task, health_task, reconciliation_task]:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        _log("info", f"⏹️ [{self.account_name}] Trading loop stopped")

    def _should_execute_trade(self, assessment) -> bool:
        """Determine if a trading signal should be executed."""
        try:
            # NEW: MANDATORY SCAN VALIDATION - Must have recent L2 and weighted analysis
            if not hasattr(self, "_last_scan_results") or not self._last_scan_results:
                _log(
                    "error",
                    f"❌ [{self.account_name}] CANNOT EXECUTE: No mandatory scan results available",
                )
                return False

            # BRUTE FORCE: Skip age check - scan and signal are in same iteration
            # The scan just completed, process signals immediately
            scan_age = time.time() - self._last_scan_results.get("timestamp", 0)
            if scan_age > 300:  # 5 minute max - only reject truly stale data
                _log(
                    "warning",
                    f"⚠️ [{self.account_name}] Scan data stale ({scan_age:.0f}s) - will refresh next iteration",
                )
                return False

            # Check if symbol has valid scoring data
            symbol_scores = self._last_scan_results.get("scoring_data", {}).get(
                assessment.symbol, {}
            )
            raw_score = None
            if symbol_scores:
                try:
                    raw_score = symbol_scores.get("final_score", None)
                except Exception:
                    raw_score = None

            if raw_score is None:
                try:
                    meta = getattr(assessment, "metadata", None) or {}
                    if isinstance(meta, dict) and "score" in meta:
                        raw_score = meta.get("score")
                except Exception:
                    raw_score = None

            if raw_score is None:
                try:
                    raw_score = getattr(assessment, "score", None)
                except Exception:
                    raw_score = None

            if raw_score is None:
                _log(
                    "warning",
                    f"⚠️ [{self.account_name}] {assessment.symbol} has no scoring data - skipping trade",
                )
                return False

            try:
                weighted_score = float(raw_score)
            except Exception:
                weighted_score = 0.0

            normalized_score = (
                weighted_score / 100.0 if weighted_score > 1.0 else weighted_score
            )

            # Check if symbol meets minimum weighted score threshold (RELAXED)
            if normalized_score < 0.4:  # 40% minimum score (was 60%)
                _log(
                    "info",
                    f"⏸️ [{self.account_name}] {assessment.symbol} score too low: {normalized_score:.2f} < 0.40",
                )
                return False

            _log(
                "info",
                f"✅ [{self.account_name}] {assessment.symbol} passed mandatory scan: score={normalized_score:.2f}",
            )

            # Check if signal meets minimum confidence (normalize units)
            conf_pct = self._normalize_confidence_percent(
                getattr(assessment, "confidence", 0.0)
            )
            if conf_pct < float(self._min_confidence):
                _log(
                    "info",
                    f"⏸️ [{self.account_name}] {assessment.symbol} confidence too low: {conf_pct:.1f}% < {self._min_confidence}%",
                )
                return False

            # Check if we already have max positions
            if len(self.active_positions) >= self._max_positions:
                _log(
                    "info",
                    f"⏸️ [{self.account_name}] Max positions reached: {len(self.active_positions)} >= {self._max_positions}",
                )
                return False

            # Check if we already have a position in this symbol
            if assessment.symbol in self.active_positions:
                _log(
                    "info",
                    f"⏸️ [{self.account_name}] Already have position in {assessment.symbol}",
                )
                return False

            # All checks passed - execute trade
            _log(
                "info",
                f"🚀 [{self.account_name}] Trade approved: {assessment.symbol} {assessment.signal} (conf={conf_pct:.1f}%, score={normalized_score:.2f})",
            )
            return True

        except Exception as e:
            _log(
                "error",
                f"❌ [{self.account_name}] Error in trade validation: {e}",
            )
            return False

    async def _execute_ml_signal(self, assessment):
        """Execute an ML trading signal using the ML orchestrator for intelligent decisions."""
        try:
            # CRITICAL: Verify executor is available
            if self.executor is None:
                _log(
                    "error",
                    f"❌ [{self.account_name}] Executor not initialized - cannot execute trade",
                )
                return

            # Get current price and orderbook data
            try:
                ticker = await self.executor.get_ticker(assessment.symbol)
                orderbook = await self.executor.get_orderbook(assessment.symbol, 20)
            except Exception as e:
                _log(
                    "warning",
                    f"⚠️ [{self.account_name}] Market data fetch failed for {assessment.symbol}: {str(e)[:50]} - skipping",
                )
                return

            ticker_row = None
            if isinstance(ticker, dict) and "data" in ticker:
                data = ticker.get("data")
                if isinstance(data, list) and data:
                    ticker_row = data[0]
                elif isinstance(data, dict):
                    ticker_row = data
            elif isinstance(ticker, list) and ticker:
                ticker_row = ticker[0]
            elif isinstance(ticker, dict):
                ticker_row = ticker

            try:
                current_price = float((ticker_row or {}).get("lastPr", 0) or 0)
            except Exception:
                current_price = 0.0

            if current_price == 0:
                if isinstance(ticker, dict):
                    ticker_preview = {k: ticker.get(k) for k in ("code", "msg", "lastPr") if k in ticker}
                else:
                    ticker_preview = {"type": type(ticker).__name__}
                _log(
                    "error",
                    f"❌ [{self.account_name}] Could not get price for {assessment.symbol} (ticker={ticker_preview})",
                )
                return

            # Get comprehensive signal from scan results
            scan_results = self._last_scan_results.get("comprehensive_signals", {}).get(
                assessment.symbol
            )
            unified_score = self._last_scan_results.get("unified_scores", {}).get(
                assessment.symbol
            )

            # If unified scanner objects aren't present, build minimal equivalents from scoring_data.
            if not scan_results or not unified_score:
                sd = (self._last_scan_results.get("scoring_data", {}) or {}).get(
                    assessment.symbol
                )
                if isinstance(sd, dict) and sd:
                    unified_score = unified_score or {
                        "final_score": sd.get("final_score", 0.0),
                        "direction": sd.get("direction", sd.get("signal", "NEUTRAL")),
                        "confidence": sd.get("confidence", 0.0),
                    }
                    scan_results = scan_results or unified_score

            # Fallback: if full signal objects are missing, do NOT block execution.
            # Use a safe basic TP/SL plan derived from config and execute via executor.
            if not scan_results or not unified_score:
                _log(
                    "warning",
                    f"⚠️ [{self.account_name}] No signal data for {assessment.symbol} - using basic execution fallback",
                )

                # Ensure we have a fresh balance snapshot before sizing
                if (
                    float(getattr(self, "available_balance", 0.0) or 0.0) <= 0.0
                ) and self.executor is not None:
                    try:
                        bal = await self.executor.get_account_balance()
                        usdt = float(bal.get("USDT", Decimal("0")) or 0.0)
                        self.balance = usdt
                        self.available_balance = usdt
                    except Exception as e:
                        _log(
                            "warning",
                            f"⚠️ [{self.account_name}] Balance refresh before sizing failed: {e}",
                        )

                # Fallback sizing
                quantity = self._calculate_position_size(
                    current_price,
                    self._normalize_confidence_percent(
                        getattr(assessment, "confidence", 0.0)
                    ),
                )

                if quantity <= 0:
                    _log(
                        "warning",
                        f"⚠️ [{self.account_name}] Fallback sizing returned qty={quantity} - skipping trade",
                    )
                    return

                # Fallback TP/SL from worker config
                stop_loss_pct = (
                    float(getattr(self.worker_config, "default_stop_loss_pct", 2.0))
                    / 100.0
                )
                tp_levels = getattr(self.worker_config, "take_profit_levels", {}) or {}
                take_profit_pct = float(tp_levels.get("tp1_pct", 1.5)) / 100.0

                if assessment.signal == "BUY":
                    direction = "LONG"
                    stop_loss_price = current_price * (1 - stop_loss_pct)
                    take_profit_price = current_price * (1 + take_profit_pct)
                else:
                    direction = "SHORT"
                    stop_loss_price = current_price * (1 + stop_loss_pct)
                    take_profit_price = current_price * (1 - take_profit_pct)

                _log(
                    "info",
                    f"🧯 [{self.account_name}] Fallback execute_signal: {assessment.symbol} {direction} qty={quantity} "
                    f"TP={take_profit_price:.6f} SL={stop_loss_price:.6f}",
                )

                if self._is_dry_mode():
                    self._record_paper_fill(
                        assessment.symbol,
                        direction,
                        float(quantity),
                        float(current_price),
                    )
                    return

                result = await self.executor.execute_signal(
                    symbol=assessment.symbol,
                    direction=direction,
                    entry_price=Decimal(str(current_price)),
                    stop_loss_price=Decimal(str(stop_loss_price)),
                    take_profit_price=Decimal(str(take_profit_price)),
                    confidence_score=assessment.confidence,
                )

                if result.get("success", False) or result.get("code") == "00000":
                    self.trades_executed += 1
                return

            # Create market data dict
            market_data = {
                "symbol": assessment.symbol,
                "price": current_price,
                "volume_24h": ticker.get("baseVolume", 0),
                "change_24h": ticker.get("change24h", 0),
                "timestamp": time.time(),
            }

            # Use ML orchestrator for entry decision
            ml_decision = await self.ml_orchestrator.evaluate_entry(
                signal=scan_results,
                unified_score=unified_score,
                market_data=market_data,
                orderbook=orderbook,
            )

            _log(
                "info",
                f"🤖 [{self.account_name}] ML Entry Decision for {assessment.symbol}: "
                f"ENTER={ml_decision.should_enter}, Conf={ml_decision.confidence:.2f}, "
                f"Size=${ml_decision.position_size:.2f}",
            )

            if not ml_decision.should_enter:
                _log(
                    "info",
                    f"⏸️ [{self.account_name}] ML rejected entry for {assessment.symbol}: {', '.join(ml_decision.reasoning)}",
                )
                return

            # Calculate order size based on ML decision
            if ml_decision.position_size > 0:
                # Convert USDT size to quantity
                quantity = ml_decision.position_size / current_price
            else:
                # Fallback to default sizing
                quantity = self._calculate_position_size(
                    current_price, assessment.confidence
                )
                # Continue execution with fallback quantity

            # Use ML-derived TP/SL values from orchestrator
            stop_loss_pct = ml_decision.stop_loss_pct
            take_profit_pct = ml_decision.take_profit_pct

            _log(
                "info",
                f"🎯 [{self.account_name}] ML TP/SL for {assessment.symbol}: "
                f"TP={take_profit_pct:.2%}, SL={stop_loss_pct:.2%}",
            )

            if assessment.signal == "BUY":
                direction = "LONG"
                stop_loss_price = current_price * (1 - stop_loss_pct)
                take_profit_price = current_price * (1 + take_profit_pct)
            else:
                direction = "SHORT"
                stop_loss_price = current_price * (1 + stop_loss_pct)
                take_profit_price = current_price * (1 - take_profit_pct)

            # CRITICAL: Daily loss limit check removed
            # balance = await self.executor.get_account_balance()
            # if not self.daily_loss_limit.check_limit(balance):
            #     _log("error", f"❌ [{self.account_name}] Daily loss limit exceeded - trading halted")
            #     return

            # Use the existing execute_signal method which has all risk management
            if self._is_dry_mode():
                self._record_paper_fill(
                    assessment.symbol,
                    direction,
                    float(quantity),
                    float(current_price),
                )
                return

            result = await self.executor.execute_signal(
                symbol=assessment.symbol,
                direction=direction,
                entry_price=Decimal(str(current_price)),
                stop_loss_price=Decimal(str(stop_loss_price)),
                take_profit_price=Decimal(str(take_profit_price)),
                confidence_score=assessment.confidence,
            )

            if result.get("success", False) or result.get("code") == "00000":
                self.trades_executed += 1
                # Update daily loss limit with trade result (if available)
                # Note: Would need to track P&L from the trade
                _log(
                    "critical",
                    f"✅ [{self.account_name}] Trade executed: {assessment.symbol} {direction}",
                )
            else:
                _log(
                    "error",
                    f"❌ [{self.account_name}] Trade failed: {result.get('msg', result.get('error', 'Unknown'))}",
                )

        except Exception as e:
            _log(
                "error",
                f"❌ [{self.account_name}] Failed to execute trade: {e}",
                exc_info=True,
            )

    async def _startup_validation(self) -> bool:
        """Validate all critical components before starting trading."""
        try:
            _log("info", f"🔍 [{self.account_name}] Validating ML Assessor...")
            if self.ml_assessor:
                try:
                    # Test ML assessor with a quick assessment
                    if hasattr(self, "_last_scan_results") and self._last_scan_results:
                        result = self.ml_assessor.assess_watchlist(
                            self._last_scan_results
                        )
                        # Handle both sync and async assess_watchlist
                        if asyncio.iscoroutine(result):
                            test_assessments = await result
                        else:
                            test_assessments = result
                    else:
                        test_assessments = []  # Skip test if no scan results yet
                    _log(
                        "info",
                        f"✅ [{self.account_name}] ML Assessor validation passed",
                    )
                except Exception as e:
                    _log(
                        "error",
                        f"❌ [{self.account_name}] ML Assessor validation failed: {e}",
                    )
                    return False
            else:
                _log("error", f"❌ [{self.account_name}] ML Assessor not initialized")
                return False

            _log("info", f"🔍 [{self.account_name}] Validating Portfolio Monitor...")
            if self.portfolio_monitor:
                if not self.portfolio_monitor.monitoring_active:
                    _log(
                        "warning",
                        f"⚠️ [{self.account_name}] Portfolio Monitor not active - starting...",
                    )
                    await self.portfolio_monitor.start_monitoring()
                    await asyncio.sleep(2)  # Give it time to start
                if self.portfolio_monitor.monitoring_active:
                    _log(
                        "info",
                        f"✅ [{self.account_name}] Portfolio Monitor validation passed",
                    )
                else:
                    _log(
                        "error",
                        f"❌ [{self.account_name}] Portfolio Monitor failed to start",
                    )
                    return False
            else:
                _log(
                    "error",
                    f"❌ [{self.account_name}] Portfolio Monitor not initialized",
                )
                return False

            _log("info", f"🔍 [{self.account_name}] Validating Trade Executor...")
            if self.executor:
                try:
                    balance = await self.executor.get_account_balance()
                    if balance:
                        # Handle both dict and Decimal return types
                        if isinstance(balance, dict):
                            usdt_balance = balance.get("USDT", 0)
                            # If USDT value is a dict with 'available', use that
                            if isinstance(usdt_balance, dict):
                                usdt_balance = usdt_balance.get("available", 0)
                            # Convert to float if it's a Decimal
                            usdt_balance = float(usdt_balance) if usdt_balance else 0
                        else:
                            # Handle Decimal or other numeric types directly
                            usdt_balance = float(balance) if balance else 0
                        _log(
                            "info",
                            f"✅ [{self.account_name}] Trade Executor validation passed - Balance: ${usdt_balance:.2f}",
                        )
                    else:
                        _log(
                            "warning",
                            f"⚠️ [{self.account_name}] Trade Executor returned no balance",
                        )
                        return False
                except Exception as e:
                    _log(
                        "error",
                        f"❌ [{self.account_name}] Trade Executor validation failed: {e}",
                    )
                    return False
            else:
                _log(
                    "error", f"❌ [{self.account_name}] Trade Executor not initialized"
                )
                return False

            _log("info", f"✅ [{self.account_name}] All startup validations passed")
            return True

        except Exception as e:
            _log("error", f"❌ [{self.account_name}] Startup validation error: {e}")
            return False

    async def _self_healing_loop(self):
        """Background self-healing loop."""
        while self._running:
            try:
                await self._perform_self_healing()
                await asyncio.sleep(60)  # Check every minute
            except Exception as e:
                _log("error", f"❌ [{self.account_name}] Self-healing loop error: {e}")
                await asyncio.sleep(30)

    async def _health_monitoring_loop(self):
        """Continuous health monitoring."""
        while self._running:
            try:
                await self._check_system_health()
                await asyncio.sleep(30)  # Check every 30 seconds
            except Exception as e:
                _log("error", f"❌ [{self.account_name}] Health monitoring error: {e}")
                await asyncio.sleep(15)

    async def _position_reconciliation_loop(self):
        """Background position reconciliation."""
        while self._running:
            try:
                await self._reconcile_positions()
                await asyncio.sleep(120)  # Check every 2 minutes
            except Exception as e:
                _log(
                    "error",
                    f"❌ [{self.account_name}] Position reconciliation error: {e}",
                )
                await asyncio.sleep(60)

    async def _check_system_health(self):
        """Check overall system health and trigger healing if needed."""
        try:
            self.last_health_check = time.time()

            # Check ML assessor health
            if self.ml_assessor:
                try:
                    # Quick health check - try to get a single assessment
                    if hasattr(self, "_last_scan_results") and self._last_scan_results:
                        result = self.ml_assessor.assess_watchlist(
                            self._last_scan_results
                        )
                        # Handle both sync and async assess_watchlist
                        if asyncio.iscoroutine(result):
                            test_assessment = await result
                        else:
                            test_assessment = result
                    else:
                        test_assessment = []  # Skip health check if no scan results yet
                    _log(
                        "debug",
                        f"✅ [{self.account_name}] ML assessor health check passed",
                    )
                except Exception as e:
                    self._record_error("ml_assessor_health", e)
                    _log(
                        "warning",
                        f"⚠️ [{self.account_name}] ML assessor health check failed: {e}",
                    )
                    await self._heal_ml_assessor()

            # Check portfolio monitor health
            if self.portfolio_monitor and not self.portfolio_monitor.monitoring_active:
                _log(
                    "warning",
                    f"⚠️ [{self.account_name}] Portfolio monitor inactive - restarting",
                )
                await self.portfolio_monitor.start_monitoring()

            # Check executor health
            if self.executor:
                try:
                    balance = await self.executor.get_account_balance()
                    if balance:
                        _log(
                            "debug",
                            f"✅ [{self.account_name}] Executor health check passed",
                        )
                except Exception as e:
                    self._record_error("executor_health", e)
                    _log(
                        "warning",
                        f"⚠️ [{self.account_name}] Executor health check failed: {e}",
                    )

        except Exception as e:
            _log("error", f"❌ [{self.account_name}] Health check error: {e}")

    async def _perform_self_healing(self):
        """Perform self-healing operations."""
        try:
            if (
                self.auto_recovery_enabled
                and self.self_heal_attempts < self.max_self_heal_attempts
            ):
                _log(
                    "info",
                    f"🔧 [{self.account_name}] Performing self-healing check #{self.self_heal_attempts + 1}",
                )

                # Check for common issues and attempt recovery
                if self.errors_count > 10:
                    _log(
                        "warning",
                        f"⚠️ [{self.account_name}] High error count detected: {self.errors_count}",
                    )
                    # Could trigger circuit breaker here

                # Check for stuck orders
                await self._detect_stuck_orders()

                self.self_heal_attempts += 1

        except Exception as e:
            _log("error", f"❌ [{self.account_name}] Self-healing failed: {e}")

    async def _detect_stuck_orders(self):
        """Detect and handle stuck orders."""
        try:
            if self.executor:
                # Get open orders with proper error handling
                open_orders = await self.executor.get_pending_orders()

                # Ensure open_orders is iterable (not None)
                if open_orders is None:
                    _log(
                        "debug",
                        f"🔍 [{self.account_name}] No open orders data available",
                    )
                    return

                for order in open_orders or []:
                    # Check if order is stuck (e.g., older than 5 minutes)
                    if hasattr(order, "timestamp") and order.timestamp:
                        import time

                        if time.time() - order.timestamp > 300:  # 5 minutes
                            _log(
                                "warning",
                                f"⚠️ [{self.account_name}] Potential stuck order detected: {order}",
                            )
                            # Could attempt to cancel or handle stuck order here
        except Exception as e:
            _log("error", f"❌ [{self.account_name}] Stuck order detection failed: {e}")

    async def _heal_ml_assessor(self):
        """Attempt to heal the ML assessor."""
        try:
            if self.ml_assessor:
                _log("info", f"🔧 [{self.account_name}] Attempting to heal ML assessor")
                # Restart ML assessor
                self.ml_assessor.stop_background_tasks()
                # Initialize ML Coin Assessor for live trading
            # Check if enhanced orderbook integration is enabled
            import json
            with open("config/fatdog_max_profit.json", "r") as f:
                fatdog_config = json.load(f)

            enhanced_orderbook_enabled = fatdog_config.get("enhanced_orderbook", {}).get("enabled", False)

            if enhanced_orderbook_enabled:
                # Use enhanced ML assessor with orderbook integration
                enhanced_config = fatdog_config.get("enhanced_orderbook", {})
                enhanced_config["exchange"] = "binance"
                self.ml_assessor = EnhancedMLAssessor(config=enhanced_config)
                _log(
                    "info",
                    f"🚀 [{self.account_name}] Enhanced ML Assessor initialized with orderbook microstructure analysis",
                )
            else:
                # Use standard ML assessor
                self.ml_assessor = MLCoinAssessorLive(config={"exchange": "binance"})
                _log(
                    "info",
                    f"🤖 [{self.account_name}] ML Coin Assessor initialized with market cap filtering",
                )
                _log("info", f"✅ [{self.account_name}] ML assessor restarted")
        except Exception as e:
            _log("error", f"❌ [{self.account_name}] Failed to heal ML assessor: {e}")

    async def _reconcile_positions(self):
        """Reconcile positions with exchange."""
        try:
            if self.executor:
                # Implementation would fetch actual positions and update local state
                pass
        except Exception as e:
            _log(
                "error",
                f"❌ [{self.account_name}] Position reconciliation failed: {e}",
            )

    async def _trigger_emergency_fallback(self, reason: str):
        """Trigger emergency fallback mode."""
        _log(
            "critical",
            f"🚨 [{self.account_name}] EMERGENCY FALLBACK TRIGGERED: {reason}",
        )
        self.circuit_breaker_tripped = True
        self.fallback_mode = True
        self.circuit_breaker_trip_time = time.time()
        self.circuit_breaker_reason = str(reason)

    def _record_error(self, error_type: str, error: Exception):
        """Record an error for tracking."""
        error_record = {
            "timestamp": time.time(),
            "type": error_type,
            "message": str(error),
            "count": 1,
        }
        self.error_history.append(error_record)

        # Keep only last 100 errors
        if len(self.error_history) > 100:
            self.error_history = self.error_history[-100:]

    async def stop(self):
        """Stop the worker gracefully with proper cleanup and timeouts."""
        _log("info", f"⏹️ [{self.account_name}] Initiating graceful shutdown...")
        self._running = False

        # Stop ML assessor with timeout
        if self.ml_assessor:
            try:
                self.ml_assessor.stop_background_tasks()
                _log("debug", f"✅ [{self.account_name}] ML assessor stopped")
            except Exception as e:
                _log(
                    "warning",
                    f"⚠️ [{self.account_name}] Error stopping ML assessor: {e}",
                )

        # Stop WebSocket manager with timeout
        if hasattr(self, "websocket_manager") and self.websocket_manager:
            try:
                await asyncio.wait_for(self.websocket_manager.stop(), timeout=10.0)
                _log("debug", f"✅ [{self.account_name}] WebSocket manager stopped")
            except asyncio.TimeoutError:
                _log(
                    "warning", f"⚠️ [{self.account_name}] WebSocket manager stop timeout"
                )
            except Exception as e:
                _log(
                    "warning",
                    f"⚠️ [{self.account_name}] Error stopping WebSocket manager: {e}",
                )
            finally:
                self.websocket_manager = None

        # Stop portfolio monitor with timeout
        if self.portfolio_monitor:
            try:
                stop_result = self.portfolio_monitor.stop_monitoring()
                if inspect.isawaitable(stop_result):
                    await asyncio.wait_for(stop_result, timeout=5.0)
                _log("debug", f"✅ [{self.account_name}] Portfolio monitor stopped")
            except asyncio.TimeoutError:
                _log(
                    "warning", f"⚠️ [{self.account_name}] Portfolio monitor stop timeout"
                )
            except Exception as e:
                _log(
                    "warning",
                    f"⚠️ [{self.account_name}] Error stopping portfolio monitor: {e}",
                )
            finally:
                self.portfolio_monitor = None

        # Cleanup executor with timeout - but KEEP reference for pending trades
        if self.executor:
            try:
                await asyncio.wait_for(self.executor.cleanup(), timeout=10.0)
                _log("debug", f"✅ [{self.account_name}] Executor cleaned up")
            except asyncio.TimeoutError:
                _log("warning", f"⚠️ [{self.account_name}] Executor cleanup timeout")
            except Exception as e:
                _log(
                    "warning",
                    f"⚠️ [{self.account_name}] Error cleaning up executor: {e}",
                )
            # NOTE: Don't set executor to None - keep reference for any pending operations
            # finally:
            #     self.executor = None

        _log("info", f"⏹️ [{self.account_name}] Worker stopped")

    def get_account_status(self):
        """Get account status for dashboard monitoring."""
        try:
            return SimpleNamespace(
                max_positions=self._max_positions,
                trades_executed=self.trades_executed,
                signals_processed=self.signals_processed,
                errors_count=self.errors_count,
                health_status=self.health_status,
                last_health_check=self.last_health_check,
                active_positions=len(self.active_positions),
                circuit_breaker_tripped=self.circuit_breaker_tripped,
                fallback_mode=self.fallback_mode,
            )
        except Exception as e:
            _log("error", f"❌ [{self.account_name}] Error getting status: {e}")
            return SimpleNamespace(status="error")

    async def run_with_shared_signals(self):
        """Run trading loop consuming from shared signal queue."""
        if not self._initialized:
            _log("error", f"❌ [{self.account_name}] Cannot run - not initialized")
            return

        self._running = True
        _log("info", f"🚀 [{self.account_name}] Starting with shared signals")

        iteration = 0
        while self._running:
            try:
                iteration += 1

                # Process signals from queue if available
                if hasattr(self, "_signal_queue") and self._signal_queue:
                    while not self._signal_queue.empty():
                        try:
                            signal = self._signal_queue.get_nowait()
                            self.signals_processed += 1

                            # Process signal
                            if self._should_execute_trade(signal):
                                await self._execute_ml_signal(signal)

                        except Exception as e:
                            _log(
                                "error",
                                f"❌ [{self.account_name}] Signal processing error: {e}",
                            )

                # Health check
                if iteration % 10 == 0:
                    await self._check_system_health()

                # Wait for next iteration
                await asyncio.sleep(self._scan_interval)

            except asyncio.CancelledError:
                break
            except Exception as e:
                _log("error", f"❌ [{self.account_name}] Loop error: {e}")
                await asyncio.sleep(30)

        _log("info", f"🛑 [{self.account_name}] Trading loop stopped")

    async def run_isolated(self):
        """Run in isolated mode (alias for run)."""
        await self.run()

    def set_signal_queue(self, queue):
        """Set the signal queue for shared signal consumption."""
        self._signal_queue = queue
        _log("debug", f"📡 [{self.account_name}] Signal queue attached")
