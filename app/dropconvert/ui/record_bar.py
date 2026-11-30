"""화면 녹화 중 화면에 뜨는 것: 검정 알약 조절 막대(● 시간 · 마이크 · 일시정지 · 정지)와 고른 영역의 노란 테두리.

막대는 테마와 상관없이 검정이다(어떤 화면 위에서도 잘 보이게). 정지는 녹화 의미대로 빨강.

둘 다 Windows의 '화면 캡처에서 빼기'(SetWindowDisplayAffinity)를 걸어 녹화 영상에는 찍히지 않는다.
막대는 포커스를 가져가지 않고(녹화하는 프로그램을 계속 쓸 수 있게), 끌어서 옮길 수 있다.
"""
from __future__ import annotations

import ctypes

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from ..i18n import tr
from ..recorder import elapsed_text
from . import icons
from .theme import HIGHLIGHT, RECORD_RED, ui_font

_WDA_EXCLUDEFROMCAPTURE = 0x11  # Windows 10 2004 이상
_BLINK_MS = 600
_GAP = 12
_BORDER = 3
REC_RED = RECORD_RED  # 녹화 표시(테마와 상관없이 빨강)
_BAR_BG, _BAR_INK, _BAR_DIM, _BAR_HOVER = "#141414", "#FFFFFF", "#8A8A8A", "#2C2C2C"  # 막대: 테마와 상관없이 검정
_MIC_OFF = "#FF7A72"


def exclude_from_capture(widget: QWidget) -> bool:
    """이 창이 화면 캡처·녹화에 찍히지 않게. 지원하지 않는 Windows면 False(그래도 녹화는 된다)."""
    try:
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(int(widget.winId()), _WDA_EXCLUDEFROMCAPTURE))
    except (AttributeError, OSError):
        return False


_STYLE = f"""
QFrame#bar {{ background: {_BAR_BG}; border: 1px solid #33FFFFFF; border-radius: 24px; }}
QLabel {{ background: transparent; color: {_BAR_INK}; }}
QPushButton {{ border: none; border-radius: 17px; min-width: 34px; min-height: 34px; max-height: 34px;
               background: transparent; }}
QPushButton:hover {{ background: {_BAR_HOVER}; }}
QPushButton#stop {{ background: {REC_RED}; color: white; padding: 0 14px 0 10px; border-radius: 17px; }}
QPushButton#stop:hover {{ background: #C92A2D; }}
"""


class RecordBar(QWidget):
    pause_toggled = Signal()
    stop_requested = Signal()
    mic_toggled = Signal(bool)

    def __init__(self, mic_available: bool, mic_on: bool) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet(_STYLE)
        self._drag: QPoint | None = None
        self._paused = False
        self._mic_on = mic_on and mic_available
        self._dot_visible = True

        bar = QFrame(objectName="bar")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(bar)
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 5, 6, 5)
        row.setSpacing(6)
        self._dot = QLabel()
        self._dot.setFixedSize(12, 12)
        row.addWidget(self._dot)
        self._time = QLabel(elapsed_text(0))
        self._time.setFont(ui_font(16, QFont.Weight.DemiBold))
        self._time.setMinimumWidth(62)
        row.addWidget(self._time)

        self._mic = self._button(tr("마이크 켜기·끄기"))
        self._mic.setEnabled(mic_available)
        self._mic.clicked.connect(self._toggle_mic)
        row.addWidget(self._mic)
        self._pause = self._button(tr("일시정지"))
        self._pause.clicked.connect(self.pause_toggled)
        row.addWidget(self._pause)
        self._stop = QPushButton(tr("정지"), objectName="stop")
        self._stop.setFont(ui_font(15, QFont.Weight.DemiBold))
        self._stop.setIcon(icons.icon("stop", "#FFFFFF", "#FFFFFF", 16))
        self._stop.setIconSize(QSize(16, 16))
        self._stop.setCursor(Qt.CursorShape.PointingHandCursor)
        self._stop.setToolTip(tr("녹화를 끝내고 저장"))
        self._stop.clicked.connect(self.stop_requested)
        row.addWidget(self._stop)

        self._blink = QTimer(self, interval=_BLINK_MS, timeout=self._toggle_dot)
        self._refresh()

    def _button(self, tip: str) -> QPushButton:
        b = QPushButton()
        b.setIconSize(QSize(20, 20))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip(tip)
        b.setAccessibleName(tip)
        return b

    # ---- 상태 ----
    def set_elapsed(self, ms: int) -> None:
        self._time.setText(elapsed_text(ms))

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        self._refresh()

    def _toggle_mic(self) -> None:
        self._mic_on = not self._mic_on
        self._refresh()
        self.mic_toggled.emit(self._mic_on)

    def _toggle_dot(self) -> None:
        self._dot_visible = not self._dot_visible
        self._paint_dot()

    def _paint_dot(self) -> None:
        color = REC_RED if not self._paused else _BAR_DIM
        visible = self._dot_visible or self._paused
        self._dot.setStyleSheet(f"background: {color if visible else 'transparent'}; border-radius: 6px;")

    def _refresh(self) -> None:
        self._pause.setIcon(icons.icon("play" if self._paused else "pause", _BAR_INK, _BAR_DIM, 20))
        self._pause.setToolTip(tr("이어서 녹화") if self._paused else tr("일시정지"))
        self._mic.setIcon(icons.icon("mic" if self._mic_on else "mic-off",
                                     _BAR_INK if self._mic_on else _MIC_OFF, _BAR_DIM, 20))
        self._mic.setToolTip(tr("마이크 켜짐 (누르면 끔)") if self._mic_on else tr("마이크 꺼짐 (누르면 켬)"))
        if self._paused:
            self._blink.stop()
        elif not self._blink.isActive():
            self._blink.start()
        self._paint_dot()

    # ---- 표시·옮기기 ----
    def show_for(self, area: QRect, screen_geometry: QRect) -> None:
        """고른 영역 위쪽 가운데(자리가 없으면 영역 안 위쪽)에 띄운다."""
        self.adjustSize()
        x = area.center().x() - self.width() // 2
        y = area.top() - self.height() - _GAP
        if y < screen_geometry.top() + _GAP:
            y = area.top() + _GAP
        x = max(screen_geometry.left() + _GAP, min(x, screen_geometry.right() - self.width() - _GAP))
        self.move(x, y)
        self.show()
        exclude_from_capture(self)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None


class RegionFrame(QWidget):
    """고른 영역 바깥에 그리는 노란 테두리(녹화 범위 표시). 마우스는 그대로 아래 창으로 간다."""

    def __init__(self, area: QRect) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setGeometry(area.adjusted(-_BORDER, -_BORDER, _BORDER, _BORDER))

    def show(self) -> None:
        super().show()
        exclude_from_capture(self)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setPen(QPen(QColor(HIGHLIGHT), _BORDER))
        half = _BORDER / 2
        p.drawRect(self.rect().toRectF().adjusted(half, half, -half, -half))
        p.end()
