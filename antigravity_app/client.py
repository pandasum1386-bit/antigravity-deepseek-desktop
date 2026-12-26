"""Multi-provider AI client (DeepSeek V3/R1, Ollama, Gemini, OpenAI, Claude, OpenRouter, Custom)."""

from __future__ import annotations

import json
import re
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

from .config import AppConfig
from .storage import TelemetryTracker
from .tools import TOOL_SCHEMAS, ToolExecutor, is_tool_enabled


def _extract_error(resp: requests.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"])
            if err:
                return str(err)
            if data.get("message"):
                return str(data["message"])
    except Exception:
        pass
    return resp.text[:400] or f"HTTP {resp.status_code}"


class AntigravityClient:
    """Unified multi-API client with tool-calling loop and DeepSeek reasoning/cache telemetry."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._http = requests.Session()
        self.telemetry = TelemetryTracker()
        self.on_telemetry: Optional[Callable[[str], None]] = None

    def list_available_models(self) -> List[str]:
        mode = self.config.effective_provider_mode()
        base = self.config.normalized_base_url()
        if mode == "openai":
            url = f"{base}/models" if not base.endswith("/models") else base
            headers = {}
            if self.config.api_key.strip():
                headers["Authorization"] = f"Bearer {self.config.api_key.strip()}"
            resp = self._http.get(url, headers=headers, timeout=15)
            if not resp.ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {_extract_error(resp)}")
            data = resp.json()
            items = data.get("data") or data.get("models") or []
            out: List[str] = []
            for item in items:
                if isinstance(item, dict):
                    mid = item.get("id") or item.get("name")
                    if mid:
                        out.append(str(mid))
                elif isinstance(item, str):
                    out.append(item)
            return sorted(set(out))
        if mode == "gemini":
            url = f"{base}/models?key={self.config.api_key.strip()}"
            resp = self._http.get(url, timeout=15)
            if not resp.ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {_extract_error(resp)}")
            return sorted(
                str(m.get("name", "")).replace("models/", "")
                for m in resp.json().get("models", [])
                if m.get("name")
            )
        return [self.config.model]

    def test_connection(self) -> str:
        if not self.config.is_local_provider() and not self.config.api_key.strip():
            raise ValueError("API key is required for cloud providers (or switch to Ollama / LM Studio).")
        mode = self.config.effective_provider_mode()
        base = self.config.normalized_base_url()
        if mode == "openai":
            url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
            headers = {"Content-Type": "application/json"}
            if self.config.api_key.strip():
                headers["Authorization"] = f"Bearer {self.config.api_key.strip()}"
            resp = self._http.post(
                url,
                headers=headers,
                json={"model": self.config.model, "messages": [{"role": "user", "content": "Reply with: ONLINE"}], "max_tokens": 16},
                timeout=30,
            )
            if not resp.ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {_extract_error(resp)}")
            txt = str(resp.json()["choices"][0]["message"].get("content") or "ONLINE").strip()
            return f"Connected ({self.config.model}): {txt[:60]}"
        if mode == "anthropic":
            resp = self._http.post(
                f"{base}/messages",
                headers={"Content-Type": "application/json", "x-api-key": self.config.api_key.strip(), "anthropic-version": "2023-06-01"},
                json={"model": self.config.model, "max_tokens": 16, "messages": [{"role": "user", "content": "Reply with: ONLINE"}]},
                timeout=30,
            )
            if not resp.ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {_extract_error(resp)}")
            return f"Connected ({self.config.model}): ONLINE"
        resp = self._http.post(
            f"{base}/models/{self.config.model}:generateContent?key={self.config.api_key.strip()}",
            json={"contents": [{"role": "user", "parts": [{"text": "Reply with: ONLINE"}]}]},
            timeout=30,
        )
        if not resp.ok:
            raise RuntimeError(f"HTTP {resp.status_code}: {_extract_error(resp)}")
        return f"Connected ({self.config.model}): ONLINE"

    def run_turn(
        self,
        history: List[Dict[str, str]],
        user_text: str,
        executor: ToolExecutor,
        image_b64: Optional[str] = None,
        on_status: Optional[Callable[[str], None]] = None,
        on_tool_log: Optional[Callable[[str, str], None]] = None,
    ) -> Tuple[str, str]:
        """Run a full assistant turn. Returns (reply_text, reasoning_text)."""
        if not self.config.is_local_provider() and not self.config.api_key.strip():
            raise ValueError("No API key configured. Open Settings → Models to enter your DeepSeek or API key, or select Ollama.")
        executor.reset_turn()
        mode = self.config.effective_provider_mode()
        if mode == "openai":
            return self._run_openai(history, user_text, executor, image_b64, on_status, on_tool_log)
        if mode == "anthropic":
            return self._run_anthropic(history, user_text, executor, on_status, on_tool_log)
        return self._run_gemini(history, user_text, executor, on_status, on_tool_log)

    def _filtered_tools_openai(self) -> List[Dict[str, Any]]:
        return [
            {"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["parameters"]}}
            for t in TOOL_SCHEMAS
            if is_tool_enabled(t["name"], self.config.execution_mode, self.config.disabled_plugins)
        ]

    def _run_openai(
        self,
        history: List[Dict[str, str]],
        user_text: str,
        executor: ToolExecutor,
        image_b64: Optional[str],
        on_status: Optional[Callable[[str], None]],
        on_tool_log: Optional[Callable[[str, str], None]],
    ) -> Tuple[str, str]:
        base = self.config.normalized_base_url()
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.config.api_key.strip():
            headers["Authorization"] = f"Bearer {self.config.api_key.strip()}"

        rules_block = f"\n\n[User Custom Rules]\n{self.config.agent_rules.strip()}" if self.config.agent_rules.strip() else ""
        sys_prompt = f"{self.config.system_prompt}\nWorkspace: {self.config.workspace_dir or '.'}{rules_block}"
        messages: List[Dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
        for turn in history[-self.config.max_history_turns :]:
            messages.append({"role": turn["role"], "content": turn["content"]})

        if image_b64:
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_text},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
                    ],
                }
            )
        else:
            messages.append({"role": "user", "content": user_text})

        tools = self._filtered_tools_openai()
        is_reasoner = "reasoner" in self.config.model.lower()
        is_deepseek = self.config.provider == "deepseek" or "deepseek.com" in url
        reasoning_acc: List[str] = []

        for _ in range(max(1, int(self.config.max_tool_steps))):
            if on_status:
                on_status("Thinking")
            payload: Dict[str, Any] = {
                "model": self.config.model,
                "messages": messages,
                "max_tokens": int(self.config.max_tokens),
                "stream": False,
            }
            if not is_reasoner:
                payload["temperature"] = float(self.config.temperature)
            if tools and (not is_reasoner or is_deepseek):
                payload["tools"] = tools
                payload["tool_choice"] = "auto"

            t0 = time.perf_counter()
            resp = self._http.post(url, headers=headers, json=payload, timeout=120)
            if not resp.ok and resp.status_code in (400, 404, 422) and "tools" in payload:
                payload.pop("tools", None)
                payload.pop("tool_choice", None)
                resp = self._http.post(url, headers=headers, json=payload, timeout=120)
            if not resp.ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {_extract_error(resp)}")

            dt = max(0.01, time.perf_counter() - t0)
            data = resp.json()
            usage = data.get("usage") or {}
            cached = int(usage.get("prompt_cache_hit_tokens") or (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
            self.telemetry.record(int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0), cached, dt)
            if self.on_telemetry:
                self.on_telemetry(self.telemetry.format_summary())

            msg = dict(data["choices"][0]["message"])
            if msg.get("reasoning_content"):
                reasoning_acc.append(str(msg["reasoning_content"]))
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                raw = str(msg.get("content") or "").strip()
                m_think = re.findall(r"(?is)<think>(.*?)</think>", raw)
                if m_think:
                    reasoning_acc.extend(m_think)
                clean = re.sub(r"(?is)<think>.*?</think>", "", raw).strip() or raw
                return clean, "\n".join(reasoning_acc).strip()

            messages.append(msg)
            for tc in tool_calls:
                fn = tc.get("function") or {}
                t_name = str(fn.get("name") or "")
                try:
                    t_args = json.loads(fn.get("arguments") or "{}")
                except Exception:
                    t_args = {}
                if on_status:
                    on_status(f"Running {t_name}")
                res = executor.execute(t_name, t_args)
                if on_tool_log:
                    on_tool_log(t_name, res[:180])
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.get("id") or uuid.uuid4().hex[:8],
                        "content": res[:3000],
                    }
                )
        return "Reached maximum tool steps.", "\n".join(reasoning_acc).strip()

    def _run_anthropic(
        self,
        history: List[Dict[str, str]],
        user_text: str,
        executor: ToolExecutor,
        on_status: Optional[Callable[[str], None]],
        on_tool_log: Optional[Callable[[str, str], None]],
    ) -> Tuple[str, str]:
        base = self.config.normalized_base_url()
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.config.api_key.strip(),
            "anthropic-version": "2023-06-01",
        }
        msgs = [{"role": t["role"], "content": t["content"]} for t in history[-self.config.max_history_turns :]]
        msgs.append({"role": "user", "content": user_text})
        tools = [
            {"name": t["name"], "description": t["description"], "input_schema": t["parameters"]}
            for t in TOOL_SCHEMAS
            if is_tool_enabled(t["name"], self.config.execution_mode, self.config.disabled_plugins)
        ]
        for _ in range(max(1, int(self.config.max_tool_steps))):
            if on_status:
                on_status("Thinking")
            t0 = time.perf_counter()
            resp = self._http.post(
                f"{base}/messages",
                headers=headers,
                json={"model": self.config.model, "max_tokens": int(self.config.max_tokens), "system": self.config.system_prompt, "messages": msgs, "tools": tools},
                timeout=120,
            )
            if not resp.ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {_extract_error(resp)}")
            dt = max(0.01, time.perf_counter() - t0)
            data = resp.json()
            u = data.get("usage") or {}
            self.telemetry.record(int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0), 0, dt)
            if self.on_telemetry:
                self.on_telemetry(self.telemetry.format_summary())
            blocks = data.get("content") or []
            tool_uses = [b for b in blocks if b.get("type") == "tool_use"]
            if not tool_uses:
                text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
                return text, ""
            msgs.append({"role": "assistant", "content": blocks})
            results = []
            for tu in tool_uses:
                res = executor.execute(str(tu["name"]), tu.get("input") or {})
                if on_tool_log:
                    on_tool_log(str(tu["name"]), res[:180])
                results.append({"type": "tool_result", "tool_use_id": tu["id"], "content": res[:3000]})
            msgs.append({"role": "user", "content": results})
        return "Reached maximum tool steps.", ""

    def _run_gemini(
        self,
        history: List[Dict[str, str]],
        user_text: str,
        executor: ToolExecutor,
        on_status: Optional[Callable[[str], None]],
        on_tool_log: Optional[Callable[[str, str], None]],
    ) -> Tuple[str, str]:
        base = self.config.normalized_base_url()
        url = f"{base}/models/{self.config.model}:generateContent?key={self.config.api_key.strip()}"
        contents = [
            {"role": "model" if t["role"] == "assistant" else "user", "parts": [{"text": t["content"]}]}
            for t in history[-self.config.max_history_turns :]
        ]
        contents.append({"role": "user", "parts": [{"text": user_text}]})
        if on_status:
            on_status("Thinking")
        t0 = time.perf_counter()
        resp = self._http.post(
            url,
            json={"contents": contents, "systemInstruction": {"parts": [{"text": self.config.system_prompt}]}},
            timeout=120,
        )
        if not resp.ok:
            raise RuntimeError(f"HTTP {resp.status_code}: {_extract_error(resp)}")
        dt = max(0.01, time.perf_counter() - t0)
        data = resp.json()
        self.telemetry.record(0, 0, 0, dt)
        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        return "\n".join(p.get("text", "") for p in parts).strip(), ""
