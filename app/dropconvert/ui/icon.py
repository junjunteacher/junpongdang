"""앱 아이콘(준퐁당): 깊은 파랑 둥근 칸 위에 흰 물방울이 물에 '퐁당' 떨어지는 그림 + 노란 물튀김.

큰 크기는 물결 두 겹과 물튀김 두 방울, 작은 크기(32px 이하: 트레이·작업 표시줄)는 물방울 하나와 물결 한 겹만 그려 뭉개지지 않게 한다.
어두운 작업 표시줄에서도 칸 모양이 보이도록 아주 옅은 흰 테두리를 넣는다. 256 기준 좌표로 그리고 배율만 바꾼다.
assets/junpongdang.ico(바로가기·프로그램 목록용)는 tools/make_ico.py가 같은 그림을 Pillow로 그려 만든다: 여기를 바꾸면 그쪽도 맞춘다.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from .theme import HIGHLIGHT

SMALL_MAX = 32
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
TILE = "#163B6E"       # 깊은 파랑 칸(테마와 상관없이 같다)
DROP = "#FFFFFF"


def drop_path(cx: float, top: float, r: float) -> QPainterPath:
    """물방울: 위가 뾰족하고 아래가 둥근 모양. cx 가운데, top 꼭지, r 아래 둥근 부분의 반지름."""
    cy = top + r * 1.9  # 둥근 부분의 중심
    path = QPainterPath(QPointF(cx, top))
    path.cubicTo(cx + r * 0.55, cy - r * 1.1, cx + r, cy - r * 0.45, cx + r, cy)
    path.cubicTo(cx + r, cy + r * 0.55, cx + r * 0.55, cy + r, cx, cy + r)
    path.cubicTo(cx - r * 0.55, cy + r, cx - r, cy + r * 0.55, cx - r, cy)
    path.cubicTo(cx - r, cy - r * 0.45, cx - r * 0.55, cy - r * 1.1, cx, top)
    path.closeSubpath()
    return path


def make_pixmap(size: int = 64) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 256, size / 256)
    small = size <= SMALL_MAX
    tile = QRectF(8, 8, 240, 240) if small else QRectF(16, 16, 224, 224)
    p.setPen(QPen(QColor(255, 255, 255, 46 if small else 36), 6 if small else 3))
    p.setBrush(QColor(TILE))
    p.drawRoundedRect(tile, 64 if small else 56, 64 if small else 56)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(DROP))
    if small:
        p.drawPath(drop_path(128, 34, 46))
        p.setPen(QPen(QColor(DROP), 22, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(44, 170, 168, 56), 180 * 16, 180 * 16)  # 물결 한 겹(아래쪽 반원)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(HIGHLIGHT))
        p.drawEllipse(QPointF(196, 60), 16, 16)
    else:
        p.drawPath(drop_path(128, 44, 36))
        p.setBrush(Qt.BrushStyle.NoBrush)
        # 물결 두 겹: 물방울이 닿은 자리(아래쪽 타원 호)
        p.setPen(QPen(QColor(DROP), 12, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(60, 160, 136, 48), 190 * 16, 160 * 16)
        p.setPen(QPen(QColor(255, 255, 255, 150), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(QRectF(34, 150, 188, 68), 196 * 16, 148 * 16)
        # 노란 물튀김: 양옆으로 튀어 오르는 방울 둘 + 작은 점
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(HIGHLIGHT))
        p.drawEllipse(QPointF(70, 128), 11, 11)
        p.drawEllipse(QPointF(188, 122), 13, 13)
        p.drawEllipse(QPointF(196, 68), 7, 7)
    p.end()
    return pm


def make_icon() -> QIcon:
    icon = QIcon()
    for size in SIZES:
        icon.addPixmap(make_pixmap(size))
    return icon
