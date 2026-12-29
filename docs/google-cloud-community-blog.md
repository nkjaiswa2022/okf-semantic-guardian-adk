# Grounding Enterprise AI Agents with the Open Knowledge Format (OKF), Gemini 4, and Google ADK

*Why the agentic semantic layer needs git-native, progressively disclosed knowledge — how OKF compares to existing semantic layers, where it integrates natively on Google Cloud, and how to build a multi-agent KPI guardian with Google ADK.*

**Tags:** `Google Cloud`, `Open Knowledge Format`, `Agent Development Kit`, `Gemini 4`, `Semantic Layer`, `Data Governance`, `NL2SQL`

---

## Why Enterprise Data Agents Still Hallucinate

Most teams discover the same painful lesson when they connect an AI agent to an enterprise data warehouse: **giving an LLM access to raw table schemas is not enough.**

Ask Finance and Marketing the same straightforward question — *"What is our Net Margin?"* or *"How many Active Customers do we have?"* — and you will routinely get conflicting answers:

* **Finance** calculates **Net Margin** on completed orders after deducting discounts, refunds, and COGS, keeping marketing acquisition costs under OpEx.
* **Marketing** calculates **Net Margin** by subtracting allocated marketing CAC from gross revenue and COGS, without deducting discounts or refunds.
* **Active Customer** diverges just as sharply: Finance requires a completed purchase within the last 90 days (`is_churned = 0`), while Marketing counts any portal login in the last 30 days.

Point a standard Natural-Language-to-SQL (NL2SQL) agent at raw DDL (`dim_customers`, `fact_orders`, `fact_subscriptions`) and two failure modes emerge immediately:
1. **Silent KPI drift:** The agent guesses one formula without surfacing that departments disagree — or mixes columns from incompatible definitions.
2. **Confident hallucination:** When asked about an uncertified or undefined metric (such as *Customer Lifetime Value payback period*), the model invents a plausible-looking SQL query rather than refusing.

---

## Enter the Open Knowledge Format (OKF): A Semantic Layer Built for Agents

The [Open Knowledge Format (OKF)](https://github.com/GoogleCloudPlatform/open-knowledge-format) is an open, vendor-neutral specification introduced by Google Cloud for packaging enterprise catalog metadata, business metrics, and operational context specifically for AI agents.

Instead of hiding semantics in opaque databases or scattering them across unstructured vector chunks, OKF represents knowledge as a **git-native bundle of Markdown files with structured YAML frontmatter**.

### Four Reasons OKF Matters for the Agentic Semantic Layer

1. **Progressive Disclosure via `index.md`:** Rather than stuffing hundreds of table schemas and metric definitions into a prompt window, an agent inspects a lightweight `index.md` entry point first and opens only the specific `metrics/*.md` or `tables/*.md` concepts relevant to the question. This keeps context windows small, deterministic, and cost-efficient.
2. **Traversable Graphs Over Blind Vector Chunks:** Every OKF concept explicitly links to its underlying source tables, owner, and related definitions. Agents intentionally *traverse* the semantic graph (`index.md` → metric concept → source table concept) instead of relying on fuzzy similarity search.
3. **Trust Tiers & Freshness as First-Class Metadata:** OKF frontmatter encodes governance directly alongside the formula — `trust_tier` (`certified`, `draft`, `deprecated`), `owner`, `freshness_sla_hours`, and `last_verified_at`. An agent can deterministically distinguish a CFO-certified KPI from an unreviewed departmental draft.
4. **Metadata-as-Code & Vendor Neutrality:** Because OKF bundles are plain text, they live in Git alongside your pipelines and Terraform, go through pull-request reviews, and work natively with any agent framework — including Google's Agent Development Kit (ADK).

---

## How OKF Compares to Other Semantic Layers

A common question from data platform teams is: *"We already use LookML, dbt Semantic Layer, or Dataplex — why do we need OKF?"*

The short answer: **OKF does not replace your BI query engine or enterprise catalog — it serves as the lightweight, agent-native consumption and governance layer on top of them.**

| Capability | Open Knowledge Format (OKF) | BI Semantic Layers (LookML / Cube) | Transformation Semantic Layers (dbt MetricFlow) | Enterprise Data Catalogs (Dataplex / Collibra) | Traditional Vector RAG |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Primary Consumer** | AI Agents & Humans (Git-native) | BI Dashboards & Explores | Analytics Engineers & SQL Pipelines | Data Stewards & Governance Teams | Unstructured Q&A Bots |
| **Storage Format** | Plain Markdown + YAML Frontmatter | Proprietary DSL / YAML + Query Server | YAML + Jinja / MetricFlow Engine | Managed Graph DB + REST/gRPC APIs | Chunked Vector Embeddings |
| **Progressive Disclosure** | Native (`index.md` → concept `.md`) | Requires custom API wrappers | Requires manifest parsing | Requires multi-hop API queries | Top-K similarity chunks (no graph guarantees) |
| **Narrative & Policy Context** | First-class Markdown body alongside SQL | Limited field descriptions | Short descriptions only | Glossary entries separated from SQL | Unstructured prose without schema contracts |
| **Trust Tier & Refusal Semantics** | Built into YAML (`certified` / `draft` / `deprecated`) | Implicit in curated explores | Implicit in verified models | Custom tags / aspects | None |
| **Runtime Lock-in** | Zero (plain files read by any agent) | Tied to BI query runtime | Tied to dbt / MetricFlow runtime | Tied to catalog APIs | Tied to embedding model & vector DB |

**Best-practice pattern:** Keep your authoritative transformations in **dbt / BigQuery** and your enterprise inventory in **Dataplex Universal Catalog**, then **compile or sync curated metric/table definitions into an OKF bundle** so your AI agents consume clean, version-controlled, progressively disclosed knowledge without fighting proprietary APIs or blowing up token budgets.

---

## Where OKF Integrates Natively on Google Cloud & How to Use It in ADK

Because OKF is file-based and open, it slots cleanly into a modern Google Cloud data & AI stack:

```mermaid
flowchart LR
    subgraph Governance["GCP Data & Metadata Sources"]
        BQ["BigQuery<br/>Tables & Certified SQL"]
        DP["Dataplex Universal Catalog<br/>Glossary, Lineage & Aspects"]
        GIT["Git Repo / Cloud Build<br/>PR-Reviewed OKF Bundle"]
    end

    subgraph Storage["OKF Bundle Distribution"]
        GCS["Cloud Storage (Versioned)<br/>okf_bundle/index.md + *.md"]
    end

    subgraph Runtime["Google ADK Agent Runtime (Cloud Run / Vertex AI Agent Engine)"]
        ADK["ADK Multi-Agent System<br/>Gemini 4 Neon + Gemini 4 Carbon"]
        SM["Secret Manager<br/>API Keys & Credentials"]
        OBS["Cloud Trace & Cloud Logging<br/>OpenTelemetry + JSON Audit"]
    end

    BQ --> GIT
    DP --> GIT
    GIT --> GCS
    GCS --> ADK
    BQ <-->|Read-Only Dry Run| ADK
    SM --> ADK
    ADK --> OBS
```

### Native GCP Integration Points
1. **Dataplex Universal Catalog → OKF Sync:** Export certified Dataplex Business Glossary terms, data quality scores, and table aspects into OKF YAML frontmatter (`trust_tier`, `owner`, `freshness_sla_hours`) via scheduled Cloud Run jobs or GitHub Actions.
2. **BigQuery Execution Plane:** Store BigQuery-compatible `certified_sql` inside OKF `metrics/*.md` concepts, then run read-only `dry_run` / `SELECT` execution via a least-privilege BigQuery reader service account (`roles/bigquery.jobUser` + `roles/bigquery.dataViewer`).
3. **Cloud Storage (Versioned Bucket):** Publish tagged OKF bundles to a versioned GCS bucket (with uniform bucket-level access and public access prevention enforced) so ADK agents on Cloud Run or Vertex AI Agent Engine always read an immutable, auditable snapshot.
4. **Vertex AI Model Routing (Gemini 4 Series):** Route high-frequency coordination and validation to **Gemini 4 Neon (`gemini-4-neon`)** and complex synthesis / NL2SQL reasoning to **Gemini 4 Carbon (`gemini-4-carbon`)** via Vertex AI (`GOOGLE_GENAI_USE_VERTEXAI=TRUE`).
5. **Secret Manager & Cloud Trace / Cloud Logging:** Inject credentials exclusively via GCP Secret Manager bindings and export OpenTelemetry spans + `structlog` JSON intent-vs.-outcome logs directly to Cloud Trace and Cloud Logging.

### Wiring OKF into an ADK Agent (4 Building Blocks)
To use an OKF bundle inside any Google ADK agent:
1. **System Constitution (`instruction`):** Instruct the `LlmAgent` to always traverse `index.md` before opening concept files, enforce `trust_tier == "certified"`, and refuse when no verified concept exists.
2. **Progressive Disclosure Tools (`tools=[...]`):** Register strictly typed Python functions (`query_okf_progressive_disclosure`, `validate_okf_concept_frontmatter`, `detect_kpi_formula_conflict`, `dry_run_certified_kpi_sql`) with Pydantic v2 I/O schemas.
3. **Governance Callbacks (`before_tool_callback` / `after_tool_callback`):** Intercept mutating OKF tools for Human-in-the-Loop (HITL) approval, scrub PII, and emit intent-vs.-outcome OTel telemetry.
4. **Persistent Sessions (`DatabaseSessionService`):** Pair ADK's session service with sliding-window compaction and async background memory consolidation.

---

## Step-by-Step Walkthrough: Building OKF Semantic Guardian

To show all of these pieces working together end-to-end, we built [**OKF Semantic Guardian**](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk) — an open-source reference repository using Google ADK, the **Gemini 4 series**, and 100% synthetic enterprise warehouse data.

### Step 1: Structure Your OKF Knowledge Bundle

At the heart of the repository is [`okf_bundle/`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/tree/main/okf_bundle), anchored by [`okf_bundle/index.md`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/okf_bundle/index.md). Each KPI lives in its own Markdown concept file with strict YAML frontmatter (for example, [`okf_bundle/metrics/net_margin_finance.md`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/okf_bundle/metrics/net_margin_finance.md)):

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
certified_sql: |
  SELECT
    ROUND(
      (SUM(gross_revenue - discount_amount - refund_amount) - SUM(cogs))
      / NULLIF(SUM(gross_revenue - discount_amount - refund_amount), 0),
      4
    ) AS net_margin
  FROM fact_orders
  WHERE order_status = 'completed'
---
```

Alongside this certified definition sits Marketing's competing [`net_margin_marketing.md`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/okf_bundle/metrics/net_margin_marketing.md) marked `trust_tier: "draft"`, giving the agent system real cross-department divergence to detect and govern.

---

### Step 2: Design a 4-Agent ADK Architecture with Gemini 4 Tiered Routing

With earlier Gemini 2.5 models approaching end-of-life, modern production architectures should standardize on the **Gemini 4 series**. In [`agents/agent.py`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/agents/agent.py) and [`agents/config.py`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/agents/config.py), we split responsibilities across four specialized ADK `LlmAgent` instances routed between **Gemini 4 Neon (`gemini-4-neon`)** and **Gemini 4 Carbon (`gemini-4-carbon`)**:

```mermaid
flowchart TD
    User["Business User / Data Steward"] --> Coord["semantic_coordinator<br/>(gemini-4-neon)<br/>Intent Router & Session State"]
    Coord -->|CURATE_OKF| Curator["okf_curator_agent<br/>(gemini-4-carbon)<br/>OKF YAML+MD Synthesis"]
    Coord -->|AUDIT_CONFLICTS| Validator["conflict_validator_agent<br/>(gemini-4-neon)<br/>Schema & Conflict Audit"]
    Coord -->|QUERY_KPI| Query["governed_query_agent<br/>(gemini-4-carbon)<br/>Progressive Disclosure NL2SQL"]
    Curator --> Callbacks["ADK before_tool / after_tool Callbacks<br/>HITL Stop + PII Scrubber + OTel Spans"]
    Validator --> Callbacks
    Query --> Callbacks
    Callbacks --> OKF[("okf_bundle/<br/>index.md -> metrics/ & tables/")]
    Callbacks --> DB[("Warehouse<br/>BigQuery / SQLite")]
```

| Agent | Model | Responsibility |
| :--- | :--- | :--- |
| `semantic_coordinator` | `gemini-4-neon` | Fast, high-efficiency root intent router (`CURATE_OKF`, `AUDIT_CONFLICTS`, `QUERY_KPI`) and session coordination |
| `okf_curator_agent` | `gemini-4-carbon` | Frontier reasoning to synthesize warehouse DDL and departmental policy docs into OKF YAML+Markdown concepts and rebuild `index.md` |
| `conflict_validator_agent` | `gemini-4-neon` | Fast frontmatter schema validation, cross-department KPI formula conflict detection, and certified SQL dry-runs |
| `governed_query_agent` | `gemini-4-carbon` | Deep reasoning over `index.md` → concept `.md` to answer business questions with citations, trust-tier checks, and strict refusals |

Every agent shares a central system constitution defined in [`agents/prompts/constitution.py`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/agents/prompts/constitution.py) that mandates progressive disclosure, explicit citations (`[concept_id | trust_tier | path]`), and mandatory refusal when no verified OKF concept exists.

---

### Step 3: Build Strictly-Typed OKF Tools with Guided Error Recovery

Tool interfaces are where semantic guarantees become executable code. In [`agents/tools/okf_tools.py`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/agents/tools/okf_tools.py), every tool uses strict **Pydantic v2** schemas (`ConfigDict(extra="forbid")`), enforces path-traversal protection and read-only `SELECT`/`WITH` SQL execution, and returns a structured `ToolErrorRecovery` payload on failure:

* `validate_okf_concept_frontmatter` — Validates YAML frontmatter against the OKF v0.2/v0.3 contract and verifies SQL safety.
* `detect_kpi_formula_conflict` — Groups metrics by `canonical_name` and surfaces divergent formulas across departments with severity and resolution guidance.
* `query_okf_progressive_disclosure` — Parses `index.md` first, loads only matching concepts, prioritizes `certified` definitions, and returns `NO_VERIFIED_OKF_CONCEPT` when no governed match exists.
* `dry_run_certified_kpi_sql` — Executes certified SQL in read-only mode against the warehouse and blocks uncertified `draft` execution for executive queries.
* `curate_okf_concept_document`, `rebuild_okf_index`, and `approve_kpi_resolution_proposal` — Governed write tools protected by Human-in-the-Loop callbacks.

---

### Step 4: Enforce Human-in-the-Loop (HITL) Governance & Guardrails

Autonomous agents should be able to *propose* OKF updates, but a Data Steward must approve changes to certified enterprise definitions. In [`agents/plugins/guardrails.py`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/agents/plugins/guardrails.py), we attach an ADK `before_tool_callback` across all agents:

```python
HITL_PROTECTED_TOOLS = frozenset({
    "curate_okf_concept_document",
    "rebuild_okf_index",
    "approve_kpi_resolution_proposal",
})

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

The same guardrails layer also provides prompt/SQL injection detection, self-evaluation grounding checks (`verify_grounded_response`), and **PII redaction (`PIIScrubber`)** scrubbing emails, SSNs, phone numbers, credit cards, IPv4 addresses, and API keys *before* anything reaches logs, traces, or memory.

---

### Step 5: Add Bounded Memory, Intent-vs.-Outcome Logging, and OpenTelemetry

* **Context & Memory ([`agents/memory/session_store.py`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/agents/memory/session_store.py)):** Combines a `SlidingWindowCompactor` (folding evicted turns into a rolling summary while preserving pinned steward decisions), a persistent SQLite + cosine-vector memory store (plus ADK `DatabaseSessionService`), and non-blocking background consolidation via `asyncio.create_task()`.
* **Structured Telemetry ([`agents/observability/telemetry.py`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/agents/observability/telemetry.py)):** Uses `structlog` JSON logging paired with **OpenTelemetry** (`TracerProvider`, spans, `trace_id`/`span_id` correlation). Every tool invocation emits an `intended_action` event before execution and an `actual_outcome` event afterward (with `intent_outcome_match` and `latency_ms`), all passed through `PIIScrubber`.

---

### Step 6: Validate with Golden Evals and Deploy via Terraform + ADK CLI

Before shipping a semantic agent to production, test its governance boundaries deterministically. The repository includes an 18-case golden evaluation suite in [`evals/golden_kpi_eval.py`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/evals/golden_kpi_eval.py) and [`evals/golden_dataset.json`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/evals/golden_dataset.json) covering KPI conflict audits, certified NL2SQL accuracy, unverified-metric refusals, HITL write blocks, history compaction, PII redaction, and fail-closed Secret Manager resolution.

Clone the repository and run everything locally — the synthetic warehouse and evaluation suite run completely offline:

```bash
git clone https://github.com/nkjaiswa2022/okf-semantic-guardian-adk.git
cd okf-semantic-guardian-adk

uv venv .venv && source .venv/bin/activate
uv pip install -e ".[dev]"

# Seed the synthetic SQLite warehouse and run the 18-case golden evaluation suite
python -m data.synthetic.seed_warehouse
pytest evals/golden_kpi_eval.py -v
```

When you are ready to run live Gemini 4 sessions or deploy to Google Cloud using the included Terraform IaC ([`terraform/main.tf`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/blob/main/terraform/main.tf)) with Secret Manager and least-privilege IAM:

```bash
# Provision Cloud Run, Secret Manager, GCS OKF bucket, and least-privilege IAM
cd terraform && terraform init && terraform apply

# Launch the interactive ADK Web UI locally
adk web --host 127.0.0.1 --port 8000 .

# Deploy to Cloud Run or Vertex AI Agent Engine
adk deploy cloud_run \
  --project="${GCP_PROJECT_ID}" \
  --region="${GCP_REGION:-us-central1}" \
  --service_name="okf-semantic-guardian" \
  --with_ui \
  agents
```

---

## Key Takeaways

If you want AI agents to answer enterprise business questions reliably, treat your semantic layer as **governed, agent-native code**:
1. **Adopt OKF alongside your existing catalog/BI tools** to expose metrics, table metadata, trust tiers, and freshness SLAs in git-versioned Markdown+YAML bundles traversed via `index.md`.
2. **Route thoughtfully across the Gemini 4 series** in Google ADK — using `gemini-4-neon` for fast routing/auditing and `gemini-4-carbon` for complex curation and grounded NL2SQL.
3. **Enforce HITL write stops, read-only SQL, PII redaction, and intent-vs.-outcome tracing** deterministically at the ADK callback boundary, backed by native GCP Secret Manager, Cloud Storage, BigQuery, and Cloud Trace.

Explore the complete source code in [`nkjaiswa2022/okf-semantic-guardian-adk`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk), extend [`okf_bundle/`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/tree/main/okf_bundle) with your own domain metrics, and share how you are applying OKF and ADK to enterprise data governance in the Google Cloud Community.
