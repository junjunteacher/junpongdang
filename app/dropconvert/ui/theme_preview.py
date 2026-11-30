"""설정 창의 테마 고르기 카드: 그 테마의 변환 메뉴를 작게 그려 보여 준다(블랙 / 화이트).

앱 화면 색은 시작할 때 정해지므로(ui/theme.py) 여기서는 고를 테마의 색(PALETTES·MENUS)으로 직접 그린다.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import mascot
from .theme import ACCENT, HAIRLINE, HIGHLIGHT, HUB, INK, MENUS, PALETTES, SECONDARY, SURFACE, ui_font

_THUMB = 128   # 메뉴 그림 한 변


def paint_menu_thumb(p: QPainter, center: QPointF, radius: float, theme: str) -> None:
    """변환 메뉴 축소판: 원판 + 칸 고리 + 알약 10개 + 가운데 검정 원과 퐁이. 한 칸(PDF)은 점등."""
    m = MENUS[theme]
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(m.edge), 1))
    p.setBrush(QColor(m.disk_top))
    p.drawEllipse(center, radius, radius)
    ring = radius * 0.70
    p.setPen(QPen(QColor(m.track), radius * 0.29))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(center, ring, ring)
    pill_h, pill_w = radius * 0.21, radius * 0.36
    for i, angle in enumerate((144, 180, 216, 252, 288, 324, 0, 36, 72, 108)):
        a = math.radians(angle)
        c = center + QPointF(math.cos(a), math.sin(a)) * ring
        r = QRectF(c.x() - pill_w / 2, c.y() - pill_h / 2, pill_w, pill_h)
        lit = i == 0
        if lit:
            p.setPen(QPen(QColor(HIGHLIGHT), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(-2, -2, 2, 2), pill_h / 2 + 2, pill_h / 2 + 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(m.on_chip if lit else m.chip))
        p.drawRoundedRect(r, pill_h / 2, pill_h / 2)
    hub = radius * 0.36
    p.setBrush(QColor(HUB))
    p.drawEllipse(center, hub, hub)
    mascot.paint(p, QRectF(center.x() - hub * 0.6, center.y() - hub * 0.6, hub * 1.2, hub * 1.2), "calm",
                 shadow=False)
    p.restore()


class ThemeOption(QAbstractButton):
    """테마 카드(누를 수 있음): 그 테마의 창 바탕 위에 변환 메뉴 축소판 + 아래 이름."""

    def __init__(self, theme: str, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.setText(label)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(label)
        self.setMinimumHeight(_THUMB + 56)

    def sizeHint(self) -> QSize:
        return QSize(_THUMB + 28, _THUMB + 56)  # 세 카드(블랙·화이트·크림)가 설정 창 폭에 들어가게

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        on = self.isChecked()
        p.setPen(QPen(QColor(ACCENT if on else HAIRLINE), 3 if on else 1))
        p.setBrush(QColor(SURFACE))
        p.drawRoundedRect(outer, 16, 16)
        if self.hasFocus() and not on:
            p.setPen(QPen(QColor(HIGHLIGHT), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(outer.adjusted(2, 2, -2, -2), 14, 14)
        stage = QRectF(outer.left() + 10, outer.top() + 10, outer.width() - 20, _THUMB + 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(PALETTES[self.theme].background))
        p.drawRoundedRect(stage, 10, 10)
        paint_menu_thumb(p, stage.center(), _THUMB / 2 - 6, self.theme)
        # 이름 + 고름 표시(●/○)
        y = stage.bottom() + 8
        dot = QPointF(outer.left() + 22, y + 15)
        p.setPen(QPen(QColor(ACCENT if on else SECONDARY), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(dot, 7, 7)
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENT))
            p.drawEllipse(dot, 3.6, 3.6)
        p.setPen(QColor(INK))
        p.setFont(ui_font(16, QFont.Weight.Bold))
        p.drawText(QRectF(dot.x() + 14, y, outer.width() - 40, 30), Qt.AlignmentFlag.AlignVCenter, self.text())
        p.end()
