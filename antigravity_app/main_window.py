"""NONGRAVITY Main Chat Window — pixel-accurate rounded Antigravity UI with 60fps animations."""

from __future__ import annotations

import base64
import html
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QIcon, QKeyEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .animations import (
    AnimatedButton,
    AnimatedCard,
    AnimatedDotRail,
    AnimatedToggleSwitch,
    BreathingThinkingOrb,
    animate_max_height,
    animate_max_width,
    animate_opacity,
    animate_window_fade_in,
)
from .client import AntigravityClient
from .config import AppConfig, load_config, save_config
from .settings_dialog import AntigravitySettingsDialog
from .storage import AutomationScheduler, ConversationStore
from .theme import COLORS, GLOBAL_QSS, make_antigravity_logo, make_sparkle_icon, tr
from .tools import PLUGIN_GROUPS, ToolExecutor


class _TurnSignals(QObject):
    status = Signal(str)
    tool_log = Signal(str, str)
    telemetry = Signal(str)
    finished = Signal(str, str, list)  # reply, reasoning, changed_files
    error = Signal(str)


def _markdown_to_html(text: str) -> str:
    lines = (text or "").splitlines()
    out: List[str] = []
    in_code = False
    code_lang = ""
    code_buf: List[str] = []
    in_ul = False

    def close_ul() -> None:
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False

    def inline_fmt(s: str) -> str:
        esc = html.escape(s)
        esc = re.sub(
            r"`([^`]+)`",
            r"<code style='background:#1f2430;color:#93c5fd;padding:2px 6px;border-radius:6px;font-family:Consolas,monospace;font-size:12.5px;'>\1</code>",
            esc,
        )
        esc = re.sub(r"\*\*([^*]+)\*\*", r"<b style='color:#f3f4f6;'>\1</b>", esc)
        esc = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", esc)
        return esc

    for line in lines:
        if line.strip().startswith("```"):
            close_ul()
            if not in_code:
                in_code = True
                code_lang = line.strip()[3:].strip()
                code_buf = []
            else:
                in_code = False
                lang_hdr = (
                    f"<div style='color:#8b919e;font-size:11px;padding:6px 12px;border-bottom:1px solid #2a2d36;'>{html.escape(code_lang)}</div>"
                    if code_lang
                    else ""
                )
                body = html.escape("\n".join(code_buf))
                out.append(
                    f"<div style='background:#18191d;border:1px solid #2a2d36;border-radius:12px;margin:8px 0;'>"
                    f"{lang_hdr}<pre style='margin:0;padding:12px 14px;color:#e5e7eb;font-family:Consolas,monospace;font-size:12.5px;white-space:pre-wrap;'>{body}</pre></div>"
                )
            continue

        if in_code:
            code_buf.append(line)
            continue

        stripped = line.strip()
        if stripped.startswith("### "):
            close_ul()
            out.append(f"<h3 style='color:#f3f4f6;font-size:15px;font-weight:700;margin:12px 0 4px 0;'>{inline_fmt(stripped[4:])}</h3>")
        elif stripped.startswith("## "):
            close_ul()
            out.append(f"<h2 style='color:#f3f4f6;font-size:16.5px;font-weight:700;margin:14px 0 6px 0;'>{inline_fmt(stripped[3:])}</h2>")
        elif stripped.startswith("# "):
            close_ul()
            out.append(f"<h1 style='color:#f3f4f6;font-size:18px;font-weight:700;margin:14px 0 6px 0;'>{inline_fmt(stripped[2:])}</h1>")
        elif stripped.startswith("- ") or stripped.startswith("* "):
            if not in_ul:
                out.append("<ul style='margin:4px 0 6px 18px;padding:0;'>")
                in_ul = True
            out.append(f"<li style='margin:4px 0;line-height:1.58;'>{inline_fmt(stripped[2:])}</li>")
        elif not stripped:
            close_ul()
            out.append("<div style='height:6px;'></div>")
        else:
            close_ul()
            out.append(f"<p style='margin:3px 0;line-height:1.62;'>{inline_fmt(line)}</p>")

    close_ul()
    return "".join(out)


def _rel_time(ts: float) -> str:
    diff = max(0, int(time.time() - ts))
    if diff < 60:
        return "now"
    if diff < 3600:
        return f"{diff // 60}m"
    if diff < 86400:
        return f"{diff // 3600}h"
    return f"{diff // 86400}d"


class ChangedFilesCard(AnimatedCard):
    """Smoothly collapsible rounded 'Changed N files +X -Y' card matching screenshot 171447.png."""

    review_requested = Signal(list)

    def __init__(self, files: List[Dict[str, Any]], lang: str = "zh-TW", parent: Optional[QWidget] = None) -> None:
        super().__init__(radius=14, selectable=False, parent=parent)
        self._files = files
        self._expanded = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        hdr = QWidget()
        hdr.setStyleSheet("background: transparent;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(14, 8, 10, 8)
        hl.setSpacing(8)

        tot_add = sum(int(f.get("added", 0)) for f in files)
        tot_del = sum(int(f.get("removed", 0)) for f in files)

        self.toggle_btn = AnimatedButton(
            f"{tr(lang, 'changed_files', n=len(files))}  +{tot_add} -{tot_del}  ›",
            radius=9,
            bg="#00000000",
            bg_hover="#252831",
            fg="#d1d5db",
            fg_hover="#ffffff",
            align_left=True,
            padding_x=8,
        )
        self.toggle_btn.setFixedHeight(28)
        self.toggle_btn.clicked.connect(self._toggle)

        rev_btn = AnimatedButton(
            f"📄 {tr(lang, 'review')}",
            radius=9,
            bg="#242730",
            bg_hover="#313542",
            border="#353946",
            fg="#e5e7eb",
            fg_hover="#ffffff",
            padding_x=10,
        )
        rev_btn.setFixedHeight(28)
        rev_btn.clicked.connect(lambda: self.review_requested.emit(self._files))

        hl.addWidget(self.toggle_btn, 1)
        hl.addWidget(rev_btn)
        lay.addWidget(hdr)

        self.body = QWidget()
        self.body.setStyleSheet("background: transparent;")
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(0, 0, 0, 8)
        bl.setSpacing(0)
        for f in files:
            row = QWidget()
            row.setStyleSheet("QWidget:hover { background-color: #20232b; border-radius: 8px; }")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(14, 5, 14, 5)
            rl.setSpacing(8)
            p = Path(str(f.get("path", "")))
            ico = QLabel("🐍" if p.suffix == ".py" else "📄")
            ico.setStyleSheet("background: transparent; font-size: 12px;")
            name_lbl = QLabel(p.name or str(p))
            name_lbl.setStyleSheet("color: #eceef2; font-size: 12.5px; font-weight: 500; background: transparent;")
            dir_lbl = QLabel(str(p.parent) if str(p.parent) != "." else "")
            dir_lbl.setStyleSheet("color: #6e7480; font-size: 12px; background: transparent;")
            diff_lbl = QLabel(
                f"<span style='color:#4ade80;'>+{f.get('added', 0)}</span> "
                f"<span style='color:#f87171;'>-{f.get('removed', 0)}</span>"
            )
            diff_lbl.setStyleSheet("font-family: Consolas, monospace; font-size: 12px; background: transparent;")
            rl.addWidget(ico)
            rl.addWidget(name_lbl)
            rl.addWidget(dir_lbl, 1)
            rl.addWidget(diff_lbl)
            bl.addWidget(row)
        self.body.setMaximumHeight(0)
        self.body.setVisible(False)
        lay.addWidget(self.body)

    def _toggle(self) -> None:
        self._expanded = not self._expanded
        target_h = max(36, len(self._files) * 32 + 12)
        if self._expanded:
            self.body.setVisible(True)
            animate_max_height(self.body, 0, target_h, duration=230)
            self.toggle_btn.setText(self.toggle_btn.text().replace("›", "⌄"))
        else:
            animate_max_height(self.body, self.body.height(), 0, duration=200, on_finished=lambda: self.body.setVisible(False))
            self.toggle_btn.setText(self.toggle_btn.text().replace("⌄", "›"))


class ComposerInput(QPlainTextEdit):
    """Auto-expanding composer box with focus callback for animated card glow."""

    send_requested = Signal()
    focus_changed = Signal(bool)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.ctrl_enter_to_send = False
        self.setMinimumHeight(44)
        self.setMaximumHeight(168)
        self.setStyleSheet(
            "QPlainTextEdit { background: transparent; border: none; color: #f1f5f9; font-size: 13.5px; padding: 6px 6px; }"
        )
        self.textChanged.connect(self._adjust_height)

    def _adjust_height(self) -> None:
        doc_h = int(self.document().size().height()) + 14
        self.setFixedHeight(max(44, min(168, doc_h)))

    def focusInEvent(self, event) -> None:  # type: ignore[override]
        self.focus_changed.emit(True)
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:  # type: ignore[override]
        self.focus_changed.emit(False)
        super().focusOutEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            has_ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            has_shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            if self.ctrl_enter_to_send:
                if has_ctrl:
                    self.send_requested.emit()
                    return
            elif not has_shift:
                self.send_requested.emit()
                return
        super().keyPressEvent(event)


class AntigravityMainWindow(QMainWindow):
    """NONGRAVITY — rounded, 60fps-animated desktop client powered by DeepSeek, Ollama & all APIs."""

    def __init__(self, icon_path: Optional[Path] = None) -> None:
        super().__init__()
        self.config: AppConfig = load_config()
        self.client = AntigravityClient(self.config)
        self.store = ConversationStore()
        self.scheduler = AutomationScheduler()
        self.executor = ToolExecutor(
            get_workspace=lambda: self.config.workspace_dir,
            get_sandbox=lambda: self.config.sandbox_policy,
        )

        self._history: List[Dict[str, str]] = []
        self._message_widgets: List[QWidget] = []
        self._active_session_id: str = self.config.active_session_id or ""
        self._nav_stack: List[str] = []
        self._nav_idx: int = -1
        self._pending_image_b64: Optional[str] = None
        self._is_running = False
        self._queued_prompts: List[str] = []
        self._drag_pos: Optional[QPoint] = None
        self._thinking_orb: Optional[BreathingThinkingOrb] = None
        self._sidebar_open = True
        self._inspector_open = False

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setWindowTitle("NONGRAVITY")
        self.setWindowIcon(QIcon(str(icon_path)) if icon_path and icon_path.exists() else make_antigravity_logo(32))
        self.resize(1360, 860)
        self.setMinimumSize(980, 620)
        QApplication.instance().setStyleSheet(GLOBAL_QSS)  # type: ignore[union-attr]

        self._build_ui()
        self._refresh_sessions_list()
        self._load_initial_session()
        self._apply_config_to_ui()

        if self.config.animations_enabled:
            animate_window_fade_in(self, duration=300)

    def _t(self, key: str, **kwargs) -> str:
        return tr(self.config.ui_language or "zh-TW", key, **kwargs)

    def _anim_on(self) -> bool:
        return bool(self.config.animations_enabled)

    def _build_ui(self) -> None:
        central = QWidget()
        central.setStyleSheet(f"background-color: {COLORS['bg_main']};")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- Left Sidebar (Smoothly animated width) ----
        self.sidebar = QFrame()
        self.sidebar.setMinimumWidth(0)
        self.sidebar.setMaximumWidth(248)
        self.sidebar.setFixedWidth(248)
        self.sidebar.setStyleSheet(f"QFrame {{ background-color: {COLORS['bg_sidebar']}; border-right: 1px solid #22242b; }}")
        sb_lay = QVBoxLayout(self.sidebar)
        sb_lay.setContentsMargins(10, 10, 10, 10)
        sb_lay.setSpacing(4)

        sb_top = QHBoxLayout()
        sb_top.setSpacing(3)
        self.logo_btn = AnimatedButton(" ⌄", radius=9, bg="#00000000", bg_hover="#242730", fg="#c4c8d1", fg_hover="#ffffff", padding_x=6)
        self.logo_btn.setIcon(make_antigravity_logo(20))
        self.logo_btn.setFixedHeight(30)
        self.logo_btn.clicked.connect(self._show_logo_menu)

        def icon_btn(symbol: str, tip: str = "", cb=None) -> AnimatedButton:
            b = AnimatedButton(symbol, radius=9, bg="#00000000", bg_hover="#242730", bg_press="#303440", fg="#9ca3af", fg_hover="#ffffff", padding_x=0)
            b.setFixedSize(28, 28)
            if tip:
                b.setToolTip(tip)
            if cb:
                b.clicked.connect(cb)
            return b

        self.sb_toggle_btn = icon_btn("◧", "Toggle Sidebar", self.toggle_sidebar)
        self.back_btn = icon_btn("←", "Back", lambda: self._nav_history(-1))
        self.fwd_btn = icon_btn("→", "Forward", lambda: self._nav_history(1))
        self.search_toggle_btn = icon_btn("🔍", "Search", self._toggle_conv_search)

        sb_top.addWidget(self.logo_btn)
        sb_top.addStretch()
        sb_top.addWidget(self.sb_toggle_btn)
        sb_top.addWidget(self.back_btn)
        sb_top.addWidget(self.fwd_btn)
        sb_top.addWidget(self.search_toggle_btn)
        sb_lay.addLayout(sb_top)

        self.conv_search_edit = QLineEdit()
        self.conv_search_edit.setPlaceholderText("Search conversations...")
        self.conv_search_edit.setVisible(False)
        self.conv_search_edit.setFixedHeight(32)
        self.conv_search_edit.setStyleSheet(
            "QLineEdit { background-color: #212329; border: 1px solid #30343e; border-radius: 16px; padding: 0 12px; color: #eceef2; font-size: 12px; }"
            "QLineEdit:focus { border: 1.5px solid #3b82f6; }"
        )
        self.conv_search_edit.textChanged.connect(self._refresh_sessions_list)
        sb_lay.addWidget(self.conv_search_edit)
        sb_lay.addSpacing(6)

        # Rounded bordered "+ 新增對話" button (matching screenshot 171447.png)
        self.new_chat_btn = AnimatedButton(
            f"＋   {self._t('new_chat')}",
            radius=11,
            bg="#1d1f24",
            bg_hover="#262932",
            bg_press="#303440",
            border="#2f323c",
            border_hover="#454a59",
            fg="#e5e7eb",
            fg_hover="#ffffff",
            align_left=True,
            padding_x=12,
        )
        self.new_chat_btn.setFixedHeight(36)
        self.new_chat_btn.clicked.connect(self.new_conversation)
        sb_lay.addWidget(self.new_chat_btn)
        sb_lay.addSpacing(2)

        self.auto_btn = AnimatedButton(f"🕒   {self._t('automations')}", radius=10, align_left=True, padding_x=12, bg_hover="#23252c")
        self.auto_btn.setFixedHeight(34)
        self.auto_btn.clicked.connect(self._open_automations_dialog)
        sb_lay.addWidget(self.auto_btn)

        self.plugins_btn = AnimatedButton(f"⊞   {self._t('plugins')}", radius=10, align_left=True, padding_x=12, bg_hover="#23252c")
        self.plugins_btn.setFixedHeight(34)
        self.plugins_btn.clicked.connect(self._open_plugins_dialog)
        sb_lay.addWidget(self.plugins_btn)

        sb_lay.addSpacing(10)
        idle_lbl = QLabel(self._t("idle"))
        idle_lbl.setStyleSheet("color: #7c828e; font-size: 11.5px; font-weight: 600; padding: 2px 10px; background: transparent;")
        sb_lay.addWidget(idle_lbl)

        self.sessions_list = QListWidget()
        self.sessions_list.setFrameShape(QFrame.Shape.NoFrame)
        self.sessions_list.setStyleSheet(
            "QListWidget { background: transparent; outline: none; }"
            "QListWidget::item { background: transparent; border-radius: 10px; padding: 7px 10px; margin: 2px 0; color: #b4b9c4; }"
            "QListWidget::item:hover { background-color: #21232a; color: #eceef2; }"
            "QListWidget::item:selected { background-color: #282b34; color: #ffffff; }"
        )
        self.sessions_list.itemClicked.connect(self._on_session_clicked)
        self.sessions_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.sessions_list.customContextMenuRequested.connect(self._show_session_context_menu)
        sb_lay.addWidget(self.sessions_list, 1)

        self.settings_btn = AnimatedButton(f"⚙   {self._t('settings')}", radius=10, align_left=True, padding_x=12, bg_hover="#23252c")
        self.settings_btn.setFixedHeight(35)
        self.settings_btn.clicked.connect(lambda: self.open_settings("general"))
        sb_lay.addWidget(self.settings_btn)

        # ---- Main Area ----
        main_area = QWidget()
        main_area.setStyleSheet(f"background-color: {COLORS['bg_main']};")
        main_lay = QVBoxLayout(main_area)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)

        self.top_bar = QFrame()
        self.top_bar.setFixedHeight(46)
        self.top_bar.setStyleSheet("QFrame { background-color: #131314; border-bottom: 1px solid #1f2026; }")
        self.top_bar.installEventFilter(self)
        tb_lay = QHBoxLayout(self.top_bar)
        tb_lay.setContentsMargins(16, 0, 8, 0)
        tb_lay.setSpacing(4)

        self.expand_sb_btn = icon_btn("◧", "Expand Sidebar", self.toggle_sidebar)
        self.expand_sb_btn.setVisible(False)
        tb_lay.addWidget(self.expand_sb_btn)

        self.breadcrumb_lbl = QLabel("NONGRAVITY  /  New Conversation  ☁")
        self.breadcrumb_lbl.setStyleSheet("color: #c4c8d1; font-size: 13px; font-weight: 500; background: transparent;")
        tb_lay.addWidget(self.breadcrumb_lbl)
        tb_lay.addStretch()

        self.telemetry_pill = QLabel("")
        self.telemetry_pill.setStyleSheet(
            "color: #7c828e; font-size: 11.5px; font-family: Consolas, monospace; padding-right: 8px; background: transparent;"
        )
        tb_lay.addWidget(self.telemetry_pill)

        more_btn = icon_btn("⋮", "More", self._show_more_menu)
        review_btn = icon_btn("📄", "Inspector & Diff Review", self._toggle_inspector)
        min_btn = icon_btn("─", "Minimize", self.showMinimized)
        max_btn = icon_btn("□", "Maximize", self._toggle_maximize)
        cls_btn = AnimatedButton("✕", radius=9, bg="#00000000", bg_hover="#dc2626", bg_press="#b91c1c", fg="#9ca3af", fg_hover="#ffffff", ripple_color="#fca5a5")
        cls_btn.setFixedSize(32, 28)
        cls_btn.clicked.connect(self.close)

        for b in (more_btn, review_btn, min_btn, max_btn, cls_btn):
            tb_lay.addWidget(b)
        main_lay.addWidget(self.top_bar)

        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)

        # Chat Container + Left Dot Rail
        chat_container = QWidget()
        chat_container.setStyleSheet(f"background-color: {COLORS['bg_main']};")
        cc_lay = QVBoxLayout(chat_container)
        cc_lay.setContentsMargins(0, 0, 0, 0)
        cc_lay.setSpacing(0)

        scroll_row = QHBoxLayout()
        scroll_row.setContentsMargins(4, 0, 0, 0)
        scroll_row.setSpacing(0)

        self.dot_rail = AnimatedDotRail()
        self.dot_rail.dot_clicked.connect(self._scroll_to_message_index)
        scroll_row.addWidget(self.dot_rail)

        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.chat_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        self.chat_inner = QWidget()
        self.chat_inner.setStyleSheet("background: transparent;")
        inner_wrap = QHBoxLayout(self.chat_inner)
        inner_wrap.setContentsMargins(16, 18, 24, 18)
        inner_wrap.addStretch(1)

        self.messages_col = QVBoxLayout()
        self.messages_col.setSpacing(16)
        self.messages_col.setAlignment(Qt.AlignmentFlag.AlignTop)

        col_host = QWidget()
        col_host.setMaximumWidth(820)
        col_host.setMinimumWidth(500)
        col_host.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        col_host.setLayout(self.messages_col)

        inner_wrap.addWidget(col_host, 10)
        inner_wrap.addStretch(1)
        self.chat_scroll.setWidget(self.chat_inner)
        scroll_row.addWidget(self.chat_scroll, 1)
        cc_lay.addLayout(scroll_row, 1)

        # Rounded Floating Composer Card with Animated Focus Glow
        comp_outer = QHBoxLayout()
        comp_outer.setContentsMargins(24, 8, 24, 18)
        comp_outer.addStretch(1)

        self.composer_card = AnimatedCard(radius=22, selectable=False)
        self.composer_card.setMaximumWidth(820)
        self.composer_card.setMinimumWidth(500)
        self.composer_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        comp_lay = QVBoxLayout(self.composer_card)
        comp_lay.setContentsMargins(16, 10, 12, 10)
        comp_lay.setSpacing(4)

        self.attach_badge = QLabel("")
        self.attach_badge.setVisible(False)
        self.attach_badge.setStyleSheet(
            "background-color: #242936; color: #93c5fd; border-radius: 9px; padding: 3px 10px; font-size: 11.5px;"
        )
        comp_lay.addWidget(self.attach_badge, 0, Qt.AlignmentFlag.AlignLeft)

        self.composer_input = ComposerInput()
        self.composer_input.setPlaceholderText(self._t("composer_placeholder"))
        self.composer_input.send_requested.connect(self._on_send_clicked)
        self.composer_input.focus_changed.connect(self.composer_card.set_focus_glow)
        comp_lay.addWidget(self.composer_input)

        bar = QHBoxLayout()
        bar.setSpacing(5)

        self.plus_btn = AnimatedButton("＋", radius=14, bg="#00000000", bg_hover="#282b34", fg="#b4b9c4", fg_hover="#ffffff", padding_x=0)
        self.plus_btn.setFixedSize(28, 28)
        self.plus_btn.clicked.connect(self._show_attach_menu)

        self.model_pill_btn = AnimatedButton("deepseek-chat ⌄", radius=12, bg="#00000000", bg_hover="#282b34", fg="#c4c8d1", fg_hover="#ffffff", padding_x=10)
        self.model_pill_btn.setIcon(make_sparkle_icon(14, "#60a5fa"))
        self.model_pill_btn.setFixedHeight(28)
        self.model_pill_btn.clicked.connect(self._show_model_switcher)

        self.mode_pill_btn = AnimatedButton("🛡 Turbo ⌄", radius=12, bg="#00000000", bg_hover="#282b34", fg="#c4c8d1", fg_hover="#ffffff", padding_x=10)
        self.mode_pill_btn.setFixedHeight(28)
        self.mode_pill_btn.clicked.connect(self._show_mode_switcher)

        self.mic_btn = AnimatedButton("🎤", radius=14, bg="#00000000", bg_hover="#282b34", fg="#b4b9c4", fg_hover="#ffffff", padding_x=0)
        self.mic_btn.setFixedSize(28, 28)
        self.mic_btn.clicked.connect(lambda: self.open_settings("voice"))

        self.send_btn = AnimatedButton(
            "→",
            radius=16,
            bg="#2563eb",
            bg_hover="#3b82f6",
            bg_press="#1d4ed8",
            fg="#ffffff",
            fg_hover="#ffffff",
            ripple_color="#ffffff",
            padding_x=0,
        )
        self.send_btn.setFixedSize(32, 32)
        self.send_btn.clicked.connect(self._on_send_clicked)

        bar.addWidget(self.plus_btn)
        bar.addWidget(self.model_pill_btn)
        bar.addStretch()
        bar.addWidget(self.mode_pill_btn)
        bar.addWidget(self.mic_btn)
        bar.addWidget(self.send_btn)
        comp_lay.addLayout(bar)

        comp_outer.addWidget(self.composer_card, 10)
        comp_outer.addStretch(1)
        cc_lay.addLayout(comp_outer)

        # Animated Inspector Drawer
        self.inspector_panel = QFrame()
        self.inspector_panel.setMinimumWidth(0)
        self.inspector_panel.setMaximumWidth(0)
        self.inspector_panel.setVisible(False)
        self.inspector_panel.setStyleSheet("QFrame { background-color: #17181b; border-left: 1px solid #24262e; }")
        insp_lay = QVBoxLayout(self.inspector_panel)
        insp_lay.setContentsMargins(14, 12, 14, 12)
        insp_hdr = QLabel("Inspector & Diff Review")
        insp_hdr.setStyleSheet("font-size: 13px; font-weight: 600; color: #eceef2;")
        self.inspector_log = QTextBrowser()
        self.inspector_log.setStyleSheet(
            "QTextBrowser { background-color: #131314; border: 1px solid #282b33; border-radius: 12px; "
            "padding: 10px; color: #a1a7b3; font-family: Consolas, monospace; font-size: 12px; }"
        )
        insp_lay.addWidget(insp_hdr)
        insp_lay.addWidget(self.inspector_log, 1)

        body_row.addWidget(chat_container, 1)
        body_row.addWidget(self.inspector_panel)
        main_lay.addLayout(body_row, 1)

        root.addWidget(self.sidebar)
        root.addWidget(main_area, 1)

    def eventFilter(self, obj, event) -> bool:  # type: ignore[override]
        if obj is self.top_bar:
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                return True
            if event.type() == QEvent.Type.MouseMove and self._drag_pos is not None:
                if not self.isMaximized():
                    self.move(event.globalPosition().toPoint() - self._drag_pos)
                return True
            if event.type() == QEvent.Type.MouseButtonRelease:
                self._drag_pos = None
                return True
            if event.type() == QEvent.Type.MouseButtonDblClick:
                self._toggle_maximize()
                return True
        return super().eventFilter(obj, event)

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def toggle_sidebar(self) -> None:
        self._sidebar_open = not self._sidebar_open
        if self._sidebar_open:
            self.sidebar.setVisible(True)
            self.expand_sb_btn.setVisible(False)
            self.sidebar.setFixedWidth(248)
            if self._anim_on():
                self.sidebar.setMinimumWidth(0)
                animate_max_width(self.sidebar, 0, 248, duration=250)
        else:
            if self._anim_on():
                self.sidebar.setMinimumWidth(0)
                animate_max_width(
                    self.sidebar,
                    self.sidebar.width(),
                    0,
                    duration=220,
                    on_finished=lambda: (self.sidebar.setVisible(False), self.expand_sb_btn.setVisible(True)),
                )
            else:
                self.sidebar.setVisible(False)
                self.expand_sb_btn.setVisible(True)
        self.config.sidebar_collapsed = not self._sidebar_open
        save_config(self.config)

    def _toggle_inspector(self) -> None:
        self._inspector_open = not self._inspector_open
        if self._inspector_open:
            self.inspector_panel.setVisible(True)
            animate_max_width(self.inspector_panel, 0, 360, duration=260)
        else:
            animate_max_width(
                self.inspector_panel,
                self.inspector_panel.width(),
                0,
                duration=220,
                on_finished=lambda: self.inspector_panel.setVisible(False),
            )

    def _toggle_conv_search(self) -> None:
        vis = not self.conv_search_edit.isVisible()
        self.conv_search_edit.setVisible(vis)
        if vis:
            animate_opacity(self.conv_search_edit, 0.0, 1.0, duration=180)
            self.conv_search_edit.setFocus()
        else:
            self.conv_search_edit.clear()

    def _scroll_to_message_index(self, idx: int) -> None:
        if 0 <= idx < len(self._message_widgets):
            self.chat_scroll.ensureWidgetVisible(self._message_widgets[idx], 0, 60)

    def _refresh_sessions_list(self) -> None:
        self.sessions_list.clear()
        q = self.conv_search_edit.text().strip().lower()
        for s in self.store.list_sessions(limit=50):
            title = str(s.get("title") or "New Conversation")
            if q and q not in title.lower():
                continue
            sid = str(s["id"])
            item = QListWidgetItem(f"  {title[:23]}   {_rel_time(float(s.get('updated_at') or time.time()))}")
            item.setData(Qt.ItemDataRole.UserRole, sid)
            self.sessions_list.addItem(item)
            if sid == self._active_session_id:
                self.sessions_list.setCurrentItem(item)

    def _load_initial_session(self) -> None:
        if self._active_session_id and self.store.get_session(self._active_session_id):
            self._load_session(self._active_session_id)
            return
        self.new_conversation()

    def new_conversation(self) -> None:
        sid = self.store.create_session(
            title=self._t("new_chat"),
            provider=self.config.provider,
            model=self.config.model,
            workspace=self.config.workspace_dir,
        )
        self._active_session_id = sid
        self.config.active_session_id = sid
        save_config(self.config)
        self._history = []
        self._push_nav(sid)
        self._clear_chat_widgets()
        self._show_welcome_card()
        self._update_breadcrumb(self._t("new_chat"))
        self._refresh_sessions_list()

    def _load_session(self, sid: str) -> None:
        s = self.store.get_session(sid)
        if not s:
            return
        self._active_session_id = sid
        self.config.active_session_id = sid
        save_config(self.config)
        self._push_nav(sid)
        msgs = self.store.load_messages(sid)
        self._history = [{"role": m["role"], "content": m["content"]} for m in msgs if m["role"] in ("user", "assistant")]
        self._clear_chat_widgets()
        if not msgs:
            self._show_welcome_card()
        else:
            for m in msgs:
                if m["role"] == "user":
                    self._add_user_bubble(m["content"], animate=False)
                elif m["role"] == "assistant":
                    self._add_assistant_block(
                        m["content"],
                        reasoning=m.get("reasoning", ""),
                        changed_files=m.get("changed_files") or None,
                        ts=float(m.get("ts") or time.time()),
                        animate=False,
                    )
        self._update_breadcrumb(str(s.get("title") or self._t("new_chat")))
        self._refresh_sessions_list()

    def _on_session_clicked(self, item: QListWidgetItem) -> None:
        sid = str(item.data(Qt.ItemDataRole.UserRole))
        if sid and sid != self._active_session_id:
            self._load_session(sid)

    def _push_nav(self, sid: str) -> None:
        if 0 <= self._nav_idx < len(self._nav_stack) and self._nav_stack[self._nav_idx] == sid:
            return
        self._nav_stack = self._nav_stack[: self._nav_idx + 1]
        self._nav_stack.append(sid)
        self._nav_idx = len(self._nav_stack) - 1

    def _nav_history(self, delta: int) -> None:
        nxt = self._nav_idx + delta
        if 0 <= nxt < len(self._nav_stack):
            self._nav_idx = nxt
            self._load_session(self._nav_stack[nxt])

    def _show_session_context_menu(self, pos: QPoint) -> None:
        item = self.sessions_list.itemAt(pos)
        if not item:
            return
        sid = str(item.data(Qt.ItemDataRole.UserRole))
        menu = QMenu(self)
        act_fork = menu.addAction("Fork Conversation")
        act_exp = menu.addAction("Export Markdown")
        act_del = menu.addAction("Delete")
        chosen = menu.exec(self.sessions_list.mapToGlobal(pos))
        if chosen == act_fork:
            self._load_session(self.store.fork_session(sid))
        elif chosen == act_exp:
            md = self.store.export_markdown(sid)
            path, _ = QFileDialog.getSaveFileName(self, "Export", f"chat_{sid}.md", "Markdown (*.md)")
            if path:
                Path(path).write_text(md, encoding="utf-8")
        elif chosen == act_del:
            self.store.delete_session(sid)
            if sid == self._active_session_id:
                self.new_conversation()
            else:
                self._refresh_sessions_list()

    def _update_breadcrumb(self, conv_title: str) -> None:
        proj = Path(self.config.workspace_dir).name if self.config.workspace_dir else "NONGRAVITY"
        self.breadcrumb_lbl.setText(f"{proj}  /  {conv_title}  ☁")

    def _clear_chat_widgets(self) -> None:
        self._message_widgets = []
        self.dot_rail.set_dots(0)
        while self.messages_col.count():
            w = self.messages_col.takeAt(0).widget()
            if w is not None:
                w.deleteLater()

    def _show_welcome_card(self) -> None:
        card = QFrame()
        card.setStyleSheet("QFrame { background: transparent; border: none; padding: 48px 12px; }")
        lay = QVBoxLayout(card)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(make_antigravity_logo(58).pixmap(58, 58))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel(self._t("welcome_title"))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 24px; font-weight: 700; color: #f1f5f9; letter-spacing: 0.4px;")
        sub = QLabel(self._t("welcome_sub"))
        sub.setWordWrap(True)
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setMaximumWidth(560)
        sub.setStyleSheet("font-size: 13.5px; color: #8b919e;")
        lay.addWidget(logo)
        lay.addWidget(title)
        lay.addWidget(sub)
        self.messages_col.addWidget(card)
        if self._anim_on():
            animate_opacity(card, 0.0, 1.0, duration=360)

    def _add_user_bubble(self, text: str, animate: bool = True) -> None:
        wrap = QWidget()
        wrap.setStyleSheet("background: transparent;")
        hl = QHBoxLayout(wrap)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addStretch()
        bubble = QLabel(text)
        bubble.setWordWrap(True)
        bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        bubble.setMaximumWidth(640)
        bubble.setStyleSheet(
            "QLabel { background-color: #242730; border: 1px solid #323642; border-radius: 18px; "
            "padding: 11px 16px; color: #f1f5f9; font-size: 13.5px; }"
        )
        hl.addWidget(bubble)
        self.messages_col.addWidget(wrap)
        self._message_widgets.append(wrap)
        self.dot_rail.set_dots(len(self._message_widgets), active=len(self._message_widgets) - 1)
        if animate and self._anim_on():
            animate_opacity(wrap, 0.0, 1.0, duration=260)
        self._scroll_to_bottom()

    def _add_assistant_block(
        self,
        text: str,
        reasoning: str = "",
        changed_files: Optional[List[Dict[str, Any]]] = None,
        ts: Optional[float] = None,
        animate: bool = True,
    ) -> None:
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        vl = QVBoxLayout(container)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(10)

        if reasoning:
            r_btn = AnimatedButton(
                "💭 Thought Process  ›",
                radius=10,
                bg="#18191d",
                bg_hover="#22252d",
                border="#2b2e37",
                fg="#9ca3af",
                fg_hover="#e5e7eb",
                align_left=True,
                padding_x=12,
            )
            r_btn.setFixedHeight(30)
            r_box = QLabel(reasoning)
            r_box.setWordWrap(True)
            r_box.setVisible(False)
            r_box.setStyleSheet("color: #8b919e; font-size: 12px; padding: 10px 12px; background: #16171b; border: 1px solid #252831; border-radius: 12px;")
            r_btn.clicked.connect(lambda: (r_box.setVisible(not r_box.isVisible()), animate_opacity(r_box, 0.0, 1.0, 200) if r_box.isVisible() else None))
            vl.addWidget(r_btn)
            vl.addWidget(r_box)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setFrameShape(QFrame.Shape.NoFrame)
        browser.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        browser.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        browser.setStyleSheet("QTextBrowser { background: transparent; border: none; color: #e5e7eb; font-size: 13.5px; }")
        browser.setHtml(_markdown_to_html(text))
        browser.document().setTextWidth(760)
        QTimer.singleShot(10, lambda b=browser: b.setFixedHeight(int(b.document().size().height()) + 16))
        vl.addWidget(browser)

        if changed_files:
            card = ChangedFilesCard(changed_files, lang=self.config.ui_language or "zh-TW")
            card.review_requested.connect(self._open_review_dialog)
            vl.addWidget(card)

        # Assistant Action Bar (Copy, Thumbs Up, Thumbs Down, Timestamp — matching screenshot 171447.png)
        act_row = QHBoxLayout()
        act_row.setContentsMargins(0, 0, 0, 0)
        act_row.setSpacing(4)

        copy_btn = AnimatedButton("⧉", radius=8, bg="#00000000", bg_hover="#242730", fg="#6e7480", fg_hover="#e5e7eb", padding_x=0)
        copy_btn.setFixedSize(26, 26)
        copy_btn.setToolTip("Copy reply")

        def do_copy() -> None:
            QApplication.clipboard().setText(text)
            copy_btn.setText("✓")
            QTimer.singleShot(1200, lambda: copy_btn.setText("⧉"))

        copy_btn.clicked.connect(do_copy)

        up_btn = AnimatedButton("👍", radius=8, bg="#00000000", bg_hover="#242730", fg="#6e7480", fg_hover="#4ade80", padding_x=0)
        up_btn.setFixedSize(26, 26)
        dn_btn = AnimatedButton("👎", radius=8, bg="#00000000", bg_hover="#242730", fg="#6e7480", fg_hover="#f87171", padding_x=0)
        dn_btn.setFixedSize(26, 26)
        t_lbl = QLabel(_rel_time(ts or time.time()))
        t_lbl.setStyleSheet("color: #6e7480; font-size: 11.5px; padding-left: 4px; background: transparent;")

        act_row.addWidget(copy_btn)
        act_row.addWidget(up_btn)
        act_row.addWidget(dn_btn)
        act_row.addWidget(t_lbl)
        act_row.addStretch()
        vl.addLayout(act_row)

        self.messages_col.addWidget(container)
        self._message_widgets.append(container)
        self.dot_rail.set_dots(len(self._message_widgets), active=len(self._message_widgets) - 1)
        if animate and self._anim_on():
            animate_opacity(container, 0.0, 1.0, duration=300)
        self._scroll_to_bottom()

    def _scroll_to_bottom(self) -> None:
        QTimer.singleShot(
            20,
            lambda: self.chat_scroll.verticalScrollBar().setValue(self.chat_scroll.verticalScrollBar().maximum()),
        )

    def _on_send_clicked(self) -> None:
        if self._is_running and not self.config.queue_messages:
            return
        text = self.composer_input.toPlainText().strip()
        if not text:
            return
        self.composer_input.clear()
        if text == "/clear":
            self.new_conversation()
            return
        if text == "/settings":
            self.open_settings("general")
            return
        if text == "/models":
            self.open_settings("models")
            return
        if self._is_running:
            self._queued_prompts.append(text)
            self._add_user_bubble(f"[Queued] {text}")
            return
        self._execute_prompt(text)

    def _execute_prompt(self, user_text: str) -> None:
        if not self._history:
            self._clear_chat_widgets()
            short_title = user_text.replace("\n", " ")[:36]
            self.store.rename_session(self._active_session_id, short_title)
            self._update_breadcrumb(short_title)
            self._refresh_sessions_list()

        self._add_user_bubble(user_text)
        self.store.append_message(self._active_session_id, "user", user_text)

        self._is_running = True
        self.send_btn.setText("■")
        self._thinking_orb = BreathingThinkingOrb("NONGRAVITY is thinking...")
        self.messages_col.addWidget(self._thinking_orb)
        self._scroll_to_bottom()

        img_b64 = self._pending_image_b64
        self._pending_image_b64 = None
        self.attach_badge.setVisible(False)

        sigs = _TurnSignals(self)
        sigs.status.connect(lambda st: self._thinking_orb.set_text(f"{st}...") if self._thinking_orb else None)
        sigs.tool_log.connect(lambda n, d: self.inspector_log.append(f"[{n}] {d}"))
        sigs.telemetry.connect(self.telemetry_pill.setText)
        sigs.finished.connect(lambda rep, reas, files: self._on_turn_finished(user_text, rep, reas, files))
        sigs.error.connect(self._on_turn_error)

        def worker() -> None:
            try:
                self.client.on_telemetry = lambda s: sigs.telemetry.emit(s)
                reply, reasoning = self.client.run_turn(
                    history=list(self._history),
                    user_text=user_text,
                    executor=self.executor,
                    image_b64=img_b64,
                    on_status=lambda st: sigs.status.emit(st),
                    on_tool_log=lambda n, d: sigs.tool_log.emit(n, d),
                )
                sigs.finished.emit(reply, reasoning, list(self.executor.turn_changes))
            except Exception as exc:
                sigs.error.emit(str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_turn_finished(self, user_text: str, reply: str, reasoning: str, changed_files: List[Dict[str, Any]]) -> None:
        if self._thinking_orb is not None:
            self._thinking_orb.stop()
            self._thinking_orb.deleteLater()
            self._thinking_orb = None
        self._is_running = False
        self.send_btn.setText("→")
        self._history.append({"role": "user", "content": user_text})
        self._history.append({"role": "assistant", "content": reply})
        self.store.append_message(self._active_session_id, "assistant", reply, reasoning=reasoning, changed_files=changed_files)
        self._add_assistant_block(reply, reasoning=reasoning, changed_files=changed_files or None, ts=time.time())
        self._refresh_sessions_list()
        if self._queued_prompts:
            self._execute_prompt(self._queued_prompts.pop(0))

    def _on_turn_error(self, err: str) -> None:
        if self._thinking_orb is not None:
            self._thinking_orb.stop()
            self._thinking_orb.deleteLater()
            self._thinking_orb = None
        self._is_running = False
        self.send_btn.setText("→")
        self._add_assistant_block(f"**Error:** {err}\n\nOpen **Settings → Models** to configure your API key, Base URL, or Ollama.")

    def _apply_config_to_ui(self) -> None:
        self.composer_input.ctrl_enter_to_send = bool(self.config.send_with_ctrl_enter)
        self.model_pill_btn.setText(f"{self.config.model} ⌄")
        labels = {"turbo": "Turbo", "standard": "Standard", "ptc": "PTC", "readonly": "Read Only"}
        self.mode_pill_btn.setText(f"🛡 {labels.get(self.config.execution_mode, 'Turbo')} ⌄")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, bool(self.config.always_on_top))

    def _show_model_switcher(self) -> None:
        menu = QMenu(self)
        quick = [
            ("deepseek", "deepseek-chat", "DeepSeek V3 (deepseek-chat)"),
            ("deepseek", "deepseek-reasoner", "DeepSeek R1 (deepseek-reasoner)"),
            ("ollama", "qwen2.5-coder:7b", "Ollama — qwen2.5-coder:7b"),
            ("ollama", "deepseek-r1:8b", "Ollama — deepseek-r1:8b"),
            ("gemini", "gemini-2.5-flash", "Gemini 2.5 Flash"),
            ("openai", "gpt-4o-mini", "OpenAI GPT-4o mini"),
            ("anthropic", "claude-sonnet-4-20250514", "Claude Sonnet 4"),
            ("openrouter", "deepseek/deepseek-chat", "OpenRouter — DeepSeek V3"),
        ]
        acts: Dict[QAction, tuple[str, str]] = {}
        for prov, mod, lbl in quick:
            acts[menu.addAction(f"{'✓ ' if (self.config.provider == prov and self.config.model == mod) else '   '}{lbl}")] = (prov, mod)
        menu.addSeparator()
        act_cfg = menu.addAction("⚙ Configure APIs, Keys & Fetch Ollama Models...")
        chosen = menu.exec(self.model_pill_btn.mapToGlobal(QPoint(0, -230)))
        if chosen == act_cfg:
            self.open_settings("models")
        elif chosen in acts:
            prov, mod = acts[chosen]
            self.config.switch_provider_profile(prov)
            self.config.model = mod
            self.config.save_provider_profile()
            save_config(self.config)
            self._apply_config_to_ui()

    def _show_mode_switcher(self) -> None:
        menu = QMenu(self)
        presets = [
            ("Turbo (Full Access)", "turbo", "full_access"),
            ("Standard (Workspace Write)", "standard", "workspace_write"),
            ("Read Only (Safe)", "readonly", "read_only"),
        ]
        acts = {menu.addAction(lbl): (em, sp) for lbl, em, sp in presets}
        chosen = menu.exec(self.mode_pill_btn.mapToGlobal(QPoint(0, -100)))
        if chosen in acts:
            em, sp = acts[chosen]
            self.config.execution_mode = em
            self.config.sandbox_policy = sp
            save_config(self.config)
            self._apply_config_to_ui()

    def _show_attach_menu(self) -> None:
        menu = QMenu(self)
        act_img = menu.addAction("🖼 Attach Image")
        act_ws = menu.addAction("📁 Select Workspace Folder")
        chosen = menu.exec(self.plus_btn.mapToGlobal(QPoint(0, -76)))
        if chosen == act_img:
            path, _ = QFileDialog.getOpenFileName(self, "Attach Image", "", "Images (*.png *.jpg *.jpeg *.webp)")
            if path:
                self._pending_image_b64 = base64.b64encode(Path(path).read_bytes()).decode("ascii")
                self.attach_badge.setText(f"📎 {Path(path).name}")
                self.attach_badge.setVisible(True)
                animate_opacity(self.attach_badge, 0.0, 1.0, 180)
        elif chosen == act_ws:
            d = QFileDialog.getExistingDirectory(self, "Workspace Folder", self.config.workspace_dir or "")
            if d:
                self.config.workspace_dir = d
                self.config.add_recent_folder(d)
                save_config(self.config)
                self._update_breadcrumb(self._t("new_chat"))

    def _show_logo_menu(self) -> None:
        menu = QMenu(self)
        a_ws = menu.addAction("📁 Open Workspace Folder...")
        a_rules = menu.addAction("📜 Custom Rules & MCP Servers")
        a_set = menu.addAction("⚙ Settings")
        chosen = menu.exec(self.logo_btn.mapToGlobal(QPoint(0, 34)))
        if chosen == a_ws:
            d = QFileDialog.getExistingDirectory(self, "Workspace Folder", self.config.workspace_dir or "")
            if d:
                self.config.workspace_dir = d
                save_config(self.config)
                self._update_breadcrumb(self._t("new_chat"))
        elif chosen == a_rules:
            self.open_settings("rules")
        elif chosen == a_set:
            self.open_settings("general")

    def _show_more_menu(self) -> None:
        menu = QMenu(self)
        a_exp = menu.addAction("Export Conversation (.md)")
        a_rules = menu.addAction("Custom Rules & MCP")
        a_clr = menu.addAction("New Conversation")
        chosen = menu.exec(self.top_bar.mapToGlobal(QPoint(self.top_bar.width() - 190, 44)))
        if chosen == a_exp:
            md = self.store.export_markdown(self._active_session_id)
            path, _ = QFileDialog.getSaveFileName(self, "Export", "conversation.md", "Markdown (*.md)")
            if path:
                Path(path).write_text(md, encoding="utf-8")
        elif chosen == a_rules:
            self.open_settings("rules")
        elif chosen == a_clr:
            self.new_conversation()

    def _open_automations_dialog(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(self._t("automations"))
        dlg.resize(500, 360)
        lay = QVBoxLayout(dlg)
        jobs = self.scheduler.list_jobs()
        txt = QTextBrowser()
        txt.setStyleSheet("QTextBrowser { background-color: #18191d; border: 1px solid #282b33; border-radius: 14px; padding: 14px; }")
        txt.setPlainText(
            "\n".join(f"• {j.name} (every {j.interval_sec}s): {j.prompt}" for j in jobs)
            if jobs
            else "No scheduled automations yet."
        )
        lay.addWidget(txt)
        if self._anim_on():
            animate_window_fade_in(dlg, 200)
        dlg.exec()

    def _open_plugins_dialog(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(self._t("plugins"))
        dlg.resize(440, 340)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Toggle Agent Tool Plugins:"))
        for pid, meta in PLUGIN_GROUPS.items():
            row = QHBoxLayout()
            row.addWidget(QLabel(f"{meta['label']} ({len(meta['tools'])} tools)"))
            row.addStretch()
            sw = AnimatedToggleSwitch(pid not in self.config.disabled_plugins)
            sw.toggled.connect(lambda v, p=pid: self._toggle_plugin(p, v))
            row.addWidget(sw)
            lay.addLayout(row)
        lay.addStretch()
        if self._anim_on():
            animate_window_fade_in(dlg, 200)
        dlg.exec()

    def _toggle_plugin(self, pid: str, enabled: bool) -> None:
        if enabled and pid in self.config.disabled_plugins:
            self.config.disabled_plugins.remove(pid)
        elif not enabled and pid not in self.config.disabled_plugins:
            self.config.disabled_plugins.append(pid)
        save_config(self.config)

    def _open_review_dialog(self, files: List[Dict[str, Any]]) -> None:
        if not self._inspector_open:
            self._toggle_inspector()
        self.inspector_log.append("\n=== File Changes Review ===")
        for f in files:
            self.inspector_log.append(f"\n• {f.get('path')} (+{f.get('added', 0)} -{f.get('removed', 0)})")
            if f.get("diff"):
                self.inspector_log.append(str(f["diff"]))

    def open_settings(self, page: str = "general") -> None:
        dlg = AntigravitySettingsDialog(
            self.config,
            telemetry_summary_fn=self.client.telemetry.format_summary,
            initial_page=page,
            parent=self,
        )
        dlg.settings_applied.connect(self._apply_config_to_ui)
        dlg.exec()
        self._apply_config_to_ui()
