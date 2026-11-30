"""마스코트 퐁이: 앱 아이콘과 같은 '착지한 방울'. 흰 몸 + 검정 테두리, 머리 위 노란 '퐁' 선 세 개.

표정: "calm"(기본·작업 중), "happy"(완료), "sad"(실패), "wow"(놓기 직전 기대).
검정 테두리라 흰 바탕에서도, 검정 바탕(테두리가 바탕에 묻힘)에서도 같은 그림을 쓴다.
이모지가 아니라 벡터로 그리므로 어떤 크기에서도 선명하다. 좌표는 몸 132×110 기준(선까지 172×146).
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap

from .theme import HIGHLIGHT, MASCOT_INK as INK

_LEFT, _TOP = -20, -36          # 선(퐁)까지 포함한 그림의 왼쪽 위
_W, _H = 172, 158               # 선 + 몸 + 그림자


def body_path() -> QPainterPath:
    """방울 몸 모양(132×110). 앱 아이콘(icon.py)도 같은 모양을 쓴다."""
    path = QPainterPath(QPointF(66, 0))
    path.cubicTo(100, 0, 128, 38, 132, 76)
    path.cubicTo(135, 97, 120, 110, 99, 110)
    path.lineTo(33, 110)
    path.cubicTo(12, 110, -3, 97, 0, 76)
    path.cubicTo(4, 38, 32, 0, 66, 0)
    path.closeSubpath()
    return path


def paint_rays(p: QPainter, color: str = HIGHLIGHT, width: float = 11) -> None:
    p.setPen(QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for a, b in (((-14, 6), (-2, 18)), ((66, -30), (66, -16)), ((146, 6), (134, 18))):
        p.drawLine(QPointF(*a), QPointF(*b))


def _face(p: QPainter, mood: str) -> None:
    ink = QColor(INK)
    if mood == "happy":  # 웃는 눈(^ ^)
        p.setPen(QPen(ink, 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for ex in (46, 86):
            arc = QPainterPath(QPointF(ex - 8, 67))
            arc.quadTo(ex, 55, ex + 8, 67)
            p.drawPath(arc)
    else:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        r = 9 if mood == "wow" else 7.5
        for ex in (46, 86):
            p.drawEllipse(QPointF(ex, 64), r, r)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 22))  # 볼
    for cx in (30, 102):
        p.drawEllipse(QPointF(cx, 80), 10, 6)
    if mood == "wow":  # 동그란 입
        p.setBrush(ink)
        p.drawEllipse(QPointF(66, 86), 6, 7)
        return
    p.setPen(QPen(ink, 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    mouth = QPainterPath()
    if mood == "sad":
        mouth.moveTo(56, 90)
        mouth.quadTo(66, 81, 76, 90)
    elif mood == "happy":
        mouth.moveTo(53, 80)
        mouth.quadTo(66, 95, 79, 80)
    else:
        mouth.moveTo(56, 82)
        mouth.quadTo(66, 91, 76, 82)
    p.drawPath(mouth)


def paint(p: QPainter, rect: QRectF, mood: str = "calm", rays: bool = True, shadow: bool = True) -> None:
    """rect 안에 퐁이를 그린다(비율 유지, 가운데 맞춤)."""
    s = min(rect.width() / _W, rect.height() / _H)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(rect.center().x() - (_W / 2 + _LEFT) * s, rect.center().y() - (_H / 2 + _TOP) * s)
    p.scale(s, s)
    if shadow:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 30))
        p.drawEllipse(QRectF(10, 112, 112, 10))
    p.setPen(QPen(QColor(INK), 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor("#FFFFFF"))
    p.drawPath(body_path())
    _face(p, mood)
    if rays:
        paint_rays(p)
    p.restore()


def pixmap(size: int, mood: str = "calm", dpr: float = 2.0, rays: bool = True) -> QPixmap:
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    paint(p, QRectF(0, 0, size * dpr, size * dpr), mood, rays=rays)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm
