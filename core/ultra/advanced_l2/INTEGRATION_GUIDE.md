# Advanced L2 Engine - FATDOG Integration Guide

## Overview
The Advanced L2 Trading Engine has been integrated into FATDOG at `src/ultra/advanced_l2/`. This provides peer-reviewed order book analysis methods with leverage-aware position management.

## Quick Integration

### 1. Import in your FATDOG components
```python
from src.ultra.advanced_l2 import (
    AdvancedL2TradingEngine,
    RiskManager,
    TradingRunner,
)
```

### 2. Use with existing FATDOG worker

```python
# In isolated_worker_minimal.py or similar
from src.ultra.advanced_l2 import AdvancedL2TradingEngine

class IsolatedWorker:
    def __init__(self):
        # Initialize Advanced L2 Engine
        self.l2_engine = AdvancedL2TradingEngine(
            account_size=self.account_size,
            max_leverage=3.0,
        )

    async def generate_signals(self, symbol):
        # Generate peer-reviewed signals
        signal = await self.l2_engine.generate_signal(symbol)

        # Use signal for trading
        if signal.confidence > 0.6:
            return {
                "direction": signal.direction,
                "confidence": signal.confidence,
                "position_size": signal.position.quantity if signal.position else 0,
                "leverage": signal.position.leverage if signal.position else 1.0,
                "rationale": signal.rationale,
            }
```

### 3. Risk Management Integration

```python
from src.ultra.advanced_l2 import RiskManager

# Enhanced risk management
risk_manager = RiskManager(
    account_size=50000,
    max_drawdown=0.15,
    max_margin_usage=0.90,
)

# Check before each trade
if risk_manager.can_open_position(symbol, size, leverage):
    # Execute trade
    pass
```

## Key Features Available

### 1. Multi-Level OBI Analysis
- OBI at depths [1, 5, 10, 20]
- Volume-weighted imbalance
- Trade-based OBI with causal metrics

### 2. Hawkes Process Analysis
- Self-exciting behavior detection
- OFI → Returns → OFI feedback loops
- Regime shift detection

### 3. Volatility Regime Switching
- Low volatility: Full signal weight
- High volatility: Reduced weight (flash crash protection)
- Adaptive confidence scaling

### 4. Inventory-Aware Position Sizing
- Optimal leverage calculation
- Liquidation price estimation
- Adverse selection cost modeling

## Signal Structure

```python
@dataclass
class TradeSignal:
    timestamp: float
    symbol: str
    direction: str  # "LONG", "SHORT", "NEUTRAL"
    confidence: float  # [0, 1]

    # Signal components
    obi_score: float  # [-1, 1]
    hawkes_score: float  # [-1, 1]
    regime_adjusted_score: float  # [-1, 1]

    # Position sizing
    position: Optional[LeveragePosition]

    # Risk metrics
    adverse_selection_cost: float
    recommended_exit_time_ms: int
    rationale: str
```

## Performance Optimization

### 1. Latency Targets
- Signal generation: < 100ms
- OBI calculation: < 10ms
- Hawkes analysis: < 20ms

### 2. Memory Management
- Circular buffers for history
- Pre-allocated numpy arrays
- Minimal object creation in hot paths

### 3. Parallel Processing
```python
# Process multiple symbols concurrently
symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
tasks = [engine.generate_signal(s) for s in symbols]
signals = await asyncio.gather(*tasks)
```

## Configuration

### Environment Variables
```bash
# Add to .env
L2_MAX_LEVERAGE=3.0
L2_MIN_CONFIDENCE=0.60
L2_OBI_LEVELS=[1,5,10,20]
L2_VOLATILITY_LOW=0.002
L2_VOLATILITY_HIGH=0.008
```

### Runtime Config
```python
config = {
    "obi": {
        "levels": [1, 5, 10, 20],
        "volume_percentile_filter": 0.25,
    },
    "regime": {
        "volatility_window": 20,
        "volatility_threshold_low": 0.002,
        "volatility_threshold_high": 0.008,
    },
    "leverage": {
        "max_leverage": 3.0,
        "safety_margin": 0.1,
    }
}

engine = AdvancedL2TradingEngine(config=config)
```

## Backtesting Integration

```python
from src.ultra.advanced_l2 import BacktestEngine

# Test your strategy
backtester = BacktestEngine(start_capital=50000)

# Load historical data
historical_data = load_l2_history(symbol, start_date, end_date)

# Run backtest
for snapshot in historical_data:
    signal = engine.analyze_snapshot(snapshot)
    if signal.direction != "NEUTRAL":
        backtester.simulate_trade(
            entry_price=snapshot.mid_price,
            direction=signal.direction,
            confidence=signal.confidence,
            leverage=signal.position.leverage if signal.position else 1.0,
        )

# View results
backtester.print_results(symbol)
```

## Monitoring and Logging

### Signal Quality Tracking
```python
# Track signal performance
engine.get_performance_stats()
# Returns:
# {
#     "signals_generated": 1000,
#     "avg_confidence": 0.75,
#     "avg_fetch_time_ms": 15.2,
#     "avg_analysis_time_ms": 45.8,
# }
```

### Risk Metrics
```python
# Real-time risk monitoring
risk_metrics = risk_manager.get_risk_metrics()
# Includes:
# - Current drawdown
# - Margin usage
# - Liquidation risk
# - Portfolio delta
```

## Best Practices

1. **Always use dry-run mode first**
   ```python
   engine = AdvancedL2TradingEngine(dry_run=True)
   ```

2. **Monitor regime changes**
   ```python
   regime = engine.regime_detector.get_current_state()
   if regime.regime == VolatilityRegime.HIGH:
       # Reduce position sizes
       pass
   ```

3. **Respect risk limits**
   ```python
   if not risk_manager.within_limits():
       # Stop trading
       await emergency_stop()
   ```

4. **Log everything**
   ```python
   logger.info(f"Signal: {signal.direction} {signal.symbol} conf={signal.confidence:.2f}")
   ```

## Integration with Existing FATDOG Components

### Replace Simple Signals
```python
# Old: Basic momentum
if momentum > threshold:
    generate_buy_signal()

# New: Advanced L2 analysis
signal = await l2_engine.generate_signal(symbol)
if signal.confidence > 0.6 and signal.direction == "LONG":
    execute_trade(signal.position)
```

### Enhance Risk Management
```python
# Combine with existing LiveTradingGuard
from src.guards.live_trading_guard import LiveTradingGuard

guard = LiveTradingGuard()
risk_manager = RiskManager()

# Double protection
if guard.can_trade() and risk_manager.within_limits():
    # Execute trade
    pass
```

## Troubleshooting

### Common Issues
1. **High latency**: Reduce OBI levels or optimize network
2. **No signals**: Check confidence threshold and market volatility
3. **Risk breaches**: Verify account size and position sizing

### Debug Mode
```python
import logging
logging.getLogger('src.ultra.advanced_l2').setLevel(logging.DEBUG)
```

## Production Deployment

1. **Infrastructure Requirements**
   - Low-latency data feed
   - Stable API connection
   - Monitoring system

2. **Safety Checks**
   - Circuit breakers active
   - Position limits enforced
   - Real-time monitoring

3. **Performance Monitoring**
   - Signal latency < 100ms
   - Win rate > 55%
   - Max drawdown < 15%

This integration provides FATDOG with institutional-grade trading signals based on peer-reviewed academic research.
