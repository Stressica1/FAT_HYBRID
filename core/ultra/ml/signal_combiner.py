"""
Machine Learning Signal Combiner
Combines multiple trading signals using ML models for improved predictions
"""

import asyncio
import time
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler, MinMaxScaler
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
import joblib
from decimal import Decimal, getcontext
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import logging
import json
from pathlib import Path

logger = logging.getLogger(__name__)

@dataclass
class SignalFeatures:
    """Features extracted from multiple signals"""
    timestamp: float
    symbol: str

    # Microprice features
    microprice_divergence: float
    microprice_signal_strength: float
    microprice_trend: float

    # Book gradient features
    bid_gradient: float
    ask_gradient: float
    gradient_imbalance: float
    liquidity_score: float
    depth_ratio: float

    # Technical features
    price_momentum: float
    volume_ratio: float
    volatility: float
    rsi: float
    macd: float

    # Market features
    spread_bps: float
    funding_rate: float
    open_interest_change: float

    # Target variable (for training)
    future_return: float = 0.0
    future_direction: int = 0  # 1=LONG, -1=SHORT, 0=NEUTRAL

@dataclass
class CombinedSignal:
    """Combined trading signal with confidence"""
    symbol: str
    timestamp: float
    direction: str  # LONG, SHORT, NEUTRAL
    confidence: float  # 0-1
    ml_probability: Dict[str, float]  # Probabilities for each direction
    feature_importance: Dict[str, float]
    individual_signals: Dict[str, Any]
    model_version: str

class MLSignalCombiner:
    """
    Uses machine learning to combine multiple trading signals
    """

    def __init__(self, model_path: str = "models/signal_combiner"):
        self.model_path = Path(model_path)
        self.model_path.mkdir(parents=True, exist_ok=True)

        # Models to try
        self.models = {
            'random_forest': RandomForestClassifier(
                n_estimators=100,
                max_depth=10,
                random_state=42
            ),
            'gradient_boost': GradientBoostingClassifier(
                n_estimators=100,
                max_depth=5,
                random_state=42
            ),
            'logistic': LogisticRegression(
                random_state=42,
                max_iter=1000
            ),
            'neural_net': MLPClassifier(
                hidden_layer_sizes=(64, 32),
                max_iter=500,
                random_state=42
            )
        }

        self.scalers = {}
        self.trained_models = {}
        self.feature_names = []
        self.best_model_name = None
        self.best_score = 0

        getcontext().prec = 28

    def prepare_features(self, signals: Dict[str, Any]) -> SignalFeatures:
        """
        Prepare features from individual signals

        Args:
            signals: Dictionary of individual signal outputs

        Returns:
            SignalFeatures object
        """
        # Extract microprice features
        microprice = signals.get('microprice', {})
        microprice_metrics = microprice.get('microprice_metrics', {})

        # Extract book gradient features
        gradient = signals.get('gradient', {})
        gradient_metrics = gradient.get('gradient_metrics', {})

        # Extract technical features
        technical = signals.get('technical', {})

        # Extract market features
        market = signals.get('market', {})

        return SignalFeatures(
            timestamp=time.time(),
            symbol=signals.get('symbol', 'UNKNOWN'),

            # Microprice
            microprice_divergence=float(microprice_metrics.get('divergence_bps', 0)),
            microprice_signal_strength=float(microprice_metrics.get('signal_strength', 0)),
            microprice_trend=float(microprice.get('trend', {}).get('momentum', 0)),

            # Book gradient
            bid_gradient=float(gradient_metrics.get('bid_gradient', 0)),
            ask_gradient=float(gradient_metrics.get('ask_gradient', 0)),
            gradient_imbalance=float(gradient_metrics.get('gradient_imbalance', 0)),
            liquidity_score=float(gradient_metrics.get('liquidity_score', 0)),
            depth_ratio=float(gradient_metrics.get('depth_ratio', 0)),

            # Technical
            price_momentum=float(technical.get('momentum', 0)),
            volume_ratio=float(technical.get('volume_ratio', 1)),
            volatility=float(technical.get('volatility', 0)),
            rsi=float(technical.get('rsi', 50)),
            macd=float(technical.get('macd', 0)),

            # Market
            spread_bps=float(market.get('spread_bps', 0)),
            funding_rate=float(market.get('funding_rate', 0)),
            open_interest_change=float(market.get('oi_change_pct', 0))
        )

    def train_models(self, training_data: List[SignalFeatures],
                    test_size: float = 0.2) -> Dict[str, Any]:
        """
        Train ML models on historical data

        Args:
            training_data: List of SignalFeatures with targets
            test_size: Proportion of data for testing

        Returns:
            Training results
        """
        logger.info(f"Training models on {len(training_data)} samples")

        # Convert to DataFrame
        df = pd.DataFrame([asdict(f) for f in training_data])

        # Prepare features and target
        feature_cols = [col for col in df.columns
                       if col not in ['timestamp', 'symbol', 'future_return', 'future_direction']]
        self.feature_names = feature_cols

        X = df[feature_cols].values
        y = df['future_direction'].values

        # Scale features
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)
        self.scalers['standard'] = scaler

        # Split data
        X_train, X_test, y_train, y_test = train_test_split(
            X_scaled, y, test_size=test_size, random_state=42, stratify=y
        )

        # Train each model
        results = {}

        for name, model in self.models.items():
            logger.info(f"Training {name}")

            # Train model
            model.fit(X_train, y_train)

            # Predictions
            y_pred = model.predict(X_test)
            y_proba = model.predict_proba(X_test)

            # Metrics
            accuracy = accuracy_score(y_test, y_pred)
            precision = precision_score(y_test, y_pred, average='weighted', zero_division=0)
            recall = recall_score(y_test, y_pred, average='weighted', zero_division=0)
            f1 = f1_score(y_test, y_pred, average='weighted', zero_division=0)

            # Cross-validation
            cv_scores = cross_val_score(model, X_scaled, y, cv=5, scoring='accuracy')

            results[name] = {
                'accuracy': accuracy,
                'precision': precision,
                'recall': recall,
                'f1_score': f1,
                'cv_mean': cv_scores.mean(),
                'cv_std': cv_scores.std()
            }

            # Track best model
            if cv_scores.mean() > self.best_score:
                self.best_score = cv_scores.mean()
                self.best_model_name = name
                self.trained_models[name] = model

                # Save model
                joblib.dump(model, self.model_path / f"{name}_model.joblib")
                joblib.dump(scaler, self.model_path / "scaler.joblib")

        # Save feature names
        with open(self.model_path / "feature_names.json", 'w') as f:
            json.dump(self.feature_names, f)

        logger.info(f"Best model: {self.best_model_name} with CV score: {self.best_score:.4f}")

        return results

    def predict(self, signals: Dict[str, Any]) -> CombinedSignal:
        """
        Generate combined signal using trained ML model

        Args:
            signals: Dictionary of individual signals

        Returns:
            CombinedSignal with prediction
        """
        if not self.best_model_name or self.best_model_name not in self.trained_models:
            logger.error("No trained model available")
            return self._neutral_signal(signals)

        # Prepare features
        features = self.prepare_features(signals)

        # Convert to array
        feature_array = np.array([[
            features.microprice_divergence,
            features.microprice_signal_strength,
            features.microprice_trend,
            features.bid_gradient,
            features.ask_gradient,
            features.gradient_imbalance,
            features.liquidity_score,
            features.depth_ratio,
            features.price_momentum,
            features.volume_ratio,
            features.volatility,
            features.rsi,
            features.macd,
            features.spread_bps,
            features.funding_rate,
            features.open_interest_change
        ]])

        # Scale features
        scaler = self.scalers.get('standard')
        if scaler:
            feature_array = scaler.transform(feature_array)

        # Predict
        model = self.trained_models[self.best_model_name]
        prediction = model.predict(feature_array)[0]
        probabilities = model.predict_proba(feature_array)[0]

        # Map prediction to direction
        direction_map = {0: 'NEUTRAL', 1: 'LONG', 2: 'SHORT'}
        direction = direction_map.get(prediction, 'NEUTRAL')

        # Calculate confidence
        confidence = max(probabilities)

        # Feature importance
        feature_importance = {}
        if hasattr(model, 'feature_importances_'):
            for i, importance in enumerate(model.feature_importances_):
                if i < len(self.feature_names):
                    feature_importance[self.feature_names[i]] = importance

        return CombinedSignal(
            symbol=features.symbol,
            timestamp=features.timestamp,
            direction=direction,
            confidence=confidence,
            ml_probability={
                'NEUTRAL': float(probabilities[0]),
                'LONG': float(probabilities[1]),
                'SHORT': float(probabilities[2])
            },
            feature_importance=feature_importance,
            individual_signals=signals,
            model_version=self.best_model_name
        )

    def _neutral_signal(self, signals: Dict[str, Any]) -> CombinedSignal:
        """Return neutral signal when no model is available"""
        return CombinedSignal(
            symbol=signals.get('symbol', 'UNKNOWN'),
            timestamp=time.time(),
            direction='NEUTRAL',
            confidence=0.0,
            ml_probability={'NEUTRAL': 1.0, 'LONG': 0.0, 'SHORT': 0.0},
            feature_importance={},
            individual_signals=signals,
            model_version='none'
        )

    def load_models(self) -> bool:
        """Load pre-trained models"""
        try:
            # Load feature names
            with open(self.model_path / "feature_names.json", 'r') as f:
                self.feature_names = json.load(f)

            # Load scaler
            self.scalers['standard'] = joblib.load(self.model_path / "scaler.joblib")

            # Load models
            for name in self.models.keys():
                model_file = self.model_path / f"{name}_model.joblib"
                if model_file.exists():
                    self.trained_models[name] = joblib.load(model_file)
                    if name == 'random_forest':  # Default to random forest
                        self.best_model_name = name

            logger.info(f"Loaded {len(self.trained_models)} models")
            return True

        except Exception as e:
            logger.error(f"Error loading models: {e}")
            return False

    def get_model_performance(self) -> Dict[str, Any]:
        """Get model performance metrics"""
        return {
            'best_model': self.best_model_name,
            'best_score': self.best_score,
            'feature_count': len(self.feature_names),
            'models_trained': list(self.trained_models.keys())
        }


# Integration with main trading system
async def combine_signals_ml(signals: Dict[str, Any]) -> CombinedSignal:
    """
    Combine multiple signals using ML

    Args:
        signals: Dictionary of individual signals

    Returns:
        Combined signal with ML prediction
    """
    combiner = MLSignalCombiner()

    # Try to load pre-trained models
    if not combiner.load_models():
        logger.warning("No pre-trained models found, using neutral signal")
        return combiner._neutral_signal(signals)

    # Generate combined signal
    return combiner.predict(signals)


# Training pipeline
async def train_signal_combiner(historical_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Train the signal combiner on historical data

    Args:
        historical_data: List of historical signal data with outcomes

    Returns:
        Training results
    """
    combiner = MLSignalCombiner()

    # Prepare training data
    training_features = []
    for data in historical_data:
        features = combiner.prepare_features(data['signals'])
        features.future_return = data['future_return']
        features.future_direction = data['future_direction']
        training_features.append(features)

    # Train models
    results = combiner.train_models(training_features)

    # Save results
    with open(combiner.model_path / "training_results.json", 'w') as f:
        json.dump(results, f, indent=2)

    return results
