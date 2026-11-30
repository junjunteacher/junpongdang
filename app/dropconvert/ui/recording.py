"""화면 녹화 한 번의 흐름: 영역 고르기 → 녹화(막대·테두리 표시) → 저장 알림.

트레이 앱(app.py)은 시작·끝내기만 부르고, 결과는 신호로 받는다. 한 번에 하나만 녹화한다.
녹화 부품(Qt 멀티미디어)은 실제로 녹화할 때만 불러와 앱 시작이 느려지지 않게 한다.
"""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QRect, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from ..i18n import tr
from ..recorder import recording_path

log = logging.getLogger(__name__)
_TICK_MS = 250
_STOP_WAIT_MS = 5000  # 앱을 끌 때 저장이 끝나기를 기다리는 최대 시간


class RecordingController(QObject):
    state_changed = Signal(bool)     # 녹화 중이면 True(트레이 메뉴 글자를 바꾼다)
    saved = Signal(Path, int)        # 저장한 파일, 녹화 길이(ms)
    failed = Signal(str)

    def __init__(self, folder: Callable[[], Path | None], mic: Callable[[], bool],
                 system_audio: Callable[[], bool] = lambda: True) -> None:
        """folder: 저장 폴더(처음이면 묻는다, 취소하면 None). mic·system_audio: 마이크·컴퓨터 소리 녹음 여부(설정)."""
        super().__init__()
        self._folder, self._mic, self._system_audio = folder, mic, system_audio
        self._picker = None
        self._recorder = None
        self._bar = None
        self._frame = None
        self._after_stop: Callable[[], None] | None = None
        self._tick = QTimer(self, interval=_TICK_MS, timeout=self._update_bar)

    @property
    def recording(self) -> bool:
        return self._recorder is not None

    def toggle(self) -> None:
        """단축키·트레이 메뉴: 녹화 중이면 끝내고, 아니면 영역 고르기를 시작한다."""
        if self.recording:
            self.stop()
        elif self._picker is None:
            self._pick()

    def stop(self, then: Callable[[], None] | None = None) -> None:
        """녹화를 끝내고 저장한다. then: 저장이 끝난 뒤(또는 녹화 중이 아니면 바로) 할 일."""
        if not self.recording:
            if then:
                then()
            return
        self._after_stop = then
        self._recorder.stop()
        if then:  # 저장이 끝나지 않아도 너무 오래 붙잡지 않는다
            QTimer.singleShot(_STOP_WAIT_MS, self._run_after_stop)

    # ---- 고르기 ----
    def _pick(self) -> None:
        from .capture_overlay import CaptureSession

        self._picker = CaptureSession(record=True)
        self._picker.captured.connect(self._on_area)
        self._picker.failed.connect(self.failed)
        self._picker.finished.connect(self._on_pick_finished)
        self._picker.start()

    def _on_pick_finished(self) -> None:
        self._picker = None

    def _on_area(self, _image, area: QRect) -> None:
        screen = QGuiApplication.screenAt(area.center()) or QGuiApplication.primaryScreen()
        folder = self._folder()
        if folder is None:  # 저장 폴더 고르기를 취소
            return
        try:
            path = recording_path(folder, datetime.now())
        except OSError as e:
            self.failed.emit(tr("저장 폴더를 쓸 수 없습니다: {error}").format(error=e))
            return
        try:
            from .record_bar import RecordBar, RegionFrame
            from .screen_recorder import ScreenRecorder
        except ImportError as e:  # 녹화 부품이 빠진 배포본
            log.warning("녹화 부품을 불러오지 못함: %r", e)
            self.failed.emit(tr("이 버전에는 화면 녹화 부품이 없습니다. 새 버전을 설치해 주세요."))
            return
        recorder = ScreenRecorder(screen, area, path, self._mic(), self._system_audio())
        self._start(recorder, RecordBar, RegionFrame, area, screen)

    # ---- 녹화 ----
    def _start(self, recorder, bar_cls, frame_cls, area: QRect, screen) -> None:
        self._recorder = recorder
        recorder.finished.connect(self._on_saved)
        recorder.failed.connect(self._on_failed)
        self._bar = bar_cls(recorder.has_mic, self._mic())
        self._bar.pause_toggled.connect(self._toggle_pause)
        self._bar.stop_requested.connect(self.stop)
        self._bar.mic_toggled.connect(recorder.set_mic)
        if area != screen.geometry():
            self._frame = frame_cls(area)
            self._frame.show()
        self._bar.show_for(area, screen.geometry())
        self._tick.start()
        self.state_changed.emit(True)
        recorder.start()

    def _toggle_pause(self) -> None:
        if self._recorder is None:
            return
        if self._recorder.paused:
            self._recorder.resume()
        else:
            self._recorder.pause()
        self._bar.set_paused(self._recorder.paused)

    def _update_bar(self) -> None:
        if self._recorder is not None and self._bar is not None:
            self._bar.set_elapsed(self._recorder.elapsed_ms())

    def _on_saved(self, path: Path) -> None:
        length = self._recorder.elapsed_ms() if self._recorder else 0
        self._cleanup()
        self.saved.emit(path, length)
        self._run_after_stop()

    def _on_failed(self, message: str) -> None:
        self._cleanup()
        self.failed.emit(message)
        self._run_after_stop()

    def _run_after_stop(self) -> None:
        then, self._after_stop = self._after_stop, None
        if then:
            then()

    def _cleanup(self) -> None:
        self._tick.stop()
        for w in (self._bar, self._frame):
            if w is not None:
                w.close()
                w.deleteLater()
        self._bar = self._frame = None
        if self._recorder is not None:
            self._recorder.deleteLater()
            self._recorder = None
        self.state_changed.emit(False)
