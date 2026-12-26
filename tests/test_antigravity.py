"""Unit tests for standalone Antigravity DeepSeek Desktop."""

from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path

if "requests" not in sys.modules:
    try:
        import requests  # noqa: F401
    except ImportError:
        sys.modules["requests"] = types.ModuleType("requests")

from antigravity_app.config import AppConfig
from antigravity_app.storage import AutomationScheduler, ConversationStore
from antigravity_app.tools import ToolExecutor


class TestStandaloneAntigravity(unittest.TestCase):
    def test_config_and_provider_profiles(self) -> None:
        cfg = AppConfig()
        self.assertEqual(cfg.provider, "deepseek")
        self.assertEqual(cfg.model, "deepseek-chat")
        cfg.api_key = "sk-ds-123"
        cfg.switch_provider_profile("ollama")
        self.assertEqual(cfg.provider, "ollama")
        self.assertEqual(cfg.base_url, "http://localhost:11434/v1")
        cfg.switch_provider_profile("deepseek")
        self.assertEqual(cfg.api_key, "sk-ds-123")

    def test_conversation_store_and_scheduler(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = ConversationStore(db_path=Path(tmp) / "sessions.db")
            sid = store.create_session(title="Chat 1", provider="deepseek", model="deepseek-chat")
            store.append_message(sid, "user", "hi")
            store.append_message(sid, "assistant", "hello", reasoning="thought", changed_files=[{"path": "a.py", "added": 3, "removed": 1}])
            msgs = store.load_messages(sid)
            self.assertEqual(len(msgs), 2)
            self.assertEqual(msgs[1]["changed_files"][0]["added"], 3)
            self.assertIn("hi", store.export_markdown(sid))

        sched = AutomationScheduler()
        self.assertEqual(sched.list_jobs(), [])

    def test_tool_executor_diff_tracking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ex = ToolExecutor(get_workspace=lambda: tmp, get_sandbox=lambda: "workspace_write")
            ex.reset_turn()
            out = ex.execute("write_file", {"path": "hello.py", "content": "print('hi')\n"})
            self.assertIn("Wrote", out)
            self.assertEqual(len(ex.turn_changes), 1)
            self.assertEqual(ex.turn_changes[0]["added"], 1)


if __name__ == "__main__":
    unittest.main()
