import logging
import json
from datetime import datetime, timedelta
from typing import Dict, List, Tuple
from collections import defaultdict
import statistics

logger = logging.getLogger(__name__)


class ValidationDiagnostics:
    """Analyze validation failures and suggest fixes."""

    def __init__(self):
        self.rejection_log = []
        self.execution_log = []
        self.signal_quality = defaultdict(
            lambda: {"total": 0, "valid": 0, "avg_size": []}
        )

    def record_rejection(
        self,
        symbol: str,
        attempted_size: float,
        attempted_notional: float,
        minimum_required: float,
        reason: str,
        account_id: str = "default",
    ):
        """Log a rejected order."""
        self.rejection_log.append(
            {
                "timestamp": datetime.now().isoformat(),
                "symbol": symbol,
                "attempted_size": attempted_size,
                "attempted_notional": attempted_notional,
                "minimum_required": minimum_required,
                "shortfall_pct": (
                    ((minimum_required - attempted_notional) / minimum_required * 100)
                    if minimum_required > 0
                    else 0
                ),
                "reason": reason,
                "account_id": account_id,
            }
        )

    def record_execution(
        self, symbol: str, size: float, notional: float, account_id: str = "default"
    ):
        """Log a successful order execution."""
        self.execution_log.append(
            {
                "timestamp": datetime.now().isoformat(),
                "symbol": symbol,
                "size": size,
                "notional": notional,
                "account_id": account_id,
            }
        )

        self.signal_quality[symbol]["total"] += 1
        self.signal_quality[symbol]["valid"] += 1
        self.signal_quality[symbol]["avg_size"].append(size)

    def record_signal(
        self, symbol: str, size: float, valid: bool, account_id: str = "default"
    ):
        """Track ML signal quality."""
        key = f"{account_id}:{symbol}"
        if key not in self.signal_quality:
            self.signal_quality[key] = {
                "total": 0,
                "valid": 0,
                "avg_size": [],
                "failures": [],
            }

        self.signal_quality[key]["total"] += 1
        if valid:
            self.signal_quality[key]["valid"] += 1
        else:
            if "failures" not in self.signal_quality[key]:
                self.signal_quality[key]["failures"] = []
            self.signal_quality[key]["failures"].append(size)

        self.signal_quality[key]["avg_size"].append(size)

    def get_rejection_summary(self, hours: int = 24) -> Dict:
        """Get rejection summary for last N hours."""
        cutoff = datetime.now() - timedelta(hours=hours)
        recent = [
            r
            for r in self.rejection_log
            if datetime.fromisoformat(r["timestamp"]) > cutoff
        ]

        if not recent:
            return {"total_rejections": 0, "by_symbol": {}}

        by_symbol = defaultdict(list)
        for r in recent:
            by_symbol[r["symbol"]].append(r)

        summary = {
            "total_rejections": len(recent),
            "by_symbol": {},
            "by_reason": defaultdict(int),
            "avg_shortfall_pct": 0,
        }

        shortfalls = []
        for symbol, rejections in by_symbol.items():
            summary["by_symbol"][symbol] = {
                "count": len(rejections),
                "avg_shortfall_pct": statistics.mean(
                    [r["shortfall_pct"] for r in rejections]
                ),
                "min_attempted_notional": min(
                    [r["attempted_notional"] for r in rejections]
                ),
                "max_attempted_notional": max(
                    [r["attempted_notional"] for r in rejections]
                ),
            }
            shortfalls.extend([r["shortfall_pct"] for r in rejections])
            for r in rejections:
                summary["by_reason"][r["reason"]] += 1

        summary["avg_shortfall_pct"] = statistics.mean(shortfalls) if shortfalls else 0

        return summary

    def get_signal_quality_report(self) -> Dict:
        """Analyze ML signal quality and sizing."""
        report = {"total_symbols": len(self.signal_quality), "symbols": {}}

        for symbol, data in self.signal_quality.items():
            if data["total"] == 0:
                continue

            success_rate = (
                (data["valid"] / data["total"] * 100) if data["total"] > 0 else 0
            )
            sizes = data["avg_size"]

            report["symbols"][symbol] = {
                "total_signals": data["total"],
                "valid_signals": data["valid"],
                "success_rate": f"{success_rate:.1f}%",
                "avg_size": statistics.mean(sizes) if sizes else 0,
                "median_size": statistics.median(sizes) if sizes else 0,
                "stdev_size": statistics.stdev(sizes) if len(sizes) > 1 else 0,
                "min_size": min(sizes) if sizes else 0,
                "max_size": max(sizes) if sizes else 0,
            }

        return report

    def get_recommendations(self) -> List[str]:
        """Generate actionable recommendations."""
        recs = []

        # Check rejection patterns
        summary = self.get_rejection_summary(hours=24)
        if summary["total_rejections"] > 10:
            avg_shortfall = summary["avg_shortfall_pct"]
            recs.append(
                f"HIGH REJECTION RATE: {summary['total_rejections']} rejections in 24h. "
                f"Average shortfall: {avg_shortfall:.1f}%. "
                f"Increase position sizing by {avg_shortfall * 1.2:.1f}% to cover minimums."
            )

        # Check by symbol
        for symbol, stats in summary.get("by_symbol", {}).items():
            if stats["count"] > 5:
                recs.append(
                    f"{symbol}: {stats['count']} rejections. "
                    f"Min attempted: ${stats['min_attempted_notional']:.2f}. "
                    f"Ensure capital allocation >= $10 per signal."
                )

        # Signal quality analysis
        quality = self.get_signal_quality_report()
        low_success = [
            s
            for s, d in quality.get("symbols", {}).items()
            if float(d["success_rate"].rstrip("%")) < 50
        ]

        if low_success:
            recs.append(
                f"LOW SIGNAL QUALITY: {', '.join(low_success)} have <50% success rates. "
                f"Review ML model sizing logic."
            )

        if not recs:
            recs.append("All validations passing. System healthy.")

        return recs

    def export_csv(self, filename: str = "validations.csv") -> bool:
        """Export rejection log to CSV."""
        try:
            import csv

            with open(filename, "w", newline="") as f:
                if self.rejection_log:
                    writer = csv.DictWriter(f, fieldnames=self.rejection_log[0].keys())
                    writer.writeheader()
                    writer.writerows(self.rejection_log)
            logger.info(f"Exported {len(self.rejection_log)} rejections to {filename}")
            return True
        except Exception as e:
            logger.error(f"Export failed: {str(e)}")
            return False

    def print_report(self):
        """Print formatted diagnostic report."""
        logger.info("\n" + "=" * 70)
        logger.info("ORDER VALIDATION DIAGNOSTIC REPORT")
        logger.info("=" * 70)

        # Rejection summary
        summary = self.get_rejection_summary(hours=24)
        logger.info(f"\nREJECTIONS (Last 24h)")
        logger.info(f"   Total: {summary['total_rejections']}")
        logger.info(f"   Average shortfall: {summary['avg_shortfall_pct']:.1f}%")

        if summary["by_symbol"]:
            logger.info(f"\n   By Symbol:")
            for symbol, stats in sorted(summary["by_symbol"].items()):
                logger.info(
                    f"     {symbol}: {stats['count']} rejections, "
                    f"avg shortfall {stats['avg_shortfall_pct']:.1f}%"
                )

        # Signal quality
        quality = self.get_signal_quality_report()
        logger.info(f"\nSIGNAL QUALITY")
        logger.info(f"   Symbols tracked: {quality['total_symbols']}")

        if quality["symbols"]:
            logger.info(f"\n   Symbol Details:")
            for symbol, stats in sorted(quality["symbols"].items()):
                logger.info(f"     {symbol}:")
                logger.info(
                    f"       Total signals: {stats['total_signals']}, "
                    f"Valid: {stats['valid_signals']} ({stats['success_rate']})"
                )
                logger.info(
                    f"       Size stats - Mean: {stats['avg_size']:.6f}, "
                    f"Median: {stats['median_size']:.6f}, "
                    f"Range: {stats['min_size']:.6f}-{stats['max_size']:.6f}"
                )

        # Recommendations
        logger.info(f"\nRECOMMENDATIONS")
        for rec in self.get_recommendations():
            logger.info(f"   {rec}")

        logger.info("\n" + "=" * 70 + "\n")
