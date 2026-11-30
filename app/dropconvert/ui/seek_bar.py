"""영상 편집 창의 재생 위치 막대: 지금 어디를 재생 중인지 한눈에 보이게 한다(동영상 플레이어의 진행 막대).

재생한 부분은 강조색으로 채우고, 지금 위치에 둥근 손잡이와 시간 말풍선을 그린다. 아래에는 시간 눈금.
누르거나 끌면 그 위치로 이동(seek_requested), 마우스를 올리면 그 지점의 시간을 미리 보여 준다.
고른 조각(남길 구간)은 막대 뒤에 옅게 깔아 어디가 남는지도 함께 보인다.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..i18n import tr
from .theme import ACCENT, ACCENT_SOFT, HAIRLINE, HIGHLIGHT, ON_ACCENT, SECONDARY, ui_font

_PAD = 16            # 양끝 여백(손잡이가 잘리지 않게)
_BUBBLE_H = 24       # 위쪽 시간 말풍선
_BAR_Y = 38          # 막대 가운데 높이
_BAR_H = 8
_KNOB_R = 9
_TICK_TOP = _BAR_Y + 14
_HEIGHT = _TICK_TOP + 22
_STEP_MS, _BIG_STEP_MS = 1000, 5000
_TICK_STEPS_S = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600)  # 눈금 간격 후보(초)
_MIN_TICK_PX = 70    # 눈금 글자가 겹치지 않을 최소 간격


def tick_step_ms(duration_ms: int, width_px: int) -> int:
    """막대 폭에 맞는 눈금 간격(ms): 글자가 겹치지 않는 가장 촘촘한 간격."""
    if duration_ms <= 0 or width_px <= 0:
        return 0
    for step in _TICK_STEPS_S:
        if width_px * step * 1000 / duration_ms >= _MIN_TICK_PX:
            return step * 1000
    return _TICK_STEPS_S[-1] * 1000


def _short(ms: int) -> str:
    s = ms // 1000
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


class SeekBar(QWidget):
    seek_requested = Signal(int)

    def __init__(self, fmt: Callable[[int], str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fmt = fmt  # 말풍선 시간 표시(예: 01:05.3)
        self.setMinimumHeight(_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(tr("재생 위치"))
        self._duration = 0
        self._pos = 0
        self._keep = (0, 0)
        self._hover: int | None = None
        self._dragging = False

    def sizeHint(self) -> QSize:
        return QSize(480, _HEIGHT)

    # ---- 값 ----
    def set_duration(self, ms: int) -> None:
        self._duration = max(0, ms)
        self._pos = min(self._pos, self._duration)
        self.update()

    def set_position(self, ms: int) -> None:
        self._pos = max(0, min(ms, self._duration))
        self.setAccessibleDescription(self._fmt(self._pos))
        self.update()

    def set_keep(self, start: int, end: int) -> None:
        self._keep = (start, end)
        self.update()

    def position(self) -> int:
        return self._pos

    # ---- 좌표 ----
    def _x(self, ms: int) -> float:
        width = self.width() - 2 * _PAD
        return _PAD + (width * ms / self._duration if self._duration else 0)

    def _ms(self, x: float) -> int:
        width = max(1, self.width() - 2 * _PAD)
        return int(round(max(0.0, min(1.0, (x - _PAD) / width)) * self._duration))

    # ---- 그리기 ----
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bar = QRectF(_PAD, _BAR_Y - _BAR_H / 2, self.width() - 2 * _PAD, _BAR_H)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(HAIRLINE))
        p.drawRoundedRect(bar, _BAR_H / 2, _BAR_H / 2)
        if self._duration:
            start, end = self._keep
            if end > start:  # 고른 조각(남길 구간)을 옅게
                p.setBrush(QColor(ACCENT_SOFT))
                p.drawRect(QRectF(QPointF(self._x(start), bar.top()), QPointF(self._x(end), bar.bottom())))
            x = self._x(self._pos)
            p.setBrush(QColor(ACCENT))
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), x - bar.left(), bar.height()), _BAR_H / 2, _BAR_H / 2)
            self._paint_ticks(p, bar)
            if self._hover is not None and not self._dragging:
                hx = self._x(self._hover)
                p.setPen(QPen(QColor(SECONDARY), 1, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(hx, bar.top() - 4), QPointF(hx, bar.bottom() + 4))
                self._paint_bubble(p, hx, self._fmt(self._hover), QColor(SECONDARY))
            p.setPen(QPen(QColor(ACCENT), 3))  # 손잡이: 노랑 + 주색 테두리
            p.setBrush(QColor(HIGHLIGHT))
            p.drawEllipse(QPointF(x, _BAR_Y), _KNOB_R, _KNOB_R)
            if self._hover is None or self._dragging:
                self._paint_bubble(p, x, self._fmt(self._pos), QColor(ACCENT))
        if self.hasFocus():
            p.setPen(QPen(QColor(HIGHLIGHT), 1.5, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
        p.end()

    def _paint_bubble(self, p: QPainter, x: float, text: str, color: QColor) -> None:
        p.setFont(ui_font(12, QFont.Weight.DemiBold))
        w = p.fontMetrics().horizontalAdvance(text) + 16
        left = max(2.0, min(x - w / 2, self.width() - w - 2))
        box = QRectF(left, 2, w, _BUBBLE_H - 4)
        path = QPainterPath()
        path.addRoundedRect(box, 8, 8)
        tail = min(max(x, box.left() + 8), box.right() - 8)
        path.moveTo(tail - 5, box.bottom())
        path.lineTo(tail, box.bottom() + 5)
        path.lineTo(tail + 5, box.bottom())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPath(path.simplified())
        p.setPen(QColor(ON_ACCENT))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _paint_ticks(self, p: QPainter, bar: QRectF) -> None:
        step = tick_step_ms(self._duration, int(bar.width()))
        if not step:
            return
        p.setFont(ui_font(11))
        ms = 0
        while ms <= self._duration:
            x = self._x(ms)
            p.setPen(QPen(QColor(HAIRLINE), 1))
            p.drawLine(QPointF(x, bar.bottom() + 3), QPointF(x, _TICK_TOP))
            p.setPen(QColor(SECONDARY))
            label = _short(ms)
            w = p.fontMetrics().horizontalAdvance(label)
            p.drawText(QPointF(max(0.0, min(x - w / 2, self.width() - w)), _TICK_TOP + 14), label)
            ms += step

    # ---- 마우스·키 ----
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self._duration:
            self._dragging = True
            self._seek(e.position().x())

    def mouseMoveEvent(self, e):
        if not self._duration:
            return
        if self._dragging:
            self._seek(e.position().x())
        else:
            self._hover = self._ms(e.position().x())
            self.update()

    def mouseReleaseEvent(self, e):
        self._dragging = False

    def leaveEvent(self, e):
        self._hover = None
        self.update()

    def _seek(self, x: float) -> None:
        self.set_position(self._ms(x))
        self.seek_requested.emit(self._pos)

    def keyPressEvent(self, e):
        step = _BIG_STEP_MS if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else _STEP_MS
        if e.key() == Qt.Key.Key_Left:
            self.seek_requested.emit(max(0, self._pos - step))
        elif e.key() == Qt.Key.Key_Right:
            self.seek_requested.emit(min(self._duration, self._pos + step))
        elif e.key() == Qt.Key.Key_Home:
            self.seek_requested.emit(0)
        elif e.key() == Qt.Key.Key_End:
            self.seek_requested.emit(self._duration)
        else:
            super().keyPressEvent(e)
