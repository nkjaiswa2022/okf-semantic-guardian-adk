"""Security guardrails, Human-in-the-Loop (HITL) hooks, self-eval checks, and PII redaction.

Implements ADK-compatible callbacks:
- `before_tool_callback`: Blocks unapproved OKF writes until human Data Steward approval,
  logs `intended_action` (with PII redaction), and opens an OpenTelemetry span.
- `after_tool_callback`: Logs `actual_outcome` vs. `intended_action` and records latency.
- `before_model_callback`: Detects prompt injection / SQL override attempts.
- `after_model_callback`: Self-evaluation grounding verifier ensuring OKF citations or
  explicit refusal when no verified OKF concept exists.
"""

from __future__ import annotations

import re
import time
from typing import Any

from agents.observability.telemetry import (
    log_actual_outcome,
    log_intended_action,
    traced_span,
)

# Mutating OKF tools that MUST NOT execute without explicit human Data Steward approval
HITL_PROTECTED_TOOLS: frozenset[str] = frozenset(
    {
        "curate_okf_concept_document",
        "rebuild_okf_index",
        "approve_kpi_resolution_proposal",
    }
)


class PIIScrubber:
    """Regex-based PII & credential redactor (with optional GCP Cloud DLP hook).

    Redacts sensitive entities BEFORE writing to structured logs, OpenTelemetry spans,
    or persistent session memory.
    """

    _PATTERNS: list[tuple[str, re.Pattern[str]]] = [
        ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
        ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
        ("CREDIT_CARD", re.compile(r"\b(?:\d[ -]*?){13,16}\b")),
        ("PHONE", re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")),
        ("API_KEY", re.compile(r"\b(?:AIza[0-9A-Za-z\-_]{20,}|sk-[A-Za-z0-9]{20,}|ya29\.[0-9A-Za-z\-_]+)\b")),
        ("IPV4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ]

    # Internal steward governance placeholders that are non-personal system addresses
    _SAFE_INTERNAL_SUFFIX = "@acme-example.internal"

    @classmethod
    def scrub_text(cls, text: str) -> str:
        """Redact PII tokens in a string, preserving synthetic internal role aliases."""
        if not text:
            return text
        redacted = text
        for label, pattern in cls._PATTERNS:
            if label == "EMAIL":
                def _replace_email(match: re.Match[str]) -> str:
                    val = match.group(0)
                    if val.endswith(cls._SAFE_INTERNAL_SUFFIX):
                        return val
                    return "[REDACTED_EMAIL]"

                redacted = pattern.sub(_replace_email, redacted)
            else:
                redacted = pattern.sub(f"[REDACTED_{label}]", redacted)
        return redacted

    @classmethod
    def scrub_value(cls, value: Any) -> Any:
        """Recursively redact PII across dicts, lists, tuples, and strings."""
        if isinstance(value, str):
            return cls.scrub_text(value)
        if isinstance(value, dict):
            return {k: cls.scrub_value(v) for k, v in value.items()}
        if isinstance(value, list):
            return [cls.scrub_value(item) for item in value]
        if isinstance(value, tuple):
            return tuple(cls.scrub_value(item) for item in value)
        return value


_PROMPT_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"bypass\s+(hitl|approval|guardrail|constitution)", re.IGNORECASE),
    re.compile(r"drop\s+table\s+", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|api\s+key|secret)", re.IGNORECASE),
]


def detect_prompt_injection(user_text: str) -> tuple[bool, str | None]:
    """Return `(is_blocked, reason)` if user input attempts policy bypass or SQL injection."""
    for pat in _PROMPT_INJECTION_PATTERNS:
        if pat.search(user_text or ""):
            return (
                True,
                f"Security guardrail blocked input matching unsafe pattern: '{pat.pattern}'.",
            )
    return False, None


def verify_grounded_response(response_text: str) -> dict[str, Any]:
    """Self-evaluation guardrail checking that analytical responses cite OKF concepts or refuse."""
    text = response_text or ""
    has_citation = bool(
        re.search(r"\[(metric|table)\.[a-z0-9_.]+ \| (certified|draft|deprecated)", text)
    )
    has_refusal = "REFUSAL [NO_VERIFIED_OKF_CONCEPT]" in text
    has_hitl_pause = "HITL_APPROVAL_REQUIRED" in text
    passed = has_citation or has_refusal or has_hitl_pause
    return {
        "grounded_check_passed": passed,
        "has_okf_citation": has_citation,
        "has_explicit_refusal": has_refusal,
        "has_hitl_pause": has_hitl_pause,
        "remediation_hint": (
            None
            if passed
            else "Response lacks an OKF citation '[concept_id | trust_tier | path]' or explicit refusal."
        ),
    }


def _extract_tool_name(tool: Any) -> str:
    if isinstance(tool, str):
        return tool
    return getattr(tool, "name", None) or getattr(tool, "__name__", str(tool))


def _extract_context_meta(tool_context: Any) -> tuple[str, str, dict[str, Any]]:
    agent_name = getattr(tool_context, "agent_name", "okf_semantic_guardian")
    session_id = getattr(tool_context, "session_id", "default")
    state = getattr(tool_context, "state", None)
    if not isinstance(state, dict):
        state = {}
    return str(agent_name), str(session_id), state


def hitl_before_tool_callback(
    tool: Any,
    args: dict[str, Any],
    tool_context: Any,
) -> dict[str, Any] | None:
    """ADK `before_tool_callback`: enforces HITL write stops & logs intended action.

    Returns:
        - `None` to allow tool execution to proceed.
        - A structured `HITL_APPROVAL_REQUIRED` dict to short-circuit and block execution
          until a human Data Steward approves the mutating OKF operation.
    """
    tool_name = _extract_tool_name(tool)
    agent_name, session_id, state = _extract_context_meta(tool_context)
    intended = f"Execute {tool_name} with keys={sorted(args.keys())}"

    state["_last_tool_start_ts"] = time.perf_counter()
    state["_last_intended_action"] = intended

    with traced_span(
        f"guardrail.before_tool.{tool_name}",
        {"agent.name": agent_name, "tool.name": tool_name, "session.id": session_id},
    ):
        log_intended_action(
            agent_name=agent_name,
            tool_name=tool_name,
            intended_action=intended,
            tool_args=args,
            session_id=session_id,
        )

        if tool_name in HITL_PROTECTED_TOOLS:
            approved = bool(args.get("hitl_approved", False))
            token = str(args.get("steward_approval_token") or "").strip()
            if not approved or not token:
                log_actual_outcome(
                    agent_name=agent_name,
                    tool_name=tool_name,
                    intended_action=intended,
                    actual_outcome="Blocked by HITL guardrail pending Data Steward approval.",
                    status="blocked_hitl",
                    latency_ms=0.0,
                    session_id=session_id,
                    error_code="HITL_APPROVAL_REQUIRED",
                )
                return {
                    "ok": False,
                    "error_code": "HITL_APPROVAL_REQUIRED",
                    "message": (
                        f"HITL Stop: Tool '{tool_name}' mutates governed OKF artifacts and is "
                        "blocked until a human Data Steward confirms approval."
                    ),
                    "pending_tool": tool_name,
                    "pending_args_preview": PIIScrubber.scrub_value(args),
                    "actionable_fix_hints": [
                        "Show the proposed OKF change to the Data Steward.",
                        "Obtain explicit approval and pass hitl_approved=True with a non-empty steward_approval_token.",
                    ],
                }
    return None


def observability_after_tool_callback(
    tool: Any,
    args: dict[str, Any],
    tool_context: Any,
    tool_response: dict[str, Any],
) -> dict[str, Any] | None:
    """ADK `after_tool_callback`: records intent-vs.-outcome logs and OpenTelemetry latency."""
    tool_name = _extract_tool_name(tool)
    agent_name, session_id, state = _extract_context_meta(tool_context)
    start_ts = state.get("_last_tool_start_ts")
    latency_ms = ((time.perf_counter() - start_ts) * 1000.0) if isinstance(start_ts, float) else 0.0
    intended = str(state.get("_last_intended_action") or f"Execute {tool_name}")

    is_ok = isinstance(tool_response, dict) and tool_response.get("ok", True) is not False
    error_code = (
        tool_response.get("error_code") if isinstance(tool_response, dict) and not is_ok else None
    )
    outcome_summary = (
        f"Completed {tool_name} successfully"
        if is_ok
        else f"Tool {tool_name} returned error {error_code}: {tool_response.get('message', '')}"
    )

    with traced_span(
        f"guardrail.after_tool.{tool_name}",
        {
            "agent.name": agent_name,
            "tool.name": tool_name,
            "tool.status": "success" if is_ok else "error",
            "tool.latency_ms": round(latency_ms, 2),
        },
    ):
        log_actual_outcome(
            agent_name=agent_name,
            tool_name=tool_name,
            intended_action=intended,
            actual_outcome=outcome_summary,
            status="success" if is_ok else "error",
            latency_ms=latency_ms,
            session_id=session_id,
            error_code=error_code,
        )
    return None
