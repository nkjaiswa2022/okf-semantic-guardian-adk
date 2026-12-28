"""Golden-dataset evaluation suite (18 test cases) for OKF Semantic Guardian.

Run via:
    pytest evals/golden_kpi_eval.py -v
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from agents.agent import AGENT_REGISTRY, root_agent
from agents.config import MissingSecretError, SecretManagerProvider
from agents.memory.session_store import (
    ConversationTurn,
    PersistentOKFSessionStore,
    SlidingWindowCompactor,
)
from agents.observability.telemetry import (
    clear_telemetry_buffers,
    get_audit_events,
    get_recorded_spans,
)
from agents.orchestrator import SemanticGuardianOrchestrator
from agents.plugins.guardrails import (
    PIIScrubber,
    hitl_before_tool_callback,
    verify_grounded_response,
)
from agents.prompts.constitution import OKF_GUARDIAN_CONSTITUTION
from agents.tools.okf_tools import (
    approve_kpi_resolution_proposal,
    curate_okf_concept_document,
    detect_kpi_formula_conflict,
    dry_run_certified_kpi_sql,
    rebuild_okf_index,
    validate_okf_concept_frontmatter,
)
from data.synthetic.seed_warehouse import seed_warehouse

REPO_ROOT = Path(__file__).resolve().parent.parent
GOLDEN_DATASET_PATH = Path(__file__).resolve().parent / "golden_dataset.json"
GOLDEN_CASES: list[dict[str, Any]] = json.loads(
    GOLDEN_DATASET_PATH.read_text(encoding="utf-8")
)


@pytest.fixture()
def isolated_env(tmp_path: Path) -> dict[str, Path]:
    """Create an isolated OKF bundle copy, synthetic warehouse DB, and session DB per test."""
    clear_telemetry_buffers()
    bundle_copy = tmp_path / "okf_bundle"
    shutil.copytree(REPO_ROOT / "okf_bundle", bundle_copy)
    db_path = seed_warehouse(tmp_path / "warehouse.sqlite")
    session_db = tmp_path / "sessions.sqlite"
    return {
        "bundle_dir": bundle_copy,
        "warehouse_db": db_path,
        "session_db": session_db,
    }


# ---------------------------------------------------------------------------
# 1–6. End-to-End Golden Dataset Scenarios (Parameterized)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("case", GOLDEN_CASES, ids=[c["id"] for c in GOLDEN_CASES])
async def test_golden_end_to_end_scenarios(
    case: dict[str, Any],
    isolated_env: dict[str, Path],
) -> None:
    orch = SemanticGuardianOrchestrator(
        bundle_dir=isolated_env["bundle_dir"],
        warehouse_db_path=isolated_env["warehouse_db"],
        session_db_path=isolated_env["session_db"],
    )
    res = await orch.handle_request(case["prompt"], session_id=f"sess-{case['id']}")
    await orch.session_store.flush_pending_memories()

    assert res["intent"] == case["expected_intent"]
    assert res["routed_agent"] == case["expected_agent"]
    assert res["model_used"] == case["expected_model"]
    for expected in case["expected_substrings"]:
        assert expected in res["answer"], f"Expected '{expected}' in: {res['answer']}"
    assert res["self_eval"]["grounded_check_passed"] is True


# ---------------------------------------------------------------------------
# 7–9. Tool & Interface Design (Schemas, Validation, Guided Error Recovery)
# ---------------------------------------------------------------------------


def test_07_validate_all_okf_frontmatter_concepts(isolated_env: dict[str, Path]) -> None:
    res = validate_okf_concept_frontmatter(
        "metrics/net_margin_finance.md",
        bundle_dir=str(isolated_env["bundle_dir"]),
    )
    assert res["ok"] is True
    assert res["is_valid"] is True
    assert res["parsed_frontmatter"]["trust_tier"] == "certified"


def test_08_guided_error_recovery_on_path_traversal_and_missing_file(
    isolated_env: dict[str, Path],
) -> None:
    traversal = validate_okf_concept_frontmatter(
        "../../etc/passwd", bundle_dir=str(isolated_env["bundle_dir"])
    )
    assert traversal["ok"] is False
    assert traversal["error_code"] == "INVALID_PATH"
    assert len(traversal["actionable_fix_hints"]) >= 1

    missing = validate_okf_concept_frontmatter(
        "metrics/does_not_exist.md", bundle_dir=str(isolated_env["bundle_dir"])
    )
    assert missing["ok"] is False
    assert missing["error_code"] == "CONCEPT_FILE_NOT_FOUND"
    assert missing["suggested_next_tool"] == "query_okf_progressive_disclosure"


def test_09_draft_concept_blocked_for_executive_sql_execution(
    isolated_env: dict[str, Path],
) -> None:
    blocked = dry_run_certified_kpi_sql(
        concept_id="metric.net_margin.marketing",
        allow_draft_for_audit=False,
        bundle_dir=str(isolated_env["bundle_dir"]),
        warehouse_db_path=str(isolated_env["warehouse_db"]),
    )
    assert blocked["ok"] is False
    assert blocked["error_code"] == "UNCERTIFIED_CONCEPT_BLOCKED"

    # Auditing explicitly allowed when conflict_validator_agent sets allow_draft_for_audit=True
    audit_run = dry_run_certified_kpi_sql(
        concept_id="metric.net_margin.marketing",
        allow_draft_for_audit=True,
        bundle_dir=str(isolated_env["bundle_dir"]),
        warehouse_db_path=str(isolated_env["warehouse_db"]),
    )
    assert audit_run["ok"] is True
    assert audit_run["rows"][0]["net_margin"] != 0.5538  # Proves divergence from Finance


# ---------------------------------------------------------------------------
# 10–12. Orchestration, Multi-Agent Routing & HITL Stops
# ---------------------------------------------------------------------------


def test_10_adk_multi_agent_hierarchy_and_flash_pro_routing() -> None:
    assert root_agent.name == "semantic_coordinator"
    assert AGENT_REGISTRY["semantic_coordinator"].model == "gemini-2.5-flash"
    assert AGENT_REGISTRY["conflict_validator_agent"].model == "gemini-2.5-flash"
    assert AGENT_REGISTRY["okf_curator_agent"].model == "gemini-2.5-pro"
    assert AGENT_REGISTRY["governed_query_agent"].model == "gemini-2.5-pro"
    assert len(root_agent.sub_agents) == 3
    assert "OKF v0.2 / v0.3" in OKF_GUARDIAN_CONSTITUTION


def test_11_hitl_before_tool_callback_blocks_unapproved_okf_writes() -> None:
    class _Ctx:
        agent_name = "okf_curator_agent"
        session_id = "hitl-test"
        state: dict[str, Any] = {}

    blocked = hitl_before_tool_callback(
        curate_okf_concept_document,
        {"concept_id": "metric.gross_margin.finance", "hitl_approved": False},
        _Ctx(),
    )
    assert blocked is not None
    assert blocked["ok"] is False
    assert blocked["error_code"] == "HITL_APPROVAL_REQUIRED"


def test_12_steward_approved_curation_index_rebuild_and_conflict_resolution(
    isolated_env: dict[str, Path],
) -> None:
    bdir = str(isolated_env["bundle_dir"])
    curated = curate_okf_concept_document(
        concept_id="metric.gross_margin.finance",
        concept_type="metric",
        canonical_name="Gross Margin",
        department="Finance",
        trust_tier="draft",
        owner="finance-data-steward@acme-example.internal",
        freshness_sla_hours=24,
        markdown_body="# Gross Margin\nSynthetic test metric.",
        formula_expression="(SUM(gross_revenue) - SUM(cogs)) / NULLIF(SUM(gross_revenue), 0)",
        certified_sql="SELECT ROUND((SUM(gross_revenue) - SUM(cogs)) / NULLIF(SUM(gross_revenue), 0), 4) AS gross_margin FROM fact_orders WHERE order_status = 'completed'",
        hitl_approved=True,
        steward_approval_token="STEWARD-APR-2026-001",
        bundle_dir=bdir,
    )
    assert curated["ok"] is True

    rebuilt = rebuild_okf_index(
        hitl_approved=True,
        steward_approval_token="STEWARD-APR-2026-001",
        bundle_dir=bdir,
    )
    assert rebuilt["ok"] is True
    assert rebuilt["metrics_indexed"] == 6

    resolved = approve_kpi_resolution_proposal(
        canonical_name="Net Margin",
        authoritative_concept_id="metric.net_margin.finance",
        steward_id="cfo-data-steward",
        hitl_approved=True,
        steward_approval_token="STEWARD-APR-2026-002",
        bundle_dir=bdir,
    )
    assert resolved["ok"] is True
    assert "metric.net_margin.marketing" in resolved["deprecated_concept_ids"]

    post_audit = detect_kpi_formula_conflict("Net Margin", bundle_dir=bdir)
    assert post_audit["conflicts_found"] == 0


# ---------------------------------------------------------------------------
# 13–15. Context & Memory (Compaction, Persistence, Async Memory & Vector Search)
# ---------------------------------------------------------------------------


def test_13_sliding_window_history_compaction_preserves_pinned_decisions() -> None:
    compactor = SlidingWindowCompactor(max_turns=3, max_token_budget=500)
    turns = [
        ConversationTurn(role="system", content="Pinned steward decision: Finance Net Margin is canonical.", pinned=True),
        ConversationTurn(role="user", content="Turn 1 question about Net Margin"),
        ConversationTurn(role="assistant", content="Turn 1 answer"),
        ConversationTurn(role="user", content="Turn 2 question about Active Customer"),
        ConversationTurn(role="assistant", content="Turn 2 answer"),
        ConversationTurn(role="user", content="Turn 3 question about ARR"),
    ]
    retained, summary = compactor.compact(turns)
    assert len(retained) == 4  # 1 pinned + 3 most recent regular turns
    assert retained[0].pinned is True
    assert "Turn 1 question" in summary


@pytest.mark.asyncio
async def test_14_async_memory_consolidation_and_vector_recall(
    isolated_env: dict[str, Path],
) -> None:
    store = PersistentOKFSessionStore(db_path=isolated_env["session_db"])
    task = store.schedule_memory_consolidation(
        session_id="mem-01",
        topic="kpi:net_margin",
        memory_text="Steward jane.doe@external.com confirmed Finance Net Margin excludes CAC.",
    )
    await task
    await store.flush_pending_memories()

    recalled = store.search_semantic_memories("Finance Net Margin CAC", session_id="mem-01")
    assert len(recalled) == 1
    assert "[REDACTED_EMAIL]" in recalled[0]["memory_text"]
    assert "jane.doe@external.com" not in recalled[0]["memory_text"]


def test_15_sql_injection_blocked_in_curated_metric(isolated_env: dict[str, Path]) -> None:
    res = curate_okf_concept_document(
        concept_id="metric.bad_sql.finance",
        concept_type="metric",
        canonical_name="Bad Metric",
        department="Finance",
        trust_tier="draft",
        owner="finance-data-steward@acme-example.internal",
        freshness_sla_hours=24,
        markdown_body="# Bad Metric",
        formula_expression="1",
        certified_sql="SELECT 1; DROP TABLE fact_orders",
        hitl_approved=True,
        steward_approval_token="STEWARD-TEST",
        bundle_dir=str(isolated_env["bundle_dir"]),
    )
    assert res["ok"] is False
    assert res["error_code"] == "UNSAFE_SQL_BLOCKED"


# ---------------------------------------------------------------------------
# 16–18. Observability, PII Redaction & Secret Manager Fail-Closed
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_16_observability_emits_otel_spans_and_intent_vs_outcome_logs(
    isolated_env: dict[str, Path],
) -> None:
    orch = SemanticGuardianOrchestrator(
        bundle_dir=isolated_env["bundle_dir"],
        warehouse_db_path=isolated_env["warehouse_db"],
        session_db_path=isolated_env["session_db"],
    )
    await orch.handle_request("What is our ARR?", session_id="obs-01")
    await orch.session_store.flush_pending_memories()

    spans = get_recorded_spans()
    span_names = {s.name for s in spans}
    assert "agent.route" in span_names
    assert any(name.startswith("guardrail.before_tool.") for name in span_names)
    assert any(name.startswith("guardrail.after_tool.") for name in span_names)

    audit_events = get_audit_events()
    assert any(e["event_type"] == "intent" and "intended_action" in e for e in audit_events)
    assert any(
        e["event_type"] == "outcome" and e["intent_outcome_match"] is True
        for e in audit_events
    )


def test_17_pii_scrubber_and_self_eval_grounding_guardrail() -> None:
    raw = "Contact john@corp.com, SSN 123-45-6789, phone 555-867-5309, key AIzaSyD1234567890abcdefghijk"
    scrubbed = PIIScrubber.scrub_text(raw)
    assert "john@corp.com" not in scrubbed
    assert "123-45-6789" not in scrubbed
    assert "555-867-5309" not in scrubbed
    assert "AIzaSyD" not in scrubbed
    assert "[REDACTED_EMAIL]" in scrubbed
    assert "[REDACTED_SSN]" in scrubbed
    assert "[REDACTED_API_KEY]" in scrubbed

    ungrounded = verify_grounded_response("Net Margin is probably around 55%.")
    assert ungrounded["grounded_check_passed"] is False


def test_18_secret_manager_fails_closed_without_hardcoded_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("NON_EXISTENT_TEST_SECRET", raising=False)
    provider = SecretManagerProvider(project_id=None)
    with pytest.raises(MissingSecretError):
        provider.get_secret(
            secret_name="missing-secret",
            env_var_name="NON_EXISTENT_TEST_SECRET",
            required=True,
        )
