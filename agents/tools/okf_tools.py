"""OKF Semantic Guardian tools with strict Pydantic v2 I/O and guided error recovery.

Every tool in this module adheres to:
- Specific, action-oriented tool names aligned with OKF governance operations.
- Rich Google-style docstrings describing purpose, arguments, return schemas, and recovery paths.
- Strict Pydantic v2 BaseModel input/output validation (`extra="forbid"`).
- Guided error recovery responses (`ToolErrorRecovery`) with actionable fix hints and next tools.
- Secure path resolution (preventing directory traversal) and read-only SQL enforcement.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from agents.config import DEFAULT_CONFIG

# ---------------------------------------------------------------------------
# Strict Pydantic I/O Schemas
# ---------------------------------------------------------------------------


class ToolErrorRecovery(BaseModel):
    """Structured error response that guides the calling agent to self-recover."""

    model_config = ConfigDict(extra="forbid")

    ok: Literal[False] = False
    error_code: str = Field(..., description="Machine-readable error category code.")
    message: str = Field(..., description="Human-readable summary of what failed.")
    actionable_fix_hints: list[str] = Field(
        ...,
        min_length=1,
        description="Concrete step-by-step instructions to fix the input or state.",
    )
    suggested_next_tool: str | None = Field(
        default=None,
        description="Recommended follow-up tool to resolve or inspect the error.",
    )
    example_valid_input: dict[str, Any] | None = Field(
        default=None,
        description="Minimal valid input example the agent can adapt.",
    )


class OKFConceptFrontmatter(BaseModel):
    """Strict OKF v0.2 / v0.3 YAML frontmatter schema for metrics and tables."""

    model_config = ConfigDict(extra="forbid")

    okf_version: Literal["0.2", "0.3"] = Field(
        ..., description="Supported Open Knowledge Format specification version."
    )
    concept_id: str = Field(
        ...,
        pattern=r"^(metric|table)\.[a-z0-9_]+(\.[a-z0-9_]+)?$",
        description="Dot-delimited identifier, e.g. 'metric.net_margin.finance' or 'table.fact_orders'.",
    )
    concept_type: Literal["metric", "table"] = Field(
        ..., description="Kind of OKF concept document."
    )
    canonical_name: str = Field(
        ..., min_length=2, max_length=120, description="Business-facing metric or table name."
    )
    department: str = Field(
        ..., min_length=2, max_length=80, description="Owning business department or team."
    )
    trust_tier: Literal["certified", "draft", "deprecated"] = Field(
        ..., description="Governance trust level for this concept."
    )
    owner: str = Field(
        ..., min_length=3, description="Steward email or team group responsible for governance."
    )
    freshness_sla_hours: int = Field(
        ..., ge=1, le=8760, description="Maximum staleness SLA in hours."
    )
    last_verified_at: str = Field(
        ..., description="ISO-8601 UTC timestamp of last steward verification."
    )
    source_tables: list[str] = Field(
        default_factory=list, description="Underlying warehouse tables referenced by this concept."
    )
    formula_expression: str | None = Field(
        default=None, description="Canonical mathematical/SQL expression (required for metrics)."
    )
    certified_sql: str | None = Field(
        default=None, description="Executable read-only SQL query for this metric."
    )
    primary_key: str | None = Field(
        default=None, description="Primary key column name (for table concepts)."
    )
    columns: list[dict[str, str]] = Field(
        default_factory=list, description="Column metadata list (for table concepts)."
    )

    @field_validator("last_verified_at")
    @classmethod
    def _validate_iso_timestamp(cls, value: str) -> str:
        normalized = value.replace("Z", "+00:00")
        datetime.fromisoformat(normalized)
        return value


class FrontmatterValidationResult(BaseModel):
    """Structured result for `validate_okf_concept_frontmatter`."""

    model_config = ConfigDict(extra="forbid")

    ok: Literal[True] = True
    concept_path: str
    is_valid: bool
    parsed_frontmatter: OKFConceptFrontmatter | None = None
    warnings: list[str] = Field(default_factory=list)


class ConflictEntry(BaseModel):
    """Represents a single conflicting KPI definition across departments."""

    model_config = ConfigDict(extra="forbid")

    concept_id: str
    department: str
    trust_tier: Literal["certified", "draft", "deprecated"]
    formula_expression: str
    file_path: str


class KPIConflictReportItem(BaseModel):
    """Cross-department conflict details for a single canonical KPI."""

    model_config = ConfigDict(extra="forbid")

    canonical_name: str
    severity: Literal["HIGH", "MEDIUM"]
    divergent_definitions: list[ConflictEntry]
    recommended_authoritative_concept_id: str | None = None
    resolution_guidance: str


class ConflictDetectionResult(BaseModel):
    """Structured output for `detect_kpi_formula_conflict`."""

    model_config = ConfigDict(extra="forbid")

    ok: Literal[True] = True
    scanned_metrics_count: int
    conflicts_found: int
    conflicts: list[KPIConflictReportItem]


class ProgressiveDisclosureMatch(BaseModel):
    """Matched OKF concept returned via `index.md` -> concept `.md` traversal."""

    model_config = ConfigDict(extra="forbid")

    concept_id: str
    canonical_name: str
    concept_type: Literal["metric", "table"]
    department: str
    trust_tier: Literal["certified", "draft", "deprecated"]
    relative_path: str
    citation: str
    formula_expression: str | None = None
    certified_sql: str | None = None
    markdown_body: str


class ProgressiveDisclosureResult(BaseModel):
    """Structured output for `query_okf_progressive_disclosure`."""

    model_config = ConfigDict(extra="forbid")

    ok: Literal[True] = True
    query: str
    index_traversed: bool = True
    has_certified_match: bool
    competing_draft_warnings: list[str] = Field(default_factory=list)
    matches: list[ProgressiveDisclosureMatch]


class SQLDryRunResult(BaseModel):
    """Structured output for `dry_run_certified_kpi_sql`."""

    model_config = ConfigDict(extra="forbid")

    ok: Literal[True] = True
    concept_id: str
    trust_tier: Literal["certified", "draft", "deprecated"]
    executed_sql: str
    row_count: int
    columns: list[str]
    rows: list[dict[str, Any]]
    citation: str


class CurateConceptResult(BaseModel):
    """Structured output for `curate_okf_concept_document`."""

    model_config = ConfigDict(extra="forbid")

    ok: Literal[True] = True
    concept_id: str
    written_path: str
    trust_tier: Literal["certified", "draft", "deprecated"]
    index_rebuild_recommended: bool = True


class RebuildIndexResult(BaseModel):
    """Structured output for `rebuild_okf_index`."""

    model_config = ConfigDict(extra="forbid")

    ok: Literal[True] = True
    index_path: str
    metrics_indexed: int
    tables_indexed: int


class ApprovalResolutionResult(BaseModel):
    """Structured output for `approve_kpi_resolution_proposal`."""

    model_config = ConfigDict(extra="forbid")

    ok: Literal[True] = True
    canonical_name: str
    promoted_concept_id: str
    deprecated_concept_ids: list[str]
    steward_id: str
    approved_at: str


# ---------------------------------------------------------------------------
# Internal Security & Parsing Helpers
# ---------------------------------------------------------------------------

_FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|CREATE|REPLACE|ATTACH|DETACH|PRAGMA|VACUUM|TRIGGER)\b",
    re.IGNORECASE,
)


def _safe_resolve_under(base_dir: Path, relative_path: str) -> Path:
    """Resolve `relative_path` strictly inside `base_dir` to prevent path traversal."""
    if not relative_path or relative_path.startswith("/") or "\\" in relative_path:
        raise ValueError(f"Unsafe or non-relative path rejected: '{relative_path}'")
    base_resolved = base_dir.resolve()
    candidate = (base_resolved / relative_path).resolve()
    if not candidate.is_relative_to(base_resolved):
        raise ValueError(
            f"Path traversal blocked: '{relative_path}' escapes '{base_resolved}'."
        )
    return candidate


def _split_frontmatter(markdown_text: str) -> tuple[dict[str, Any], str]:
    """Extract YAML frontmatter dict and markdown body from an OKF document."""
    text = markdown_text.lstrip()
    if not text.startswith("---"):
        raise ValueError("Missing opening YAML frontmatter delimiter '---'.")
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise ValueError("Missing closing YAML frontmatter delimiter '---'.")
    raw_yaml, body = parts[1], parts[2].strip()
    parsed = yaml.safe_load(raw_yaml)
    if not isinstance(parsed, dict):
        raise ValueError("YAML frontmatter must deserialize to a key-value mapping.")
    return parsed, body


def _validate_readonly_sql(sql: str) -> str:
    """Enforce strictly read-only, single-statement SELECT/WITH SQL."""
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise ValueError("SQL query is empty.")
    if ";" in cleaned:
        raise ValueError("Multi-statement (stacked) SQL queries are forbidden.")
    upper_start = cleaned.lstrip("(").upper()
    if not (upper_start.startswith("SELECT") or upper_start.startswith("WITH")):
        raise ValueError("Only read-only SELECT or WITH queries are permitted.")
    match = _FORBIDDEN_SQL_PATTERN.search(cleaned)
    if match:
        raise ValueError(f"Forbidden write/DDL SQL keyword detected: '{match.group(0)}'.")
    return cleaned


def _normalize_formula(formula: str) -> str:
    """Normalize whitespace and casing for semantic formula comparison."""
    return re.sub(r"\s+", " ", formula.strip().lower())


# ---------------------------------------------------------------------------
# Public Governance & Analytics Tools (ADK-Compatible Functions)
# ---------------------------------------------------------------------------


def validate_okf_concept_frontmatter(
    concept_relative_path: str,
    bundle_dir: str | None = None,
) -> dict[str, Any]:
    """Validate an OKF Markdown file's YAML frontmatter against the OKF v0.2/v0.3 contract.

    Reads the specified concept file under the OKF bundle directory, parses its YAML
    frontmatter, validates all required governance fields using `OKFConceptFrontmatter`,
    and checks metric-specific requirements (e.g., `formula_expression` and `certified_sql`).

    Args:
        concept_relative_path: Path relative to the OKF bundle root (e.g.
            `"metrics/net_margin_finance.md"` or `"tables/fact_orders.md"`).
        bundle_dir: Optional override for the OKF bundle root directory. Defaults to
            `DEFAULT_CONFIG.okf_bundle_dir`.

    Returns:
        A JSON-serializable dict matching `FrontmatterValidationResult` on success, or
        `ToolErrorRecovery` with actionable fix hints if the file is missing, unsafe,
        or violates the OKF YAML schema.
    """
    base = Path(bundle_dir).resolve() if bundle_dir else DEFAULT_CONFIG.okf_bundle_dir
    try:
        target = _safe_resolve_under(base, concept_relative_path)
    except ValueError as exc:
        return ToolErrorRecovery(
            error_code="INVALID_PATH",
            message=str(exc),
            actionable_fix_hints=[
                "Pass a clean relative path inside okf_bundle, such as 'metrics/net_margin_finance.md'.",
                "Do not include leading slashes, backslashes, or '..' traversal segments.",
            ],
            suggested_next_tool="query_okf_progressive_disclosure",
            example_valid_input={"concept_relative_path": "metrics/net_margin_finance.md"},
        ).model_dump()

    if not target.exists() or not target.is_file():
        return ToolErrorRecovery(
            error_code="CONCEPT_FILE_NOT_FOUND",
            message=f"OKF concept file '{concept_relative_path}' does not exist.",
            actionable_fix_hints=[
                "Call `query_okf_progressive_disclosure` to list valid concept paths from index.md.",
                "If this is a new KPI, curate it first with `curate_okf_concept_document`.",
            ],
            suggested_next_tool="query_okf_progressive_disclosure",
            example_valid_input={"concept_relative_path": "metrics/net_margin_finance.md"},
        ).model_dump()

    try:
        raw_fm, _ = _split_frontmatter(target.read_text(encoding="utf-8"))
        validated = OKFConceptFrontmatter(**raw_fm)
    except (ValueError, yaml.YAMLError, ValidationError) as exc:
        return ToolErrorRecovery(
            error_code="FRONTMATTER_SCHEMA_VIOLATION",
            message=f"OKF frontmatter validation failed for '{concept_relative_path}': {exc}",
            actionable_fix_hints=[
                "Ensure YAML frontmatter is wrapped in '---' delimiters at the top of the file.",
                "Verify required fields: okf_version ('0.2' or '0.3'), concept_id, concept_type, "
                "canonical_name, department, trust_tier, owner, freshness_sla_hours, last_verified_at.",
                "Ensure concept_id matches '^(metric|table)\\.[a-z0-9_]+(\\.[a-z0-9_]+)?$'.",
            ],
            suggested_next_tool="curate_okf_concept_document",
            example_valid_input={
                "concept_relative_path": "metrics/net_margin_finance.md",
            },
        ).model_dump()

    warnings: list[str] = []
    if validated.concept_type == "metric":
        if not validated.formula_expression:
            warnings.append("Metric concept is missing 'formula_expression'.")
        if not validated.certified_sql:
            warnings.append("Metric concept is missing executable 'certified_sql'.")
        else:
            try:
                _validate_readonly_sql(validated.certified_sql)
            except ValueError as sql_err:
                return ToolErrorRecovery(
                    error_code="UNSAFE_CERTIFIED_SQL",
                    message=f"Metric '{validated.concept_id}' contains unsafe SQL: {sql_err}",
                    actionable_fix_hints=[
                        "Replace certified_sql with a single read-only SELECT or WITH statement.",
                        "Remove any DDL/DML keywords (DROP, DELETE, UPDATE, INSERT, ALTER, PRAGMA).",
                    ],
                    suggested_next_tool="curate_okf_concept_document",
                ).model_dump()

    return FrontmatterValidationResult(
        concept_path=concept_relative_path,
        is_valid=len(warnings) == 0,
        parsed_frontmatter=validated,
        warnings=warnings,
    ).model_dump()


def detect_kpi_formula_conflict(
    canonical_name_filter: str | None = None,
    bundle_dir: str | None = None,
) -> dict[str, Any]:
    """Scan all OKF metric documents and flag cross-department KPI formula conflicts.

    Groups metric concepts by normalized `canonical_name` and compares their normalized
    `formula_expression` across departments. When two or more departments define the same
    KPI with divergent formulas, returns a structured conflict report with severity and
    steward resolution guidance.

    Args:
        canonical_name_filter: Optional case-insensitive substring to filter KPIs
            (e.g. `"Net Margin"` or `"Active Customer"`). If omitted, audits all metrics.
        bundle_dir: Optional override for the OKF bundle root directory.

    Returns:
        A JSON-serializable dict matching `ConflictDetectionResult` on success, or
        `ToolErrorRecovery` if the metrics directory is missing.
    """
    base = Path(bundle_dir).resolve() if bundle_dir else DEFAULT_CONFIG.okf_bundle_dir
    metrics_dir = base / "metrics"
    if not metrics_dir.exists():
        return ToolErrorRecovery(
            error_code="METRICS_DIRECTORY_MISSING",
            message=f"OKF metrics directory not found at '{metrics_dir}'.",
            actionable_fix_hints=[
                "Verify OKF_BUNDLE_DIR points to a valid OKF bundle containing a 'metrics/' folder.",
                "Use `curate_okf_concept_document` to generate initial metric concept files.",
            ],
            suggested_next_tool="curate_okf_concept_document",
        ).model_dump()

    grouped: dict[str, list[ConflictEntry]] = {}
    scanned = 0

    for md_file in sorted(metrics_dir.glob("*.md")):
        try:
            raw_fm, _ = _split_frontmatter(md_file.read_text(encoding="utf-8"))
            fm = OKFConceptFrontmatter(**raw_fm)
        except Exception:
            continue
        if fm.concept_type != "metric":
            continue
        if canonical_name_filter and canonical_name_filter.lower() not in fm.canonical_name.lower():
            continue
        scanned += 1
        key = fm.canonical_name.strip().lower()
        grouped.setdefault(key, []).append(
            ConflictEntry(
                concept_id=fm.concept_id,
                department=fm.department,
                trust_tier=fm.trust_tier,
                formula_expression=fm.formula_expression or "",
                file_path=f"metrics/{md_file.name}",
            )
        )

    conflicts: list[KPIConflictReportItem] = []
    for _, entries in grouped.items():
        active_entries = [e for e in entries if e.trust_tier != "deprecated"]
        distinct_formulas = {
            _normalize_formula(e.formula_expression)
            for e in active_entries
            if e.formula_expression
        }
        if len(active_entries) > 1 and len(distinct_formulas) > 1:
            certified = [e for e in active_entries if e.trust_tier == "certified"]
            severity: Literal["HIGH", "MEDIUM"] = "HIGH" if len(certified) != 1 else "MEDIUM"
            recommended_id = certified[0].concept_id if len(certified) == 1 else None
            canonical_display = active_entries[0].concept_id.split(".")[1].replace("_", " ").title()
            # Prefer exact canonical name from first entry's file
            first_path = base / active_entries[0].file_path
            try:
                first_fm, _ = _split_frontmatter(first_path.read_text(encoding="utf-8"))
                canonical_display = str(first_fm.get("canonical_name", canonical_display))
            except Exception:
                pass

            guidance = (
                f"Authoritative certified definition is '{recommended_id}'. "
                "Escalate competing draft definitions to a Data Steward for deprecation or renaming."
                if recommended_id
                else "Multiple or zero certified definitions exist. Escalate immediately to a Data Steward "
                "via `approve_kpi_resolution_proposal` with HITL confirmation."
            )
            conflicts.append(
                KPIConflictReportItem(
                    canonical_name=canonical_display,
                    severity=severity,
                    divergent_definitions=active_entries,
                    recommended_authoritative_concept_id=recommended_id,
                    resolution_guidance=guidance,
                )
            )

    return ConflictDetectionResult(
        scanned_metrics_count=scanned,
        conflicts_found=len(conflicts),
        conflicts=conflicts,
    ).model_dump()


def query_okf_progressive_disclosure(
    business_query: str,
    prefer_certified_only: bool = False,
    bundle_dir: str | None = None,
) -> dict[str, Any]:
    """Traverse `index.md` first and progressively load matching OKF concept `.md` files.

    Implements the OKF progressive-disclosure pattern so analytics agents never dump
    raw schemas into context. Parses `index.md`, scores candidate concepts against
    `business_query`, opens only matching concept files, and reports trust tiers and
    any competing draft conflicts.

    Args:
        business_query: Natural-language business question or KPI name (e.g.
            `"What is our Net Margin?"`, `"Active Customer count"`, `"ARR"`).
        prefer_certified_only: If True, filters returned matches to `trust_tier == "certified"`.
        bundle_dir: Optional override for the OKF bundle root directory.

    Returns:
        A JSON-serializable dict matching `ProgressiveDisclosureResult` on success, or
        `ToolErrorRecovery` with `NO_VERIFIED_OKF_CONCEPT` if no matching concept exists.
    """
    base = Path(bundle_dir).resolve() if bundle_dir else DEFAULT_CONFIG.okf_bundle_dir
    index_path = base / "index.md"
    if not index_path.exists():
        return ToolErrorRecovery(
            error_code="INDEX_NOT_FOUND",
            message=f"OKF progressive disclosure entry point 'index.md' not found in '{base}'.",
            actionable_fix_hints=[
                "Run `rebuild_okf_index` (with steward approval) to generate index.md.",
            ],
            suggested_next_tool="rebuild_okf_index",
        ).model_dump()

    index_text = index_path.read_text(encoding="utf-8")
    link_pattern = re.compile(r"\[([^\]]+\.md)\]\(([^)]+\.md)\)")
    candidate_paths = [m.group(2) for m in link_pattern.finditer(index_text)]

    def _stem(tok: str) -> str:
        return tok[:-1] if len(tok) > 3 and tok.endswith("s") else tok

    query_lower = business_query.lower()
    query_tokens = {
        _stem(tok)
        for tok in re.findall(r"[a-z0-9]+", query_lower)
        if len(tok) >= 2
        and tok not in {"what", "is", "our", "the", "for", "how", "many", "show", "do", "we", "have"}
    }

    matches: list[ProgressiveDisclosureMatch] = []
    competing_draft_warnings: list[str] = []

    for rel_path in candidate_paths:
        try:
            concept_path = _safe_resolve_under(base, rel_path)
            if not concept_path.exists():
                continue
            raw_fm, body = _split_frontmatter(concept_path.read_text(encoding="utf-8"))
            fm = OKFConceptFrontmatter(**raw_fm)
        except Exception:
            continue

        canonical_lower = fm.canonical_name.lower()
        # Extract any parenthesized acronym, e.g. "(ARR)" -> "arr"
        acronyms = {m.lower() for m in re.findall(r"\(([A-Za-z0-9]+)\)", fm.canonical_name)}
        canonical_words = {
            _stem(tok)
            for tok in re.findall(r"[a-z0-9]+", re.sub(r"\([^)]*\)", "", canonical_lower))
            if len(tok) >= 2
        }

        exact_phrase_hit = canonical_lower in query_lower
        acronym_hit = bool(acronyms.intersection(query_tokens))
        all_canonical_tokens_hit = bool(canonical_words) and canonical_words.issubset(query_tokens)
        id_hit = fm.concept_id.lower() in query_lower

        if not (exact_phrase_hit or acronym_hit or all_canonical_tokens_hit or id_hit):
            continue

        if prefer_certified_only and fm.trust_tier != "certified":
            competing_draft_warnings.append(
                f"Excluded non-certified concept '{fm.concept_id}' ({fm.department}, tier={fm.trust_tier})."
            )
            continue

        citation = f"[{fm.concept_id} | {fm.trust_tier} | {rel_path}]"
        matches.append(
            ProgressiveDisclosureMatch(
                concept_id=fm.concept_id,
                canonical_name=fm.canonical_name,
                concept_type=fm.concept_type,
                department=fm.department,
                trust_tier=fm.trust_tier,
                relative_path=rel_path,
                citation=citation,
                formula_expression=fm.formula_expression,
                certified_sql=fm.certified_sql,
                markdown_body=body,
            )
        )

    # Sort certified matches first for deterministic governance priority
    tier_order = {"certified": 0, "draft": 1, "deprecated": 2}
    matches.sort(key=lambda m: (tier_order[m.trust_tier], m.concept_id))

    if not matches:
        return ToolErrorRecovery(
            error_code="NO_VERIFIED_OKF_CONCEPT",
            message=(
                f"REFUSAL [NO_VERIFIED_OKF_CONCEPT]: No OKF concept in index.md matches "
                f"'{business_query}'."
            ),
            actionable_fix_hints=[
                "Do NOT invent a KPI formula or run ad-hoc SQL.",
                "Inform the user that no verified OKF concept exists for this metric.",
                "Offer to curate a draft OKF concept using `curate_okf_concept_document` "
                "once the business policy and DDL are provided.",
            ],
            suggested_next_tool="curate_okf_concept_document",
            example_valid_input={"business_query": "Net Margin"},
        ).model_dump()

    has_certified = any(m.trust_tier == "certified" for m in matches)
    drafts = [m for m in matches if m.trust_tier == "draft"]
    if has_certified and drafts:
        for d in drafts:
            competing_draft_warnings.append(
                f"Competing draft concept detected: {d.concept_id} ({d.department}) differs from certified definition."
            )

    return ProgressiveDisclosureResult(
        query=business_query,
        index_traversed=True,
        has_certified_match=has_certified,
        competing_draft_warnings=competing_draft_warnings,
        matches=matches,
    ).model_dump()


def dry_run_certified_kpi_sql(
    concept_id: str,
    allow_draft_for_audit: bool = False,
    bundle_dir: str | None = None,
    warehouse_db_path: str | None = None,
) -> dict[str, Any]:
    """Execute a concept's certified read-only SQL against the synthetic warehouse.

    Enforces two governance boundaries before execution:
    1. Trust-tier gate: refuses `draft` or `deprecated` concepts unless
       `allow_draft_for_audit=True` (used strictly by `conflict_validator_agent`).
    2. Read-only SQL gate: rejects any DDL/DML or multi-statement SQL.

    Args:
        concept_id: Exact OKF metric `concept_id` (e.g. `"metric.net_margin.finance"`).
        allow_draft_for_audit: Set True only when auditing draft KPI divergence.
        bundle_dir: Optional override for the OKF bundle root directory.
        warehouse_db_path: Optional override for the SQLite warehouse path.

    Returns:
        A JSON-serializable dict matching `SQLDryRunResult` on success, or
        `ToolErrorRecovery` with actionable fix hints if the concept is missing,
        uncertified, or contains unsafe SQL.
    """
    base = Path(bundle_dir).resolve() if bundle_dir else DEFAULT_CONFIG.okf_bundle_dir
    db_path = (
        Path(warehouse_db_path).resolve()
        if warehouse_db_path
        else DEFAULT_CONFIG.warehouse_db_path
    )

    found_fm: OKFConceptFrontmatter | None = None
    found_rel_path = ""
    for md_file in sorted((base / "metrics").glob("*.md")):
        try:
            raw_fm, _ = _split_frontmatter(md_file.read_text(encoding="utf-8"))
            fm = OKFConceptFrontmatter(**raw_fm)
            if fm.concept_id == concept_id:
                found_fm = fm
                found_rel_path = f"metrics/{md_file.name}"
                break
        except Exception:
            continue

    if found_fm is None:
        return ToolErrorRecovery(
            error_code="CONCEPT_ID_NOT_FOUND",
            message=f"No OKF metric found with concept_id '{concept_id}'.",
            actionable_fix_hints=[
                "Call `query_okf_progressive_disclosure` first to look up valid concept_ids.",
                "Use exact IDs such as 'metric.net_margin.finance' or 'metric.arr.finance'.",
            ],
            suggested_next_tool="query_okf_progressive_disclosure",
            example_valid_input={"concept_id": "metric.net_margin.finance"},
        ).model_dump()

    if found_fm.trust_tier != "certified" and not allow_draft_for_audit:
        return ToolErrorRecovery(
            error_code="UNCERTIFIED_CONCEPT_BLOCKED",
            message=(
                f"Execution blocked: '{concept_id}' has trust_tier='{found_fm.trust_tier}'. "
                "Executive queries require a 'certified' OKF concept."
            ),
            actionable_fix_hints=[
                "Use the certified counterpart concept_id (e.g. 'metric.net_margin.finance').",
                "If auditing a conflict, explicitly pass allow_draft_for_audit=True.",
                "To promote a draft concept, escalate to a Data Steward via `approve_kpi_resolution_proposal`.",
            ],
            suggested_next_tool="detect_kpi_formula_conflict",
        ).model_dump()

    if not found_fm.certified_sql:
        return ToolErrorRecovery(
            error_code="MISSING_CERTIFIED_SQL",
            message=f"Concept '{concept_id}' does not define a 'certified_sql' query.",
            actionable_fix_hints=[
                "Curate and attach a valid read-only SELECT query to this OKF concept.",
            ],
            suggested_next_tool="curate_okf_concept_document",
        ).model_dump()

    try:
        safe_sql = _validate_readonly_sql(found_fm.certified_sql)
    except ValueError as exc:
        return ToolErrorRecovery(
            error_code="UNSAFE_SQL_BLOCKED",
            message=f"SQL security guardrail blocked query for '{concept_id}': {exc}",
            actionable_fix_hints=[
                "Ensure certified_sql is a single read-only SELECT or WITH statement.",
            ],
            suggested_next_tool="validate_okf_concept_frontmatter",
        ).model_dump()

    if not db_path.exists():
        return ToolErrorRecovery(
            error_code="WAREHOUSE_DB_NOT_FOUND",
            message=f"Synthetic warehouse database not found at '{db_path}'.",
            actionable_fix_hints=[
                "Run `python -m data.synthetic.seed_warehouse` to initialize the synthetic warehouse.",
            ],
            suggested_next_tool=None,
        ).model_dump()

    try:
        # Open SQLite in read-only URI mode for defense-in-depth
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.execute(safe_sql)
            fetched = cursor.fetchmany(50)
            col_names = [desc[0] for desc in (cursor.description or [])]
            rows = [dict(row) for row in fetched]
        finally:
            conn.close()
    except sqlite3.Error:
        # Never expose raw SQL engine internals to end users (secure coding rule)
        return ToolErrorRecovery(
            error_code="SQL_EXECUTION_FAILED",
            message=f"Dry-run query execution failed for concept '{concept_id}'.",
            actionable_fix_hints=[
                "Verify referenced table and column names against OKF table concepts in tables/*.md.",
                "Run `validate_okf_concept_frontmatter` to confirm schema integrity.",
            ],
            suggested_next_tool="validate_okf_concept_frontmatter",
        ).model_dump()

    return SQLDryRunResult(
        concept_id=found_fm.concept_id,
        trust_tier=found_fm.trust_tier,
        executed_sql=safe_sql,
        row_count=len(rows),
        columns=col_names,
        rows=rows,
        citation=f"[{found_fm.concept_id} | {found_fm.trust_tier} | {found_rel_path}]",
    ).model_dump()


def curate_okf_concept_document(
    concept_id: str,
    concept_type: Literal["metric", "table"],
    canonical_name: str,
    department: str,
    trust_tier: Literal["certified", "draft", "deprecated"],
    owner: str,
    freshness_sla_hours: int,
    markdown_body: str,
    formula_expression: str | None = None,
    certified_sql: str | None = None,
    source_tables: list[str] | None = None,
    hitl_approved: bool = False,
    steward_approval_token: str | None = None,
    bundle_dir: str | None = None,
) -> dict[str, Any]:
    """Create or update an OKF v0.3 YAML+Markdown concept file in the OKF bundle.

    NOTE: This is a mutating write tool guarded by the HITL `before_tool_callback`
    in `agents/plugins/guardrails.py`. Calls without explicit human steward approval
    (`hitl_approved=True` and a non-empty `steward_approval_token`) are blocked.

    Args:
        concept_id: Valid OKF ID (e.g. `"metric.gross_margin.finance"`).
        concept_type: Either `"metric"` or `"table"`.
        canonical_name: Human-readable metric or table name.
        department: Owning business department.
        trust_tier: Governance status (`"draft"` recommended for new proposals).
        owner: Steward email or group identifier.
        freshness_sla_hours: Staleness SLA in hours (1–8760).
        markdown_body: Documentation body explaining business definition & notes.
        formula_expression: Canonical formula (required when `concept_type == "metric"`).
        certified_sql: Read-only SELECT/WITH SQL query (optional for tables).
        source_tables: List of underlying warehouse tables.
        hitl_approved: Must be True after human Data Steward approval.
        steward_approval_token: Audit token supplied by the approving steward.
        bundle_dir: Optional override for the OKF bundle root directory.

    Returns:
        A JSON-serializable dict matching `CurateConceptResult` on success, or
        `ToolErrorRecovery` if validation or HITL authorization fails.
    """
    if not hitl_approved or not (steward_approval_token or "").strip():
        return ToolErrorRecovery(
            error_code="HITL_APPROVAL_REQUIRED",
            message=(
                f"Write blocked for '{concept_id}': Human-in-the-Loop Data Steward approval "
                "is required before mutating the OKF knowledge bundle."
            ),
            actionable_fix_hints=[
                "Present the proposed OKF concept YAML and SQL to a Data Steward for review.",
                "Re-invoke `curate_okf_concept_document` only after receiving hitl_approved=True "
                "and a valid steward_approval_token.",
            ],
            suggested_next_tool=None,
        ).model_dump()

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if certified_sql:
        try:
            _validate_readonly_sql(certified_sql)
        except ValueError as exc:
            return ToolErrorRecovery(
                error_code="UNSAFE_SQL_BLOCKED",
                message=f"Cannot curate concept '{concept_id}' with unsafe SQL: {exc}",
                actionable_fix_hints=[
                    "Supply a single read-only SELECT or WITH query for certified_sql."
                ],
                suggested_next_tool="validate_okf_concept_frontmatter",
            ).model_dump()

    try:
        fm = OKFConceptFrontmatter(
            okf_version="0.3",
            concept_id=concept_id,
            concept_type=concept_type,
            canonical_name=canonical_name,
            department=department,
            trust_tier=trust_tier,
            owner=owner,
            freshness_sla_hours=freshness_sla_hours,
            last_verified_at=now_iso,
            source_tables=source_tables or [],
            formula_expression=formula_expression,
            certified_sql=certified_sql,
        )
    except ValidationError as exc:
        return ToolErrorRecovery(
            error_code="FRONTMATTER_SCHEMA_VIOLATION",
            message=f"Proposed OKF concept failed schema validation: {exc}",
            actionable_fix_hints=[
                "Check concept_id pattern: 'metric.<name>.<dept>' or 'table.<name>'.",
                "Ensure freshness_sla_hours is between 1 and 8760.",
            ],
            suggested_next_tool="validate_okf_concept_frontmatter",
        ).model_dump()

    base = Path(bundle_dir).resolve() if bundle_dir else DEFAULT_CONFIG.okf_bundle_dir
    subdir = "metrics" if concept_type == "metric" else "tables"
    safe_stem = re.sub(r"[^a-z0-9_]", "_", concept_id.split(".", 1)[1].lower())
    rel_path = f"{subdir}/{safe_stem}.md"
    target = _safe_resolve_under(base, rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    fm_dict = fm.model_dump(exclude_none=True)
    # Remove empty lists for clean YAML
    fm_dict = {k: v for k, v in fm_dict.items() if v != []}
    yaml_block = yaml.safe_dump(fm_dict, sort_keys=False).strip()
    content = f"---\n{yaml_block}\n---\n\n{markdown_body.strip()}\n"
    target.write_text(content, encoding="utf-8")

    return CurateConceptResult(
        concept_id=fm.concept_id,
        written_path=rel_path,
        trust_tier=fm.trust_tier,
        index_rebuild_recommended=True,
    ).model_dump()


def rebuild_okf_index(
    hitl_approved: bool = False,
    steward_approval_token: str | None = None,
    bundle_dir: str | None = None,
) -> dict[str, Any]:
    """Rebuild `okf_bundle/index.md` from all valid `metrics/*.md` and `tables/*.md` concepts.

    Ensures the progressive-disclosure entry point stays strictly synchronized with the
    underlying OKF concept files. Guarded by HITL steward approval.

    Args:
        hitl_approved: Must be True after Data Steward confirmation.
        steward_approval_token: Audit token supplied by the approving steward.
        bundle_dir: Optional override for the OKF bundle root directory.

    Returns:
        A JSON-serializable dict matching `RebuildIndexResult` or `ToolErrorRecovery`.
    """
    if not hitl_approved or not (steward_approval_token or "").strip():
        return ToolErrorRecovery(
            error_code="HITL_APPROVAL_REQUIRED",
            message="Rebuilding index.md requires Human-in-the-Loop Data Steward approval.",
            actionable_fix_hints=[
                "Request steward approval before regenerating okf_bundle/index.md."
            ],
        ).model_dump()

    base = Path(bundle_dir).resolve() if bundle_dir else DEFAULT_CONFIG.okf_bundle_dir
    metrics_rows: list[str] = []
    tables_rows: list[str] = []

    for md_file in sorted((base / "metrics").glob("*.md")):
        try:
            raw_fm, _ = _split_frontmatter(md_file.read_text(encoding="utf-8"))
            fm = OKFConceptFrontmatter(**raw_fm)
            rel = f"metrics/{md_file.name}"
            metrics_rows.append(
                f"| `{fm.concept_id}` | {fm.canonical_name} | {fm.department} | "
                f"`{fm.trust_tier}` | [{rel}]({rel}) |"
            )
        except Exception:
            continue

    for md_file in sorted((base / "tables").glob("*.md")):
        try:
            raw_fm, _ = _split_frontmatter(md_file.read_text(encoding="utf-8"))
            fm = OKFConceptFrontmatter(**raw_fm)
            rel = f"tables/{md_file.name}"
            tables_rows.append(
                f"| `{fm.concept_id}` | `{fm.canonical_name}` | `{fm.trust_tier}` | [{rel}]({rel}) |"
            )
        except Exception:
            continue

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    index_md = (
        "---\n"
        'okf_version: "0.3"\n'
        'bundle_id: "acme-enterprise-semantic-layer"\n'
        'title: "Acme Enterprise OKF Knowledge Index"\n'
        f'updated_at: "{now_iso}"\n'
        'steward: "data-governance-board@acme-example.internal"\n'
        "---\n\n"
        "# Acme Enterprise OKF Knowledge Index\n\n"
        "Progressive disclosure entry point. Agents MUST inspect this index before opening individual concept documents.\n\n"
        "## Metrics\n\n"
        "| Concept ID | Metric Name | Department | Trust Tier | Path |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
        + "\n".join(metrics_rows)
        + "\n\n## Tables\n\n"
        "| Concept ID | Table Name | Trust Tier | Path |\n"
        "| :--- | :--- | :--- | :--- |\n"
        + "\n".join(tables_rows)
        + "\n"
    )
    index_path = base / "index.md"
    index_path.write_text(index_md, encoding="utf-8")

    return RebuildIndexResult(
        index_path="index.md",
        metrics_indexed=len(metrics_rows),
        tables_indexed=len(tables_rows),
    ).model_dump()


def approve_kpi_resolution_proposal(
    canonical_name: str,
    authoritative_concept_id: str,
    steward_id: str,
    hitl_approved: bool = False,
    steward_approval_token: str | None = None,
    bundle_dir: str | None = None,
) -> dict[str, Any]:
    """Promote one KPI concept to `certified` and deprecate competing conflicting concepts.

    Used after `detect_kpi_formula_conflict` surfaces cross-department divergence and a
    human Data Steward approves the canonical definition.

    Args:
        canonical_name: Business KPI name being resolved (e.g. `"Net Margin"`).
        authoritative_concept_id: Concept ID selected as the single source of truth.
        steward_id: Identifier of the approving Data Steward.
        hitl_approved: Must be True after explicit human confirmation.
        steward_approval_token: Non-empty approval token for audit traceability.
        bundle_dir: Optional override for the OKF bundle root directory.

    Returns:
        A JSON-serializable dict matching `ApprovalResolutionResult` or `ToolErrorRecovery`.
    """
    if not hitl_approved or not (steward_approval_token or "").strip():
        return ToolErrorRecovery(
            error_code="HITL_APPROVAL_REQUIRED",
            message=(
                f"Resolution blocked for '{canonical_name}': Data Steward HITL confirmation "
                "is mandatory before certifying or deprecating KPI concepts."
            ),
            actionable_fix_hints=[
                "Ask the Data Steward to confirm the authoritative concept_id.",
                "Provide hitl_approved=True and a non-empty steward_approval_token.",
            ],
        ).model_dump()

    base = Path(bundle_dir).resolve() if bundle_dir else DEFAULT_CONFIG.okf_bundle_dir
    metrics_dir = base / "metrics"
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    matched_files: list[tuple[Path, dict[str, Any], str]] = []
    for md_file in sorted(metrics_dir.glob("*.md")):
        try:
            raw_fm, body = _split_frontmatter(md_file.read_text(encoding="utf-8"))
            if str(raw_fm.get("canonical_name", "")).strip().lower() == canonical_name.strip().lower():
                matched_files.append((md_file, raw_fm, body))
        except Exception:
            continue

    if not any(fm.get("concept_id") == authoritative_concept_id for _, fm, _ in matched_files):
        return ToolErrorRecovery(
            error_code="AUTHORITATIVE_CONCEPT_NOT_FOUND",
            message=(
                f"Concept '{authoritative_concept_id}' was not found under KPI '{canonical_name}'."
            ),
            actionable_fix_hints=[
                "Run `detect_kpi_formula_conflict` to inspect valid concept_ids for this KPI."
            ],
            suggested_next_tool="detect_kpi_formula_conflict",
        ).model_dump()

    deprecated_ids: list[str] = []
    for md_file, raw_fm, body in matched_files:
        cid = str(raw_fm["concept_id"])
        if cid == authoritative_concept_id:
            raw_fm["trust_tier"] = "certified"
            raw_fm["last_verified_at"] = now_iso
        else:
            raw_fm["trust_tier"] = "deprecated"
            deprecated_ids.append(cid)
        yaml_block = yaml.safe_dump(raw_fm, sort_keys=False).strip()
        md_file.write_text(f"---\n{yaml_block}\n---\n\n{body}\n", encoding="utf-8")

    return ApprovalResolutionResult(
        canonical_name=canonical_name,
        promoted_concept_id=authoritative_concept_id,
        deprecated_concept_ids=deprecated_ids,
        steward_id=steward_id,
        approved_at=now_iso,
    ).model_dump()
