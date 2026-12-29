# Grounding Enterprise AI Agents with the Open Knowledge Format (OKF), Gemini 4, and Google ADK

*Why the agentic semantic layer needs git-native, progressively disclosed knowledge — how OKF compares to existing semantic layers, how it fits alongside Google Cloud Knowledge Catalog, and how to build a multi-agent KPI guardian with Google ADK.*

**Tags:** `Google Cloud`, `Open Knowledge Format`, `Knowledge Catalog`, `Agent Development Kit`, `Gemini 4`, `Semantic Layer`, `Data Governance`, `NL2SQL`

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

The [Open Knowledge Format (OKF)](https://github.com/GoogleCloudPlatform/open-knowledge-format) is an open, vendor-neutral specification introduced by Google Cloud to formalize the "LLM-wiki" pattern — packaging enterprise catalog metadata, business metrics, data contracts, and operational context specifically for AI agents.

Instead of hiding semantics in opaque databases or scattering them across unstructured vector chunks, OKF represents knowledge as a **git-native bundle of plain Markdown files with structured YAML frontmatter**.

### Four Reasons OKF Matters for the Agentic Semantic Layer

1. **Progressive Disclosure via `index.md`:** Rather than stuffing hundreds of table schemas and metric definitions into a prompt window, an agent inspects a lightweight `index.md` entry point first and opens only the specific `metrics/*.md` or `tables/*.md` concepts relevant to the question. This keeps context windows small, deterministic, and cost-efficient.
2. **Traversable Graphs Over Blind Vector Chunks:** Every OKF concept explicitly links to its underlying source tables, owner, and related definitions. Agents intentionally *traverse* the semantic graph (`index.md` → metric concept → source table concept) instead of relying on fuzzy similarity search.
3. **Trust Tiers & Freshness as First-Class Metadata:** OKF frontmatter encodes governance directly alongside the formula — `trust_tier` (`certified`, `draft`, `deprecated`), `owner`, `freshness_sla_hours`, and `last_verified_at`. An agent can deterministically distinguish a CFO-certified KPI from an unreviewed departmental draft.
4. **Metadata-as-Code & Vendor Neutrality:** Because OKF bundles are just plain files in Git, they go through pull-request reviews alongside code and work natively with any agent framework — including Google's Agent Development Kit (ADK) — with zero SDK or runtime lock-in.

---

## How OKF Compares to Other Semantic Layers

A common question from data platform teams is: *"We already use LookML, dbt Semantic Layer, or Google Cloud Knowledge Catalog — where does OKF fit?"*

The short answer: **OKF is an open, file-based knowledge specification designed for agents — it complements BI/transformation semantic layers and integrates natively with Google Cloud Knowledge Catalog.**

| Capability | Open Knowledge Format (OKF) | Google Cloud Knowledge Catalog *(formerly Dataplex Universal Catalog)* | BI Semantic Layers (LookML / Cube) | Transformation Semantic Layers (dbt MetricFlow) | Traditional Vector RAG |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Primary Role** | Portable, git-native knowledge bundle for AI agents & humans | Managed enterprise context engine & unified governance graph on GCP | BI dashboards, explores & governed SQL generation | Analytics engineering & metric definitions in SQL pipelines | Unstructured document Q&A |
| **Storage & Access** | Plain Markdown + YAML frontmatter (`index.md` + `*.md`) | Managed cloud graph + hybrid semantic search + **MCP servers** (natively supports OKF) | Proprietary DSL / YAML + BI query server | YAML + Jinja / MetricFlow runtime | Chunked vector embeddings |
| **Progressive Disclosure** | Native (`index.md` → concept `.md`) | Native semantic search & MCP tool retrieval | Requires custom API wrappers | Requires manifest parsing | Top-K similarity chunks (no graph guarantees) |
| **Narrative & Policy Context** | First-class Markdown body alongside SQL | Unifies technical metadata, lineage, glossaries, PDFs & OKF concepts | Limited field descriptions | Short descriptions only | Unstructured prose without schema contracts |
| **Trust Tier & Refusal Semantics** | Built into YAML (`certified` / `draft` / `deprecated`) | Governed aspects, data quality scores & native `okf` AspectType | Implicit in curated explores | Implicit in verified models | None |
| **Portability / Lock-in** | Zero (runs locally, in CI, multi-cloud, or air-gapped) | Managed GCP platform (connects to BigQuery, Looker, dbt, Snowflake, Databricks) | Tied to BI query runtime | Tied to dbt / MetricFlow runtime | Tied to embedding model & vector DB |

---

## How OKF Fits Natively with Google Cloud Knowledge Catalog & ADK

**Google Cloud Knowledge Catalog** (formerly *Dataplex Universal Catalog*) is Google Cloud's unified, Gemini-powered context engine for data and AI assets. Crucially, **Knowledge Catalog natively supports OKF** — which means you do *not* extract OKF out of Knowledge Catalog just to feed an agent.

Instead, teams adopt one of **three clean architectural patterns** depending on their environment:

```mermaid
flowchart LR
    subgraph Authoring["1. Authoring & Sources"]
        GIT["Git-Native OKF Bundle<br/>index.md + metrics/*.md"]
        BQ["BigQuery / Looker / dbt<br/>Technical Metadata & Lineage"]
    end

    subgraph OptionA["Pattern A & B: Managed GCP Enterprise Context"]
        KC["Google Cloud Knowledge Catalog<br/>(Native OKF Support + MCP Server)<br/>EntryGroup / okf-bundle / okf AspectType"]
    end

    subgraph OptionC["Pattern C: Parallel / Standalone OKF"]
        GCS["Git Repo / Versioned Cloud Storage<br/>Portable OKF Bundle"]
    end

    subgraph Runtime["Google ADK Agent Runtime (Cloud Run / Vertex AI Agent Engine)"]
        ADK["ADK Multi-Agent System<br/>Gemini 4 Neon + Gemini 4 Carbon"]
        SM["Secret Manager"]
        OBS["Cloud Trace & Cloud Logging<br/>(OpenTelemetry + JSON Audit)"]
    end

    GIT -->|"Metadata-as-Code push (kcmd)"| KC
    BQ --> KC
    GIT --> GCS
    KC <-->|"Native MCP / API (Direct Plug-in)"| ADK
    GCS <-->|"Progressive Disclosure Tools"| ADK
    SM --> ADK
    ADK --> OBS
```

### Choosing the Right Pattern for Your ADK Agent

1. **Pattern A — Plug Your ADK Agent Directly into Knowledge Catalog (Enterprise GCP Default):**
   If your organization already uses **Google Cloud Knowledge Catalog**, you can plug your ADK agent directly into Knowledge Catalog via its **Model Context Protocol (MCP) server** or hybrid semantic search APIs. Because Knowledge Catalog already unifies BigQuery schemas, LookML/dbt semantics, lineage, business glossaries, and native OKF concepts, there is no reason to export OKF files back out of it.
2. **Pattern B — Metadata-as-Code: Author OKF in Git, Push *Into* Knowledge Catalog (`kcmd`):**
   Many engineering teams prefer authoring metric contracts, runbooks, and domain context as plain Markdown in Git with pull-request reviews. Using Google Cloud's Metadata-as-Code tooling (`kcmd`), you can push those OKF bundles directly *into* Knowledge Catalog — registering an `EntryGroup`, an `okf-bundle` `EntryType`, and an `okf` `AspectType` that maps YAML frontmatter fields into Knowledge Catalog's unified governance graph alongside automated technical metadata and lineage.
3. **Pattern C — Standalone or Parallel OKF Bundles (Where Knowledge Catalog Isn't an Option):**
   For local developer loops, offline CI/CD golden evaluations, multi-cloud or air-gapped environments, open-source projects, or domain teams operating in parallel before onboarding to a central catalog, ADK agents can consume an OKF bundle directly from Git or a versioned Cloud Storage bucket via progressive-disclosure tools.

### Supporting GCP Services Around Either Pattern
Regardless of whether your ADK agent reads from **Knowledge Catalog via MCP** or from a **standalone OKF bundle**:
* **BigQuery:** Executes read-only `certified_sql` queries via a least-privilege reader service account.
* **Vertex AI (Gemini 4 Series):** Routes high-frequency coordination and validation to **Gemini 4 Neon (`gemini-4-neon`)** and complex synthesis / NL2SQL reasoning to **Gemini 4 Carbon (`gemini-4-carbon`)**.
* **Secret Manager:** Injects API keys and credentials with zero hardcoded secrets.
* **Cloud Trace & Cloud Logging:** Captures OpenTelemetry spans and `structlog` JSON intent-vs.-outcome audit logs.
* **Cloud Run / Vertex AI Agent Engine:** Hosts the ADK multi-agent service with authenticated ingress and autoscaling.

---

## Step-by-Step Walkthrough: Building OKF Semantic Guardian (Pattern C Reference)

To demonstrate a completely portable, self-contained reference implementation that anyone can clone and run offline (or push into Knowledge Catalog / deploy to Cloud Run), we built [**OKF Semantic Guardian**](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk) using Google ADK, the **Gemini 4 series**, and 100% synthetic enterprise warehouse data.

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

If you want AI agents to answer enterprise business questions reliably, treat your semantic layer as **governed, agent-native knowledge**:
1. **Use Google Cloud Knowledge Catalog directly** (via MCP or native APIs) when operating at enterprise GCP scale — and use **OKF** either as your git-native Metadata-as-Code authoring format pushed *into* Knowledge Catalog (`kcmd`), or in parallel / standalone wherever Knowledge Catalog isn't an option.
2. **Route thoughtfully across the Gemini 4 series** in Google ADK — using `gemini-4-neon` for fast routing/auditing and `gemini-4-carbon` for complex curation and grounded NL2SQL.
3. **Enforce HITL write stops, read-only SQL, PII redaction, and intent-vs.-outcome tracing** deterministically at the ADK callback boundary, backed by native GCP Secret Manager, BigQuery, and Cloud Trace.

Explore the complete source code in [`nkjaiswa2022/okf-semantic-guardian-adk`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk), extend [`okf_bundle/`](https://github.com/nkjaiswa2022/okf-semantic-guardian-adk/tree/main/okf_bundle) with your own domain metrics, and share how you are applying OKF, Knowledge Catalog, and ADK to enterprise data governance in the Google Cloud Community.
