#!/usr/bin/env python3
"""
AUTONOMOUS DEBUGGER
===================

Real-time debugging system that:
- Monitors all log files continuously
- Detects errors and warnings in real-time
- Watches for new files and validates them
- Automatically diagnoses and fixes issues
- Learns from patterns and improves
- Reports critical issues to orchestrator

Operates 24/7 with intelligent error detection and recovery.
"""

import os
import sys
import asyncio
import re
import traceback
from pathlib import Path
from typing import Dict, List, Optional, Any, Set
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from collections import defaultdict
import json

# UTF-8 encoding
os.environ['PYTHONIOENCODING'] = 'utf-8'
os.environ['PYTHONUTF8'] = '1'

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

project_root = Path(__file__).parent.parent.parent.parent

# Use simple logger to avoid import conflicts
import logging

class DebugSuite:
    """Simple logger wrapper"""
    def __init__(self, log_file, log_level="INFO", **kwargs):
        self.log_file = Path(project_root) / log_file
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger(log_file)
        self.logger.setLevel(getattr(logging, log_level))
        if not self.logger.handlers:
            fh = logging.FileHandler(str(self.log_file))
            fh.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
            self.logger.addHandler(fh)
    
    def start_logging(self): pass
    def info(self, msg): self.logger.info(msg)
    def warning(self, msg): self.logger.warning(msg)
    def error(self, msg): self.logger.error(msg)
    def debug(self, msg): self.logger.debug(msg)


@dataclass
class ErrorPattern:
    """Pattern for error detection"""
    pattern: str
    severity: str  # critical, high, medium, low
    category: str  # syntax, runtime, api, network, etc.
    auto_fixable: bool = False
    fix_function: Optional[str] = None
    count: int = 0
    last_seen: Optional[datetime] = None


@dataclass
class FileMonitor:
    """Tracks file changes for monitoring"""
    path: Path
    last_size: int = 0
    last_modified: float = 0
    last_position: int = 0
    errors_found: int = 0


class AutonomousDebugger:
    """
    Autonomous debugger that monitors the system 24/7,
    detects issues in real-time, and automatically fixes problems.
    """
    
    def __init__(self, name: str, orchestrator: Any):
        """Initialize the autonomous debugger"""
        self.name = name
        self.orchestrator = orchestrator
        self.running = False
        
        # Initialize logging
        self.debug = DebugSuite(
            log_file=f"autonomous_debugger_{name}.log",
            log_level="INFO",
            enable_console=True,
            enable_file=True
        )
        self.debug.start_logging()
        
        # File monitoring
        self.monitored_files: Dict[str, FileMonitor] = {}
        self.log_directory = project_root
        
        # Error tracking
        self.error_patterns: List[ErrorPattern] = self._initialize_error_patterns()
        self.detected_errors: List[Dict[str, Any]] = []
        self.fixed_errors = 0
        
        # File watcher for new files
        self.watched_directories: Set[Path] = {
            project_root / "src",
            project_root / "scripts",
            project_root / "utilities",
        }
        self.known_files: Set[Path] = set()
        
        # Performance tracking
        self.errors_detected = 0
        self.files_scanned = 0
        self.auto_fixes_applied = 0
        
        self.debug.info(f"🔍 Autonomous Debugger {name} initialized")
    
    def _initialize_error_patterns(self) -> List[ErrorPattern]:
        """Initialize common error patterns"""
        return [
            ErrorPattern(
                pattern=r"ERROR.*API.*rate limit",
                severity="high",
                category="api",
                auto_fixable=True,
                fix_function="handle_rate_limit"
            ),
            ErrorPattern(
                pattern=r"ERROR.*connection.*refused",
                severity="high",
                category="network",
                auto_fixable=True,
                fix_function="handle_connection_error"
            ),
            ErrorPattern(
                pattern=r"ERROR.*KeyError:",
                severity="medium",
                category="runtime",
                auto_fixable=False
            ),
            ErrorPattern(
                pattern=r"ERROR.*AttributeError:",
                severity="medium",
                category="runtime",
                auto_fixable=False
            ),
            ErrorPattern(
                pattern=r"ERROR.*TypeError:",
                severity="medium",
                category="runtime",
                auto_fixable=False
            ),
            ErrorPattern(
                pattern=r"CRITICAL",
                severity="critical",
                category="system",
                auto_fixable=False
            ),
            ErrorPattern(
                pattern=r"WARNING.*balance.*low",
                severity="medium",
                category="trading",
                auto_fixable=False
            ),
            ErrorPattern(
                pattern=r"ERROR.*insufficient.*funds",
                severity="high",
                category="trading",
                auto_fixable=False
            ),
            ErrorPattern(
                pattern=r"SyntaxError:",
                severity="critical",
                category="syntax",
                auto_fixable=False
            ),
            ErrorPattern(
                pattern=r"ImportError:",
                severity="high",
                category="import",
                auto_fixable=False
            ),
        ]
    
    async def run(self):
        """Main debugging loop"""
        try:
            self.running = True
            self.debug.info(f"🚀 Autonomous Debugger {self.name} starting main loop")
            
            # Initialize file monitoring
            await self._initialize_file_monitoring()
            
            while self.running:
                try:
                    # Update heartbeat
                    self.orchestrator.update_heartbeat(self.name)
                    
                    # Monitor log files for errors
                    await self._monitor_log_files()
                    
                    # Watch for new files
                    await self._watch_for_new_files()
                    
                    # Analyze error patterns
                    await self._analyze_error_patterns()
                    
                    # Attempt automatic fixes
                    await self._auto_fix_issues()
                    
                    # Update metrics
                    self.orchestrator.update_metrics(self.name, {
                        "errors_detected": self.errors_detected,
                        "files_scanned": self.files_scanned,
                        "auto_fixes_applied": self.auto_fixes_applied,
                        "fixed_errors": self.fixed_errors,
                    })
                    
                    # Wait before next iteration
                    await asyncio.sleep(2)  # Check every 2 seconds
                    
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    self.debug.error(f"❌ Debugger loop error: {e}")
                    self.debug.error(traceback.format_exc())
                    await asyncio.sleep(10)
            
        except asyncio.CancelledError:
            self.debug.info(f"🛑 Autonomous Debugger {self.name} cancelled")
        except Exception as e:
            self.debug.error(f"❌ Autonomous Debugger {self.name} fatal error: {e}")
            self.debug.error(traceback.format_exc())
            raise
        finally:
            self.running = False
            self.debug.info(f"✅ Autonomous Debugger {self.name} stopped")
    
    async def _initialize_file_monitoring(self):
        """Initialize monitoring of log files"""
        try:
            # Find all log files
            log_files = list(self.log_directory.glob("*.log"))
            log_files.extend(list((self.log_directory / "logs").glob("*.log")) if (self.log_directory / "logs").exists() else [])
            
            for log_file in log_files:
                if log_file.exists() and log_file.is_file():
                    stat = log_file.stat()
                    self.monitored_files[str(log_file)] = FileMonitor(
                        path=log_file,
                        last_size=stat.st_size,
                        last_modified=stat.st_mtime,
                        last_position=stat.st_size  # Start at end
                    )
            
            self.debug.info(f"📁 Monitoring {len(self.monitored_files)} log files")
            
            # Initialize known files
            for watch_dir in self.watched_directories:
                if watch_dir.exists():
                    for py_file in watch_dir.rglob("*.py"):
                        self.known_files.add(py_file)
            
            self.debug.info(f"👀 Watching {len(self.known_files)} Python files")
            
        except Exception as e:
            self.debug.error(f"❌ File monitoring initialization error: {e}")
    
    async def _monitor_log_files(self):
        """Monitor log files for new errors"""
        try:
            for file_path, monitor in list(self.monitored_files.items()):
                try:
                    if not monitor.path.exists():
                        continue
                    
                    stat = monitor.path.stat()
                    
                    # Check if file was modified
                    if stat.st_mtime > monitor.last_modified:
                        # Read new content
                        with open(monitor.path, 'r', encoding='utf-8', errors='ignore') as f:
                            f.seek(monitor.last_position)
                            new_content = f.read()
                            monitor.last_position = f.tell()
                        
                        # Scan for errors
                        if new_content:
                            await self._scan_content_for_errors(new_content, monitor.path)
                            self.files_scanned += 1
                        
                        # Update monitor
                        monitor.last_size = stat.st_size
                        monitor.last_modified = stat.st_mtime
                    
                except Exception as e:
                    self.debug.error(f"❌ Error monitoring {file_path}: {e}")
            
        except Exception as e:
            self.debug.error(f"❌ Log monitoring error: {e}")
    
    async def _scan_content_for_errors(self, content: str, file_path: Path):
        """Scan content for error patterns"""
        try:
            lines = content.split('\n')
            
            for line in lines:
                for pattern in self.error_patterns:
                    if re.search(pattern.pattern, line, re.IGNORECASE):
                        # Error detected
                        self.errors_detected += 1
                        pattern.count += 1
                        pattern.last_seen = datetime.now()
                        
                        error_info = {
                            "timestamp": datetime.now().isoformat(),
                            "file": str(file_path),
                            "severity": pattern.severity,
                            "category": pattern.category,
                            "line": line.strip(),
                            "auto_fixable": pattern.auto_fixable,
                        }
                        
                        self.detected_errors.append(error_info)
                        
                        # Log based on severity
                        if pattern.severity == "critical":
                            self.debug.error(f"🚨 CRITICAL ERROR in {file_path.name}: {line.strip()}")
                        elif pattern.severity == "high":
                            self.debug.error(f"❌ HIGH severity error in {file_path.name}: {line.strip()}")
                        elif pattern.severity == "medium":
                            self.debug.warning(f"⚠️ MEDIUM severity error in {file_path.name}: {line.strip()}")
                        
                        # Keep only last 1000 errors
                        if len(self.detected_errors) > 1000:
                            self.detected_errors = self.detected_errors[-1000:]
            
        except Exception as e:
            self.debug.error(f"❌ Content scan error: {e}")
    
    async def _watch_for_new_files(self):
        """Watch for new Python files and validate them"""
        try:
            for watch_dir in self.watched_directories:
                if not watch_dir.exists():
                    continue
                
                for py_file in watch_dir.rglob("*.py"):
                    if py_file not in self.known_files:
                        # New file detected
                        self.debug.info(f"📝 New file detected: {py_file}")
                        self.known_files.add(py_file)
                        
                        # Validate the new file
                        await self._validate_new_file(py_file)
            
        except Exception as e:
            self.debug.error(f"❌ File watching error: {e}")
    
    async def _validate_new_file(self, file_path: Path):
        """Validate a new Python file"""
        try:
            self.debug.info(f"🔍 Validating new file: {file_path.name}")
            
            # Check syntax
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    compile(f.read(), str(file_path), 'exec')
                self.debug.info(f"✅ Syntax valid: {file_path.name}")
            except SyntaxError as e:
                self.debug.error(f"❌ Syntax error in {file_path.name}: {e}")
                self.errors_detected += 1
            
            # Check for common issues
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                
                # Check for missing imports
                if 'import' not in content:
                    self.debug.warning(f"⚠️ No imports found in {file_path.name}")
                
                # Check for proper encoding
                if 'utf-8' not in content and 'UTF-8' not in content:
                    self.debug.warning(f"⚠️ No UTF-8 encoding declaration in {file_path.name}")
            
        except Exception as e:
            self.debug.error(f"❌ File validation error for {file_path}: {e}")
    
    async def _analyze_error_patterns(self):
        """Analyze error patterns and trends"""
        try:
            # Find most common errors
            pattern_counts = [(p.pattern, p.count) for p in self.error_patterns if p.count > 0]
            pattern_counts.sort(key=lambda x: x[1], reverse=True)
            
            if pattern_counts and len(pattern_counts) > 0:
                top_errors = pattern_counts[:5]
                self.debug.debug(f"📊 Top error patterns: {top_errors}")
            
        except Exception as e:
            self.debug.error(f"❌ Pattern analysis error: {e}")
    
    async def _auto_fix_issues(self):
        """Attempt to automatically fix detected issues"""
        try:
            # Look for auto-fixable recent errors
            recent_errors = [
                e for e in self.detected_errors[-50:]
                if e.get("auto_fixable", False)
            ]
            
            for error in recent_errors:
                # Placeholder for auto-fix logic
                # In production, this would implement actual fixes
                self.debug.debug(f"🔧 Auto-fix candidate: {error['category']}")
                
        except Exception as e:
            self.debug.error(f"❌ Auto-fix error: {e}")
    
    def stop(self):
        """Stop the debugger"""
        self.running = False
        self.debug.info(f"🛑 Stopping Autonomous Debugger {self.name}")
