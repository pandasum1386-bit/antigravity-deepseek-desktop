"""SQLite conversation persistence, telemetry, and automation scheduler."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .config import APP_DIR

DB_FILE = APP_DIR / "sessions.db"


class TelemetryTracker:
    """Tracks requests, prompt/completion tokens, DeepSeek cache hits, and tok/s."""

    def __init__(self) -> None:
        self.turns = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.cached_tokens = 0
        self.total_sec = 0.0

    def record(self, p_tok: int, c_tok: int, cached: int, dt: float) -> None:
        self.turns += 1
        self.prompt_tokens += max(0, int(p_tok))
        self.completion_tokens += max(0, int(c_tok))
        self.cached_tokens += max(0, int(cached))
        self.total_sec += max(0.01, float(dt))

    def cache_hit_pct(self) -> float:
        if self.prompt_tokens <= 0:
            return 0.0
        return (self.cached_tokens / self.prompt_tokens) * 100.0

    def format_summary(self) -> str:
        tps = self.completion_tokens / max(0.01, self.total_sec)
        return (
            f"{self.turns} req | {self.prompt_tokens + self.completion_tokens} tok | "
            f"{tps:.1f} tok/s | cache {self.cache_hit_pct():.0f}%"
        )


class ConversationStore:
    """Thread-safe SQLite conversation and message store."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or DB_FILE
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, contextlib.closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    provider TEXT DEFAULT '',
                    model TEXT DEFAULT '',
                    workspace TEXT DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    ts REAL NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    reasoning TEXT DEFAULT '',
                    changed_files TEXT DEFAULT '[]'
                )
                """
            )
            conn.commit()

    def create_session(self, title: str = "New Conversation", provider: str = "", model: str = "", workspace: str = "") -> str:
        sid = uuid.uuid4().hex[:12]
        now = time.time()
        with self._lock, contextlib.closing(self._connect()) as conn:
            conn.execute(
                "INSERT INTO conversations(id, title, provider, model, workspace, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
                (sid, title[:120] or "New Conversation", provider, model, workspace, now, now),
            )
            conn.commit()
        return sid

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, contextlib.closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM conversations WHERE id=?", (session_id,)).fetchone()
            return dict(row) if row else None

    def list_sessions(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock, contextlib.closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def rename_session(self, session_id: str, title: str) -> None:
        with self._lock, contextlib.closing(self._connect()) as conn:
            conn.execute(
                "UPDATE conversations SET title=?, updated_at=? WHERE id=?",
                (title[:120] or "New Conversation", time.time(), session_id),
            )
            conn.commit()

    def delete_session(self, session_id: str) -> None:
        with self._lock, contextlib.closing(self._connect()) as conn:
            conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
            conn.execute("DELETE FROM conversations WHERE id=?", (session_id,))
            conn.commit()

    def append_message(
        self,
        session_id: str,
        role: str,
        content: str,
        reasoning: str = "",
        changed_files: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        now = time.time()
        files_json = json.dumps(changed_files or [], ensure_ascii=False)
        with self._lock, contextlib.closing(self._connect()) as conn:
            conn.execute(
                "INSERT INTO messages(session_id, ts, role, content, reasoning, changed_files) VALUES (?,?,?,?,?,?)",
                (session_id, now, role, content, reasoning, files_json),
            )
            conn.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now, session_id))
            conn.commit()

    def load_messages(self, session_id: str) -> List[Dict[str, Any]]:
        with self._lock, contextlib.closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM messages WHERE session_id=? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                try:
                    d["changed_files"] = json.loads(d.get("changed_files") or "[]")
                except Exception:
                    d["changed_files"] = []
                out.append(d)
            return out

    def fork_session(self, session_id: str) -> str:
        orig = self.get_session(session_id)
        if not orig:
            return self.create_session()
        new_sid = self.create_session(
            title=f"{orig['title']} (Fork)",
            provider=orig.get("provider", ""),
            model=orig.get("model", ""),
            workspace=orig.get("workspace", ""),
        )
        for m in self.load_messages(session_id):
            self.append_message(new_sid, m["role"], m["content"], m.get("reasoning", ""), m.get("changed_files", []))
        return new_sid

    def export_markdown(self, session_id: str) -> str:
        s = self.get_session(session_id)
        title = s["title"] if s else session_id
        lines = [f"# {title}\n"]
        for m in self.load_messages(session_id):
            lines.append(f"## {m['role'].upper()}\n\n{m['content']}\n")
        return "\n".join(lines)


@dataclass
class ScheduledJob:
    id: str
    name: str
    prompt: str
    interval_sec: int
    next_run_ts: float
    enabled: bool = True


class AutomationScheduler:
    """Lightweight background interval scheduler."""

    def __init__(self, on_trigger: Optional[Callable[[ScheduledJob], None]] = None) -> None:
        self.on_trigger = on_trigger
        self._jobs: Dict[str, ScheduledJob] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def add_job(self, name: str, prompt: str, interval_sec: int = 300) -> ScheduledJob:
        sec = max(15, int(interval_sec))
        jid = uuid.uuid4().hex[:8]
        job = ScheduledJob(id=jid, name=name or f"Task-{jid}", prompt=prompt, interval_sec=sec, next_run_ts=time.time() + sec)
        with self._lock:
            self._jobs[jid] = job
        self._ensure_running()
        return job

    def list_jobs(self) -> List[ScheduledJob]:
        with self._lock:
            return list(self._jobs.values())

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            return self._jobs.pop(job_id, None) is not None

    def _ensure_running(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            now = time.time()
            due: List[ScheduledJob] = []
            with self._lock:
                for j in self._jobs.values():
                    if j.enabled and now >= j.next_run_ts:
                        j.next_run_ts = now + j.interval_sec
                        due.append(j)
            for j in due:
                if self.on_trigger:
                    try:
                        self.on_trigger(j)
                    except Exception:
                        pass
            self._stop.wait(2.0)
