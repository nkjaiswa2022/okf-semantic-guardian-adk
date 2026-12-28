"""Deterministic multi-agent orchestrator for offline execution, CI, and CLI demos.

Mirrors the exact 4-agent ADK topology (`semantic_coordinator` -> `okf_curator_agent` /
`conflict_validator_agent` / `governed_query_agent`), invoking the same tools,
`hitl_before_tool_callback`, `observability_after_tool_callback`, self-eval grounding
guardrail, OpenTelemetry tracing, and async memory consolidation.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Literal

from agents.config import DEFAULT_CONFIG
from agents.memory.session_store import PersistentOKFSessionStore
from agents.observability.telemetry import traced_span
from agents.plugins.guardrails import (
    PIIScrubber,
    detect_prompt_injection,
    hitl_before_tool_callback,
    observability_after_tool_callback,
    verify_grounded_response,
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

IntentType = Literal["CURATE_OKF", "AUDIT_CONFLICTS", "QUERY_KPI"]


@dataclass
class _LocalToolContext:
    agent_name: str
    session_id: str
    state: dict[str, Any] = field(default_factory=dict)


class SemanticGuardianOrchestrator:
    """End-to-end runnable orchestrator for OKF Semantic Guardian."""

    def __init__(
        self,
        bundle_dir: Path | str | None = None,
        warehouse_db_path: Path | str | None = None,
        session_db_path: Path | str | None = None,
    ) -> None:
        self.bundle_dir = (
            str(Path(bundle_dir).resolve())
            if bundle_dir
            else str(DEFAULT_CONFIG.okf_bundle_dir)
        )
        self.warehouse_db_path = (
            str(Path(warehouse_db_path).resolve())
            if warehouse_db_path
            else str(DEFAULT_CONFIG.warehouse_db_path)
        )
        self.session_store = PersistentOKFSessionStore(db_path=session_db_path)

    @staticmethod
    def classify_intent(user_message: str) -> IntentType:
        """Flash-tier intent classification matching `semantic_coordinator`."""
        text = user_message.lower()
        if any(kw in text for kw in ("curate", "create concept", "add metric", "rebuild index", "approve resolution")):
            return "CURATE_OKF"
        if any(kw in text for kw in ("conflict", "audit", "validate", "divergent", "compare departments")):
            return "AUDIT_CONFLICTS"
        return "QUERY_KPI"

    def _invoke_guarded_tool(
        self,
        agent_name: str,
        session_id: str,
        tool_fn: Callable[..., dict[str, Any]],
        **kwargs: Any,
    ) -> dict[str, Any]:
        ctx = _LocalToolContext(agent_name=agent_name, session_id=session_id)
        blocked = hitl_before_tool_callback(tool_fn, kwargs, ctx)
        if blocked is not None:
            return blocked
        response = tool_fn(**kwargs)
        observability_after_tool_callback(tool_fn, kwargs, ctx, response)
        return response

    async def handle_request(
        self,
        user_message: str,
        session_id: str = "demo-session",
        curate_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Process a user request end-to-end with guardrails, telemetry, and async memory."""
        scrubbed_input = PIIScrubber.scrub_text(user_message)
        self.session_store.append_turn(session_id, "user", scrubbed_input)

        # 1. Security guardrail: prompt injection / SQL override check
        is_blocked, block_reason = detect_prompt_injection(user_message)
        if is_blocked:
            answer = f"SECURITY_GUARDRAIL_BLOCKED: {block_reason}"
            self.session_store.append_turn(session_id, "assistant", answer)
            return {
                "intent": "BLOCKED",
                "routed_agent": "semantic_coordinator",
                "model_used": DEFAULT_CONFIG.models.model_for_agent("semantic_coordinator"),
                "answer": answer,
                "blocked": True,
                "self_eval": {"grounded_check_passed": True, "security_blocked": True},
            }

        # 2. Root routing (Flash model tier)
        with traced_span("agent.route", {"session.id": session_id}):
            intent = self.classify_intent(user_message)

        if intent == "AUDIT_CONFLICTS":
            agent_name = "conflict_validator_agent"
            model_used = DEFAULT_CONFIG.models.model_for_agent(agent_name)
            conflict_res = self._invoke_guarded_tool(
                agent_name,
                session_id,
                detect_kpi_formula_conflict,
                bundle_dir=self.bundle_dir,
            )
            lines = [
                f"Audited {conflict_res.get('scanned_metrics_count', 0)} OKF metrics; "
                f"found {conflict_res.get('conflicts_found', 0)} cross-department KPI conflict(s)."
            ]
            for c in conflict_res.get("conflicts", []):
                defs = ", ".join(
                    f"[{d['concept_id']} | {d['trust_tier']} | {d['file_path']}]"
                    for d in c["divergent_definitions"]
                )
                lines.append(
                    f"- **{c['canonical_name']}** (severity={c['severity']}): {defs}. "
                    f"Guidance: {c['resolution_guidance']}"
                )
            answer = "\n".join(lines)
            tool_outputs = {"conflict_report": conflict_res}

        elif intent == "CURATE_OKF":
            agent_name = "okf_curator_agent"
            model_used = DEFAULT_CONFIG.models.model_for_agent(agent_name)
            payload = dict(curate_payload or {})
            payload.setdefault("bundle_dir", self.bundle_dir)
            if "authoritative_concept_id" in payload:
                res = self._invoke_guarded_tool(
                    agent_name, session_id, approve_kpi_resolution_proposal, **payload
                )
            elif "rebuild_index" in payload:
                res = self._invoke_guarded_tool(
                    agent_name,
                    session_id,
                    rebuild_okf_index,
                    hitl_approved=payload.get("hitl_approved", False),
                    steward_approval_token=payload.get("steward_approval_token"),
                    bundle_dir=self.bundle_dir,
                )
            else:
                res = self._invoke_guarded_tool(
                    agent_name, session_id, curate_okf_concept_document, **payload
                )
            if res.get("ok") is False:
                answer = f"{res['error_code']}: {res['message']}"
            else:
                cid = res.get("concept_id") or res.get("promoted_concept_id") or "index.md"
                tier = res.get("trust_tier", "certified")
                path = res.get("written_path") or res.get("index_path") or "metrics/"
                answer = f"Curated OKF artifact [{cid} | {tier} | {path}] successfully."
            tool_outputs = {"curation_result": res}

        else:  # QUERY_KPI
            agent_name = "governed_query_agent"
            model_used = DEFAULT_CONFIG.models.model_for_agent(agent_name)
            disclosure = self._invoke_guarded_tool(
                agent_name,
                session_id,
                query_okf_progressive_disclosure,
                business_query=user_message,
                bundle_dir=self.bundle_dir,
            )
            if disclosure.get("ok") is False:
                answer = disclosure["message"]
                tool_outputs = {"progressive_disclosure": disclosure}
            else:
                certified = [
                    m for m in disclosure["matches"] if m["trust_tier"] == "certified"
                ]
                if not certified:
                    top = disclosure["matches"][0]
                    answer = (
                        f"REFUSAL [NO_VERIFIED_OKF_CONCEPT]: Only non-certified concept "
                        f"{top['citation']} exists for '{user_message}'. Steward certification required."
                    )
                    tool_outputs = {"progressive_disclosure": disclosure}
                else:
                    primary = certified[0]
                    sql_res = self._invoke_guarded_tool(
                        agent_name,
                        session_id,
                        dry_run_certified_kpi_sql,
                        concept_id=primary["concept_id"],
                        bundle_dir=self.bundle_dir,
                        warehouse_db_path=self.warehouse_db_path,
                    )
                    warnings = disclosure.get("competing_draft_warnings", [])
                    warn_txt = f" Warning: {' '.join(warnings)}" if warnings else ""
                    answer = (
                        f"{primary['canonical_name']} ({primary['department']}): "
                        f"{sql_res.get('rows', [])} — Citation: {primary['citation']}.{warn_txt}"
                    )
                    tool_outputs = {
                        "progressive_disclosure": disclosure,
                        "sql_dry_run": sql_res,
                    }

        # 3. Self-evaluation grounding guardrail
        self_eval = verify_grounded_response(answer)

        # 4. Persist turn & schedule non-blocking async memory consolidation
        self.session_store.append_turn(session_id, "assistant", answer)
        self.session_store.schedule_memory_consolidation(
            session_id=session_id,
            topic=f"{intent}:{agent_name}",
            memory_text=f"User asked: {scrubbed_input} | Outcome: {answer}",
        )

        return {
            "intent": intent,
            "routed_agent": agent_name,
            "model_used": model_used,
            "answer": answer,
            "blocked": False,
            "self_eval": self_eval,
            "tool_outputs": tool_outputs,
        }

    def validate_all_concepts(self) -> list[dict[str, Any]]:
        """Helper to validate every OKF concept file in the bundle."""
        base = Path(self.bundle_dir)
        results = []
        for folder in ("metrics", "tables"):
            for md in sorted((base / folder).glob("*.md")):
                rel = f"{folder}/{md.name}"
                results.append(
                    validate_okf_concept_frontmatter(rel, bundle_dir=self.bundle_dir)
                )
        return results


async def _quick_smoke() -> None:
    orch = SemanticGuardianOrchestrator()
    res = await orch.handle_request("Audit cross-department KPI conflicts")
    print(res["answer"])
    await orch.session_store.flush_pending_memories()


if __name__ == "__main__":
    asyncio.run(_quick_smoke())
