"""영상 편집 창의 구간 막대: 남길 구간(시작·끝 손잡이)과 지금 재생 위치를 한 줄에 보여 준다.

손잡이를 끌면 구간이 바뀌고(range_changed), 막대의 다른 곳을 누르거나 끌면 그 위치로 이동한다(seek_requested).
키보드: ←/→ 재생 위치 1초, Shift+←/→ 5초.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..i18n import tr
from .theme import ACCENT, HAIRLINE, HIGHLIGHT, INK, ON_ACCENT

_TRACK_H = 10
_HANDLE_W, _HANDLE_H = 14, 30
_PAD = _HANDLE_W
_GRAB = 12          # 손잡이를 잡는 여유(px)
_STEP_MS, _BIG_STEP_MS = 1000, 5000


class RangeSlider(QWidget):
    range_changed = Signal(int, int)   # 시작, 끝(ms)
    seek_requested = Signal(int)       # 이동할 위치(ms)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(_HANDLE_H + 8)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(tr("남길 구간과 재생 위치"))
        self._duration = 0
        self._start = 0
        self._end = 0
        self._pos = 0
        self._drag: str | None = None   # "start" / "end" / "seek"

    def sizeHint(self) -> QSize:
        return QSize(480, _HANDLE_H + 8)

    # ---- 값 ----
    def set_duration(self, ms: int) -> None:
        self._duration = max(0, ms)
        self._start, self._end, self._pos = 0, self._duration, 0
        self.update()

    def set_range(self, start: int, end: int) -> None:
        self._start = max(0, min(start, self._duration))
        self._end = max(self._start, min(end, self._duration))
        self.update()

    def set_position(self, ms: int) -> None:
        self._pos = max(0, min(ms, self._duration))
        self.update()

    def range(self) -> tuple[int, int]:
        return self._start, self._end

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
        mid = self.height() / 2
        track = QRectF(_PAD, mid - _TRACK_H / 2, self.width() - 2 * _PAD, _TRACK_H)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(HAIRLINE))
        p.drawRoundedRect(track, _TRACK_H / 2, _TRACK_H / 2)
        if self._duration:
            keep = QRectF(QPointF(self._x(self._start), track.top()), QPointF(self._x(self._end), track.bottom()))
            p.setBrush(QColor(HIGHLIGHT))  # 남길 구간: 노란 띠
            p.drawRoundedRect(keep.adjusted(0, -2, 0, 2), _TRACK_H / 2 + 2, _TRACK_H / 2 + 2)
            for ms in (self._start, self._end):
                self._paint_handle(p, self._x(ms), mid)
            x = self._x(self._pos)
            p.setPen(QPen(QColor(INK), 2))
            p.drawLine(QPointF(x, 2), QPointF(x, self.height() - 2))
        if self.hasFocus():
            p.setPen(QPen(QColor(HIGHLIGHT), 1.5, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
        p.end()

    def _paint_handle(self, p: QPainter, x: float, mid: float) -> None:
        r = QRectF(x - _HANDLE_W / 2, mid - _HANDLE_H / 2, _HANDLE_W, _HANDLE_H)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ACCENT))
        p.drawRoundedRect(r, 5, 5)
        p.setPen(QPen(QColor(ON_ACCENT), 1.5))
        p.drawLine(QPointF(x, r.top() + 9), QPointF(x, r.bottom() - 9))

    # ---- 마우스·키 ----
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self._duration:
            return
        x = e.position().x()
        near_start = abs(x - self._x(self._start))
        near_end = abs(x - self._x(self._end))
        if min(near_start, near_end) <= _GRAB:
            # 두 손잡이가 겹치면 누른 쪽이 왼쪽이면 시작, 오른쪽이면 끝
            if near_start == near_end:
                self._drag = "start" if x <= self._x(self._start) else "end"
            else:
                self._drag = "start" if near_start < near_end else "end"
        else:
            self._drag = "seek"
        self._move(x)

    def mouseMoveEvent(self, e):
        if self._drag:
            self._move(e.position().x())

    def mouseReleaseEvent(self, e):
        self._drag = None

    def _move(self, x: float) -> None:
        ms = self._ms(x)
        if self._drag == "start":
            self.set_range(min(ms, self._end), self._end)
            self.range_changed.emit(self._start, self._end)
            self.seek_requested.emit(self._start)
        elif self._drag == "end":
            self.set_range(self._start, max(ms, self._start))
            self.range_changed.emit(self._start, self._end)
            self.seek_requested.emit(self._end)
        else:
            self.set_position(ms)
            self.seek_requested.emit(ms)

    def keyPressEvent(self, e):
        step = _BIG_STEP_MS if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else _STEP_MS
        if e.key() == Qt.Key.Key_Left:
            self.seek_requested.emit(max(0, self._pos - step))
        elif e.key() == Qt.Key.Key_Right:
            self.seek_requested.emit(min(self._duration, self._pos + step))
        else:
            super().keyPressEvent(e)
