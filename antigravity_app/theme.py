"""NONGRAVITY rounded-curved dark theme, vector icons, and bilingual strings."""

from __future__ import annotations

from typing import Dict

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

# Refined NONGRAVITY / Google Antigravity Dark Palette
COLORS: Dict[str, str] = {
    "bg_main": "#131314",
    "bg_sidebar": "#17181b",
    "bg_card": "#1d1e22",
    "bg_card_alt": "#191a1e",
    "bg_hover": "#24262c",
    "bg_active": "#282a31",
    "bg_input": "#1c1d21",
    "border_subtle": "#24262d",
    "border_card": "#2e3038",
    "border_focus": "#3b82f6",
    "accent_blue": "#3b82f6",
    "accent_blue_hover": "#2563eb",
    "accent_blue_bg": "rgba(59, 130, 246, 0.10)",
    "text_primary": "#eceef2",
    "text_secondary": "#a1a7b3",
    "text_muted": "#6e7480",
    "green_diff": "#4ade80",
    "red_diff": "#f87171",
    "purple_avatar": "#8b5cf6",
}

STRINGS: Dict[str, Dict[str, str]] = {
    "zh-TW": {
        "app_name": "NONGRAVITY",
        "new_chat": "新增對話",
        "automations": "自動化",
        "plugins": "外掛程式",
        "unread": "未讀",
        "idle": "閒置",
        "settings": "設定",
        "search_settings": "搜尋設定",
        "preferences": "偏好設定",
        "general": "一般",
        "general_sub": "設定介面版面配置、對話輸入、應用程式行為及工作區預設值。",
        "appearance": "外觀",
        "appearance_sub": "自訂語言、動畫與介面顯示設定。",
        "voice": "語音",
        "voice_sub": "設定語音辨識 (STT) 與語音合成 (TTS) 引擎。",
        "shortcuts": "鍵盤快速鍵",
        "shortcuts_sub": "檢視與設定常用操作快速鍵。",
        "notifications": "通知",
        "notifications_sub": "管理工作完成與系統提示通知。",
        "agent": "代理",
        "models": "模型",
        "models_sub": "連接 DeepSeek API v3 / Reasoner、Ollama 本地模型及所有 OpenAI / Gemini / Claude 相容 API。",
        "rules": "自訂規則",
        "rules_sub": "設定 NONGRAVITY 代理的專屬規則與 MCP 伺服器（參考 Antigravity Customizations）。",
        "usage": "用量",
        "usage_sub": "即時監控 Token 用量、DeepSeek 快取命中率與推論速度。",
        "permissions": "權限",
        "permissions_sub": "控制沙盒權限、檔案修改確認與允許的應用程式。",
        "browser": "瀏覽器",
        "browser_sub": "設定網頁搜尋與網頁內容擷取行為。",
        "system": "系統",
        "exec_env": "執行環境",
        "exec_env_sub": "設定工作區資料夾、Ollama 自動啟動與診斷匯出。",
        "projects": "專案",
        "unassigned_projects": "未歸入專案",
        "surface_layout": "介面版面配置",
        "knowledge_work": "知識工作",
        "knowledge_work_desc": "適合研究、寫作和日常工作的簡化介面。",
        "software_eng": "軟體工程",
        "software_eng_desc": "適合編寫程式碼、使用開發人員工具與管理代理的完整介面。",
        "input_box": "輸入框",
        "queue_messages": "佇列訊息",
        "queue_messages_desc": "設定傳送後續訊息的時機。",
        "queue_opt": "排入佇列",
        "send_now_opt": "立即傳送",
        "send_message": "傳送訊息",
        "send_message_desc": "選擇在對話輸入框中傳送訊息的按鍵。",
        "enter_key": "Enter 鍵",
        "ctrl_enter_key": "Ctrl + Enter 鍵",
        "application": "應用程式",
        "prevent_sleep": "防止休眠",
        "prevent_sleep_desc": "在應用程式執行期間防止電腦進入休眠。",
        "keep_in_tray": "保留在選單列",
        "keep_in_tray_desc": "關閉所有視窗後，仍可從選單列存取應用程式，並讓應用程式在背景繼續執行。",
        "auto_updates": "自動檢查更新",
        "auto_updates_desc": "有新的可用更新時，自動提示您重新啟動應用程式。停用後，您可以從應用程式選單手動檢查更新。",
        "composer_placeholder": "詢問 NONGRAVITY 任何問題，輸入 / 使用指令...",
        "review": "審查",
        "changed_files": "已變更 {n} 個檔案",
        "provider": "API 提供者",
        "api_key": "API 金鑰 (API Key)",
        "base_url": "API 端點網址 (Base URL)",
        "model_name": "模型名稱 (Model)",
        "fetch_models": "取得模型列表",
        "test_conn": "測試連線",
        "save_apply": "儲存並套用",
        "workspace_dir": "工作區資料夾",
        "browse": "瀏覽...",
        "language": "介面語言",
        "user_name": "使用者名稱",
        "user_email": "電子郵件",
        "welcome_title": "NONGRAVITY 已就緒",
        "welcome_sub": "連接 DeepSeek API v3 / R1、Ollama 與所有相容 API。支援檔案讀寫、Diff 審查、終端機與自訂規則。",
        "export_diag": "匯出診斷報告",
    },
    "en": {
        "app_name": "NONGRAVITY",
        "new_chat": "New Conversation",
        "automations": "Automations",
        "plugins": "Plugins",
        "unread": "Unread",
        "idle": "Idle",
        "settings": "Settings",
        "search_settings": "Search settings",
        "preferences": "Preferences",
        "general": "General",
        "general_sub": "Configure surface layout, chat input, application behavior, and workspace defaults.",
        "appearance": "Appearance",
        "appearance_sub": "Customize language, UI animations, and display preferences.",
        "voice": "Voice",
        "voice_sub": "Configure speech-to-text (STT) and text-to-speech (TTS) engines.",
        "shortcuts": "Keyboard Shortcuts",
        "shortcuts_sub": "View and manage keyboard shortcuts.",
        "notifications": "Notifications",
        "notifications_sub": "Manage task completion and system notifications.",
        "agent": "Agent",
        "models": "Models",
        "models_sub": "Connect DeepSeek API v3 / Reasoner, local Ollama models, and any OpenAI / Gemini / Claude compatible API.",
        "rules": "Rules & MCP",
        "rules_sub": "Configure personalized NONGRAVITY agent rules and custom MCP servers.",
        "usage": "Usage",
        "usage_sub": "Monitor token usage, DeepSeek cache hit rate, and inference speed.",
        "permissions": "Permissions",
        "permissions_sub": "Control sandbox policy, file write confirmations, and allowed applications.",
        "browser": "Browser",
        "browser_sub": "Configure web search and webpage fetching behavior.",
        "system": "System",
        "exec_env": "Execution Environment",
        "exec_env_sub": "Configure workspace directory, Ollama auto-start, and diagnostics export.",
        "projects": "Projects",
        "unassigned_projects": "Unassigned Projects",
        "surface_layout": "Surface Layout",
        "knowledge_work": "Knowledge Work",
        "knowledge_work_desc": "Simplified interface for research, writing, and everyday tasks.",
        "software_eng": "Software Engineering",
        "software_eng_desc": "Full interface for coding, developer tools, and managing agents.",
        "input_box": "Input Box",
        "queue_messages": "Queue Messages",
        "queue_messages_desc": "Set when follow-up messages are sent.",
        "queue_opt": "Queue",
        "send_now_opt": "Send immediately",
        "send_message": "Send Message",
        "send_message_desc": "Choose which key sends messages in the chat input.",
        "enter_key": "Enter",
        "ctrl_enter_key": "Ctrl + Enter",
        "application": "Application",
        "prevent_sleep": "Prevent Sleep",
        "prevent_sleep_desc": "Prevent computer from sleeping while the application is running.",
        "keep_in_tray": "Keep in Menu Bar",
        "keep_in_tray_desc": "Keep running in the background and accessible from the system tray after closing windows.",
        "auto_updates": "Auto Check Updates",
        "auto_updates_desc": "Automatically prompt to restart when a new update is available.",
        "composer_placeholder": "Ask NONGRAVITY anything, / for commands...",
        "review": "Review",
        "changed_files": "Changed {n} files",
        "provider": "API Provider",
        "api_key": "API Key",
        "base_url": "Base URL",
        "model_name": "Model Name",
        "fetch_models": "Fetch Models",
        "test_conn": "Test Connection",
        "save_apply": "Save & Apply",
        "workspace_dir": "Workspace Folder",
        "browse": "Browse...",
        "language": "UI Language",
        "user_name": "Display Name",
        "user_email": "Email",
        "welcome_title": "NONGRAVITY is ready",
        "welcome_sub": "Powered by DeepSeek API v3 / R1, Ollama, and any compatible API. Built with smooth animations, diff review, and custom rules.",
        "export_diag": "Export Diagnostics",
    },
}


def tr(lang: str, key: str, **kwargs) -> str:
    table = STRINGS.get(lang, STRINGS["zh-TW"])
    text = table.get(key) or STRINGS["en"].get(key) or key
    return text.format(**kwargs) if kwargs else text


def make_antigravity_logo(size: int = 22) -> QIcon:
    """Draw the sleek rounded NONGRAVITY floating delta mark with gradient."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#f8fafc"))
    grad.setColorAt(1.0, QColor("#93c5fd"))
    pen = QPen(grad, max(2.0, size * 0.12), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    path = QPainterPath()
    path.moveTo(size * 0.18, size * 0.84)
    path.quadTo(size * 0.50, size * 0.06, size * 0.82, size * 0.84)
    p.drawPath(path)

    pen2 = QPen(QColor("#3b82f6"), max(1.6, size * 0.10), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(pen2)
    path2 = QPainterPath()
    path2.moveTo(size * 0.30, size * 0.67)
    path2.quadTo(size * 0.50, size * 0.42, size * 0.70, size * 0.67)
    p.drawPath(path2)
    p.end()
    return QIcon(pm)


def make_sparkle_icon(size: int = 16, color: str = "#60a5fa") -> QIcon:
    """Draw a crisp 4-point sparkle icon."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    cx, cy = size / 2.0, size / 2.0
    r = size * 0.43
    ir = size * 0.14
    path = QPainterPath()
    path.moveTo(cx, cy - r)
    path.quadTo(cx + ir * 0.3, cy - ir * 0.3, cx + r, cy)
    path.quadTo(cx + ir * 0.3, cy + ir * 0.3, cx, cy + r)
    path.quadTo(cx - ir * 0.3, cy + ir * 0.3, cx - r, cy)
    path.quadTo(cx - ir * 0.3, cy - ir * 0.3, cx, cy - r)
    p.drawPath(path)
    p.end()
    return QIcon(pm)


GLOBAL_QSS = f"""
QWidget {{
    background-color: {COLORS['bg_main']};
    color: {COLORS['text_primary']};
    font-family: "Segoe UI", "Microsoft JhengHei UI", "PingFang TC", -apple-system, sans-serif;
    font-size: 13px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 7px;
    margin: 4px 0;
}}
QScrollBar::handle:vertical {{
    background: #30333b;
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: #474b57;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar:horizontal {{
    height: 6px;
    background: transparent;
}}
QScrollBar::handle:horizontal {{
    background: #30333b;
    border-radius: 3px;
}}
QMenu {{
    background-color: #1c1d22;
    border: 1px solid #32353f;
    border-radius: 14px;
    padding: 6px;
    color: {COLORS['text_primary']};
}}
QMenu::item {{
    padding: 7px 14px;
    border-radius: 9px;
}}
QMenu::item:selected {{
    background-color: #2b2e37;
}}
QMenu::separator {{
    height: 1px;
    background: #2a2d36;
    margin: 4px 8px;
}}
QToolTip {{
    background-color: #202228;
    color: {COLORS['text_primary']};
    border: 1px solid #353844;
    border-radius: 10px;
    padding: 5px 10px;
    font-size: 12px;
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background-color: #1c1d22;
    border: 1px solid #32353f;
    border-radius: 12px;
    padding: 4px;
    selection-background-color: #2c2f38;
    outline: none;
}}
"""
