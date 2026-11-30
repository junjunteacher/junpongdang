"""PDF 보기·편집 창 (귀여운 클레이 테마의 데스크톱 문서 앱 구성).

사이드바 보기: 왼쪽 한 줄 썸네일 + 넓은 본문(모든 쪽을 세로로 이어 봄, 보이는 쪽만 그림).
격자 보기: 썸네일만 넓게 펼쳐 쪽을 한눈에 정리.
썸네일을 끌어 순서 바꾸기, 여러 쪽 선택 후 삭제·회전·앞뒤 이동. 저장하면 원본은 그대로 두고 '이름_edited.pdf'.

UX 원칙(ui-ux-pro-max): 선 아이콘(이모지·기호 대신), 드래그 외 대안 조작(버튼·단축키),
삭제는 확인 창 대신 '되돌리기'가 달린 알림 카드, 현재 위치·선택을 강조색으로 표시, 불러오는 진행 표시.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pymupdf
from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut, QTransform
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
                               QListView, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSizePolicy,
                               QStyledItemDelegate, QStyle, QToolButton, QVBoxLayout, QWidget)

from .. import APP_NAME
from ..converter import ConversionError
from ..converter.pdf import open_pdf
from ..converter.pdf_edit import PageRef, save_edited
from ..i18n import tr
from . import icons, mascot
from .icon import make_icon
from .theme import (ACCENT, ACCENT_HOVER, ACCENT_SOFT, BACKGROUND, DANGER, DANGER_SOFT, DISABLED, FILL, HAIRLINE, INK,
                    HIGHLIGHT, ON_ACCENT, SECONDARY, SUCCESS, SUCCESS_SOFT, SURFACE, ui_font)

THUMB_W = 132           # 썸네일 그림 폭(논리 px)
CELL = QSize(168, 214)  # 격자 한 칸
ROLE_INDEX = Qt.ItemDataRole.UserRole
ROLE_ROT = Qt.ItemDataRole.UserRole + 1

_STYLE = f"""
QWidget#root {{ background: {BACKGROUND}; }}
QFrame#bar {{ background: {SURFACE}; border-bottom: 2px solid {HAIRLINE}; }}
QLabel {{ color: {INK}; background: transparent; }}
QLabel#muted {{ color: {SECONDARY}; }}
QLabel#pageno {{ color: {INK}; padding: 0 4px; }}
QWidget#empty {{ background: {BACKGROUND}; }}
QListWidget {{ background: {BACKGROUND}; border: none; outline: none; }}
QScrollArea {{ background: {BACKGROUND}; border: none; }}
QWidget#pages {{ background: {BACKGROUND}; }}
QFrame#vrule {{ background: {HAIRLINE}; }}
QFrame#group {{ background: {FILL}; border-radius: 14px; }}
QToolButton {{ background: transparent; border: none; border-radius: 11px; }}
QToolButton:hover {{ background: {ACCENT_SOFT}; }}
QToolButton:pressed {{ background: {ACCENT_SOFT}; }}
QToolButton:checked {{ background: {SURFACE}; }}
QToolButton:focus {{ border: 2px solid {ACCENT}; }}
QPushButton {{ border: none; color: {INK}; background: transparent; }}
QPushButton#zoomlabel {{ border-radius: 11px; padding: 0 8px; }}
QPushButton#zoomlabel:hover {{ background: {ACCENT_SOFT}; }}
QPushButton:disabled {{ color: {DISABLED}; }}
QPushButton:focus {{ border: 2px solid {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; color: {ON_ACCENT}; border-radius: 17px; padding: 0 20px;
                       min-height: 36px; max-height: 36px; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: {HAIRLINE}; color: {SURFACE}; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 3px; }}
QScrollBar::handle:vertical {{ background: {DISABLED}; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QToolTip {{ color: {INK}; background: {SURFACE}; border: 2px solid {HAIRLINE}; border-radius: 10px; padding: 6px 10px; }}
QMessageBox {{ background: {SURFACE}; }}
QMessageBox QLabel {{ color: {INK}; }}
QMessageBox QPushButton {{ background: {FILL}; color: {INK}; border-radius: 12px; padding: 0 16px;
                           min-width: 72px; min-height: 32px; }}
QMessageBox QPushButton:hover {{ background: {ACCENT_SOFT}; }}
QMessageBox QPushButton:default {{ background: {ACCENT}; color: {ON_ACCENT}; }}
QMessageBox QPushButton:default:hover {{ background: {ACCENT_HOVER}; }}
"""


def _qimage(pix: pymupdf.Pixmap) -> QImage:
    return QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()


TITLE_MAX_W = 220  # PDF 편집 툴바의 파일 이름 칸 폭(넘치면 가운데를 …로)
TITLE_MIN_W = 150

class ThumbLoader(QThread):
    """작업 스레드에서 썸네일을 그린다(PDF 문서 객체는 스레드마다 따로 연다)."""

    rendered = Signal(int, QImage)

    def __init__(self, path: Path, scale: float) -> None:
        super().__init__()
        self.path, self.scale = path, scale

    def run(self) -> None:
        try:
            doc = pymupdf.open(self.path)
        except Exception:
            return
        try:
            for i, page in enumerate(doc):
                if self.isInterruptionRequested():
                    return
                zoom = THUMB_W * self.scale / max(page.rect.width, 1)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
                self.rendered.emit(i, _qimage(pix))
        finally:
            doc.close()


class PageDelegate(QStyledItemDelegate):
    """썸네일 칸: 종이 그림 + 아래에 쪽 번호. 선택되면 강조색 테두리."""

    def __init__(self, editor: "PdfEditor") -> None:
        super().__init__(editor)
        self.editor = editor
        self._rotated: dict[tuple[int, int], QPixmap] = {}

    def clear_cache(self) -> None:
        self._rotated.clear()

    def sizeHint(self, option, index) -> QSize:
        return CELL

    def _pixmap(self, orig: int, rot: int) -> QPixmap | None:
        base = self.editor.thumbs.get(orig)
        if base is None:
            return None
        key = (orig, rot % 360)
        if key not in self._rotated:
            self._rotated[key] = base if not rot % 360 else base.transformed(QTransform().rotate(rot))
        return self._rotated[key]

    def paint(self, p: QPainter, option, index) -> None:
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        orig, rot = index.data(ROLE_INDEX), index.data(ROLE_ROT) or 0
        area = QRect(r.x() + 14, r.y() + 10, r.width() - 28, r.height() - 46)
        pm = self._pixmap(orig, rot)
        if pm is not None:
            dpr = pm.devicePixelRatio() or 1
            size = QSize(int(pm.width() / dpr), int(pm.height() / dpr)).scaled(area.size(),
                                                                               Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect(0, 0, size.width(), size.height())
            target.moveCenter(area.center())
            target.moveBottom(area.bottom())
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 18))
            p.drawRoundedRect(QRectF(target).adjusted(-1, 0, 1, 3), 3, 3)  # 옅은 바닥 그림자
            p.drawPixmap(target, pm)
            p.setPen(QPen(QColor(HAIRLINE), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(target).adjusted(0.5, 0.5, -0.5, -0.5))
            frame = target
        else:  # 아직 그리는 중
            frame = QRect(0, 0, int(area.width() * 0.78), area.height())
            frame.moveCenter(area.center())
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(SURFACE))
            p.drawRect(frame)
        if selected:
            p.setPen(QPen(QColor(ACCENT), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(frame).adjusted(-5, -5, 5, 5), 6, 6)
        # 쪽 번호(지금 위치) + 옮긴 쪽이면 원래 번호
        pos = index.row() + 1
        label_rect = QRect(r.x(), r.bottom() - 32, r.width(), 18)
        p.setFont(ui_font(12, QFont.Weight.DemiBold))
        if selected:
            pill = QRect(0, 0, max(26, 10 + len(str(pos)) * 8), 18)
            pill.moveCenter(label_rect.center())
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(HIGHLIGHT))  # 고른 쪽 번호: 노란 알약
            p.drawRoundedRect(pill, 9, 9)
            p.setPen(QColor("#141414"))
        else:
            p.setPen(QColor(INK))
        p.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, str(pos))
        notes = []
        if orig + 1 != pos:
            notes.append(tr("원래 {n}쪽").format(n=orig + 1))
        if rot % 360:
            notes.append(tr("{deg}° 회전").format(deg=rot % 360))
        if notes:
            p.setFont(ui_font(10))
            p.setPen(QColor(SECONDARY))
            p.drawText(QRect(r.x(), r.bottom() - 15, r.width(), 14), Qt.AlignmentFlag.AlignCenter, " · ".join(notes))
        p.restore()


class PreviewArea(QScrollArea):
    """모든 쪽을 세로로 이어 보여 준다. 화면에 들어온 쪽만 그린다."""

    page_changed = Signal(int, int)  # 지금 보이는 쪽(1부터), 전체

    GAP = 16

    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.doc: pymupdf.Document | None = None
        self.pages: list[PageRef] = []
        self.zoom = 1.0  # 폭 맞춤 기준 배율
        self._labels: list[QLabel] = []
        self._rendered: dict[int, tuple] = {}
        holder = QWidget(objectName="pages")
        self._lay = QVBoxLayout(holder)
        self._lay.setContentsMargins(24, 20, 24, 24)
        self._lay.setSpacing(self.GAP)
        self._lay.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.setWidget(holder)
        self._timer = QTimer(self, singleShot=True, interval=30, timeout=self._render_visible)
        self._relayout_timer = QTimer(self, singleShot=True, interval=120, timeout=self.relayout)
        self.verticalScrollBar().valueChanged.connect(self._on_scroll)
        self.viewport().installEventFilter(self)

    def eventFilter(self, obj, e):
        if obj is self.viewport() and e.type() == QEvent.Type.Wheel and e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.set_zoom(self.zoom * (1.12 if e.angleDelta().y() > 0 else 1 / 1.12))
            return True
        if obj is self.viewport() and e.type() == QEvent.Type.Resize:
            self._relayout_timer.start()  # 크기 조절 중에는 모았다가 한 번만 다시 배치
        return super().eventFilter(obj, e)

    def set_pages(self, doc: pymupdf.Document | None, pages: list[PageRef]) -> None:
        self.doc, self.pages = doc, list(pages)
        self.relayout()

    def set_zoom(self, zoom: float) -> None:
        self.zoom = min(4.0, max(0.25, zoom))
        self.relayout()

    def _page_size(self, ref: PageRef) -> tuple[float, float]:
        rect = self.doc[ref.index].rect  # 원래 회전이 반영된 크기
        w, h = rect.width, rect.height
        return (h, w) if ref.rotation % 180 else (w, h)

    def relayout(self) -> None:
        for lbl in self._labels:
            # 레이아웃에서 바로 빼야 새 쪽들의 위치가 옛 쪽 높이만큼 밀리지 않는다
            self._lay.removeWidget(lbl)
            lbl.setParent(None)
            lbl.deleteLater()
        self._labels, self._rendered = [], {}
        if not self.doc:
            return
        avail = max(200, self.viewport().width() - 48 - 12)
        for ref in self.pages:
            w, h = self._page_size(ref)
            scale = avail / w * self.zoom
            lbl = QLabel()
            lbl.setFixedSize(int(w * scale), int(h * scale))
            lbl.setStyleSheet(f"background: {SURFACE}; border: 1px solid {HAIRLINE};")
            lbl.setProperty("scale", scale)
            self._lay.addWidget(lbl, 0, Qt.AlignmentFlag.AlignHCenter)
            self._labels.append(lbl)
        self._timer.start()

    def _on_scroll(self) -> None:
        self._timer.start()
        self._emit_current()

    def _emit_current(self) -> None:
        if not self._labels:
            return
        mid = self.verticalScrollBar().value() + self.viewport().height() // 3
        current = 1
        for i, lbl in enumerate(self._labels):
            if lbl.y() <= mid:
                current = i + 1
        self.page_changed.emit(current, len(self._labels))

    def _render_visible(self) -> None:
        if not self.doc:
            return
        top = self.verticalScrollBar().value() - 400
        bottom = top + self.viewport().height() + 800
        dpr = self.devicePixelRatioF()
        for i, (lbl, ref) in enumerate(zip(self._labels, self.pages)):
            if lbl.y() + lbl.height() < top or lbl.y() > bottom:
                continue
            key = (ref.index, ref.rotation % 360, round(lbl.property("scale"), 3))
            if self._rendered.get(i) == key:
                continue
            zoom = lbl.property("scale") * dpr
            pix = self.doc[ref.index].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom).prerotate(ref.rotation),
                                                 alpha=False)
            pm = QPixmap.fromImage(_qimage(pix))
            pm.setDevicePixelRatio(dpr)
            lbl.setPixmap(pm)
            self._rendered[i] = key
        self._emit_current()

    def scroll_to(self, row: int) -> None:
        if 0 <= row < len(self._labels):
            self.verticalScrollBar().setValue(self._labels[row].y() - 12)


class Toast(QFrame):
    """편집 창 오른쪽 아래에 잠깐 떴다 사라지는 파스텔 알림 카드: 상태 아이콘 + 문구 + 글자 버튼."""

    KINDS = {  # 종류: (아이콘, 아이콘 색, 카드 바탕)
        "success": ("check-circle", SUCCESS, SUCCESS_SOFT),
        "error": ("alert-circle", DANGER, DANGER_SOFT),
        "info": ("info", ACCENT, ACCENT_SOFT),
    }

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        shadow = QGraphicsDropShadowEffect(self, blurRadius=22, offset=QPoint(0, 4), color=QColor(46, 42, 71, 45))
        self.setGraphicsEffect(shadow)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 12, 0)
        lay.setSpacing(10)
        self.icon = QLabel()
        self.text = QLabel()
        self.text.setFont(ui_font(13))
        self.action = QPushButton()
        self.action.setFont(ui_font(13, QFont.Weight.DemiBold))
        self.action.setCursor(Qt.CursorShape.PointingHandCursor)
        lay.addWidget(self.icon)
        lay.addWidget(self.text)
        lay.addSpacing(4)
        lay.addWidget(self.action)
        self.setFixedHeight(46)
        self._timer = QTimer(self, singleShot=True, interval=5000, timeout=self.hide)
        self._slot = None
        self.action.clicked.connect(lambda: self._slot and self._slot())
        self.hide()

    def show_message(self, text: str, action: str = "", slot=None, kind: str = "success") -> None:
        name, color, bg = self.KINDS.get(kind, self.KINDS["info"])
        self.setStyleSheet(f"""
            QFrame#toast {{ background: {bg}; border: 2px solid {SURFACE}; border-radius: 16px; }}
            QLabel {{ color: {INK}; background: transparent; border: none; }}
            QPushButton {{ color: {ACCENT}; background: {SURFACE}; border: none; border-radius: 12px; padding: 0 10px;
                           min-height: 26px; max-height: 26px; }}
            QPushButton:hover {{ color: {ACCENT_HOVER}; }}
        """)
        self.icon.setPixmap(icons.pixmap(name, 18, color, stroke=2.2))
        self.text.setText(text)
        self.action.setText(action)
        self.action.setVisible(bool(action))
        self._slot = slot
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._timer.start()

    def enterEvent(self, e):
        self._timer.stop()  # 마우스를 올려 두면 사라지지 않게
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._timer.start()
        super().leaveEvent(e)

    def reposition(self) -> None:
        parent = self.parentWidget()
        self.move(parent.width() - self.width() - 20, parent.height() - self.height() - 20)


class PdfEditor(QWidget):
    """PDF 한 개를 열어 보고, 쪽 순서 바꾸기·삭제·회전 뒤 새 파일로 저장한다."""

    SIDEBAR_W = 200

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.setObjectName("root")
        self.setWindowIcon(make_icon())
        self.setStyleSheet(_STYLE)
        self.setFont(ui_font(13))
        self.resize(1200, 800)
        self.setMinimumSize(1120, 560)  # 툴바 버튼이 모두 들어가는 폭(더 좁으면 버튼끼리 겹친다)
        self.setAcceptDrops(True)

        self.src: Path | None = None
        self.doc: pymupdf.Document | None = None
        self.pages: list[PageRef] = []
        self.thumbs: dict[int, QPixmap] = {}
        self._undo: list[list[PageRef]] = []
        self._saved_pages: list[PageRef] = []
        self._loader: ThumbLoader | None = None
        self._loaded = 0
        self._current = 1
        self._saved_path: Path | None = None
        self.grid_mode = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_toolbar())

        self.list = QListWidget()
        self.list.setUniformItemSizes(True)
        self.list.setSpacing(4)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.delegate = PageDelegate(self)
        self.list.setItemDelegate(self.delegate)
        self.list.model().rowsMoved.connect(lambda *_: QTimer.singleShot(0, self._after_drag))
        self.list.itemSelectionChanged.connect(self._on_selection)
        self.list.setAccessibleName(tr("쪽 목록"))

        self.preview = PreviewArea()
        self.preview.page_changed.connect(self._on_page_changed)

        self.body = QWidget()
        body = QHBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self._side_rule = QFrame(objectName="vrule")
        self._side_rule.setFixedWidth(1)
        body.addWidget(self.list)
        body.addWidget(self._side_rule)
        body.addWidget(self.preview, 1)

        self.empty = self._build_empty()
        root.addWidget(self.empty, 1)
        root.addWidget(self.body, 1)
        self.toast = Toast(self)
        self._shortcuts()
        self._apply_view()
        self._refresh()

    # ---------------------------------------------------------------- 화면 구성
    def _tool(self, icon_name: str, slot, tip: str, checkable: bool = False) -> QToolButton:
        b = QToolButton()
        b.setIcon(icons.icon(icon_name, INK, DISABLED))
        b.setIconSize(QSize(18, 18))
        b.setFixedSize(36, 34)
        b.setToolTip(tip)
        b.setAccessibleName(tip.split(" (")[0])
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        b.setCheckable(checkable)
        b.clicked.connect(slot)
        return b

    def _group(self, *widgets) -> QFrame:
        """아이콘 버튼 묶음: 옅은 라일락 바탕의 통통한 둥근 칸 안에 나란히."""
        box = QFrame(objectName="group")
        box.setFixedHeight(40)  # 툴바 높이만큼 늘어나지 않게
        lay = QHBoxLayout(box)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(1)
        for w in widgets:
            lay.addWidget(w)
        return box

    def _set_title(self, text: str) -> None:
        """툴바 제목: 칸보다 길면 가운데를 '…'로 줄이고, 전체 이름은 툴팁으로."""
        self._title_full = text
        fm = self._title.fontMetrics()
        room = max(40, min(TITLE_MAX_W, self._title.width() or TITLE_MAX_W))
        self._title.setText(fm.elidedText(text, Qt.TextElideMode.ElideMiddle, room))
        self._title.setToolTip(text if fm.horizontalAdvance(text) > room else "")

    def _build_toolbar(self) -> QFrame:
        bar = QFrame(objectName="bar")
        bar.setFixedHeight(62)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(14, 0, 14, 0)
        lay.setSpacing(8)
        lay.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.t_side = self._tool("sidebar", lambda: self.set_grid(False), tr("사이드바 보기: 썸네일 + 큰 화면"), True)
        self.t_grid = self._tool("grid", lambda: self.set_grid(True), tr("격자 보기: 쪽을 한눈에 정리"), True)
        lay.addWidget(self._group(self.t_side, self.t_grid))
        self.t_open = self._tool("folder-open", self.open_dialog, tr("다른 PDF 열기 (Ctrl+O)"))
        lay.addWidget(self._group(self.t_open))
        lay.addSpacing(4)

        face = QLabel()
        face.setPixmap(mascot.pixmap(30, "calm"))
        lay.addWidget(face)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self._title = QLabel(tr("PDF 보기·편집"))
        self._title.setFont(ui_font(15, QFont.Weight.DemiBold))
        self._title.setMaximumWidth(TITLE_MAX_W)  # 긴 파일 이름이 가운데 쪽 이동 칸을 밀어내지 않게(_set_title이 줄인다)
        self._title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._title.setMinimumWidth(TITLE_MIN_W)
        self._title_full = self._title.text()
        self._subtitle = QLabel(objectName="muted")
        self._subtitle.setFont(ui_font(11))
        titles.addStretch()
        titles.addWidget(self._title)
        titles.addWidget(self._subtitle)
        titles.addStretch()
        lay.addLayout(titles)
        lay.addStretch(1)

        # 가운데: 쪽 이동
        self.t_prev = self._tool("chevron-left", lambda: self._go(self._current - 1), tr("이전 쪽 (PageUp)"))
        self._page_label = QLabel("–", objectName="pageno")
        self._page_label.setFont(ui_font(14, QFont.Weight.DemiBold))
        self._page_label.setMinimumWidth(64)
        self._page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.t_next = self._tool("chevron-right", lambda: self._go(self._current + 1), tr("다음 쪽 (PageDown)"))
        self._nav = self._group(self.t_prev, self._page_label, self.t_next)
        lay.addWidget(self._nav)
        lay.addStretch(1)

        # 오른쪽: 편집 → 되돌리기 → 확대 → 저장
        self.t_rot_l = self._tool("rotate-ccw", lambda: self.rotate(-90), tr("왼쪽으로 회전 (Ctrl+Shift+R)"))
        self.t_rot_r = self._tool("rotate-cw", lambda: self.rotate(90), tr("오른쪽으로 회전 (Ctrl+R)"))
        self.t_back = self._tool("arrow-left", lambda: self.move(-1), tr("한 칸 앞으로 (Ctrl+←)"))
        self.t_fwd = self._tool("arrow-right", lambda: self.move(1), tr("한 칸 뒤로 (Ctrl+→)"))
        self.t_del = self._tool("trash", self.delete, tr("선택한 쪽 삭제 (Delete) — 되돌릴 수 있어요"))
        lay.addWidget(self._group(self.t_rot_l, self.t_rot_r, self.t_back, self.t_fwd, self.t_del))
        self.t_undo = self._tool("undo", self.undo, tr("되돌리기 (Ctrl+Z)"))
        lay.addWidget(self._group(self.t_undo))
        self.t_zoom_out = self._tool("zoom-out", lambda: self.preview.set_zoom(self.preview.zoom / 1.2),
                                     tr("축소 (Ctrl+휠)"))
        self._zoom_btn = QPushButton(tr("폭 맞춤"), objectName="zoomlabel")
        self._zoom_btn.setToolTip(tr("폭에 맞추기"))
        self._zoom_btn.setFixedHeight(34)
        self._zoom_btn.setFont(ui_font(13))  # 스타일시트를 쓰면 창 글꼴이 안 내려와 폭 계산이 어긋난다
        self._zoom_btn.setMinimumWidth(self._zoom_btn.fontMetrics().horizontalAdvance(tr("폭 맞춤")) + 22)
        self._zoom_btn.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._zoom_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_btn.clicked.connect(lambda: self.preview.set_zoom(1.0))
        self.t_zoom_in = self._tool("zoom-in", lambda: self.preview.set_zoom(self.preview.zoom * 1.2),
                                    tr("확대 (Ctrl+휠)"))
        self._zoom = self._group(self.t_zoom_out, self._zoom_btn, self.t_zoom_in)
        lay.addWidget(self._zoom)
        lay.addSpacing(6)
        self.b_save = QPushButton(tr("새 파일로 저장"), objectName="primary")
        self.b_save.setToolTip(tr("원본은 그대로 두고 새 파일로 저장 (Ctrl+S)"))
        self.b_save.setFont(ui_font(13, QFont.Weight.DemiBold))
        self.b_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_save.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.b_save.clicked.connect(self.save)
        lay.addWidget(self.b_save)
        return bar

    def _build_empty(self) -> QWidget:
        w = QWidget(objectName="empty")
        w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        lay = QVBoxLayout(w)
        lay.addStretch()
        art = QLabel()
        art.setPixmap(mascot.pixmap(110, "happy"))
        art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t = QLabel(tr("PDF를 여기로 끌어다 놓아 주세요"))
        t.setFont(ui_font(22, QFont.Weight.DemiBold))
        s = QLabel(tr("모든 쪽을 보고, 순서를 바꾸거나 필요 없는 쪽을 지운 뒤 새 파일로 저장해요."), objectName="muted")
        s.setFont(ui_font(14))
        b = QPushButton(tr("PDF 열기"), objectName="primary")
        b.setFont(ui_font(14, QFont.Weight.DemiBold))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(self.open_dialog)
        lay.addWidget(art)
        lay.addSpacing(12)
        for x in (t, s):
            x.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(x)
        lay.addSpacing(18)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        lay.addStretch()
        return w

    def _shortcuts(self) -> None:
        for keys, slot in (("Delete", self.delete), ("Backspace", self.delete), ("Ctrl+Z", self.undo),
                           ("Ctrl+S", self.save), ("Ctrl+O", self.open_dialog), ("Ctrl+R", lambda: self.rotate(90)),
                           ("Ctrl+Shift+R", lambda: self.rotate(-90)), ("Ctrl+Left", lambda: self.move(-1)),
                           ("Ctrl+Right", lambda: self.move(1)), ("PgUp", lambda: self._go(self._current - 1)),
                           ("PgDown", lambda: self._go(self._current + 1))):
            QShortcut(QKeySequence(keys), self, activated=slot)

    # ---------------------------------------------------------------- 보기 방식
    def set_grid(self, on: bool) -> None:
        self.grid_mode = on
        self._apply_view()

    def _apply_view(self) -> None:
        """사이드바(한 줄 썸네일 + 큰 화면) ↔ 격자(썸네일만 넓게)."""
        self.t_side.setChecked(not self.grid_mode)
        self.t_grid.setChecked(self.grid_mode)
        if self.grid_mode:
            self.list.setFlow(QListView.Flow.LeftToRight)
            self.list.setWrapping(True)
            self.list.setResizeMode(QListView.ResizeMode.Adjust)
            self.list.setMinimumWidth(0)
            self.list.setMaximumWidth(16777215)
        else:
            self.list.setFlow(QListView.Flow.TopToBottom)
            self.list.setWrapping(False)
            self.list.setFixedWidth(self.SIDEBAR_W)
        self.preview.setVisible(not self.grid_mode)
        self._side_rule.setVisible(not self.grid_mode)
        self._nav.setVisible(not self.grid_mode)
        self._zoom.setVisible(not self.grid_mode)
        self.list.doItemsLayout()
        rows = self._selected_rows()
        if rows:
            self.list.scrollToItem(self.list.item(rows[0]))

    # ---------------------------------------------------------------- 열기
    def open_dialog(self) -> None:
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, tr("PDF 열기"), str(self.src.parent if self.src else ""),
                                              "PDF (*.pdf)")
        if path:
            self.load(Path(path))

    def load(self, path: Path) -> bool:
        try:
            doc = open_pdf(path)
        except ConversionError as e:
            QMessageBox.warning(self, APP_NAME, str(e))
            return False
        self._stop_loader()
        if self.doc:
            self.doc.close()
        self.src, self.doc = path, doc
        self.pages = [PageRef(i) for i in range(doc.page_count)]
        self._saved_pages = list(self.pages)
        self._undo.clear()
        self.thumbs.clear()
        self.delegate.clear_cache()
        self._loaded = 0
        self.toast.hide()
        self._rebuild()
        self._loader = ThumbLoader(path, self.devicePixelRatioF())
        self._loader.rendered.connect(self._on_thumb)
        self._loader.start()
        self._refresh()
        self.list.setFocus()
        return True

    def _stop_loader(self) -> None:
        if self._loader and self._loader.isRunning():
            self._loader.requestInterruption()
            self._loader.wait(2000)
        self._loader = None

    def _on_thumb(self, index: int, img: QImage) -> None:
        pm = QPixmap.fromImage(img)
        pm.setDevicePixelRatio(self.devicePixelRatioF())
        self.thumbs[index] = pm
        self._loaded += 1
        self.list.viewport().update()
        self._refresh_subtitle()

    # ---------------------------------------------------------------- 편집
    def _selected_rows(self) -> list[int]:
        return sorted(self.list.row(i) for i in self.list.selectedItems())

    def _rebuild(self, select: list[int] | None = None) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for ref in self.pages:
            item = QListWidgetItem()
            item.setData(ROLE_INDEX, ref.index)
            item.setData(ROLE_ROT, ref.rotation)
            item.setSizeHint(CELL)
            self.list.addItem(item)
        for r in select or []:
            if 0 <= r < self.list.count():
                self.list.item(r).setSelected(True)
        self.list.blockSignals(False)
        self.preview.set_pages(self.doc, self.pages)
        self._refresh()

    def _commit(self, new_pages: list[PageRef], select: list[int]) -> None:
        if new_pages == self.pages:
            return
        self._undo.append(list(self.pages))
        self.pages = new_pages
        self._rebuild(select)
        if select:
            self.list.scrollToItem(self.list.item(select[0]))

    def _after_drag(self) -> None:
        """드래그로 순서가 바뀐 뒤: 목록에서 새 순서를 읽어 기록(되돌리기 가능)."""
        new = [PageRef(self.list.item(r).data(ROLE_INDEX), self.list.item(r).data(ROLE_ROT) or 0)
               for r in range(self.list.count())]
        if new != self.pages:
            self._undo.append(list(self.pages))
            self.pages = new
            self.preview.set_pages(self.doc, self.pages)
            self.list.viewport().update()
            self._refresh()

    def delete(self) -> None:
        rows = self._selected_rows()
        if not rows or not self.doc:
            return
        keep = [p for i, p in enumerate(self.pages) if i not in set(rows)]
        if not keep:
            self.toast.show_message(tr("모든 쪽을 지울 수는 없어요"), kind="error")
            return
        self._commit(keep, [min(rows[0], len(keep) - 1)])
        self.toast.show_message(tr("{n}쪽을 지웠어요").format(n=len(rows)), tr("되돌리기"), self.undo, kind="info")

    def rotate(self, delta: int) -> None:
        rows = set(self._selected_rows())
        if not rows:
            return
        new = [PageRef(p.index, (p.rotation + delta) % 360) if i in rows else p for i, p in enumerate(self.pages)]
        self._commit(new, sorted(rows))

    def move(self, step: int) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        pages = list(self.pages)
        sel = set(rows)
        for r in (rows if step < 0 else list(reversed(rows))):
            t = r + step
            if 0 <= t < len(pages) and t not in sel:  # 이웃이 선택되지 않았을 때만 자리를 바꾼다
                pages[r], pages[t] = pages[t], pages[r]
                sel.discard(r)
                sel.add(t)
        self._commit(pages, sorted(sel))

    def undo(self) -> None:
        if not self._undo:
            return
        self.pages = self._undo.pop()
        self._rebuild()
        self.toast.show_message(tr("되돌렸어요"), kind="info")

    # ---------------------------------------------------------------- 저장
    @property
    def dirty(self) -> bool:
        return bool(self.doc) and self.pages != self._saved_pages

    def save(self) -> bool:
        if not self.src or not self.dirty:
            return False
        try:
            out = save_edited(self.src, self.pages)
        except (ConversionError, OSError) as e:
            self.toast.show_message(tr("저장하지 못했어요: {error}").format(error=e), kind="error")
            return False
        self._saved_pages = list(self.pages)
        self._saved_path = out
        self.toast.show_message(tr("저장했어요 · {name}").format(name=out.name), tr("폴더에서 보기"), self._reveal_saved)
        self._refresh()
        return True

    def _confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setText(tr("바꾼 내용을 새 파일로 저장할까요?"))
        box.setInformativeText(tr("저장하지 않으면 지금까지 바꾼 순서·삭제·회전이 사라져요. 원본 파일은 어느 쪽이든 그대로예요."))
        save = box.addButton(tr("저장"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("저장 안 함"), QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(tr("취소"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(save)
        box.exec()
        if box.clickedButton() is cancel:
            return False
        if box.clickedButton() is save:
            return self.save()
        return True

    def closeEvent(self, e):
        if not self._confirm_discard():
            e.ignore()
            return
        self._stop_loader()
        if self.doc:
            self.doc.close()
            self.doc = None
        self.src, self.pages, self._saved_pages = None, [], []
        self._undo.clear()
        self.thumbs.clear()
        self.list.clear()
        self.preview.set_pages(None, [])
        self.toast.hide()
        self._refresh()
        super().closeEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast.isVisible():
            self.toast.reposition()
        QTimer.singleShot(0, lambda: self._set_title(self._title_full))  # 칸 폭이 정해진 뒤 파일 이름을 다시 줄인다

    # ---------------------------------------------------------------- 상태 표시
    def _on_selection(self) -> None:
        rows = self._selected_rows()
        if rows and not self.grid_mode:
            self.preview.scroll_to(rows[0])
        self._refresh()

    def _on_page_changed(self, current: int, total: int) -> None:
        self._current = current
        self._page_label.setText(f"{current} / {total}")
        self.t_prev.setEnabled(current > 1)
        self.t_next.setEnabled(current < total)
        z = self.preview.zoom
        self._zoom_btn.setText(tr("폭 맞춤") if abs(z - 1) < 0.01 else f"{round(z * 100)}%")

    def _go(self, page: int) -> None:
        if self.doc and 1 <= page <= len(self.pages):
            self.preview.scroll_to(page - 1)

    def _refresh(self) -> None:
        has = self.doc is not None
        self.empty.setVisible(not has)
        self.body.setVisible(has)
        sel = bool(self._selected_rows())
        for b in (self.t_rot_l, self.t_rot_r, self.t_back, self.t_fwd, self.t_del):
            b.setEnabled(has and sel)
        for b in (self.t_zoom_out, self.t_zoom_in, self._zoom_btn, self.t_side, self.t_grid):
            b.setEnabled(has)
        if not has:
            self.t_prev.setEnabled(False)
            self.t_next.setEnabled(False)
        self.t_undo.setEnabled(bool(self._undo))
        self.b_save.setEnabled(self.dirty)
        if has:
            self._set_title(self.src.name)
            name = tr("{name} (편집됨)").format(name=self.src.name) if self.dirty else self.src.name
            self.setWindowTitle(f"{name} — {APP_NAME}")
        else:
            self._set_title(tr("PDF 보기·편집"))
            self._page_label.setText("–")
            self.setWindowTitle(f"{tr('PDF 보기·편집')} — {APP_NAME}")
            self.empty.setFocus()  # 빈 화면에서 툴바 버튼에 포커스 테두리가 생기지 않게
        self._refresh_subtitle()

    def _refresh_subtitle(self) -> None:
        if not self.doc:
            self._subtitle.setText("")
            return
        parts = [tr("{n}쪽").format(n=len(self.pages))]
        if self._loaded < self.doc.page_count:
            parts.append(tr("불러오는 중 {done}/{total}").format(done=self._loaded, total=self.doc.page_count))
        n = len(self._selected_rows())
        if n:
            parts.append(tr("{n}쪽 선택").format(n=n))
        if self.dirty:
            parts.append(tr("편집됨"))
        self._subtitle.setText(" · ".join(parts))

    def _reveal_saved(self) -> None:
        if self._saved_path and self._saved_path.exists():
            subprocess.Popen(["explorer", "/select,", str(self._saved_path)])

    # ---------------------------------------------------------------- 창에 PDF 끌어 놓기
    def dragEnterEvent(self, e):
        if e.source() is None and e.mimeData().hasUrls() and any(
                u.toLocalFile().lower().endswith(".pdf") for u in e.mimeData().urls()):
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()

    def dropEvent(self, e):
        pdfs = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.toLocalFile().lower().endswith(".pdf")]
        if pdfs and self._confirm_discard():
            e.setDropAction(Qt.DropAction.CopyAction)
            e.accept()
            QTimer.singleShot(0, lambda: self.load(pdfs[0]))

    def open_file(self, path: Path | None = None) -> None:
        """밖에서 부를 때: 창을 앞으로 가져오고, 파일이 있으면 연다."""
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if path and (not self.dirty or self._confirm_discard()):
            self.load(path)
