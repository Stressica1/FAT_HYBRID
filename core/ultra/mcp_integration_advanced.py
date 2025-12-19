#!/usr/bin/env python3
"""
MCP Integration Advanced Features - FIXED
Proper mixin implementation with error handling
"""

import logging

from typing import Dict, List, Optional, Any
import time
import asyncio
from datetime import datetime
from collections import defaultdict
import re
import inspect

# Import base MCPIntegration if available
try:
    from .mcp_integration import MCPIntegration
except ImportError as e:

    logger.warning(f"⚠️ MCPIntegration not available: {e}")
    MCPIntegration = None


class MCPIntegrationAdvancedMixin:
    """Advanced features mixin for MCPIntegration"""

    async def enhanced_web_search(
        self,
        query: str,
        research_type: Optional[str] = None,
        max_pages: int = 10,
        delay: float = 2.0,
    ) -> Dict[str, Any]:
        """Enhanced web search with caching - FIXED imports"""
        try:
            import sys
            from pathlib import Path

            scripts_path = Path(__file__).parent.parent.parent / "scripts"
            if str(scripts_path) not in sys.path:
                sys.path.insert(0, str(scripts_path))

            # Safe import with fallback
            try:
                from web_browsing_enhancement import EnhancedWebBrowser, ResearchConfig
            except ImportError:
                try:
                    import importlib.util

                    spec = importlib.util.spec_from_file_location(
                        "web_browsing_enhancement",
                        scripts_path / "web_browsing_enhancement.py",
                    )
                    if spec and spec.loader:
                        web_module = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(web_module)
                        EnhancedWebBrowser = web_module.EnhancedWebBrowser
                        ResearchConfig = web_module.ResearchConfig
                    else:
                        raise ImportError("Could not load web_browsing_enhancement")
                except Exception as import_error:
                    # Fallback response if module not available
                    return {
                        "error": f"Web browsing module not available: {import_error}",
                        "query": query,
                        "fallback": True,
                    }

            if hasattr(self, "debug"):
                self.debug.info(f"🔍 Enhanced search: {query}")

            config = ResearchConfig(
                max_pages=max_pages,
                delay_between_requests=delay,
                research_type=research_type,
            )
            browser = EnhancedWebBrowser()
            results = await browser.research_topic(query, config)

            if hasattr(self, "auto_record_enabled") and self.auto_record_enabled:
                self.auto_record(
                    "web_search",
                    {
                        "query": query,
                        "research_type": research_type,
                        "pages_processed": results.get("total_pages_processed", 0),
                    },
                    ["web_search", "research"],
                )

            if hasattr(self, "debug"):
                self.debug.info(
                    f"✅ Search completed: {results.get('total_pages_processed', 0)} pages"
                )
            return results

        except Exception as e:
            import traceback

            if hasattr(self, "record_error"):
                self.record_error(
                    type(e).__name__,
                    str(e),
                    {"operation": "enhanced_web_search", "query": query},
                    "medium",
                    traceback.format_exc(),
                )
            if hasattr(self, "debug"):
                self.debug.error(f"❌ Web search failed: {e}")
            return {"error": str(e), "query": query}

    def _extract_code_patterns_fast(self, query: str) -> List[str]:
        """Fast code pattern extraction - FIXED regex escaping"""
        # Pre-compiled patterns for speed (properly escaped)
        if not hasattr(self, "_pattern_cache"):
            self._pattern_cache = [
                re.compile(
                    r"\b(class|def|if|for|while|try|except|import|from)\b", re.I
                ),
                re.compile(r"\b(async|await|lambda|yield)\b", re.I),
                re.compile(r"\b(function|const|let|var|=>)\b", re.I),
                re.compile(r"\b(public|private|protected|static)\b", re.I),
                re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|FROM|WHERE)\b", re.I),
                re.compile(r"\b\d+\.\d+\.\d+"),  # Version pattern
                re.compile(r"\b[A-Z][a-zA-Z]*Exception\b"),  # Exception pattern
                re.compile(r"\b[A-Z][a-zA-Z]*Error\b"),  # Error pattern
            ]

        found = set()
        for pattern in self._pattern_cache:
            matches = pattern.findall(query)
            found.update(matches)

        return list(found)

    def _analyze_quality_fast(self, patterns: List[str]) -> Dict[str, Any]:
        """Fast quality analysis - FIXED to handle empty patterns"""
        # Convert to set for O(1) lookups
        pattern_set = set(patterns) if patterns else set()

        factors = {
            "complexity_indicators": sum(
                1 for p in ["if", "for", "while", "try"] if p in pattern_set
            ),
            "async_usage": sum(1 for p in ["async", "await"] if p in pattern_set),
            "oop_practices": sum(
                1
                for p in ["class", "public", "private", "protected"]
                if p in pattern_set
            ),
            "error_handling": sum(
                1
                for p in patterns
                if p and ("Exception" in p or "Error" in p or p in ["try", "except"])
            ),
            "modularity": sum(
                1 for p in ["def", "function", "lambda"] if p in pattern_set
            ),
            "data_operations": sum(
                1 for p in ["SELECT", "INSERT", "UPDATE", "DELETE"] if p in pattern_set
            ),
            "modern_syntax": sum(1 for p in ["=>", "const", "let"] if p in pattern_set),
        }

        # Fast quality calculation with bounds checking
        quality_score = (
            factors["error_handling"] * 15
            + factors["modularity"] * 12
            + factors["async_usage"] * 10
            + factors["oop_practices"] * 8
            - factors["complexity_indicators"] * 3
        )

        factors["overall_quality_score"] = max(0, min(100, quality_score))
        return factors

    def get_memory_stats(self) -> Dict[str, Any]:
        """Get memory statistics - FIXED with proper attribute checks"""
        stats = {
            "total_entries": len(getattr(self, "memory_store", {})),
            "available": getattr(self, "memory_available", False),
            "auto_record_enabled": getattr(self, "auto_record_enabled", False),
            "auto_recorded_count": getattr(self, "auto_record_counter", 0),
        }

        # Add file stats if available
        if hasattr(self, "memory_file"):
            stats.update(
                {
                    "memory_file": str(self.memory_file),
                    "memory_file_exists": self.memory_file.exists(),
                    "memory_file_size": (
                        self.memory_file.stat().st_size
                        if self.memory_file.exists()
                        else 0
                    ),
                }
            )

        # Count auto-recorded entries
        if hasattr(self, "memory_store"):
            stats["auto_recorded_entries"] = sum(
                1
                for v in self.memory_store.values()
                if v.get("metadata", {}).get("auto_recorded", False)
            )

        return stats


# Proper mixin integration
if MCPIntegration is not None:
    # Use proper method binding for mixin
    import types

    for name in dir(MCPIntegrationAdvancedMixin):
        if not name.startswith("_"):
            attr = getattr(MCPIntegrationAdvancedMixin, name)
            if callable(attr):
                # Bind method properly to the class
                setattr(MCPIntegration, name, attr)

    # Also add as a proper mixin class for inheritance
    class MCPIntegrationWithAdvanced(MCPIntegration, MCPIntegrationAdvancedMixin):
        """Combined MCPIntegration with advanced features"""

        pass

else:
    # Standalone class if base not available
    class MCPIntegrationWithAdvanced(MCPIntegrationAdvancedMixin):
        """Standalone advanced features"""

        pass


# Batch operations - FIXED to remove self references
class BatchOperations:
    """Batch operations for improved efficiency"""

    @staticmethod
    async def batch_github_operations(
        mcp_instance, operations: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Execute multiple GitHub operations concurrently"""
        tasks = []
        for op in operations:
            op_type = op.get("type")
            if op_type == "create_repo":
                tasks.append(mcp_instance.create_github_repo(**op.get("params", {})))
            elif op_type == "create_issue":
                tasks.append(mcp_instance.create_github_issue(**op.get("params", {})))
            elif op_type == "search_code":
                tasks.append(mcp_instance.search_github_code(**op.get("params", {})))

        return await asyncio.gather(*tasks, return_exceptions=True)

    @staticmethod
    def batch_store_memory(mcp_instance, entries: List[Dict[str, Any]]) -> List[bool]:
        """Store multiple memory entries efficiently"""
        results = []
        for entry in entries:
            result = mcp_instance.store_memory(
                entry.get("key"), entry.get("value"), entry.get("metadata")
            )
            results.append(result)

        # Single save at the end
        mcp_instance._save_memory()
        return results

    @staticmethod
    def batch_retrieve_memory(mcp_instance, keys: List[str]) -> Dict[str, Any]:
        """Retrieve multiple memory entries efficiently"""
        return {key: mcp_instance.retrieve_memory(key) for key in keys}


# Export the combined class
__all__ = [
    "MCPIntegrationAdvancedMixin",
    "MCPIntegrationWithAdvanced",
    "BatchOperations",
]
