"""Generate a polished 1280x720 HD MP4 demo video of OKF Semantic Guardian.

Runs the live synthetic demo and golden pytest suite, captures their actual
outputs, and renders a ~42-second walkthrough video to:
    docs/assets/okf_semantic_guardian_demo.mp4
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any

import imageio.v2 as imageio
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_MP4 = REPO_ROOT / "docs" / "assets" / "okf_semantic_guardian_demo.mp4"

WIDTH, HEIGHT = 1280, 720
FPS = 24

# Palette (Google Cloud inspired dark developer theme)
BG = (15, 23, 42)          # Slate 900
CARD = (30, 41, 59)        # Slate 800
TERM_BG = (11, 17, 32)     # Deep Terminal Slate
TERM_BAR = (30, 41, 59)
BORDER = (51, 65, 85)
TEXT = (241, 245, 249)     # Slate 100
MUTED = (148, 163, 184)    # Slate 400
G_BLUE = (66, 133, 244)
G_GREEN = (52, 168, 83)
G_YELLOW = (251, 188, 5)
G_RED = (234, 67, 53)
CYAN = (56, 189, 248)


def _load_font(size: int, mono: bool = False, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        [
            "/System/Library/Fonts/Menlo.ttc",
            "/System/Library/Fonts/SFNSMono.ttf",
            "/Library/Fonts/Courier New.ttf",
        ]
        if mono
        else (
            [
                "/System/Library/Fonts/SFNS.ttf",
                "/System/Library/Fonts/HelveticaNeue.ttc",
                "/System/Library/Fonts/Helvetica.ttc",
            ]
            if bold
            else [
                "/System/Library/Fonts/HelveticaNeue.ttc",
                "/System/Library/Fonts/Helvetica.ttc",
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


FONT_TITLE = _load_font(48, bold=True)
FONT_SUBTITLE = _load_font(24)
FONT_H2 = _load_font(30, bold=True)
FONT_BODY = _load_font(20)
FONT_BADGE = _load_font(16, bold=True)
FONT_MONO = _load_font(17, mono=True)
FONT_MONO_SM = _load_font(15, mono=True)


def _draw_google_accent_bar(draw: ImageDraw.ImageDraw) -> None:
    seg = WIDTH // 4
    draw.rectangle([0, 0, seg, 6], fill=G_BLUE)
    draw.rectangle([seg, 0, seg * 2, 6], fill=G_RED)
    draw.rectangle([seg * 2, 0, seg * 3, 6], fill=G_YELLOW)
    draw.rectangle([seg * 3, 0, WIDTH, 6], fill=G_GREEN)


def _draw_footer(draw: ImageDraw.ImageDraw, step_label: str) -> None:
    draw.line([(48, HEIGHT - 48), (WIDTH - 48, HEIGHT - 48)], fill=BORDER, width=1)
    draw.text((48, HEIGHT - 36), "OKF Semantic Guardian  |  Google ADK + Open Knowledge Format", fill=MUTED, font=FONT_BADGE)
    bbox = draw.textbbox((0, 0), step_label, font=FONT_BADGE)
    draw.text((WIDTH - 48 - (bbox[2] - bbox[0]), HEIGHT - 36), step_label, fill=CYAN, font=FONT_BADGE)


def _render_title_slide() -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    _draw_google_accent_bar(draw)

    # Pill badge
    draw.rounded_rectangle([80, 140, 470, 178], radius=18, fill=(30, 58, 138), outline=G_BLUE, width=2)
    draw.text((102, 149), "GOOGLE ADK  +  OPEN KNOWLEDGE FORMAT", fill=(191, 219, 254), font=FONT_BADGE)

    draw.text((80, 210), "OKF Semantic Guardian", fill=TEXT, font=FONT_TITLE)
    draw.text(
        (80, 282),
        "Enterprise KPI Governance & Grounded Analytics Multi-Agent System",
        fill=MUTED,
        font=FONT_SUBTITLE,
    )

    highlights = [
        (G_BLUE, "4-Agent ADK Topology", "Flash routing + Pro synthesis & NL2SQL"),
        (G_GREEN, "OKF Progressive Disclosure", "index.md -> certified metrics/*.md with citations"),
        (G_YELLOW, "HITL & Security Guardrails", "Steward approval stops + read-only SQL + PII scrubber"),
        (G_RED, "Enterprise Observability", "structlog JSON intent/outcome + OpenTelemetry spans"),
    ]
    for idx, (color, heading, desc) in enumerate(highlights):
        col = idx % 2
        row = idx // 2
        x0 = 80 + col * 570
        y0 = 365 + row * 125
        draw.rounded_rectangle([x0, y0, x0 + 540, y0 + 102], radius=14, fill=CARD, outline=BORDER, width=1)
        draw.rounded_rectangle([x0, y0, x0 + 8, y0 + 102], radius=4, fill=color)
        draw.text((x0 + 28, y0 + 18), heading, fill=TEXT, font=FONT_BODY)
        draw.text((x0 + 28, y0 + 52), desc, fill=MUTED, font=FONT_MONO_SM)

    _draw_footer(draw, "End-to-End Synthetic Demo")
    return img


def _render_architecture_slide() -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    _draw_google_accent_bar(draw)

    draw.text((64, 42), "Multi-Agent Architecture (Flash vs. Pro Routing)", fill=TEXT, font=FONT_H2)
    draw.text(
        (64, 86),
        "Root coordinator delegates to specialist sub-agents through HITL & PII-scrubbed callbacks",
        fill=MUTED,
        font=FONT_BODY,
    )

    # Root Coordinator box
    draw.rounded_rectangle([390, 145, 890, 245], radius=14, fill=(23, 37, 84), outline=G_BLUE, width=2)
    draw.text((420, 162), "semantic_coordinator", fill=TEXT, font=FONT_BODY)
    draw.text((420, 192), "Model: gemini-2.5-flash  |  Root Intent Router", fill=CYAN, font=FONT_MONO_SM)
    draw.text((420, 214), "Classifies: CURATE_OKF | AUDIT_CONFLICTS | QUERY_KPI", fill=MUTED, font=FONT_MONO_SM)

    # Connector lines
    draw.line([(640, 245), (640, 285)], fill=G_BLUE, width=3)
    draw.line([(230, 285), (1050, 285)], fill=G_BLUE, width=3)
    for cx in (230, 640, 1050):
        draw.line([(cx, 285), (cx, 320)], fill=G_BLUE, width=3)

    agents = [
        (60, "okf_curator_agent", "gemini-2.5-pro", G_YELLOW, [
            "Synthesizes DDL + policies",
            "into OKF YAML+Markdown",
            "Rebuilds index.md (HITL)",
        ]),
        (470, "conflict_validator_agent", "gemini-2.5-flash", G_RED, [
            "Validates OKF frontmatter",
            "Flags Finance vs Marketing",
            "KPI formula conflicts",
        ]),
        (880, "governed_query_agent", "gemini-2.5-pro", G_GREEN, [
            "Traverses index.md -> .md",
            "Runs certified SQL + cites",
            "Refuses unverified KPIs",
        ]),
    ]
    for x0, name, model, color, bullets in agents:
        draw.rounded_rectangle([x0, 320, x0 + 340, 485], radius=14, fill=CARD, outline=color, width=2)
        draw.text((x0 + 20, 336), name, fill=TEXT, font=FONT_BODY)
        draw.text((x0 + 20, 366), f"Model: {model}", fill=color, font=FONT_MONO_SM)
        for bi, b in enumerate(bullets):
            draw.text((x0 + 20, 398 + bi * 24), f"• {b}", fill=MUTED, font=FONT_MONO_SM)

    # Guardrails / Data layer bar
    draw.rounded_rectangle([60, 525, 1220, 635], radius=14, fill=TERM_BG, outline=G_GREEN, width=2)
    draw.text((88, 542), "ADK Callbacks & Data Plane", fill=G_GREEN, font=FONT_BODY)
    draw.text(
        (88, 574),
        "before_tool_callback (HITL Write Stop + Intent Log)  ->  okf_bundle/ + SQLite Warehouse  ->  after_tool_callback (Outcome + OTel + PII Scrubber)",
        fill=TEXT,
        font=FONT_MONO_SM,
    )
    draw.text(
        (88, 600),
        "Async Memory: asyncio.create_task()  |  SlidingWindowCompactor  |  GCP Secret Manager (Zero Hardcoded Keys)",
        fill=MUTED,
        font=FONT_MONO_SM,
    )

    _draw_footer(draw, "Architecture Overview")
    return img


def _render_terminal_frame(
    title: str,
    subtitle: str,
    command: str,
    lines: list[tuple[str, tuple[int, int, int]]],
    step_label: str,
) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    _draw_google_accent_bar(draw)

    draw.text((56, 28), title, fill=TEXT, font=FONT_H2)
    draw.text((56, 68), subtitle, fill=MUTED, font=FONT_BODY)

    # Terminal window
    tx0, ty0, tx1, ty1 = 56, 110, WIDTH - 56, HEIGHT - 66
    draw.rounded_rectangle([tx0, ty0, tx1, ty1], radius=14, fill=TERM_BG, outline=BORDER, width=2)
    draw.rounded_rectangle([tx0, ty0, tx1, ty0 + 38], radius=14, fill=TERM_BAR)
    draw.rectangle([tx0, ty0 + 24, tx1, ty0 + 38], fill=TERM_BAR)

    # macOS traffic lights
    for i, c in enumerate((G_RED, G_YELLOW, G_GREEN)):
        draw.ellipse([tx0 + 18 + i * 22, ty0 + 13, tx0 + 30 + i * 22, ty0 + 25], fill=c)
    draw.text((tx0 + 96, ty0 + 10), "zsh — okf-guardian-agent", fill=MUTED, font=FONT_MONO_SM)

    # Command prompt line
    y = ty0 + 54
    draw.text((tx0 + 22, y), f"$ {command}", fill=CYAN, font=FONT_MONO)
    y += 34

    # Terminal output lines
    max_y = ty1 - 24
    for text_line, color in lines:
        if y > max_y:
            break
        draw.text((tx0 + 22, y), text_line, fill=color, font=FONT_MONO_SM)
        y += 23

    _draw_footer(draw, step_label)
    return img


def _render_closing_slide() -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    _draw_google_accent_bar(draw)

    draw.text((80, 120), "Ready to Deploy on Google Cloud", fill=TEXT, font=FONT_TITLE)
    draw.text((80, 190), "Run locally offline or deploy directly to Cloud Run / Vertex AI Agent Engine", fill=MUTED, font=FONT_SUBTITLE)

    cmds = [
        ("# 1. Run end-to-end synthetic demo locally", MUTED),
        ("python -m data.synthetic.seed_warehouse && python -m scripts.run_demo", CYAN),
        ("", TEXT),
        ("# 2. Execute 18-case golden evaluation suite", MUTED),
        ("pytest evals/golden_kpi_eval.py -v", G_GREEN),
        ("", TEXT),
        ("# 3. Launch ADK Web UI or deploy to Cloud Run", MUTED),
        ("adk web --host 127.0.0.1 --port 8000 .", G_YELLOW),
        ("adk deploy cloud_run --project=$GCP_PROJECT_ID --region=us-central1 agents", G_BLUE),
    ]
    draw.rounded_rectangle([80, 260, 1200, 560], radius=14, fill=TERM_BG, outline=BORDER, width=2)
    y = 290
    for line, color in cmds:
        draw.text((112, y), line, fill=color, font=FONT_MONO)
        y += 28

    _draw_footer(draw, "Open Source  |  Apache 2.0")
    return img


def _wrap_colored(text: str, color: tuple[int, int, int], width: int = 108) -> list[tuple[str, tuple[int, int, int]]]:
    out: list[tuple[str, tuple[int, int, int]]] = []
    for raw in text.splitlines():
        wrapped = textwrap.wrap(raw, width=width) or [""]
        for w in wrapped:
            out.append((w, color))
    return out


def _capture_live_outputs() -> tuple[str, str]:
    py = sys.executable
    demo_proc = subprocess.run(
        [py, "-m", "scripts.run_demo"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    pytest_proc = subprocess.run(
        [py, "-m", "pytest", "evals/golden_kpi_eval.py", "-v"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return demo_proc.stdout, pytest_proc.stdout


def _extract_clean_demo_sections(raw_stdout: str) -> dict[str, list[tuple[str, tuple[int, int, int]]]]:
    lines = [ln for ln in raw_stdout.splitlines() if ln.strip()]
    # Separate human-readable demo output from raw JSON log lines
    readable = [ln for ln in lines if not ln.lstrip().startswith("{")]
    json_logs = [ln for ln in lines if ln.lstrip().startswith("{")]

    sec_audit: list[tuple[str, tuple[int, int, int]]] = []
    sec_query: list[tuple[str, tuple[int, int, int]]] = []
    sec_hitl: list[tuple[str, tuple[int, int, int]]] = []

    mode = "audit"
    for ln in readable:
        if ln.startswith("[4/6]"):
            mode = "query"
        elif ln.startswith("[6/6]"):
            mode = "hitl"
        color = TEXT
        if ln.startswith("["):
            color = G_BLUE
        elif "Routed to:" in ln:
            color = CYAN
        elif "REFUSAL" in ln or "HITL_APPROVAL_REQUIRED" in ln:
            color = G_YELLOW
        elif "Validated" in ln or "grounded_check_passed" in ln:
            color = G_GREEN
        elif "REDACTED_" in ln:
            color = G_GREEN

        wrapped = _wrap_colored(ln, color)
        if mode == "audit":
            sec_audit.extend(wrapped)
        elif mode == "query":
            sec_query.extend(wrapped)
        else:
            sec_hitl.extend(wrapped)

    if json_logs:
        sec_hitl.append(("", TEXT))
        sec_hitl.append(("--- Sample Structured Intent/Outcome JSON Log (OTel Correlated) ---", MUTED))
        sec_hitl.extend(_wrap_colored(json_logs[0][:210] + "...", CYAN))

    return {"audit": sec_audit, "query": sec_query, "hitl": sec_hitl}


def _append_animated_terminal(
    writer: Any,
    title: str,
    subtitle: str,
    command: str,
    lines: list[tuple[str, tuple[int, int, int]]],
    step_label: str,
    hold_seconds: float = 4.5,
) -> None:
    # Reveal lines progressively for smooth terminal feel
    step_frames = max(1, int(FPS * 0.14))
    for i in range(1, len(lines) + 1):
        frame = _render_terminal_frame(title, subtitle, command, lines[:i], step_label)
        arr = np.asarray(frame)
        for _ in range(step_frames):
            writer.append_data(arr)
    # Hold final frame
    final_arr = np.asarray(_render_terminal_frame(title, subtitle, command, lines, step_label))
    for _ in range(int(FPS * hold_seconds)):
        writer.append_data(final_arr)


def generate_video() -> Path:
    OUTPUT_MP4.parent.mkdir(parents=True, exist_ok=True)
    demo_out, pytest_out = _capture_live_outputs()
    sections = _extract_clean_demo_sections(demo_out)

    pytest_lines: list[tuple[str, tuple[int, int, int]]] = []
    for ln in pytest_out.splitlines():
        if "PASSED" in ln:
            pytest_lines.append((ln[:106], G_GREEN))
        elif "passed in" in ln:
            pytest_lines.append(("", TEXT))
            pytest_lines.append((ln[:106], CYAN))

    with imageio.get_writer(OUTPUT_MP4, fps=FPS, codec="libx264", quality=8) as writer:
        # 1. Title slide (3.5s)
        title_arr = np.asarray(_render_title_slide())
        for _ in range(int(FPS * 3.5)):
            writer.append_data(title_arr)

        # 2. Architecture slide (4.5s)
        arch_arr = np.asarray(_render_architecture_slide())
        for _ in range(int(FPS * 4.5)):
            writer.append_data(arch_arr)

        # 3. Live Demo Part 1: Validation & KPI Conflict Audit
        _append_animated_terminal(
            writer,
            "1. OKF Validation & Cross-Department KPI Conflict Audit",
            "conflict_validator_agent (gemini-2.5-flash) flags Finance vs. Marketing divergence",
            "python -m scripts.run_demo",
            sections["audit"],
            "Demo 1 / 4  —  Conflict Audit",
            hold_seconds=4.5,
        )

        # 4. Live Demo Part 2: Governed Query + Mandatory Refusal
        _append_animated_terminal(
            writer,
            "2. Progressive Disclosure NL2SQL & Mandatory Refusal",
            "governed_query_agent (gemini-2.5-pro) cites certified OKF concepts and refuses unverified KPIs",
            "python -m scripts.run_demo",
            sections["query"],
            "Demo 2 / 4  —  Governed Analytics",
            hold_seconds=4.5,
        )

        # 5. Live Demo Part 3: HITL Write Stop, OTel Spans & PII Redaction
        _append_animated_terminal(
            writer,
            "3. HITL Steward Stop, PII Redaction & OpenTelemetry Tracing",
            "before_tool_callback blocks unapproved writes; PIIScrubber redacts before storage",
            "python -m scripts.run_demo",
            sections["hitl"],
            "Demo 3 / 4  —  HITL & Observability",
            hold_seconds=4.5,
        )

        # 6. Golden Evaluation Suite (18/18 passed)
        _append_animated_terminal(
            writer,
            "4. Automated Golden Evaluation Suite (18 / 18 Passing)",
            "Verifies NL2SQL accuracy, conflict detection, HITL blocks, compaction, PII & Secret Manager",
            "pytest evals/golden_kpi_eval.py -v",
            pytest_lines,
            "Demo 4 / 4  —  Golden Eval Suite",
            hold_seconds=4.0,
        )

        # 7. Closing Quickstart Slide (3.5s)
        close_arr = np.asarray(_render_closing_slide())
        for _ in range(int(FPS * 3.5)):
            writer.append_data(close_arr)

    return OUTPUT_MP4


if __name__ == "__main__":
    out = generate_video()
    size_mb = out.stat().st_size / (1024 * 1024)
    print(f"Generated HD demo video: {out} ({size_mb:.2f} MB)")
