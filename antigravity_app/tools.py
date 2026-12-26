"""Standalone Antigravity Agent tool definitions and executor with real diff tracking."""

from __future__ import annotations

import difflib
import glob as _glob
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import requests

PLUGIN_GROUPS: Dict[str, Dict[str, Any]] = {
    "filesystem": {
        "label": "Filesystem & Editor",
        "tools": ["read_file", "write_file", "edit_file", "list_files", "grep_search", "glob_files"],
    },
    "terminal": {
        "label": "Terminal & Python",
        "tools": ["run_shell", "run_python"],
    },
    "web": {
        "label": "Web Fetch",
        "tools": ["fetch_webpage"],
    },
}

TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {
        "name": "read_file",
        "description": "Read a text file from the workspace or filesystem.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path (relative to workspace or absolute)."},
                "start_line": {"type": "integer", "description": "Optional 1-based start line."},
                "end_line": {"type": "integer", "description": "Optional 1-based end line."},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Create or overwrite a file with new content.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Target file path."},
                "content": {"type": "string", "description": "Full content to write."},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "edit_file",
        "description": "Replace an exact target substring in a file with replacement text.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path to edit."},
                "target": {"type": "string", "description": "Exact existing text to replace."},
                "replacement": {"type": "string", "description": "New text."},
            },
            "required": ["path", "target", "replacement"],
        },
    },
    {
        "name": "list_files",
        "description": "List files and directories at a given path.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Directory path (defaults to workspace root)."},
            },
        },
    },
    {
        "name": "grep_search",
        "description": "Search for a regex or text pattern across files in the workspace.",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Text or regex pattern."},
                "path": {"type": "string", "description": "Directory to search (defaults to workspace)."},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "glob_files",
        "description": "Find files matching a glob pattern such as **/*.py.",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Glob pattern."},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "run_shell",
        "description": "Execute a shell command in the workspace directory.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to execute."},
            },
            "required": ["command"],
        },
    },
    {
        "name": "run_python",
        "description": "Run a short Python snippet for calculations or batch file inspection.",
        "parameters": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Python code to execute."},
            },
            "required": ["code"],
        },
    },
    {
        "name": "fetch_webpage",
        "description": "Fetch text content from a public HTTP/HTTPS URL.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL to fetch."},
            },
            "required": ["url"],
        },
    },
]


def is_tool_enabled(name: str, execution_mode: str = "turbo", disabled_plugins: Optional[List[str]] = None) -> bool:
    disabled = set(disabled_plugins or [])
    for pid, meta in PLUGIN_GROUPS.items():
        if pid in disabled and name in meta["tools"]:
            return False
    if execution_mode == "readonly" and name in ("write_file", "edit_file", "run_shell", "run_python"):
        return False
    return True


def _count_diff_lines(old_text: str, new_text: str) -> tuple[int, int, str]:
    diff_lines = list(
        difflib.unified_diff(
            old_text.splitlines(),
            new_text.splitlines(),
            lineterm="",
            n=2,
        )
    )
    added = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))
    return added, removed, "\n".join(diff_lines[:120])


class ToolExecutor:
    """Executes Antigravity agent tools and records per-turn file changes."""

    def __init__(self, get_workspace: Callable[[], str], get_sandbox: Callable[[], str]) -> None:
        self.get_workspace = get_workspace
        self.get_sandbox = get_sandbox
        self.turn_changes: List[Dict[str, Any]] = []

    def reset_turn(self) -> None:
        self.turn_changes = []

    def _resolve(self, raw_path: str) -> Path:
        ws = Path(self.get_workspace() or os.getcwd()).resolve()
        p = Path(raw_path)
        if not p.is_absolute():
            p = (ws / p).resolve()
        else:
            p = p.resolve()
        if self.get_sandbox() != "full_access":
            try:
                p.relative_to(ws)
            except ValueError:
                raise PermissionError(f"Path '{p}' is outside workspace '{ws}' (sandbox={self.get_sandbox()}).")
        return p

    def execute(self, name: str, args: Dict[str, Any]) -> str:
        try:
            if name == "read_file":
                p = self._resolve(str(args["path"]))
                lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
                s = max(1, int(args.get("start_line") or 1)) - 1
                e = int(args.get("end_line") or min(len(lines), s + 300))
                return "\n".join(f"{i + 1}: {lines[i]}" for i in range(s, min(e, len(lines))))

            if name == "write_file":
                if self.get_sandbox() == "read_only":
                    return "Blocked: sandbox policy is read_only."
                p = self._resolve(str(args["path"]))
                old = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
                new = str(args["content"])
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(new, encoding="utf-8")
                add, rem, diff = _count_diff_lines(old, new)
                self.turn_changes.append({"path": str(p), "added": add, "removed": rem, "diff": diff})
                return f"Wrote {p} (+{add} -{rem})."

            if name == "edit_file":
                if self.get_sandbox() == "read_only":
                    return "Blocked: sandbox policy is read_only."
                p = self._resolve(str(args["path"]))
                old = p.read_text(encoding="utf-8", errors="replace")
                target = str(args["target"])
                if target not in old:
                    return f"Target text not found in {p}."
                new = old.replace(target, str(args["replacement"]), 1)
                p.write_text(new, encoding="utf-8")
                add, rem, diff = _count_diff_lines(old, new)
                self.turn_changes.append({"path": str(p), "added": add, "removed": rem, "diff": diff})
                return f"Edited {p} (+{add} -{rem})."

            if name == "list_files":
                p = self._resolve(str(args.get("path") or "."))
                items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
                return "\n".join(f"{'[DIR] ' if x.is_dir() else ''}{x.name}" for x in items[:200])

            if name == "grep_search":
                root = self._resolve(str(args.get("path") or "."))
                rx = re.compile(str(args["pattern"]), re.IGNORECASE)
                hits: List[str] = []
                for f in root.rglob("*"):
                    if f.is_file() and f.stat().st_size < 512_000 and ".git" not in f.parts:
                        try:
                            for idx, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                                if rx.search(line):
                                    hits.append(f"{f}:{idx}: {line.strip()[:160]}")
                                    if len(hits) >= 60:
                                        return "\n".join(hits)
                        except Exception:
                            pass
                return "\n".join(hits) or "No matches found."

            if name == "glob_files":
                ws = Path(self.get_workspace() or os.getcwd()).resolve()
                matches = sorted(_glob.glob(str(ws / str(args["pattern"])), recursive=True))
                return "\n".join(matches[:150]) or "No files matched."

            if name == "run_shell":
                if self.get_sandbox() == "read_only":
                    return "Blocked: sandbox policy is read_only."
                ws = str(Path(self.get_workspace() or os.getcwd()).resolve())
                res = subprocess.run(
                    str(args["command"]),
                    shell=True,
                    cwd=ws,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                out = (res.stdout or "") + (f"\n[stderr]\n{res.stderr}" if res.stderr else "")
                return f"Exit {res.returncode}\n{out[:3000]}"

            if name == "run_python":
                if self.get_sandbox() == "read_only":
                    return "Blocked: sandbox policy is read_only."
                ws = str(Path(self.get_workspace() or os.getcwd()).resolve())
                res = subprocess.run(
                    [sys.executable, "-c", str(args["code"])],
                    cwd=ws,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                return ((res.stdout or "") + (res.stderr or ""))[:3000] or f"Exit {res.returncode}"

            if name == "fetch_webpage":
                resp = requests.get(str(args["url"]), timeout=15, headers={"User-Agent": "AntigravityDesktop/1.0"})
                text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "", resp.text)
                text = re.sub(r"<[^>]+>", " ", text)
                text = re.sub(r"\s+", " ", text).strip()
                return f"HTTP {resp.status_code}\n{text[:3000]}"

            return f"Unknown tool: {name}"
        except Exception as exc:
            return f"Tool error ({name}): {exc}"
