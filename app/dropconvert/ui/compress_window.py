"""영상 용량 줄이기 창(준퐁당 1.2): 화질은 지키고 용량만 줄인다(converter/video_compress.py).

- 영상을 끌어다 놓거나 [영상 추가], 변환 메뉴의 Size 칸에 영상을 놓으면 이 창이 열린다.
- 방식: 고화질 / 균형(추천) / 가장 작게 / 목표 용량(MB). 해상도·형식(H.264/H.265)·소리·그래픽 카드 압축.
- 끝나면 줄어든 비율과 화질 점수, [비교]로 같은 장면을 원본·결과 나란히 본다.
- FFmpeg는 영상 받기와 같은 부품. 없으면 이 창에서 설치한다.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from .. import APP_NAME, dl_engine
from ..converter import video_compress as vc
from ..converter.video_edit import VIDEO_EXTS
from ..i18n import tr
from .download_window import JobRow, _style, reveal
from .icon import make_icon, make_pixmap
from .stamp import Stamp
from .theme import ACCENT, FILL, INK, ON_ACCENT, RADIUS_BUTTON, SECONDARY, SUCCESS, ui_font

log = logging.getLogger(__name__)

MODE_LABELS = (("high", "고화질"), ("balanced", "균형 (추천)"), ("small", "가장 작게"), ("target", "목표 용량"))
MODE_NOTES = {
    "high": "눈으로 차이가 거의 없게. 원본이 큰 영상(휴대폰·화면 녹화)일수록 많이 줄어듭니다.",
    "balanced": "대부분의 수업 영상에 알맞습니다. 보통 원본의 30~60% 크기가 됩니다.",
    "small": "메신저·과제 제출처럼 용량이 중요할 때. 화질이 조금 낮아질 수 있습니다.",
    "target": "정한 용량 안에 맞춥니다(두 번 읽어 압축하므로 조금 더 걸립니다). 너무 작게 정하면 해상도를 낮춥니다.",
}
HEIGHT_LABELS = {0: "원본 크기 그대로", 1080: "1080p로 줄이기", 720: "720p로 줄이기", 480: "480p로 줄이기"}
CODEC_LABELS = {"h264": "H.264 MP4 (어디서나 재생)", "hevc": "H.265 MP4 (더 작게, 오래된 PC는 재생 안 될 수 있음)"}
AUDIO_LABELS = {"keep": "소리 그대로", "remove": "소리 빼기"}


def _extra_style() -> str:
    return f"""
QPushButton#segment {{ background: transparent; color: {SECONDARY}; border-radius: 9px; min-height: 38px; max-height: 38px;
                       padding: 0 10px; }}
QPushButton#segment:checked {{ background: {ACCENT}; color: {ON_ACCENT}; }}
QFrame#segments {{ background: {FILL}; border-radius: {RADIUS_BUTTON}px; }}
QDoubleSpinBox {{ background: {FILL}; color: {INK}; border: 2px solid transparent; border-radius: 10px; padding: 0 10px;
                  min-height: 38px; }}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0px; border: none; image: none; }}
QWidget#drop {{ background: transparent; }}
"""


class _Bridge(QObject):
    progress = Signal(int, float, str)
    finished = Signal(int, object)
    probed = Signal(int, object)
    install_progress = Signal(int, int)
    install_done = Signal(bool, str)


@dataclass
class _Item:
    id: int
    path: Path
    row: JobRow
    state: str = "wait"   # wait / run / done / error / cancel / kept
    info: vc.Info | None = None
    result: vc.Result | None = None
    cancel: threading.Event = field(default_factory=threading.Event)


def _length(sec: float) -> str:
    m, s = divmod(int(round(sec)), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class CompareDialog(QDialog):
    """같은 장면을 원본·결과 나란히. 장면 넘기기."""

    def __init__(self, result: vc.Result, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{tr('화질 비교')} — {result.src.name}")
        self.setStyleSheet(_style() + _extra_style() + "QDialog { background: palette(window); }")
        self._pairs = result.frames
        self._n = 0
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)
        head = QLabel(tr("{before} → {after} ({pct}% 줄어듦)").format(
            before=vc.human_mb(result.before), after=vc.human_mb(result.after), pct=round(result.saving * 100)))
        head.setFont(ui_font(17, QFont.Weight.Bold))
        root.addWidget(head)
        if result.ssim is not None:
            score = QLabel(tr("화질 점수 {s}점 (100점 = 원본과 같음, 95점 이상이면 보통 차이를 못 느낍니다)").format(
                s=f"{result.ssim * 100:.1f}"))
            score.setObjectName("note")
            root.addWidget(score)
        pics = QHBoxLayout()
        pics.setSpacing(12)
        self._left, self._right = QLabel(), QLabel()
        for title, lbl in ((tr("원본"), self._left), (tr("줄인 영상"), self._right)):
            col = QVBoxLayout()
            t = QLabel(title)
            t.setFont(ui_font(14, QFont.Weight.Bold))
            col.addWidget(t)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setMinimumSize(420, 240)
            col.addWidget(lbl, 1)
            pics.addLayout(col)
        root.addLayout(pics, 1)
        nav = QHBoxLayout()
        self._prev = QPushButton("◀ " + tr("앞 장면"), objectName="secondary")
        self._next = QPushButton(tr("다음 장면") + " ▶", objectName="secondary")
        self._pos = QLabel()
        self._pos.setObjectName("note")
        self._prev.clicked.connect(lambda: self._show(self._n - 1))
        self._next.clicked.connect(lambda: self._show(self._n + 1))
        nav.addWidget(self._prev)
        nav.addStretch()
        nav.addWidget(self._pos)
        nav.addStretch()
        nav.addWidget(self._next)
        root.addLayout(nav)
        tip = QLabel(tr("그림을 크게 보려면 창을 키우세요. 글자·얼굴·움직임이 많은 장면을 눈여겨보세요."))
        tip.setObjectName("note")
        root.addWidget(tip)
        self.resize(960, 520)
        self._show(0)

    def _show(self, n: int) -> None:
        if not self._pairs:
            self._pos.setText(tr("비교할 장면이 없습니다."))
            return
        self._n = max(0, min(len(self._pairs) - 1, n))
        a, b = self._pairs[self._n]
        self._a, self._b = QPixmap(str(a)), QPixmap(str(b))
        self._pos.setText(f"{self._n + 1} / {len(self._pairs)}")
        self._prev.setEnabled(self._n > 0)
        self._next.setEnabled(self._n < len(self._pairs) - 1)
        self._fit()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._fit()

    def _fit(self) -> None:
        if not getattr(self, "_a", None):
            return
        for lbl, pm in ((self._left, self._a), (self._right, self._b)):
            lbl.setPixmap(pm.scaled(lbl.width(), lbl.height(), Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation))


class CompressWindow(QWidget):
    compressed = Signal(list)       # 만든 파일
    edit_requested = Signal(list)
    settings_changed = Signal()

    def __init__(self, settings, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.settings = settings
        self.setWindowTitle(f"{tr('영상 용량 줄이기')} — {APP_NAME}")
        self.setWindowIcon(make_icon())
        self.setStyleSheet(_style().replace("DownloadWindow", "CompressWindow") + _extra_style())
        self.setFont(ui_font(15))
        self.setMinimumWidth(720)
        self.resize(720, 860)
        self.setAcceptDrops(True)
        vc.cleanup_old_work()

        self._bridge = _Bridge(self)
        self._bridge.progress.connect(self._on_progress)
        self._bridge.finished.connect(self._on_finished)
        self._bridge.probed.connect(self._on_probed)
        self._bridge.install_progress.connect(self._on_install_progress)
        self._bridge.install_done.connect(self._on_install_done)
        self._items: list[_Item] = []
        self._next_id = 1
        self._running: _Item | None = None
        self._installing = False
        self._install_cancel = threading.Event()
        self._closing = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(14)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(make_pixmap(34))
        brand.addWidget(logo)
        name = QLabel(tr("영상 용량 줄이기"))
        name.setFont(ui_font(22, QFont.Weight.Bold))
        brand.addWidget(name)
        sub = QLabel(tr("화질은 지키고 용량만"))
        sub.setObjectName("note")
        sub.setFont(ui_font(14))
        brand.addWidget(sub, 0, Qt.AlignmentFlag.AlignBottom)
        brand.addStretch()
        brand.addWidget(Stamp(11), 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(brand)

        # FFmpeg 부품
        self._banner = QFrame(objectName="banner")
        bl = QVBoxLayout(self._banner)
        bl.setContentsMargins(16, 12, 16, 12)
        brow = QHBoxLayout()
        self._banner_text = QLabel()
        self._banner_text.setWordWrap(True)
        self._banner_text.setFont(ui_font(14))
        brow.addWidget(self._banner_text, 1)
        self._install_btn = QPushButton(tr("부품 설치"), objectName="secondary")
        self._install_btn.setMinimumWidth(130)
        self._install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._install_btn.clicked.connect(self._toggle_install)
        brow.addWidget(self._install_btn)
        bl.addLayout(brow)
        self._install_bar = QProgressBar()
        self._install_bar.setTextVisible(False)
        self._install_bar.setRange(0, 1000)
        self._install_bar.setVisible(False)
        bl.addWidget(self._install_bar)
        root.addWidget(self._banner)

        # 설정 카드
        card = QFrame(objectName="card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(10)
        seg = QFrame(objectName="segments")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(4, 4, 4, 4)
        sl.setSpacing(4)
        self._modes = QButtonGroup(self)
        cur_mode = getattr(settings, "vc_mode", "balanced")
        for key, label in MODE_LABELS:
            b = QPushButton(tr(label), objectName="segment")
            b.setCheckable(True)
            b.setChecked(key == cur_mode)
            b.setProperty("key", key)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self._modes.addButton(b)
            sl.addWidget(b, 1)
        self._modes.buttonClicked.connect(self._on_mode)
        cl.addWidget(seg)
        trow = QHBoxLayout()
        self._target = QDoubleSpinBox()
        self._target.setRange(1, 4000)
        self._target.setDecimals(0)
        self._target.setSuffix(" MB")
        self._target.setValue(float(getattr(settings, "vc_target_mb", 100) or 100))
        self._target.setFixedWidth(130)
        self._target.valueChanged.connect(self._save)
        self._target_label = QLabel(tr("이하로"))
        trow.addWidget(self._target)
        trow.addWidget(self._target_label)
        self._mode_note = QLabel()
        self._mode_note.setObjectName("note")
        self._mode_note.setWordWrap(True)
        self._mode_note.setFont(ui_font(13))
        trow.addWidget(self._mode_note, 1)
        cl.addLayout(trow)
        orow = QHBoxLayout()
        orow.setSpacing(8)
        self._height = QComboBox()
        for h, label in HEIGHT_LABELS.items():
            self._height.addItem(tr(label), h)
        self._height.setCurrentIndex(max(0, self._height.findData(getattr(settings, "vc_height", 0))))
        self._codec = QComboBox()
        for k, label in CODEC_LABELS.items():
            self._codec.addItem(tr(label), k)
        self._codec.setCurrentIndex(max(0, self._codec.findData(getattr(settings, "vc_codec", "h264"))))
        self._audio = QComboBox()
        for k, label in AUDIO_LABELS.items():
            self._audio.addItem(tr(label), k)
        for w in (self._height, self._codec, self._audio):
            w.currentIndexChanged.connect(self._save)
        orow.addWidget(self._height)
        orow.addWidget(self._codec, 1)
        orow.addWidget(self._audio)
        cl.addLayout(orow)
        self._fast = QCheckBox(tr("그래픽 카드로 빠르게 (같은 용량에서 화질은 조금 낮음, 없으면 일반 방식)"))
        self._fast.setChecked(bool(getattr(settings, "vc_fast", False)))
        self._fast.toggled.connect(self._save)
        cl.addWidget(self._fast)
        brow2 = QHBoxLayout()
        add = QPushButton(tr("영상 추가"), objectName="secondary")
        add.setCursor(Qt.CursorShape.PointingHandCursor)
        add.clicked.connect(self._browse)
        brow2.addWidget(add)
        self.go = QPushButton(tr("줄이기"), objectName="primary")
        self.go.setFont(ui_font(17, QFont.Weight.Bold))
        self.go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.go.clicked.connect(self.start)
        brow2.addWidget(self.go, 1)
        cl.addLayout(brow2)
        root.addWidget(card)

        head = QHBoxLayout()
        lt = QLabel(tr("영상 목록"))
        lt.setFont(ui_font(15, QFont.Weight.Bold))
        head.addWidget(lt)
        self._total = QLabel()
        self._total.setObjectName("note")
        self._total.setFont(ui_font(13))
        head.addWidget(self._total)
        head.addStretch()
        clear = QPushButton(tr("끝난 것 지우기"), objectName="text")
        clear.setCursor(Qt.CursorShape.PointingHandCursor)
        clear.clicked.connect(self._remove_finished)
        head.addWidget(clear)
        root.addLayout(head)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setMinimumHeight(240)
        holder = QWidget(objectName="rows")
        self._rows = QVBoxLayout(holder)
        self._rows.setContentsMargins(0, 0, 4, 0)
        self._rows.setSpacing(8)
        self._empty = QLabel(tr("줄일 영상을 이 창에 끌어다 놓거나 [영상 추가]를 누르세요.\n"
                                "변환 메뉴(Q)의 Size 칸에 영상을 놓아도 이 창이 열립니다."))
        self._empty.setObjectName("note")
        self._empty.setFont(ui_font(14))
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setMinimumHeight(100)
        self._rows.addWidget(self._empty)
        self._rows.addStretch()
        self._scroll.setWidget(holder)
        root.addWidget(self._scroll, 1)

        tip = QLabel(tr("결과는 원본 옆에 '이름_small.mp4'로 저장되고 원본은 그대로입니다. "
                        "이미 잘 압축된 영상은 더 줄이지 않고 원본을 그대로 둡니다."))
        tip.setObjectName("note")
        tip.setWordWrap(True)
        tip.setFont(ui_font(12))
        root.addWidget(tip)

        self._on_mode()
        self._refresh_engine()
        self._update_go()

    # ---- 설정 ----
    def mode(self) -> str:
        b = self._modes.checkedButton()
        return b.property("key") if b else "balanced"

    def set_mode(self, mode: str) -> None:
        for b in self._modes.buttons():
            b.setChecked(b.property("key") == mode)
        self._on_mode()

    def options(self) -> vc.Options:
        return vc.Options(mode=self.mode(), target_mb=self._target.value(), height=self._height.currentData(),
                          codec=self._codec.currentData(), fast=self._fast.isChecked(), audio=self._audio.currentData())

    def _on_mode(self, *_args) -> None:
        m = self.mode()
        self._target.setVisible(m == "target")
        self._target_label.setVisible(m == "target")
        self._mode_note.setText(tr(MODE_NOTES[m]))
        self._save()

    def _save(self, *_args) -> None:
        s = self.settings
        s.vc_mode, s.vc_target_mb = self.mode(), float(self._target.value())
        s.vc_height, s.vc_codec, s.vc_fast = self._height.currentData(), self._codec.currentData(), self._fast.isChecked()
        self.settings_changed.emit()

    # ---- 부품 ----
    def _refresh_engine(self) -> None:
        if self._installing:
            return
        if vc.available():
            self._banner.setVisible(False)
        else:
            part = dl_engine.PARTS[2]
            self._banner_text.setText(tr("영상을 줄이려면 FFmpeg 부품(약 {mb}MB)이 한 번 필요합니다. "
                                         "[줄이기]를 누르면 자동으로 설치합니다.").format(mb=part.size_mb))
            self._install_btn.setText(tr("부품 설치"))
            self._banner.setVisible(True)

    def _toggle_install(self) -> None:
        if self._installing:
            self._install_cancel.set()
        else:
            self._install()

    def _install(self) -> None:
        if self._installing:
            return
        self._installing = True
        self._install_cancel = threading.Event()
        self._banner.setVisible(True)
        self._install_bar.setVisible(True)
        self._install_btn.setText(tr("멈추기"))
        bridge, cancel = self._bridge, self._install_cancel

        def work():
            try:
                dl_engine.install_part(dl_engine.PARTS[2], lambda d, t: bridge.install_progress.emit(d, t), cancel)
                bridge.install_done.emit(True, "")
            except dl_engine.Cancelled:
                bridge.install_done.emit(False, tr("부품 설치를 멈췄습니다."))
            except Exception as e:  # noqa: BLE001
                log.warning("FFmpeg 설치 실패: %r", e)
                bridge.install_done.emit(False, tr("부품을 받지 못했습니다. 인터넷 연결을 확인해 주세요. ({error})").format(
                    error=str(e)[:120]))

        threading.Thread(target=work, daemon=True).start()

    def _on_install_progress(self, done: int, total: int) -> None:
        if total:
            self._install_bar.setRange(0, 1000)
            self._install_bar.setValue(int(done / total * 1000))
        self._banner_text.setText(tr("{name} 받는 중… {done} / {total}").format(
            name="FFmpeg", done=vc.human_mb(done), total=vc.human_mb(total or 1)))

    def _on_install_done(self, ok: bool, message: str) -> None:
        self._installing = False
        self._install_bar.setVisible(False)
        self._refresh_engine()
        if ok:
            for it in self._items:
                if it.info is None and it.state == "wait":
                    self._probe(it)
            self._pump()
            return
        self._banner_text.setText(message)
        self._install_btn.setText(tr("다시 설치"))
        for it in self._items:
            if it.state == "wait" and getattr(it, "_queued", False):
                it._queued = False  # type: ignore[attr-defined]
                it.row.set_state("wait", tr("부품을 설치한 뒤 다시 [줄이기]를 눌러 주세요."))

    # ---- 파일 ----
    def add_files(self, paths: list[Path]) -> None:
        have = {it.path for it in self._items}
        for p in paths:
            p = Path(p)
            if p.suffix.lower() not in VIDEO_EXTS or p in have or not p.is_file():
                continue
            row = JobRow(p.name, p.suffix.lstrip(".").upper())
            row.set_title(p.name)
            row.buttons["retry"].setText(tr("다시"))
            row.buttons["edit"].setText(tr("비교"))
            row.buttons["cancel"].setText(tr("빼기"))
            it = _Item(self._next_id, p, row)
            self._next_id += 1
            row.cancel_clicked.connect(lambda i=it: self._cancel(i))
            row.retry_clicked.connect(lambda i=it: self._retry(i))
            row.folder_clicked.connect(lambda i=it: reveal(i.result.out if i.result and i.result.out else i.path))
            row.edit_clicked.connect(lambda i=it: self._compare(i))
            row.remove_clicked.connect(lambda i=it: self._remove(i))
            row.set_state("wait", tr("{size} · 정보 읽는 중…").format(size=vc.human_mb(p.stat().st_size)))
            self._items.append(it)
            self._empty.setVisible(False)
            self._rows.insertWidget(self._rows.count() - 1, row)
            if vc.available():
                self._probe(it)
            else:
                row.set_state("wait", tr("{size} · 부품 설치 뒤 정보를 읽습니다").format(size=vc.human_mb(p.stat().st_size)))
        self._update_go()

    def _probe(self, it: _Item) -> None:
        bridge = self._bridge

        def work():
            try:
                info = vc.probe(it.path)
            except Exception as e:  # noqa: BLE001
                info = e
            bridge.probed.emit(it.id, info)

        threading.Thread(target=work, daemon=True).start()

    def _on_probed(self, iid: int, info) -> None:
        it = self._item(iid)
        if it is None:
            return
        if isinstance(info, Exception):
            it.state = "error"
            it.row.set_state("error", tr(str(info)) if isinstance(info, vc.CompressError) else tr("영상 정보를 읽지 못했습니다."))
            return
        it.info = info
        if it.state == "wait":
            it.row.set_state("wait", self._describe(info))
        self._update_go()

    @staticmethod
    def _describe(info: vc.Info) -> str:
        return f"{vc.human_mb(info.size)} · {info.width}×{info.height} · {_length(info.duration)} · " \
               f"{info.vcodec.upper()} · {info.total_kbps / 1000:.1f} Mbps"

    def _browse(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(VIDEO_EXTS))
        files, _ = QFileDialog.getOpenFileNames(self, tr("줄일 영상 고르기"), "", f"{tr('영상')} ({exts})")
        self.add_files([Path(f) for f in files])

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        self.add_files([Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()])
        e.acceptProposedAction()

    def _update_go(self) -> None:
        waiting = [i for i in self._items if i.state == "wait"]
        self.go.setEnabled(bool(waiting))
        total = sum(i.path.stat().st_size for i in self._items if i.path.exists())
        self._total.setText(tr("{n}개 · {size}").format(n=len(self._items), size=vc.human_mb(total)) if self._items else "")

    # ---- 줄이기 ----
    def start(self) -> None:
        for it in self._items:
            if it.state == "wait":
                it._queued = True  # type: ignore[attr-defined]
                it.row.set_state("wait", tr("차례를 기다리는 중"))
        if not vc.available():
            self._install()
            return
        self._pump()

    def _pump(self) -> None:
        if self._running is not None or self._closing or self._installing:
            return
        it = next((i for i in self._items if i.state == "wait" and getattr(i, "_queued", False)), None)
        if it is None:
            self._update_go()
            return
        self._run(it)

    def _run(self, it: _Item) -> None:
        self._running = it
        it.state = "run"
        it.cancel = threading.Event()
        it.row.set_state("run", tr("준비하는 중…"))
        it.row.set_busy()
        opts = self.options()
        out_dir = Path(self.settings.out_dir) if getattr(self.settings, "out_dir", "") else None
        bridge, iid, cancel = self._bridge, it.id, it.cancel

        def work():
            try:
                res = vc.compress(it.path, opts, out_dir, lambda f, s: bridge.progress.emit(iid, f, s), cancel)
            except Exception as e:  # noqa: BLE001
                log.exception("영상 줄이기 실패")
                res = vc.Result(False, it.path, before=it.path.stat().st_size, message=str(e)[:200])
            bridge.finished.emit(iid, res)

        threading.Thread(target=work, daemon=True).start()

    def _item(self, iid: int) -> _Item | None:
        return next((i for i in self._items if i.id == iid), None)

    def _on_progress(self, iid: int, frac: float, text: str) -> None:
        it = self._item(iid)
        if it is None or it.state != "run":
            return
        it.row.set_progress(frac)
        it.row.status.setText(f"{tr(text)} · {frac * 100:.0f}%")

    def _on_finished(self, iid: int, res: vc.Result) -> None:
        it = self._item(iid)
        if self._running is not None and self._running.id == iid:
            self._running = None
        if it is not None:
            it.result = res
            it._queued = False  # type: ignore[attr-defined]
            if res.cancelled:
                it.state = "cancel"
                it.row.set_state("cancel", tr("취소했습니다."))
            elif not res.ok:
                it.state = "error"
                it.row.set_state("error", tr(res.message))
            elif res.kept_original:
                it.state = "kept"
                it.row.set_state("audio", tr(res.message))
                it.row.buttons["folder"].setVisible(True)
            else:
                it.state = "done"
                text = tr("{before} → {after} · {pct}% 줄어듦").format(
                    before=vc.human_mb(res.before), after=vc.human_mb(res.after), pct=round(res.saving * 100))
                if res.ssim is not None:
                    text += " · " + tr("화질 {s}점").format(s=f"{res.ssim * 100:.1f}")
                if res.warnings:
                    text += "\n⚠ " + " ".join(tr(w) for w in res.warnings)
                it.row.set_state("done", text)
                it.row.buttons["edit"].setVisible(bool(res.frames))
                self.compressed.emit([res.out])
        self._pump()

    def _cancel(self, it: _Item) -> None:
        if it.state == "run":
            it.cancel.set()
            it.row.status.setText(tr("멈추는 중…"))
        else:
            self._remove(it)

    def _retry(self, it: _Item) -> None:
        it.state = "wait"
        it._queued = True  # type: ignore[attr-defined]
        it.row.set_state("wait", tr("차례를 기다리는 중"))
        self._pump()

    def _remove(self, it: _Item) -> None:
        if it.state == "run":
            return
        self._items.remove(it)
        it.row.setParent(None)
        it.row.deleteLater()
        self._empty.setVisible(not self._items)
        self._update_go()

    def _remove_finished(self) -> None:
        for it in [i for i in self._items if i.state in ("done", "error", "cancel", "kept")]:
            self._remove(it)

    def _compare(self, it: _Item) -> None:
        if it.result and it.result.frames:
            CompareDialog(it.result, self).exec()

    def show_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def busy(self) -> bool:
        return self._running is not None or self._installing

    def shutdown(self) -> None:
        self._closing = True
        self._install_cancel.set()
        for it in self._items:
            it.cancel.set()

    def closeEvent(self, e) -> None:  # noqa: N802
        if self.busy():
            e.ignore()
            self.hide()
            return
        super().closeEvent(e)
