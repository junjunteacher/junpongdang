"""변환 진행 창: 작업 표시줄 버튼에 진행 막대가 보이고, 창에는 지금 파일과 개수가 나온다.

포커스를 뺏지 않고 화면 오른쪽 아래(작업 표시줄 위)에 뜬다. 최소화해도 작업 표시줄에서 진행률이 보인다.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from .. import APP_NAME
from ..i18n import tr
from . import taskbar
from .icon import make_icon
from . import mascot
from .theme import (ACCENT, ACCENT_HOVER, BACKGROUND, DANGER, FILL, HAIRLINE, HIGHLIGHT, INK, ON_ACCENT,
                    RADIUS_CARD, SECONDARY,
                    SURFACE, ui_font)

AUTO_HIDE_MS = 5000


class ProgressWindow(QWidget):
    cancel_requested = Signal()
    open_requested = Signal()

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowMinimizeButtonHint
                         | Qt.WindowType.WindowCloseButtonHint)
        self.setWindowTitle(APP_NAME)
        self.setObjectName("progresswin")
        self.setWindowIcon(make_icon())
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedWidth(430)
        self._taskbar = taskbar.TaskbarProgress()
        self._hide_timer = QTimer(self, singleShot=True, interval=AUTO_HIDE_MS, timeout=self._auto_hide)
        self._finished = False
        self.setStyleSheet(f"""
            QWidget#progresswin {{ background: {BACKGROUND}; }}
            QLabel {{ background: transparent; }}
            QFrame#card {{ background: {SURFACE}; border-radius: {RADIUS_CARD}px; }}
            QLabel#title {{ color: {INK}; }}
            QLabel#file, QLabel#count, QLabel#queue {{ color: {SECONDARY}; }}
            QProgressBar {{ background: {HAIRLINE}; border: none; border-radius: 4px; }}
            QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
            QProgressBar[error="true"]::chunk {{ background: {DANGER}; }}
            QPushButton {{ border: none; border-radius: 15px; padding: 0 16px; min-height: 32px; max-height: 32px; }}
            QPushButton#text {{ background: transparent; color: {INK}; text-decoration: underline; }}
            QPushButton#text:hover {{ background: {FILL}; }}
            QPushButton#primary {{ background: {ACCENT}; color: {ON_ACCENT}; }}
            QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
            QPushButton:focus {{ outline: none; border: 2px solid {HIGHLIGHT}; }}
            QPushButton#primary:focus {{ border: 2px solid {INK}; }}
        """)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        card = QFrame(objectName="card")
        outer.addWidget(card)
        row = QHBoxLayout(card)
        row.setContentsMargins(16, 16, 20, 14)
        row.setSpacing(14)
        self._face = QLabel()
        self._face.setFixedSize(56, 60)
        self._face.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self._face.setStyleSheet("background: transparent;")
        row.addWidget(self._face, 0, Qt.AlignmentFlag.AlignTop)
        lay = QVBoxLayout()
        lay.setSpacing(6)
        row.addLayout(lay, 1)
        top = QHBoxLayout()
        self._title = QLabel(objectName="title")
        self._title.setFont(ui_font(15, QFont.Weight.DemiBold))
        self._queue = QLabel(objectName="queue")
        self._queue.setFont(ui_font(12))
        top.addWidget(self._title, 1)
        top.addWidget(self._queue)
        lay.addLayout(top)

        self._file = QLabel(objectName="file")
        self._file.setFont(ui_font(12))
        self._file.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        lay.addWidget(self._file)

        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(8)
        lay.addSpacing(2)
        lay.addWidget(self._bar)

        bottom = QHBoxLayout()
        self._count = QLabel(objectName="count")
        self._count.setFont(ui_font(12))
        bottom.addWidget(self._count, 1)
        self._open = QPushButton(tr("결과 위치 열기"), objectName="primary")
        self._open.setFont(ui_font(13, QFont.Weight.DemiBold))
        self._open.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open.clicked.connect(self.open_requested)
        self._cancel = QPushButton(tr("취소"), objectName="text")
        self._cancel.setFont(ui_font(13))
        self._cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel.setToolTip(tr("지금 파일까지만 끝내고 멈춥니다"))
        self._cancel.clicked.connect(self._on_cancel)
        bottom.addWidget(self._open)
        bottom.addWidget(self._cancel)
        lay.addSpacing(4)
        lay.addLayout(bottom)

    # ---- 표시 ----
    def _hwnd(self) -> int:
        return int(self.winId())

    def _place(self) -> None:
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.adjustSize()
        frame = self.frameGeometry().size()
        self.move(QPoint(area.right() - frame.width() - 16, area.bottom() - frame.height() - 16))

    def _elide(self, text: str) -> str:
        return self._file.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, 300)

    def start(self, label: str, queued: int) -> None:
        self._hide_timer.stop()
        self._finished = False
        self._title.setText(tr("{label} 중").format(label=label))
        self._file.setText(tr("준비 중…"))
        self._count.setText("")
        self._set_queue(queued)
        self._set_error(False)
        self._face.setPixmap(mascot.pixmap(52, "calm"))
        self._bar.setRange(0, 0)  # 움직이는 막대(진행률을 아직 모름)
        self._open.hide()
        self._cancel.show()
        self._cancel.setEnabled(True)
        self._cancel.setText(tr("취소"))
        if not self.isVisible():
            self._place()
            self.show()
        self._taskbar.set_state(self._hwnd(), taskbar.INDETERMINATE)

    def update_progress(self, done: int, total: int, current: str | None, queued: int) -> None:
        self._set_queue(queued)
        if current:
            self._file.setText(self._elide(current))
        self._count.setText(tr("{done} / {total}개 완료").format(done=done, total=total) if total > 1 else "")
        if total > 1:
            # 여러 파일: 끝낸 개수로 진행률 표시
            self._bar.setRange(0, total)
            self._bar.setValue(done)
            self._taskbar.set_state(self._hwnd(), taskbar.NORMAL)
            self._taskbar.set_value(self._hwnd(), done, total)
        else:
            # 파일 하나: 안쪽 진행률을 알 수 없어 움직이는 막대로
            self._bar.setRange(0, 0)
            self._taskbar.set_state(self._hwnd(), taskbar.INDETERMINATE)

    def finish(self, title: str, detail: str, failed: bool, has_output: bool, queued: int) -> None:
        self._finished = True
        self._title.setText(title)
        self._file.setText(self._elide(detail.splitlines()[0]) if detail else "")
        self._count.setText("")
        self._set_queue(queued)
        self._bar.setRange(0, 1)
        self._bar.setValue(1)
        self._set_error(failed)
        self._face.setPixmap(mascot.pixmap(52, "sad" if failed else "happy"))
        self._cancel.hide()
        self._open.setVisible(has_output)
        hwnd = self._hwnd()
        self._taskbar.set_state(hwnd, taskbar.ERROR if failed else taskbar.NORMAL)
        self._taskbar.set_value(hwnd, 1, 1)
        if queued == 0:
            self._hide_timer.start()

    def set_queued(self, queued: int) -> None:
        self._set_queue(queued)
        if queued and self._finished and self.isVisible():
            self._hide_timer.stop()  # 다음 작업이 곧 시작되므로 닫지 않는다

    def _set_queue(self, queued: int) -> None:
        self._queue.setText(tr("대기 {n}개").format(n=queued) if queued else "")

    def _set_error(self, on: bool) -> None:
        self._bar.setProperty("error", "true" if on else "false")
        self._bar.style().unpolish(self._bar)
        self._bar.style().polish(self._bar)

    def _on_cancel(self) -> None:
        self._cancel.setEnabled(False)
        self._cancel.setText(tr("멈추는 중…"))
        self.cancel_requested.emit()

    def _auto_hide(self) -> None:
        if self._finished and not self.underMouse():
            self.hide()
        elif self._finished:
            self._hide_timer.start()  # 마우스가 올라가 있으면 조금 더 보여 준다

    def hideEvent(self, e):
        self._taskbar.set_state(self._hwnd(), taskbar.NONE)
        super().hideEvent(e)

    def closeEvent(self, e):
        # 닫기 버튼: 작업은 계속되고 창만 숨긴다(트레이 툴팁·알림으로 계속 확인 가능)
        e.ignore()
        self.hide()
