"""junjunT 도장: 붉은 인장(겹테두리, −8° 기울임)에 'made by junjunT'. 시작 창·정보 창·설치 창 머리에 찍는다.

junjunT가 만든 도구마다 같은 도장을 쓴다. 글자 대신 그림으로 그려 어느 테마·배율에서도 같은 모양이다.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..brand import BRAND_LINE
from .theme import ui_font

SEAL = "#C8102E"       # 인주 빨강
ANGLE = -8.0           # 기울임(도)


class Stamp(QWidget):
    """크기는 글자 크기에 따라 정해진다. 기울여도 잘리지 않게 여백을 둔다."""

    def __init__(self, px: int = 12, text: str = BRAND_LINE, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.text = text
        self.font_ = ui_font(px, QFont.Weight.Bold)
        self.font_.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        fm = QFontMetricsF(self.font_)
        self._w = fm.horizontalAdvance(text) + px * 1.6
        self._h = fm.height() + px * 0.7
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.setFixedSize(self.sizeHint())

    def sizeHint(self) -> QSize:
        return QSize(int(self._w + 14), int(self._h + 14))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        p.rotate(ANGLE)
        outer = QRectF(-self._w / 2, -self._h / 2, self._w, self._h)
        p.setOpacity(0.92)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(SEAL), 2.2))
        p.drawRoundedRect(outer, 5, 5)
        p.setPen(QPen(QColor(SEAL), 1.0))
        p.drawRoundedRect(outer.adjusted(3.2, 3.2, -3.2, -3.2), 3, 3)
        p.setPen(QColor(SEAL))
        p.setFont(self.font_)
        p.drawText(outer, Qt.AlignmentFlag.AlignCenter, self.text)
        p.end()
