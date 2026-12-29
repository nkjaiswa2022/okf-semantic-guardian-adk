"""Generate publication-grade Google Cloud Architecture Center-style PNG diagrams
for the Google Cloud Community blog post.

Outputs:
- docs/assets/fig1_gcp_knowledge_catalog_okf_architecture.png
- docs/assets/fig2_adk_multi_agent_architecture.png
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = REPO_ROOT / "docs" / "assets"

# Official Google Cloud light-mode palette
WHITE = (255, 255, 255)
CANVAS_BG = (248, 249, 250)      # Grey 50
BORDER_GREY = (218, 220, 224)    # Grey 300
SHADOW = (232, 234, 237)
INK = (32, 33, 36)               # Grey 900
SUB_INK = (95, 99, 104)          # Grey 700

G_BLUE = (26, 115, 232)          # #1A73E8
G_BLUE_BG = (232, 240, 254)      # #E8F0FE
G_GREEN = (30, 142, 62)          # #1E8E3E
G_GREEN_BG = (230, 244, 234)     # #E6F4EA
G_YELLOW = (249, 171, 0)         # #F9AB00
G_YELLOW_BG = (254, 247, 224)    # #FEF7E0
G_RED = (217, 48, 37)            # #D93025
G_RED_BG = (252, 232, 230)       # #FCE8E6
G_PURPLE = (147, 52, 230)        # #9334E6
G_PURPLE_BG = (243, 232, 253)    # #F3E8FD
G_TEAL = (18, 158, 175)
G_TEAL_BG = (228, 247, 251)


def _font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            "/System/Library/Fonts/Menlo.ttc",
            "/System/Library/Fonts/SFNSMono.ttf",
        ]
        if mono
        else (
            [
                "/System/Library/Fonts/SFNS.ttf",
                "/System/Library/Fonts/HelveticaNeue.ttc",
                "/Library/Fonts/Arial Bold.ttf",
            ]
            if bold
            else [
                "/System/Library/Fonts/HelveticaNeue.ttc",
                "/Library/Fonts/Arial.ttf",
                "/System/Library/Fonts/SFNS.ttf",
            ]
        )
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


F_TITLE = _font(34, bold=True)
F_SUB = _font(19)
F_SEC = _font(17, bold=True)
F_CARD_T = _font(19, bold=True)
F_CARD_B = _font(15)
F_MONO = _font(14, mono=True)
F_TAG = _font(14, bold=True)


def _draw_top_bar(draw: ImageDraw.ImageDraw, width: int) -> None:
    seg = width // 4
    draw.rectangle([0, 0, seg, 7], fill=G_BLUE)
    draw.rectangle([seg, 0, seg * 2, 7], fill=G_RED)
    draw.rectangle([seg * 2, 0, seg * 3, 7], fill=G_YELLOW)
    draw.rectangle([seg * 3, 0, width, 7], fill=G_GREEN)


def _draw_card(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    accent: tuple[int, int, int],
    fill: tuple[int, int, int],
    title: str,
    lines: list[str],
    badge: str | None = None,
) -> None:
    x0, y0, x1, y1 = box
    # Soft drop shadow
    draw.rounded_rectangle([x0 + 3, y0 + 4, x1 + 3, y1 + 4], radius=14, fill=SHADOW)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=14, fill=fill, outline=accent, width=2)
    # Left accent bar
    draw.rounded_rectangle([x0, y0, x0 + 9, y1], radius=4, fill=accent)

    ty = y0 + 16
    if badge:
        bbox = draw.textbbox((0, 0), badge, font=F_TAG)
        bw = bbox[2] - bbox[0] + 18
        draw.rounded_rectangle([x0 + 22, ty, x0 + 22 + bw, ty + 24], radius=12, fill=accent)
        draw.text((x0 + 31, ty + 3), badge, fill=WHITE, font=F_TAG)
        ty += 34

    draw.text((x0 + 22, ty), title, fill=INK, font=F_CARD_T)
    ty += 28
    for ln in lines:
        draw.text((x0 + 22, ty), ln, fill=SUB_INK, font=F_CARD_B)
        ty += 21


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    start: tuple[int, int],
    end: tuple[int, int],
    color: tuple[int, int, int],
    label: str | None = None,
    label_offset: tuple[int, int] = (0, -22),
    bidirectional: bool = False,
) -> None:
    draw.line([start, end], fill=color, width=3)
    x1, y1 = start
    x2, y2 = end
    # Arrowhead at end
    if abs(x2 - x1) >= abs(y2 - y1):
        d = 1 if x2 >= x1 else -1
        draw.polygon([(x2, y2), (x2 - 11 * d, y2 - 6), (x2 - 11 * d, y2 + 6)], fill=color)
        if bidirectional:
            draw.polygon([(x1, y1), (x1 + 11 * d, y1 - 6), (x1 + 11 * d, y1 + 6)], fill=color)
    else:
        d = 1 if y2 >= y1 else -1
        draw.polygon([(x2, y2), (x2 - 6, y2 - 11 * d), (x2 + 6, y2 - 11 * d)], fill=color)
        if bidirectional:
            draw.polygon([(x1, y1), (x1 - 6, y1 + 11 * d), (x1 + 6, y1 + 11 * d)], fill=color)

    if label:
        mx = (x1 + x2) // 2 + label_offset[0]
        my = (y1 + y2) // 2 + label_offset[1]
        bbox = draw.textbbox((0, 0), label, font=F_TAG)
        pw = (bbox[2] - bbox[0]) // 2 + 8
        ph = (bbox[3] - bbox[1]) // 2 + 4
        draw.rounded_rectangle([mx - pw, my - ph, mx + pw, my + ph], radius=8, fill=WHITE, outline=color, width=1)
        draw.text((mx - pw + 8, my - ph + 2), label, fill=color, font=F_TAG)


def generate_fig1_gcp_integration() -> Path:
    """Figure 1: OKF + Google Cloud Knowledge Catalog + ADK Integration Patterns."""
    w, h = 1600, 920
    img = Image.new("RGB", (w, h), CANVAS_BG)
    draw = ImageDraw.Draw(img)
    _draw_top_bar(draw, w)

    draw.text((54, 34), "OKF & Google Cloud Knowledge Catalog Integration Architecture", fill=INK, font=F_TITLE)
    draw.text(
        (54, 80),
        "Three production patterns: Direct ADK -> Knowledge Catalog (MCP), Git OKF -> Knowledge Catalog (kcmd), and Standalone / Parallel OKF",
        fill=SUB_INK,
        font=F_SUB,
    )

    # Column 1: Authoring & Enterprise Sources
    draw.rounded_rectangle([46, 132, 430, 775], radius=16, fill=WHITE, outline=BORDER_GREY, width=2)
    draw.text((68, 148), "1. AUTHORING & DATA SOURCES", fill=G_BLUE, font=F_SEC)

    _draw_card(
        draw,
        (68, 192, 408, 368),
        G_BLUE,
        G_BLUE_BG,
        "Git-Native OKF Bundle",
        [
            "index.md + metrics/*.md + tables/*.md",
            "YAML frontmatter (trust_tier, SLA)",
            "PR-reviewed Metadata-as-Code",
        ],
        badge="OKF v0.3",
    )
    _draw_card(
        draw,
        (68, 400, 408, 568),
        G_TEAL,
        G_TEAL_BG,
        "BigQuery, Looker & dbt",
        [
            "Warehouse tables & certified SQL",
            "LookML & dbt MetricFlow definitions",
            "Automated technical metadata & lineage",
        ],
        badge="DATA PLANE",
    )
    _draw_card(
        draw,
        (68, 600, 408, 748),
        G_PURPLE,
        G_PURPLE_BG,
        "Policy Docs & Glossaries",
        [
            "Finance & Marketing KPI charters",
            "Steward ownership & SLA contracts",
        ],
        badge="GOVERNANCE",
    )

    # Column 2: Semantic Context Layer (Knowledge Catalog vs Parallel OKF)
    draw.rounded_rectangle([498, 132, 1020, 775], radius=16, fill=WHITE, outline=BORDER_GREY, width=2)
    draw.text((520, 148), "2. SEMANTIC CONTEXT & GOVERNANCE LAYER", fill=G_GREEN, font=F_SEC)

    _draw_card(
        draw,
        (520, 192, 998, 470),
        G_GREEN,
        G_GREEN_BG,
        "Google Cloud Knowledge Catalog",
        [
            "(Formerly Dataplex Universal Catalog)",
            "Native OKF support: EntryGroup + okf-bundle + okf AspectType",
            "Unifies BigQuery lineage, Looker/dbt semantics & OKF context",
            "Exposes hybrid semantic search & native MCP server to ADK",
            "Pattern A: Direct ADK plug-in  |  Pattern B: Push OKF via kcmd",
        ],
        badge="ENTERPRISE GCP DEFAULT",
    )

    _draw_card(
        draw,
        (520, 520, 998, 748),
        G_YELLOW,
        G_YELLOW_BG,
        "Standalone / Parallel OKF Bundle",
        [
            "Hosted in Git Repo or Versioned Cloud Storage Bucket",
            "Zero lock-in: plain Markdown + YAML progressive disclosure",
            "Ideal for local dev, offline CI golden evals, multi-cloud,",
            "or domain teams running in parallel to Knowledge Catalog",
        ],
        badge="PATTERN C (SAMPLE REPO)",
    )

    # Column 3: ADK Multi-Agent Runtime
    draw.rounded_rectangle([1090, 132, 1554, 775], radius=16, fill=WHITE, outline=BORDER_GREY, width=2)
    draw.text((1112, 148), "3. GOOGLE ADK RUNTIME", fill=G_RED, font=F_SEC)

    _draw_card(
        draw,
        (1112, 192, 1532, 415),
        G_BLUE,
        G_BLUE_BG,
        "ADK Multi-Agent System",
        [
            "Cloud Run / Vertex AI Agent Engine",
            "Gemini 4 Neon (Fast Router & Auditor)",
            "Gemini 4 Carbon (Curator & NL2SQL)",
            "HITL Callbacks + PII Scrubber",
        ],
        badge="GEMINI 4 SERIES",
    )
    _draw_card(
        draw,
        (1112, 445, 1532, 588),
        G_RED,
        G_RED_BG,
        "Secret Manager & IAM",
        [
            "Zero hardcoded API keys",
            "Least-privilege read-only SQL SA",
        ],
        badge="SECURITY",
    )
    _draw_card(
        draw,
        (1112, 616, 1532, 748),
        G_PURPLE,
        G_PURPLE_BG,
        "Cloud Trace & Logging",
        [
            "OpenTelemetry spans + trace_id",
            "structlog JSON intent vs. outcome",
        ],
        badge="OBSERVABILITY",
    )

    # Arrows connecting columns (clean non-overlapping routing)
    _draw_arrow(draw, (408, 258), (520, 258), G_GREEN, "kcmd push", (0, -24))
    # Clean orthogonal elbow for Git-Native OKF -> Standalone / Parallel OKF (drawn beneath harvest pill)
    draw.line([(408, 338), (464, 338), (464, 620)], fill=G_YELLOW, width=3)
    _draw_arrow(draw, (464, 620), (520, 620), G_YELLOW, "Git / GCS", (-28, -32))
    _draw_arrow(draw, (408, 435), (520, 435), G_TEAL, "harvest", (0, -24))
    _draw_arrow(draw, (998, 290), (1112, 290), G_GREEN, "MCP / API", (0, -24), bidirectional=True)
    # Clean orthogonal elbow for Standalone OKF -> ADK Multi-Agent System
    draw.line([(998, 620), (1054, 620), (1054, 365)], fill=G_YELLOW, width=3)
    _draw_arrow(draw, (1054, 365), (1112, 365), G_YELLOW, "OKF Tools", (-28, 128), bidirectional=False)

    # Footer bar
    draw.line([(46, 818), (w - 46, 818)], fill=BORDER_GREY, width=2)
    draw.text(
        (54, 836),
        "Figure 1 — OKF complements Google Cloud Knowledge Catalog: push Git-authored OKF into Knowledge Catalog (kcmd), plug ADK directly into Knowledge Catalog via MCP, or run standalone OKF.",
        fill=SUB_INK,
        font=F_CARD_B,
    )
    draw.text((54, 868), "github.com/nkjaiswa2022/okf-semantic-guardian-adk", fill=G_BLUE, font=F_MONO)

    out = ASSETS_DIR / "fig1_gcp_knowledge_catalog_okf_architecture.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG", optimize=True)
    return out


def generate_fig2_adk_topology() -> Path:
    """Figure 2: 4-Agent ADK Topology with Gemini 4 Neon / Carbon Routing & Guardrails."""
    w, h = 1600, 920
    img = Image.new("RGB", (w, h), CANVAS_BG)
    draw = ImageDraw.Draw(img)
    _draw_top_bar(draw, w)

    draw.text((54, 34), "OKF Semantic Guardian — Multi-Agent ADK Topology (Gemini 4 Series)", fill=INK, font=F_TITLE)
    draw.text(
        (54, 80),
        "Tiered model routing between Gemini 4 Neon (fast routing & validation) and Gemini 4 Carbon (deep curation & grounded NL2SQL)",
        fill=SUB_INK,
        font=F_SUB,
    )

    # User pill
    _draw_card(
        draw,
        (60, 148, 385, 290),
        G_PURPLE,
        G_PURPLE_BG,
        "Business User / Steward",
        [
            "Asks KPI questions, audits",
            "conflicts, or approves OKF",
        ],
        badge="ENTRY POINT",
    )

    # Root coordinator
    _draw_card(
        draw,
        (490, 138, 1110, 300),
        G_BLUE,
        G_BLUE_BG,
        "semantic_coordinator (Root LlmAgent)",
        [
            "Classifies intent: CURATE_OKF | AUDIT_CONFLICTS | QUERY_KPI",
            "Manages SlidingWindowCompactor + persistent session state",
            "Prompt-injection filter & self-eval grounding verification",
        ],
        badge="gemini-4-neon  •  FAST ROUTER",
    )
    _draw_arrow(draw, (385, 219), (490, 219), G_BLUE, "Prompt", (0, -24))

    # Branch lines to 3 specialist agents
    draw.line([(800, 300), (800, 342)], fill=G_BLUE, width=3)
    draw.line([(285, 342), (1315, 342)], fill=G_BLUE, width=3)
    _draw_arrow(draw, (285, 342), (285, 392), G_YELLOW, "CURATE_OKF", (0, -14))
    _draw_arrow(draw, (800, 342), (800, 392), G_RED, "AUDIT_CONFLICTS", (0, -14))
    _draw_arrow(draw, (1315, 342), (1315, 392), G_GREEN, "QUERY_KPI", (0, -14))

    # 3 Specialist Agents
    _draw_card(
        draw,
        (60, 392, 510, 585),
        G_YELLOW,
        G_YELLOW_BG,
        "okf_curator_agent",
        [
            "Parses DDL + policy docs into OKF",
            "Writes YAML+Markdown concepts",
            "Rebuilds index.md (HITL-gated)",
            "Tools: curate_okf_*, rebuild_okf_index",
        ],
        badge="gemini-4-carbon  •  REASONING",
    )
    _draw_card(
        draw,
        (575, 392, 1025, 585),
        G_RED,
        G_RED_BG,
        "conflict_validator_agent",
        [
            "Validates OKF v0.2/v0.3 frontmatter",
            "Flags Finance vs. Marketing KPI drift",
            "Dry-runs certified SQL read-only",
            "Tools: validate_*, detect_kpi_conflict",
        ],
        badge="gemini-4-neon  •  FAST AUDIT",
    )
    _draw_card(
        draw,
        (1090, 392, 1540, 585),
        G_GREEN,
        G_GREEN_BG,
        "governed_query_agent",
        [
            "Progressive disclosure: index.md -> .md",
            "Enforces trust_tier == certified",
            "Emits [concept_id | tier | path] citations",
            "Refuses unverified KPIs (no hallucination)",
        ],
        badge="gemini-4-carbon  •  NL2SQL",
    )

    # Arrows down to Guardrails/Callback Plane
    for cx, col in ((285, G_YELLOW), (800, G_RED), (1315, G_GREEN)):
        _draw_arrow(draw, (cx, 585), (cx, 636), col)

    # Unified Guardrails, Observability & Data Plane
    draw.rounded_rectangle([60, 636, 1540, 792], radius=16, fill=WHITE, outline=G_BLUE, width=2)
    draw.rounded_rectangle([60, 636, 1540, 678], radius=14, fill=G_BLUE)
    draw.rectangle([60, 662, 1540, 678], fill=G_BLUE)
    draw.text(
        (84, 646),
        "ADK TOOL CALLBACKS, GOVERNANCE GUARDRAILS & DATA PLANE",
        fill=WHITE,
        font=F_SEC,
    )

    pillars = [
        (84, "HITL Write Stop", "before_tool_callback blocks", "unapproved OKF writes", G_RED),
        (450, "PII Redaction", "PIIScrubber masks emails,", "SSNs, keys before storage", G_YELLOW),
        (816, "OTel & Intent Logs", "structlog JSON intent vs.", "outcome + trace_id spans", G_PURPLE),
        (1182, "OKF & Warehouse", "okf_bundle/index.md +", "read-only SQLite / BigQuery", G_GREEN),
    ]
    for px, ptitle, l1, l2, col in pillars:
        draw.rounded_rectangle([px, 694, px + 334, 774], radius=10, fill=CANVAS_BG, outline=col, width=2)
        draw.text((px + 14, 704), ptitle, fill=col, font=F_SEC)
        draw.text((px + 14, 728), l1, fill=INK, font=F_CARD_B)
        draw.text((px + 14, 748), l2, fill=SUB_INK, font=F_CARD_B)

    draw.line([(60, 822), (w - 60, 822)], fill=BORDER_GREY, width=2)
    draw.text(
        (60, 840),
        "Figure 2 — 4-Agent ADK architecture with deterministic HITL stops, Pydantic tool recovery, sliding-window memory compaction, and OpenTelemetry tracing.",
        fill=SUB_INK,
        font=F_CARD_B,
    )
    draw.text((60, 870), "github.com/nkjaiswa2022/okf-semantic-guardian-adk", fill=G_BLUE, font=F_MONO)

    out = ASSETS_DIR / "fig2_adk_multi_agent_architecture.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG", optimize=True)
    return out


if __name__ == "__main__":
    p1 = generate_fig1_gcp_integration()
    p2 = generate_fig2_adk_topology()
    print(f"Generated:\n- {p1}\n- {p2}")
