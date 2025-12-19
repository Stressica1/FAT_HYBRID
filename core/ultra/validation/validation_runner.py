#!/usr/bin/env python3
"""
Simple validation runner without Unicode characters
"""
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


import asyncio
import sys
import os

# Add project root to path
sys.path.append(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from src.ultra.validation.validation_framework import TradingValidator


async def run_validation():
    """Run validation without Unicode output."""
    logger.info("=" * 60)
    logger.info("FAT DOG TRADING SYSTEM - VALIDATION FRAMEWORK")
    logger.info("=" * 60)

    validator = TradingValidator()

    try:
        # Run individual validation tests
        logger.info("\nRunning AI Model Validation...")
        ai_results = await validator.validate_ai_models()

        logger.info("Running Signal Validation...")
        signal_results = await validator.validate_signals()

        logger.info("Running Hedge Mode Validation...")
        hedge_results = await validator.validate_hedge_mode()

        logger.info("Running Signal Decay Validation...")
        decay_results = await validator.validate_signal_decay()

        # Combine all results
        all_results = ai_results + signal_results + hedge_results + decay_results

        # Calculate scores
        total_score = sum(r.score for r in all_results) / len(all_results)
        passed_tests = sum(1 for r in all_results if r.passed)
        total_tests = len(all_results)

        logger.info("\n" + "=" * 60)
        logger.info("VALIDATION REPORT")
        logger.info("=" * 60)
        logger.info(f"Overall Score: {total_score:.1f}% (Target: 97%)")
        logger.info(f"Tests Passed: {passed_tests}/{total_tests}")

        if total_score >= 97:
            logger.info("Status: MEETS 97% TARGET")
        else:
            logger.info("Status: BELOW TARGET")

        logger.info("\nComponent Scores:")
        components = {
            "AI Models": ai_results,
            "Signals": signal_results,
            "Hedge Mode": hedge_results,
            "Signal Decay": decay_results,
        }

        for component, results in components.items():
            score = sum(r.score for r in results) / len(results)
            status = "PASS" if score >= 90 else "WARN" if score >= 70 else "FAIL"
            logger.info(f"  [{status}] {component}: {score:.1f}%")

        logger.info("\nDetailed Results:")
        for result in all_results:
            status = "PASS" if result.passed else "FAIL"
            print(
                f"  [{status}] {result.component} - {result.test_name}: {result.score:.1f}%"
            )
            if not result.passed:
                logger.info(f"      -> {result.details}")

        logger.info("=" * 60)

        return {
            "score": total_score,
            "passed": passed_tests,
            "total": total_tests,
            "meets_target": total_score >= 97,
        }

    except Exception as e:
        logger.error(f"\nERROR: Validation failed - {e}")
        import traceback

        traceback.print_exc()
        return None


if __name__ == "__main__":
    result = asyncio.run(run_validation())

    if result:
        logger.info(f"\nValidation completed successfully!")
        logger.info(f"Score: {result['score']:.1f}%")
        if result["meets_target"]:
            logger.info("SUCCESS: System meets 97% effectiveness target!")
        else:
            logger.warning("WARNING: System below 97% effectiveness target")
    else:
        logger.info("FAILED: Validation could not complete")
        sys.exit(1)
