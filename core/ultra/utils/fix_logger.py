#!/usr/bin/env python3
"""
FATDOG Fix Logger - Auto-documents errors and fixes globally
============================================================
Usage:
    from src.ultra.utils.fix_logger import log_fix, FixSeverity

    log_fix(
        severity=FixSeverity.CRITICAL,
        symptom="System runs but no trades execute",
        root_cause="Paper trading hijacks live mode",
        fix_applied="Added explicit shutdown_paper_trading() call",
        files_modified=["core/FATDOG.py:580-590"],
        prevention_rule="RULE-001: Simulation modes MUST have explicit teardown"
    )
"""

import os
import json
import logging
from pathlib import Path
from datetime import datetime
from enum import Enum
from typing import List, Optional
from dataclasses import dataclass, asdict

logger = logging.getLogger(__name__)

# Get project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
FIXES_LOG_PATH = PROJECT_ROOT / "docs" / "ERRORS_AND_FIXES.md"
FIXES_JSON_PATH = PROJECT_ROOT / "docs" / "errors_registry.json"


class FixSeverity(Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


@dataclass
class FixEntry:
    """Structured fix entry for documentation"""
    error_id: str
    date: str
    severity: str
    symptom: str
    root_cause: str
    fix_applied: str
    files_modified: List[str]
    prevention_rule: str
    verification: str

    def to_markdown(self) -> str:
        """Convert to markdown table format"""
        return f"""
### {self.error_id}: {self.symptom[:50]}...
| Field | Value |
|-------|-------|
| **Date** | {self.date} |
| **Severity** | {self.severity} |
| **Symptom** | {self.symptom} |
| **Root Cause** | {self.root_cause} |
| **Fix Applied** | {self.fix_applied} |
| **Files Modified** | {', '.join(self.files_modified)} |
| **Prevention Rule** | {self.prevention_rule} |
| **Verification** | {self.verification} |

---
"""


def _get_next_error_id() -> str:
    """Get next sequential error ID from registry"""
    if FIXES_JSON_PATH.exists():
        try:
            with open(FIXES_JSON_PATH, 'r') as f:
                registry = json.load(f)
                last_id = registry.get('last_error_id', 0)
                return f"ERR-{last_id + 1:04d}"
        except Exception:
            pass
    return "ERR-0001"


def _update_registry(entry: FixEntry):
    """Update the JSON registry with new entry"""
    registry = {"last_error_id": 0, "entries": []}

    if FIXES_JSON_PATH.exists():
        try:
            with open(FIXES_JSON_PATH, 'r') as f:
                registry = json.load(f)
        except Exception:
            pass

    # Extract ID number
    id_num = int(entry.error_id.split('-')[1])
    registry['last_error_id'] = max(registry.get('last_error_id', 0), id_num)
    registry['entries'].append(asdict(entry))

    FIXES_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(FIXES_JSON_PATH, 'w') as f:
        json.dump(registry, f, indent=2)


def log_fix(
    severity: FixSeverity,
    symptom: str,
    root_cause: str,
    fix_applied: str,
    files_modified: List[str],
    prevention_rule: str,
    verification: str = "Manual testing required",
    error_id: Optional[str] = None
) -> str:
    """
    Log a fix to the global error documentation.

    Args:
        severity: FixSeverity enum (CRITICAL, HIGH, MEDIUM, LOW)
        symptom: What the user/system observed
        root_cause: Technical reason for the error
        fix_applied: Code changes made
        files_modified: List of "file:lines" modified
        prevention_rule: How to prevent this class of error forever
        verification: How to confirm the fix works
        error_id: Optional override for error ID

    Returns:
        The error ID assigned to this fix
    """
    if error_id is None:
        error_id = _get_next_error_id()

    entry = FixEntry(
        error_id=error_id,
        date=datetime.now().strftime("%Y-%m-%d"),
        severity=severity.value,
        symptom=symptom,
        root_cause=root_cause,
        fix_applied=fix_applied,
        files_modified=files_modified,
        prevention_rule=prevention_rule,
        verification=verification
    )

    # Update JSON registry
    try:
        _update_registry(entry)
    except Exception as e:
        logger.warning(f"Failed to update JSON registry: {e}")

    # Log to console
    logger.info(f"📋 Fix documented: {error_id} - {symptom[:50]}...")

    # Also print for visibility
    print(f"\n{'='*60}")
    print(f"📋 FIX DOCUMENTED: {error_id}")
    print(f"   Severity: {severity.value}")
    print(f"   Symptom: {symptom[:80]}...")
    print(f"   Prevention: {prevention_rule}")
    print(f"{'='*60}\n")

    return error_id


def get_all_fixes() -> List[dict]:
    """Retrieve all documented fixes from registry"""
    if FIXES_JSON_PATH.exists():
        try:
            with open(FIXES_JSON_PATH, 'r') as f:
                registry = json.load(f)
                return registry.get('entries', [])
        except Exception:
            pass
    return []


def get_prevention_rules() -> List[str]:
    """Extract all prevention rules from documented fixes"""
    fixes = get_all_fixes()
    return list(set(f.get('prevention_rule', '') for f in fixes if f.get('prevention_rule')))


# Auto-check decorator for prevention rules
def enforce_prevention_rules(func):
    """Decorator that logs when a function might violate prevention rules"""
    import functools

    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except Exception as e:
            # Check if this matches a known pattern
            error_str = str(e).lower()
            if 'session' in error_str and 'closed' in error_str:
                logger.error(f"⚠️ PREVENTION RULE VIOLATION: RULE-003 - Session not validated. Error: {e}")
            elif 'api' in error_str and ('key' in error_str or 'auth' in error_str):
                logger.error(f"⚠️ PREVENTION RULE VIOLATION: RULE-004 - API credentials not pre-validated. Error: {e}")
            elif 'timeout' in error_str:
                logger.error(f"⚠️ PREVENTION RULE VIOLATION: RULE-002 - Missing timeout on async operation. Error: {e}")
            raise

    return wrapper


# Quick-log helper for common patterns
def log_critical_fix(symptom: str, root_cause: str, fix: str, files: List[str], rule: str):
    """Shorthand for logging CRITICAL fixes"""
    return log_fix(FixSeverity.CRITICAL, symptom, root_cause, fix, files, rule)


def log_high_fix(symptom: str, root_cause: str, fix: str, files: List[str], rule: str):
    """Shorthand for logging HIGH severity fixes"""
    return log_fix(FixSeverity.HIGH, symptom, root_cause, fix, files, rule)


if __name__ == "__main__":
    # Test the logger
    log_fix(
        severity=FixSeverity.HIGH,
        symptom="Test error for demonstration",
        root_cause="Testing the fix logger system",
        fix_applied="No fix needed - this is a test",
        files_modified=["src/ultra/utils/fix_logger.py:1-100"],
        prevention_rule="RULE-TEST: Always test new utilities before deployment",
        verification="Run this file directly to see output"
    )
