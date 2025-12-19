#!/usr/bin/env python3
"""
Enhanced TP/SL Model Training Script
═══════════════════════════════════════════════════════════════════════════════
Trains XGBoost models for TP/SL prediction using real market data.

Usage:
    python train_enhanced_tpsl.py --symbol BTCUSDT --days 30 --retrain
"""

import argparse
import asyncio
import logging
import os
import pickle
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit

# Add project root
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from src.ultra.ml.enhanced_tpsl_predictor import EnhancedTPSLPredictor, MarketFeatures
from src.ultra.ml.market_microstructure_features import MicrostructureFeatureExtractor
from src.ultra.worker.bitget_client import BitgetClient

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class TPSLDataCollector:
    """Collects training data for TP/SL models."""

    def __init__(self, client: BitgetClient):
        self.client = client
        self.feature_extractor = MicrostructureFeatureExtractor()

    async def collect_historical_data(
        self, symbol: str, days: int = 30, sample_interval: int = 300  # 5 minutes
    ) -> pd.DataFrame:
        """
        Collect historical data for training.

        Args:
            symbol: Trading symbol (e.g., 'BTCUSDT')
            days: Number of days of data to collect
            sample_interval: Sampling interval in seconds

        Returns:
            DataFrame with features and optimal TP/SL targets
        """

        logger.info(f"📊 Collecting {days} days of data for {symbol}...")

        # Calculate time range
        end_time = datetime.now()
        start_time = end_time - timedelta(days=days)

        # Get historical klines for price data
        klines = await self.client.get_klines(
            symbol=symbol,
            interval="5m",
            start_time=int(start_time.timestamp() * 1000),
            end_time=int(end_time.timestamp() * 1000),
        )

        if not klines:
            logger.error("❌ No historical data available")
            return pd.DataFrame()

        # Convert to DataFrame
        df = pd.DataFrame(
            klines,
            columns=[
                "timestamp",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "close_time",
                "quote_volume",
                "count",
                "taker_buy_volume",
                "taker_buy_quote_volume",
                "ignore",
            ],
        )

        # Convert types
        numeric_cols = ["open", "high", "low", "close", "volume"]
        for col in numeric_cols:
            df[col] = pd.to_numeric(df[col])

        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")

        # Calculate features and targets
        training_data = []

        for i in range(100, len(df) - 100):  # Leave buffer for calculations
            try:
                # Get price data around this point
                window = df.iloc[i - 100 : i + 100]

                # Calculate optimal TP/SL based on future price movements
                tp_target, sl_target = self._calculate_optimal_targets(
                    window, current_idx=100
                )

                # Extract features at this point
                features = self._extract_features_from_klines(
                    df.iloc[: i + 1], current_idx=i
                )

                if features and tp_target is not None and sl_target is not None:
                    # Combine features and targets
                    row = features.copy()
                    row.update(
                        {
                            "take_profit_pct": tp_target,
                            "stop_loss_pct": sl_target,
                            "timestamp": df.iloc[i]["timestamp"],
                        }
                    )
                    training_data.append(row)

                # Progress update
                if i % 1000 == 0:
                    logger.info(f"📈 Processed {i}/{len(df)} samples...")

            except Exception as e:
                logger.debug(f"⚠️ Skipping sample {i}: {e}")
                continue

        # Convert to DataFrame
        result_df = pd.DataFrame(training_data)

        logger.info(f"✅ Collected {len(result_df)} training samples")
        return result_df

    def _calculate_optimal_targets(
        self, window: pd.DataFrame, current_idx: int
    ) -> Tuple[Optional[float], Optional[float]]:
        """
        Calculate optimal TP/SL targets based on future price movements.

        Uses a simple approach: find the maximum favorable move before
        an adverse move of a certain threshold.
        """

        current_price = window.iloc[current_idx]["close"]
        future_prices = window.iloc[current_idx:]["close"].values

        # Parameters for optimal target calculation
        max_lookahead = len(future_prices) - 1
        adverse_threshold = 0.02  # 2% adverse move

        best_tp = None
        best_sl = None

        # For long positions
        max_profit = 0
        optimal_tp = 0.01  # Default 1%
        optimal_sl = 0.01  # Default 1%

        for i in range(1, max_lookahead):
            price_change = (future_prices[i] - current_price) / current_price

            # Check for adverse move
            if price_change < -adverse_threshold:
                # Stop triggered, record best TP up to this point
                if max_profit > 0:
                    optimal_tp = max_profit
                    optimal_sl = abs(price_change)
                break

            # Update max profit
            if price_change > max_profit:
                max_profit = price_change

        # Normalize targets
        optimal_tp = max(0.005, min(0.15, optimal_tp))  # 0.5% to 15%
        optimal_sl = max(0.003, min(0.08, optimal_sl))  # 0.3% to 8%

        return optimal_tp, optimal_sl

    def _extract_features_from_klines(
        self, df: pd.DataFrame, current_idx: int
    ) -> Optional[Dict]:
        """Extract features from kline data."""

        if current_idx < 50:
            return None

        try:
            # Get recent window
            recent = df.iloc[max(0, current_idx - 50) : current_idx + 1]

            # Basic price features
            current_price = recent.iloc[-1]["close"]

            # Volatility (ATR-based)
            high_low = recent["high"] - recent["low"]
            high_close = np.abs(recent["high"] - recent["close"].shift())
            low_close = np.abs(recent["low"] - recent["close"].shift())

            tr = np.maximum(high_low, np.maximum(high_close, low_close))
            atr = tr.rolling(14).mean().iloc[-1]
            volatility = atr / current_price if current_price > 0 else 0

            # Trend strength (using linear regression slope)
            x = np.arange(len(recent))
            y = recent["close"].values
            slope = np.polyfit(x, y, 1)[0]
            trend_strength = slope / current_price * 100 if current_price > 0 else 0

            # Volume features
            recent_volume = recent["volume"].iloc[-10:].mean()
            avg_volume = recent["volume"].mean()
            volume_ratio = recent_volume / avg_volume if avg_volume > 0 else 1

            # Price change features
            price_change_5m = (current_price - recent.iloc[-1]["open"]) / current_price
            price_change_1h = (
                (current_price - recent.iloc[-12]["close"]) / current_price
                if len(recent) >= 12
                else 0
            )

            # RSI (simplified)
            delta = recent["close"].diff()
            gain = (delta.where(delta > 0, 0)).rolling(14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1 + rs))
            rsi = rsi.iloc[-1] if not pd.isna(rsi) else 50

            # Market regime classification
            if trend_strength > 0.5 and price_change_1h > 0.01:
                regime = "trending_bull"
            elif trend_strength > 0.5 and price_change_1h < -0.01:
                regime = "trending_bear"
            elif volatility > 0.03:
                regime = "volatile"
            else:
                regime = "ranging"

            features = {
                "volatility": volatility,
                "trend_strength": trend_strength,
                "volume_ratio": volume_ratio,
                "price_change_5m": price_change_5m,
                "price_change_1h": price_change_1h,
                "rsi": rsi,
                "regime": regime,
                # Placeholder for orderbook features (would need real-time data)
                "imbalance": np.random.normal(
                    0, 10
                ),  # Would be real orderbook imbalance
                "spread_pct": np.random.uniform(0.01, 0.1),  # Would be real spread
                "wall_score": np.random.uniform(-1, 1),  # Would be real wall detection
                "depth_gradient": np.random.uniform(
                    -0.5, 0.5
                ),  # Would be real depth gradient
                "vacuum_risk": np.random.uniform(0, 1),  # Would be real vacuum risk
                "book_pressure_derivative": np.random.uniform(
                    -1, 1
                ),  # Would be real OFI
                "vpin": np.random.uniform(0, 1),  # Would be real VPIN
                "kyles_lambda": np.random.uniform(
                    0, 0.001
                ),  # Would be real Kyle's lambda
                "ofi": np.random.uniform(-0.5, 0.5),  # Would be real OFI
                "flow_acceleration": np.random.uniform(
                    -0.1, 0.1
                ),  # Would be real flow acceleration
                # Position context (would be dynamic)
                "leverage": 50,
                "position_age": 0,
                "unrealized_pct": 0,
                # Time features
                "hour_of_day": recent.iloc[-1]["timestamp"].hour,
                "day_of_week": recent.iloc[-1]["timestamp"].dayofweek,
            }

            return features

        except Exception as e:
            logger.error(f"❌ Feature extraction error: {e}")
            return None


class TPSLModelTrainer:
    """Trains and evaluates TP/SL models."""

    def __init__(self, model_dir: Optional[Path] = None):
        self.model_dir = model_dir or Path(__file__).parent / "models"
        self.model_dir.mkdir(exist_ok=True, parents=True)

    def train_models(
        self, training_data: pd.DataFrame, test_size: float = 0.2, retrain: bool = False
    ) -> Dict[str, Any]:
        """
        Train TP/SL models on collected data.

        Args:
            training_data: DataFrame with features and targets
            test_size: Fraction of data for testing
            retrain: Whether to retrain from scratch or update existing

        Returns:
            Training results and metrics
        """

        logger.info("🚀 Starting model training...")

        # Prepare features and targets
        feature_cols = [
            col
            for col in training_data.columns
            if col not in ["take_profit_pct", "stop_loss_pct", "timestamp"]
        ]

        # Handle categorical features
        if "regime" in feature_cols:
            regime_dummies = pd.get_dummies(training_data["regime"], prefix="regime")
            training_data = pd.concat([training_data, regime_dummies], axis=1)
            feature_cols = [
                col
                for col in training_data.columns
                if col
                not in ["take_profit_pct", "stop_loss_pct", "timestamp", "regime"]
            ]

        X = training_data[feature_cols].values
        y_tp = training_data["take_profit_pct"].values
        y_sl = training_data["stop_loss_pct"].values

        # Time series split for temporal validation
        tscv = TimeSeriesSplit(n_splits=5)

        # Initialize results
        results = {
            "tp_metrics": [],
            "sl_metrics": [],
            "feature_importance": {},
            "training_time": 0,
        }

        start_time = time.time()

        # Cross-validation
        for fold, (train_idx, val_idx) in enumerate(tscv.split(X)):
            logger.info(f"📊 Training fold {fold + 1}/5...")

            X_train, X_val = X[train_idx], X[val_idx]
            y_tp_train, y_tp_val = y_tp[train_idx], y_tp[val_idx]
            y_sl_train, y_sl_val = y_sl[train_idx], y_sl[val_idx]

            # Train TP model
            tp_model = xgb.XGBRegressor(
                n_estimators=200,
                max_depth=6,
                learning_rate=0.05,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_alpha=0.1,
                reg_lambda=1.0,
                random_state=42 + fold,
                n_jobs=-1,
            )

            tp_model.fit(X_train, y_tp_train)
            tp_pred = tp_model.predict(X_val)

            # Train SL model
            sl_model = xgb.XGBRegressor(
                n_estimators=200,
                max_depth=6,
                learning_rate=0.05,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_alpha=0.1,
                reg_lambda=1.0,
                random_state=42 + fold,
                n_jobs=-1,
            )

            sl_model.fit(X_train, y_sl_train)
            sl_pred = sl_model.predict(X_val)

            # Calculate metrics
            tp_metrics = {
                "mae": mean_absolute_error(y_tp_val, tp_pred),
                "mse": mean_squared_error(y_tp_val, tp_pred),
                "r2": r2_score(y_tp_val, tp_pred),
                "fold": fold,
            }

            sl_metrics = {
                "mae": mean_absolute_error(y_sl_val, sl_pred),
                "mse": mean_squared_error(y_sl_val, sl_pred),
                "r2": r2_score(y_sl_val, sl_pred),
                "fold": fold,
            }

            results["tp_metrics"].append(tp_metrics)
            results["sl_metrics"].append(sl_metrics)

            # Feature importance (from last fold)
            if fold == tscv.get_n_splits() - 1:
                for name, importance in zip(
                    feature_cols, tp_model.feature_importances_
                ):
                    results["feature_importance"][name] = importance

        results["training_time"] = time.time() - start_time

        # Train final model on all data
        logger.info("🎯 Training final model on all data...")

        final_tp_model = xgb.XGBRegressor(
            n_estimators=250,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_alpha=0.1,
            reg_lambda=1.0,
            random_state=42,
            n_jobs=-1,
        )

        final_sl_model = xgb.XGBRegressor(
            n_estimators=250,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_alpha=0.1,
            reg_lambda=1.0,
            random_state=42,
            n_jobs=-1,
        )

        final_tp_model.fit(X, y_tp)
        final_sl_model.fit(X, y_sl)

        # Save models
        model_version = f"v{datetime.now().strftime('%Y.%m.%d')}"

        with open(self.model_dir / f"tp_predictor_{model_version}.pkl", "wb") as f:
            pickle.dump(final_tp_model, f)

        with open(self.model_dir / f"sl_predictor_{model_version}.pkl", "wb") as f:
            pickle.dump(final_sl_model, f)

        # Save feature names
        with open(self.model_dir / f"feature_names_{model_version}.pkl", "wb") as f:
            pickle.dump(feature_cols, f)

        # Log results
        avg_tp_mae = np.mean([m["mae"] for m in results["tp_metrics"]])
        avg_sl_mae = np.mean([m["mae"] for m in results["sl_metrics"]])

        logger.info(f"✅ Training complete!")
        logger.info(f"📊 Average TP MAE: {avg_tp_mae:.4f}")
        logger.info(f"📊 Average SL MAE: {avg_sl_mae:.4f}")
        logger.info(f"⏱️ Training time: {results['training_time']:.2f}s")
        logger.info(f"💾 Models saved with version {model_version}")

        return results


async def main():
    """Main training function."""

    parser = argparse.ArgumentParser(description="Train enhanced TP/SL models")
    parser.add_argument("--symbol", type=str, default="BTCUSDT", help="Trading symbol")
    parser.add_argument("--days", type=int, default=30, help="Days of historical data")
    parser.add_argument("--retrain", action="store_true", help="Retrain from scratch")
    parser.add_argument("--model-dir", type=str, help="Model directory path")

    args = parser.parse_args()

    # Initialize client
    client = BitgetClient()

    # Collect data
    collector = TPSLDataCollector(client)
    training_data = await collector.collect_historical_data(
        symbol=args.symbol, days=args.days
    )

    if training_data.empty:
        logger.error("❌ No training data collected")
        return

    # Train models
    trainer = TPSLModelTrainer(
        model_dir=Path(args.model_dir) if args.model_dir else None
    )

    results = trainer.train_models(training_data=training_data, retrain=args.retrain)

    # Print summary
    logger.info("\n" + "=" * 60)
    logger.info("TRAINING SUMMARY")
    logger.info("=" * 60)

    tp_metrics = results["tp_metrics"]
    sl_metrics = results["sl_metrics"]

    logger.info(f"\nTP Model Performance:")
    for m in tp_metrics:
        logger.info(f"  Fold {m['fold']}: MAE={m['mae']:.4f}, R²={m['r2']:.3f}")
    logger.info(f"  Average: MAE={np.mean([m['mae'] for m in tp_metrics]):.4f}")

    logger.info(f"\nSL Model Performance:")
    for m in sl_metrics:
        logger.info(f"  Fold {m['fold']}: MAE={m['mae']:.4f}, R²={m['r2']:.3f}")
    logger.info(f"  Average: MAE={np.mean([m['mae'] for m in sl_metrics]):.4f}")

    logger.info(f"\nTop 10 Feature Importance:")
    top_features = sorted(
        results["feature_importance"].items(), key=lambda x: x[1], reverse=True
    )[:10]
    for name, importance in top_features:
        logger.info(f"  {name}: {importance:.4f}")

    logger.info("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
