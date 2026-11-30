"""한글 문서 편집 창(준퐁당 1.3): [합치기] [나누기·쪽 빼기] [일괄 바꾸기] (converter/hwp_edit.py).

한컴오피스 한글이 있어야 한다. 작업은 하나씩(한글 프로세스 하나) 백그라운드에서 하고, 끝나면 결과 파일을 보여 준다.
- 합치기: 끌어다 놓고 순서를 바꾼 뒤(끌기·위아래 버튼) [합치기]. 저장 형식 HWP/HWPX/PDF.
- 나누기·쪽 빼기: 문서 하나를 놓으면 쪽 미리보기(한글로 PDF를 만들어 그림으로)가 뜬다.
  방식: 쪽 범위로 나누기 / 쪽마다 / N쪽씩 / 고른 쪽 빼기 / 고른 쪽만 남기기.
- 일괄 바꾸기: 파일·폴더를 넣고 찾을 말·바꿀 말(여러 줄). [개수만 세기]로 먼저 확인할 수 있다.
"""
from __future__ import annotations

import logging
import sys
import tempfile
import threading
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QProgressBar, QPushButton, QRadioButton, QSpinBox, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .. import APP_NAME
from ..converter import ConversionError
from ..converter import hwp_edit as he
from ..converter.formats import HWP_EXTS
from ..i18n import tr
from .download_window import _style, reveal
from .compress_window import _extra_style
from .icon import make_icon, make_pixmap
from .stamp import Stamp
from .theme import DANGER, FILL, HAIRLINE, INK, SECONDARY, SUCCESS, SURFACE, ui_font

log = logging.getLogger(__name__)

TABS = (("merge", "합치기"), ("split", "나누기·쪽 빼기"), ("replace", "일괄 바꾸기"))
SAVE_FORMATS = (("same", "원본과 같은 형식"), ("hwp", "HWP"), ("hwpx", "HWPX"), ("pdf", "PDF"))
SPLIT_MODES = (
    ("ranges", "쪽 범위로 나누기", "예) 1-3, 4-10 → 파일 2개"),
    ("each", "쪽마다 한 파일", "10쪽이면 파일 10개"),
    ("chunk", "N쪽씩 나누기", "아래 숫자만큼씩 묶어서"),
    ("drop", "고른 쪽 빼기", "미리보기에서 체크한 쪽을 지운 파일 1개"),
    ("keep", "고른 쪽만 남기기", "미리보기에서 체크한 쪽만 남긴 파일 1개"),
)
THUMB_W = 118


def _is_hwp(p: Path) -> bool:
    return p.suffix.lower() in HWP_EXTS


def _local_files(md) -> list[Path]:
    return [Path(u.toLocalFile()) for u in md.urls() if u.isLocalFile()] if md.hasUrls() else []


class _Bridge(QObject):
    progress = Signal(int, int, str)
    done = Signal(object, object)   # (콜백 이름 str, 결과 또는 예외)


class HwpEditorWindow(QWidget):
    produced = Signal(list)   # 만든 파일들(최근 결과)

    def __init__(self, settings, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.settings = settings
        self.setWindowTitle(f"{tr('한글 문서 편집')} — {APP_NAME}")
        self.setWindowIcon(make_icon())
        self.setStyleSheet(_style().replace("DownloadWindow", "HwpEditorWindow") + _extra_style() + f"""
QListWidget, QTableWidget {{ background: {SURFACE}; color: {INK}; border: 1px solid {HAIRLINE}; border-radius: 12px;
                             padding: 4px; outline: none; }}
QListWidget::item {{ padding: 6px; border-radius: 8px; }}
QListWidget::item:selected {{ background: {FILL}; color: {INK}; }}
QTableWidget {{ gridline-color: {HAIRLINE}; }}
QHeaderView::section {{ background: {FILL}; color: {SECONDARY}; border: none; padding: 6px; }}
QLineEdit, QSpinBox {{ background: {FILL}; color: {INK}; border: 2px solid transparent; border-radius: 10px;
                       padding: 0 10px; min-height: 38px; }}
QRadioButton {{ color: {INK}; spacing: 8px; }}
""")
        self.setFont(ui_font(15))
        self.setMinimumSize(760, 760)
        self.resize(780, 840)
        self.setAcceptDrops(True)
        self._bridge = _Bridge(self)
        self._bridge.progress.connect(self._on_progress)
        self._bridge.done.connect(self._on_done)
        self._busy = False
        self._cancel = threading.Event()
        self._split_src: Path | None = None
        self._split_pages = 0
        self._preview_dir = Path(tempfile.mkdtemp(prefix="jp_hwp_"))
        self._results: list[Path] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(12)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(make_pixmap(34))
        brand.addWidget(logo)
        title = QLabel(tr("한글 문서 편집"))
        title.setFont(ui_font(22, QFont.Weight.Bold))
        brand.addWidget(title)
        sub = QLabel(tr("HWP · HWPX 합치기 · 나누기 · 일괄 바꾸기"))
        sub.setObjectName("note")
        sub.setFont(ui_font(14))
        brand.addWidget(sub, 0, Qt.AlignmentFlag.AlignBottom)
        brand.addStretch()
        brand.addWidget(Stamp(11), 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(brand)

        self._no_hancom = QFrame(objectName="banner")
        nl = QHBoxLayout(self._no_hancom)
        nl.setContentsMargins(16, 12, 16, 12)
        nt = QLabel(tr("한컴오피스 한글이 설치되어 있어야 합니다. 한글을 설치한 PC에서 써 주세요."))
        nt.setWordWrap(True)
        nl.addWidget(nt)
        root.addWidget(self._no_hancom)
        self._no_hancom.setVisible(not self._hancom())

        seg = QFrame(objectName="segments")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(4, 4, 4, 4)
        sl.setSpacing(4)
        self._tabs = QButtonGroup(self)
        self._stack = QStackedWidget()
        for i, (key, label) in enumerate(TABS):
            b = QPushButton(tr(label), objectName="segment")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self._tabs.addButton(b, i)
            sl.addWidget(b, 1)
        self._tabs.idClicked.connect(self._stack.setCurrentIndex)
        root.addWidget(seg)
        self._stack.addWidget(self._build_merge())
        self._stack.addWidget(self._build_split())
        self._stack.addWidget(self._build_replace())
        root.addWidget(self._stack, 1)

        # 아래: 진행·결과
        self._status_card = QFrame(objectName="row")
        stl = QVBoxLayout(self._status_card)
        stl.setContentsMargins(14, 10, 14, 10)
        stl.setSpacing(6)
        srow = QHBoxLayout()
        self._status = QLabel(tr("파일을 이 창에 끌어다 놓으세요."))
        self._status.setWordWrap(True)
        self._status.setFont(ui_font(14))
        srow.addWidget(self._status, 1)
        self._open_btn = QPushButton(tr("폴더 열기"), objectName="mini")
        self._open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_btn.clicked.connect(lambda: self._results and reveal(self._results[0]))
        self._open_btn.setVisible(False)
        srow.addWidget(self._open_btn)
        self._stop_btn = QPushButton(tr("멈추기"), objectName="mini")
        self._stop_btn.clicked.connect(lambda: self._cancel.set())
        self._stop_btn.setVisible(False)
        srow.addWidget(self._stop_btn)
        stl.addLayout(srow)
        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._bar.setVisible(False)
        stl.addWidget(self._bar)
        root.addWidget(self._status_card)

    # ---- 공통 ----
    @staticmethod
    def _hancom() -> bool:
        if sys.platform != "win32":
            return True
        try:
            from ..converter.hwp import hancom_available
            return hancom_available()
        except Exception:
            return False

    def _note(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("note")
        lbl.setWordWrap(True)
        lbl.setFont(ui_font(13))
        return lbl

    def _format_combo(self) -> QComboBox:
        c = QComboBox()
        for key, label in SAVE_FORMATS:
            c.addItem(tr(label), key)
        return c

    def show_tab(self, key: str) -> None:
        idx = next((i for i, (k, _) in enumerate(TABS) if k == key), 0)
        self._tabs.button(idx).setChecked(True)
        self._stack.setCurrentIndex(idx)

    def show_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _run(self, name: str, fn: Callable, busy_text: str) -> None:
        if self._busy:
            self._status.setText(tr("다른 작업이 끝날 때까지 기다려 주세요."))
            return
        self._busy = True
        self._cancel = threading.Event()
        self._set_status(busy_text, None)
        self._bar.setVisible(True)
        self._bar.setRange(0, 0)
        self._open_btn.setVisible(False)
        bridge = self._bridge

        def work():
            try:
                out = fn(lambda i, n, t: bridge.progress.emit(i, n, t))
            except Exception as e:  # noqa: BLE001 — 창에 알리고 앱은 살린다
                if not isinstance(e, (ConversionError, ValueError)):
                    log.exception("한글 편집 실패")
                out = e
            bridge.done.emit(name, out)

        threading.Thread(target=work, daemon=True).start()

    def _on_progress(self, i: int, n: int, text: str) -> None:
        if n:
            self._bar.setRange(0, n)
            self._bar.setValue(i)
        self._status.setText(f"{tr('처리 중')} ({min(i + 1, n)}/{n}) · {text}" if n else text)

    def _set_status(self, text: str, ok: bool | None) -> None:
        self._status.setText(text)
        color = INK if ok is None else (SUCCESS if ok else DANGER)
        self._status.setStyleSheet(f"color: {color};")

    def _finish(self, outputs: list[Path], text: str, warnings: list[str] | None = None) -> None:
        self._results = outputs
        if warnings:
            text += "\n⚠ " + "\n⚠ ".join(warnings)
        self._set_status(text, True)
        self._open_btn.setVisible(bool(outputs))
        if outputs:
            self.produced.emit(outputs)

    def _on_done(self, name: str, out) -> None:
        self._busy = False
        self._bar.setVisible(False)
        self._stop_btn.setVisible(False)
        if isinstance(out, Exception):
            self._set_status(str(out) if isinstance(out, (ConversionError, ValueError)) else
                             tr("처리하지 못했습니다: {e}").format(e=str(out)[:200]), False)
            if name == "preview":
                self._thumbs.clear()
            return
        getattr(self, f"_done_{name}")(out)

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if any(_is_hwp(p) or p.is_dir() for p in _local_files(e.mimeData())):
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        self.add_paths(_local_files(e.mimeData()))
        e.acceptProposedAction()

    def add_paths(self, paths: list[Path]) -> None:
        """지금 탭에 맞게 받는다(나누기 탭은 첫 문서만)."""
        tab = TABS[self._stack.currentIndex()][0]
        files: list[Path] = []
        for p in paths:
            if p.is_dir():
                files += he.find_hwp_files(p, recursive=tab == "replace" and self._recursive.isChecked())
            elif _is_hwp(p):
                files.append(p)
        if not files:
            self._set_status(tr("한글 문서(HWP·HWPX)만 넣을 수 있습니다."), False)
            return
        if tab == "merge":
            self._add_list(self._merge_list, files)
        elif tab == "split":
            self.load_split(files[0])
        else:
            self._add_list(self._rep_list, files)

    @staticmethod
    def _add_list(lst: QListWidget, files: list[Path]) -> None:
        have = {lst.item(i).data(Qt.ItemDataRole.UserRole) for i in range(lst.count())}
        for f in files:
            if str(f) in have:
                continue
            it = QListWidgetItem(f"{f.name}    —    {f.parent}")
            it.setData(Qt.ItemDataRole.UserRole, str(f))
            it.setToolTip(str(f))
            lst.addItem(it)

    @staticmethod
    def _paths(lst: QListWidget) -> list[Path]:
        return [Path(lst.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(lst.count())]

    def _browse(self, many: bool = True) -> list[Path]:
        filt = f"{tr('한글 문서')} (*.hwp *.hwpx)"
        if many:
            files, _ = QFileDialog.getOpenFileNames(self, tr("한글 문서 고르기"), "", filt)
            return [Path(f) for f in files]
        f, _ = QFileDialog.getOpenFileName(self, tr("한글 문서 고르기"), "", filt)
        return [Path(f)] if f else []

    def _out_dir(self) -> Path | None:
        d = getattr(self.settings, "out_dir", "")
        return Path(d) if d else None

    # ---- 합치기 ----
    def _build_merge(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(self._note(tr("합칠 문서를 끌어다 놓고, 끌거나 [위로]·[아래로]로 순서를 정하세요. "
                                    "파일마다 새 쪽에서 시작하고 용지 방향·여백·머리말은 각자 그대로입니다.")))
        self._merge_list = QListWidget()
        self._merge_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self._merge_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        lay.addWidget(self._merge_list, 1)
        row = QHBoxLayout()
        for text, fn in ((tr("파일 추가"), lambda: self._add_list(self._merge_list, self._browse())),
                         (tr("위로"), lambda: self._move(-1)), (tr("아래로"), lambda: self._move(1)),
                         (tr("빼기"), self._remove_merge), (tr("모두 지우기"), self._merge_list.clear)):
            b = QPushButton(text, objectName="mini")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel(tr("저장 형식")))
        self._merge_fmt = self._format_combo()
        row2.addWidget(self._merge_fmt)
        row2.addStretch()
        go = QPushButton(tr("합치기"), objectName="primary")
        go.setFont(ui_font(17, QFont.Weight.Bold))
        go.setCursor(Qt.CursorShape.PointingHandCursor)
        go.clicked.connect(self._do_merge)
        go.setMinimumWidth(220)
        row2.addWidget(go)
        lay.addLayout(row2)
        return w

    def _move(self, d: int) -> None:
        lst = self._merge_list
        row = lst.currentRow()
        if row < 0 or not (0 <= row + d < lst.count()):
            return
        it = lst.takeItem(row)
        lst.insertItem(row + d, it)
        lst.setCurrentRow(row + d)

    def _remove_merge(self) -> None:
        for it in self._merge_list.selectedItems():
            self._merge_list.takeItem(self._merge_list.row(it))

    def _do_merge(self) -> None:
        files = self._paths(self._merge_list)
        if len(files) < 2:
            self._set_status(tr("합칠 문서를 2개 이상 넣어 주세요."), False)
            return
        fmt, out_dir = self._merge_fmt.currentData(), self._out_dir()
        self._run("merge", lambda p: he.merge_files(files, fmt, out_dir, p),
                  tr("{n}개 문서를 합치는 중… (한글이 보이지 않게 작업합니다)").format(n=len(files)))

    def _done_merge(self, res: he.EditResult) -> None:
        o = res.outputs[0]
        self._finish([o.path], tr("합쳤습니다: {name} ({pages}쪽)").format(name=o.path.name, pages=o.pages or "?"),
                     res.warnings)

    # ---- 나누기·쪽 빼기 ----
    def _build_split(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)
        top = QHBoxLayout()
        self._split_name = QLabel(tr("문서 하나를 끌어다 놓거나 [문서 열기]를 누르세요."))
        self._split_name.setFont(ui_font(15, QFont.Weight.Bold))
        top.addWidget(self._split_name, 1)
        ob = QPushButton(tr("문서 열기"), objectName="mini")
        ob.setCursor(Qt.CursorShape.PointingHandCursor)
        ob.clicked.connect(lambda: (f := self._browse(False)) and self.load_split(f[0]))
        top.addWidget(ob)
        lay.addLayout(top)
        self._thumbs = QListWidget()
        self._thumbs.setViewMode(QListWidget.ViewMode.IconMode)
        self._thumbs.setIconSize(QSize(THUMB_W, int(THUMB_W * 1.414)))
        self._thumbs.setResizeMode(QListWidget.ResizeMode.Adjust)
        self._thumbs.setMovement(QListWidget.Movement.Static)
        self._thumbs.setSpacing(6)
        self._thumbs.setMinimumHeight(250)
        self._thumbs.itemClicked.connect(self._toggle_thumb)
        lay.addWidget(self._thumbs, 1)
        sel = QHBoxLayout()
        self._sel_label = QLabel()
        self._sel_label.setObjectName("note")
        sel.addWidget(self._sel_label, 1)
        for text, fn in ((tr("모두 고르기"), lambda: self._check_all(True)), (tr("고른 것 풀기"), lambda: self._check_all(False))):
            b = QPushButton(text, objectName="mini")
            b.clicked.connect(fn)
            sel.addWidget(b)
        lay.addLayout(sel)
        opts = QFrame(objectName="card")
        ol = QVBoxLayout(opts)
        ol.setContentsMargins(14, 10, 14, 10)
        ol.setSpacing(4)
        self._split_mode = QButtonGroup(self)
        grid_row = None
        for i, (key, label, note) in enumerate(SPLIT_MODES):
            if i % 2 == 0:
                grid_row = QHBoxLayout()
                ol.addLayout(grid_row)
            rb = QRadioButton(f"{tr(label)}  ")
            rb.setToolTip(tr(note))
            rb.setProperty("key", key)
            rb.setChecked(i == 0)
            self._split_mode.addButton(rb)
            grid_row.addWidget(rb, 1)
        grid_row.addStretch(1)
        self._split_mode.buttonClicked.connect(self._on_split_mode)
        prow = QHBoxLayout()
        self._ranges = QLineEdit()
        self._ranges.setPlaceholderText(tr("나눌 쪽 범위  예) 1-3, 4-10, 11-"))
        prow.addWidget(self._ranges, 1)
        self._chunk = QSpinBox()
        self._chunk.setRange(1, 999)
        self._chunk.setValue(2)
        self._chunk.setSuffix(tr("쪽씩"))
        self._chunk.setFixedWidth(120)
        prow.addWidget(self._chunk)
        ol.addLayout(prow)
        self._split_note = self._note("")
        ol.addWidget(self._split_note)
        lay.addWidget(opts)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel(tr("저장 형식")))
        self._split_fmt = self._format_combo()
        row2.addWidget(self._split_fmt)
        row2.addStretch()
        go = QPushButton(tr("실행"), objectName="primary")
        go.setFont(ui_font(17, QFont.Weight.Bold))
        go.setMinimumWidth(220)
        go.setCursor(Qt.CursorShape.PointingHandCursor)
        go.clicked.connect(self._do_split)
        row2.addWidget(go)
        lay.addLayout(row2)
        self._on_split_mode()
        return w

    def _split_key(self) -> str:
        b = self._split_mode.checkedButton()
        return b.property("key") if b else "ranges"

    def _on_split_mode(self, *_a) -> None:
        k = self._split_key()
        self._ranges.setVisible(k == "ranges")
        self._chunk.setVisible(k == "chunk")
        self._split_note.setText(tr(next(n for key, _, n in SPLIT_MODES if key == k)) + "  ·  " +
                                 tr("표가 두 쪽에 걸쳐 있으면 나눈 자리에서 표도 나뉩니다. 결과는 원본 옆에 '이름_p1-3' 식으로 저장됩니다."))

    def load_split(self, src: Path) -> None:
        self.show_tab("split")
        self._split_src = src
        self._split_pages = 0
        self._split_name.setText(src.name)
        self._thumbs.clear()
        self._sel_label.setText(tr("쪽 미리보기를 만드는 중…"))
        pdf = self._preview_dir / f"{abs(hash(str(src)))}.pdf"
        thumbs_dir = self._preview_dir

        def job(progress):
            with he.HwpEditor() as ed:
                n = ed.page_count(src, pdf)
            images = []
            try:
                import pymupdf
                with pymupdf.open(pdf) as doc:
                    for i, page in enumerate(doc):
                        zoom = THUMB_W * 2 / page.rect.width
                        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
                        out = thumbs_dir / f"{pdf.stem}_{i + 1}.png"
                        pix.save(str(out))
                        images.append(out)
            except Exception as e:  # 미리보기 실패해도 쪽 수는 쓴다
                log.info("미리보기 실패: %r", e)
            return src, n, images

        self._run("preview", job, tr("한글로 쪽 미리보기를 만드는 중… ({name})").format(name=src.name))

    def _done_preview(self, out) -> None:
        src, n, images = out
        if src != self._split_src:
            return
        self._split_pages = n
        self._thumbs.clear()
        for i in range(n):
            it = QListWidgetItem()
            pm = QPixmap.fromImage(QImage(str(images[i]))) if i < len(images) else QPixmap()
            it.setData(self._PIX, pm)
            it.setData(Qt.ItemDataRole.UserRole, i + 1)
            self._set_checked(it, False)
            self._thumbs.addItem(it)
        self._ranges.setPlaceholderText(tr("나눌 쪽 범위  예) 1-3, 4-{n}").format(n=n))
        self._update_sel()
        self._set_status(tr("{name} · {n}쪽. 나누는 방식을 고르고 [실행]을 누르세요.").format(name=src.name, n=n), None)

    _CHECK = Qt.ItemDataRole.UserRole + 1
    _PIX = Qt.ItemDataRole.UserRole + 2

    def _set_checked(self, it: QListWidgetItem, on: bool) -> None:
        """쪽 고르기: 체크 상자 대신 글자·배경으로(아이콘 모드에서 체크 상자를 누르면 두 번 바뀌는 문제를 피한다)."""
        it.setData(self._CHECK, on)
        n = it.data(Qt.ItemDataRole.UserRole)
        it.setText(("✔ " if on else "") + tr("{n}쪽").format(n=n))
        pm: QPixmap = it.data(self._PIX)
        if pm is None or pm.isNull():
            return
        if on:  # 고른 쪽: 붉은 테두리 + 옅은 붉은 덧칠
            pm = QPixmap(pm)
            p = QPainter(pm)
            c = QColor(DANGER)
            c.setAlpha(50)
            p.fillRect(pm.rect(), c)
            pen = QPen(QColor(DANGER))
            pen.setWidth(max(6, pm.width() // 30))
            p.setPen(pen)
            p.drawRect(pm.rect().adjusted(2, 2, -3, -3))
            p.end()
        it.setIcon(QIcon(pm))

    def _toggle_thumb(self, it: QListWidgetItem) -> None:
        self._set_checked(it, not it.data(self._CHECK))
        self._thumbs.clearSelection()
        self._update_sel()

    def _check_all(self, on: bool) -> None:
        for i in range(self._thumbs.count()):
            self._set_checked(self._thumbs.item(i), on)
        self._update_sel()

    def _checked(self) -> set[int]:
        return {self._thumbs.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self._thumbs.count())
                if self._thumbs.item(i).data(self._CHECK)}

    def _update_sel(self) -> None:
        n = len(self._checked())
        self._sel_label.setText(tr("전체 {total}쪽 · 고른 쪽 {n}개 (쪽을 누르면 고르기)").format(total=self._split_pages, n=n))

    def _do_split(self) -> None:
        src, total = self._split_src, self._split_pages
        if not src or not total:
            self._set_status(tr("먼저 문서를 넣어 쪽 미리보기를 만드세요."), False)
            return
        k, fmt, out_dir = self._split_key(), self._split_fmt.currentData(), self._out_dir()
        checked = self._checked()
        try:
            if k == "ranges":
                ranges = he.parse_ranges(self._ranges.text(), total)
            elif k == "each":
                ranges = he.chunks(total, 1)
            elif k == "chunk":
                ranges = he.chunks(total, self._chunk.value())
            else:
                ranges = []
        except ValueError as e:
            self._set_status(str(e), False)
            return
        if k in ("drop", "keep"):
            if not checked:
                self._set_status(tr("미리보기에서 쪽을 먼저 고르세요(쪽을 누르면 체크됩니다)."), False)
                return
            keep = set(range(1, total + 1)) - checked if k == "drop" else checked
            if not keep:
                self._set_status(tr("모든 쪽을 뺄 수는 없습니다."), False)
                return
            tag = "edited" if k == "drop" else "selected"
            self._run("split", lambda p: he.keep_selected(src, keep, tag, fmt, out_dir),
                      tr("쪽을 정리하는 중…"))
            return
        if len(ranges) > 60:
            self._set_status(tr("파일이 너무 많이 생깁니다({n}개). 범위를 넓혀 주세요.").format(n=len(ranges)), False)
            return
        self._run("split", lambda p: he.split_file(src, ranges, fmt, out_dir, p),
                  tr("{n}개 파일로 나누는 중…").format(n=len(ranges)))

    def _done_split(self, res: he.EditResult) -> None:
        paths = [o.path for o in res.outputs]
        names = ", ".join(p.name for p in paths[:3]) + (f" {tr('외')} {len(paths) - 3}" if len(paths) > 3 else "")
        self._finish(paths, tr("{n}개 파일을 만들었습니다: {names}").format(n=len(paths), names=names), res.warnings)

    # ---- 일괄 바꾸기 ----
    def _build_replace(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(self._note(tr("여러 한글 문서에서 같은 말을 한 번에 바꿉니다. 예) 2025학년도 → 2026학년도, 담임 이름, 날짜")))
        self._rep_list = QListWidget()
        self._rep_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._rep_list.setMinimumHeight(130)
        lay.addWidget(self._rep_list, 1)
        row = QHBoxLayout()
        for text, fn in ((tr("파일 추가"), lambda: self._add_list(self._rep_list, self._browse())),
                         (tr("폴더 추가"), self._add_folder),
                         (tr("빼기"), lambda: [self._rep_list.takeItem(self._rep_list.row(i)) for i in self._rep_list.selectedItems()]),
                         (tr("모두 지우기"), self._rep_list.clear)):
            b = QPushButton(text, objectName="mini")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(fn)
            row.addWidget(b)
        self._recursive = QCheckBox(tr("하위 폴더까지"))
        self._recursive.setChecked(True)
        row.addWidget(self._recursive)
        row.addStretch()
        lay.addLayout(row)
        self._pairs = QTableWidget(5, 2)
        self._pairs.setHorizontalHeaderLabels([tr("찾을 말"), tr("바꿀 말")])
        self._pairs.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._pairs.verticalHeader().setVisible(False)
        self._pairs.setFixedHeight(5 * 34 + 40)
        lay.addWidget(self._pairs)
        self._overwrite = QCheckBox(tr("원본에 바로 저장 (원본은 '_바꾸기전_원본' 폴더에 보관)"))
        lay.addWidget(self._overwrite)
        lay.addWidget(self._note(tr("끄면 원본 옆에 '이름_바꿈.hwp'로 따로 저장합니다. 찾을 말이 없는 문서는 저장하지 않습니다.")))
        row2 = QHBoxLayout()
        count = QPushButton(tr("개수만 세기"), objectName="secondary")
        count.setCursor(Qt.CursorShape.PointingHandCursor)
        count.clicked.connect(lambda: self._do_replace(True))
        row2.addWidget(count)
        row2.addStretch()
        go = QPushButton(tr("모두 바꾸기"), objectName="primary")
        go.setFont(ui_font(17, QFont.Weight.Bold))
        go.setMinimumWidth(220)
        go.setCursor(Qt.CursorShape.PointingHandCursor)
        go.clicked.connect(lambda: self._do_replace(False))
        row2.addWidget(go)
        lay.addLayout(row2)
        self._rep_table = QTableWidget(0, 3)
        self._rep_table.setHorizontalHeaderLabels([tr("파일"), tr("찾은 개수"), tr("결과")])
        hh = self._rep_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._rep_table.verticalHeader().setVisible(False)
        self._rep_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._rep_table.setMinimumHeight(120)
        self._rep_table.setVisible(False)
        lay.addWidget(self._rep_table, 1)
        return w

    def _add_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("한글 문서가 든 폴더"))
        if d:
            files = he.find_hwp_files(Path(d), self._recursive.isChecked())
            self._add_list(self._rep_list, files)
            self._set_status(tr("{n}개 문서를 넣었습니다.").format(n=len(files)), None)

    def _pair_list(self) -> list[tuple[str, str]]:
        pairs = []
        for r in range(self._pairs.rowCount()):
            a, b = self._pairs.item(r, 0), self._pairs.item(r, 1)
            find = a.text() if a else ""
            if find:
                pairs.append((find, b.text() if b else ""))
        return pairs

    def _do_replace(self, count_only: bool) -> None:
        files, pairs = self._paths(self._rep_list), self._pair_list()
        if not files:
            self._set_status(tr("바꿀 문서를 넣어 주세요(파일·폴더를 끌어다 놓기)."), False)
            return
        if not pairs:
            self._set_status(tr("찾을 말을 적어 주세요."), False)
            return
        overwrite, out_dir, cancel = self._overwrite.isChecked(), self._out_dir(), self._cancel

        def job(progress):
            return count_only, he.replace_files(files, pairs, overwrite and not count_only, count_only, out_dir,
                                                progress, self._cancel.is_set)

        self._run("replace", job, tr("{n}개 문서를 확인하는 중…").format(n=len(files)))
        self._stop_btn.setVisible(True)

    def _done_replace(self, out) -> None:
        count_only, results = out
        t = self._rep_table
        t.setVisible(True)
        t.setRowCount(len(results))
        made: list[Path] = []
        hits = 0
        for r, res in enumerate(results):
            t.setItem(r, 0, QTableWidgetItem(res.src.name))
            t.item(r, 0).setToolTip(str(res.src))
            detail = ", ".join(f"{k} {v}" for k, v in res.found.items())
            t.setItem(r, 1, QTableWidgetItem(f"{res.total}" + (f"  ({detail})" if len(res.found) > 1 else "")))
            if res.error:
                status = tr("오류: {e}").format(e=res.error[:80])
            elif count_only:
                status = tr("찾음") if res.total else tr("없음")
            elif res.out:
                status = tr("바꿈 → {name}").format(name=res.out.name)
                made.append(res.out)
            else:
                status = tr("바꿀 것 없음")
            t.setItem(r, 2, QTableWidgetItem(status))
            hits += res.total
        if count_only:
            self._set_status(tr("{n}개 문서에서 모두 {hits}곳을 찾았습니다(표 안 글자 포함, 대략).").format(
                n=len(results), hits=hits), True)
        else:
            self._finish(made, tr("{n}개 문서를 바꿨습니다(모두 {hits}곳).").format(n=len(made), hits=hits))

    def busy(self) -> bool:
        return self._busy

    def closeEvent(self, e) -> None:  # noqa: N802
        if self._busy:
            e.ignore()
            self.hide()
            return
        super().closeEvent(e)
