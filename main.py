"""Entry point for Antigravity Desktop (DeepSeek / Ollama / Multi-API)."""

from __future__ import annotations

import sys
from pathlib import Path


def _resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def main() -> int:
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from antigravity_app.main_window import AntigravityMainWindow

    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Antigravity.DeepSeek.Desktop.1")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("Antigravity")
    app.setOrganizationName("AntigravityDesktop")

    icon_path = _resource_path("assets/antigravity.ico")
    if not icon_path.exists():
        icon_path = _resource_path("assets/antigravity.png")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    window = AntigravityMainWindow(icon_path=icon_path if icon_path.exists() else None)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
