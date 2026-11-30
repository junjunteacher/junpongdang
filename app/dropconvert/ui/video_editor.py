"""영상 자르기·붙이기 창: 영상을 재생하며 남길 구간을 고르고, 여러 영상을 순서대로 이어 MP4로 저장한다.

편집 칸(Q 메뉴)에 영상을 놓거나 이 창에 끌어 넣는다. 저장은 converter/video_edit.py(Windows 기본 영상 편집)가 하고,
원본은 그대로 둔 채 첫 영상 옆에 `이름_편집.mp4`로 만든다.
"""
from __future__ import annotations

import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem,
                               QProgressBar, QPushButton, QVBoxLayout, QWidget)

from .. import APP_NAME
from ..converter import ConversionError
from ..converter.video_edit import MIN_CLIP_MS, VIDEO_EXTS, Clip, is_video, render
from ..i18n import tr
from . import icons
from .icon import make_icon
from .range_slider import RangeSlider
from .seek_bar import SeekBar
from .video_view import VideoView
from .theme import (ACCENT, ACCENT_HOVER, ACCENT_SOFT, BACKGROUND, DANGER, FILL, HAIRLINE, INK, ON_ACCENT,
                    SECONDARY, SURFACE, ui_font)

def clip_time(ms: int) -> str:
    """편집용 시간: `분:초.0.1초` (예: 01:05.3)."""
    ms = max(0, ms)
    return f"{ms // 60000:02d}:{ms // 1000 % 60:02d}.{ms // 100 % 10}"


_UNDO_LIMIT = 30  # 되돌리기 기억 수

VIDEO_FILTER = tr("동영상") + " (" + " ".join(f"*{e}" for e in sorted(VIDEO_EXTS)) + ")"


@dataclass
class _Item:
    """목록의 영상 하나와 남길 구간(ms). 길이는 불러온 뒤에 채운다."""
    path: Path
    duration: int = 0
    start: int = 0
    end: int = 0

    def label(self, n: int) -> str:
        span = (f"{clip_time(self.start)} ~ {clip_time(self.end)}  ({clip_time(self.end - self.start)})"
                if self.duration else tr("길이 확인 중…"))
        return f"{n}.  {self.path.name}\n     {span}"


class VideoEditor(QWidget):
    saved = Signal(Path)
    _progress = Signal(float)
    _done = Signal(object)  # 저장한 Path 또는 오류 문구(str)

    def __init__(self, paths: list[Path] | None = None) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.setWindowTitle(f"{APP_NAME} " + tr("영상 자르기·붙이기"))
        self.setWindowIcon(make_icon())
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAcceptDrops(True)
        self.setMinimumSize(980, 600)  # 노트북(세로 720)에서도 버튼이 다 보이게
        self.resize(1180, 760)
        self.setFont(ui_font(15))
        self._current: _Item | None = None
        self._probe_queue: list[_Item] = []
        self._cancel: threading.Event | None = None
        self._last_saved: Path | None = None
        self._stop_at: int | None = None  # 구간 미리 보기: 여기서 멈춘다
        self._build()
        self._player = QMediaPlayer(self)
        self._audio = QAudioOutput(self)
        self._player.setAudioOutput(self._audio)
        self._player.setVideoSink(self._video.sink)
        self._player.positionChanged.connect(self._on_position)
        self._player.durationChanged.connect(self._on_duration)
        self._player.playbackStateChanged.connect(lambda _s: self._refresh_play())
        self._player.errorOccurred.connect(
            lambda _e, msg: self._status(tr("재생할 수 없습니다: {msg}").format(msg=msg), error=True))
        self._prober = QMediaPlayer(self)  # 목록의 다른 영상 길이를 미리 알아 둔다(소리·화면 없이)
        self._prober.durationChanged.connect(self._on_probed)
        self._prober.errorOccurred.connect(lambda *_: self._on_probe_failed())
        self._progress.connect(lambda v: self._bar.setValue(int(v)))
        self._done.connect(self._on_done)
        self._refresh_play()
        self._history: list[list[_Item]] = []  # 되돌리기: 바꾸기 전 목록
        for keys, slot in (("Space", self._toggle_play), ("S", self._split), ("Delete", self._remove),
                           (QKeySequence.StandardKey.Undo, self._undo), ("F1", self.show_help)):
            QShortcut(QKeySequence(keys), self, slot)
        self.add_files(paths or [])

    # ---- 화면 ----
    def _build(self) -> None:
        self.setStyleSheet(f"""
            QWidget {{ color: {INK}; }}
            VideoEditor {{ background: {BACKGROUND}; }}
            QLabel {{ background: transparent; }}
            QListWidget {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: 12px; padding: 4px; }}
            QListWidget::item {{ padding: 8px; border-radius: 8px; }}
            QListWidget::item:selected {{ background: {ACCENT_SOFT}; color: {INK}; }}
            QPushButton {{ border: none; border-radius: 12px; padding: 0 16px; min-height: 44px; max-height: 44px; }}
            QPushButton#primary {{ background: {ACCENT}; color: {ON_ACCENT}; border-radius: 22px; padding: 0 26px; }}
            QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
            QPushButton#primary:disabled {{ background: {HAIRLINE}; color: {SECONDARY}; }}
            QPushButton#cut {{ background: {ACCENT}; color: {ON_ACCENT}; padding: 0 20px; }}
            QPushButton#cut:hover {{ background: {ACCENT_HOVER}; }}
            QPushButton#tool {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; }}
            QPushButton#tool:hover {{ background: {FILL}; border-color: {ACCENT}; }}
            QPushButton#help {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: 22px; padding: 0 18px; }}
            QPushButton#help:hover {{ background: {FILL}; border-color: {ACCENT}; }}
            QPushButton#text {{ background: transparent; color: {ACCENT}; padding: 0 10px; }}
            QPushButton#text:hover {{ background: {FILL}; }}
            QPushButton:focus {{ border: 2px solid {ACCENT}; }}
            QProgressBar {{ background: {ACCENT_SOFT}; border: none; border-radius: 4px; max-height: 8px; }}
            QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
        """)
        # 좌우 두 칸: 왼쪽은 보고 자르기(영상·재생 위치·남길 구간·버튼), 오른쪽은 조각 목록과 저장.
        # 세로가 낮은 노트북(720)에서도 모든 버튼이 보이도록 위아래로 쌓지 않는다.
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 16)
        root.setSpacing(8)
        head = QHBoxLayout()
        title = QLabel(tr("영상 자르기·붙이기"))
        title.setFont(ui_font(21, QFont.Weight.DemiBold))
        head.addWidget(title)
        head.addStretch()
        help_button = self._tool("help", tr("도움말"), self.show_help, tip=tr("사용법 보기 (F1)"))
        help_button.setObjectName("help")
        head.addWidget(help_button)
        root.addLayout(head)
        root.addWidget(self._muted(tr("① 재생하다 자를 곳에서 [여기서 자르기]  ② 필요 없는 조각은 [이 조각 빼기]  "
                                      "③ [MP4로 저장] — 남은 조각이 목록 순서대로 붙습니다.")))
        body = QHBoxLayout()
        body.setSpacing(16)
        root.addLayout(body, 1)

        left = QVBoxLayout()
        left.setSpacing(6)
        body.addLayout(left, 3)
        self._video = VideoView()  # 직접 그리는 재생 화면(다른 위젯을 덮지 않는다)
        left.addWidget(self._video, 1)
        # 재생 위치: 지금 어디를 보고 있는지(동영상 플레이어의 진행 막대). 누르거나 끌어서 이동
        self._seek = SeekBar(clip_time)
        self._seek.seek_requested.connect(lambda ms: self._player.setPosition(ms))
        left.addWidget(self._seek)
        keep = QHBoxLayout()
        self._time = QLabel("00:00.0 / 00:00.0")
        self._time.setFont(ui_font(15, QFont.Weight.DemiBold))
        self._time.setMinimumWidth(170)
        keep.addWidget(self._time)
        keep_title = QLabel(tr("남길 구간"))
        keep_title.setFont(ui_font(14, QFont.Weight.DemiBold))
        keep.addWidget(keep_title)
        self._slider = RangeSlider()
        self._slider.range_changed.connect(self._on_range)
        self._slider.seek_requested.connect(lambda ms: self._player.setPosition(ms))
        keep.addWidget(self._slider, 1)
        left.addLayout(keep)
        self._range_label = self._muted("")
        left.addWidget(self._range_label)
        # 자주 쓰는 순서대로 큰 버튼 두 줄: 재생·자르기·되돌리기 / 시작·끝 맞추기·미리 보기
        first = QHBoxLayout()
        first.setSpacing(8)
        self._play = self._tool("play", tr("재생"), self._toggle_play, tip=tr("재생·일시정지 (스페이스)"))
        first.addWidget(self._play)
        self._cut = self._tool("scissors", tr("여기서 자르기"), self._split, kind="cut",
                               tip=tr("지금 위치에서 영상을 두 조각으로 나눕니다 (S)"))
        first.addWidget(self._cut)
        first.addStretch()
        self._undo_button = self._tool("undo", tr("되돌리기"), self._undo,
                                       tip=tr("방금 한 자르기·빼기·순서 바꾸기를 취소 (Ctrl+Z)"))
        self._undo_button.setEnabled(False)
        first.addWidget(self._undo_button)
        left.addLayout(first)
        second = QHBoxLayout()
        second.setSpacing(8)
        second.addWidget(self._tool("mark-in", tr("시작을 여기로"), self._mark_start,
                                    tip=tr("이 조각이 지금 위치부터 시작하게 합니다(앞부분 버리기)")))
        second.addWidget(self._tool("mark-out", tr("끝을 여기로"), self._mark_end,
                                    tip=tr("이 조각이 지금 위치에서 끝나게 합니다(뒷부분 버리기)")))
        second.addWidget(self._tool("film", tr("조각 미리 보기"), self._preview_range,
                                    tip=tr("고른 조각만 처음부터 끝까지 재생")))
        second.addStretch()
        left.addLayout(second)

        right = QVBoxLayout()
        right.setSpacing(8)
        body.addLayout(right, 2)
        pieces = QLabel(tr("조각 목록"))
        pieces.setFont(ui_font(16, QFont.Weight.DemiBold))
        right.addWidget(pieces)
        right.addWidget(self._muted(tr("이 순서대로 붙습니다. 끌어서 순서를 바꿀 수 있습니다.")))
        self._list = QListWidget()
        self._list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)  # 끌어서 순서 바꾸기
        self._list.setFont(ui_font(15))
        self._list.setMinimumHeight(110)
        self._list.setMinimumWidth(300)
        self._list.currentItemChanged.connect(lambda cur, _prev: self._select(cur))
        self._list.model().rowsMoved.connect(lambda *_: self._renumber())
        right.addWidget(self._list, 1)
        grid = QGridLayout()
        grid.setSpacing(8)
        grid.addWidget(self._tool("plus", tr("영상 추가"), self._browse,
                                  tip=tr("뒤에 붙일 영상을 고릅니다(창에 끌어 넣어도 됩니다)")), 0, 0)
        grid.addWidget(self._tool("trash", tr("이 조각 빼기"), self._remove,
                                  tip=tr("고른 조각을 목록에서 뺍니다 (Delete). "
                                         "원본 파일은 그대로이고 되돌리기로 살릴 수 있습니다")),
                       0, 1)
        grid.addWidget(self._tool("arrow-up", tr("앞으로"), lambda: self._move(-1)), 1, 0)
        grid.addWidget(self._tool("arrow-down", tr("뒤로"), lambda: self._move(1)), 1, 1)
        right.addLayout(grid)
        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._bar.setTextVisible(False)
        self._bar.hide()
        right.addWidget(self._bar)
        self._state = self._muted("")
        right.addWidget(self._state)
        bottom = QHBoxLayout()
        self._total = QLabel("")
        self._total.setFont(ui_font(16, QFont.Weight.DemiBold))
        bottom.addWidget(self._total)
        bottom.addStretch()
        self._open = self._button(tr("저장 위치 열기"), "text", self._open_saved)
        self._open.hide()
        bottom.addWidget(self._open)
        right.addLayout(bottom)
        self._save = self._button(tr("MP4로 저장"), "primary", self._start_save)
        self._save.setFont(ui_font(17, QFont.Weight.DemiBold))
        right.addWidget(self._save)

    def show_help(self) -> None:
        """사용법 창([? 도움말] 버튼·F1). 재생 중이면 멈추고 연다."""
        from .video_help import VideoHelpDialog

        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        VideoHelpDialog(self).exec()

    def _button(self, text: str, kind: str, slot) -> QPushButton:
        b = QPushButton(text, objectName=kind)
        b.setFont(ui_font(16))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(slot)
        return b

    def _tool(self, icon: str, text: str, slot, kind: str = "tool", tip: str = "") -> QPushButton:
        """아이콘 + 글자 큰 버튼(누구나 알아보게 글자를 꼭 함께 쓴다)."""
        b = self._button(text, kind, slot)
        color = ON_ACCENT if kind == "cut" else INK
        b.setIcon(icons.icon(icon, color, SECONDARY, 22))
        b.setIconSize(QSize(22, 22))
        b.setFont(ui_font(16, QFont.Weight.DemiBold if kind == "cut" else QFont.Weight.Normal))
        b.setToolTip(tip or text)
        b.setAccessibleName(text)
        return b

    @staticmethod
    def _muted(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setFont(ui_font(14))
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color: {SECONDARY};")
        return lbl

    # ---- 목록 ----
    def _items(self) -> list[_Item]:
        return [self._list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self._list.count())]

    def add_files(self, paths: list[Path]) -> None:
        added = [Path(p) for p in paths if is_video(Path(p)) and Path(p).is_file()]
        for path in added:
            item = _Item(path)
            row = QListWidgetItem()
            row.setData(Qt.ItemDataRole.UserRole, item)
            self._list.addItem(row)
            self._probe_queue.append(item)
        self._renumber()
        if added and self._list.currentRow() < 0:
            self._list.setCurrentRow(0)
        self._probe_next()

    def _renumber(self) -> None:
        for i in range(self._list.count()):
            row = self._list.item(i)
            row.setText(row.data(Qt.ItemDataRole.UserRole).label(i + 1))
        items = self._items()
        self._total.setText(tr("모두 {time}").format(time=clip_time(sum(it.end - it.start for it in items)))
                            if items else "")
        self._save.setEnabled(bool(items) and all(it.duration for it in items) and self._cancel is None)

    def _remember(self) -> None:
        """지금 목록(조각과 구간)을 되돌리기용으로 남긴다."""
        self._history.append([_Item(it.path, it.duration, it.start, it.end) for it in self._items()])
        del self._history[:-_UNDO_LIMIT]
        self._undo_button.setEnabled(True)

    def _undo(self) -> None:
        if not self._history:
            return
        saved = self._history.pop()
        row = max(0, self._list.currentRow())
        self._list.clear()
        self._current = None
        for item in saved:
            entry = QListWidgetItem()
            entry.setData(Qt.ItemDataRole.UserRole, item)
            self._list.addItem(entry)
        self._renumber()
        if self._list.count():
            self._list.setCurrentRow(min(row, self._list.count() - 1))
        self._undo_button.setEnabled(bool(self._history))
        self._status(tr("되돌렸습니다."))

    def _browse(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, tr("붙일 영상 고르기"), "", VIDEO_FILTER)
        self.add_files([Path(f) for f in files])

    def _move(self, step: int) -> None:
        row = self._list.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self._list.count():
            return
        self._remember()
        item = self._list.takeItem(row)
        self._list.insertItem(target, item)
        self._list.setCurrentRow(target)
        self._renumber()

    def _remove(self) -> None:
        row = self._list.currentRow()
        if row < 0:
            return
        self._remember()
        removed = self._list.takeItem(row).data(Qt.ItemDataRole.UserRole)
        if removed is self._current:
            self._player.stop()
            self._player.setSource(QUrl())
            self._current = None
            self._slider.set_duration(0)
            self._update_range_label()
        self._renumber()

    # ---- 길이 미리 알아 두기 ----
    def _probe_next(self) -> None:
        while self._probe_queue and self._probe_queue[0].duration:
            self._probe_queue.pop(0)
        if self._probe_queue and self._prober.source().isEmpty():
            self._prober.setSource(QUrl.fromLocalFile(str(self._probe_queue[0].path)))

    def _on_probed(self, duration: int) -> None:
        if not self._probe_queue or duration <= 0:
            return
        item = self._probe_queue.pop(0)
        self._set_duration(item, duration)
        QTimer.singleShot(0, self._probe_after)  # 재생기 신호 처리 중에 원본을 바꾸면 Qt가 멈춘다

    def _on_probe_failed(self) -> None:
        if not self._probe_queue:
            return
        item = self._probe_queue.pop(0)
        self._status(tr("{name}: 열 수 없는 영상이라 목록에서 뺐습니다.").format(name=item.path.name), error=True)
        for i in range(self._list.count()):
            if self._list.item(i).data(Qt.ItemDataRole.UserRole) is item:
                self._list.takeItem(i)
                break
        self._renumber()
        QTimer.singleShot(0, self._probe_after)

    def _probe_after(self) -> None:
        self._prober.setSource(QUrl())
        self._probe_next()

    def _set_duration(self, item: _Item, duration: int) -> None:
        if item.duration:
            return
        item.duration, item.start, item.end = duration, 0, duration
        self._renumber()

    # ---- 재생·구간 ----
    def _select(self, row: QListWidgetItem | None) -> None:
        item = row.data(Qt.ItemDataRole.UserRole) if row else None
        if item is None or item is self._current:
            return
        self._current = item
        self._player.stop()
        self._player.setSource(QUrl.fromLocalFile(str(item.path)))
        self._slider.set_duration(item.duration)
        self._slider.set_range(item.start, item.end)
        self._seek.set_duration(item.duration)
        self._update_range_label()

    def _on_duration(self, duration: int) -> None:
        item = self._current
        if item is None or duration <= 0:
            return
        self._set_duration(item, duration)
        self._slider.set_duration(item.duration)
        self._slider.set_range(item.start, item.end)
        self._seek.set_duration(item.duration)
        self._update_range_label()

    def _on_position(self, ms: int) -> None:
        self._slider.set_position(ms)
        self._seek.set_position(ms)
        duration = self._current.duration if self._current else 0
        self._time.setText(f"{clip_time(ms)} / {clip_time(duration)}")
        if self._stop_at is not None and ms >= self._stop_at:
            self._stop_at = None
            self._player.pause()

    def _toggle_play(self) -> None:
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            self._stop_at = None
            self._player.play()

    def _preview_range(self) -> None:
        if self._current is None:
            return
        self._player.setPosition(self._current.start)
        self._stop_at = self._current.end
        self._player.play()

    def _refresh_play(self) -> None:
        playing = self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        self._play.setIcon(icons.icon("pause" if playing else "play", INK, SECONDARY, 22))
        self._play.setText(tr("일시정지") if playing else tr("재생"))
        self._play.setToolTip(tr("일시정지") if playing else tr("재생"))

    def _split(self) -> None:
        """지금 위치에서 고른 조각을 둘로 나눈다(같은 원본 파일, 앞 조각·뒤 조각)."""
        item, row = self._current, self._list.currentRow()
        pos = self._player.position()
        if item is None or row < 0 or not item.duration:
            return
        if not item.start + MIN_CLIP_MS <= pos <= item.end - MIN_CLIP_MS:
            self._status(tr("조각의 처음·끝과 너무 가까운 곳은 자를 수 없습니다. 재생 위치를 옮겨 주세요."), error=True)
            return
        self._remember()
        front = _Item(item.path, item.duration, item.start, pos)
        back = _Item(item.path, item.duration, pos, item.end)
        self._list.item(row).setData(Qt.ItemDataRole.UserRole, front)
        new_row = QListWidgetItem()
        new_row.setData(Qt.ItemDataRole.UserRole, back)
        self._list.insertItem(row + 1, new_row)
        self._current = front  # 같은 영상이라 다시 불러오지 않는다
        self._slider.set_range(front.start, front.end)
        self._update_range_label()
        self._renumber()
        self._status(tr("{time}에서 두 조각으로 나눴습니다. 필요 없는 조각을 골라 [이 조각 빼기]를 누르세요.")
                     .format(time=clip_time(pos)))

    def _mark_start(self) -> None:
        if self._current and self._current.duration:
            self._apply_range(min(self._player.position(), self._current.end), self._current.end)

    def _mark_end(self) -> None:
        if self._current and self._current.duration:
            self._apply_range(self._current.start, max(self._player.position(), self._current.start))

    def _apply_range(self, start: int, end: int) -> None:
        self._slider.set_range(start, end)
        self._on_range(*self._slider.range())

    def _on_range(self, start: int, end: int) -> None:
        if self._current is None:
            return
        self._current.start, self._current.end = start, end
        self._update_range_label()
        self._renumber()

    def _update_range_label(self) -> None:
        item = self._current
        if item is None or not item.duration:
            self._range_label.setText("")
            self._seek.set_keep(0, 0)
            return
        self._seek.set_keep(item.start, item.end)
        self._range_label.setText(tr("고른 조각: {start} ~ {end}  ({length})  · 파란 손잡이를 끌어 앞뒤를 줄일 수도 있습니다")
                                  .format(start=clip_time(item.start), end=clip_time(item.end),
                                          length=clip_time(item.end - item.start)))

    # ---- 저장 ----
    def clips(self) -> list[Clip]:
        return [Clip(it.path, it.start, it.end) for it in self._items()]

    def _start_save(self) -> None:
        items = self._items()
        if not items or not all(it.duration for it in items):
            return
        clips = self.clips()
        self._player.pause()
        self._cancel = threading.Event()
        cancel = self._cancel
        self._save.setEnabled(False)
        self._open.hide()
        self._bar.setValue(0)
        self._bar.show()
        self._status(tr("저장하는 중… 영상 길이에 따라 몇 분 걸릴 수 있습니다."))

        def work() -> None:
            try:
                self._done.emit(render(clips, progress=self._progress.emit, cancel=cancel))
            except ConversionError as e:
                self._done.emit(str(e))
        threading.Thread(target=work, name="video-edit", daemon=True).start()

    def _on_done(self, result) -> None:
        self._cancel = None
        self._bar.hide()
        self._renumber()
        if isinstance(result, Path):
            self._last_saved = result
            self._status(tr("저장했습니다: {name}").format(name=result.name))
            self._open.show()
            self.saved.emit(result)
        else:
            self._status(str(result), error=True)

    def _open_saved(self) -> None:
        if self._last_saved and self._last_saved.exists():
            subprocess.Popen(["explorer", "/select,", str(self._last_saved)])

    def _status(self, text: str, error: bool = False) -> None:
        self._state.setStyleSheet(f"color: {DANGER if error else SECONDARY};")
        self._state.setText(text)

    # ---- 끌어 넣기·닫기 ----
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(is_video(Path(u.toLocalFile())) for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_files([Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()])
        e.acceptProposedAction()

    def closeEvent(self, e):
        if self._cancel is not None:  # 저장 중이면 멈춘다(만들다 만 파일은 지운다)
            self._cancel.set()
        self._player.stop()
        super().closeEvent(e)
