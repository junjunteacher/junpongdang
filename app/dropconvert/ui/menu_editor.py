"""설정 창의 변환 메뉴 편집기: 실제 메뉴와 같은 원 위에서 칸을 끌어 자리를 바꾸고, 오른쪽 '빼 둔 칸'으로 빼거나 다시 넣는다.

칸은 원 위 아홉 자리(menu_layout) 안에서만 움직인다. 겹침은 overlay.seat_positions가 막는다.
마우스로 끌기 외에 '누르고 → 옮길 자리 누르기', 키보드(←/→로 고르고 Enter로 집고 놓기, Delete로 빼기)도 된다.
칸은 자리만 바뀌고 하는 일은 그대로다.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ..i18n import tr
from ..menu_layout import EMPTY, SEATS, hidden, normalize
from . import mascot
from .overlay import (DISC_R, GROUPS, HUB, HUB_R, PILL_H, RING_RADIUS, SEAT_ANGLES, SEAT_RADIUS, SIZE, TRACK_W,
                      paint_pill, pill_width, seat_positions)
from .theme import HIGHLIGHT, MENU, SECONDARY, ui_font

TRAY_W = 170            # 오른쪽 '빼 둔 칸' 상자 폭
TRAY_GAP = 14
ROW_H = PILL_H + 10
TRAY_COL_W = 76         # '빼 둔 칸' 두 줄 사이 간격(가장 넓은 칸 Size 66px + 틈)
EMPTY_W = 46            # 빈자리 점선 칸 폭
SNAP = 34               # 이 거리 안에 놓으면 그 자리로
DRAG_START = 5          # 이만큼 움직이면 끌기로 본다(덜 움직이면 클릭)


class MenuEditor(QWidget):
    changed = Signal()

    def __init__(self, layout: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.layout = normalize(layout)
        self._pick: tuple[str, object] | None = None   # 집은 칸: ("seat", 자리) / ("tray", 칸 키)
        self._press: QPointF | None = None
        self._drag_pos: QPointF | None = None          # 끄는 중인 칸 위치(없으면 끄는 중 아님)
        self._focus = 0                                # 키보드로 고른 대상(0~8 자리, 9~ 빼 둔 칸)
        self.message = ""                              # 안 되는 동작을 했을 때 잠깐 보일 안내
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(self.sizeHint())
        self.setAccessibleName(tr("변환 메뉴 칸 배치"))

    def sizeHint(self) -> QSize:
        return QSize(SIZE + TRAY_GAP + TRAY_W, SIZE)

    # ---- 바깥에서 쓰는 것 ----
    def set_layout(self, layout: list[str]) -> None:
        self.layout = normalize(layout)
        self.message = ""
        self._cancel()
        self.changed.emit()

    def value(self) -> list[str]:
        return list(self.layout)

    # ---- 자리 ----
    def _seat_rect(self, seat: int, positions: dict) -> QRectF:
        key = self.layout[seat]
        angle, radius = positions.get(seat, (SEAT_ANGLES[seat] % 360, SEAT_RADIUS.get(seat, RING_RADIUS)))
        width = pill_width(GROUPS[key]) if key else EMPTY_W
        a = math.radians(angle)
        x, y = SIZE / 2 + radius * math.cos(a), SIZE / 2 + radius * math.sin(a)
        return QRectF(x - width / 2, y - PILL_H / 2, width, PILL_H)

    def _seat_rects(self) -> list[QRectF]:
        positions = seat_positions(self.layout)
        return [self._seat_rect(i, positions) for i in range(SEATS)]

    def _tray_rect(self) -> QRectF:
        return QRectF(SIZE + TRAY_GAP, 0, TRAY_W, SIZE)

    def _tray_items(self) -> list[tuple[str, QRectF]]:
        tray = self._tray_rect()
        items = []
        for n, key in enumerate(hidden(self.layout)):   # 두 줄로 쌓는다(최대 8칸 → 4단)
            w = pill_width(GROUPS[key])
            x = tray.left() + 12 + (n % 2) * TRAY_COL_W
            items.append((key, QRectF(x, tray.top() + 44 + (n // 2) * ROW_H, w, PILL_H)))
        return items

    def _targets(self) -> list[tuple[str, object]]:
        return [("seat", i) for i in range(SEATS)] + [("tray", k) for k, _ in self._tray_items()]

    def _hit(self, pos: QPointF) -> tuple[str, object] | None:
        """누른 곳의 칸(자리에 있는 칸 또는 빼 둔 칸)."""
        for i, r in enumerate(self._seat_rects()):
            if self.layout[i] and r.adjusted(-4, -4, 4, 4).contains(pos):
                return ("seat", i)
        for key, r in self._tray_items():
            if r.adjusted(-4, -4, 4, 4).contains(pos):
                return ("tray", key)
        return None

    def _drop_target(self, pos: QPointF) -> tuple[str, object] | None:
        """놓을 곳: 가장 가까운 자리(SNAP 안) 또는 '빼 둔 칸' 상자. 그 밖(원 밖 빈 곳)은 놓지 않는다."""
        if self._tray_rect().contains(pos):
            return ("tray", None)
        best, best_d = None, SNAP
        for i, r in enumerate(self._seat_rects()):
            d = math.hypot(r.center().x() - pos.x(), r.center().y() - pos.y())
            if d < best_d:
                best, best_d = i, d
        return ("seat", best) if best is not None else None

    # ---- 옮기기 ----
    def _key_of(self, item: tuple[str, object]) -> str:
        kind, where = item
        return self.layout[where] if kind == "seat" else where

    def _move(self, item: tuple[str, object], target: tuple[str, object] | None) -> None:
        if target is None:
            return
        kind, where = item
        key = self._key_of(item)
        new = list(self.layout)
        if target[0] == "tray":
            if kind == "tray":
                return
            if sum(1 for k in new if k) == 1:
                self._say(tr("칸을 하나 이상 남겨 두세요."))
                return
            new[where] = EMPTY
        else:
            seat = target[1]
            if kind == "seat":
                new[where], new[seat] = new[seat], new[where]   # 자리 바꾸기(빈자리면 옮기기)
            else:
                new[seat] = key                                 # 있던 칸은 '빼 둔 칸'으로
        if new != self.layout:
            self.layout = normalize(new)
            self.changed.emit()

    def _say(self, text: str) -> None:
        self.message = text
        self.update()

    def _cancel(self) -> None:
        self._pick = None
        self._press = None
        self._drag_pos = None
        self.update()

    # ---- 마우스 ----
    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        pos = e.position()
        self.message = ""
        hit = self._hit(pos)
        if self._pick is not None and self._drag_pos is None:   # 집어 둔 칸을 누른 곳으로
            if hit == self._pick:
                self._cancel()
                return
            self._move(self._pick, self._drop_target(pos))
            self._cancel()
            return
        if hit is not None:
            self._pick = hit
            self._press = pos
        self.update()

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._press is not None and self._pick is not None:
            if self._drag_pos is not None or (pos - self._press).manhattanLength() >= DRAG_START:
                self._drag_pos = pos
                self.update()
                return
        hover = self._hit(pos) is not None or (self._pick is not None and self._drop_target(pos) is not None)
        self.setCursor(Qt.CursorShape.PointingHandCursor if hover else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self._pick is None:
            return
        if self._drag_pos is not None:          # 끌어서 놓기
            self._move(self._pick, self._drop_target(e.position()))
            self._cancel()
            return
        self._press = None                      # 클릭: 집어 둔 채로 옮길 자리를 기다린다
        self.update()

    # ---- 키보드 ----
    def keyPressEvent(self, e):
        targets = self._targets()
        k = e.key()
        if k in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self._focus = (self._focus + 1) % len(targets)
        elif k in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self._focus = (self._focus - 1) % len(targets)
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self._key_select(targets[self._focus])
        elif k == Qt.Key.Key_Delete and self._focus < SEATS and self.layout[self._focus]:
            self._move(("seat", self._focus), ("tray", None))
        elif k == Qt.Key.Key_Escape and self._pick is not None:
            self._cancel()
        else:
            super().keyPressEvent(e)
            return
        self._focus = min(self._focus, len(self._targets()) - 1)
        self.update()

    def _key_select(self, target: tuple[str, object]) -> None:
        if self._pick is None:
            if target[0] == "tray" or self.layout[target[1]]:
                self._pick = target
            return
        self._move(self._pick, ("tray", None) if target[0] == "tray" else target)
        self._pick = None

    def focusOutEvent(self, e):
        self.update()
        super().focusOutEvent(e)

    # ---- 그리기 ----
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_disc(p)
        drop = self._drop_target(self._drag_pos) if self._drag_pos is not None else None
        targets = self._targets()
        focused = targets[self._focus] if self.hasFocus() and self._focus < len(targets) else None
        for i, r in enumerate(self._seat_rects()):
            key = self.layout[i]
            target = drop == ("seat", i)
            if key and not (self._drag_pos is not None and self._pick == ("seat", i)):
                state = "hover" if target or self._pick == ("seat", i) else "idle"
                paint_pill(p, r, GROUPS[key], state, focused == ("seat", i))
            else:
                self._paint_empty(p, r, target or focused == ("seat", i))
        self._paint_tray(p, drop == ("tray", None), focused)
        if self._drag_pos is not None and self._pick is not None:   # 끄는 칸은 마우스를 따라간다
            key = self._key_of(self._pick)
            w = pill_width(GROUPS[key])
            r = QRectF(self._drag_pos.x() - w / 2, self._drag_pos.y() - PILL_H / 2, w, PILL_H)
            paint_pill(p, r, GROUPS[key], "hover")
        p.end()

    def _paint_disc(self, p: QPainter) -> None:
        c = QPointF(SIZE / 2, SIZE / 2)
        disk = QRadialGradient(QPointF(c.x(), c.y() - DISC_R * 0.24), DISC_R * 1.4)
        disk.setColorAt(0, QColor(MENU.disk_top))
        disk.setColorAt(1, QColor(MENU.disk_bottom))
        p.setPen(QPen(QColor(MENU.edge), 1.5))
        p.setBrush(disk)
        p.drawEllipse(c, DISC_R, DISC_R)
        p.setPen(QPen(QColor(MENU.track), TRACK_W))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, RING_RADIUS, RING_RADIUS)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(HUB))
        p.drawEllipse(c, HUB_R, HUB_R)
        mascot.paint(p, QRectF(c.x() - 30, c.y() - 30, 60, 60), "calm", rays=True, shadow=False)

    def _paint_empty(self, p: QPainter, r: QRectF, lit: bool) -> None:
        p.save()
        p.setPen(QPen(QColor(HIGHLIGHT if lit else MENU.chip_edge), 2 if lit else 1.2, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, PILL_H / 2, PILL_H / 2)
        p.restore()

    def _paint_tray(self, p: QPainter, lit: bool, focused) -> None:
        tray = self._tray_rect()
        p.save()
        p.setPen(QPen(QColor(HIGHLIGHT if lit else MENU.chip_edge), 2 if lit else 1.2, Qt.PenStyle.DashLine))
        p.setBrush(QColor(MENU.track))
        p.drawRoundedRect(tray.adjusted(1, 1, -1, -1), 16, 16)
        p.setPen(QColor(SECONDARY))
        p.setFont(ui_font(14))
        p.drawText(QRectF(tray.left() + 16, tray.top() + 10, tray.width() - 24, 24),
                   Qt.AlignmentFlag.AlignVCenter, tr("빼 둔 칸"))
        items = self._tray_items()
        if not items:
            p.drawText(QRectF(tray.left() + 16, tray.top() + 44, tray.width() - 24, 60),
                       Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
                       tr("여기로 끌어 놓으면 메뉴에서 빠집니다"))
        if self.message:
            p.setPen(QColor(HIGHLIGHT))
            p.drawText(QRectF(tray.left() + 12, tray.bottom() - 64, tray.width() - 20, 56),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom | Qt.TextFlag.TextWordWrap,
                       self.message)
        p.restore()
        for key, r in items:
            if self._drag_pos is not None and self._pick == ("tray", key):
                continue
            state = "hover" if self._pick == ("tray", key) else "idle"
            paint_pill(p, r, GROUPS[key], state, focused == ("tray", key))
