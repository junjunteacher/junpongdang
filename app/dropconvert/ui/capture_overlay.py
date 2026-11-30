"""화면 캡처: 지금 화면을 멈춰 어둡게 깔고, 드래그한 영역을 놓는 순간 잘라 낸다.

잘라 낸 그림은 앱이 바로 클립보드에 넣고, 영역 옆에 작은 카드(CaptureToast)를 띄워 원하면 [저장]하게 한다.
모니터마다 창을 하나씩 띄운다(모니터 배율이 달라도 좌표가 어긋나지 않게). 영역은 한 모니터 안에서만 고른다.
"""
from __future__ import annotations

import ctypes

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..capture import to_pixel_rect
from ..i18n import tr
from .theme import ACCENT, ACCENT_HOVER, FILL, HAIRLINE, HIGHLIGHT, INK, LABEL_BG, ON_ACCENT, SECONDARY, SURFACE, ui_font

_SHADE = QColor(0, 0, 0, 110)  # 고르지 않은 곳을 덮는 반투명 검정
_MIN_SIZE = 4                     # 이보다 작은 드래그는 클릭으로 본다
_GAP = 10
_TOAST_MS = 6000                  # 저장 카드가 떠 있는 시간(마우스를 올리면 멈춘다)
_THUMB_H = 56
CAPTURE_HINT = tr("드래그해서 영역을 고르면 바로 복사됩니다 · Esc 취소")
RECORD_HINT = tr("녹화할 영역을 드래그하세요 · 클릭하면 이 화면 전체 · Esc 취소")

_CARD_STYLE = f"""
QFrame#card {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: 16px; }}
QLabel {{ color: {INK}; background: transparent; }}
QLabel#sub {{ color: {SECONDARY}; }}
QPushButton {{ border: none; border-radius: 12px; padding: 0 14px; min-height: 30px; }}
QPushButton#primary {{ background: {ACCENT}; color: {ON_ACCENT}; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#secondary {{ background: {FILL}; color: {INK}; }}
QPushButton#secondary:hover {{ background: {HAIRLINE}; }}
"""


class _ScreenShade(QWidget):
    """모니터 하나를 덮는 창."""

    def __init__(self, session: "CaptureSession", screen, shot: QPixmap) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.session, self.screen_, self.shot = session, screen, shot
        self._origin: QPoint | None = None
        self.selection = QRect()
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(screen.geometry())

    def _pixel_rect(self) -> tuple[int, int, int, int]:
        sel = self.selection
        return to_pixel_rect((sel.x(), sel.y(), sel.width(), sel.height()),
                             (self.width(), self.height()), (self.shot.width(), self.shot.height()))

    def crop(self) -> QPixmap:
        part = self.shot.copy(QRect(*self._pixel_rect()))
        part.setDevicePixelRatio(1)
        return part

    def clear_selection(self) -> None:
        self.selection = QRect()
        self._origin = None
        self.update()

    # ---- 마우스·키 ----
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.RightButton:  # 고르는 중이면 다시, 아니면 캡처 취소
            if self._origin is None:
                self.session.cancel()
            else:
                self.clear_selection()
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self.session.focus(self)
            self._origin = e.position().toPoint()
            self.selection = QRect(self._origin, self._origin)
            self.update()

    def mouseMoveEvent(self, e):
        if self._origin is not None:
            # QRect(점, 점)은 두 점을 모두 포함해 1px 커지므로 왼쪽 위 + 크기로 만든다
            a, b = self._origin, e.position().toPoint()
            self.selection = QRect(min(a.x(), b.x()), min(a.y(), b.y()),
                                   abs(b.x() - a.x()), abs(b.y() - a.y())) & self.rect()
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self._origin is None:
            return
        self._origin = None
        if self.selection.width() < _MIN_SIZE or self.selection.height() < _MIN_SIZE:
            if not self.session.record:
                self.clear_selection()
                return
            self.selection = self.rect()  # 녹화: 클릭만 하면 이 모니터 전체
        self.session.finish(self)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.session.cancel()

    # ---- 그리기 ----
    def paintEvent(self, e):
        p = QPainter(self)
        p.drawPixmap(self.rect(), self.shot)
        shade = QRegion(self.rect())
        if not self.selection.isEmpty():
            shade = shade.subtracted(QRegion(self.selection))
        p.setClipRegion(shade)
        p.fillRect(self.rect(), _SHADE)
        p.setClipping(False)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.selection.isEmpty():
            if self.session.is_active(self):
                _draw_label(p, self.session.hint, QPoint(self.width() // 2, 48), center=True)
        else:
            p.setPen(QPen(QColor(HIGHLIGHT), 2, Qt.PenStyle.DashLine))  # 고른 영역: 노란 점선
            p.drawRect(self.selection.adjusted(-1, -1, 0, 0))
            _, _, w, h = self._pixel_rect()
            top = self.selection.top() - 34 if self.selection.top() > 40 else self.selection.top() + 8
            _draw_label(p, f"{w} × {h}", QPoint(self.selection.left(), top))
        p.end()


def _draw_label(p: QPainter, text: str, at: QPoint, center: bool = False) -> None:
    p.setFont(ui_font(14, QFont.Weight.Bold))
    box = p.fontMetrics().boundingRect(text).adjusted(-16, -9, 16, 9)
    box.moveTopLeft(QPoint(at.x() - box.width() // 2, at.y()) if center else at)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(LABEL_BG))  # 캡처 화면 위라 스킨과 상관없이 어두운 말풍선
    p.drawRoundedRect(box, box.height() / 2, box.height() / 2)  # 검정 알약
    p.setPen(QColor("white"))
    p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


class CaptureSession(QObject):
    """한 번의 캡처: 모든 모니터를 먼저 찍어 두고(화면 고정) 오버레이를 띄운다.

    끝나면 원래 쓰던 창으로 포커스를 돌려줘 바로 Ctrl+V 할 수 있게 한다.
    """

    captured = Signal(QPixmap, QRect)  # 잘라 낸 그림, 화면 전체 좌표의 영역
    failed = Signal(str)
    finished = Signal()

    def __init__(self, record: bool = False) -> None:
        """record=True: 화면 녹화 영역 고르기(클릭만 하면 그 모니터 전체)."""
        super().__init__()
        self.record = record
        self.hint = (RECORD_HINT if record else CAPTURE_HINT)
        self._shades: list[_ScreenShade] = []
        self._active: _ScreenShade | None = None
        self._prev_window = 0

    def start(self) -> None:
        self._prev_window = ctypes.windll.user32.GetForegroundWindow()
        # 오버레이를 띄우기 전에 모두 찍어 둬야 오버레이 자신이 찍히지 않는다
        shots = [(s, s.grabWindow(0)) for s in QGuiApplication.screens()]
        self._shades = [_ScreenShade(self, s, shot) for s, shot in shots if not shot.isNull()]
        if not self._shades:
            self.failed.emit(tr("화면을 찍지 못했습니다."))
            self.finished.emit()
            return
        under_cursor = QGuiApplication.screenAt(QCursor.pos())
        self._active = next((sh for sh in self._shades if sh.screen_ is under_cursor), self._shades[0])
        for shade in self._shades:
            shade.show()
        self.focus(self._active)

    def is_active(self, shade: _ScreenShade) -> bool:
        return shade is self._active

    def focus(self, shade: _ScreenShade) -> None:
        """한 모니터에서 새로 고르기 시작하면 다른 모니터의 선택은 지운다."""
        self._active = shade
        for other in self._shades:
            if other is not shade:
                other.clear_selection()
        shade.raise_()
        shade.activateWindow()
        shade.setFocus()

    def finish(self, shade: _ScreenShade) -> None:
        image = shade.crop()
        area = shade.selection.translated(shade.geometry().topLeft())
        self._close()
        self.captured.emit(image, area)
        self.finished.emit()

    def cancel(self) -> None:
        self._close()
        self.finished.emit()

    def _close(self) -> None:
        shades, self._shades, self._active = self._shades, [], None
        for shade in shades:
            shade.close()
        if self._prev_window:
            ctypes.windll.user32.SetForegroundWindow(self._prev_window)


class CaptureToast(QWidget):
    """캡처한 영역 옆 작은 카드: '클립보드에 복사했어요' + [저장] [닫기]. 잠시 뒤 저절로 사라진다.
    포커스를 가져가지 않아 원래 창에서 바로 붙여넣을 수 있다."""

    save_requested = Signal()

    def __init__(self, image: QPixmap, area: QRect) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setStyleSheet(_CARD_STYLE)
        self._build(image)
        self.adjustSize()
        self.move(self._position(area))
        self._timer = QTimer(self, singleShot=True, interval=_TOAST_MS, timeout=self.close)

    def _build(self, image: QPixmap) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame(objectName="card")
        outer.addWidget(card)
        row = QHBoxLayout(card)
        row.setContentsMargins(10, 10, 10, 10)
        row.setSpacing(10)
        thumb = QLabel()
        thumb.setPixmap(image.scaledToHeight(_THUMB_H, Qt.TransformationMode.SmoothTransformation)
                        if image.height() > _THUMB_H else image)
        thumb.setMaximumWidth(_THUMB_H * 2)
        thumb.setScaledContents(False)
        row.addWidget(thumb)
        texts = QVBoxLayout()
        title = QLabel(tr("클립보드에 복사했어요"))
        title.setFont(ui_font(14, QFont.Weight.DemiBold))
        sub = QLabel(tr("Ctrl+V로 붙여넣기"), objectName="sub")
        sub.setFont(ui_font(12))
        texts.addWidget(title)
        texts.addWidget(sub)
        row.addLayout(texts)
        for text, name, slot in ((tr("저장"), "primary", self._save), (tr("닫기"), "secondary", self.close)):
            btn = QPushButton(text, objectName=name)
            btn.setFont(ui_font(13, QFont.Weight.DemiBold))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(slot)
            row.addWidget(btn)

    def _position(self, area: QRect) -> QPoint:
        """영역 오른쪽 아래 바깥. 화면을 벗어나면 위쪽, 그래도 안 되면 화면 안쪽으로 붙인다."""
        screen = QGuiApplication.screenAt(area.center()) or QGuiApplication.primaryScreen()
        bounds = screen.availableGeometry()
        x = area.right() - self.width() + 1
        y = area.bottom() + _GAP
        if y + self.height() > bounds.bottom():
            y = area.top() - self.height() - _GAP
        x = min(max(bounds.left(), x), bounds.right() - self.width())
        y = min(max(bounds.top(), y), bounds.bottom() - self.height())
        return QPoint(x, y)

    def show_for_a_while(self) -> None:
        self.show()
        self._timer.start()

    def _save(self) -> None:
        self.close()
        self.save_requested.emit()

    def enterEvent(self, e):  # 마우스를 올려 두면 사라지지 않는다
        self._timer.stop()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._timer.start()
        super().leaveEvent(e)
