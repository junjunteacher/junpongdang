"""화면 녹화 엔진: Qt 멀티미디어로 모니터 화면(+컴퓨터 소리·마이크)을 MP4(H.264·AAC)로 저장한다.

H.264는 Windows에 들어 있는 인코더(Media Foundation)를 쓴다(따로 받지 않고 특허 걱정 없음).
- 모니터 전체: 화면 캡처를 녹화기에 바로 연결(가볍다).
- 고른 영역: 화면 프레임을 받아 그 부분만 잘라 녹화기에 넣는다.
녹화 막대(record_bar.py)와 영역 테두리는 화면 녹화에 찍히지 않게 따로 표시한다.
"""
from __future__ import annotations

import ctypes
import logging
import os
from pathlib import Path

import PySide6

from PySide6.QtCore import QElapsedTimer, QObject, QRect, Qt, QUrl, Signal
from PySide6.QtGui import QImage, QScreen
from PySide6.QtMultimedia import (QMediaCaptureSession, QMediaDevices, QMediaFormat, QMediaRecorder,
                                  QScreenCapture, QVideoFrame, QVideoFrameFormat, QVideoFrameInput, QVideoSink)

from ..i18n import tr
from ..recorder import MIN_SIDE, frame_rect, tag_bt601
from .audio_mixer import AudioMixer

log = logging.getLogger(__name__)


def screen_pixels(screen: QScreen) -> tuple[int, int]:
    """모니터의 실제 픽셀 크기(화면 캡처 프레임 크기). 배율 150%면 논리 크기의 1.5배."""
    g, dpr = screen.geometry(), screen.devicePixelRatio()
    return round(g.width() * dpr), round(g.height() * dpr)


def ensure_std_streams() -> None:
    """표준 입출력 번호(0·1·2)가 닫혀 있으면 NUL로 열어 둔다.

    콘솔 없이 실행(pythonw)하면 2번(오류 출력)이 닫혀 있어, 녹화 파일이 그 번호를 받는다.
    그러면 FFmpeg가 남기는 기록 문구가 오류 출력 대신 MP4 파일 앞에 섞여 파일이 깨진다.
    """
    for fd in (0, 1, 2):
        try:
            os.fstat(fd)
        except OSError:
            null = os.open(os.devnull, os.O_RDWR)
            if null != fd:
                os.dup2(null, fd)
                os.close(null)


_AV_LOG_QUIET = -8


def silence_ffmpeg() -> None:
    """FFmpeg(Qt 녹화 부품)의 기록 문구를 끈다. 문구가 오류 출력으로 가는데, 그 통로가 엉뚱한 파일을 가리키면
    (콘솔 없는 실행·테스트 도구의 출력 가로채기) 녹화 파일 앞에 섞여 파일이 깨진다."""
    for dll in Path(PySide6.__file__).parent.glob("avutil-*.dll"):
        try:
            ctypes.CDLL(str(dll)).av_log_set_level(_AV_LOG_QUIET)
        except (OSError, AttributeError) as e:
            log.warning("FFmpeg 기록 끄기 실패: %r", e)


def has_microphone() -> bool:
    return bool(QMediaDevices.audioInputs())


class ScreenRecorder(QObject):
    started = Signal()
    finished = Signal(Path)   # 저장한 파일
    failed = Signal(str)      # 사용자에게 보일 이유

    def __init__(self, screen: QScreen, area: QRect, path: Path, mic: bool, system_audio: bool = True) -> None:
        super().__init__()
        ensure_std_streams()
        silence_ffmpeg()
        self.path = path
        self._screen = screen
        self._region = area != screen.geometry()  # 모니터 전체가 아니면 잘라서 넣는다
        self._clock = QElapsedTimer()
        self._paused_ms = 0      # 일시정지로 쉰 시간(합계)
        self._pause_clock = QElapsedTimer()
        self._stopping = False
        self._failed = False
        self._announced = False
        self._final_ms: int | None = None  # 정지한 순간의 길이(그 뒤로는 늘지 않게)

        self._recorder = QMediaRecorder()
        fmt = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
        fmt.setVideoCodec(QMediaFormat.VideoCodec.H264)
        fmt.setAudioCodec(QMediaFormat.AudioCodec.AAC)
        self._recorder.setMediaFormat(fmt)
        self._recorder.setQuality(QMediaRecorder.Quality.HighQuality)
        self._recorder.setOutputLocation(QUrl.fromLocalFile(str(path)))
        self._recorder.errorOccurred.connect(self._on_recorder_error)
        self._recorder.recorderStateChanged.connect(self._on_state)

        self._session = QMediaCaptureSession()
        self._session.setRecorder(self._recorder)
        # 소리: 컴퓨터 소리와 마이크를 섞어 넣는다(audio_mixer.py)
        self._has_mic = mic and has_microphone()
        self._audio = AudioMixer(system_audio, self._has_mic)
        if self._audio.active:
            self._session.setAudioBufferInput(self._audio.input)
            self._audio.failed.connect(self._on_audio_failed)

        self._capture = QScreenCapture()
        self._capture.setScreen(screen)
        self._capture.errorOccurred.connect(self._on_capture_error)
        if self._region:
            pixels = screen_pixels(screen)
            g = screen.geometry()
            self._crop = QRect(*frame_rect((area.x(), area.y(), area.width(), area.height()),
                                           (g.x(), g.y(), g.width(), g.height()), pixels))
            self._source = QMediaCaptureSession()  # 화면 → 프레임 받기 → 잘라서 녹화기로
            self._source.setScreenCapture(self._capture)
            self._sink = QVideoSink()
            self._source.setVideoSink(self._sink)
            # 넣는 프레임과 같은 바이트 순서(RGBX)로 알려야 빨강·파랑이 뒤바뀌지 않는다
            self._input = QVideoFrameInput(QVideoFrameFormat(self._crop.size(),
                                                             QVideoFrameFormat.PixelFormat.Format_RGBX8888))
            self._session.setVideoFrameInput(self._input)
            self._sink.videoFrameChanged.connect(self._on_frame)
        else:
            self._crop = QRect(0, 0, *screen_pixels(screen))
            self._session.setScreenCapture(self._capture)

    # ---- 조작 ----
    @property
    def size(self) -> tuple[int, int]:
        return self._crop.width(), self._crop.height()

    @property
    def has_mic(self) -> bool:
        return self._has_mic

    @property
    def paused(self) -> bool:
        return self._pause_clock.isValid()

    def start(self) -> None:
        if min(self.size) < MIN_SIDE:
            self._fail(tr("녹화할 영역이 너무 작습니다."))
            return
        self._capture.setActive(True)
        self._recorder.record()
        self._audio.start()
        self._clock.start()

    def pause(self) -> None:
        if self.paused or self._stopping:
            return
        self._recorder.pause()
        self._audio.paused = True
        self._pause_clock.start()

    def resume(self) -> None:
        if not self.paused:
            return
        self._paused_ms += self._pause_clock.elapsed()
        self._pause_clock.invalidate()
        self._audio.paused = False
        self._recorder.record()

    def set_mic(self, on: bool) -> None:
        self._audio.mic_on = on and self._has_mic

    def elapsed_ms(self) -> int:
        """녹화된 길이(일시정지한 시간은 빼고)."""
        if self._final_ms is not None:
            return self._final_ms
        if not self._clock.isValid():
            return 0
        paused = self._paused_ms + (self._pause_clock.elapsed() if self.paused else 0)
        return max(0, self._clock.elapsed() - paused)

    def stop(self) -> None:
        if self._stopping:
            return
        self._stopping = True
        self._final_ms = self.elapsed_ms()
        if self.paused:
            self.resume()  # 일시정지 상태에서 끝내도 그때까지 녹화한 내용을 저장
        self._audio.stop()
        self._recorder.stop()

    # ---- 내부 ----
    def _on_frame(self, frame: QVideoFrame) -> None:
        if self.paused or self._stopping:
            return
        image = frame.toImage()
        if image.isNull():
            return
        part = image.copy(self._crop)
        if part.size() != self._crop.size():  # 모니터 배율이 녹화 중에 바뀐 경우
            part = part.scaled(self._crop.size(), Qt.AspectRatioMode.IgnoreAspectRatio)
        part = part.convertToFormat(QImage.Format.Format_RGBX8888)
        out = QVideoFrame(part)
        out.setStartTime(self.elapsed_ms() * 1000)  # 마이크로초
        self._input.sendVideoFrame(out)  # 녹화기가 바쁘면 그 프레임은 건너뛴다

    def _on_state(self, state) -> None:
        if state == QMediaRecorder.RecorderState.RecordingState and not self._announced:
            self._announced = True  # 일시정지 뒤 다시 녹화할 때는 알리지 않는다
            self.started.emit()
        elif state == QMediaRecorder.RecorderState.StoppedState:
            self._capture.setActive(False)
            if self._failed:
                return
            if self.path.exists() and self.path.stat().st_size > 0:
                self._tag_colors()
                self.finished.emit(self.path)
            else:
                self._fail(tr("녹화 파일이 만들어지지 않았습니다."))

    def _on_audio_failed(self, message: str) -> None:
        log.warning("녹화 소리: %s", message)  # 영상은 계속 녹화한다

    def _tag_colors(self) -> None:
        """색 정보 표시를 넣는다(recorder.tag_bt601). 실패해도 영상은 그대로 둔다(색만 조금 다르게 보일 수 있다)."""
        try:
            tag_bt601(self.path)
        except (OSError, ValueError) as e:
            log.warning("녹화 파일 색 정보 표시 실패: %r", e)

    def _on_recorder_error(self, error, message: str) -> None:
        log.warning("녹화 오류 %s: %s", error, message)
        self._fail(tr("녹화하지 못했습니다: {message}").format(message=message))

    def _on_capture_error(self, error, message: str) -> None:
        log.warning("화면 캡처 오류 %s: %s", error, message)
        self._fail(tr("화면을 가져오지 못했습니다: {message}").format(message=message))

    def _fail(self, message: str) -> None:
        if self._failed:
            return
        self._failed = True
        self._audio.stop()
        self._capture.setActive(False)
        if self._recorder.recorderState() != QMediaRecorder.RecorderState.StoppedState:
            self._recorder.stop()
        self.failed.emit(message)
