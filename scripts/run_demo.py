"""End-to-end runnable demo of OKF Semantic Guardian using synthetic data.

Demonstrates end-to-end OKF governance, multi-agent routing, and observability live:
1. Synthetic warehouse seeding & OKF frontmatter validation
2. Cross-department KPI conflict detection (Finance vs. Marketing)
3. Governed NL2SQL progressive disclosure (`index.md` -> concept `.md`) with citations
4. Refusal on unverified KPIs (`REFUSAL [NO_VERIFIED_OKF_CONCEPT]`)
5. Human-in-the-Loop (HITL) write stop & steward-approved curation
6. PII redaction, Intent-vs.-Outcome JSON logs, OTel spans, and async memory recall
"""

from __future__ import annotations

import asyncio
import json

from agents.observability.telemetry import get_audit_events, get_recorded_spans
from agents.orchestrator import SemanticGuardianOrchestrator
from data.synthetic.seed_warehouse import seed_warehouse


async def run_end_to_end_demo() -> None:
    db_path = seed_warehouse()
    print(f"[1/6] Seeded synthetic enterprise warehouse at: {db_path}")

    orch = SemanticGuardianOrchestrator(warehouse_db_path=db_path)
    session_id = "okf-guardian-demo"

    print("\n[2/6] Validating all OKF v0.3 concept documents...")
    validations = orch.validate_all_concepts()
    valid_count = sum(1 for v in validations if v.get("ok") and v.get("is_valid"))
    print(f"      Validated {valid_count}/{len(validations)} OKF concepts successfully.")

    print("\n[3/6] Auditing cross-department KPI conflicts (conflict_validator_agent / Flash)...")
    audit = await orch.handle_request(
        "Audit all cross-department KPI formula conflicts for Net Margin and Active Customer",
        session_id=session_id,
    )
    print(f"      Routed to: {audit['routed_agent']} ({audit['model_used']})")
    print(f"      Answer:\n{audit['answer']}")

    print("\n[4/6] Querying governed KPI via progressive disclosure (governed_query_agent / Pro)...")
    kpi_res = await orch.handle_request(
        "What is our Net Margin? Please notify analyst@external-corp.com with SSN 123-45-6789.",
        session_id=session_id,
    )
    print(f"      Routed to: {kpi_res['routed_agent']} ({kpi_res['model_used']})")
    print(f"      Answer: {kpi_res['answer']}")
    print(f"      Self-eval check: {kpi_res['self_eval']}")

    print("\n[5/6] Testing mandatory refusal on unverified KPI...")
    refusal = await orch.handle_request(
        "What is our Customer Lifetime Value (LTV) ratio?",
        session_id=session_id,
    )
    print(f"      Answer: {refusal['answer']}")

    print("\n[6/6] Testing HITL write stop (unapproved OKF curation blocked)...")
    hitl_block = await orch.handle_request(
        "Curate a new OKF concept for Gross Margin",
        session_id=session_id,
        curate_payload={
            "concept_id": "metric.gross_margin.finance",
            "concept_type": "metric",
            "canonical_name": "Gross Margin",
            "department": "Finance",
            "trust_tier": "draft",
            "owner": "finance-data-steward@acme-example.internal",
            "freshness_sla_hours": 24,
            "markdown_body": "# Gross Margin\nDraft metric pending approval.",
            "formula_expression": "(SUM(gross_revenue) - SUM(cogs)) / NULLIF(SUM(gross_revenue), 0)",
            "certified_sql": "SELECT ROUND((SUM(gross_revenue) - SUM(cogs)) / NULLIF(SUM(gross_revenue), 0), 4) AS gross_margin FROM fact_orders WHERE order_status = 'completed'",
            "hitl_approved": False,
        },
    )
    print(f"      Answer: {hitl_block['answer']}")

    await orch.session_store.flush_pending_memories()
    recalled = orch.session_store.search_semantic_memories("Net Margin", session_id=session_id)
    print("\n--- Observability & Memory Verification ---")
    print(f"Recorded OTel Spans: {len(get_recorded_spans())}")
    print(f"Recorded Intent/Outcome Audit Events: {len(get_audit_events())}")
    print(f"Recalled PII-scrubbed semantic memories: {json.dumps(recalled[:1], indent=2)}")


if __name__ == "__main__":
    asyncio.run(run_end_to_end_demo())
