"""NONGRAVITY Settings Dialog — rounded-curved, fully animated, with Rules & MCP."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .animations import (
    AnimatedButton,
    AnimatedCard,
    AnimatedSegmentedToggle,
    AnimatedToggleSwitch,
    FadingStackedWidget,
    animate_window_fade_in,
)
from .client import AntigravityClient
from .config import PROVIDER_PRESETS, AppConfig, save_config
from .theme import COLORS, tr

# Backwards-compatible alias for main_window imports
ToggleSwitch = AnimatedToggleSwitch


class _AsyncSignal(QObject):
    finished = Signal(bool, object)


class SurfaceCard(AnimatedCard):
    """Animated rounded card for Knowledge Work vs Software Engineering."""

    def __init__(self, icon_text: str, title: str, desc: str, selected: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(radius=16, selectable=True, parent=parent)
        self.setMinimumHeight(118)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(6)
        ico = QLabel(icon_text)
        ico.setStyleSheet("font-size: 18px; color: #e2e8f0; background: transparent;")
        lbl = QLabel(title)
        lbl.setStyleSheet("font-size: 14.5px; font-weight: 700; color: #f1f5f9; background: transparent;")
        sub = QLabel(desc)
        sub.setWordWrap(True)
        sub.setStyleSheet("font-size: 12px; color: #8b919e; background: transparent;")
        lay.addWidget(ico)
        lay.addWidget(lbl)
        lay.addWidget(sub)
        lay.addStretch()
        self.set_selected(selected)


class AntigravitySettingsDialog(QDialog):
    """Rounded, 60fps-animated NONGRAVITY Settings modal matching Picture 2."""

    settings_applied = Signal()

    def __init__(
        self,
        config: AppConfig,
        telemetry_summary_fn: Optional[Callable[[], str]] = None,
        initial_page: str = "general",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self._telemetry_fn = telemetry_summary_fn
        self._lang = config.ui_language or "zh-TW"
        self._nav_buttons: Dict[str, AnimatedButton] = {}
        self._page_indices: Dict[str, int] = {}
        self._async_helpers: List[_AsyncSignal] = []

        self.setWindowTitle(f"NONGRAVITY — {tr(self._lang, 'settings')}")
        self.setModal(True)
        self.resize(1060, 710)
        self.setMinimumSize(880, 580)
        self.setStyleSheet(f"QDialog {{ background-color: {COLORS['bg_main']}; border: 1px solid #2b2e37; }}")
        self._build_ui()
        self.select_page(initial_page)
        if config.animations_enabled:
            animate_window_fade_in(self, duration=230)

    def _t(self, key: str, **kwargs) -> str:
        return tr(self._lang, key, **kwargs)

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        rail = QFrame()
        rail.setFixedWidth(244)
        rail.setStyleSheet(f"QFrame {{ background-color: {COLORS['bg_sidebar']}; border-right: 1px solid #24262e; }}")
        rail_lay = QVBoxLayout(rail)
        rail_lay.setContentsMargins(12, 14, 12, 12)
        rail_lay.setSpacing(4)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(f"🔍  {self._t('search_settings')}")
        self.search_edit.setFixedHeight(36)
        self.search_edit.setStyleSheet(
            "QLineEdit { background-color: #202227; border: 1px solid #2f323c; border-radius: 18px; "
            "padding: 0 14px; color: #eceef2; font-size: 12.5px; }"
            "QLineEdit:focus { border: 1.5px solid #3b82f6; background-color: #23252c; }"
        )
        self.search_edit.textChanged.connect(self._filter_nav)
        rail_lay.addWidget(self.search_edit)
        rail_lay.addSpacing(8)

        nav_scroll = QScrollArea()
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setFrameShape(QFrame.Shape.NoFrame)
        nav_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        nav_inner = QWidget()
        nav_inner.setStyleSheet("background: transparent;")
        self._nav_lay = QVBoxLayout(nav_inner)
        self._nav_lay.setContentsMargins(0, 0, 0, 0)
        self._nav_lay.setSpacing(3)

        def add_group(title: str) -> None:
            lbl = QLabel(title)
            lbl.setStyleSheet("color: #7c828e; font-size: 11.5px; font-weight: 600; padding: 10px 10px 4px 10px; background: transparent;")
            self._nav_lay.addWidget(lbl)

        def add_nav(key: str, icon: str, label: str) -> None:
            btn = AnimatedButton(
                f"{icon}   {label}",
                radius=11,
                bg="#00000000",
                bg_hover="#23252c",
                bg_press="#2f323c",
                fg="#b4b9c4",
                fg_hover="#ffffff",
                align_left=True,
                padding_x=12,
            )
            btn.setFixedHeight(35)
            btn.setProperty("nav_label", label.lower())
            btn.clicked.connect(lambda _=False, k=key: self.select_page(k))
            self._nav_buttons[key] = btn
            self._nav_lay.addWidget(btn)

        add_group(self._t("preferences"))
        add_nav("general", "⚙", self._t("general"))
        add_nav("appearance", "🎨", self._t("appearance"))
        add_nav("voice", "🎤", self._t("voice"))
        add_nav("shortcuts", "⌨", self._t("shortcuts"))
        add_nav("notifications", "🔔", self._t("notifications"))

        add_group(self._t("agent"))
        add_nav("models", "✦", self._t("models"))
        add_nav("rules", "📜", self._t("rules"))
        add_nav("usage", "📊", self._t("usage"))
        add_nav("permissions", "🛡", self._t("permissions"))
        add_nav("browser", "🌐", self._t("browser"))

        add_group(self._t("system"))
        add_nav("exec_env", ">_", self._t("exec_env"))

        add_group(self._t("projects"))
        proj_name = (
            self.config.workspace_dir.rstrip("/\\").split("/")[-1].split("\\")[-1]
            if self.config.workspace_dir
            else "NONGRAVITY"
        )
        add_nav("project_ws", "📁", proj_name[:20])
        add_group(self._t("unassigned_projects"))

        self._nav_lay.addStretch()
        nav_scroll.setWidget(nav_inner)
        rail_lay.addWidget(nav_scroll, 1)

        user_card = AnimatedCard(radius=14, selectable=False)
        uc_lay = QHBoxLayout(user_card)
        uc_lay.setContentsMargins(10, 9, 10, 9)
        uc_lay.setSpacing(10)

        display_name = self.config.user_name.strip() or "One Friend"
        display_email = self.config.user_email.strip() or "DeepSeek + Ollama"
        avatar = QLabel(display_name[0].upper())
        avatar.setFixedSize(34, 34)
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setStyleSheet(
            f"background-color: {COLORS['purple_avatar']}; color: white; border-radius: 17px; font-weight: 700; font-size: 14px;"
        )
        info_col = QVBoxLayout()
        info_col.setSpacing(1)
        nm = QLabel(display_name)
        nm.setStyleSheet("font-size: 12.5px; font-weight: 600; color: #eceef2; background: transparent;")
        em = QLabel(display_email)
        em.setStyleSheet("font-size: 11px; color: #8b919e; background: transparent;")
        info_col.addWidget(nm)
        info_col.addWidget(em)
        uc_lay.addWidget(avatar)
        uc_lay.addLayout(info_col, 1)
        rail_lay.addWidget(user_card)

        right = QWidget()
        right.setStyleSheet(f"background-color: {COLORS['bg_main']};")
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)

        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(20, 14, 18, 0)
        top_bar.addStretch()
        close_btn = AnimatedButton("✕", radius=15, bg="#00000000", bg_hover="#282b34", fg="#9ca3af", fg_hover="#ffffff")
        close_btn.setFixedSize(32, 32)
        close_btn.clicked.connect(self.accept)
        top_bar.addWidget(close_btn)
        right_lay.addLayout(top_bar)

        self.stack = FadingStackedWidget()
        right_lay.addWidget(self.stack, 1)

        self._register_page("general", self._build_general_page())
        self._register_page("appearance", self._build_appearance_page())
        self._register_page("voice", self._build_voice_page())
        self._register_page("shortcuts", self._build_shortcuts_page())
        self._register_page("notifications", self._build_notifications_page())
        self._register_page("models", self._build_models_page())
        self._register_page("rules", self._build_rules_page())
        self._register_page("usage", self._build_usage_page())
        self._register_page("permissions", self._build_permissions_page())
        self._register_page("browser", self._build_browser_page())
        self._register_page("exec_env", self._build_exec_env_page())
        self._register_page("project_ws", self._build_exec_env_page())

        root.addWidget(rail)
        root.addWidget(right, 1)

    def _register_page(self, key: str, widget: QWidget) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.setWidget(widget)
        self._page_indices[key] = self.stack.addWidget(scroll)

    def select_page(self, key: str) -> None:
        self.stack.setCurrentIndex(self._page_indices.get(key, 0))
        for k, btn in self._nav_buttons.items():
            is_cur = k == key
            btn.set_active(is_cur)
            if is_cur:
                btn.set_colors(bg="#272a33", bg_hover="#2d303a", fg="#ffffff", border="#363946")
            else:
                btn.set_colors(bg="#00000000", bg_hover="#23252c", fg="#b4b9c4", border="#00000000")

    def _filter_nav(self, text: str) -> None:
        q = text.strip().lower()
        for btn in self._nav_buttons.values():
            lbl = btn.property("nav_label") or ""
            btn.setVisible(not q or q in lbl)

    def _page_shell(self, title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        w.setStyleSheet(f"background-color: {COLORS['bg_main']};")
        outer = QHBoxLayout(w)
        outer.setContentsMargins(48, 8, 48, 36)
        col = QVBoxLayout()
        col.setSpacing(14)
        col.setAlignment(Qt.AlignmentFlag.AlignTop)
        h1 = QLabel(title)
        h1.setStyleSheet("font-size: 21px; font-weight: 700; color: #f1f5f9;")
        sub = QLabel(subtitle)
        sub.setWordWrap(True)
        sub.setStyleSheet("font-size: 13px; color: #8b919e; margin-bottom: 6px;")
        col.addWidget(h1)
        col.addWidget(sub)
        outer.addLayout(col, 1)
        return w, col

    def _section_label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("font-size: 13.5px; font-weight: 600; color: #d1d5db; margin-top: 8px;")
        return lbl

    def _group_card(self, rows: List[QWidget]) -> QFrame:
        card = QFrame()
        card.setStyleSheet("QFrame { background-color: #18191d; border: 1px solid #282b33; border-radius: 16px; }")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for i, row in enumerate(rows):
            lay.addWidget(row)
            if i < len(rows) - 1:
                div = QFrame()
                div.setFixedHeight(1)
                div.setStyleSheet("background-color: #23262e; border: none; margin: 0 14px;")
                lay.addWidget(div)
        return card

    def _setting_row(self, title: str, desc: str, control: QWidget) -> QWidget:
        row = QWidget()
        row.setStyleSheet("background: transparent;")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(2)
        t = QLabel(title)
        t.setStyleSheet("font-size: 13.5px; font-weight: 600; color: #eceef2; background: transparent;")
        left.addWidget(t)
        if desc:
            d = QLabel(desc)
            d.setWordWrap(True)
            d.setStyleSheet("font-size: 12px; color: #8b919e; background: transparent;")
            left.addWidget(d)
        lay.addLayout(left, 1)
        lay.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def _save_now(self) -> None:
        self.config.save_provider_profile()
        save_config(self.config)
        self.settings_applied.emit()

    def _build_general_page(self) -> QWidget:
        w, col = self._page_shell(self._t("general"), self._t("general_sub"))
        col.addWidget(self._section_label(self._t("surface_layout")))
        cards_row = QHBoxLayout()
        cards_row.setSpacing(14)

        is_eng = self.config.surface_layout != "knowledge"
        card_know = SurfaceCard("💼", self._t("knowledge_work"), self._t("knowledge_work_desc"), selected=not is_eng)
        card_eng = SurfaceCard("🛠", self._t("software_eng"), self._t("software_eng_desc"), selected=is_eng)

        def pick_layout(mode: str) -> None:
            self.config.surface_layout = mode
            card_know.set_selected(mode == "knowledge")
            card_eng.set_selected(mode == "engineering")
            self._save_now()

        card_know.clicked.connect(lambda: pick_layout("knowledge"))
        card_eng.clicked.connect(lambda: pick_layout("engineering"))
        cards_row.addWidget(card_know, 1)
        cards_row.addWidget(card_eng, 1)
        col.addLayout(cards_row)

        col.addWidget(self._section_label(self._t("input_box")))
        q_toggle = AnimatedSegmentedToggle(self._t("queue_opt"), self._t("send_now_opt"), active_idx=0 if self.config.queue_messages else 1)
        q_toggle.setMinimumWidth(210)
        q_toggle.changed.connect(lambda idx: (setattr(self.config, "queue_messages", idx == 0), self._save_now()))

        s_toggle = AnimatedSegmentedToggle(self._t("enter_key"), self._t("ctrl_enter_key"), active_idx=1 if self.config.send_with_ctrl_enter else 0)
        s_toggle.setMinimumWidth(210)
        s_toggle.changed.connect(lambda idx: (setattr(self.config, "send_with_ctrl_enter", idx == 1), self._save_now()))

        col.addWidget(
            self._group_card(
                [
                    self._setting_row(self._t("queue_messages"), self._t("queue_messages_desc"), q_toggle),
                    self._setting_row(self._t("send_message"), self._t("send_message_desc"), s_toggle),
                ]
            )
        )

        col.addWidget(self._section_label(self._t("application")))
        sw_sleep = AnimatedToggleSwitch(self.config.prevent_sleep)
        sw_sleep.toggled.connect(lambda v: (setattr(self.config, "prevent_sleep", v), self._save_now()))

        sw_tray = AnimatedToggleSwitch(self.config.keep_in_tray)
        sw_tray.toggled.connect(lambda v: (setattr(self.config, "keep_in_tray", v), self._save_now()))

        sw_upd = AnimatedToggleSwitch(self.config.auto_check_updates)
        sw_upd.toggled.connect(lambda v: (setattr(self.config, "auto_check_updates", v), self._save_now()))

        col.addWidget(
            self._group_card(
                [
                    self._setting_row(self._t("prevent_sleep"), self._t("prevent_sleep_desc"), sw_sleep),
                    self._setting_row(self._t("keep_in_tray"), self._t("keep_in_tray_desc"), sw_tray),
                    self._setting_row(self._t("auto_updates"), self._t("auto_updates_desc"), sw_upd),
                ]
            )
        )
        col.addStretch()
        return w

    def _build_models_page(self) -> QWidget:
        w, col = self._page_shell(self._t("models"), self._t("models_sub"))
        input_css = (
            "QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { "
            "background-color: #131418; border: 1px solid #2e323c; border-radius: 12px; "
            "padding: 7px 12px; color: #eceef2; font-size: 13px; min-height: 20px; }"
            "QLineEdit:focus, QComboBox:focus { border: 1.5px solid #3b82f6; }"
        )

        self.prov_combo = QComboBox()
        self.prov_combo.setStyleSheet(input_css)
        self.prov_combo.setMinimumWidth(295)
        for key, meta in PROVIDER_PRESETS.items():
            self.prov_combo.addItem(meta["label"], key)
        idx = self.prov_combo.findData(self.config.provider)
        if idx >= 0:
            self.prov_combo.setCurrentIndex(idx)

        self.api_key_edit = QLineEdit(self.config.api_key)
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("sk-... (not required for Ollama / LM Studio)")
        self.api_key_edit.setStyleSheet(input_css)
        self.api_key_edit.setMinimumWidth(295)

        self.base_url_edit = QLineEdit(self.config.base_url)
        self.base_url_edit.setStyleSheet(input_css)
        self.base_url_edit.setMinimumWidth(295)

        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setStyleSheet(input_css)
        self.model_combo.setMinimumWidth(220)
        self._populate_default_models(self.config.provider, self.config.model)

        fetch_btn = AnimatedButton(self._t("fetch_models"), radius=12, bg="#252831", bg_hover="#313542", border="#363a47", fg="#e5e7eb")
        fetch_btn.setFixedHeight(34)

        model_ctrl = QWidget()
        model_ctrl.setStyleSheet("background: transparent;")
        mc_lay = QHBoxLayout(model_ctrl)
        mc_lay.setContentsMargins(0, 0, 0, 0)
        mc_lay.setSpacing(8)
        mc_lay.addWidget(self.model_combo)
        mc_lay.addWidget(fetch_btn)

        self.temp_spin = QDoubleSpinBox()
        self.temp_spin.setRange(0.0, 2.0)
        self.temp_spin.setSingleStep(0.1)
        self.temp_spin.setValue(float(self.config.temperature))
        self.temp_spin.setStyleSheet(input_css)

        self.max_tok_spin = QSpinBox()
        self.max_tok_spin.setRange(128, 32768)
        self.max_tok_spin.setSingleStep(256)
        self.max_tok_spin.setValue(int(self.config.max_tokens))
        self.max_tok_spin.setStyleSheet(input_css)

        def on_provider_changed() -> None:
            new_prov = str(self.prov_combo.currentData())
            self.config.api_key = self.api_key_edit.text().strip()
            self.config.base_url = self.base_url_edit.text().strip()
            self.config.model = self.model_combo.currentText().strip()
            self.config.switch_provider_profile(new_prov)
            self.api_key_edit.setText(self.config.api_key)
            self.base_url_edit.setText(self.config.base_url)
            self._populate_default_models(new_prov, self.config.model)

        self.prov_combo.currentIndexChanged.connect(on_provider_changed)

        col.addWidget(
            self._group_card(
                [
                    self._setting_row(self._t("provider"), "DeepSeek / Ollama / Gemini / OpenAI / Anthropic / OpenRouter / Custom", self.prov_combo),
                    self._setting_row(self._t("api_key"), "Saved per provider in ~/.antigravity_deepseek/config.json", self.api_key_edit),
                    self._setting_row(self._t("base_url"), "e.g. https://api.deepseek.com/v1 or http://localhost:11434/v1", self.base_url_edit),
                    self._setting_row(self._t("model_name"), "Select or fetch live models from the API endpoint", model_ctrl),
                    self._setting_row("Temperature", "Sampling temperature (0.0 = deterministic, 0.3 = coding)", self.temp_spin),
                    self._setting_row("Max Tokens", "Maximum output tokens per response", self.max_tok_spin),
                ]
            )
        )

        self.model_status_lbl = QLabel("")
        self.model_status_lbl.setWordWrap(True)
        self.model_status_lbl.setStyleSheet("font-size: 12.5px; color: #9ca3af;")

        act_row = QHBoxLayout()
        test_btn = AnimatedButton(self._t("test_conn"), radius=12, bg="#252831", bg_hover="#313542", border="#363a47", fg="#eceef2", padding_x=18)
        test_btn.setFixedHeight(36)
        save_btn = AnimatedButton(self._t("save_apply"), radius=12, bg="#2563eb", bg_hover="#3b82f6", bg_press="#1d4ed8", fg="#ffffff", padding_x=20, ripple_color="#ffffff")
        save_btn.setFixedHeight(36)
        act_row.addWidget(test_btn)
        act_row.addWidget(save_btn)
        act_row.addStretch()

        def apply_fields() -> None:
            self.config.provider = str(self.prov_combo.currentData())
            self.config.api_key = self.api_key_edit.text().strip()
            self.config.base_url = self.base_url_edit.text().strip()
            self.config.model = self.model_combo.currentText().strip() or "deepseek-chat"
            self.config.temperature = float(self.temp_spin.value())
            self.config.max_tokens = int(self.max_tok_spin.value())
            self._save_now()

        def do_fetch() -> None:
            apply_fields()
            self.model_status_lbl.setText("Fetching models...")
            sig = _AsyncSignal(self)
            self._async_helpers.append(sig)

            def on_done(ok: bool, res: object) -> None:
                if ok and isinstance(res, list) and res:
                    cur = self.model_combo.currentText()
                    self.model_combo.clear()
                    self.model_combo.addItems(res)
                    if cur in res:
                        self.model_combo.setCurrentText(cur)
                    self.model_status_lbl.setStyleSheet("font-size: 12.5px; color: #4ade80;")
                    self.model_status_lbl.setText(f"Loaded {len(res)} models from {self.config.provider}.")
                else:
                    self.model_status_lbl.setStyleSheet("font-size: 12.5px; color: #f87171;")
                    self.model_status_lbl.setText(f"Fetch failed: {res}")

            sig.finished.connect(on_done)
            threading.Thread(target=lambda: self._run_async(sig, lambda: AntigravityClient(self.config).list_available_models()), daemon=True).start()

        def do_test() -> None:
            apply_fields()
            self.model_status_lbl.setStyleSheet("font-size: 12.5px; color: #9ca3af;")
            self.model_status_lbl.setText("Testing connection...")
            sig = _AsyncSignal(self)
            self._async_helpers.append(sig)

            def on_done(ok: bool, res: object) -> None:
                self.model_status_lbl.setStyleSheet("font-size: 12.5px; color: #4ade80;" if ok else "font-size: 12.5px; color: #f87171;")
                self.model_status_lbl.setText(str(res))

            sig.finished.connect(on_done)
            threading.Thread(target=lambda: self._run_async(sig, lambda: AntigravityClient(self.config).test_connection()), daemon=True).start()

        def do_save() -> None:
            apply_fields()
            self.model_status_lbl.setStyleSheet("font-size: 12.5px; color: #4ade80;")
            self.model_status_lbl.setText(f"Saved: {self.config.provider} / {self.config.model}")

        fetch_btn.clicked.connect(do_fetch)
        test_btn.clicked.connect(do_test)
        save_btn.clicked.connect(do_save)

        col.addLayout(act_row)
        col.addWidget(self.model_status_lbl)
        col.addStretch()
        return w

    def _build_rules_page(self) -> QWidget:
        w, col = self._page_shell(self._t("rules"), self._t("rules_sub"))
        col.addWidget(self._section_label("Personalized Agent Rules"))
        rules_edit = QPlainTextEdit(self.config.agent_rules)
        rules_edit.setPlaceholderText("e.g. Always write type hints, prefer concise diffs, reply in Traditional Chinese...")
        rules_edit.setMinimumHeight(140)
        rules_edit.setStyleSheet(
            "QPlainTextEdit { background-color: #18191d; border: 1px solid #2b2e37; border-radius: 14px; "
            "padding: 12px; color: #eceef2; font-size: 13px; }"
            "QPlainTextEdit:focus { border: 1.5px solid #3b82f6; }"
        )
        col.addWidget(rules_edit)

        save_rules_btn = AnimatedButton(self._t("save_apply"), radius=12, bg="#2563eb", bg_hover="#3b82f6", fg="#ffffff", padding_x=18, ripple_color="#ffffff")
        save_rules_btn.setFixedHeight(34)
        save_rules_btn.clicked.connect(lambda: (setattr(self.config, "agent_rules", rules_edit.toPlainText()), self._save_now()))
        col.addWidget(save_rules_btn, 0, Qt.AlignmentFlag.AlignLeft)

        col.addWidget(self._section_label("Custom MCP Servers (JSON)"))
        mcp_edit = QPlainTextEdit(json.dumps(self.config.mcp_servers or [], indent=2))
        mcp_edit.setMinimumHeight(120)
        mcp_edit.setStyleSheet(
            "QPlainTextEdit { background-color: #18191d; border: 1px solid #2b2e37; border-radius: 14px; "
            "padding: 12px; color: #93c5fd; font-family: Consolas, monospace; font-size: 12px; }"
        )
        col.addWidget(mcp_edit)

        mcp_status = QLabel("")
        mcp_status.setStyleSheet("font-size: 12px; color: #8b919e;")

        def save_mcp() -> None:
            try:
                parsed = json.loads(mcp_edit.toPlainText().strip() or "[]")
                if not isinstance(parsed, list):
                    raise ValueError("Must be a JSON array")
                self.config.mcp_servers = parsed
                self._save_now()
                mcp_status.setStyleSheet("font-size: 12px; color: #4ade80;")
                mcp_status.setText(f"Saved {len(parsed)} MCP server entries.")
            except Exception as exc:
                mcp_status.setStyleSheet("font-size: 12px; color: #f87171;")
                mcp_status.setText(f"Invalid JSON: {exc}")

        save_mcp_btn = AnimatedButton("Save MCP Config", radius=12, bg="#252831", bg_hover="#313542", border="#363a47", fg="#eceef2", padding_x=16)
        save_mcp_btn.setFixedHeight(34)
        save_mcp_btn.clicked.connect(save_mcp)
        row = QHBoxLayout()
        row.addWidget(save_mcp_btn)
        row.addWidget(mcp_status)
        row.addStretch()
        col.addLayout(row)
        col.addStretch()
        return w

    @staticmethod
    def _run_async(sig: _AsyncSignal, fn: Callable[[], object]) -> None:
        try:
            sig.finished.emit(True, fn())
        except Exception as exc:
            sig.finished.emit(False, str(exc))

    def _populate_default_models(self, provider: str, current_model: str) -> None:
        self.model_combo.clear()
        presets: Dict[str, List[str]] = {
            "deepseek": ["deepseek-chat", "deepseek-reasoner"],
            "ollama": ["qwen2.5-coder:7b", "deepseek-r1:8b", "qwen2.5vl:7b", "llama3.2"],
            "gemini": ["gemini-2.5-flash", "gemini-2.5-pro"],
            "openai": ["gpt-4o-mini", "gpt-4o", "o3-mini"],
            "anthropic": ["claude-sonnet-4-20250514", "claude-3-5-haiku-20241022"],
            "openrouter": ["deepseek/deepseek-chat", "deepseek/deepseek-r1", "anthropic/claude-sonnet-4"],
        }
        items = list(presets.get(provider, []))
        if current_model and current_model not in items:
            items.insert(0, current_model)
        self.model_combo.addItems(items)
        if current_model:
            self.model_combo.setCurrentText(current_model)

    def _build_appearance_page(self) -> QWidget:
        w, col = self._page_shell(self._t("appearance"), self._t("appearance_sub"))
        css = "QLineEdit, QComboBox { background-color: #131418; border: 1px solid #2e323c; border-radius: 12px; padding: 7px 12px; color: #eceef2; min-width: 220px; }"
        lang_cb = QComboBox()
        lang_cb.setStyleSheet(css)
        lang_cb.addItem("繁體中文 (Traditional Chinese)", "zh-TW")
        lang_cb.addItem("English", "en")
        idx = lang_cb.findData(self.config.ui_language)
        if idx >= 0:
            lang_cb.setCurrentIndex(idx)
        lang_cb.currentIndexChanged.connect(lambda: (setattr(self.config, "ui_language", str(lang_cb.currentData())), self._save_now()))

        sw_anim = AnimatedToggleSwitch(self.config.animations_enabled)
        sw_anim.toggled.connect(lambda v: (setattr(self.config, "animations_enabled", v), self._save_now()))

        name_ed = QLineEdit(self.config.user_name)
        name_ed.setStyleSheet(css)
        name_ed.editingFinished.connect(lambda: (setattr(self.config, "user_name", name_ed.text().strip()), self._save_now()))

        email_ed = QLineEdit(self.config.user_email)
        email_ed.setStyleSheet(css)
        email_ed.setPlaceholderText("user@example.com")
        email_ed.editingFinished.connect(lambda: (setattr(self.config, "user_email", email_ed.text().strip()), self._save_now()))

        col.addWidget(
            self._group_card(
                [
                    self._setting_row(self._t("language"), "Re-open Settings to refresh all labels", lang_cb),
                    self._setting_row("UI Animations", "Smooth 60fps hover, click ripple, toggle, and transition effects", sw_anim),
                    self._setting_row(self._t("user_name"), "Displayed in the Settings sidebar profile card", name_ed),
                    self._setting_row(self._t("user_email"), "Subtitle shown in the profile card", email_ed),
                ]
            )
        )
        col.addStretch()
        return w

    def _build_voice_page(self) -> QWidget:
        w, col = self._page_shell(self._t("voice"), self._t("voice_sub"))
        lbl = QLabel("Voice input can be triggered from the composer microphone button.")
        lbl.setStyleSheet("color: #8b919e; font-size: 13px;")
        col.addWidget(lbl)
        col.addStretch()
        return w

    def _build_shortcuts_page(self) -> QWidget:
        w, col = self._page_shell(self._t("shortcuts"), self._t("shortcuts_sub"))
        rows = [
            ("New Conversation", "Ctrl + N"),
            ("Open Settings", "Ctrl + ,"),
            ("Toggle Sidebar", "Ctrl + B"),
            ("Send Message", "Enter / Ctrl + Enter"),
        ]
        widgets = []
        for title, key in rows:
            badge = QLabel(key)
            badge.setStyleSheet("background-color: #242730; border: 1px solid #353946; border-radius: 9px; padding: 5px 12px; font-family: Consolas, monospace; font-size: 12px;")
            widgets.append(self._setting_row(title, "", badge))
        col.addWidget(self._group_card(widgets))
        col.addStretch()
        return w

    def _build_notifications_page(self) -> QWidget:
        w, col = self._page_shell(self._t("notifications"), self._t("notifications_sub"))
        sw_top = AnimatedToggleSwitch(self.config.always_on_top)
        sw_top.toggled.connect(lambda v: (setattr(self.config, "always_on_top", v), self._save_now()))
        col.addWidget(self._group_card([self._setting_row("Always On Top", "Keep NONGRAVITY window above other apps", sw_top)]))
        col.addStretch()
        return w

    def _build_usage_page(self) -> QWidget:
        w, col = self._page_shell(self._t("usage"), self._t("usage_sub"))
        summary = self._telemetry_fn() if self._telemetry_fn else "No requests recorded in this session yet."
        lbl = QLabel(summary)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("background-color: #18191d; border: 1px solid #282b33; border-radius: 16px; padding: 20px; font-family: Consolas, monospace; font-size: 13px; color: #93c5fd;")
        col.addWidget(lbl)
        col.addStretch()
        return w

    def _build_permissions_page(self) -> QWidget:
        w, col = self._page_shell(self._t("permissions"), self._t("permissions_sub"))
        css = "QComboBox { background-color: #131418; border: 1px solid #2e323c; border-radius: 12px; padding: 7px 12px; color: #eceef2; min-width: 200px; }"
        s_cb = QComboBox()
        s_cb.setStyleSheet(css)
        s_cb.addItems(["workspace_write", "full_access", "read_only"])
        s_cb.setCurrentText(self.config.sandbox_policy)
        s_cb.currentTextChanged.connect(lambda v: (setattr(self.config, "sandbox_policy", v), self._save_now()))

        sw_writes = AnimatedToggleSwitch(self.config.confirm_file_writes)
        sw_writes.toggled.connect(lambda v: (setattr(self.config, "confirm_file_writes", v), self._save_now()))

        col.addWidget(
            self._group_card(
                [
                    self._setting_row("Sandbox Policy", "Read Only, Workspace Write, or Full Access", s_cb),
                    self._setting_row("Confirm File Writes", "Prompt before modifying or creating files", sw_writes),
                ]
            )
        )
        col.addStretch()
        return w

    def _build_browser_page(self) -> QWidget:
        w, col = self._page_shell(self._t("browser"), self._t("browser_sub"))
        lbl = QLabel("Webpage fetching is enabled via the fetch_webpage agent tool.")
        lbl.setStyleSheet("color: #8b919e; font-size: 13px;")
        col.addWidget(lbl)
        col.addStretch()
        return w

    def _build_exec_env_page(self) -> QWidget:
        w, col = self._page_shell(self._t("exec_env"), self._t("exec_env_sub"))
        ws_edit = QLineEdit(self.config.workspace_dir)
        ws_edit.setStyleSheet("QLineEdit { background-color: #131418; border: 1px solid #2e323c; border-radius: 12px; padding: 7px 12px; color: #eceef2; min-width: 260px; }")
        browse_btn = AnimatedButton(self._t("browse"), radius=12, bg="#252831", bg_hover="#313542", border="#363a47", fg="#eceef2")
        browse_btn.setFixedHeight(34)

        def pick_dir() -> None:
            d = QFileDialog.getExistingDirectory(self, self._t("workspace_dir"), ws_edit.text() or "")
            if d:
                ws_edit.setText(d)
                self.config.workspace_dir = d
                self.config.add_recent_folder(d)
                self._save_now()

        browse_btn.clicked.connect(pick_dir)
        ws_ctrl = QWidget()
        ws_ctrl.setStyleSheet("background: transparent;")
        wl = QHBoxLayout(ws_ctrl)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(8)
        wl.addWidget(ws_edit)
        wl.addWidget(browse_btn)

        diag_btn = AnimatedButton(self._t("export_diag"), radius=12, bg="#252831", bg_hover="#313542", border="#363a47", fg="#93c5fd", padding_x=16)
        diag_btn.setFixedHeight(34)

        def export_diag() -> None:
            path, _ = QFileDialog.getSaveFileName(self, "Export Diagnostics", "nongravity_diagnostics.json", "JSON (*.json)")
            if path:
                safe_cfg = self.config.to_dict()
                safe_cfg["api_key"] = "***redacted***" if safe_cfg.get("api_key") else ""
                safe_cfg["api_profiles"] = {k: {**v, "api_key": "***" if v.get("api_key") else ""} for k, v in (safe_cfg.get("api_profiles") or {}).items()}
                report = {
                    "app": "NONGRAVITY",
                    "telemetry": self._telemetry_fn() if self._telemetry_fn else "",
                    "config": safe_cfg,
                }
                Path(path).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

        diag_btn.clicked.connect(export_diag)

        col.addWidget(
            self._group_card(
                [
                    self._setting_row(self._t("workspace_dir"), "Root directory for file, grep, and terminal tools", ws_ctrl),
                    self._setting_row(self._t("export_diag"), "Save a redacted JSON diagnostics snapshot", diag_btn),
                ]
            )
        )
        col.addStretch()
        return w
