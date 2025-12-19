"""
L2 Trap Filter
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class TrapDecision:
    allow: bool
    reason: str


class L2TrapFilter:
    def __init__(self, config: Dict):
        self._cfg = config or {}

    def _f(self, key: str, default: float) -> float:
        try:
            return float(self._cfg.get(key, default))
        except Exception:
            return float(default)

    def should_trade(
        self,
        *,
        direction: str,
        spread_toxicity: float,
        vacuum_risk: float,
        kyles_lambda: float,
        bid_wall_strength: float,
        ask_wall_strength: float,
        absorption_score: float,
        absorption_direction: str,
        spread_compressed: bool,
        momentum_surge: float,
        idle_seconds: float,
        force_after_seconds: float,
        has_open_positions: bool,
    ) -> TrapDecision:
        dir_u = str(direction or "").upper()

        spread_max = self._f("trap_spread_toxicity_max", 0.35)
        vacuum_max = self._f("trap_vacuum_risk_max", 0.60)
        kyles_max = self._f("trap_kyles_lambda_max", 0.75)
        wall_conflict_min = self._f("trap_wall_conflict_min", 0.65)
        both_walls_min = self._f("trap_both_walls_min", 0.70)
        absorption_min = self._f("trap_absorption_min", 0.75)
        surge_spread_compressed_min = self._f("trap_surge_spread_compressed_min", 0.70)
        surge_vacuum_min = self._f("trap_surge_vacuum_min", 0.50)

        relax = 1.0
        if (
            not has_open_positions
            and force_after_seconds > 0
            and idle_seconds >= force_after_seconds
        ):
            relax = min(2.0, self._f("trap_relax_factor", 1.25))

        spread_max = min(1.0, spread_max * relax)
        vacuum_max = min(1.0, vacuum_max * relax)
        kyles_max = min(1.0, kyles_max * relax)

        if spread_toxicity > spread_max:
            return TrapDecision(
                False,
                f"TRAP_SPREAD_TOXIC spread={spread_toxicity:.3f} max={spread_max:.3f}",
            )

        if vacuum_risk > vacuum_max:
            return TrapDecision(
                False, f"TRAP_VACUUM_RISK vac={vacuum_risk:.3f} max={vacuum_max:.3f}"
            )

        if kyles_lambda > kyles_max:
            return TrapDecision(
                False,
                f"TRAP_MARKET_IMPACT kyles={kyles_lambda:.3f} max={kyles_max:.3f}",
            )

        if bid_wall_strength >= both_walls_min and ask_wall_strength >= both_walls_min:
            return TrapDecision(
                False,
                f"TRAP_BOTH_WALLS bid_wall={bid_wall_strength:.2f} ask_wall={ask_wall_strength:.2f}",
            )

        if dir_u == "LONG":
            if ask_wall_strength >= wall_conflict_min and bid_wall_strength < 0.20:
                return TrapDecision(
                    False,
                    f"TRAP_WALL_CONFLICT dir=LONG ask_wall={ask_wall_strength:.2f} bid_wall={bid_wall_strength:.2f}",
                )
            if absorption_score >= absorption_min and str(
                absorption_direction or ""
            ).upper() in ("SELL", "SHORT"):
                return TrapDecision(
                    False,
                    f"TRAP_ABSORPTION_OPPOSE dir=LONG abs={absorption_score:.2f} abs_dir={absorption_direction}",
                )
        elif dir_u == "SHORT":
            if bid_wall_strength >= wall_conflict_min and ask_wall_strength < 0.20:
                return TrapDecision(
                    False,
                    f"TRAP_WALL_CONFLICT dir=SHORT bid_wall={bid_wall_strength:.2f} ask_wall={ask_wall_strength:.2f}",
                )
            if absorption_score >= absorption_min and str(
                absorption_direction or ""
            ).upper() in ("BUY", "LONG"):
                return TrapDecision(
                    False,
                    f"TRAP_ABSORPTION_OPPOSE dir=SHORT abs={absorption_score:.2f} abs_dir={absorption_direction}",
                )

        if (
            spread_compressed
            and momentum_surge >= surge_spread_compressed_min
            and vacuum_risk >= surge_vacuum_min
        ):
            return TrapDecision(
                False,
                f"TRAP_COMPRESSED_SURGE spread_compressed=1 surge={momentum_surge:.2f} vac={vacuum_risk:.2f}",
            )

        return TrapDecision(True, "OK")
