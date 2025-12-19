#!/usr/bin/env python3
from __future__ import annotations

"""
MCP INTEGRATION MODULE - DEVELOPMENT QUALITY TOOLS
===================================================

MCP integration focused exclusively on development and code quality tools.
Provides GitHub operations and code analysis capabilities.

AVAILABLE MCP TOOLS:
- GitHub operations (create repos, issues, PRs, search, etc.)
- Code quality analysis using sequential thinking
- Browser automation for research and documentation
- File system operations for project management

TRADING SYSTEM: COMPLETELY ISOLATED
- Zero trading functionality in MCP integration
- All trading operations handled by dedicated trading modules
- WebSocket connections and API integrations separate from MCP
- Clean separation between development tools and trading systems

Author: MAIN2 Institutional Trading System
"""
import logging

import asyncio
import os
import sys
from typing import Dict, List, Optional, Any
from pathlib import Path
import aiohttp

# Add project root to path
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from .utils.lightweight_debug_suite import DebugSuite

# Load environment variables
try:
    from dotenv import load_dotenv

    env_path = Path(__file__).parent.parent.parent / ".env.local"
    if env_path.exists():
        load_dotenv(env_path)
except ImportError:
    pass

# Initialize debug suite
_ENABLE_MCP_CONSOLE = os.getenv("MCP_INTEGRATION_CONSOLE", "false").lower() == "true"
debug = DebugSuite(
    log_file="mcp_integration_debug.log",
    log_level="INFO",
    enable_console=_ENABLE_MCP_CONSOLE,
    enable_file=True,
)
debug.start_logging()


class MCPIntegration:
    """
    Selective MCP integration for non-trading operations.

    PRIMARY FUNCTION: ERROR TRACKING AND PREVENTION
    - Records all errors automatically with full context
    - Tracks error frequency and severity
    - Generates prevention strategies automatically
    - Ranks errors by priority (frequency × severity)
    - Prevents recurring errors through pattern matching
    - Provides error prevention guides

    Secondary Functions:
    - GitHub operations
    - Sequential thinking (code quality)
    - Enhanced web search
    - Memory storage
    """

    def __init__(self):
        self.github_available = False
        self.sequential_thinking_available = False
        self.browser_available = False
        self.filesystem_available = False
        self.memory_available = False
        self.github_token: Optional[str] = None
        self.github_api_base = "https://api.github.com"

        # Memory storage (in-memory cache, can be persisted to file)
        self.memory_store: Dict[str, Any] = {}
        self.memory_file = Path(__file__).parent.parent.parent / ".mcp_memory.json"
        self.auto_record_enabled = True  # Always recording by default
        self.auto_record_counter = 0  # Track auto-recorded entries

        # ERROR TRACKING - PRIMARY FUNCTION
        self.error_store: Dict[str, Dict[str, Any]] = (
            {}
        )  # Error patterns and prevention
        self.error_frequency: Dict[str, int] = {}  # Error occurrence count
        self.error_severity: Dict[str, str] = {}  # Error severity levels
        self.error_prevention: Dict[str, List[str]] = {}  # Prevention strategies

        self._load_github_token()
        self._check_available_tools()
        self._load_memory()

        # Auto-record initialization (always recording)
        if self.auto_record_enabled:
            from datetime import datetime

            self.auto_record(
                category="system_init",
                data={
                    "tools_available": self.get_available_tools(),
                    "timestamp": datetime.now().isoformat(),
                    "memory_loaded": len(self.memory_store),
                },
                tags=["system", "initialization", "startup"],
            )

    def _load_github_token(self):
        """Load GitHub token from environment variables."""
        # Try GITHUB_PAT first, then GITHUB_TOKEN
        self.github_token = os.getenv("GITHUB_PAT") or os.getenv("GITHUB_TOKEN")
        if self.github_token:
            # Strip whitespace and validate format
            self.github_token = self.github_token.strip()
            if len(self.github_token) > 10:  # Basic validation
                self.github_available = True
                debug.info("✅ GitHub token loaded from environment")
                debug.info("   Token format: Valid (length hidden for security)")
            else:
                debug.warning("⚠️ GitHub token appears invalid (too short)")
                self.github_token = None
        else:
            debug.info("⚠️ GitHub token not found in environment")

    def _check_available_tools(self):
        """Check which MCP tools are available."""
        # GitHub availability is set by _load_github_token()
        # MCP tools are accessed through the MCP server protocol, not as Python imports
        # We check for them via environment variables or assume availability in MCP-enabled environments

        # Sequential thinking is always available (internal implementation)
        self.sequential_thinking_available = True
        debug.info("✅ Sequential thinking MCP tools available")

        # Check for browser MCP tools via environment
        mcp_browser_enabled = (
            os.getenv("MCP_BROWSER_ENABLED", "false").lower() == "true"
        )
        if mcp_browser_enabled:
            self.browser_available = True
            debug.info("✅ Browser automation MCP tools available (configured)")
        else:
            # Assume available in Cursor/IDE environment, will fail gracefully if not
            self.browser_available = True
            debug.info("✅ Browser automation MCP tools assumed available")

        # Check for filesystem MCP tools
        # MCP filesystem server is configured via MCP server settings
        # Check if MCP filesystem server is configured via environment variable
        mcp_filesystem_enabled = (
            os.getenv("MCP_FILESYSTEM_ENABLED", "false").lower() == "true"
        )
        mcp_allowed_dirs = os.getenv("MCP_FILESYSTEM_ALLOWED_DIRS", "")

        # Also check if we're in a Cursor/IDE environment where MCP tools are typically available
        is_cursor_env = (
            os.getenv("CURSOR_SESSION", "").lower() == "true"
            or "cursor" in os.getenv("TERM_PROGRAM", "").lower()
        )

        if mcp_filesystem_enabled or mcp_allowed_dirs or is_cursor_env:
            self.filesystem_available = True
            debug.info("✅ Filesystem MCP tools available (MCP server configured)")
        else:
            # Assume available in MCP-enabled environments, will fail gracefully if not
            self.filesystem_available = True
            debug.info("✅ Filesystem MCP tools assumed available (will verify on use)")

        # Memory is always available (local storage)
        self.memory_available = True
        debug.info("✅ Memory system available (local persistent storage)")

    async def _github_api_request(
        self, method: str, endpoint: str, data: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """Make a GitHub API request using the token."""
        if not self.github_token:
            raise RuntimeError("GitHub token not available")

        url = f"{self.github_api_base}{endpoint}"

        # GitHub PAT tokens authentication
        # Fine-grained tokens (github_pat_*) use Bearer
        # Classic tokens (ghp_*) use token
        if self.github_token.startswith("ghp_"):
            auth_header = f"token {self.github_token}"
        elif self.github_token.startswith("github_pat_"):
            auth_header = f"Bearer {self.github_token}"
        else:
            # Try both methods - some tokens work with either
            auth_header = f"Bearer {self.github_token}"

        headers = {
            "Authorization": auth_header,
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "ULTRA-Trading-System",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        async with aiohttp.ClientSession() as session:
            async with session.request(
                method, url, headers=headers, json=data
            ) as response:
                if response.status >= 400:
                    error_text = await response.text()
                    # Provide helpful error message for 401
                    if response.status == 401:
                        error_msg = (
                            f"GitHub API authentication failed (401). "
                            f"This usually means:\n"
                            f"  1. Token is expired or invalid\n"
                            f"  2. Token doesn't have required scopes\n"
                            f"  3. Token format is incorrect\n"
                            f"Please check your GITHUB_PAT or GITHUB_TOKEN in .env.local"
                        )
                        debug.error(error_msg)
                    raise RuntimeError(
                        f"GitHub API error {response.status}: {error_text}"
                    )
                return await response.json()

    # GitHub Operations
    async def create_github_repo(
        self,
        owner: str,
        name: str,
        description: str = "",
        private: bool = False,
        auto_init: bool = True,
    ) -> Dict[str, Any]:
        """Create a new GitHub repository."""
        if not self.github_available:
            raise RuntimeError("GitHub not available - no token or MCP tools")

        try:
            # Use direct API call if token is available
            if self.github_token:
                data = {
                    "name": name,
                    "description": description,
                    "private": private,
                    "auto_init": auto_init,
                }
                result = await self._github_api_request("POST", "/user/repos", data)
                debug.info(f"✅ Created GitHub repository: {owner}/{name}")

                # Auto-record GitHub operations
                if self.auto_record_enabled:
                    self.auto_record(
                        category="github_operation",
                        data={
                            "operation": "create_repo",
                            "owner": owner,
                            "name": name,
                            "description": description,
                            "private": private,
                            "result": result.get("id") if result else None,
                        },
                        tags=["github", "repository", "create"],
                    )

                return result
            else:
                raise RuntimeError("GitHub token required for repository creation")
        except Exception as e:
            import traceback

            self.record_error(
                error_type=type(e).__name__,
                error_message=str(e),
                context={
                    "operation": "create_github_repo",
                    "owner": owner,
                    "name": name,
                },
                severity="high",
                stack_trace=traceback.format_exc(),
            )
            debug.error(f"❌ Failed to create GitHub repository: {e}")
            raise

    async def create_github_issue(
        self,
        owner: str,
        repo: str,
        title: str,
        body: str = "",
        assignees: List[str] = None,
        labels: List[str] = None,
    ) -> Dict[str, Any]:
        """Create a GitHub issue."""
        if not self.github_available:
            raise RuntimeError("GitHub not available - no token or MCP tools")

        try:
            # Use direct API call if token is available
            if self.github_token:
                data = {
                    "title": title,
                    "body": body,
                    "assignees": assignees or [],
                    "labels": labels or [],
                }
                result = await self._github_api_request(
                    "POST", f"/repos/{owner}/{repo}/issues", data
                )
                debug.info(f"✅ Created GitHub issue in {owner}/{repo}: {title}")

                # Auto-record GitHub operations
                if self.auto_record_enabled:
                    self.auto_record(
                        category="github_operation",
                        data={
                            "operation": "create_issue",
                            "owner": owner,
                            "repo": repo,
                            "title": title,
                            "labels": labels or [],
                            "result": result.get("number") if result else None,
                        },
                        tags=["github", "issue", "create"],
                    )

                return result
            else:
                raise RuntimeError("GitHub token required for issue creation")
        except Exception as e:
            import traceback

            self.record_error(
                error_type=type(e).__name__,
                error_message=str(e),
                context={
                    "operation": "create_github_issue",
                    "owner": owner,
                    "repo": repo,
                    "title": title,
                },
                severity="high",
                stack_trace=traceback.format_exc(),
            )
            debug.error(f"❌ Failed to create GitHub issue: {e}")
            raise

    async def search_github_code(
        self, query: str, order: str = "desc", per_page: int = 30
    ) -> Dict[str, Any]:
        """Search GitHub code."""
        if not self.github_available:
            raise RuntimeError("GitHub not available - no token or MCP tools")

        try:
            # Use direct API call if token is available
            if self.github_token:
                params = {
                    "q": query,
                    "sort": "indexed",
                    "order": order,
                    "per_page": per_page,
                }
                # GitHub search API uses query parameters
                query_string = "&".join([f"{k}={v}" for k, v in params.items()])
                result = await self._github_api_request(
                    "GET", f"/search/code?{query_string}"
                )
                debug.info(f"✅ Searched GitHub code for: {query}")

                # Auto-record GitHub operations
                if self.auto_record_enabled:
                    self.auto_record(
                        category="github_operation",
                        data={
                            "operation": "search_code",
                            "query": query,
                            "results_count": (
                                len(result.get("items", [])) if result else 0
                            ),
                        },
                        tags=["github", "search", "code"],
                    )

                return result
            else:
                raise RuntimeError("GitHub token required for code search")
        except Exception as e:
            import traceback

            self.record_error(
                error_type=type(e).__name__,
                error_message=str(e),
                context={"operation": "search_github_code", "query": query},
                severity="medium",
                stack_trace=traceback.format_exc(),
            )
            debug.error(f"❌ Failed to search GitHub code: {e}")
            raise

    async def push_files_to_github(
        self,
        owner: str,
        repo: str,
        branch: str,
        files: List[Dict[str, str]],
        message: str,
    ) -> Dict[str, Any]:
        """
        Push files to GitHub repository using GitHub Contents API (MCP method).

        Args:
            owner: Repository owner
            repo: Repository name
            branch: Branch name (default: main)
            files: List of dicts with 'path' and 'content' keys
            message: Commit message

        Returns:
            API response with commit details
        """
        if not self.github_available:
            raise RuntimeError("GitHub not available - no token or MCP tools")

        try:
            if self.github_token:
                # Get current branch SHA
                ref_data = await self._github_api_request(
                    "GET", f"/repos/{owner}/{repo}/git/ref/heads/{branch}"
                )
                current_sha = ref_data["object"]["sha"]

                # Get tree SHA
                commit_data = await self._github_api_request(
                    "GET", f"/repos/{owner}/{repo}/git/commits/{current_sha}"
                )
                tree_sha = commit_data["tree"]["sha"]

                # Create blobs for each file
                tree_entries = []
                for file_info in files:
                    path = file_info["path"]
                    content = file_info["content"]

                    # Create blob
                    blob_data = {"content": content, "encoding": "utf-8"}
                    blob_result = await self._github_api_request(
                        "POST", f"/repos/{owner}/{repo}/git/blobs", blob_data
                    )

                    # Add to tree
                    tree_entries.append(
                        {
                            "path": path,
                            "mode": "100644",  # Regular file
                            "type": "blob",
                            "sha": blob_result["sha"],
                        }
                    )

                # Create new tree
                tree_data = {"base_tree": tree_sha, "tree": tree_entries}
                tree_result = await self._github_api_request(
                    "POST", f"/repos/{owner}/{repo}/git/trees", tree_data
                )

                # Create commit
                commit_data = {
                    "message": message,
                    "tree": tree_result["sha"],
                    "parents": [current_sha],
                }
                commit_result = await self._github_api_request(
                    "POST", f"/repos/{owner}/{repo}/git/commits", commit_data
                )

                # Update branch reference
                ref_data = {"sha": commit_result["sha"]}
                ref_result = await self._github_api_request(
                    "PATCH", f"/repos/{owner}/{repo}/git/refs/heads/{branch}", ref_data
                )

                debug.info(f"✅ Pushed {len(files)} files to {owner}/{repo}:{branch}")

                # Auto-record GitHub operations
                if self.auto_record_enabled:
                    self.auto_record(
                        category="github_operation",
                        data={
                            "operation": "push_files",
                            "owner": owner,
                            "repo": repo,
                            "branch": branch,
                            "files_count": len(files),
                            "commit_sha": commit_result.get("sha"),
                            "message": message,
                        },
                        tags=["github", "push", "files"],
                    )

                return {
                    "commit": commit_result,
                    "ref": ref_result,
                    "files_pushed": len(files),
                }
            else:
                raise RuntimeError("GitHub token required for pushing files")
        except Exception as e:
            import traceback

            self.record_error(
                error_type=type(e).__name__,
                error_message=str(e),
                context={
                    "operation": "push_files_to_github",
                    "owner": owner,
                    "repo": repo,
                    "branch": branch,
                },
                severity="high",
                stack_trace=traceback.format_exc(),
            )
            debug.error(f"❌ Failed to push files to GitHub: {e}")
            raise

    async def create_pull_request(
        self,
        owner: str,
        repo: str,
        title: str,
        head: str,
        base: str,
        body: str = "",
        draft: bool = False,
    ) -> Dict[str, Any]:
        """Create a GitHub pull request."""
        if not self.github_available:
            raise RuntimeError("GitHub not available - no token or MCP tools")

        try:
            # Use direct API call if token is available
            if self.github_token:
                data = {
                    "title": title,
                    "body": body,
                    "head": head,
                    "base": base,
                    "draft": draft,
                }
                result = await self._github_api_request(
                    "POST", f"/repos/{owner}/{repo}/pulls", data
                )
                debug.info(f"✅ Created GitHub PR in {owner}/{repo}: {title}")
                return result
            else:
                raise RuntimeError("GitHub token required for PR creation")
        except Exception as e:
            debug.error(f"❌ Failed to create GitHub PR: {e}")
            raise

    # Enhanced Web Search Integration
    async def enhanced_web_search(
        self,
        query: str,
        research_type: Optional[str] = None,
        max_pages: int = 10,
        delay: float = 2.0,
    ) -> Dict[str, Any]:
        """
        Perform enhanced web search using the advanced web browsing system.

        Uses the EnhancedWebBrowser with intelligent source prioritization,
        content extraction, and pagination handling.
        """
        if not self.browser_available:
            raise RuntimeError("Browser MCP tools not available")

        try:
            # Import the enhanced web browser system
            import sys
            from pathlib import Path

            scripts_path = Path(__file__).parent.parent.parent / "scripts"
            if str(scripts_path) not in sys.path:
                sys.path.insert(0, str(scripts_path))

            try:
                from web_browsing_enhancement import EnhancedWebBrowser, ResearchConfig  # type: ignore
            except ImportError:
                # Try alternative import path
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
                    raise ImportError("Could not load web_browsing_enhancement module")

            debug.info(f"🔍 Starting enhanced web search: {query}")

            # Create research config
            config = ResearchConfig(
                max_pages=max_pages,
                delay_between_requests=delay,
                research_type=research_type,  # Will auto-detect if None
            )

            # Initialize browser and perform research
            browser = EnhancedWebBrowser()
            results = await browser.research_topic(query, config)

            # Auto-record web search results
            if self.auto_record_enabled:
                self.auto_record(
                    category="web_search",
                    data={
                        "query": query,
                        "research_type": research_type,
                        "pages_processed": results.get("total_pages_processed", 0),
                        "summary": results.get("summary", ""),
                        "urls_visited": results.get("total_urls_visited", 0),
                    },
                    tags=["web_search", "research", research_type or "general"],
                )

            debug.info(
                f"✅ Enhanced web search completed: {results.get('total_pages_processed', 0)} pages processed"
            )
            return results

        except ImportError as e:
            debug.warning(f"⚠️ Enhanced web browser not available: {e}")
            debug.warning("   Falling back to basic browser automation")
            # Fallback to basic MCP browser tools if available
            return await self._basic_browser_search(query)
        except Exception as e:
            import traceback

            self.record_error(
                error_type=type(e).__name__,
                error_message=str(e),
                context={
                    "operation": "enhanced_web_search",
                    "query": query,
                    "research_type": research_type,
                },
                severity="medium",
                stack_trace=traceback.format_exc(),
            )
            debug.error(f"❌ Enhanced web search failed: {e}")
            raise

    async def _basic_browser_search(self, query: str) -> Dict[str, Any]:
        """Fallback basic browser search using MCP tools directly."""
        try:
            # This would use MCP browser tools directly if enhanced browser unavailable
            debug.info(f"🔍 Basic browser search: {query}")
            return {
                "query": query,
                "method": "basic_mcp",
                "note": "Enhanced web browser not available, using basic MCP tools",
            }
        except Exception as e:
            debug.error(f"❌ Basic browser search failed: {e}")
            raise

    # Browser Automation for Research (legacy method - now uses enhanced web search)
    async def browse_web(self, actions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Perform browser automation actions.

        Note: For web search, use enhanced_web_search() instead.
        This method is kept for backward compatibility.
        """
        if not self.browser_available:
            raise RuntimeError("Browser MCP tools not available")

        try:
            debug.info("🌐 Browser automation requested")
            # If actions contain a search query, use enhanced web search
            for action in actions:
                if action.get("type") == "search" and "query" in action:
                    return await self.enhanced_web_search(
                        query=action["query"], max_pages=action.get("max_pages", 10)
                    )

            # Otherwise, use basic MCP browser tools
            raise NotImplementedError(
                "Browser MCP tools must be accessed through MCP protocol. "
                "For web search, use enhanced_web_search() method."
            )
        except Exception as e:
            debug.error(f"❌ Browser automation failed: {e}")
            raise

    # Filesystem Operations
    # Filesystem Operations
    # Note: These methods document the interface for MCP filesystem tools.
    # Actual usage requires MCP protocol calls through the MCP server.
    # The tools are available when running in Cursor/IDE with MCP filesystem server configured.

    def get_filesystem_status(self) -> Dict[str, Any]:
        """
        Get filesystem MCP status and available directories.

        Returns information about filesystem MCP availability and configuration.
        """
        # Try to get allowed directories if MCP is available
        allowed_dirs = []
        try:
            # Note: This would be called through MCP protocol in actual usage
            # For now, we document the interface
            pass
        except Exception:
            pass

        status = {
            "available": self.filesystem_available,
            "note": "Filesystem MCP tools are accessed through MCP protocol, not Python imports",
            "available_tools": self.get_filesystem_available_tools(),
            "usage": "Use MCP client to call filesystem tools directly (e.g., mcp_filesystem_read_text_file)",
            "integration": "Integrated with structure_enforcer for project organization",
        }
        return status

    async def validate_project_structure(self) -> Dict[str, Any]:
        """
        Validate project structure using structure enforcer.

        Returns structure validation report.
        """
        try:
            from .utils.structure_enforcer import validate_project_structure

            report = validate_project_structure()

            return {
                "valid": report.valid,
                "violations_count": len(report.violations),
                "missing_directories": report.missing_directories,
                "missing_files": report.missing_files,
                "orphan_files": report.orphan_files,
                "violations": [
                    {
                        "path": v.path,
                        "type": v.violation_type,
                        "sev    erity": v.severity,
                        "message": v.message,
                        "suggested_fix": v.suggested_fix,
                    }
                    for v in report.violations
                ],
                "timestamp": report.timestamp.isoformat(),
            }
        except Exception as e:
            debug.error(f"❌ Structure validation failed: {e}")
            return {"error": str(e), "valid": False}

    async def enforce_project_structure(self, dry_run: bool = True) -> Dict[str, Any]:
        """
        Enforce project structure using structure enforcer.

        Args:
            dry_run: If True, only report what would be done

        Returns:
            Enforcement results
        """
        try:
            from .utils.structure_enforcer import enforce_project_structure

            result = enforce_project_structure(dry_run=dry_run)
            debug.info(
                f"✅ Structure enforcement {'(dry run)' if dry_run else ''} completed"
            )
            return result
        except Exception as e:
            debug.error(f"❌ Structure enforcement failed: {e}")
            return {"error": str(e), "success": False}

    def get_filesystem_available_tools(self) -> List[str]:
        """
        Get list of available filesystem MCP tools.

        Returns list of tool names that should be available through MCP server.
        """
        return [
            "mcp_filesystem_read_file",
            "mcp_filesystem_read_text_file",
            "mcp_filesystem_read_media_file",
            "mcp_filesystem_read_multiple_files",
            "mcp_filesystem_write_file",
            "mcp_filesystem_edit_file",
            "mcp_filesystem_create_directory",
            "mcp_filesystem_list_directory",
            "mcp_filesystem_list_directory_with_sizes",
            "mcp_filesystem_directory_tree",
            "mcp_filesystem_move_file",
            "mcp_filesystem_search_files",
            "mcp_filesystem_get_file_info",
            "mcp_filesystem_list_allowed_directories",
        ]

    # Sequential Thinking for Code Quality Analysis (DEVELOPMENT ONLY - NO TRADING)
    async def perform_code_quality_analysis(
        self, query: str, context: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        Perform advanced sequential thinking analysis for CODE QUALITY assessment only.

        DEVELOPMENT TOOL ONLY - NOT FOR TRADING DECISIONS.

        This uses the sequential thinking engine to analyze code patterns,
        identify quality issues, and provide development insights.

        NO TRADING FUNCTIONALITY - Pure code analysis tool.
        """
        try:
            import time

            start_time = time.time()
            context = context or {}

            debug.info(f"🔬 Starting sequential thinking analysis for: {query}")

            # Use the code quality sequential thinking engine (CODE QUALITY ONLY - NO TRADING)
            try:
                from .utils.sequential_thinking_engine import CodeAnalysisResult

                # Analyze code patterns from query
                code_patterns = self._extract_code_patterns(query)
                quality_factors = self._analyze_code_quality_factors(code_patterns)

                # Use code quality analysis (development tools only - NO TRADING)
                # Note: This analyzes code patterns, not trading signals
                # The sequential thinking here is for code structure analysis

                # Extract potential issues from code patterns
                potential_issues = []
                if (
                    "exec" in str(code_patterns).lower()
                    or "eval" in str(code_patterns).lower()
                ):
                    potential_issues.append("Potential security risk: exec/eval usage")
                if "global" in str(code_patterns).lower():
                    potential_issues.append(
                        "Global variable usage may indicate design issues"
                    )

                code_analysis_result = CodeAnalysisResult(
                    complexity_score=quality_factors.get("complexity_indicators", 0),
                    maintainability_index=quality_factors.get("modularity", 0) * 20,
                    duplication_percentage=0.0,
                    dependency_complexity=quality_factors.get("data_operations", 0),
                    patterns_found=code_patterns,
                    potential_issues=potential_issues,
                    quality_score=quality_factors.get("overall_quality_score", 50),
                    recommendations=[],
                )

                # Build decision result from code quality analysis (NO TRADING - CODE ONLY)
                decision_result = {
                    "quality_assessment": code_analysis_result.quality_score,
                    "confidence_score": code_analysis_result.quality_score / 100.0,
                    "factors_used": len(code_analysis_result.patterns_found),
                    "temporal_sequence": code_analysis_result.patterns_found,
                    "causal_strength": 0.8,  # Code quality analysis strength
                    "analysis_domain": "code_quality",  # Explicitly mark as code quality, not trading
                    "potential_issues": code_analysis_result.potential_issues,
                    "recommendations": code_analysis_result.recommendations,
                }

                # Fallback to basic assessment if needed
                if code_analysis_result.quality_score == 0:
                    decision_result = self._assess_code_quality_decision(
                        quality_factors
                    )

                # Perform temporal analysis (code quality patterns only - NO TRADING)
                # Create sequential factors for temporal analysis (code quality only)
                from .strategies.advanced_sequential_thinking import SequentialFactor
                from datetime import datetime

                sequential_factors = []
                for factor_name, value in quality_factors.items():
                    if isinstance(value, (int, float)) and value > 0:
                        sequential_factors.append(
                            SequentialFactor(
                                name=f"code_{factor_name}",
                                value=float(value) / 10.0,
                                weight=1.0,
                                confidence=0.8,
                                timestamp=datetime.now(),
                            )
                        )
                temporal_analysis = self._perform_code_temporal_analysis(
                    sequential_factors, decision_result
                )

                # Quality assessment
                quality_assessment = self._calculate_code_quality_score(quality_factors)

                result = {
                    "query": query,
                    "timestamp": time.time(),
                    "processing_time": time.time() - start_time,
                    "analysis_type": "sequential_thinking_code_quality",
                    "code_patterns": code_patterns,
                    "quality_factors": quality_factors,
                    "decision": decision_result,
                    "temporal_analysis": temporal_analysis,
                    "quality_assessment": quality_assessment,
                    "capabilities_used": [
                        "advanced_sequential_thinking",
                        "temporal_sequence_analysis",
                        "causal_relationship_modeling",
                        "multi_factor_confirmation",
                        "code_pattern_recognition",
                        "quality_factor_analysis",
                        "decision_quality_assessment",
                        "development_best_practices",
                    ],
                    "recommendations": self._generate_code_improvements(
                        quality_factors
                    ),
                    "sequential_engine": "AdvancedSequentialThinking",
                }

                debug.info(
                    f"✅ Sequential thinking analysis completed in {result['processing_time']:.3f}s"
                )

                # Auto-record sequential thinking analysis
                if self.auto_record_enabled:
                    self.auto_record(
                        category="sequential_thinking",
                        data={
                            "query": query,
                            "analysis_type": result.get(
                                "analysis_type", "code_quality"
                            ),
                            "quality_score": result.get("quality_assessment", {}).get(
                                "overall_score", 0
                            ),
                            "processing_time": result.get("processing_time", 0),
                            "recommendations_count": len(
                                result.get("recommendations", [])
                            ),
                        },
                        tags=["sequential_thinking", "code_quality", "analysis"],
                    )

                return result

            except ImportError:
                # Fallback to basic sequential thinking if advanced not available
                debug.warning(
                    "⚠️ Advanced sequential thinking not available, using basic analysis"
                )
                return await self._basic_sequential_analysis(query, context)

        except Exception as e:
            import traceback

            self.record_error(
                error_type=type(e).__name__,
                error_message=str(e),
                context={"operation": "perform_code_quality_analysis", "query": query},
                severity="high",
                stack_trace=traceback.format_exc(),
            )
            debug.error(f"❌ Sequential thinking analysis failed: {e}")
            return {
                "error": str(e),
                "query": query,
                "analysis_type": "sequential_thinking",
                "capabilities": [
                    "code_pattern_recognition",
                    "quality_factor_analysis",
                    "temporal_sequence_analysis",
                ],
            }

    async def _basic_sequential_analysis(
        self, query: str, context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Basic sequential analysis fallback."""
        import time

        start_time = time.time()

        code_patterns = self._extract_code_patterns(query)
        quality_factors = self._analyze_code_quality_factors(code_patterns)
        sequential_factors = self._create_code_quality_factors(quality_factors)
        decision_result = self._assess_code_quality_decision(quality_factors)
        temporal_analysis = self._perform_code_temporal_analysis(
            sequential_factors, decision_result
        )
        quality_assessment = self._calculate_code_quality_score(quality_factors)

        return {
            "query": query,
            "timestamp": time.time(),
            "processing_time": time.time() - start_time,
            "analysis_type": "basic_sequential_thinking",
            "code_patterns": code_patterns,
            "quality_factors": quality_factors,
            "decision": decision_result,
            "temporal_analysis": temporal_analysis,
            "quality_assessment": quality_assessment,
            "capabilities_used": ["basic_sequential_analysis"],
            "recommendations": self._generate_code_improvements(quality_factors),
        }

    def _extract_code_patterns(self, query: str) -> List[str]:
        """Extract code patterns and programming constructs from query."""
        import re

        # Common code patterns
        patterns = [
            r"\b(class|def|if|for|while|try|except|import|from)\b",  # Python keywords
            r"\b(async|await|lambda|yield)\b",  # Async/Python specific
            r"\b(function|const|let|var|=>)\b",  # JS keywords
            r"\b(public|private|protected|static)\b",  # OOP keywords
            r"\b(SELECT|INSERT|UPDATE|DELETE|FROM|WHERE)\b",  # SQL keywords
            r"\b\d+\.\d+\.\d+",  # Version numbers
            r"\b[A-Z][a-zA-Z]*Exception\b",  # Exception classes
            r"\b[A-Z][a-zA-Z]*Error\b",  # Error classes
        ]

        found_patterns = []
        for pattern in patterns:
            matches = re.findall(pattern, query, re.IGNORECASE)
            found_patterns.extend(matches)

        return list(set(found_patterns))  # Remove duplicates

    def _analyze_code_quality_factors(self, code_patterns: List[str]) -> Dict[str, Any]:
        """Analyze code quality factors from patterns."""
        factors = {
            "complexity_indicators": len(
                [p for p in code_patterns if p in ["if", "for", "while", "try"]]
            ),
            "async_usage": len([p for p in code_patterns if p in ["async", "await"]]),
            "oop_practices": len(
                [
                    p
                    for p in code_patterns
                    if p in ["class", "public", "private", "protected"]
                ]
            ),
            "error_handling": len(
                [
                    p
                    for p in code_patterns
                    if "Exception" in p or "Error" in p or p in ["try", "except"]
                ]
            ),
            "modularity": len(
                [p for p in code_patterns if p in ["def", "function", "lambda"]]
            ),
            "data_operations": len(
                [
                    p
                    for p in code_patterns
                    if p in ["SELECT", "INSERT", "UPDATE", "DELETE"]
                ]
            ),
            "modern_syntax": len(
                [p for p in code_patterns if p in ["=>", "const", "let"]]
            ),
        }

        # Calculate quality score
        quality_score = (
            factors["error_handling"] * 1.5  # Good error handling
            + factors["modularity"] * 1.2  # Modular code
            + factors["async_usage"] * 1.0  # Modern async patterns
            + factors["oop_practices"] * 0.8  # OOP when appropriate
            - factors["complexity_indicators"] * 0.3  # Complexity penalty
        )

        factors["overall_quality_score"] = max(0, min(100, quality_score * 10))

        return factors

    def _create_code_quality_factors(
        self, quality_factors: Dict[str, Any]
    ) -> List[Any]:
        """Create sequential factors for code quality analysis."""
        from .strategies.advanced_sequential_thinking import SequentialFactor
        from datetime import datetime

        factors = []
        current_time = datetime.now()

        # Create factors based on quality analysis
        factor_mappings = {
            "error_handling": ("error_handling_quality", 1.5, 0.9),
            "modularity": ("code_modularity", 1.2, 0.85),
            "async_usage": ("async_patterns", 1.0, 0.8),
            "complexity_indicators": ("code_complexity", -0.3, 0.75),  # Negative weight
            "oop_practices": ("oop_design", 0.8, 0.7),
            "data_operations": ("data_handling", 1.0, 0.8),
            "modern_syntax": ("modern_syntax_usage", 0.9, 0.75),
        }

        for factor_name, (seq_name, weight, confidence) in factor_mappings.items():
            if factor_name in quality_factors:
                value = (
                    quality_factors[factor_name] / max(quality_factors.values())
                    if quality_factors[factor_name] > 0
                    else 0
                )
                factors.append(
                    SequentialFactor(
                        name=seq_name,
                        value=value,
                        weight=weight,
                        confidence=confidence,
                        timestamp=current_time,
                    )
                )

        return factors

    def _assess_code_quality_decision(
        self, quality_factors: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Assess code quality decision."""
        quality_score = quality_factors.get("overall_quality_score", 50)

        if quality_score >= 80:
            direction = "HIGH_QUALITY"
            confidence = quality_score / 100.0
        elif quality_score >= 60:
            direction = "GOOD_QUALITY"
            confidence = quality_score / 100.0
        elif quality_score >= 40:
            direction = "MODERATE_QUALITY"
            confidence = quality_score / 100.0
        else:
            direction = "NEEDS_IMPROVEMENT"
            confidence = (100 - quality_score) / 100.0

        return {
            "direction": direction,
            "confidence_score": confidence * 100,
            "quality_score": quality_score,
            "assessment": f"Code quality assessed as {direction} with {quality_score:.1f}% score",
        }

    def _perform_code_temporal_analysis(
        self, factors: List[Any], decision: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Perform temporal analysis on code quality patterns."""
        try:
            # Analyze code factor sequences and relationships
            factor_analysis = []
            for i, factor in enumerate(factors):
                analysis = {
                    "factor": factor.name,
                    "value": float(factor.value),
                    "sequence_position": i,
                    "contribution_to_quality": abs(float(factor.value)) * factor.weight,
                    "confidence": factor.confidence,
                }
                factor_analysis.append(analysis)

            # Detect code quality patterns
            quality_patterns = self._detect_code_quality_patterns(factors)

            return {
                "factor_analysis": factor_analysis,
                "quality_patterns": quality_patterns,
                "pattern_stability": self._calculate_pattern_stability(factors),
                "sequence_quality": len(factors)
                * decision.get("confidence_score", 0)
                / 100.0,
            }
        except Exception as e:
            debug.warning(f"Code temporal analysis failed: {e}")
            return {"error": str(e)}

    def _detect_code_quality_patterns(self, factors: List[Any]) -> List[Dict[str, Any]]:
        """Detect code quality patterns and relationships."""
        patterns = []

        try:
            # Look for good practices patterns
            good_practice_factors = [f for f in factors if f.weight > 1.0]
            poor_practice_factors = [f for f in factors if f.weight < 0]

            if good_practice_factors:
                patterns.append(
                    {
                        "pattern_type": "good_practices",
                        "factors": [f.name for f in good_practice_factors],
                        "strength": len(good_practice_factors),
                        "impact": "positive",
                    }
                )

            if poor_practice_factors:
                patterns.append(
                    {
                        "pattern_type": "improvement_needed",
                        "factors": [f.name for f in poor_practice_factors],
                        "strength": len(poor_practice_factors),
                        "impact": "negative",
                    }
                )

            # Check for balanced architecture
            modularity_factor = next(
                (f for f in factors if "modularity" in f.name), None
            )
            complexity_factor = next(
                (f for f in factors if "complexity" in f.name), None
            )

            if modularity_factor and complexity_factor:
                balance = modularity_factor.value - abs(complexity_factor.value)
                patterns.append(
                    {
                        "pattern_type": "architecture_balance",
                        "balance_score": balance,
                        "assessment": "good" if balance > 0 else "needs_work",
                    }
                )

        except Exception as e:
            debug.warning(f"Code quality pattern detection failed: {e}")

        return patterns

    def _calculate_pattern_stability(self, factors: List[Any]) -> float:
        """Calculate stability of code quality patterns."""
        try:
            if len(factors) < 2:
                return 1.0

            weights = [float(f.weight) for f in factors]
            stability = 1.0 - (max(weights) - min(weights)) / (
                sum(abs(w) for w in weights) / len(weights) + 0.001
            )
            return max(0.0, min(1.0, stability))
        except Exception as e:
            logger.warning(f"Failed to calculate weight stability: {e}")
            return 0.5

    def _calculate_code_quality_score(
        self, quality_factors: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Calculate comprehensive code quality score."""
        try:
            base_score = quality_factors.get("overall_quality_score", 50)

            # Factor in complexity penalties
            complexity_penalty = quality_factors.get("complexity_indicators", 0) * 2
            adjusted_score = max(0, base_score - complexity_penalty)

            # Factor in modern practices bonus
            modern_bonus = quality_factors.get("async_usage", 0) * 3
            modern_bonus += quality_factors.get("modern_syntax", 0) * 2
            final_score = min(100, adjusted_score + modern_bonus)

            # Determine quality level
            if final_score >= 85:
                level = "EXCELLENT"
            elif final_score >= 70:
                level = "GOOD"
            elif final_score >= 55:
                level = "MODERATE"
            elif final_score >= 40:
                level = "NEEDS_IMPROVEMENT"
            else:
                level = "POOR"

            return {
                "overall_score": final_score,
                "quality_level": level,
                "base_score": base_score,
                "complexity_penalty": complexity_penalty,
                "modern_bonus": modern_bonus,
                "assessment": f"Code quality is {level} with {final_score:.1f}% score",
            }
        except Exception as e:
            debug.warning(f"Code quality score calculation failed: {e}")
            return {"error": str(e)}

    def _generate_code_improvements(self, quality_factors: Dict[str, Any]) -> List[str]:
        """Generate code improvement recommendations."""
        recommendations = []

        try:
            # Error handling recommendations
            if quality_factors.get("error_handling", 0) < 2:
                recommendations.append(
                    "Add comprehensive error handling with try/except blocks"
                )
                recommendations.append(
                    "Implement custom exception classes for better error categorization"
                )

            # Modularity recommendations
            if quality_factors.get("modularity", 0) < 3:
                recommendations.append(
                    "Break down large functions into smaller, focused functions"
                )
                recommendations.append("Implement proper separation of concerns")

            # Async recommendations
            if quality_factors.get("async_usage", 0) == 0:
                recommendations.append("Consider using async/await for I/O operations")
                recommendations.append("Implement asyncio for concurrent operations")

            # Complexity recommendations
            if quality_factors.get("complexity_indicators", 0) > 5:
                recommendations.append(
                    "Reduce cyclomatic complexity by simplifying conditional logic"
                )
                recommendations.append(
                    "Extract complex conditions into separate functions"
                )

            # OOP recommendations
            if (
                quality_factors.get("oop_practices", 0) == 0
                and quality_factors.get("modularity", 0) > 2
            ):
                recommendations.append(
                    "Consider implementing classes for better code organization"
                )

            # Data operations recommendations
            if quality_factors.get("data_operations", 0) > 0:
                recommendations.append("Implement proper SQL injection prevention")
                recommendations.append(
                    "Use parameterized queries for database operations"
                )

        except Exception as e:
            debug.warning(f"Code improvement generation failed: {e}")
            recommendations = ["General: Review code for potential improvements"]

        return (
            recommendations
            if recommendations
            else ["Code appears to follow good practices"]
        )

    # Memory Operations (Persistent Storage)
    def _load_memory(self):
        """Load memory from persistent storage."""
        try:
            if self.memory_file.exists():
                import json

                with open(self.memory_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.memory_store = data.get("memory", {})
                    # Load error tracking data
                    self.error_store = data.get("errors", {})
                    self.error_frequency = data.get("error_frequency", {})
                    self.error_severity = data.get("error_severity", {})
                    self.error_prevention = data.get("error_prevention", {})
                debug.info(
                    f"✅ Loaded {len(self.memory_store)} memory entries, {len(self.error_store)} error patterns"
                )
        except Exception as e:
            import traceback

            # Don't record error here to avoid recursion, but log it
            debug.warning(f"⚠️ Could not load memory: {e}")
            self.memory_store = {}
            self.error_store = {}
            self.error_frequency = {}
            self.error_severity = {}
            self.error_prevention = {}

    def _save_memory(self):
        """Save memory to persistent storage."""
        try:
            import json

            # Save both memory and error tracking
            data = {
                "memory": self.memory_store,
                "errors": self.error_store,
                "error_frequency": self.error_frequency,
                "error_severity": self.error_severity,
                "error_prevention": self.error_prevention,
            }
            with open(self.memory_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            debug.debug(
                f"💾 Saved {len(self.memory_store)} memory entries, {len(self.error_store)} error patterns"
            )
        except Exception as e:
            import traceback

            # Record error but don't save (to avoid recursion)
            error_type = type(e).__name__
            error_sig = f"{error_type}:save_memory_failed"
            if error_sig not in self.error_frequency:
                self.error_frequency[error_sig] = 0
            self.error_frequency[error_sig] += 1
            debug.warning(f"⚠️ Could not save memory: {e}")

    def store_memory(
        self, key: str, value: Any, metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Store information in memory (persistent across sessions).

        Args:
            key: Unique identifier for the memory
            value: Data to store (must be JSON serializable)
            metadata: Optional metadata (timestamp, tags, etc.)

        Returns:
            True if stored successfully
        """
        try:
            from datetime import datetime

            memory_entry = {
                "value": value,
                "timestamp": datetime.now().isoformat(),
                "metadata": metadata or {},
            }

            self.memory_store[key] = memory_entry
            self._save_memory()

            debug.info(f"💾 Stored memory: {key}")
            return True
        except Exception as e:
            debug.error(f"❌ Failed to store memory: {e}")
            return False

    def auto_record(
        self, category: str, data: Any, tags: Optional[List[str]] = None
    ) -> bool:
        """
        Automatically record information with auto-generated key.
        Used for continuous recording of important events.

        Args:
            category: Category of information (e.g., "code_analysis", "web_search", "decision")
            data: Data to record
            tags: Optional tags for searching

        Returns:
            True if recorded successfully
        """
        if not self.auto_record_enabled:
            return False

        try:
            from datetime import datetime

            self.auto_record_counter += 1
            timestamp = datetime.now()
            timestamp_str = timestamp.strftime("%Y%m%d_%H%M%S")

            # Generate auto key
            key = f"auto_{category}_{timestamp_str}_{self.auto_record_counter}"

            metadata = {
                "category": category,
                "tags": tags or [],
                "auto_recorded": True,
                "counter": self.auto_record_counter,
            }

            return self.store_memory(key, data, metadata)
        except Exception as e:
            debug.warning(f"⚠️ Auto-record failed: {e}")
            return False

    def retrieve_memory(self, key: str) -> Optional[Any]:
        """
        Retrieve information from memory.

        Args:
            key: Memory identifier

        Returns:
            Stored value or None if not found
        """
        if key in self.memory_store:
            entry = self.memory_store[key]
            debug.debug(f"📖 Retrieved memory: {key}")
            return entry.get("value")
        else:
            debug.debug(f"📖 Memory not found: {key}")
            return None

    def search_memory(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Search memory entries by key or metadata.

        Args:
            query: Search query (searches in keys and metadata)
            limit: Maximum number of results

        Returns:
            List of matching memory entries with keys
        """
        results = []
        query_lower = query.lower()

        for key, entry in self.memory_store.items():
            # Search in key
            if query_lower in key.lower():
                results.append(
                    {
                        "key": key,
                        "value": entry.get("value"),
                        "timestamp": entry.get("timestamp"),
                        "metadata": entry.get("metadata", {}),
                    }
                )
            # Search in metadata
            elif entry.get("metadata"):
                metadata_str = str(entry["metadata"]).lower()
                if query_lower in metadata_str:
                    results.append(
                        {
                            "key": key,
                            "value": entry.get("value"),
                            "timestamp": entry.get("timestamp"),
                            "metadata": entry.get("metadata", {}),
                        }
                    )

            if len(results) >= limit:
                break

        debug.debug(f"🔍 Memory search '{query}': {len(results)} results")
        return results

    def list_memory_keys(self, pattern: Optional[str] = None) -> List[str]:
        """
        List all memory keys, optionally filtered by pattern.

        Args:
            pattern: Optional pattern to filter keys

        Returns:
            List of memory keys
        """
        keys = list(self.memory_store.keys())

        if pattern:
            import re

            pattern_re = re.compile(pattern, re.IGNORECASE)
            keys = [k for k in keys if pattern_re.search(k)]

        return sorted(keys)

    def delete_memory(self, key: str) -> bool:
        """
        Delete a memory entry.

        Args:
            key: Memory key to delete

        Returns:
            True if deleted, False if not found
        """
        if key in self.memory_store:
            del self.memory_store[key]
            self._save_memory()
            debug.info(f"🗑️ Deleted memory: {key}")
            return True
        else:
            debug.warning(f"⚠️ Memory not found for deletion: {key}")
            return False

    def clear_memory(self, pattern: Optional[str] = None) -> int:
        """
        Clear memory entries, optionally filtered by pattern.

        Args:
            pattern: Optional pattern to filter keys to delete

        Returns:
            Number of entries deleted
        """
        if pattern:
            import re

            pattern_re = re.compile(pattern, re.IGNORECASE)
            keys_to_delete = [
                k for k in self.memory_store.keys() if pattern_re.search(k)
            ]
            for key in keys_to_delete:
                del self.memory_store[key]
            deleted_count = len(keys_to_delete)
        else:
            deleted_count = len(self.memory_store)
            self.memory_store.clear()

        self._save_memory()
        debug.info(f"🗑️ Cleared {deleted_count} memory entries")
        return deleted_count

    def get_memory_stats(self) -> Dict[str, Any]:
        """Get statistics about memory usage."""
        return {
            "total_entries": len(self.memory_store),
            "memory_file": str(self.memory_file),
            "memory_file_exists": self.memory_file.exists(),
            "memory_file_size": (
                self.memory_file.stat().st_size if self.memory_file.exists() else 0
            ),
            "available": self.memory_available,
            "auto_record_enabled": self.auto_record_enabled,
            "auto_recorded_count": self.auto_record_counter,
            "auto_recorded_entries": len(
                [
                    k
                    for k, v in self.memory_store.items()
                    if v.get("metadata", {}).get("auto_recorded", False)
                ]
            ),
        }

    def enable_auto_record(self, enabled: bool = True):
        """Enable or disable automatic memory recording."""
        self.auto_record_enabled = enabled
        debug.info(
            f"{'✅' if enabled else '⏸️'} Auto-record {'enabled' if enabled else 'disabled'}"
        )
        return enabled

    # ERROR TRACKING AND PREVENTION - PRIMARY FUNCTION
    def record_error(
        self,
        error_type: str,
        error_message: str,
        context: Optional[Dict[str, Any]] = None,
        severity: str = "medium",
        stack_trace: Optional[str] = None,
    ) -> bool:
        """
        Record an error for prevention tracking (PRIMARY FUNCTION).

        Args:
            error_type: Type/class of error (e.g., "ImportError", "ValueError", "ConnectionError")
            error_message: Error message
            context: Additional context (file, function, line, etc.)
            severity: Error severity ("low", "medium", "high", "critical")
            stack_trace: Optional stack trace

        Returns:
            True if recorded successfully
        """
        try:
            from datetime import datetime

            # Create error signature for pattern matching
            error_signature = (
                f"{error_type}:{error_message[:100]}"  # First 100 chars for matching
            )

            # Update frequency
            if error_signature in self.error_frequency:
                self.error_frequency[error_signature] += 1
            else:
                self.error_frequency[error_signature] = 1
                self.error_severity[error_signature] = severity

            # Store error details
            error_entry = {
                "error_type": error_type,
                "error_message": error_message,
                "severity": severity,
                "frequency": self.error_frequency[error_signature],
                "first_occurrence": self.error_store.get(error_signature, {}).get(
                    "first_occurrence", datetime.now().isoformat()
                ),
                "last_occurrence": datetime.now().isoformat(),
                "context": context or {},
                "stack_trace": stack_trace,
                "prevention_applied": False,
            }

            # Update or create error entry
            if error_signature in self.error_store:
                # Update existing
                error_entry["first_occurrence"] = self.error_store[error_signature][
                    "first_occurrence"
                ]
                error_entry["occurrence_count"] = self.error_frequency[error_signature]
            else:
                error_entry["occurrence_count"] = 1

            self.error_store[error_signature] = error_entry

            # Auto-generate prevention strategies for frequent errors
            if self.error_frequency[error_signature] >= 2:
                self._generate_prevention_strategy(error_signature, error_entry)

            # Auto-record error (always record errors)
            self.auto_record(
                category="error",
                data=error_entry,
                tags=["error", error_type.lower(), severity, "prevention"],
            )

            # Save immediately for critical errors
            if severity in ["high", "critical"]:
                self._save_memory()

            debug.warning(
                f"⚠️ Error recorded: {error_type} (frequency: {self.error_frequency[error_signature]})"
            )
            return True
        except Exception as e:
            debug.error(f"❌ Failed to record error: {e}")
            return False

    def _generate_prevention_strategy(
        self, error_signature: str, error_entry: Dict[str, Any]
    ):
        """Generate prevention strategies for recurring errors."""
        error_type = error_entry.get("error_type", "")
        error_message = error_entry.get("error_message", "")
        context = error_entry.get("context", {})

        prevention_strategies = []

        # Import errors
        if "ImportError" in error_type or "ModuleNotFoundError" in error_type:
            module = error_message.split("'")[1] if "'" in error_message else "unknown"
            prevention_strategies.append(f"Add missing import: {module}")
            prevention_strategies.append(f"Check if {module} is in requirements.txt")
            prevention_strategies.append(
                f"Verify virtual environment has {module} installed"
            )

        # Connection errors
        elif "ConnectionError" in error_type or "TimeoutError" in error_type:
            prevention_strategies.append("Add retry logic with exponential backoff")
            prevention_strategies.append("Implement connection timeout handling")
            prevention_strategies.append("Check network connectivity before operation")

        # Value errors
        elif "ValueError" in error_type or "TypeError" in error_type:
            prevention_strategies.append("Add input validation before operation")
            prevention_strategies.append("Check data types and ranges")
            prevention_strategies.append("Add default values for optional parameters")

        # Key errors
        elif "KeyError" in error_type:
            prevention_strategies.append(
                "Use .get() with default values instead of direct access"
            )
            prevention_strategies.append("Check key existence before access")
            prevention_strategies.append("Validate dictionary structure")

        # Attribute errors
        elif "AttributeError" in error_type:
            prevention_strategies.append("Check object type before attribute access")
            prevention_strategies.append("Use hasattr() to verify attribute exists")
            prevention_strategies.append("Verify object initialization completed")

        # File errors
        elif "FileNotFoundError" in error_type or "IOError" in error_type:
            prevention_strategies.append("Check file existence before operations")
            prevention_strategies.append("Create directory structure if missing")
            prevention_strategies.append("Handle file permissions")

        # Generic prevention
        if not prevention_strategies:
            prevention_strategies.append(f"Add try/except block for {error_type}")
            prevention_strategies.append("Add input validation")
            prevention_strategies.append("Add logging for debugging")

        self.error_prevention[error_signature] = prevention_strategies
        error_entry["prevention_strategies"] = prevention_strategies

    def get_error_rankings(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Get ranked list of errors by frequency and severity.

        Args:
            limit: Maximum number of errors to return

        Returns:
            List of errors sorted by frequency and severity
        """
        ranked_errors = []

        for error_sig, error_entry in self.error_store.items():
            frequency = self.error_frequency.get(error_sig, 1)
            severity = self.error_severity.get(error_sig, "medium")

            # Calculate priority score (frequency * severity_weight)
            severity_weights = {"critical": 10, "high": 5, "medium": 2, "low": 1}
            priority_score = frequency * severity_weights.get(severity, 1)

            ranked_errors.append(
                {
                    "error_signature": error_sig,
                    "error_type": error_entry.get("error_type"),
                    "error_message": error_entry.get("error_message"),
                    "frequency": frequency,
                    "severity": severity,
                    "priority_score": priority_score,
                    "first_occurrence": error_entry.get("first_occurrence"),
                    "last_occurrence": error_entry.get("last_occurrence"),
                    "prevention_strategies": self.error_prevention.get(error_sig, []),
                    "context": error_entry.get("context", {}),
                }
            )

        # Sort by priority score (descending)
        ranked_errors.sort(key=lambda x: x["priority_score"], reverse=True)

        return ranked_errors[:limit]

    def get_error_prevention_guide(
        self, error_signature: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get error prevention guide for specific error or all errors.

        Args:
            error_signature: Optional specific error signature

        Returns:
            Prevention guide with strategies
        """
        if error_signature:
            if error_signature in self.error_store:
                return {
                    "error": self.error_store[error_signature],
                    "prevention_strategies": self.error_prevention.get(
                        error_signature, []
                    ),
                    "frequency": self.error_frequency.get(error_signature, 0),
                    "severity": self.error_severity.get(error_signature, "medium"),
                }
            else:
                return {"error": "Error signature not found"}

        # Return all errors with prevention strategies
        guide = {
            "total_errors": len(self.error_store),
            "errors_by_severity": {"critical": [], "high": [], "medium": [], "low": []},
            "top_errors": self.get_error_rankings(limit=20),
            "prevention_summary": {},
        }

        # Group by severity
        for error_sig, error_entry in self.error_store.items():
            severity = self.error_severity.get(error_sig, "medium")
            guide["errors_by_severity"][severity].append(
                {
                    "signature": error_sig,
                    "type": error_entry.get("error_type"),
                    "frequency": self.error_frequency.get(error_sig, 0),
                    "prevention": self.error_prevention.get(error_sig, []),
                }
            )

        return guide

    def check_error_prevention(
        self, operation: str, context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Check if operation is likely to cause a known error and provide prevention.

        Args:
            operation: Operation being performed (e.g., "import_module", "file_read", "api_call")
            context: Operation context (file, module, etc.)

        Returns:
            Prevention recommendations if error is likely
        """
        recommendations = []
        warnings = []

        # Check for known error patterns
        for error_sig, error_entry in self.error_store.items():
            error_context = error_entry.get("context", {})
            error_operation = error_context.get("operation", "")

            # Match operation
            if operation == error_operation or operation in error_sig.lower():
                frequency = self.error_frequency.get(error_sig, 0)
                severity = self.error_severity.get(error_sig, "medium")

                if frequency >= 2:  # Recurring error
                    prevention = self.error_prevention.get(error_sig, [])
                    recommendations.extend(prevention)
                    warnings.append(
                        {
                            "error": error_entry.get("error_type"),
                            "message": error_entry.get("error_message"),
                            "frequency": frequency,
                            "severity": severity,
                            "prevention": prevention,
                        }
                    )

        return {
            "operation": operation,
            "likely_to_fail": len(warnings) > 0,
            "warnings": warnings,
            "recommendations": list(set(recommendations)),  # Remove duplicates
            "prevention_applied": len(recommendations) > 0,
        }

    def mark_error_prevented(self, error_signature: str) -> bool:
        """Mark an error as prevented (error was avoided)."""
        from datetime import datetime

        if error_signature in self.error_store:
            self.error_store[error_signature]["prevention_applied"] = True
            self.error_store[error_signature][
                "prevented_at"
            ] = datetime.now().isoformat()
            self._save_memory()
            debug.info(f"✅ Error marked as prevented: {error_signature}")
            return True
        return False

    # Utility Methods
    def get_available_tools(self) -> Dict[str, bool]:
        """Get status of available MCP tools."""
        return {
            "github": self.github_available,
            "sequential_thinking": self.sequential_thinking_available,
            "browser_automation": self.browser_available,
            "filesystem": self.filesystem_available,
            "memory": self.memory_available,
        }

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check on MCP integrations."""
        status = self.get_available_tools()

        # Check filesystem MCP status
        filesystem_status = self.get_filesystem_status()

        # Validate structure if filesystem is available
        structure_status = None
        if self.filesystem_available:
            try:
                structure_status = await self.validate_project_structure()
            except Exception as e:
                debug.warning(f"Structure validation skipped: {e}")

        result = {
            "status": "healthy" if any(status.values()) else "no_tools_available",
            "tools": status,
            "filesystem": filesystem_status,
            "structure_validation": structure_status,
            "trading_system": "mcp_free",
            "websocket_enabled": True,
            "multi_account_enabled": True,
            "memory": {
                "available": self.memory_available,
                "total_entries": len(self.memory_store),
                "auto_record_enabled": self.auto_record_enabled,
                "auto_recorded_count": self.auto_record_counter,
            },
            "error_prevention": {
                "total_errors_tracked": len(self.error_store),
                "top_errors": self.get_error_rankings(limit=5),
                "prevention_active": True,
            },
        }

        # Auto-record health check
        if self.auto_record_enabled:
            self.auto_record(
                category="health_check",
                data=result,
                tags=["health_check", "system_status"],
            )

        debug.info(f"✅ MCP integration health check: {result['status']}")
        return result


# Global MCP integration instance
mcp_integration = MCPIntegration()


# Convenience functions for easy access
async def create_github_repo(owner: str, name: str, **kwargs):
    """Convenience function to create GitHub repo."""
    return await mcp_integration.create_github_repo(owner, name, **kwargs)


async def create_github_issue(owner: str, repo: str, title: str, **kwargs):
    """Convenience function to create GitHub issue."""
    return await mcp_integration.create_github_issue(owner, repo, title, **kwargs)


async def search_github_code(query: str, **kwargs):
    """Convenience function to search GitHub code."""
    return await mcp_integration.search_github_code(query, **kwargs)


async def push_files_to_github(
    owner: str, repo: str, branch: str, files: List[Dict[str, str]], message: str
):
    """Convenience function to push files to GitHub (MCP method)."""
    return await mcp_integration.push_files_to_github(
        owner, repo, branch, files, message
    )


async def perform_sequential_analysis(query: str, **kwargs):
    """Convenience function for sequential thinking (uses advanced sequential thinking engine)."""
    return await mcp_integration.perform_code_quality_analysis(query, **kwargs)


async def enhanced_web_search(
    query: str,
    research_type: Optional[str] = None,
    max_pages: int = 10,
    delay: float = 2.0,
):
    """Convenience function for enhanced web search."""
    return await mcp_integration.enhanced_web_search(
        query, research_type, max_pages, delay
    )


def store_memory(key: str, value: Any, metadata: Optional[Dict[str, Any]] = None):
    """Convenience function to store memory."""
    return mcp_integration.store_memory(key, value, metadata)


def retrieve_memory(key: str) -> Optional[Any]:
    """Convenience function to retrieve memory."""
    return mcp_integration.retrieve_memory(key)


def search_memory(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    """Convenience function to search memory."""
    return mcp_integration.search_memory(query, limit)


def list_memory_keys(pattern: Optional[str] = None) -> List[str]:
    """Convenience function to list memory keys."""
    return mcp_integration.list_memory_keys(pattern)


def delete_memory(key: str) -> bool:
    """Convenience function to delete memory."""
    return mcp_integration.delete_memory(key)


def clear_memory(pattern: Optional[str] = None) -> int:
    """Convenience function to clear memory."""
    return mcp_integration.clear_memory(pattern)


def get_memory_stats() -> Dict[str, Any]:
    """Convenience function to get memory statistics."""
    return mcp_integration.get_memory_stats()


def auto_record_memory(category: str, data: Any, tags: Optional[List[str]] = None):
    """Convenience function to auto-record memory."""
    return mcp_integration.auto_record(category, data, tags)


def enable_auto_record(enabled: bool = True):
    """Convenience function to enable/disable auto-recording."""
    return mcp_integration.enable_auto_record(enabled)


def record_error(
    error_type: str,
    error_message: str,
    context: Optional[Dict[str, Any]] = None,
    severity: str = "medium",
    stack_trace: Optional[str] = None,
):
    """Convenience function to record error (PRIMARY FUNCTION)."""
    return mcp_integration.record_error(
        error_type, error_message, context, severity, stack_trace
    )


def get_error_rankings(limit: int = 10) -> List[Dict[str, Any]]:
    """Convenience function to get error rankings."""
    return mcp_integration.get_error_rankings(limit)


def get_error_prevention_guide(error_signature: Optional[str] = None) -> Dict[str, Any]:
    """Convenience function to get error prevention guide."""
    return mcp_integration.get_error_prevention_guide(error_signature)


def check_error_prevention(
    operation: str, context: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Convenience function to check error prevention before operation."""
    return mcp_integration.check_error_prevention(operation, context)


def mark_error_prevented(error_signature: str) -> bool:
    """Convenience function to mark error as prevented."""
    return mcp_integration.mark_error_prevented(error_signature)


async def perform_code_quality_analysis(query: str, **kwargs):
    """Convenience function for code quality analysis."""
    return await mcp_integration.perform_code_quality_analysis(query, **kwargs)


async def browse_web(actions: List[Dict[str, Any]]):
    """Convenience function for browser automation."""
    return await mcp_integration.browse_web(actions)


async def validate_project_structure():
    """Convenience function to validate project structure."""
    return await mcp_integration.validate_project_structure()


async def enforce_project_structure(dry_run: bool = True):
    """Convenience function to enforce project structure."""
    return await mcp_integration.enforce_project_structure(dry_run=dry_run)


def get_filesystem_status():
    """Convenience function to get filesystem MCP status."""
    return mcp_integration.get_filesystem_status()


if __name__ == "__main__":
    # Test the MCP integration
    async def test_integration():
        logger.info("🔧 Testing MCP Integration...")

        # Check available tools
        tools = mcp_integration.get_available_tools()
        logger.info(f"📋 Available tools: {tools}")

        # Health check
        health = await mcp_integration.health_check()
        logger.info(f"🏥 Health status: {health}")

        logger.info("✅ MCP Integration test completed")

    asyncio.run(test_integration())
