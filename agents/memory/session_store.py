"""Persistent session state, sliding-window history compaction, and async memory writes.

Covers Category 2 (Context & Memory):
- Sliding-window conversation history compaction (`SlidingWindowCompactor`).
- Persistent SQLite DB + lightweight vector similarity memory store (`PersistentOKFSessionStore`),
  plus ADK `DatabaseSessionService` builder for native ADK runtime persistence.
- Non-blocking asynchronous memory consolidation via `asyncio.create_task()` with mandatory
  PII redaction prior to storage.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agents.config import DEFAULT_CONFIG
from agents.observability.telemetry import traced_span
from agents.plugins.guardrails import PIIScrubber


@dataclass(frozen=True)
class ConversationTurn:
    """Single message turn stored in session history."""

    role: str
    content: str
    pinned: bool = False
    timestamp: str = ""


class SlidingWindowCompactor:
    """Compacts long conversation histories while preserving pinned governance decisions.

    When the turn count exceeds `max_turns` or estimated tokens exceed `max_token_budget`,
    older non-pinned turns are folded into a deterministic rolling summary so the active
    context stays bounded and fast.
    """

    def __init__(self, max_turns: int = 8, max_token_budget: int = 2400) -> None:
        self.max_turns = max_turns
        self.max_token_budget = max_token_budget

    @staticmethod
    def estimate_tokens(text: str) -> int:
        return max(1, len(text.split()) * 4 // 3)

    def compact(
        self,
        turns: list[ConversationTurn],
        existing_summary: str = "",
    ) -> tuple[list[ConversationTurn], str]:
        """Return `(retained_turns, updated_rolling_summary)`."""
        pinned = [t for t in turns if t.pinned]
        regular = [t for t in turns if not t.pinned]

        total_tokens = sum(self.estimate_tokens(t.content) for t in turns)
        if len(regular) <= self.max_turns and total_tokens <= self.max_token_budget:
            return turns, existing_summary

        # Evict oldest regular turns until within both turn and token budgets
        evicted: list[ConversationTurn] = []
        retained = list(regular)
        while retained and (
            len(retained) > self.max_turns
            or sum(self.estimate_tokens(t.content) for t in (pinned + retained))
            > self.max_token_budget
        ):
            evicted.append(retained.pop(0))

        summary_lines = [existing_summary.strip()] if existing_summary.strip() else []
        for turn in evicted:
            snippet = PIIScrubber.scrub_text(turn.content).replace("\n", " ")[:140]
            summary_lines.append(f"- [{turn.role}] {snippet}")

        updated_summary = "\n".join(summary_lines[-20:])
        return pinned + retained, updated_summary


def _tokenize_for_vector(text: str) -> Counter[str]:
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    return Counter(t for t in tokens if len(t) >= 2)


def _cosine_similarity(vec_a: Counter[str], vec_b: Counter[str]) -> float:
    if not vec_a or not vec_b:
        return 0.0
    common = set(vec_a.keys()).intersection(vec_b.keys())
    dot = sum(vec_a[k] * vec_b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
    norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class PersistentOKFSessionStore:
    """SQLite-backed persistent session state & vector-indexed semantic memory store.

    All database queries use parameterized placeholders (`?`) to prevent SQL injection,
    and every text payload is passed through `PIIScrubber` before being written to disk.
    """

    def __init__(
        self,
        db_path: Path | str | None = None,
        compactor: SlidingWindowCompactor | None = None,
    ) -> None:
        self.db_path = Path(db_path).resolve() if db_path else DEFAULT_CONFIG.session_db_path
        self.compactor = compactor or SlidingWindowCompactor()
        self._background_tasks: set[asyncio.Task[Any]] = set()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS session_turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    pinned INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS session_summaries (
                    session_id TEXT PRIMARY KEY,
                    rolling_summary TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS semantic_memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    memory_text TEXT NOT NULL,
                    token_vector_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.commit()

    def append_turn(
        self,
        session_id: str,
        role: str,
        content: str,
        pinned: bool = False,
    ) -> dict[str, Any]:
        """Persist a PII-scrubbed turn and compact history when budgets are exceeded."""
        scrubbed = PIIScrubber.scrub_text(content)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO session_turns (session_id, role, content, pinned, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, role, scrubbed, 1 if pinned else 0, now),
            )
            rows = conn.execute(
                """
                SELECT role, content, pinned, created_at
                FROM session_turns
                WHERE session_id = ?
                ORDER BY id ASC
                """,
                (session_id,),
            ).fetchall()
            summary_row = conn.execute(
                "SELECT rolling_summary FROM session_summaries WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            existing_summary = summary_row["rolling_summary"] if summary_row else ""

            turns = [
                ConversationTurn(
                    role=r["role"],
                    content=r["content"],
                    pinned=bool(r["pinned"]),
                    timestamp=r["created_at"],
                )
                for r in rows
            ]
            retained, new_summary = self.compactor.compact(turns, existing_summary)
            compacted = len(retained) < len(turns)

            if compacted:
                conn.execute("DELETE FROM session_turns WHERE session_id = ?", (session_id,))
                conn.executemany(
                    """
                    INSERT INTO session_turns (session_id, role, content, pinned, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (session_id, t.role, t.content, 1 if t.pinned else 0, t.timestamp or now)
                        for t in retained
                    ],
                )
                conn.execute(
                    """
                    INSERT INTO session_summaries (session_id, rolling_summary, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(session_id) DO UPDATE SET
                        rolling_summary = excluded.rolling_summary,
                        updated_at = excluded.updated_at
                    """,
                    (session_id, new_summary, now),
                )
            conn.commit()

        return {
            "session_id": session_id,
            "retained_turn_count": len(retained),
            "compacted": compacted,
            "rolling_summary": new_summary,
        }

    def get_session_context(self, session_id: str) -> dict[str, Any]:
        """Load persisted turns and rolling summary for a session."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT role, content, pinned, created_at
                FROM session_turns
                WHERE session_id = ?
                ORDER BY id ASC
                """,
                (session_id,),
            ).fetchall()
            summary_row = conn.execute(
                "SELECT rolling_summary FROM session_summaries WHERE session_id = ?",
                (session_id,),
            ).fetchone()

        return {
            "session_id": session_id,
            "rolling_summary": summary_row["rolling_summary"] if summary_row else "",
            "turns": [dict(r) for r in rows],
        }

    def _write_semantic_memory_sync(
        self,
        session_id: str,
        topic: str,
        memory_text: str,
    ) -> int:
        scrubbed_topic = PIIScrubber.scrub_text(topic)
        scrubbed_text = PIIScrubber.scrub_text(memory_text)
        vec = _tokenize_for_vector(f"{scrubbed_topic} {scrubbed_text}")
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        with traced_span("memory.consolidate", {"session.id": session_id, "memory.topic": scrubbed_topic}):
            with self._connect() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO semantic_memories (
                        session_id, topic, memory_text, token_vector_json, created_at
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (session_id, scrubbed_topic, scrubbed_text, json.dumps(dict(vec)), now),
                )
                conn.commit()
                return int(cursor.lastrowid or 0)

    def schedule_memory_consolidation(
        self,
        session_id: str,
        topic: str,
        memory_text: str,
    ) -> asyncio.Task[int]:
        """Schedule a non-blocking background memory write via `asyncio.create_task()`."""

        async def _worker() -> int:
            return await asyncio.to_thread(
                self._write_semantic_memory_sync,
                session_id,
                topic,
                memory_text,
            )

        task = asyncio.create_task(_worker())
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)
        return task

    async def flush_pending_memories(self) -> None:
        """Await all in-flight background memory consolidation tasks."""
        if self._background_tasks:
            await asyncio.gather(*list(self._background_tasks), return_exceptions=True)

    def search_semantic_memories(
        self,
        query: str,
        top_k: int = 3,
        session_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve top-k relevant consolidated memories using cosine vector similarity."""
        query_vec = _tokenize_for_vector(PIIScrubber.scrub_text(query))
        with self._connect() as conn:
            if session_id:
                rows = conn.execute(
                    """
                    SELECT id, session_id, topic, memory_text, token_vector_json, created_at
                    FROM semantic_memories
                    WHERE session_id = ?
                    """,
                    (session_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, session_id, topic, memory_text, token_vector_json, created_at
                    FROM semantic_memories
                    """
                ).fetchall()

        scored: list[tuple[float, dict[str, Any]]] = []
        for row in rows:
            stored_vec = Counter(json.loads(row["token_vector_json"]))
            score = _cosine_similarity(query_vec, stored_vec)
            if score > 0.0:
                scored.append(
                    (
                        score,
                        {
                            "id": row["id"],
                            "session_id": row["session_id"],
                            "topic": row["topic"],
                            "memory_text": row["memory_text"],
                            "similarity": round(score, 4),
                            "created_at": row["created_at"],
                        },
                    )
                )
        scored.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in scored[:top_k]]


def build_adk_session_service(db_path: Path | str | None = None) -> Any:
    """Create a native ADK `DatabaseSessionService` backed by SQLite when google-adk is installed."""
    target = Path(db_path).resolve() if db_path else DEFAULT_CONFIG.session_db_path
    db_url = f"sqlite:///{target}"
    try:
        from google.adk.sessions import DatabaseSessionService  # type: ignore[import-untyped]

        return DatabaseSessionService(db_url=db_url)
    except Exception:
        return PersistentOKFSessionStore(db_path=target)
