#!/usr/bin/env python3
"""
Train Enhanced TP/SL Models with Real Data
═══════════════════════════════════════════════════════════════════════════════
Training script for the enhanced XGBoost TP/SL system using real market data.
This script fetches historical data from Bitget and trains the models.

Usage:
    python train_enhanced_models_real.py --symbol BTCUSDT --days 30
"""

# Disable dashboard for training script
import os

os.environ["FATDOG_HEADLESS"] = "1"

import argparse
import asyncio
import logging
import sys
import time
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import List, Dict, Any, Tuple

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import mean_absolute_error, mean_squared_error

# Add project root
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Import project modules
try:
    from src.ultra.worker.trade_executor.executor import BitgetTradeExecutor
    from src.ultra.ml.market_microstructure_features import (
        MicrostructureFeatureExtractor,
        OrderBookSnapshot,
        TradeData,
    )
    from src.ultra.ml.enhanced_tpsl_predictor import MarketFeatures
except ImportError as e:
    logger.error(f"Failed to import project modules: {e}")
    sys.exit(1)


class RealDataCollector:
    """Collects real market data for training."""

    def __init__(self):
        self.exchange = None
        self.feature_extractor = MicrostructureFeatureExtractor()

    async def initialize(self):
        """Initialize the API connection."""
        try:
            # Create direct ccxt exchange instance for data fetching
            import ccxt
            import os

            # Get credentials directly from environment
            api_key = os.getenv("BITGET_API_KEY")
            secret = os.getenv("BITGET_SECRET_KEY")
            passphrase = os.getenv("BITGET_PASSPHRASE")

            if not all([api_key, secret, passphrase]):
                raise ValueError("Missing API credentials in environment")

            # Initialize exchange
            self.exchange = ccxt.bitget(
                {
                    "apiKey": api_key,
                    "secret": secret,
                    "password": passphrase,
                    "options": {
                        "defaultType": "swap",  # USDT futures
                    },
                }
            )

            logger.info("✅ Connected to Bitget API")
        except Exception as e:
            logger.error(f"❌ Failed to connect to API: {e}")
            raise

    async def fetch_historical_data(
        self, symbol: str, days: int = 30, interval: str = "1m"
    ) -> List[Dict[str, Any]]:
        """
        Fetch historical OHLCV data from Bitget.

        Args:
            symbol: Trading symbol (e.g., "BTCUSDT")
            days: Number of days of data to fetch
            interval: Timeframe (1m, 5m, 15m, 1h, etc.)

        Returns:
            List of OHLCV data points
        """
        try:
            # Convert to exchange format
            exchange_symbol = f"{symbol.split('USDT')[0]}/USDT"

            # Calculate time range
            since = int((datetime.now() - timedelta(days=days)).timestamp() * 1000)

            # Fetch data
            logger.info(f"Fetching {days} days of {symbol} data...")
            ohlcv = self.exchange.fetch_ohlcv(
                exchange_symbol,
                timeframe=interval,
                since=since,
                limit=1000,  # Max per request
            )

            logger.info(f"✅ Fetched {len(ohlcv)} data points")
            return ohlcv

        except Exception as e:
            logger.error(f"❌ Failed to fetch historical data: {e}")
            return []

    async def fetch_real_orderbook_trades(
        self, symbol: str, ohlcv_data: List[Dict[str, Any]]
    ) -> Tuple[List[OrderBookSnapshot], List[List[TradeData]]]:
        """
        Fetch REAL orderbook and trade data for each OHLCV candle.
        Uses Bitget's REST API to get actual L2 orderbook snapshots.

        Args:
            symbol: Trading symbol
            ohlcv_data: OHLCV data with timestamps

        Returns:
            Tuple of (orderbooks, trades_list) with REAL market data
        """
        logger.info(f"🔍 Fetching REAL orderbook data for {len(ohlcv_data)} candles...")

        orderbooks = []
        trades_list = []

        # Convert symbol format
        exchange_symbol = f"{symbol.split('USDT')[0]}/USDT"

        # Sample every Nth candle to avoid API rate limits
        # Reduced to 30 samples max to stay within rate limits
        sample_rate = max(1, len(ohlcv_data) // 30)
        sampled_data = ohlcv_data[::sample_rate]

        # Use thread pool executor for blocking API calls
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            for i, candle in enumerate(sampled_data):
                timestamp, open_price, high_price, low_price, close_price, volume = (
                    candle
                )

                try:
                    # Run blocking API calls in thread pool
                    orderbook = await asyncio.get_event_loop().run_in_executor(
                        executor, self.exchange.fetch_order_book, exchange_symbol, 20
                    )

                    trades = await asyncio.get_event_loop().run_in_executor(
                        executor,
                        self.exchange.fetch_trades,
                        exchange_symbol,
                        50,
                        int(timestamp * 0.001),
                    )

                    # Convert to our format
                    orderbook_snapshot = OrderBookSnapshot(
                        bids=[(b[0], b[1]) for b in orderbook["bids"][:20]],
                        asks=[(a[0], a[1]) for a in orderbook["asks"][:20]],
                        timestamp=timestamp / 1000,
                    )

                    trade_data = [
                        TradeData(
                            price=t["price"],
                            volume=t["amount"],
                            timestamp=t["timestamp"] / 1000,
                            side=t["side"],
                        )
                        for t in trades[:50]
                    ]

                    orderbooks.append(orderbook_snapshot)
                    trades_list.append(trade_data)

                    # Rate limiting - longer delay to avoid hitting limits
                    if i < len(sampled_data) - 1:
                        await asyncio.sleep(0.5)

                except Exception as e:
                    logger.warning(f"Failed to fetch orderbook for candle {i}: {e}")
                    # Skip this candle rather than using fake data
                    continue

        logger.info(f"✅ Fetched {len(orderbooks)} REAL orderbook snapshots")

        if len(orderbooks) == 0:
            raise ValueError(
                "No real orderbook data could be fetched. Check API permissions and rate limits."
            )

        return orderbooks, trades_list

    def calculate_optimal_tpsl(
        self, price_data: List[float], future_window: int = 10
    ) -> List[Tuple[float, float]]:
        """
        Calculate optimal TP/SL levels based on future price movements.

        Args:
            price_data: List of closing prices
            future_window: Number of periods to look ahead

        Returns:
            List of (optimal_tp_pct, optimal_sl_pct) tuples
        """
        optimal_levels = []

        for i in range(len(price_data) - future_window):
            current_price = price_data[i]
            future_prices = price_data[i + 1 : i + 1 + future_window]

            # Find maximum profit and loss in the window
            max_profit = max((p - current_price) / current_price for p in future_prices)
            max_loss = min((p - current_price) / current_price for p in future_prices)

            # Use 75% of the extreme values as targets
            optimal_tp = max_profit * 0.75 if max_profit > 0 else 0.02  # Default 2%
            optimal_sl = abs(max_loss) * 0.75 if max_loss < 0 else 0.01  # Default 1%

            # Ensure minimum risk/reward ratio of 2:1
            if optimal_tp / optimal_sl < 2.0:
                optimal_tp = optimal_sl * 2.0

            # Clamp to reasonable ranges
            optimal_tp = max(0.005, min(0.15, optimal_tp))
            optimal_sl = max(0.003, min(0.08, optimal_sl))

            optimal_levels.append((optimal_tp, optimal_sl))

        return optimal_levels


class ModelTrainer:
    """Trains XGBoost models for TP/SL prediction."""

    def __init__(self):
        self.tp_model = None
        self.sl_model = None

    def prepare_features(
        self,
        features_list: List[Dict[str, Any]],
        optimal_levels: List[Tuple[float, float]],
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Prepare feature and target arrays for training.
        """
        # Convert features to DataFrame
        df = pd.DataFrame(features_list)

        # Select numeric features
        feature_columns = [
            "imbalance_5",
            "imbalance_10",
            "spread_pct",
            "depth_ratio_5",
            "kyles_lambda",
            "ofi",
            "ofi_velocity",
            "ofi_acceleration",
            "absorption_ratio",
            "volatility",
            "hour_of_day",
            "day_of_week",
        ]

        # Ensure all features exist
        for col in feature_columns:
            if col not in df.columns:
                df[col] = 0.0

        X = df[feature_columns].fillna(0).values

        # Prepare targets
        y_tp = np.array([tp for tp, _ in optimal_levels])
        y_sl = np.array([sl for _, sl in optimal_levels])

        logger.info(f"✅ Prepared {X.shape[0]} samples with {X.shape[1]} features")
        return X, y_tp, y_sl

    def train_models(
        self, X: np.ndarray, y_tp: np.ndarray, y_sl: np.ndarray, test_size: float = 0.2
    ) -> Dict[str, Any]:
        """
        Train XGBoost models with cross-validation.
        """
        # Time series split
        tscv = TimeSeriesSplit(n_splits=5)

        # Model parameters
        params = {
            "objective": "reg:squarederror",
            "eval_metric": "rmse",
            "max_depth": 6,
            "learning_rate": 0.1,
            "n_estimators": 100,
            "subsample": 0.8,
            "colsample_bytree": 0.8,
            "random_state": 42,
        }

        # Train TP model
        logger.info("Training TP model...")
        tp_scores = []
        for train_idx, val_idx in tscv.split(X):
            X_train, X_val = X[train_idx], X[val_idx]
            y_train, y_val = y_tp[train_idx], y_tp[val_idx]

            model = xgb.XGBRegressor(**params)
            model.fit(X_train, y_train)

            pred = model.predict(X_val)
            score = mean_absolute_error(y_val, pred)
            tp_scores.append(score)

        # Train final TP model
        self.tp_model = xgb.XGBRegressor(**params)
        self.tp_model.fit(X, y_tp)

        # Train SL model
        logger.info("Training SL model...")
        sl_scores = []
        for train_idx, val_idx in tscv.split(X):
            X_train, X_val = X[train_idx], X[val_idx]
            y_train, y_val = y_sl[train_idx], y_sl[val_idx]

            model = xgb.XGBRegressor(**params)
            model.fit(X_train, y_train)

            pred = model.predict(X_val)
            score = mean_absolute_error(y_val, pred)
            sl_scores.append(score)

        # Train final SL model
        self.sl_model = xgb.XGBRegressor(**params)
        self.sl_model.fit(X, y_sl)

        # Calculate feature importance
        feature_importance_tp = self.tp_model.feature_importances_
        feature_importance_sl = self.sl_model.feature_importances_

        results = {
            "tp_mae_mean": np.mean(tp_scores),
            "tp_mae_std": np.std(tp_scores),
            "sl_mae_mean": np.mean(sl_scores),
            "sl_mae_std": np.std(sl_scores),
            "feature_importance_tp": feature_importance_tp,
            "feature_importance_sl": feature_importance_sl,
        }

        logger.info(
            f"✅ TP Model MAE: {results['tp_mae_mean']:.4f} ± {results['tp_mae_std']:.4f}"
        )
        logger.info(
            f"✅ SL Model MAE: {results['sl_mae_mean']:.4f} ± {results['sl_mae_std']:.4f}"
        )

        return results

    def save_models(self, save_dir: Path):
        """Save trained models to disk."""
        save_dir.mkdir(parents=True, exist_ok=True)

        # Save TP model
        tp_path = save_dir / "xgboost_tp_model.json"
        self.tp_model.save_model(str(tp_path))
        logger.info(f"✅ Saved TP model to {tp_path}")

        # Save SL model
        sl_path = save_dir / "xgboost_sl_model.json"
        self.sl_model.save_model(str(sl_path))
        logger.info(f"✅ Saved SL model to {sl_path}")

        # Save metadata
        metadata = {
            "model_type": "xgboost",
            "timestamp": datetime.now().isoformat(),
            "tp_model_file": "xgboost_tp_model.json",
            "sl_model_file": "xgboost_sl_model.json",
        }

        import json

        with open(save_dir / "model_metadata.json", "w") as f:
            json.dump(metadata, f, indent=2)


async def main():
    """Main training function."""
    parser = argparse.ArgumentParser(description="Train Enhanced TP/SL Models")
    parser.add_argument("--symbol", default="BTCUSDT", help="Trading symbol")
    parser.add_argument("--days", type=int, default=7, help="Days of data to fetch")
    parser.add_argument("--interval", default="1m", help="Timeframe")
    parser.add_argument(
        "--output", default="models/enhanced_tpsl", help="Output directory"
    )

    args = parser.parse_args()

    logger.info("🚀 Starting Enhanced TP/SL Model Training")
    logger.info(f"Symbol: {args.symbol}")
    logger.info(f"Days: {args.days}")
    logger.info(f"Interval: {args.interval}")

    # Initialize components
    collector = RealDataCollector()
    trainer = ModelTrainer()

    try:
        # Connect to API
        await collector.initialize()

        # Fetch historical data
        ohlcv_data = await collector.fetch_historical_data(
            args.symbol, args.days, args.interval
        )

        if not ohlcv_data:
            logger.error("❌ No data fetched. Exiting.")
            return

        # Fetch REAL orderbook and trade data
        orderbooks, trades_list = await collector.fetch_real_orderbook_trades(
            args.symbol, ohlcv_data
        )

        # Extract features
        logger.info("Extracting features...")
        features_list = []

        for orderbook, trades in zip(orderbooks, trades_list):
            features = collector.feature_extractor.extract_features(
                orderbook=orderbook, recent_trades=trades
            )
            if features:
                features_list.append(features)

        # Calculate optimal TP/SL levels
        price_data = [candle[4] for candle in ohlcv_data]  # Close prices
        optimal_levels = collector.calculate_optimal_tpsl(price_data)

        # Align features with targets
        min_len = min(len(features_list), len(optimal_levels))
        features_list = features_list[:min_len]
        optimal_levels = optimal_levels[:min_len]

        # Prepare training data
        X, y_tp, y_sl = trainer.prepare_features(features_list, optimal_levels)

        # Train models
        results = trainer.train_models(X, y_tp, y_sl)

        # Save models
        output_dir = Path(__file__).parent.parent.parent.parent / args.output
        trainer.save_models(output_dir)

        logger.info("🎉 Training completed successfully!")
        logger.info(f"Models saved to: {output_dir}")

    except Exception as e:
        logger.error(f"❌ Training failed: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())
