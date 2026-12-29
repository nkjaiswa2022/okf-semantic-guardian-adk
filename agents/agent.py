"""Google ADK multi-agent definition for OKF Semantic Guardian.

Exposes `root_agent` (`semantic_coordinator`) so the repository is immediately
compatible with `adk web`, `adk run agents`, `adk eval`, and `adk deploy`.

Multi-Agent Topology & Model Routing (Gemini 4 Series):
- `semantic_coordinator` (gemini-4-neon): Root intent router & session manager.
- `okf_curator_agent` (gemini-4-carbon): Synthesizes DDL + policy docs into OKF YAML+Markdown.
- `conflict_validator_agent` (gemini-4-neon): Validates frontmatter, detects KPI conflicts, dry-runs SQL.
- `governed_query_agent` (gemini-4-carbon): Progressive disclosure (`index.md` -> concept `.md`) analytics.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from agents.config import DEFAULT_CONFIG
from agents.plugins.guardrails import (
    hitl_before_tool_callback,
    observability_after_tool_callback,
)
from agents.prompts.constitution import (
    CONFLICT_VALIDATOR_INSTRUCTION,
    GOVERNED_QUERY_INSTRUCTION,
    OKF_CURATOR_INSTRUCTION,
    SEMANTIC_COORDINATOR_INSTRUCTION,
)
from agents.tools.okf_tools import (
    approve_kpi_resolution_proposal,
    curate_okf_concept_document,
    detect_kpi_formula_conflict,
    dry_run_certified_kpi_sql,
    query_okf_progressive_disclosure,
    rebuild_okf_index,
    validate_okf_concept_frontmatter,
)

try:
    from google.adk.agents import LlmAgent  # type: ignore[import-untyped]

    ADK_AVAILABLE = True
except ImportError:
    ADK_AVAILABLE = False

    @dataclass
    class LlmAgent:  # type: ignore[no-redef]
        """Lightweight structural fallback when google-adk is not installed."""

        name: str
        model: str
        description: str
        instruction: str
        tools: list[Callable[..., Any]] = field(default_factory=list)
        sub_agents: list[Any] = field(default_factory=list)
        before_tool_callback: Callable[..., Any] | None = None
        after_tool_callback: Callable[..., Any] | None = None


def build_agent_hierarchy() -> tuple[Any, dict[str, Any]]:
    """Construct the 4-agent OKF Semantic Guardian hierarchy with Flash/Pro routing."""
    routing = DEFAULT_CONFIG.models

    okf_curator_agent = LlmAgent(
        name="okf_curator_agent",
        model=routing.model_for_agent("okf_curator_agent"),
        description=(
            "Parses enterprise DDL and departmental policy docs into OKF v0.3 YAML+Markdown "
            "concepts (metrics/, tables/) and rebuilds index.md with HITL steward approval."
        ),
        instruction=OKF_CURATOR_INSTRUCTION,
        tools=[
            validate_okf_concept_frontmatter,
            curate_okf_concept_document,
            rebuild_okf_index,
            approve_kpi_resolution_proposal,
        ],
        before_tool_callback=hitl_before_tool_callback,
        after_tool_callback=observability_after_tool_callback,
    )

    conflict_validator_agent = LlmAgent(
        name="conflict_validator_agent",
        model=routing.model_for_agent("conflict_validator_agent"),
        description=(
            "Validates OKF frontmatter schemas, detects cross-department KPI formula conflicts, "
            "and dry-runs certified SQL against the synthetic warehouse."
        ),
        instruction=CONFLICT_VALIDATOR_INSTRUCTION,
        tools=[
            validate_okf_concept_frontmatter,
            detect_kpi_formula_conflict,
            dry_run_certified_kpi_sql,
        ],
        before_tool_callback=hitl_before_tool_callback,
        after_tool_callback=observability_after_tool_callback,
    )

    governed_query_agent = LlmAgent(
        name="governed_query_agent",
        model=routing.model_for_agent("governed_query_agent"),
        description=(
            "Traverses index.md -> concept .md via progressive disclosure to answer KPI "
            "questions with citations, trust-tier checks, and refusal on unverified metrics."
        ),
        instruction=GOVERNED_QUERY_INSTRUCTION,
        tools=[
            query_okf_progressive_disclosure,
            dry_run_certified_kpi_sql,
            detect_kpi_formula_conflict,
        ],
        before_tool_callback=hitl_before_tool_callback,
        after_tool_callback=observability_after_tool_callback,
    )

    semantic_coordinator = LlmAgent(
        name="semantic_coordinator",
        model=routing.model_for_agent("semantic_coordinator"),
        description=(
            "Root router classifying intent (Curate OKF vs. Audit Conflicts vs. Query KPI) "
            "and coordinating specialist sub-agents with governed session state."
        ),
        instruction=SEMANTIC_COORDINATOR_INSTRUCTION,
        sub_agents=[
            okf_curator_agent,
            conflict_validator_agent,
            governed_query_agent,
        ],
        before_tool_callback=hitl_before_tool_callback,
        after_tool_callback=observability_after_tool_callback,
    )

    registry = {
        "semantic_coordinator": semantic_coordinator,
        "okf_curator_agent": okf_curator_agent,
        "conflict_validator_agent": conflict_validator_agent,
        "governed_query_agent": governed_query_agent,
    }
    return semantic_coordinator, registry


root_agent, AGENT_REGISTRY = build_agent_hierarchy()
