"""Comprehensive 60fps UI animation engine for NONGRAVITY.

Every hover, click, press, toggle, tab switch, drawer slide, card expand,
focus glow, message entry, and loading pulse is smoothly animated using
Qt's QPropertyAnimation, QVariantAnimation, and custom QPainter easing.
"""

from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Property,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QPushButton,
    QStackedWidget,
    QWidget,
)


def lerp_color(c1: QColor, c2: QColor, t: float) -> QColor:
    """Smoothly interpolate between two QColors."""
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        int(c1.red() + (c2.red() - c1.red()) * t),
        int(c1.green() + (c2.green() - c1.green()) * t),
        int(c1.blue() + (c2.blue() - c1.blue()) * t),
        int(c1.alpha() + (c2.alpha() - c1.alpha()) * t),
    )


def animate_opacity(
    widget: QWidget,
    start: float = 0.0,
    end: float = 1.0,
    duration: int = 240,
    easing: QEasingCurve.Type = QEasingCurve.Type.OutCubic,
    on_finished=None,
) -> QPropertyAnimation:
    """Fade a widget in or out using QGraphicsOpacityEffect."""
    effect = widget.graphicsEffect()
    if not isinstance(effect, QGraphicsOpacityEffect):
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
    effect.setOpacity(start)
    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration)
    anim.setStartValue(start)
    anim.setEndValue(end)
    anim.setEasingCurve(easing)
    if on_finished is not None:
        anim.finished.connect(on_finished)
    anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
    return anim


def animate_max_width(
    widget: QWidget,
    start: int,
    end: int,
    duration: int = 260,
    easing: QEasingCurve.Type = QEasingCurve.Type.OutCubic,
    on_finished=None,
) -> QPropertyAnimation:
    """Smoothly animate a panel's maximumWidth (great for sidebar & drawers)."""
    anim = QPropertyAnimation(widget, b"maximumWidth", widget)
    anim.setDuration(duration)
    anim.setStartValue(start)
    anim.setEndValue(end)
    anim.setEasingCurve(easing)
    if on_finished is not None:
        anim.finished.connect(on_finished)
    anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
    return anim


def animate_max_height(
    widget: QWidget,
    start: int,
    end: int,
    duration: int = 260,
    easing: QEasingCurve.Type = QEasingCurve.Type.OutCubic,
    on_finished=None,
) -> QPropertyAnimation:
    """Smoothly animate a collapsible section's maximumHeight."""
    anim = QPropertyAnimation(widget, b"maximumHeight", widget)
    anim.setDuration(duration)
    anim.setStartValue(start)
    anim.setEndValue(end)
    anim.setEasingCurve(easing)
    if on_finished is not None:
        anim.finished.connect(on_finished)
    anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
    return anim


def animate_window_fade_in(window: QWidget, duration: int = 280) -> QPropertyAnimation:
    """Fade an entire top-level window or dialog in smoothly."""
    window.setWindowOpacity(0.0)
    anim = QPropertyAnimation(window, b"windowOpacity", window)
    anim.setDuration(duration)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
    return anim


class AnimatedButton(QPushButton):
    """Rounded button with smooth hover fill, border glow, press bounce, and click ripple."""

    def __init__(
        self,
        text: str = "",
        parent: Optional[QWidget] = None,
        *,
        radius: int = 10,
        bg: str = "#00000000",
        bg_hover: str = "#26282e",
        bg_press: str = "#31343d",
        fg: str = "#d1d5db",
        fg_hover: str = "#ffffff",
        border: str = "#00000000",
        border_hover: str = "#00000000",
        ripple_color: str = "#60a5fa",
        align_left: bool = False,
        padding_x: int = 10,
        padding_y: int = 6,
    ) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._radius = radius
        self._bg = QColor(bg)
        self._bg_hover = QColor(bg_hover)
        self._bg_press = QColor(bg_press)
        self._fg = QColor(fg)
        self._fg_hover = QColor(fg_hover)
        self._border = QColor(border)
        self._border_hover = QColor(border_hover)
        self._ripple_color = QColor(ripple_color)
        self._align_left = align_left
        self._pad_x = padding_x
        self._pad_y = padding_y
        self._active = False

        self._hover_t = 0.0
        self._press_t = 0.0
        self._ripple_t = 0.0
        self._ripple_pos = QPointF(0, 0)
        self._ripple_active = False

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(170)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_val)

        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(110)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._press_anim.valueChanged.connect(self._on_press_val)

        self._ripple_anim = QVariantAnimation(self)
        self._ripple_anim.setDuration(420)
        self._ripple_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._ripple_anim.valueChanged.connect(self._on_ripple_val)
        self._ripple_anim.finished.connect(self._on_ripple_done)

        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def set_colors(
        self,
        bg: Optional[str] = None,
        bg_hover: Optional[str] = None,
        fg: Optional[str] = None,
        fg_hover: Optional[str] = None,
        border: Optional[str] = None,
        border_hover: Optional[str] = None,
    ) -> None:
        if bg is not None:
            self._bg = QColor(bg)
        if bg_hover is not None:
            self._bg_hover = QColor(bg_hover)
        if fg is not None:
            self._fg = QColor(fg)
        if fg_hover is not None:
            self._fg_hover = QColor(fg_hover)
        if border is not None:
            self._border = QColor(border)
        if border_hover is not None:
            self._border_hover = QColor(border_hover)
        self.update()

    def set_active(self, active: bool) -> None:
        self._active = active
        target = 1.0 if active else (1.0 if self.underMouse() else 0.0)
        self._animate_hover(target)

    def _on_hover_val(self, val: float) -> None:
        self._hover_t = float(val)
        self.update()

    def _on_press_val(self, val: float) -> None:
        self._press_t = float(val)
        self.update()

    def _on_ripple_val(self, val: float) -> None:
        self._ripple_t = float(val)
        self.update()

    def _on_ripple_done(self) -> None:
        self._ripple_active = False
        self.update()

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def _animate_press(self, target: float) -> None:
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press_t)
        self._press_anim.setEndValue(target)
        self._press_anim.start()

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        if not self._active:
            self._animate_hover(0.0)
        self._animate_press(0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        self._animate_press(1.0)
        self._ripple_pos = event.position()
        self._ripple_active = True
        self._ripple_anim.stop()
        self._ripple_anim.setStartValue(0.0)
        self._ripple_anim.setEndValue(1.0)
        self._ripple_anim.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        self._animate_press(0.0)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        # Subtle micro-scale inward on click press
        inset = self._press_t * 1.4
        rect = rect.adjusted(inset, inset, -inset, -inset)

        eff_radius = min(float(self._radius), rect.height() / 2.0)
        path = QPainterPath()
        path.addRoundedRect(rect, eff_radius, eff_radius)

        bg_col = lerp_color(self._bg, self._bg_hover, self._hover_t)
        if self._press_t > 0.01:
            bg_col = lerp_color(bg_col, self._bg_press, self._press_t * 0.85)
        if bg_col.alpha() > 0:
            p.fillPath(path, bg_col)

        # Expanding radial ripple inside rounded clip
        if self._ripple_active:
            p.save()
            p.setClipPath(path)
            max_r = math.hypot(rect.width(), rect.height()) * 0.95
            r = max_r * self._ripple_t
            alpha = int(70 * (1.0 - self._ripple_t))
            rip = QColor(self._ripple_color.red(), self._ripple_color.green(), self._ripple_color.blue(), alpha)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(rip)
            p.drawEllipse(self._ripple_pos, r, r)
            p.restore()

        bd_col = lerp_color(self._border, self._border_hover, self._hover_t)
        if bd_col.alpha() > 0:
            p.setPen(QPen(bd_col, 1.0))
            p.drawPath(path)

        # Draw icon + text cleanly
        fg_col = lerp_color(self._fg, self._fg_hover, self._hover_t)
        p.setPen(fg_col)
        p.setFont(self.font())

        x_offset = rect.left() + self._pad_x
        if not self.icon().isNull():
            isz = self.iconSize()
            iw = max(14, isz.width())
            ih = max(14, isz.height())
            if self.text():
                iy = rect.center().y() - ih / 2.0
                ix = x_offset if self._align_left else max(rect.left() + 8, rect.center().x() - (iw + 6 + p.fontMetrics().horizontalAdvance(self.text())) / 2.0)
                self.icon().paint(p, int(ix), int(iy), iw, ih)
                x_offset = ix + iw + 7
            else:
                self.icon().paint(p, int(rect.center().x() - iw / 2.0), int(rect.center().y() - ih / 2.0), iw, ih)
                p.end()
                return

        if self.text():
            if self._align_left:
                text_rect = QRectF(x_offset, rect.top(), rect.right() - x_offset - self._pad_x, rect.height())
                p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
            else:
                if not self.icon().isNull():
                    text_rect = QRectF(x_offset, rect.top(), rect.right() - x_offset - 6, rect.height())
                    p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
                else:
                    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())
        p.end()


class AnimatedToggleSwitch(QCheckBox):
    """Smoothly sliding pill toggle switch with track color interpolation and spring knob."""

    def __init__(self, checked: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 26)
        self._pos = 1.0 if checked else 0.0
        self._hover = 0.0

        self._pos_anim = QVariantAnimation(self)
        self._pos_anim.setDuration(220)
        self._pos_anim.setEasingCurve(QEasingCurve.Type.OutBack)
        self._pos_anim.valueChanged.connect(self._set_pos)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.valueChanged.connect(self._set_hover)

        self.toggled.connect(self._on_toggled)

    def _set_pos(self, val: float) -> None:
        self._pos = float(val)
        self.update()

    def _set_hover(self, val: float) -> None:
        self._hover = float(val)
        self.update()

    def _on_toggled(self, checked: bool) -> None:
        self._pos_anim.stop()
        self._pos_anim.setStartValue(self._pos)
        self._pos_anim.setEndValue(1.0 if checked else 0.0)
        self._pos_anim.start()

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = max(0.0, min(1.0, self._pos))
        off_col = lerp_color(QColor("#393c44"), QColor("#4a4e59"), self._hover)
        on_col = lerp_color(QColor("#2563eb"), QColor("#3b82f6"), self._hover)
        track_col = lerp_color(off_col, on_col, t)

        p.setPen(Qt.PenStyle.NoPen)
        if t > 0.1 and self._hover > 0.01:
            glow = QColor(59, 130, 246, int(65 * t * self._hover))
            p.setBrush(glow)
            p.drawRoundedRect(0, 0, self.width(), self.height(), 13, 13)

        p.setBrush(track_col)
        p.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, 12, 12)

        knob_d = 18.0
        knob_x = 4.0 + self._pos * (self.width() - knob_d - 8.0)
        knob_x = max(2.5, min(float(self.width() - knob_d - 2.5), knob_x))
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QRectF(knob_x, 4.0, knob_d, knob_d))
        p.end()


class AnimatedSegmentedToggle(QFrame):
    """Two-option pill segmented control with a smoothly sliding active pill."""

    changed = Signal(int)

    def __init__(self, opt0: str, opt1: str, active_idx: int = 0, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._idx = 0 if active_idx == 0 else 1
        self._slide = float(self._idx)
        self.setFixedHeight(34)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_slide)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 3, 4, 3)
        lay.setSpacing(2)

        self.btn0 = QPushButton(opt0)
        self.btn1 = QPushButton(opt1)
        for i, b in enumerate((self.btn0, self.btn1)):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(28)
            b.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0 14px; font-size: 12px; font-weight: 600; color: #cbd5e1; }")
            b.clicked.connect(lambda _=False, idx=i: self.set_index(idx, emit=True))
            lay.addWidget(b, 1)
        self._update_text_colors()

    def _on_slide(self, val: float) -> None:
        self._slide = float(val)
        self.update()

    def set_index(self, idx: int, emit: bool = False) -> None:
        target = 0 if idx == 0 else 1
        self._idx = target
        self._anim.stop()
        self._anim.setStartValue(self._slide)
        self._anim.setEndValue(float(target))
        self._anim.start()
        self._update_text_colors()
        if emit:
            self.changed.emit(self._idx)

    def _update_text_colors(self) -> None:
        self.btn0.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; padding: 0 14px; font-size: 12px; font-weight: 600; color: {'#ffffff' if self._idx == 0 else '#8b919e'}; }}"
        )
        self.btn1.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; padding: 0 14px; font-size: 12px; font-weight: 600; color: {'#ffffff' if self._idx == 1 else '#8b919e'}; }}"
        )

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setBrush(QColor("#141518"))
        p.setPen(QPen(QColor("#2c2f37"), 1.0))
        p.drawRoundedRect(outer, outer.height() / 2.0, outer.height() / 2.0)

        half_w = (outer.width() - 8.0) / 2.0
        pill_x = outer.left() + 4.0 + self._slide * half_w
        pill_rect = QRectF(pill_x, outer.top() + 3.5, half_w, outer.height() - 7.0)
        p.setPen(QPen(QColor("#3c404a"), 1.0))
        p.setBrush(QColor("#2d3038"))
        p.drawRoundedRect(pill_rect, pill_rect.height() / 2.0, pill_rect.height() / 2.0)
        p.end()


class AnimatedCard(QFrame):
    """Generously rounded card with animated hover border glow and optional blue selection."""

    clicked = Signal()

    def __init__(self, radius: int = 16, selectable: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._radius = radius
        self._selectable = selectable
        self._selected = False
        self._hover_t = 0.0
        self._sel_t = 0.0
        self._press_t = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if selectable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(180)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(lambda v: (setattr(self, "_hover_t", float(v)), self.update()))

        self._sel_anim = QVariantAnimation(self)
        self._sel_anim.setDuration(240)
        self._sel_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._sel_anim.valueChanged.connect(lambda v: (setattr(self, "_sel_t", float(v)), self.update()))

        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(110)
        self._press_anim.valueChanged.connect(lambda v: (setattr(self, "_press_t", float(v)), self.update()))

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self._sel_anim.stop()
        self._sel_anim.setStartValue(self._sel_t)
        self._sel_anim.setEndValue(1.0 if selected else 0.0)
        self._sel_anim.start()

    def set_focus_glow(self, focused: bool) -> None:
        self._sel_anim.stop()
        self._sel_anim.setStartValue(self._sel_t)
        self._sel_anim.setEndValue(1.0 if focused else 0.0)
        self._sel_anim.start()

    def enterEvent(self, event) -> None:  # type: ignore[override]
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if self._selectable:
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(1.0)
            self._press_anim.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if self._selectable:
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(0.0)
            self._press_anim.start()
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        inset = 1.0 + self._press_t * 1.4
        rect = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)

        base_bg = QColor("#18191d")
        hover_bg = QColor("#1e2026")
        sel_bg = QColor(37, 99, 235, 22)
        bg = lerp_color(base_bg, hover_bg, self._hover_t)
        if self._sel_t > 0.01:
            bg = lerp_color(bg, sel_bg, self._sel_t)

        base_bd = QColor("#2a2c33")
        hover_bd = QColor("#3e424e")
        sel_bd = QColor("#3b82f6")
        bd = lerp_color(base_bd, hover_bd, self._hover_t)
        if self._sel_t > 0.01:
            bd = lerp_color(bd, sel_bd, self._sel_t)

        # Soft outer focus halo when active
        if self._sel_t > 0.05:
            halo = QColor(59, 130, 246, int(38 * self._sel_t))
            p.setPen(QPen(halo, 3.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5), self._radius + 1, self._radius + 1)

        p.setPen(QPen(bd, 1.3 if self._sel_t > 0.3 else 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(rect, self._radius, self._radius)
        p.end()


class BreathingThinkingOrb(QWidget):
    """Animated breathing sparkle + shimmering label while the AI thinks."""

    def __init__(self, text: str = "Thinking...", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._text = text
        self._phase = 0.0
        self.setFixedHeight(32)
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_text(self, text: str) -> None:
        self._text = text
        self.update()

    def stop(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.09) % (math.pi * 2.0)
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        pulse = 0.5 + 0.5 * math.sin(self._phase)
        cx, cy = 14.0, self.height() / 2.0

        # Glowing outer halo
        halo = QRadialGradient(QPointF(cx, cy), 12.0 + pulse * 4.0)
        halo.setColorAt(0.0, QColor(96, 165, 250, int(130 + 90 * pulse)))
        halo.setColorAt(1.0, QColor(96, 165, 250, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), 13.0, 13.0)

        # Rotating 4-point sparkle
        p.save()
        p.translate(cx, cy)
        p.rotate(self._phase * 28.0)
        r = 6.5 + pulse * 2.2
        ir = 2.0
        sp = QPainterPath()
        sp.moveTo(0, -r)
        sp.quadTo(ir * 0.3, -ir * 0.3, r, 0)
        sp.quadTo(ir * 0.3, ir * 0.3, 0, r)
        sp.quadTo(-ir * 0.3, ir * 0.3, -r, 0)
        sp.quadTo(-ir * 0.3, -ir * 0.3, 0, -r)
        p.setBrush(lerp_color(QColor("#93c5fd"), QColor("#c4b5fd"), pulse))
        p.drawPath(sp)
        p.restore()

        # Shimmering gradient text
        grad = QLinearGradient(34, 0, 260, 0)
        shift = 0.5 + 0.5 * math.sin(self._phase * 1.1)
        grad.setColorAt(0.0, QColor("#8b919e"))
        grad.setColorAt(max(0.05, min(0.95, shift)), QColor("#e5e7eb"))
        grad.setColorAt(1.0, QColor("#8b919e"))
        p.setPen(QPen(grad, 1.0))
        p.drawText(QRectF(32, 0, self.width() - 36, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._text)
        p.end()


class AnimatedDotRail(QWidget):
    """Left-edge conversation timeline dots (matching screenshot 171447.png) with hover & click."""

    dot_clicked = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._count = 0
        self._active = -1
        self._hover_idx = -1
        self.setFixedWidth(22)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_dots(self, count: int, active: int = -1) -> None:
        self._count = max(0, count)
        self._active = active
        self.setVisible(self._count > 0)
        self.update()

    def _dot_positions(self) -> list[QPointF]:
        if self._count <= 0:
            return []
        spacing = 14.0
        total_h = (self._count - 1) * spacing
        start_y = (self.height() - total_h) / 2.0
        return [QPointF(self.width() / 2.0, start_y + i * spacing) for i in range(self._count)]

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        pos = event.position()
        best = -1
        for i, pt in enumerate(self._dot_positions()):
            if abs(pos.y() - pt.y()) < 7:
                best = i
                break
        if best != self._hover_idx:
            self._hover_idx = best
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # type: ignore[override]
        self._hover_idx = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if 0 <= self._hover_idx < self._count:
            self._active = self._hover_idx
            self.dot_clicked.emit(self._hover_idx)
            self.update()
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for i, pt in enumerate(self._dot_positions()):
            if i == self._active:
                p.setBrush(QColor("#e5e7eb"))
                p.drawEllipse(pt, 3.6, 3.6)
            elif i == self._hover_idx:
                p.setBrush(QColor("#93c5fd"))
                p.drawEllipse(pt, 3.2, 3.2)
            else:
                p.setBrush(QColor("#43464f"))
                p.drawEllipse(pt, 2.2, 2.2)
        p.end()


class FadingStackedWidget(QStackedWidget):
    """QStackedWidget that smoothly cross-fades every page transition."""

    def setCurrentIndex(self, index: int) -> None:  # type: ignore[override]
        if index == self.currentIndex():
            return
        super().setCurrentIndex(index)
        w = self.currentWidget()
        if w is not None:
            animate_opacity(w, start=0.0, end=1.0, duration=210, easing=QEasingCurve.Type.OutCubic)
