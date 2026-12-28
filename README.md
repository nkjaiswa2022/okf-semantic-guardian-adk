# OKF Semantic Guardian

**Enterprise KPI Governance & Grounded Analytics Multi-Agent System (Google ADK + Open Knowledge Format)**

An open-source reference implementation using 100% synthetic, public-safe enterprise data.

- **Demo Video**: [`docs/assets/okf_semantic_guardian_demo.mp4`](docs/assets/okf_semantic_guardian_demo.mp4)
- **Blog Post (Google Cloud Community draft)**: [`docs/google-cloud-community-blog.md`](docs/google-cloud-community-blog.md)

---

## Problem & Solution

Enterprise teams routinely define the same KPIs (e.g., **Net Margin**, **Active Customer**) differently across Finance and Marketing. Pointing NL2SQL agents directly at raw warehouse tables causes formula hallucinations and silent cross-department discrepancies.

**OKF Semantic Guardian** solves this with a 4-agent Google ADK architecture grounded in the [Open Knowledge Format (OKF v0.2 / v0.3)](https://github.com/GoogleCloudPlatform/open-knowledge-format):
1. Curates synthetic DDL schemas and departmental policy documents into YAML+Markdown OKF concepts (`okf_bundle/metrics/`, `okf_bundle/tables/`) and maintains `okf_bundle/index.md`.
2. Detects cross-department KPI formula conflicts and enforces **Human-in-the-Loop (HITL)** Data Steward approval before any OKF mutation.
3. Serves governed analytics via **progressive disclosure** (`index.md` → concept `.md`), executing read-only certified SQL with mandatory citations (`[concept_id | trust_tier | path]`) and strict refusals when no verified OKF concept exists.

---

## Multi-Agent Architecture (ADK-Python)

```mermaid
flowchart TD
    User["Business User / Data Steward"] --> Coord["semantic_coordinator<br/>(gemini-2.5-flash)<br/>Intent Router & Session State"]
    Coord -->|CURATE_OKF| Curator["okf_curator_agent<br/>(gemini-2.5-pro)<br/>OKF YAML+MD Synthesis"]
    Coord -->|AUDIT_CONFLICTS| Validator["conflict_validator_agent<br/>(gemini-2.5-flash)<br/>Schema & Conflict Audit"]
    Coord -->|QUERY_KPI| Query["governed_query_agent<br/>(gemini-2.5-pro)<br/>Progressive Disclosure NL2SQL"]
    Curator --> HITL["HITL before_tool_callback<br/>+ PII Scrubber + OTel Spans"]
    Validator --> HITL
    Query --> HITL
    HITL --> OKF[("okf_bundle/<br/>index.md -> metrics/ & tables/")]
    HITL --> DB[("Synthetic SQLite Warehouse<br/>enterprise_warehouse.sqlite")]
```

| Agent | Model | Role & Responsibilities |
| :--- | :--- | :--- |
| `semantic_coordinator` | `gemini-2.5-flash` | Root router classifying intent (`CURATE_OKF`, `AUDIT_CONFLICTS`, `QUERY_KPI`) and managing session state |
| `okf_curator_agent` | `gemini-2.5-pro` | Synthesizes synthetic DDL + policy docs into OKF YAML+Markdown concepts and rebuilds `index.md` (HITL-gated) |
| `conflict_validator_agent` | `gemini-2.5-flash` | Validates OKF frontmatter schemas, flags cross-department KPI conflicts, and dry-runs certified SQL |
| `governed_query_agent` | `gemini-2.5-pro` | Traverses `index.md` → concept `.md` to answer KPI questions with citations, trust-tier checks, and refusals |

---

## Production Architecture & Engineering Pillars

| Engineering Pillar | Evidence in Repository |
| :--- | :--- |
| **1. Tool & Interface Design** | `agents/tools/okf_tools.py` — Google-style docstrings, specific tool names, strict Pydantic v2 `BaseModel` I/O (`extra="forbid"`), and `ToolErrorRecovery` actionable fix hints |
| **2. Context & Memory** | `agents/prompts/constitution.py` (OKF v0.2/v0.3 constitution & refusal rules) + `agents/memory/session_store.py` (`SlidingWindowCompactor`, SQLite + cosine vector store, ADK `DatabaseSessionService`, `asyncio.create_task()` background memory consolidation) |
| **3. Orchestration & Logic** | `agents/agent.py` & `agents/orchestrator.py` (4-agent ADK hierarchy, Flash vs. Pro routing via `ModelRoutingPolicy`) + `agents/plugins/guardrails.py` (HITL `before_tool_callback`, prompt/SQL injection guardrails, `verify_grounded_response` self-eval) |
| **4. Observability & Tracing** | `agents/observability/telemetry.py` (`structlog` JSON logs, `log_intended_action` vs. `log_actual_outcome`, OpenTelemetry `TracerProvider` + spans) + `PIIScrubber` redacting PII before storage/logging |
| **5. Infrastructure & CI/CD** | `evals/golden_kpi_eval.py` & `evals/golden_dataset.json` (18 automated test cases), `terraform/main.tf` (Cloud Run / Agent Engine + Secret Manager + least-privilege IAM), `agents/config.py` (`SecretManagerProvider` — zero hardcoded keys), `.github/workflows/ci.yml` |

---

## Quickstart (Local End-to-End with Synthetic Data)

```bash
# 1. Create virtual environment & install dependencies
uv venv .venv && source .venv/bin/activate
uv pip install -e ".[dev]"

# 2. Seed the synthetic SQLite enterprise warehouse
python -m data.synthetic.seed_warehouse

# 3. Run the end-to-end synthetic demo (works offline without API keys)
python -m scripts.run_demo

# 4. Run the 18-case golden evaluation & governance test suite
pytest evals/golden_kpi_eval.py -v
```

---

## Google ADK CLI & Deployment Commands

Copy `.env.example` to `.env` and set `GOOGLE_API_KEY` (or configure GCP Secret Manager) to run live Gemini-backed sessions:

```bash
# Interactive ADK Developer Web UI (localhost only)
adk web --host 127.0.0.1 --port 8000 .

# Interactive CLI session against the root semantic_coordinator agent
adk run agents

# Run ADK evaluation against the golden dataset
adk eval agents evals/golden_dataset.json

# Deploy to Google Cloud Run (uses Secret Manager bindings provisioned by Terraform)
adk deploy cloud_run \
  --project="${GCP_PROJECT_ID}" \
  --region="${GCP_REGION:-us-central1}" \
  --service_name="okf-semantic-guardian" \
  --with_ui \
  agents

# Deploy to Vertex AI Agent Engine
adk deploy agent_engine \
  --project="${GCP_PROJECT_ID}" \
  --region="${GCP_REGION:-us-central1}" \
  --display_name="OKF Semantic Guardian" \
  agents
```

---

## Infrastructure Provisioning (Terraform + Secret Manager)

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with your GCP project_id and Artifact Registry image URI

terraform init
terraform plan
terraform apply

# Populate the Gemini API key securely in Secret Manager (never commit keys to git)
printf '%s' "$GOOGLE_API_KEY" | gcloud secrets versions add okf-guardian-gemini-api-key --data-file=-
```

---

## Repository Layout

```text
okf-guardian-agent/
├── agents/
│   ├── agent.py                     # ADK root_agent (semantic_coordinator) & 3 sub-agents
│   ├── config.py                    # ModelRoutingPolicy (Flash/Pro) & SecretManagerProvider
│   ├── orchestrator.py              # Deterministic multi-agent orchestrator for offline/CI runs
│   ├── memory/session_store.py      # SlidingWindowCompactor, SQLite+vector store, async memory
│   ├── observability/telemetry.py   # structlog JSON, Intent-vs-Outcome logs, OpenTelemetry spans
│   ├── plugins/guardrails.py        # HITL before_tool_callback, PIIScrubber, self-eval guardrails
│   ├── prompts/constitution.py      # OKF v0.2/v0.3 constitution & per-agent instructions
│   └── tools/okf_tools.py           # Pydantic-validated OKF tools with guided error recovery
├── data/synthetic/
│   ├── warehouse_ddl.sql            # Synthetic BigQuery/SQLite enterprise DDL
│   ├── department_policies.md       # Conflicting Finance vs. Marketing KPI policies
│   └── seed_warehouse.py            # Deterministic synthetic SQLite seeder
├── evals/
│   ├── golden_dataset.json          # Golden KPI & security evaluation dataset
│   └── golden_kpi_eval.py           # 18-case pytest evaluation suite
├── okf_bundle/
│   ├── index.md                     # Progressive disclosure entry point
│   ├── metrics/*.md                 # Certified Finance & conflicting Draft Marketing KPIs
│   └── tables/*.md                  # Certified OKF table definitions
├── scripts/run_demo.py              # End-to-end synthetic demo runner
├── terraform/                       # Cloud Run, Secret Manager, GCS & IAM IaC
└── .github/workflows/ci.yml         # Lint, secret-scan, pytest eval & Terraform validate CI
```
