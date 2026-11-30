"""화면 녹화의 소리: 컴퓨터 소리(스피커로 나가는 소리)와 마이크를 받아 섞어 녹화기에 넣는다.

Qt의 마이크 입력은 컴퓨터 소리를 받지 못해, Windows 오디오(WASAPI)를 직접 읽는 soundcard(BSD)를 쓴다.
읽기는 별도 스레드에서 하고, 섞은 소리는 신호로 화면 스레드에 넘겨 QAudioBufferInput에 넣는다.
"""
from __future__ import annotations

import logging
import threading
import warnings
from collections import deque

import numpy as np
from PySide6.QtCore import QByteArray, QObject, Signal
from PySide6.QtMultimedia import QAudioBuffer, QAudioBufferInput, QAudioFormat

from ..i18n import tr

log = logging.getLogger(__name__)
RATE = 48_000
CHANNELS = 2
BLOCK = 960  # 20ms씩 읽는다


def audio_format() -> QAudioFormat:
    fmt = QAudioFormat()
    fmt.setSampleRate(RATE)
    fmt.setChannelCount(CHANNELS)
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Float)
    return fmt


def mix(blocks: list[np.ndarray]) -> np.ndarray:
    """여러 소리를 더하고 -1~1로 자른다(넘치면 찢어지는 소리 대신 살짝 눌린 소리)."""
    if not blocks:
        return np.zeros((BLOCK, CHANNELS), np.float32)
    out = np.zeros((min(len(b) for b in blocks), CHANNELS), np.float32)
    for b in blocks:
        out += b[:len(out)]
    return np.clip(out, -1.0, 1.0)


def _stereo(block: np.ndarray) -> np.ndarray:
    block = np.asarray(block, np.float32)
    if block.ndim == 1:
        block = block[:, None]
    if block.shape[1] == 1:
        return np.repeat(block, CHANNELS, axis=1)
    return block[:, :CHANNELS]


class SoundBuffer:
    """다른 스레드가 읽어 넣은 소리를 순서대로 모아 두었다가 필요한 만큼 꺼낸다."""

    def __init__(self, max_frames: int = RATE // 2) -> None:
        self._parts: deque[np.ndarray] = deque()
        self._frames = 0
        self._max = max_frames  # 이보다 많이 쌓이면(두 장치의 시계 차이) 오래된 소리를 버린다
        self._lock = threading.Lock()

    def push(self, block: np.ndarray) -> None:
        with self._lock:
            self._parts.append(block)
            self._frames += len(block)
            while self._frames > self._max and self._parts:
                self._frames -= len(self._parts.popleft())

    def take(self, frames: int) -> np.ndarray:
        """frames만큼 꺼낸다. 모자라면 뒤를 조용히(0) 채운다. 남은 부분은 맨 앞에 그대로 둔다."""
        out = np.zeros((frames, CHANNELS), np.float32)
        filled = 0
        with self._lock:
            while filled < frames and self._parts:
                part = self._parts.popleft()
                n = min(frames - filled, len(part))
                out[filled:filled + n] = part[:n]
                filled += n
                self._frames -= n
                if n < len(part):
                    self._parts.appendleft(part[n:])
        return out


class AudioMixer(QObject):
    """start() 하면 읽기 시작. 일시정지 중에는 버리고, 보낸 양으로 시각을 매겨 영상과 맞춘다."""

    _block_ready = Signal(bytes)
    failed = Signal(str)

    def __init__(self, system: bool, mic: bool) -> None:
        super().__init__()
        self.input = QAudioBufferInput(audio_format())
        self._fmt = audio_format()
        self._want_system, self._want_mic = system, mic
        self.mic_on = mic
        self.paused = False
        self._stop = threading.Event()
        self._frames_sent = 0
        self._thread: threading.Thread | None = None
        self._block_ready.connect(self._send)

    @property
    def active(self) -> bool:
        return self._want_system or self._want_mic

    def start(self) -> None:
        if not self.active:
            return
        self._thread = threading.Thread(target=self._run, name="record-audio", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)

    # ---- 읽기 스레드 ----
    # 장치마다 스레드 하나로 쉬지 않고 읽는다(한 스레드가 번갈아 읽으면 마이크를 제때 못 읽어 소리가 끊긴다).
    # 기준 장치(컴퓨터 소리가 있으면 그것, 아니면 마이크)가 20ms를 읽을 때마다 다른 장치의 쌓인 소리를 더한다.
    def _open(self):
        import soundcard as sc  # 녹화할 때만 불러온다

        devices = []
        if self._want_system:
            speaker = sc.default_speaker()
            loop = sc.get_microphone(id=str(speaker.name), include_loopback=True)
            devices.append(("system", loop.recorder(samplerate=RATE, channels=CHANNELS, blocksize=BLOCK)))
        if self._want_mic:
            try:
                devices.append(("mic", sc.default_microphone().recorder(samplerate=RATE, blocksize=BLOCK)))
            except Exception as e:  # 마이크가 없거나 막혀 있으면 컴퓨터 소리만
                log.warning("마이크를 열지 못함: %r", e)
        return devices

    def _run(self) -> None:
        warnings.filterwarnings("ignore", message="data discontinuity")  # 장치가 잠깐 쉬는 경우(소리 없음)
        try:
            devices = [(name, rec, rec.__enter__()) for name, rec in self._open()]
        except Exception as e:
            log.warning("소리 장치를 열지 못함: %r", e)
            self.failed.emit(tr("소리를 녹음할 장치를 열지 못했습니다. 영상만 녹화됩니다."))
            return
        if not devices:
            return
        (master_name, _, master), others = devices[0], devices[1:]
        buffers = {name: SoundBuffer() for name, _, _ in others}
        readers = [threading.Thread(target=self._read_into, args=(r, buffers[name]), daemon=True)
                   for name, _, r in others]
        for th in readers:
            th.start()
        try:
            while not self._stop.is_set():
                blocks = [self._use(master_name, _stereo(master.record(numframes=BLOCK)))]
                for name, buf in buffers.items():
                    blocks.append(self._use(name, buf.take(BLOCK)))
                if not self.paused:
                    self._block_ready.emit(mix([b for b in blocks if b is not None]).tobytes())
        except Exception as e:
            log.warning("소리 녹음 중 오류: %r", e)
        finally:
            self._stop.set()
            for th in readers:
                th.join(timeout=1)
            for _, rec, _ in devices:
                rec.__exit__(None, None, None)

    def _read_into(self, recorder, buf: SoundBuffer) -> None:
        try:
            while not self._stop.is_set():
                buf.push(_stereo(recorder.record(numframes=BLOCK)))
        except Exception as e:
            log.warning("소리 장치 읽기 오류: %r", e)

    def _use(self, name: str, block: np.ndarray) -> np.ndarray | None:
        return None if name == "mic" and not self.mic_on else block

    # ---- 화면 스레드 ----
    def _send(self, data: bytes) -> None:
        start_us = self._frames_sent * 1_000_000 // RATE
        self._frames_sent += len(data) // (4 * CHANNELS)
        self.input.sendAudioBuffer(QAudioBuffer(QByteArray(data), self._fmt, start_us))
