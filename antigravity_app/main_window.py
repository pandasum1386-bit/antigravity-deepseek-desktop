"""Pixel-accurate Google Antigravity Main Chat Window (matching Picture 1)."""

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
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .client import AntigravityClient
from .config import AppConfig, load_config, save_config
from .settings_dialog import AntigravitySettingsDialog, ToggleSwitch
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
            r"<code style='background:#1f2430;color:#93c5fd;padding:1px 5px;border-radius:4px;font-family:Consolas,monospace;font-size:12.5px;'>\1</code>",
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
                    f"<div style='color:#8b919e;font-size:11px;padding:4px 10px;border-bottom:1px solid #2a2c32;'>{html.escape(code_lang)}</div>"
                    if code_lang
                    else ""
                )
                body = html.escape("\n".join(code_buf))
                out.append(
                    f"<div style='background:#18191c;border:1px solid #2a2c32;border-radius:8px;margin:8px 0;'>"
                    f"{lang_hdr}<pre style='margin:0;padding:10px 12px;color:#e5e7eb;font-family:Consolas,monospace;font-size:12.5px;white-space:pre-wrap;'>{body}</pre></div>"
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
            out.append(f"<li style='margin:3px 0;line-height:1.55;'>{inline_fmt(stripped[2:])}</li>")
        elif not stripped:
            close_ul()
            out.append("<div style='height:6px;'></div>")
        else:
            close_ul()
            out.append(f"<p style='margin:3px 0;line-height:1.6;'>{inline_fmt(line)}</p>")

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


class ChangedFilesCard(QFrame):
    """Collapsible 'Changed N files +X -Y' card matching Picture 1."""

    review_requested = Signal(list)

    def __init__(self, files: List[Dict[str, Any]], lang: str = "zh-TW", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._files = files
        self._expanded = True
        self.setStyleSheet("ChangedFilesCard { background-color: #18191c; border: 1px solid #2b2d34; border-radius: 10px; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        hdr = QWidget()
        hdr.setStyleSheet("background: transparent;")
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(14, 9, 10, 9)
        hl.setSpacing(8)

        tot_add = sum(int(f.get("added", 0)) for f in files)
        tot_del = sum(int(f.get("removed", 0)) for f in files)

        self.toggle_btn = QPushButton(f"{tr(lang, 'changed_files', n=len(files))}  +{tot_add} -{tot_del}  ⌄")
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #d1d5db; font-size: 12.5px; font-weight: 600; text-align: left; }"
        )
        self.toggle_btn.clicked.connect(self._toggle)

        rev_btn = QPushButton(f"📄 {tr(lang, 'review')}")
        rev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        rev_btn.setStyleSheet(
            "QPushButton { background-color: #24262c; color: #e5e7eb; border: 1px solid #353842; "
            "border-radius: 6px; padding: 3px 10px; font-size: 12px; }"
            "QPushButton:hover { background-color: #2e3038; }"
        )
        rev_btn.clicked.connect(lambda: self.review_requested.emit(self._files))

        hl.addWidget(self.toggle_btn, 1)
        hl.addWidget(rev_btn)
        lay.addWidget(hdr)

        self.body = QWidget()
        self.body.setStyleSheet("background: transparent;")
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(0, 0, 0, 6)
        bl.setSpacing(0)
        for f in files:
            row = QWidget()
            row.setStyleSheet("QWidget:hover { background-color: #202227; }")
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
        lay.addWidget(self.body)

    def _toggle(self) -> None:
        self._expanded = not self._expanded
        self.body.setVisible(self._expanded)


class ComposerInput(QPlainTextEdit):
    """Auto-expanding composer box supporting Enter vs Ctrl+Enter."""

    send_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.ctrl_enter_to_send = False
        self.setMinimumHeight(46)
        self.setMaximumHeight(160)
        self.setStyleSheet(
            "QPlainTextEdit { background: transparent; border: none; color: #eceef2; font-size: 13.5px; padding: 6px 4px; }"
        )
        self.textChanged.connect(self._adjust_height)

    def _adjust_height(self) -> None:
        doc_h = int(self.document().size().height()) + 14
        self.setFixedHeight(max(46, min(160, doc_h)))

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
    """Standalone Google Antigravity Desktop Client powered by DeepSeek, Ollama & all APIs."""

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
        self._active_session_id: str = self.config.active_session_id or ""
        self._nav_stack: List[str] = []
        self._nav_idx: int = -1
        self._pending_image_b64: Optional[str] = None
        self._is_running = False
        self._queued_prompts: List[str] = []
        self._drag_pos: Optional[QPoint] = None
        self._live_status_label: Optional[QLabel] = None

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setWindowTitle("Antigravity")
        self.setWindowIcon(QIcon(str(icon_path)) if icon_path and icon_path.exists() else make_antigravity_logo(32))
        self.resize(1340, 840)
        self.setMinimumSize(960, 620)
        QApplication.instance().setStyleSheet(GLOBAL_QSS)  # type: ignore[union-attr]

        self._build_ui()
        self._refresh_sessions_list()
        self._load_initial_session()
        self._apply_config_to_ui()

    def _t(self, key: str, **kwargs) -> str:
        return tr(self.config.ui_language or "zh-TW", key, **kwargs)

    def _build_ui(self) -> None:
        central = QWidget()
        central.setStyleSheet(f"background-color: {COLORS['bg_main']};")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- Left Sidebar ----
        self.sidebar = QFrame()
        self.sidebar.setFixedWidth(244)
        self.sidebar.setStyleSheet(f"QFrame {{ background-color: {COLORS['bg_sidebar']}; border-right: 1px solid #222328; }}")
        sb_lay = QVBoxLayout(self.sidebar)
        sb_lay.setContentsMargins(10, 10, 10, 10)
        sb_lay.setSpacing(4)

        sb_top = QHBoxLayout()
        sb_top.setSpacing(4)
        self.logo_btn = QPushButton(" ⌄")
        self.logo_btn.setIcon(make_antigravity_logo(20))
        self.logo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.logo_btn.setFixedHeight(30)
        self.logo_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #b4b9c4; border-radius: 6px; padding: 0 6px; font-size: 12px; }"
            "QPushButton:hover { background-color: #25262b; color: #ffffff; }"
        )
        self.logo_btn.clicked.connect(self._show_logo_menu)

        icon_btn_css = (
            "QPushButton { background: transparent; border: none; color: #9ca3af; border-radius: 6px; font-size: 14px; }"
            "QPushButton:hover { background-color: #25262b; color: #ffffff; }"
        )
        self.sb_toggle_btn = QPushButton("◧")
        self.sb_toggle_btn.setFixedSize(28, 28)
        self.sb_toggle_btn.setStyleSheet(icon_btn_css)
        self.sb_toggle_btn.clicked.connect(self.toggle_sidebar)

        self.back_btn = QPushButton("←")
        self.back_btn.setFixedSize(26, 28)
        self.back_btn.setStyleSheet(icon_btn_css)
        self.back_btn.clicked.connect(lambda: self._nav_history(-1))

        self.fwd_btn = QPushButton("→")
        self.fwd_btn.setFixedSize(26, 28)
        self.fwd_btn.setStyleSheet(icon_btn_css)
        self.fwd_btn.clicked.connect(lambda: self._nav_history(1))

        self.search_toggle_btn = QPushButton("🔍")
        self.search_toggle_btn.setFixedSize(28, 28)
        self.search_toggle_btn.setStyleSheet(icon_btn_css)
        self.search_toggle_btn.clicked.connect(self._toggle_conv_search)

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
        self.conv_search_edit.setStyleSheet(
            "QLineEdit { background-color: #222328; border: 1px solid #31333b; border-radius: 7px; padding: 5px 10px; color: #eceef2; font-size: 12px; }"
        )
        self.conv_search_edit.textChanged.connect(self._refresh_sessions_list)
        sb_lay.addWidget(self.conv_search_edit)
        sb_lay.addSpacing(4)

        nav_btn_css = (
            "QPushButton { text-align: left; background: transparent; border: none; color: #d1d5db; "
            "border-radius: 7px; padding: 7px 10px; font-size: 13px; }"
            "QPushButton:hover { background-color: #24252a; color: #ffffff; }"
        )
        self.new_chat_btn = QPushButton(f"＋   {self._t('new_chat')}")
        self.new_chat_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_chat_btn.setStyleSheet(nav_btn_css)
        self.new_chat_btn.clicked.connect(self.new_conversation)
        sb_lay.addWidget(self.new_chat_btn)

        self.auto_btn = QPushButton(f"🕒   {self._t('automations')}")
        self.auto_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.auto_btn.setStyleSheet(nav_btn_css)
        self.auto_btn.clicked.connect(self._open_automations_dialog)
        sb_lay.addWidget(self.auto_btn)

        self.plugins_btn = QPushButton(f"⊞   {self._t('plugins')}")
        self.plugins_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.plugins_btn.setStyleSheet(nav_btn_css)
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
            "QListWidget::item { background: transparent; border-radius: 7px; padding: 6px 8px; margin: 1px 0; color: #b4b9c4; }"
            "QListWidget::item:hover { background-color: #212227; color: #eceef2; }"
            "QListWidget::item:selected { background-color: #28292e; color: #ffffff; }"
        )
        self.sessions_list.itemClicked.connect(self._on_session_clicked)
        self.sessions_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.sessions_list.customContextMenuRequested.connect(self._show_session_context_menu)
        sb_lay.addWidget(self.sessions_list, 1)

        self.settings_btn = QPushButton(f"⚙   {self._t('settings')}")
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.setStyleSheet(nav_btn_css)
        self.settings_btn.clicked.connect(lambda: self.open_settings("general"))
        sb_lay.addWidget(self.settings_btn)

        # ---- Main Area ----
        main_area = QWidget()
        main_area.setStyleSheet(f"background-color: {COLORS['bg_main']};")
        main_lay = QVBoxLayout(main_area)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)

        self.top_bar = QFrame()
        self.top_bar.setFixedHeight(44)
        self.top_bar.setStyleSheet("QFrame { background-color: #131314; border-bottom: 1px solid #1e1f23; }")
        self.top_bar.installEventFilter(self)
        tb_lay = QHBoxLayout(self.top_bar)
        tb_lay.setContentsMargins(16, 0, 8, 0)
        tb_lay.setSpacing(6)

        self.expand_sb_btn = QPushButton("◧")
        self.expand_sb_btn.setFixedSize(28, 28)
        self.expand_sb_btn.setStyleSheet(icon_btn_css)
        self.expand_sb_btn.setVisible(False)
        self.expand_sb_btn.clicked.connect(self.toggle_sidebar)
        tb_lay.addWidget(self.expand_sb_btn)

        self.breadcrumb_lbl = QLabel("Antigravity Workspace  /  New Conversation  ☁")
        self.breadcrumb_lbl.setStyleSheet("color: #c4c8d1; font-size: 13px; font-weight: 500; background: transparent;")
        tb_lay.addWidget(self.breadcrumb_lbl)
        tb_lay.addStretch()

        self.telemetry_pill = QLabel("")
        self.telemetry_pill.setStyleSheet(
            "color: #7c828e; font-size: 11.5px; font-family: Consolas, monospace; padding-right: 8px; background: transparent;"
        )
        tb_lay.addWidget(self.telemetry_pill)

        more_btn = QPushButton("⋮")
        more_btn.setFixedSize(28, 28)
        more_btn.setStyleSheet(icon_btn_css)
        more_btn.clicked.connect(self._show_more_menu)

        review_btn = QPushButton("📄")
        review_btn.setFixedSize(28, 28)
        review_btn.setStyleSheet(icon_btn_css)
        review_btn.clicked.connect(self._toggle_inspector)

        min_btn = QPushButton("─")
        min_btn.setFixedSize(34, 28)
        min_btn.setStyleSheet(icon_btn_css)
        min_btn.clicked.connect(self.showMinimized)

        max_btn = QPushButton("□")
        max_btn.setFixedSize(34, 28)
        max_btn.setStyleSheet(icon_btn_css)
        max_btn.clicked.connect(self._toggle_maximize)

        cls_btn = QPushButton("✕")
        cls_btn.setFixedSize(34, 28)
        cls_btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #9ca3af; border-radius: 6px; font-size: 13px; }"
            "QPushButton:hover { background-color: #dc2626; color: #ffffff; }"
        )
        cls_btn.clicked.connect(self.close)

        for b in (more_btn, review_btn, min_btn, max_btn, cls_btn):
            tb_lay.addWidget(b)
        main_lay.addWidget(self.top_bar)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(1)
        self.splitter.setStyleSheet("QSplitter::handle { background-color: #222328; }")

        chat_container = QWidget()
        chat_container.setStyleSheet(f"background-color: {COLORS['bg_main']};")
        cc_lay = QVBoxLayout(chat_container)
        cc_lay.setContentsMargins(0, 0, 0, 0)
        cc_lay.setSpacing(0)

        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.chat_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        self.chat_inner = QWidget()
        self.chat_inner.setStyleSheet("background: transparent;")
        inner_wrap = QHBoxLayout(self.chat_inner)
        inner_wrap.setContentsMargins(24, 18, 24, 18)
        inner_wrap.addStretch(1)

        self.messages_col = QVBoxLayout()
        self.messages_col.setSpacing(16)
        self.messages_col.setAlignment(Qt.AlignmentFlag.AlignTop)

        col_host = QWidget()
        col_host.setMaximumWidth(820)
        col_host.setMinimumWidth(520)
        col_host.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        col_host.setLayout(self.messages_col)

        inner_wrap.addWidget(col_host, 10)
        inner_wrap.addStretch(1)
        self.chat_scroll.setWidget(self.chat_inner)
        cc_lay.addWidget(self.chat_scroll, 1)

        # Floating Composer Card
        comp_outer = QHBoxLayout()
        comp_outer.setContentsMargins(24, 6, 24, 16)
        comp_outer.addStretch(1)

        self.composer_card = QFrame()
        self.composer_card.setObjectName("composerCard")
        self.composer_card.setMaximumWidth(820)
        self.composer_card.setMinimumWidth(520)
        self.composer_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.composer_card.setStyleSheet(
            "QFrame#composerCard { background-color: #1e1f20; border: 1px solid #303238; border-radius: 16px; }"
        )
        comp_lay = QVBoxLayout(self.composer_card)
        comp_lay.setContentsMargins(14, 8, 12, 8)
        comp_lay.setSpacing(4)

        self.attach_badge = QLabel("")
        self.attach_badge.setVisible(False)
        self.attach_badge.setStyleSheet(
            "background-color: #262930; color: #93c5fd; border-radius: 6px; padding: 3px 8px; font-size: 11.5px;"
        )
        comp_lay.addWidget(self.attach_badge, 0, Qt.AlignmentFlag.AlignLeft)

        self.composer_input = ComposerInput()
        self.composer_input.setPlaceholderText(self._t("composer_placeholder"))
        self.composer_input.send_requested.connect(self._on_send_clicked)
        comp_lay.addWidget(self.composer_input)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        pill_css = (
            "QPushButton { background: transparent; border: none; color: #b4b9c4; border-radius: 8px; padding: 4px 8px; font-size: 12.5px; }"
            "QPushButton:hover { background-color: #2a2c32; color: #ffffff; }"
        )
        self.plus_btn = QPushButton("＋")
        self.plus_btn.setFixedSize(28, 28)
        self.plus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.plus_btn.setStyleSheet(pill_css)
        self.plus_btn.clicked.connect(self._show_attach_menu)

        self.model_pill_btn = QPushButton("deepseek-chat ⌄")
        self.model_pill_btn.setIcon(make_sparkle_icon(14, "#60a5fa"))
        self.model_pill_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_pill_btn.setStyleSheet(pill_css)
        self.model_pill_btn.clicked.connect(self._show_model_switcher)

        self.mode_pill_btn = QPushButton("🛡 Turbo ⌄")
        self.mode_pill_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode_pill_btn.setStyleSheet(pill_css)
        self.mode_pill_btn.clicked.connect(self._show_mode_switcher)

        self.send_btn = QPushButton("→")
        self.send_btn.setFixedSize(32, 32)
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.setStyleSheet(
            "QPushButton { background-color: #2563eb; color: #ffffff; border: none; border-radius: 16px; font-size: 16px; font-weight: 700; }"
            "QPushButton:hover { background-color: #1d4ed8; }"
        )
        self.send_btn.clicked.connect(self._on_send_clicked)

        bar.addWidget(self.plus_btn)
        bar.addWidget(self.model_pill_btn)
        bar.addStretch()
        bar.addWidget(self.mode_pill_btn)
        bar.addWidget(self.send_btn)
        comp_lay.addLayout(bar)

        comp_outer.addWidget(self.composer_card, 10)
        comp_outer.addStretch(1)
        cc_lay.addLayout(comp_outer)

        self.inspector_panel = QFrame()
        self.inspector_panel.setFixedWidth(360)
        self.inspector_panel.setVisible(False)
        self.inspector_panel.setStyleSheet("QFrame { background-color: #18181a; border-left: 1px solid #24262c; }")
        insp_lay = QVBoxLayout(self.inspector_panel)
        insp_lay.setContentsMargins(14, 12, 14, 12)
        insp_hdr = QLabel("Inspector & Diff Review")
        insp_hdr.setStyleSheet("font-size: 13px; font-weight: 600; color: #eceef2;")
        self.inspector_log = QTextBrowser()
        self.inspector_log.setStyleSheet(
            "QTextBrowser { background-color: #131314; border: 1px solid #26282e; border-radius: 8px; "
            "padding: 8px; color: #a1a7b3; font-family: Consolas, monospace; font-size: 12px; }"
        )
        insp_lay.addWidget(insp_hdr)
        insp_lay.addWidget(self.inspector_log, 1)

        self.splitter.addWidget(chat_container)
        self.splitter.addWidget(self.inspector_panel)
        main_lay.addWidget(self.splitter, 1)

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
        vis = not self.sidebar.isVisible()
        self.sidebar.setVisible(vis)
        self.expand_sb_btn.setVisible(not vis)
        self.config.sidebar_collapsed = not vis
        save_config(self.config)

    def _toggle_inspector(self) -> None:
        self.inspector_panel.setVisible(not self.inspector_panel.isVisible())

    def _toggle_conv_search(self) -> None:
        vis = not self.conv_search_edit.isVisible()
        self.conv_search_edit.setVisible(vis)
        if vis:
            self.conv_search_edit.setFocus()
        else:
            self.conv_search_edit.clear()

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
                    self._add_user_bubble(m["content"])
                elif m["role"] == "assistant":
                    self._add_assistant_block(m["content"], reasoning=m.get("reasoning", ""), changed_files=m.get("changed_files") or None)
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
        proj = Path(self.config.workspace_dir).name if self.config.workspace_dir else "Antigravity Workspace"
        self.breadcrumb_lbl.setText(f"{proj}  /  {conv_title}  ☁")

    def _clear_chat_widgets(self) -> None:
        while self.messages_col.count():
            w = self.messages_col.takeAt(0).widget()
            if w is not None:
                w.deleteLater()

    def _show_welcome_card(self) -> None:
        card = QFrame()
        card.setStyleSheet("QFrame { background: transparent; border: none; padding: 36px 12px; }")
        lay = QVBoxLayout(card)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(make_antigravity_logo(48).pixmap(48, 48))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel(self._t("welcome_title"))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 22px; font-weight: 700; color: #eceef2;")
        sub = QLabel(self._t("welcome_sub"))
        sub.setWordWrap(True)
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setMaximumWidth(560)
        sub.setStyleSheet("font-size: 13px; color: #8b919e;")
        lay.addWidget(logo)
        lay.addWidget(title)
        lay.addWidget(sub)
        self.messages_col.addWidget(card)

    def _add_user_bubble(self, text: str) -> None:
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
            "QLabel { background-color: #24262b; border: 1px solid #30323a; border-radius: 14px; "
            "padding: 10px 15px; color: #eceef2; font-size: 13.5px; }"
        )
        hl.addWidget(bubble)
        self.messages_col.addWidget(wrap)
        self._scroll_to_bottom()

    def _add_assistant_block(
        self,
        text: str,
        reasoning: str = "",
        changed_files: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        vl = QVBoxLayout(container)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(10)

        if reasoning:
            r_btn = QPushButton("💭 Thought Process ⌄")
            r_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            r_btn.setStyleSheet(
                "QPushButton { background: #18191c; border: 1px solid #282a30; border-radius: 7px; "
                "color: #9ca3af; font-size: 12px; padding: 5px 10px; text-align: left; }"
            )
            r_box = QLabel(reasoning)
            r_box.setWordWrap(True)
            r_box.setVisible(False)
            r_box.setStyleSheet("color: #8b919e; font-size: 12px; padding: 6px 10px; background: #151619; border-radius: 6px;")
            r_btn.clicked.connect(lambda: r_box.setVisible(not r_box.isVisible()))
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

        self.messages_col.addWidget(container)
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
        self._live_status_label = QLabel("✦ Thinking...")
        self._live_status_label.setStyleSheet("color: #93c5fd; font-size: 12.5px; padding: 6px 2px;")
        self.messages_col.addWidget(self._live_status_label)
        self._scroll_to_bottom()

        img_b64 = self._pending_image_b64
        self._pending_image_b64 = None
        self.attach_badge.setVisible(False)

        sigs = _TurnSignals(self)
        sigs.status.connect(lambda st: self._live_status_label.setText(f"✦ {st}...") if self._live_status_label else None)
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
        if self._live_status_label is not None:
            self._live_status_label.deleteLater()
            self._live_status_label = None
        self._is_running = False
        self.send_btn.setText("→")
        self._history.append({"role": "user", "content": user_text})
        self._history.append({"role": "assistant", "content": reply})
        self.store.append_message(self._active_session_id, "assistant", reply, reasoning=reasoning, changed_files=changed_files)
        self._add_assistant_block(reply, reasoning=reasoning, changed_files=changed_files or None)
        self._refresh_sessions_list()
        if self._queued_prompts:
            self._execute_prompt(self._queued_prompts.pop(0))

    def _on_turn_error(self, err: str) -> None:
        if self._live_status_label is not None:
            self._live_status_label.deleteLater()
            self._live_status_label = None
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
        chosen = menu.exec(self.model_pill_btn.mapToGlobal(QPoint(0, -210)))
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
        chosen = menu.exec(self.mode_pill_btn.mapToGlobal(QPoint(0, -90)))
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
        chosen = menu.exec(self.plus_btn.mapToGlobal(QPoint(0, -70)))
        if chosen == act_img:
            path, _ = QFileDialog.getOpenFileName(self, "Attach Image", "", "Images (*.png *.jpg *.jpeg *.webp)")
            if path:
                self._pending_image_b64 = base64.b64encode(Path(path).read_bytes()).decode("ascii")
                self.attach_badge.setText(f"📎 {Path(path).name}")
                self.attach_badge.setVisible(True)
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
        a_set = menu.addAction("⚙ Settings")
        chosen = menu.exec(self.logo_btn.mapToGlobal(QPoint(0, 32)))
        if chosen == a_ws:
            d = QFileDialog.getExistingDirectory(self, "Workspace Folder", self.config.workspace_dir or "")
            if d:
                self.config.workspace_dir = d
                save_config(self.config)
                self._update_breadcrumb(self._t("new_chat"))
        elif chosen == a_set:
            self.open_settings("general")

    def _show_more_menu(self) -> None:
        menu = QMenu(self)
        a_exp = menu.addAction("Export Conversation (.md)")
        a_clr = menu.addAction("New Conversation")
        chosen = menu.exec(self.top_bar.mapToGlobal(QPoint(self.top_bar.width() - 180, 42)))
        if chosen == a_exp:
            md = self.store.export_markdown(self._active_session_id)
            path, _ = QFileDialog.getSaveFileName(self, "Export", "conversation.md", "Markdown (*.md)")
            if path:
                Path(path).write_text(md, encoding="utf-8")
        elif chosen == a_clr:
            self.new_conversation()

    def _open_automations_dialog(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle(self._t("automations"))
        dlg.resize(500, 360)
        lay = QVBoxLayout(dlg)
        jobs = self.scheduler.list_jobs()
        txt = QTextBrowser()
        txt.setPlainText(
            "\n".join(f"• {j.name} (every {j.interval_sec}s): {j.prompt}" for j in jobs)
            if jobs
            else "No scheduled automations yet."
        )
        lay.addWidget(txt)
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
            sw = ToggleSwitch(pid not in self.config.disabled_plugins)
            sw.toggled.connect(lambda v, p=pid: self._toggle_plugin(p, v))
            row.addWidget(sw)
            lay.addLayout(row)
        lay.addStretch()
        dlg.exec()

    def _toggle_plugin(self, pid: str, enabled: bool) -> None:
        if enabled and pid in self.config.disabled_plugins:
            self.config.disabled_plugins.remove(pid)
        elif not enabled and pid not in self.config.disabled_plugins:
            self.config.disabled_plugins.append(pid)
        save_config(self.config)

    def _open_review_dialog(self, files: List[Dict[str, Any]]) -> None:
        self.inspector_panel.setVisible(True)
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
