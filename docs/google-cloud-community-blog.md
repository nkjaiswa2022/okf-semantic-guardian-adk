# Stop NL2SQL Hallucinations: Building an Enterprise KPI Governance Agent with Google ADK and the Open Knowledge Format (OKF)

*How to combine multi-agent Flash/Pro routing, progressive disclosure, Human-in-the-Loop guardrails, and OpenTelemetry tracing to serve trustworthy enterprise analytics.*

**Tags:** `Google Cloud`, `Agent Development Kit`, `Gemini`, `Data Governance`, `NL2SQL`, `Open Knowledge Format`

---

## The Enterprise KPI Drift Problem

Ask Finance and Marketing the same simple question — *"What is our Net Margin?"* or *"How many Active Customers do we have?"* — and you will often get two different numbers.

In our synthetic enterprise dataset:
* **Finance (Certified)** defines **Net Margin** on completed orders after deducting discounts, refunds, and COGS — excluding Marketing CAC (tracked under OpEx). Result: **55.38%**.
* **Marketing (Draft)** defines **Net Margin** by subtracting allocated Marketing CAC from gross revenue and COGS, without deducting discounts or refunds. Result: a conflicting number.
* **Active Customer** diverges just as sharply: Finance requires a completed order in the last 90 days (`is_churned = 0`), while Marketing counts any portal login in the last 30 days.

When you point a standard Natural-Language-to-SQL (NL2SQL) agent directly at raw warehouse tables, it has no way of knowing which formula is authoritative. Worse, when asked about an undocumented KPI like *Customer Lifetime Value (LTV)*, many agents happily invent a plausible-sounding SQL query and present a hallucinated answer with complete confidence.

## Why Open Knowledge Format (OKF) + Google ADK?

The [Open Knowledge Format (OKF)](https://github.com/GoogleCloudPlatform/open-knowledge-format) is an open, vendor-neutral specification for storing enterprise catalog and semantic knowledge as human-readable **Markdown files with YAML frontmatter**, structured around an `index.md` **progressive disclosure** entry point and explicit `trust_tier` / freshness metadata.

Pairing OKF with Google's **Agent Development Kit (ADK)** lets us separate governance concerns across specialized agents, route lightweight vs. reasoning-heavy work across **Gemini 2.5 Flash** and **Gemini 2.5 Pro**, and enforce deterministic security and Human-in-the-Loop (HITL) policies at the tool boundary.

---

## Architecture: OKF Semantic Guardian

```mermaid
flowchart TD
    User["Business User / Data Steward"] --> Coord["semantic_coordinator<br/>(gemini-2.5-flash)<br/>Intent Router & Session State"]
    Coord -->|CURATE_OKF| Curator["okf_curator_agent<br/>(gemini-2.5-pro)<br/>OKF YAML+MD Synthesis"]
    Coord -->|AUDIT_CONFLICTS| Validator["conflict_validator_agent<br/>(gemini-2.5-flash)<br/>Schema & Conflict Audit"]
    Coord -->|QUERY_KPI| Query["governed_query_agent<br/>(gemini-2.5-pro)<br/>Progressive Disclosure NL2SQL"]
    Curator --> HITL["ADK before_tool_callback<br/>HITL Stop + PII Scrubber + OTel"]
    Validator --> HITL
    Query --> HITL
    HITL --> OKF[("okf_bundle/<br/>index.md -> metrics/ & tables/")]
    HITL --> DB[("Warehouse<br/>BigQuery / SQLite")]
```

### Flash vs. Pro Model Routing

Not every step in an enterprise agent workflow needs the heaviest reasoning model. We define an explicit `ModelRoutingPolicy` in `agents/config.py`:

* **`semantic_coordinator` (`gemini-2.5-flash`)** — Low-latency intent router classifying requests into `CURATE_OKF`, `AUDIT_CONFLICTS`, or `QUERY_KPI`.
* **`conflict_validator_agent` (`gemini-2.5-flash`)** — Fast frontmatter validation, cross-department KPI formula conflict detection, and read-only SQL dry-runs.
* **`okf_curator_agent` (`gemini-2.5-pro`)** — Deep synthesis of raw DDL + departmental policy documents into OKF v0.3 YAML+Markdown concepts.
* **`governed_query_agent` (`gemini-2.5-pro`)** — Progressive disclosure traversal (`index.md` → concept `.md`), trust-tier enforcement, and grounded analytics with mandatory citations.

---

## Five Production Patterns That Make It Enterprise-Ready

### 1. Progressive Disclosure & Mandatory Refusals
Instead of stuffing dozens of raw `CREATE TABLE` schemas into the prompt window, `governed_query_agent` always calls `query_okf_progressive_disclosure` to inspect `okf_bundle/index.md` first and open only the matching concept `.md` files.

Each OKF metric document carries strict YAML frontmatter validated by Pydantic v2 (`extra="forbid"`):

```yaml
---
okf_version: "0.3"
concept_id: "metric.net_margin.finance"
concept_type: "metric"
canonical_name: "Net Margin"
department: "Finance"
trust_tier: "certified"
owner: "finance-data-steward@acme-example.internal"
freshness_sla_hours: 24
last_verified_at: "2026-12-20T00:00:00Z"
source_tables:
  - "fact_orders"
formula_expression: "(SUM(gross_revenue - discount_amount - refund_amount) - SUM(cogs)) / NULLIF(SUM(gross_revenue - discount_amount - refund_amount), 0)"
---
```

* If a **`certified`** concept exists, the agent executes its read-only SQL and cites `[metric.net_margin.finance | certified | metrics/net_margin_finance.md]`, while also warning if a competing `draft` exists.
* If **no verified OKF concept exists** (e.g., someone asks for *LTV payback period*), the agent refuses rather than hallucinating:
  > `REFUSAL [NO_VERIFIED_OKF_CONCEPT]: No OKF concept in index.md matches 'What is our Customer Lifetime Value (LTV) ratio?'.`

### 2. Human-in-the-Loop (HITL) Write Protection via ADK Callbacks
An agent should never silently overwrite certified KPI definitions or mutate the enterprise semantic layer. Using ADK's `before_tool_callback` (`agents/plugins/guardrails.py`), any mutating OKF tool (`curate_okf_concept_document`, `rebuild_okf_index`, `approve_kpi_resolution_proposal`) is intercepted before execution:

```python
if tool_name in HITL_PROTECTED_TOOLS:
    approved = bool(args.get("hitl_approved", False))
    token = str(args.get("steward_approval_token") or "").strip()
    if not approved or not token:
        return {
            "ok": False,
            "error_code": "HITL_APPROVAL_REQUIRED",
            "message": f"HITL Stop: Tool '{tool_name}' requires Data Steward approval.",
        }
```

### 3. Guided Error Recovery on Every Tool
When a tool encounters an invalid path, missing concept, uncertified metric, or unsafe SQL statement, it returns a structured `ToolErrorRecovery` payload with `error_code`, `actionable_fix_hints`, and `suggested_next_tool` — allowing the calling agent to self-correct cleanly without leaking raw database internals.

### 4. Bounded Context, Persistent Memory & Async Consolidation
Long governance sessions can quickly bloat context windows. In `agents/memory/session_store.py`:
* **`SlidingWindowCompactor`** folds evicted turns into a rolling summary while preserving pinned Data Steward decisions.
* **`PersistentOKFSessionStore`** persists session state and token-vector semantic memories in SQLite (with native ADK `DatabaseSessionService` support).
* **`asyncio.create_task()`** consolidates semantic memories asynchronously in the background so user latency stays low.

### 5. Intent-vs.-Outcome Structured Logs, OpenTelemetry & PII Redaction
In enterprise environments, you need to prove *what the agent intended to do*, *what actually happened*, and *that no customer PII leaked into telemetry*.

* Every tool call emits a `structlog` JSON `tool.intent` event in `before_tool_callback` and a `tool.outcome` event (with `intent_outcome_match` and `latency_ms`) in `after_tool_callback`, automatically correlated with OpenTelemetry `trace_id` and `span_id`.
* A `PIIScrubber` processor redacts emails, SSNs, phone numbers, credit cards, IPv4 addresses, and API keys **before** any text reaches logs, span attributes, or persistent memory.

---

## Watch the End-to-End Demo

> 🎬 **Demo Video:** [`docs/assets/okf_semantic_guardian_demo.mp4`](assets/okf_semantic_guardian_demo.mp4)

In under 60 seconds, the demo walks through:
1. Validating all 8 synthetic OKF v0.3 metric & table concepts.
2. Detecting cross-department **Net Margin** and **Active Customer** conflicts (Finance vs. Marketing).
3. Answering a governed **Net Margin** query (`0.5538`) with citations while redacting user PII (`[REDACTED_EMAIL]`, `[REDACTED_SSN]`).
4. Refusing an unverified **LTV** query instead of hallucinating SQL.
5. Triggering the **HITL** write stop on an unapproved KPI curation attempt.
6. Running the 18-case golden evaluation suite (`pytest evals/golden_kpi_eval.py -v`).

---

## Try It Locally or Deploy to Google Cloud

Clone the repository and run the entire synthetic workflow locally — no API key required for the offline demo and golden test suite:

```bash
uv venv .venv && source .venv/bin/activate
uv pip install -e ".[dev]"

# Seed the synthetic warehouse & run the end-to-end demo
python -m data.synthetic.seed_warehouse
python -m scripts.run_demo

# Run all 18 golden governance & NL2SQL tests
pytest evals/golden_kpi_eval.py -v
```

When you are ready to run live Gemini-backed sessions or deploy to Google Cloud Run / Vertex AI Agent Engine using the included Terraform IaC (`terraform/main.tf`) and Secret Manager bindings:

```bash
# Local ADK Web UI
adk web --host 127.0.0.1 --port 8000 .

# Deploy to Cloud Run
adk deploy cloud_run \
  --project="${GCP_PROJECT_ID}" \
  --region="${GCP_REGION:-us-central1}" \
  --service_name="okf-semantic-guardian" \
  --with_ui \
  agents
```

---

## Takeaways

Building trustworthy enterprise data agents isn't just about writing a better system prompt — it requires **governed semantic artifacts (OKF)**, **specialized multi-agent routing (ADK + Gemini Flash/Pro)**, **deterministic HITL and security callbacks**, and **PII-safe observability**.

Explore the full open-source repository, try adding your own OKF metric concepts, and let us know how you are governing enterprise analytics with Google ADK in the Google Cloud Community!
