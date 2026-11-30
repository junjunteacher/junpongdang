"""영상 받기 창(준퐁당 1.1): 유튜브·스레드·인스타그램·페이스북 주소를 붙여 넣으면 MP4·MP3로 저장한다.

- 주소는 여러 개 한꺼번에(한 줄에 하나, 글 속에 섞여 있어도 골라낸다). 브라우저 주소창에서 끌어다 놓아도 된다.
- 창을 열 때 클립보드에 주소가 있으면 자동으로 넣는다.
- 받기는 하나씩 차례로(사이트가 막지 않게). 받은 파일은 최근 결과에 들어가고 [영상 자르기]로 바로 넘길 수 있다.
- 부품(yt-dlp·Deno·FFmpeg)은 처음 받을 때 한 번 내려받는다(dl_engine). 유튜브가 안 받아지면 [고급] → 엔진 업데이트.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit,
                               QProgressBar, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from .. import APP_NAME, dl_engine, dl_threads
from ..i18n import tr
from . import icons
from .icon import make_icon, make_pixmap
from .stamp import Stamp
from .theme import (ACCENT, ACCENT_HOVER, ACCENT_SOFT, BACKGROUND, DANGER, DISABLED, FILL, HAIRLINE, HIGHLIGHT, INK,
                    ON_ACCENT, RADIUS_BUTTON, RADIUS_CARD, SECONDARY, SUCCESS, SURFACE, check_mark_path, ui_font)

log = logging.getLogger(__name__)

WINDOW_W = 720
BROWSER_NAMES = {"": "사용 안 함", "firefox": "파이어폭스", "whale": "네이버 웨일", "edge": "엣지", "chrome": "크롬"}


def _style() -> str:
    return f"""
DownloadWindow {{ background: {BACKGROUND}; }}
QLabel {{ background: transparent; color: {INK}; }}
QLabel#note {{ color: {SECONDARY}; }}
QFrame#card {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: {RADIUS_CARD}px; }}
QFrame#row {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: 14px; }}
QFrame#banner {{ background: {ACCENT_SOFT}; border-radius: 14px; }}
QPlainTextEdit {{ background: {FILL}; color: {INK}; border: 2px solid transparent; border-radius: 12px; padding: 8px 10px;
                  selection-background-color: {ACCENT}; selection-color: {ON_ACCENT}; }}
QPlainTextEdit:focus {{ border: 2px solid {ACCENT}; }}
QComboBox {{ background: {FILL}; color: {INK}; border: 2px solid transparent; border-radius: 10px; padding: 0 12px;
             min-height: 40px; }}
QComboBox:focus {{ border: 2px solid {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; color: {INK}; selection-background-color: {ACCENT};
                               selection-color: {ON_ACCENT}; border: 1px solid {HAIRLINE}; outline: none; }}
QCheckBox {{ color: {INK}; spacing: 10px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 6px; border: 2px solid {DISABLED}; background: {SURFACE}; }}
QCheckBox::indicator:checked {{ border: 2px solid {ACCENT}; background: {ACCENT}; image: url({check_mark_path()}); }}
QPushButton {{ border: none; border-radius: {RADIUS_BUTTON}px; padding: 0 18px; min-height: 40px; }}
QPushButton#primary {{ background: {ACCENT}; color: {ON_ACCENT}; min-height: 48px; padding: 0 26px; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: {FILL}; color: {DISABLED}; }}
QPushButton#secondary {{ background: {FILL}; color: {INK}; }}
QPushButton#secondary:hover {{ background: {HAIRLINE}; }}
QPushButton#secondary:disabled {{ color: {DISABLED}; }}
QPushButton#mini {{ background: {FILL}; color: {INK}; min-height: 30px; max-height: 30px; padding: 0 12px;
                    border-radius: 9px; }}
QPushButton#mini:hover {{ background: {HAIRLINE}; }}
QPushButton#text {{ background: transparent; color: {SECONDARY}; padding: 4px 8px; }}
QPushButton#text:hover {{ color: {INK}; }}
QPushButton:focus {{ border: 2px solid {HIGHLIGHT}; }}
QProgressBar {{ background: {HAIRLINE}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
QProgressBar[state="error"]::chunk {{ background: {DANGER}; }}
QProgressBar[state="done"]::chunk {{ background: {SUCCESS}; }}
QScrollArea {{ background: transparent; border: none; }}
QWidget#rows {{ background: transparent; }}
"""


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def eta_text(sec: int) -> str:
    if sec < 0:
        return ""
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def default_folder() -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation) or str(Path.home())
    return Path(base) / APP_NAME


def reveal(path: Path) -> None:
    if sys.platform != "win32":
        return
    if path.is_file():
        subprocess.Popen(["explorer", "/select,", str(path)])
    elif path.exists():
        os.startfile(path)  # noqa: S606 — 탐색기로 폴더 열기


class _Bridge(QObject):
    """작업 스레드 → 화면 스레드(시그널은 Qt가 알아서 화면 스레드로 넘긴다)."""
    event = Signal(int, object)          # 작업 번호, dl_engine.Event
    finished = Signal(int, object)       # 작업 번호, dl_engine.Result
    install_progress = Signal(str, int, int)   # 부품 이름, 받은 양, 전체
    install_done = Signal(bool, str)     # 성공, 안내


@dataclass
class _Job:
    id: int
    url: str
    fmt: str
    site: str
    site_name: str
    row: "JobRow"
    state: str = "wait"        # wait / run / done / error / cancel
    cancel: threading.Event = field(default_factory=threading.Event)
    files: list[Path] = field(default_factory=list)
    streams: list[str] = field(default_factory=list)


class JobRow(QFrame):
    """작업 한 줄: 제목 / 사이트·상태 / 진행 막대 / 버튼."""
    cancel_clicked = Signal()
    retry_clicked = Signal()
    folder_clicked = Signal()
    edit_clicked = Signal()
    remove_clicked = Signal()

    def __init__(self, url: str, site_name: str) -> None:
        super().__init__(objectName="row")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 12, 10)
        lay.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.badge = QLabel(site_name)
        self.badge.setFont(ui_font(12, QFont.Weight.Bold))
        self.badge.setStyleSheet(f"background: {FILL}; color: {SECONDARY}; border-radius: 7px; padding: 2px 8px;")
        self.badge.setFixedHeight(24)
        top.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self.title = QLabel(url)
        self.title.setFont(ui_font(15, QFont.Weight.Bold))
        self.title.setMinimumWidth(100)
        self._full_title = url
        top.addWidget(self.title, 1)
        self.buttons: dict[str, QPushButton] = {}
        for key, text, sig in (("folder", tr("폴더"), self.folder_clicked), ("edit", tr("자르기"), self.edit_clicked),
                               ("retry", tr("다시"), self.retry_clicked), ("cancel", tr("취소"), self.cancel_clicked),
                               ("remove", "✕", self.remove_clicked)):
            b = QPushButton(text, objectName="mini")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(sig.emit)
            b.setVisible(False)
            if key == "remove":
                b.setToolTip(tr("목록에서 빼기"))
            top.addWidget(b)
            self.buttons[key] = b
        lay.addLayout(top)
        self.status = QLabel(tr("기다리는 중"))
        self.status.setObjectName("note")
        self.status.setFont(ui_font(13))
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(self.status.fontMetrics().height() + 2)
        lay.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        lay.addWidget(self.bar)
        self.set_state("wait")
        self.setMinimumHeight(84)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

    def set_title(self, text: str) -> None:
        self._full_title = text
        self.title.setToolTip(text)
        self._elide()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._elide()

    def _elide(self) -> None:
        w = max(80, self.title.width())
        self.title.setText(self.title.fontMetrics().elidedText(self._full_title, Qt.TextElideMode.ElideRight, w))

    def set_state(self, state: str, text: str | None = None) -> None:
        shown = {"wait": ("cancel",), "run": ("cancel",), "done": ("folder", "edit", "remove"),
                 "audio": ("folder", "remove"), "error": ("retry", "remove"), "cancel": ("retry", "remove")}[state]
        for key, b in self.buttons.items():
            b.setVisible(key in shown)
        if text is not None:
            self.status.setText(text)
        color = {"error": DANGER, "done": SUCCESS, "audio": SUCCESS}.get(state, SECONDARY)
        self.status.setStyleSheet(f"color: {color};")
        bar_state = {"error": "error", "cancel": "error", "done": "done", "audio": "done"}.get(state, "")
        self.bar.setProperty("state", bar_state)
        self.bar.style().unpolish(self.bar)
        self.bar.style().polish(self.bar)
        if state in ("done", "audio"):
            self.bar.setRange(0, 1000)
            self.bar.setValue(1000)
        if state == "wait":
            self.bar.setRange(0, 1000)
            self.bar.setValue(0)

    def set_busy(self) -> None:
        self.bar.setRange(0, 0)  # 전체 크기를 모를 때 움직이는 막대

    def set_progress(self, frac: float) -> None:
        if self.bar.maximum() == 0:
            self.bar.setRange(0, 1000)
        self.bar.setValue(int(max(0.0, min(1.0, frac)) * 1000))


class DownloadWindow(QWidget):
    downloaded = Signal(list)       # list[Path]: 받은 파일(최근 결과·알림)
    edit_requested = Signal(list)   # list[Path]: 영상 자르기로 열기
    settings_changed = Signal()     # 저장 폴더·형식·고급 설정을 바꿨다

    def __init__(self, settings, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.settings = settings
        self.setWindowTitle(f"{tr('영상 받기')} — {APP_NAME}")
        self.setWindowIcon(make_icon())
        self.setStyleSheet(_style())
        self.setFont(ui_font(15))
        self.setMinimumWidth(WINDOW_W)
        self.resize(WINDOW_W, 820)
        self.setAcceptDrops(True)

        self._bridge = _Bridge(self)
        self._bridge.event.connect(self._on_event)
        self._bridge.finished.connect(self._on_finished)
        self._bridge.install_progress.connect(self._on_install_progress)
        self._bridge.install_done.connect(self._on_install_done)
        self._jobs: list[_Job] = []
        self._next_id = 1
        self._running: _Job | None = None
        self._installing = False
        self._install_cancel = threading.Event()
        self._closing = False
        self._auto_tried = False  # 받기를 누를 때 빠진 부품 자동 설치는 한 번만(실패하면 되풀이하지 않는다)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(14)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(make_pixmap(34))
        brand.addWidget(logo)
        name = QLabel(tr("영상 받기"))
        name.setFont(ui_font(22, QFont.Weight.Bold))
        brand.addWidget(name)
        sub = QLabel(tr("유튜브 · 스레드 · 인스타그램 · 페이스북"))
        sub.setObjectName("note")
        sub.setFont(ui_font(14))
        brand.addWidget(sub, 0, Qt.AlignmentFlag.AlignBottom)
        brand.addStretch()
        brand.addWidget(Stamp(11), 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(brand)

        # 부품 안내(처음 한 번)
        self._banner = QFrame(objectName="banner")
        bl = QVBoxLayout(self._banner)
        bl.setContentsMargins(16, 12, 16, 12)
        bl.setSpacing(6)
        brow = QHBoxLayout()
        self._banner_text = QLabel()
        self._banner_text.setWordWrap(True)
        self._banner_text.setFont(ui_font(14))
        brow.addWidget(self._banner_text, 1)
        self._install_btn = QPushButton(tr("부품 설치"), objectName="secondary")
        self._install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._install_btn.setMinimumWidth(150)
        self._install_btn.clicked.connect(self._toggle_install)
        brow.addWidget(self._install_btn)
        bl.addLayout(brow)
        self._install_bar = QProgressBar()
        self._install_bar.setTextVisible(False)
        self._install_bar.setRange(0, 1000)
        self._install_bar.setVisible(False)
        bl.addWidget(self._install_bar)
        root.addWidget(self._banner)

        # 주소 입력
        card = QFrame(objectName="card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(10)
        self.box = QPlainTextEdit()
        self.box.setPlaceholderText(tr("영상 주소를 붙여 넣으세요 (여러 개면 한 줄에 하나씩)\n예) https://youtu.be/…   https://www.threads.com/@…/post/…"))
        self.box.setFont(ui_font(14))
        self.box.setFixedHeight(96)
        self.box.textChanged.connect(self._update_count)
        cl.addWidget(self.box)
        row = QHBoxLayout()
        row.setSpacing(8)
        paste = QPushButton(tr("주소 붙여넣기"), objectName="secondary")
        paste.setCursor(Qt.CursorShape.PointingHandCursor)
        paste.clicked.connect(self.paste_clipboard)
        row.addWidget(paste)
        clear = QPushButton(tr("지우기"), objectName="text")
        clear.setCursor(Qt.CursorShape.PointingHandCursor)
        clear.clicked.connect(self.box.clear)
        row.addWidget(clear)
        self._count = QLabel("")
        self._count.setObjectName("note")
        self._count.setFont(ui_font(13))
        row.addWidget(self._count)
        row.addStretch()
        self.fmt = QComboBox()
        for f in dl_engine.FORMATS:
            self.fmt.addItem(tr(f.label), f.key)
        i = self.fmt.findData(getattr(settings, "dl_format", "mp4"))
        self.fmt.setCurrentIndex(max(0, i))
        self.fmt.currentIndexChanged.connect(self._on_options_changed)
        self.fmt.setMinimumWidth(250)
        row.addWidget(self.fmt)
        cl.addLayout(row)
        frow = QHBoxLayout()
        frow.setSpacing(8)
        fl = QLabel(tr("저장 위치"))
        fl.setObjectName("note")
        fl.setFont(ui_font(13))
        frow.addWidget(fl)
        self._folder_label = QLabel()
        self._folder_label.setFont(ui_font(13, QFont.Weight.Bold))
        frow.addWidget(self._folder_label, 1)
        change = QPushButton(tr("바꾸기"), objectName="mini")
        change.setCursor(Qt.CursorShape.PointingHandCursor)
        change.clicked.connect(self._choose_folder)
        frow.addWidget(change)
        openf = QPushButton(tr("열기"), objectName="mini")
        openf.setCursor(Qt.CursorShape.PointingHandCursor)
        openf.clicked.connect(lambda: self._open_folder())
        frow.addWidget(openf)
        cl.addLayout(frow)
        self.go = QPushButton(tr("⬇  받기"), objectName="primary")
        self.go.setFont(ui_font(17, QFont.Weight.Bold))
        self.go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.go.clicked.connect(self.start)
        cl.addWidget(self.go)
        root.addWidget(card)

        # 작업 목록
        head = QHBoxLayout()
        lt = QLabel(tr("받기 목록"))
        lt.setFont(ui_font(15, QFont.Weight.Bold))
        head.addWidget(lt)
        head.addStretch()
        self._clear_done = QPushButton(tr("끝난 것 지우기"), objectName="text")
        self._clear_done.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_done.clicked.connect(self._remove_finished)
        head.addWidget(self._clear_done)
        root.addLayout(head)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget(objectName="rows")
        self._rows = QVBoxLayout(holder)
        self._rows.setContentsMargins(0, 0, 4, 0)
        self._rows.setSpacing(8)
        self._empty = QLabel(tr("아직 받은 영상이 없습니다. 주소를 넣고 [받기]를 누르세요.\n브라우저 주소창의 주소를 이 창으로 끌어다 놓아도 됩니다."))
        self._empty.setObjectName("note")
        self._empty.setFont(ui_font(14))
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setMinimumHeight(90)
        self._rows.addWidget(self._empty)
        self._rows.addStretch()
        self._scroll.setWidget(holder)
        self._scroll.setMinimumHeight(220)
        root.addWidget(self._scroll, 1)

        # 고급
        self._adv_btn = QPushButton(objectName="text")
        self._adv_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._adv_btn.clicked.connect(self._toggle_advanced)
        root.addWidget(self._adv_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self._adv = QFrame(objectName="card")
        al = QVBoxLayout(self._adv)
        al.setContentsMargins(16, 12, 16, 12)
        al.setSpacing(8)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel(tr("로그인한 브라우저 쓰기")))
        self.browser = QComboBox()
        for key in dl_engine.COOKIE_BROWSERS:
            self.browser.addItem(tr(BROWSER_NAMES[key]), key)
        self.browser.setCurrentIndex(max(0, self.browser.findData(getattr(settings, "dl_cookies", ""))))
        self.browser.currentIndexChanged.connect(self._on_options_changed)
        r1.addWidget(self.browser)
        r1.addStretch()
        al.addLayout(r1)
        n1 = QLabel(tr("비공개 계정·연령 제한·로그인해야 보이는 글을 받을 때만 고르세요. 그 브라우저는 모두 닫은 뒤 받으세요(파이어폭스가 가장 잘 됩니다)."))
        n1.setObjectName("note")
        n1.setWordWrap(True)
        n1.setFont(ui_font(13))
        al.addWidget(n1)
        self.insecure = QCheckBox(tr("인증서 오류 무시 (학교망에서 '인증서' 오류로 실패할 때만)"))
        self.insecure.setChecked(bool(getattr(settings, "dl_insecure", False)))
        self.insecure.toggled.connect(self._on_options_changed)
        al.addWidget(self.insecure)
        self.playlist = QCheckBox(tr("재생목록 주소면 목록 전체 받기"))
        al.addWidget(self.playlist)
        r2 = QHBoxLayout()
        self._version = QLabel()
        self._version.setObjectName("note")
        self._version.setFont(ui_font(13))
        r2.addWidget(self._version, 1)
        self._update_btn = QPushButton(tr("엔진 업데이트"), objectName="mini")
        self._update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._update_btn.setToolTip(tr("유튜브가 갑자기 안 받아지면 누르세요(yt-dlp 새 판을 받습니다)."))
        self._update_btn.clicked.connect(self._update_engine)
        r2.addWidget(self._update_btn)
        parts_btn = QPushButton(tr("부품 폴더"), objectName="mini")
        parts_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        parts_btn.clicked.connect(lambda: reveal(dl_engine.engine_dir()))
        r2.addWidget(parts_btn)
        al.addLayout(r2)
        root.addWidget(self._adv)
        self._adv.setVisible(False)
        self._toggle_advanced(show=False)

        notice = QLabel(tr("본인 저작물·허락받은 자료·수업 목적(저작권법 제25조) 범위에서만 쓰세요. "
                           "유튜브 약관은 프리미엄 저장 외의 다운로드를 허용하지 않습니다."))
        notice.setObjectName("note")
        notice.setWordWrap(True)
        notice.setFont(ui_font(12))
        root.addWidget(notice)

        self._refresh_folder()
        self._refresh_engine()
        self._update_count()

    # ---- 설정 ----
    def folder(self) -> Path:
        text = getattr(self.settings, "dl_dir", "")
        return Path(text) if text else default_folder()

    def _refresh_folder(self) -> None:
        f = str(self.folder())
        self._folder_label.setText(self._folder_label.fontMetrics().elidedText(f, Qt.TextElideMode.ElideMiddle, 430))
        self._folder_label.setToolTip(f)

    def _choose_folder(self) -> None:
        start = self.folder()
        picked = QFileDialog.getExistingDirectory(self, tr("저장할 폴더"), str(start if start.exists() else Path.home()))
        if picked:
            self.settings.dl_dir = picked
            self._refresh_folder()
            self.settings_changed.emit()

    def _open_folder(self, path: Path | None = None) -> None:
        target = path or self.folder()
        if not target.exists():
            try:
                target.mkdir(parents=True, exist_ok=True)
            except OSError:
                return
        reveal(target)

    def _on_options_changed(self) -> None:
        self.settings.dl_format = self.fmt.currentData()
        self.settings.dl_cookies = self.browser.currentData()
        self.settings.dl_insecure = self.insecure.isChecked()
        self.settings_changed.emit()

    def _toggle_advanced(self, show: bool | None = None) -> None:
        vis = (not self._adv.isVisible()) if show is None else show
        self._adv.setVisible(vis)
        self._adv_btn.setText(("▾ " if vis else "▸ ") + tr("고급 (로그인·학교망·엔진 업데이트)"))

    # ---- 주소 ----
    def _update_count(self) -> None:
        n = len(dl_engine.find_urls(self.box.toPlainText()))
        self._count.setText(tr("주소 {n}개").format(n=n) if n else "")
        self.go.setEnabled(n > 0)

    def paste_clipboard(self) -> bool:
        text = QGuiApplication.clipboard().text()
        urls = dl_engine.find_urls(text)
        if not urls:
            self._count.setText(tr("클립보드에 주소가 없습니다"))
            return False
        self.add_urls(urls)
        return True

    def add_urls(self, urls: list[str]) -> None:
        have = dl_engine.find_urls(self.box.toPlainText())
        new = [u for u in urls if u not in have]
        if not new:
            return
        cur = self.box.toPlainText().rstrip()
        self.box.setPlainText((cur + "\n" if cur else "") + "\n".join(new))

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        md = e.mimeData()
        if md.hasUrls() or md.hasText():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        md = e.mimeData()
        urls = [u.toString() for u in md.urls() if u.scheme() in ("http", "https")] if md.hasUrls() else []
        urls += dl_engine.find_urls(md.text()) if md.hasText() else []
        if urls:
            self.add_urls(list(dict.fromkeys(urls)))
            e.acceptProposedAction()

    def show_front(self, prefill: bool = True) -> None:
        if prefill and not self.box.toPlainText().strip():
            text = QGuiApplication.clipboard().text()
            if dl_engine.find_urls(text):
                self.add_urls(dl_engine.find_urls(text))
                self._count.setText(self._count.text() + " · " + tr("클립보드에서 넣었습니다"))
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ---- 부품 ----
    def _refresh_engine(self) -> None:
        missing = dl_engine.missing_parts()
        if self._installing:
            return
        if missing:
            total = sum(p.size_mb for p in missing)
            names = ", ".join(p.name for p in missing)
            self._banner_text.setText(tr("처음 한 번 부품을 내려받아야 합니다: {names} (약 {mb}MB). "
                                         "[받기]를 누르면 자동으로 설치합니다.").format(names=names, mb=total))
            self._install_btn.setText(tr("부품 설치"))
            self._banner.setVisible(True)
        else:
            self._banner.setVisible(False)
        self._version.setText(tr("엔진: yt-dlp {v}").format(v=self._version_text) if self._version_text
                              else tr("엔진: 아직 설치하지 않음"))
        self._update_btn.setEnabled(dl_engine.has_ytdlp())

    _version_text = ""

    def _load_version(self) -> None:
        def work():
            v = dl_engine.ytdlp_version()
            QTimer.singleShot(0, self, lambda: self._set_version(v))
        threading.Thread(target=work, daemon=True).start()

    def _set_version(self, v: str) -> None:
        self._version_text = v
        self._refresh_engine()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        if dl_engine.has_ytdlp() and not self._version_text:
            self._load_version()

    def _toggle_install(self) -> None:
        if self._installing:
            self._install_cancel.set()
            return
        self.install_parts()

    def install_parts(self, parts: list[dl_engine.Part] | None = None) -> None:
        parts = parts if parts is not None else dl_engine.missing_parts()
        if self._installing or not parts:
            return
        self._installing = True
        self._install_cancel = threading.Event()
        self._banner.setVisible(True)
        self._install_bar.setVisible(True)
        self._install_bar.setValue(0)
        self._install_btn.setText(tr("멈추기"))
        self._update_btn.setEnabled(False)
        self._auto_tried = True
        bridge, cancel = self._bridge, self._install_cancel

        def work():
            try:
                for part in parts:
                    bridge.install_progress.emit(part.name, 0, part.size_mb * 1024 * 1024)
                    dl_engine.install_part(part, lambda d, t, n=part.name: bridge.install_progress.emit(n, d, t), cancel)
                bridge.install_done.emit(True, "")
            except dl_engine.Cancelled:
                bridge.install_done.emit(False, tr("부품 설치를 멈췄습니다."))
            except Exception as e:  # noqa: BLE001 — 어떤 오류든 화면에 알리고 앱은 살린다
                log.warning("부품 설치 실패: %r", e)
                text = str(e)
                if "CERTIFICATE" in text.upper():
                    msg = tr("인증서 확인에 실패해 부품을 받지 못했습니다(학교망 보안 장비). 다른 인터넷(휴대폰 핫스팟 등)에서 한 번만 설치해 주세요.")
                else:
                    msg = tr("부품을 받지 못했습니다. 인터넷 연결을 확인해 주세요. ({error})").format(error=text[:120])
                bridge.install_done.emit(False, msg)

        threading.Thread(target=work, daemon=True).start()

    def _on_install_progress(self, name: str, done: int, total: int) -> None:
        if total > 0:
            self._install_bar.setRange(0, 1000)
            self._install_bar.setValue(int(done / total * 1000))
            self._banner_text.setText(tr("{name} 받는 중… {done} / {total}").format(
                name=name, done=human_size(done), total=human_size(total)))
        else:
            self._install_bar.setRange(0, 0)
            self._banner_text.setText(tr("{name} 받는 중… {done}").format(name=name, done=human_size(done)))

    def _on_install_done(self, ok: bool, message: str) -> None:
        self._installing = False
        self._install_bar.setVisible(False)
        self._version_text = ""
        self._refresh_engine()
        if ok:
            self._load_version()
            self._pump()
            return
        self._banner.setVisible(True)
        self._banner_text.setText(message)
        self._install_btn.setText(tr("다시 설치"))
        self._pump()

    def _update_engine(self) -> None:
        if self._installing or self._running is not None:
            self._version.setText(tr("받는 중에는 업데이트할 수 없습니다."))
            return
        self.install_parts([dl_engine.PARTS[0]])

    # ---- 받기 ----
    def start(self) -> None:
        urls = dl_engine.find_urls(self.box.toPlainText())
        if not urls:
            return
        fmt = self.fmt.currentData()
        for url in urls:
            self._add_job(url, fmt)
        self.box.clear()
        self._pump()

    def _add_job(self, url: str, fmt: str) -> _Job:
        site, site_name = dl_engine.site_of(url)
        row = JobRow(url, site_name)
        job = _Job(self._next_id, url, fmt, site, site_name, row)
        self._next_id += 1
        row.cancel_clicked.connect(lambda j=job: self._cancel(j))
        row.retry_clicked.connect(lambda j=job: self._retry(j))
        row.folder_clicked.connect(lambda j=job: self._open_folder(j.files[0] if j.files else None))
        row.edit_clicked.connect(lambda j=job: self.edit_requested.emit([f for f in j.files if f.exists()]))
        row.remove_clicked.connect(lambda j=job: self._remove(j))
        self._jobs.append(job)
        self._empty.setVisible(False)
        self._rows.insertWidget(self._rows.count() - 1, row)
        QTimer.singleShot(0, lambda: self._scroll.ensureWidgetVisible(row))
        return job

    def _pump(self) -> None:
        if self._running is not None or self._closing:
            return
        job = next((j for j in self._jobs if j.state == "wait"), None)
        if job is None:
            return
        if self._installing:
            return
        if job.site != "threads" and dl_engine.missing_parts() and not self._auto_tried:
            # 처음 받을 때 부품을 한 번 자동 설치(FFmpeg·Deno는 고화질 합치기·MP3·유튜브 해독에 필요)
            self._auto_tried = True
            job.row.set_state("wait", tr("부품을 설치한 뒤 받습니다…"))
            self.install_parts()
            return
        if job.site != "threads" and not dl_engine.has_ytdlp():
            job.state = "error"
            job.row.set_state("error", tr("부품(yt-dlp)이 없어 받지 못했습니다. 위의 [다시 설치]를 눌러 주세요."))
            self._pump()
            return
        self._run(job)

    def _run(self, job: _Job) -> None:
        self._running = job
        job.state = "run"
        job.cancel = threading.Event()
        job.files = []
        job.streams = []
        job.row.set_state("run", tr("연결하는 중…"))
        job.row.set_busy()
        folder = self.folder()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self._bridge.finished.emit(job.id, dl_engine.Result(False, error=repr(e),
                                                                message=tr("저장 폴더를 만들 수 없습니다: {f}").format(f=folder)))
            return
        bridge, jid, cancel = self._bridge, job.id, job.cancel
        if job.site == "threads":
            target = lambda: dl_threads.download(job.url, folder, lambda ev: bridge.event.emit(jid, ev), cancel)  # noqa: E731
        else:
            args = dl_engine.build_args(job.url, job.fmt, folder, cookies=self.browser.currentData() or "",
                                        insecure=self.insecure.isChecked(), playlist=self.playlist.isChecked())
            log.info("yt-dlp: %s", " ".join(args[1:]))
            target = lambda: dl_engine.run_ytdlp(args, lambda ev: bridge.event.emit(jid, ev), cancel, folder)  # noqa: E731

        def work():
            try:
                res = target()
            except Exception as e:  # noqa: BLE001
                log.exception("받기 실패")
                res = dl_engine.Result(False, error=repr(e), message=tr("받는 중 오류가 났습니다: {e}").format(e=str(e)[:150]))
            bridge.finished.emit(jid, res)

        threading.Thread(target=work, daemon=True).start()

    def _job(self, jid: int) -> _Job | None:
        return next((j for j in self._jobs if j.id == jid), None)

    def _on_event(self, jid: int, ev: dl_engine.Event) -> None:
        job = self._job(jid)
        if job is None or job.state != "run":
            return
        row = job.row
        if ev.kind == "title":
            row.set_title(ev.text)
        elif ev.kind == "progress":
            if ev.stream and ev.stream not in job.streams:
                job.streams.append(ev.stream)
            part = ""
            fmt = next((f for f in dl_engine.FORMATS if f.key == job.fmt), None)
            if job.site != "threads" and fmt and not fmt.audio_only and dl_engine.has_ffmpeg():
                part = tr("영상") if len(job.streams) <= 1 else tr("소리")
                part = f"[{part}] "
            if ev.total > 0:
                row.set_progress(ev.done / ev.total)
                bits = [f"{ev.done / ev.total * 100:.0f}%", f"{human_size(ev.done)} / {human_size(ev.total)}"]
            else:
                row.set_busy()
                bits = [human_size(ev.done)]
            if ev.speed:
                bits.append(f"{human_size(ev.speed)}/s")
            if ev.eta >= 0:
                bits.append(tr("남은 시간 {t}").format(t=eta_text(ev.eta)))
            row.status.setText(part + " · ".join(bits))
        elif ev.kind == "info" and ev.text in ("합치는 중", "변환하는 중"):
            row.set_busy()
            row.status.setText(tr(ev.text) + "…")
        elif ev.kind == "file":
            p = Path(ev.text)
            if p not in job.files:
                job.files.append(p)

    def _on_finished(self, jid: int, res: dl_engine.Result) -> None:
        job = self._job(jid)
        if self._running is not None and self._running.id == jid:
            self._running = None
        if job is None:
            self._pump()
            return
        if res.title:
            job.row.set_title(res.title)
        if res.cancelled:
            job.state = "cancel"
            job.row.set_state("cancel", tr("취소했습니다."))
        elif res.ok:
            job.state = "done"
            job.files = [Path(f) for f in res.files]
            names = ", ".join(f.name for f in job.files[:2])
            size = sum(f.stat().st_size for f in job.files if f.exists())
            audio = all(f.suffix.lower() in (".mp3", ".m4a", ".opus", ".webm", ".aac") for f in job.files)
            job.row.set_state("audio" if audio else "done", tr("완료 · {size} · {names}").format(size=human_size(size), names=names))
            self.downloaded.emit(list(job.files))
        else:
            job.state = "error"
            job.row.set_state("error", tr(res.message) if res.message else tr("받지 못했습니다."))
            if res.error:
                job.row.status.setToolTip(res.error[:2000])
        self._pump()

    def _cancel(self, job: _Job) -> None:
        if job.state == "run":
            job.cancel.set()
            job.row.status.setText(tr("멈추는 중…"))
        elif job.state == "wait":
            job.state = "cancel"
            job.row.set_state("cancel", tr("취소했습니다."))

    def _retry(self, job: _Job) -> None:
        job.state = "wait"
        job.fmt = self.fmt.currentData()
        job.row.set_state("wait", tr("기다리는 중"))
        self._pump()

    def _remove(self, job: _Job) -> None:
        if job.state == "run":
            return
        self._jobs.remove(job)
        job.row.setParent(None)
        job.row.deleteLater()
        self._empty.setVisible(not self._jobs)

    def _remove_finished(self) -> None:
        for job in [j for j in self._jobs if j.state in ("done", "error", "cancel")]:
            self._remove(job)

    def busy(self) -> bool:
        return self._running is not None or self._installing or any(j.state == "wait" for j in self._jobs)

    def shutdown(self) -> None:
        """앱을 끌 때: 받는 중·설치 중인 것을 멈춘다."""
        self._closing = True
        self._install_cancel.set()
        for job in self._jobs:
            job.cancel.set()

    def closeEvent(self, e) -> None:  # noqa: N802
        # 받는 중이면 창만 숨기고 계속 받는다(트레이에서 다시 열면 이어서 보인다)
        if self.busy():
            e.ignore()
            self.hide()
            return
        super().closeEvent(e)
