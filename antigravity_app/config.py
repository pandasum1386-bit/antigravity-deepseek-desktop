"""Standalone configuration for Antigravity DeepSeek Desktop."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List

APP_DIR = Path.home() / ".antigravity_deepseek"
CONFIG_FILE = APP_DIR / "config.json"

PROVIDER_PRESETS: Dict[str, Dict[str, str]] = {
    "deepseek": {
        "label": "DeepSeek API (V3 / Reasoner)",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
    },
    "ollama": {
        "label": "Ollama (Local — No API Key)",
        "base_url": "http://localhost:11434/v1",
        "model": "qwen2.5-coder:7b",
    },
    "lmstudio": {
        "label": "LM Studio (Local — No API Key)",
        "base_url": "http://localhost:1234/v1",
        "model": "local-model",
    },
    "gemini": {
        "label": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "model": "gemini-2.5-flash",
    },
    "openai": {
        "label": "OpenAI / Compatible",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "base_url": "https://api.anthropic.com/v1",
        "model": "claude-sonnet-4-20250514",
    },
    "openrouter": {
        "label": "OpenRouter (OpenAI-compat)",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "deepseek/deepseek-chat",
    },
    "custom": {
        "label": "Custom OpenAI-Compatible (vLLM / OneAPI / Local)",
        "base_url": "http://localhost:8000/v1",
        "model": "default",
    },
}

LOCAL_PROVIDERS = {"ollama", "lmstudio", "custom"}

DEFAULT_SYSTEM_PROMPT = (
    "You are NONGRAVITY, an expert AI coding and knowledge-work agent. "
    "Use available tools to inspect files, search code, edit files accurately, and run terminal commands. "
    "Be concise, verify changes before reporting, and never fabricate file contents or command output."
)


@dataclass
class AppConfig:
    provider: str = "deepseek"
    api_key: str = ""
    base_url: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"
    temperature: float = 0.3
    max_tokens: int = 4096
    system_prompt: str = DEFAULT_SYSTEM_PROMPT

    workspace_dir: str = ""
    recent_folders: List[str] = field(default_factory=list)
    active_session_id: str = ""

    # Execution & Sandbox
    execution_mode: str = "turbo"  # "turbo", "standard", "ptc", "readonly"
    sandbox_policy: str = "workspace_write"  # "read_only", "workspace_write", "full_access"
    confirm_file_writes: bool = False
    max_tool_steps: int = 40
    max_history_turns: int = 24
    auto_start_ollama: bool = True

    # Customizations (Rules & MCP Servers — inspired by Antigravity video reference)
    agent_rules: str = ""
    mcp_servers: List[Dict[str, str]] = field(default_factory=list)

    # UI Preferences (Picture 1 & Picture 2)
    surface_layout: str = "engineering"  # "knowledge" or "engineering"
    queue_messages: bool = True
    send_with_ctrl_enter: bool = False
    prevent_sleep: bool = False
    keep_in_tray: bool = True
    auto_check_updates: bool = True
    always_on_top: bool = False
    animations_enabled: bool = True
    ui_language: str = "zh-TW"  # "zh-TW" or "en"
    sidebar_collapsed: bool = False
    user_name: str = "One Friend"
    user_email: str = ""
    disabled_plugins: List[str] = field(default_factory=list)
    api_profiles: Dict[str, Dict[str, str]] = field(default_factory=dict)

    def effective_provider_mode(self) -> str:
        if self.provider == "gemini":
            return "gemini"
        if self.provider == "anthropic":
            return "anthropic"
        return "openai"

    def is_local_provider(self) -> bool:
        return self.provider in LOCAL_PROVIDERS

    def normalized_base_url(self) -> str:
        return self.base_url.strip().rstrip("/")

    def save_provider_profile(self) -> None:
        if not isinstance(self.api_profiles, dict):
            self.api_profiles = {}
        self.api_profiles[self.provider] = {
            "api_key": self.api_key,
            "base_url": self.base_url,
            "model": self.model,
        }

    def switch_provider_profile(self, new_provider: str) -> None:
        self.save_provider_profile()
        self.provider = new_provider
        saved = self.api_profiles.get(new_provider) if isinstance(self.api_profiles, dict) else None
        preset = PROVIDER_PRESETS.get(new_provider, {})
        if isinstance(saved, dict) and (saved.get("base_url") or saved.get("model") or saved.get("api_key")):
            self.api_key = str(saved.get("api_key", ""))
            self.base_url = str(saved.get("base_url") or preset.get("base_url", ""))
            self.model = str(saved.get("model") or preset.get("model", ""))
        else:
            self.api_key = ""
            self.base_url = str(preset.get("base_url", ""))
            self.model = str(preset.get("model", ""))

    def add_recent_folder(self, folder: str) -> None:
        if not folder:
            return
        norm = os.path.abspath(folder)
        self.recent_folders = [norm] + [f for f in self.recent_folders if f != norm]
        self.recent_folders = self.recent_folders[:8]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "AppConfig":
        valid = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in data.items() if k in valid})


def load_config(path: Path = CONFIG_FILE) -> AppConfig:
    try:
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return AppConfig.from_dict(raw)
    except Exception:
        pass
    return AppConfig()


def save_config(cfg: AppConfig, path: Path = CONFIG_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg.to_dict(), indent=2), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
