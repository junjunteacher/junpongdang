"""드래그 중 커서를 중심으로 펼쳐지는 원형 변환 메뉴.

원판 둘레에 열 칸(알약 모양, 영어 이름만)을 고르게 놓는다: 형식 변환 여덟 칸 + Zip + Size(준퐁당은 원작의 아홉 칸에 Zip을 더했다).
칸 이름과 안내는 화면 언어와 상관없이 영어다(PDF·Word·Size처럼 짧고 누구나 아는 말이라 한국어판도 같다).
놓은 뒤 뜨는 2차 선택 탭만 한국어판에서 한글로 쓴다(TAB_KO).
칸 위에 올리면 그 칸이 점등되고(블랙 테마: 흰색, 화이트 테마: 검정) 노란 테두리와 가운데에서 그 칸까지 노란 선이 생긴다.
가운데는 두 테마 모두 검정 원 + 퐁이이고, 여기에 놓으면 아무것도 하지 않는다(취소).
고를 것이 여럿인 칸(Image·HWP·Text·Edit·Compress)은 칸 아래 노란 점 세 개가 있고,
놓으면 그 칸에 붙은 2차 선택 탭(ChoiceTab)이 뜬다. 맞지 않는 칸은 글자를 흐리게 한다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QCursor, QFont, QFontMetrics, QFontMetricsF, QGuiApplication, QPainter, QPen,
                           QRadialGradient, QRegion)
from PySide6.QtWidgets import QAbstractButton, QFileDialog, QLabel, QVBoxLayout, QWidget

from ..converter.formats import ACCEPTS, can_apply, is_image, is_pdf, is_supported, kind
from ..i18n import is_korean
from ..menu_layout import DEFAULT_LAYOUT, normalize
from . import mascot
from .theme import HIGHLIGHT, HUB, HUB_SUB, HUB_TEXT, MENU, ui_font


@dataclass(frozen=True)
class Group:
    key: str
    name: str                              # 칸 이름(영어)
    hint: str                              # 툴팁·화면 읽기용 설명
    choices: tuple[tuple[str, str], ...]   # (action, 탭에 보일 이름)
    dots: bool = True                      # 놓은 뒤 더 고를 게 있다는 노란 점 세 개(선택지가 둘 이상일 때)


FORMAT_GROUPS = [
    Group("pdf", "PDF", "Convert to PDF · Merge PDFs into one", (("to_pdf", "PDF"), ("merge_pdf", "Merge")), dots=False),
    Group("image", "Image", "JPG · PNG · WEBP · BMP", (
        ("to_jpg", "JPG"), ("to_png", "PNG"), ("to_webp", "WEBP"), ("to_bmp", "BMP"),
        ("to_long_png", "Long PNG"), ("to_long_jpg", "Long JPG"))),
    Group("hangul", "HWP", "HWP · HWPX · Merge", (("to_hwp", "HWP"), ("to_hwpx", "HWPX"), ("merge_hwp", "Merge"))),
    Group("word", "Word", "Convert to DOCX", (("to_docx", "DOCX"),)),
    Group("excel", "Excel", "Tables to XLSX", (("to_xlsx", "XLSX"),)),
    Group("ppt", "PPT", "Pages to slides", (("to_pptx", "PPTX"),)),
    Group("text", "Text", "TXT · HTML", (("to_txt", "TXT"), ("to_html", "HTML"))),
    Group("zip", "Zip", "Pack into ZIP · Unpack ZIP", (("zip_pack", "Pack"), ("zip_unpack", "Unpack"))),
    Group("edit", "Edit", "PDF editor · HWP editor · Video cut & join",
          (("edit_pdf", "PDF"), ("edit_hwp", "HWP"), ("edit_video", "Video"))),
]
COMPRESS_GROUP = Group("compress", "Size", "Make files smaller", (
    ("compress_max", "Smallest"), ("compress_balanced", "Balanced"), ("compress_high", "High quality")))
GROUPS = {g.key: g for g in FORMAT_GROUPS + [COMPRESS_GROUP]}
# 2차 탭의 오른쪽 작은 설명
NOTES = {
    "to_jpg": "photo", "to_png": "lossless", "to_webp": "small size", "to_bmp": "uncompressed",
    "to_long_png": "one tall image", "to_long_jpg": "one tall image", "to_hwp": "Hangul document",
    "to_hwpx": "open format", "to_txt": "plain text", "to_html": "web page", "edit_pdf": "view & edit pages",
    "edit_video": "cut & join", "compress_max": "smallest file", "compress_balanced": "recommended",
    "compress_high": "barely smaller", "merge_pdf": "into one file", "to_pdf": "each file",
    "zip_pack": "one ZIP file", "zip_unpack": "into a folder",
    "merge_hwp": "into one file", "edit_hwp": "merge · split · replace",
}
TAB_CONVERT = "Convert to"
TAB_SIZE = "File size"
TAB_ZIP = "ZIP"
PICK_AFTER = "Drop, then pick"   # 크기 칸 위(가운데 원 안내)
PICK_BELOW = "Pick one below"    # 2차 탭이 떠 있는 동안
# 한국어판의 2차 선택 탭(제목·이름·설명). 형식 이름(JPG·PDF 등)은 그대로 둔다
TAB_KO = {
    TAB_CONVERT: "변환할 형식", TAB_SIZE: "용량 줄이기", TAB_ZIP: "ZIP 묶기·풀기", "Long PNG": "긴 PNG", "Long JPG": "긴 JPG", "Video": "영상",
    "Smallest": "가장 작게", "Balanced": "균형", "High quality": "고화질",
    "photo": "사진", "lossless": "화질 그대로", "small size": "작은 용량", "uncompressed": "압축 안 함",
    "one tall image": "한 장으로 길게", "Hangul document": "한글 문서", "open format": "개방형 한글 문서",
    "plain text": "글자만", "web page": "웹 문서", "view & edit pages": "보기·편집", "cut & join": "자르기·붙이기",
    "smallest file": "가장 작은 파일", "recommended": "추천", "barely smaller": "화질 거의 그대로",
    "Merge": "합치기", "into one file": "한 파일로", "each file": "파일마다 따로", "Pack": "묶기", "Unpack": "풀기",
    "one ZIP file": "ZIP 한 개로", "into a folder": "폴더로", "merge · split · replace": "합치기·나누기·바꾸기",
}


def tab_text(text: str) -> str:
    return TAB_KO.get(text, text) if is_korean() else text
ICON_W = 14             # 크기 칸의 조절 아이콘 폭(글자 앞)
ICON_GAP = 5

# 원형 배치 (화면 좌표: 0°=오른쪽, 90°=아래). 칸은 아홉 자리 가운데 사용자가 고른 자리에 놓인다.
DISC_R = 142            # 원판 반지름(열 칸이 들어가게 원작보다 조금 크다)
RING_RADIUS = 100       # 칸 중심이 놓이는 고리 반지름
HUB_R = 50              # 가운데 원 반지름
HUB_D = HUB_R * 2
PILL_H = 32
PILL_PAD = 11           # 알약 글자 양옆 여백
RING_MARGIN = 5         # 점등 테두리가 들어갈 칸 바깥 여백
TRACK_W = 40            # 칸 뒤 고리 두께
SIZE = 2 * (DISC_R + 22)  # 창 한 변(그림자 여유 포함)
# 열 자리(아래 왼쪽부터 시계 방향, menu_layout.DEFAULT_LAYOUT과 같은 순서). 360을 넘는 값은 오른쪽 아래 자리.
# 맨 위(270°)는 고정 메뉴의 닫기 단추 자리라 비워 두고 양옆(252·288)에 둔다
SEAT_ANGLES = (108, 144, 180, 216, 252, 288, 324, 360, 396, 432)
# 아래 두 자리는 조금 바깥에 놓아 서로 닿지 않게 한다(이름이 긴 칸이 와도)
SEAT_RADIUS = {0: 108, 9: 108}
SLOT_GAP = 2            # 칸과 칸(닫기 단추) 사이 최소 틈
NUDGE_DEG = 0.5         # 겹치면 한 번에 벌리는 각도
MAX_NUDGES = 600


def pill_width(group: Group) -> int:
    extra = ICON_W + ICON_GAP if group.key == "compress" else 0
    return round(QFontMetricsF(_pill_font()).horizontalAdvance(group.name) + PILL_PAD * 2 + extra)


def close_rect() -> QRectF:
    c = SIZE / 2
    return QRectF(c - 12, c - DISC_R + 5, 24, 24)


def _pill_at(angle: float, radius: float, width: int) -> QRectF:
    c = SIZE / 2
    a = math.radians(angle)
    x, y = c + radius * math.cos(a), c + radius * math.sin(a)
    return QRectF(x - width / 2, y - PILL_H / 2, width, PILL_H)


def _touch(a: QRectF, b: QRectF) -> bool:
    g = SLOT_GAP / 2
    return a.adjusted(-g, -g, g, g).intersects(b.adjusted(-g, -g, g, g))


def seat_positions(layout: list[str]) -> dict[int, tuple[float, float]]:
    """칸이 있는 자리마다 (각도, 반지름). 기본 자리에서 칸끼리·닫기 단추와 겹치면 겹치지 않을 때까지 각도를 조금씩 벌린다.
    반지름은 그대로라 칸은 늘 원 안 고리 위에 있다(어떤 순서로 바꿔도 메뉴 밖으로 나가지 않는다)."""
    seats = [i for i, key in enumerate(layout) if key]
    angle = {i: float(SEAT_ANGLES[i]) for i in seats}
    radius = {i: float(SEAT_RADIUS.get(i, RING_RADIUS)) for i in seats}
    width = {i: pill_width(GROUPS[layout[i]]) for i in seats}
    rect = lambda i: _pill_at(angle[i], radius[i], width[i])  # noqa: E731
    pairs = list(zip(seats, seats[1:] + seats[:1])) if len(seats) > 1 else []
    for _ in range(MAX_NUDGES):
        moved = False
        for a, b in pairs:   # 시계 방향 이웃: 앞 칸은 반시계로, 뒤 칸은 시계로
            if _touch(rect(a), rect(b)):
                angle[a] -= NUDGE_DEG
                angle[b] += NUDGE_DEG
                moved = True
        for i in seats:      # 맨 위 닫기 단추(고정 메뉴)에서 멀어지게
            if _touch(rect(i), close_rect()):
                angle[i] += -NUDGE_DEG if angle[i] % 360 < 270 else NUDGE_DEG
                moved = True
        if not moved:
            break
    return {i: (angle[i] % 360, radius[i]) for i in seats}


IDLE_TITLE = "Drop here!"
IDLE_HINT = "Drag onto a slot"
PINNED_HINT = "Drop a file\nor click a slot"
CANCEL_TITLE = "Cancel"
CANCEL_HINT = "Release to do nothing"
CANT_TITLE = "Can't drop"


def _local_paths(event) -> list[Path]:
    md = event.mimeData()
    if not md.hasUrls():
        return []
    return [Path(u.toLocalFile()) for u in md.urls() if u.isLocalFile()]


def _accept_as_copy(event) -> None:
    # 원본을 지키기 위해 항상 '복사'로 받는다. '이동'으로 받으면 탐색기가 원본을 지울 수 있다.
    event.setDropAction(Qt.DropAction.CopyAction)
    event.accept()


def _short(name: str, limit: int = 16) -> str:
    """긴 파일 이름은 가운데를 줄인다(확장자는 남김): '한국사2_1…대상자.hwpx'."""
    if len(name) <= limit:
        return name
    stem, dot, ext = name.rpartition(".")
    if not dot or len(ext) > 5:
        stem, ext = name, ""
    keep = max(4, limit - len(ext) - 2)
    head, tail = keep - keep // 3, keep // 3
    return f"{stem[:head]}…{stem[-tail:] if tail else ''}{'.' + ext if ext else ''}"


def _names(paths: list[Path], limit: int = 16) -> str:
    first = _short(paths[0].name, limit)
    return first if len(paths) == 1 else f"{first} +{len(paths) - 1}"


def available_actions(group: Group, paths: list[Path]) -> list[tuple[str, str]]:
    """이 칸의 선택지 중 놓인 파일에 쓸 수 있는 것. 폴더가 있으면 모두 허용(안의 파일은 엔진이 거른다)."""
    if any(p.is_dir() for p in paths):
        return list(group.choices)
    found = [(a, label) for a, label in group.choices if any(can_apply(a, p) for p in paths)]
    if len(paths) < 2:  # 합치기는 둘 이상일 때만
        found = [(a, label) for a, label in found if a not in ("merge_pdf", "merge_hwp")]
    return found


def unavailable_reason(group: Group, paths: list[Path]) -> str | None:
    if available_actions(group, paths):
        return None
    if group.key == "zip":
        return "Nothing\nto pack"
    if group.key == "pdf" and len(paths) == 1 and is_pdf(paths[0]):
        return "Already PDF\nDrop 2+ to merge"
    if not any(is_supported(p) for p in paths):
        return "Unsupported\nfile type"
    if group.key == "compress":
        return "Only images,\nPDF and HWP"
    action = group.choices[0][0]
    if all(not can_apply(action, p) and kind(p) in ACCEPTS[action] for p in paths if is_supported(p)):
        return f"Already\n{group.name}"
    return f"Can't make\n{group.name}"


def describe_short(group: Group, paths: list[Path], merge_pdf: bool) -> str:
    """가운데 원에 들어갈 짧은 안내: 파일 이름(줄임) + 결과 한 줄."""
    names = _names(paths, 11)
    if group.key == "compress":
        return f"{names}\n{PICK_AFTER}"
    if len(available_actions(group, paths)) > 1:
        return f"{names}\nDrop, then pick"
    if group.key == "pdf" and merge_pdf and len(paths) > 1 and all(is_image(p) for p in paths):
        return f"{len(paths)} images\ninto one PDF"
    if group.key == "pdf" and len(paths) > 1 and all(is_pdf(p) for p in paths):
        return f"{len(paths)} PDFs\ninto one PDF"
    if group.key == "zip":
        return f"{names}\nOne ZIP file"
    if group.key == "edit":
        return f"{names}\nOpens the editor"
    if group.key == "excel":
        return f"{names}\nTables to Excel"
    if group.key == "ppt":
        return f"{names}\nPages to slides"
    return f"{names}\nNew {group.name} file"


def hover_title(group: Group, paths: list[Path]) -> str:
    if group.key in ("compress", "edit", "zip") or len(available_actions(group, paths)) > 1:
        return group.name
    if group.key == "pdf" and len(paths) > 1 and all(is_pdf(p) for p in paths):
        return "Merge PDF"
    return f"To {group.name}"


def _paint_adjust_icon(p: QPainter, c: QPointF, color: QColor) -> None:
    """조절 아이콘(가로 막대 두 줄 + 손잡이): 크기를 고른다는 뜻. 폭 ICON_W."""
    half = ICON_W / 2
    p.save()
    p.setPen(QPen(color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for dy, knob in ((-3.5, 3), (3.5, -3)):
        y = c.y() + dy
        p.drawLine(QPointF(c.x() - half, y), QPointF(c.x() + half, y))
        p.setBrush(color)
        p.drawEllipse(QPointF(c.x() + knob, y), 2.2, 2.2)
    p.restore()


def _pill_font() -> QFont:
    return ui_font(13, QFont.Weight.Bold)


def paint_pill(p: QPainter, r: QRectF, group: Group, state: str = "idle", focus: bool = False) -> None:
    """칸(알약) 하나. 변환 메뉴와 설정 창의 메뉴 편집기가 같은 그림을 쓴다.
    state: idle / hover(점등) / off(맞지 않음) / dim(흐리게)."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    lit = state == "hover"
    if state == "dim":
        p.setOpacity(0.28)
    if lit:
        p.setPen(QPen(QColor(HIGHLIGHT), 3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        outer = r.adjusted(-3.5, -3.5, 3.5, 3.5)
        p.drawRoundedRect(outer, outer.height() / 2, outer.height() / 2)
    p.setPen(Qt.PenStyle.NoPen if lit else QPen(QColor(MENU.chip_edge), 1))
    p.setBrush(QColor(MENU.on_chip if lit else MENU.chip))
    p.drawRoundedRect(r, PILL_H / 2, PILL_H / 2)
    if focus and not lit:  # 키보드로 고른 칸
        p.setPen(QPen(QColor(HIGHLIGHT), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(-2, -2, 2, 2), PILL_H / 2 + 2, PILL_H / 2 + 2)
    color = MENU.on_text if lit else (MENU.disabled_text if state == "off" else MENU.text)
    text_r = r.adjusted(0, -1, 0, -1)
    if group.key == "compress":  # 크기 칸: 글자 앞에 조절 아이콘
        text_r = r.adjusted(PILL_PAD + ICON_W + ICON_GAP, -1, -PILL_PAD, -1)
        _paint_adjust_icon(p, QPointF(r.left() + PILL_PAD + ICON_W / 2, r.center().y()), QColor(color))
    p.setPen(QColor(color))
    p.setFont(_pill_font())
    p.drawText(text_r, Qt.AlignmentFlag.AlignCenter, group.name)
    if group.dots and len(group.choices) > 1 and not lit:  # 놓은 뒤 더 고를 게 있는 칸: 노란 점 세 개
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(HIGHLIGHT))
        cx, cy = r.center().x(), r.bottom() - 4.5
        for dx in (-4.5, 0, 4.5):
            p.drawEllipse(QPointF(cx + dx, cy), 1.4, 1.4)
    p.restore()


class Bubble(QWidget):
    """칸 하나(알약). 위젯은 점등 테두리 자리만큼 조금 크다."""

    dropped = Signal(str, list)    # group key, paths
    hovered = Signal(str, list)
    left = Signal()
    activated = Signal(str)        # 클릭 또는 Enter/Space: 드래그 대신 파일 선택으로 실행

    def __init__(self, group: Group, parent: QWidget) -> None:
        super().__init__(parent)
        self.group = group
        self.state = "idle"        # idle / hover(점등) / off(맞지 않음) / dim(2차 탭이 떠 있는 동안 다른 칸)
        self.icon = group.key == "compress"  # 크기 칸: 글자 앞에 조절 아이콘
        self.angle = 90.0          # 놓인 자리의 각도(노란 선 방향)
        self.pill_w = pill_width(group)
        self.setFixedSize(self.pill_w + RING_MARGIN * 2, PILL_H + RING_MARGIN * 2)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"{group.name}: {group.hint}")
        self.setToolTip(f"{group.name} — {group.hint}")

    @property
    def multi(self) -> bool:
        return len(self.group.choices) > 1

    def pill_rect(self) -> QRectF:
        return QRectF(RING_MARGIN, RING_MARGIN, self.pill_w, PILL_H)

    def set_state(self, state: str) -> None:
        self.state = state
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        paint_pill(p, self.pill_rect(), self.group, self.state, self.hasFocus())
        p.end()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.activated.emit(self.group.key)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activated.emit(self.group.key)
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        self.update()
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self.update()
        super().focusOutEvent(e)

    def dragEnterEvent(self, e):
        paths = _local_paths(e)
        if not paths:
            e.ignore()
            return
        if unavailable_reason(self.group, paths):
            self.set_state("off")
            e.ignore()
        else:
            self.set_state("hover")
            _accept_as_copy(e)
        self.hovered.emit(self.group.key, paths)

    def dragMoveEvent(self, e):
        if self.state == "hover":
            _accept_as_copy(e)
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self.set_state("idle")
        self.left.emit()

    def dropEvent(self, e):
        paths = _local_paths(e)
        if not paths or unavailable_reason(self.group, paths):
            self.set_state("idle")
            e.ignore()
            return
        _accept_as_copy(e)
        self.dropped.emit(self.group.key, paths)


Tile = Bubble  # 이전 이름 호환


HUB_TEXT_W = HUB_D - 18   # 가운데 원 안에서 글자가 쓸 수 있는 폭


def _fit(text: str, font: QFont, width: int) -> str:
    return QFontMetrics(font).elidedText(text, Qt.TextElideMode.ElideMiddle, width)


class _CloseButton(QAbstractButton):
    """닫기(✕). 글자 대신 선으로 그린다(✕ 글자는 PC에 따라 색 있는 이모지 글꼴로 그려진다)."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Close (Esc)")
        self.setAccessibleName("Close")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(MENU.chip))
            p.drawEllipse(QRectF(self.rect()))
        p.setPen(QPen(QColor(MENU.text if self.underMouse() else MENU.close), 1.8, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(8, 8), QPointF(16, 16))
        p.drawLine(QPointF(16, 8), QPointF(8, 16))
        p.end()

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)


class _Hub(QWidget):
    """가운데 검정 원: 퐁이 + 안내 글자. 여기에 놓으면 아무것도 하지 않고 메뉴만 닫는다."""

    cancelled = Signal()
    entered = Signal()
    left = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.hover = False
        self.setAcceptDrops(True)
        self.setFixedSize(HUB_D, HUB_D)
        self.setMask(QRegion(0, 0, HUB_D, HUB_D, QRegion.RegionType.Ellipse))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 9, 8, 8)
        lay.setSpacing(0)
        self.face = QLabel()
        self.face.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.face.setStyleSheet("background: transparent;")
        self.title = QLabel(IDLE_TITLE)
        self.title.setFont(ui_font(12, QFont.Weight.Bold))
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setStyleSheet(f"color: {HUB_TEXT}; background: transparent;")
        self.detail = QLabel(IDLE_HINT)
        self.detail.setFont(ui_font(10))
        self.detail.setStyleSheet(f"color: {HUB_SUB}; background: transparent;")
        self.detail.setTextFormat(Qt.TextFormat.PlainText)
        for lbl in (self.title, self.detail):
            lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        lay.addWidget(self.face)
        lay.addWidget(self.title)
        lay.addWidget(self.detail)
        lay.addStretch()
        self.set_mood("calm")

    def set_text(self, title: str, detail: str, mood: str = "calm") -> None:
        """원 안에 들어가게 줄마다 폭을 넘으면 가운데를 '…'로 줄인다(원 밖으로 글자가 걸치지 않게)."""
        self.title.setText(_fit(title, self.title.font(), HUB_TEXT_W))
        lines = detail.split("\n")[:2]
        self.detail.setText("\n".join(_fit(line, self.detail.font(), HUB_TEXT_W - 6) for line in lines))
        self.set_mood(mood)

    def set_mood(self, mood: str) -> None:
        self.face.setPixmap(mascot.pixmap(34, mood))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(255, 255, 255, 20), 1))
        p.setBrush(QColor("#262626" if self.hover else HUB))  # 취소 영역 위: 조금 밝게
        p.drawEllipse(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))
        p.end()

    def _set_hover(self, on: bool) -> None:
        self.hover = on
        self.update()

    def dragEnterEvent(self, e):
        if _local_paths(e):
            e.setDropAction(Qt.DropAction.IgnoreAction)
            e.accept()
            self._set_hover(True)
            self.entered.emit()

    def dragMoveEvent(self, e):
        # 커서는 '놓을 수 없음'(아무 일도 안 일어남)으로 보이지만 이 위젯이 이벤트를 붙잡아 둔다
        e.setDropAction(Qt.DropAction.IgnoreAction)
        e.accept()

    def dragLeaveEvent(self, e):
        self._set_hover(False)
        self.left.emit()

    def dropEvent(self, e):
        # 아무 동작 없음(DROPEFFECT_NONE): 탐색기도 원본을 옮기거나 복사하지 않는다
        e.setDropAction(Qt.DropAction.IgnoreAction)
        e.accept()
        self._set_hover(False)
        self.cancelled.emit()


class ChoiceTab(QWidget):
    """2차 선택 탭: 놓은 칸 아래(자리가 없으면 위)에 붙어 뜨는 목록. 클릭·↑↓+Enter로 고르고 Esc·바깥 클릭이면 취소."""

    chosen = Signal(str)
    cancelled = Signal()
    W = 204
    ROW_H = 40
    HEAD_H = 32

    def __init__(self, title: str, choices: list[tuple[str, str]]) -> None:
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.title, self.choices = title, choices
        self.index = 0
        self.done = False
        self.setMouseTracking(True)
        self.setFixedSize(self.W + 16, self.HEAD_H + len(choices) * self.ROW_H + 8 + 16)
        self.setAccessibleName(title)

    def _row_rect(self, i: int) -> QRectF:
        return QRectF(16, 8 + self.HEAD_H + i * self.ROW_H, self.W - 16, self.ROW_H - 4)

    def _panel(self) -> QRectF:
        return QRectF(8, 4, self.W, self.height() - 16)

    def show_below(self, anchor: QRect) -> None:
        """anchor(화면 좌표의 칸 사각형) 아래 가운데. 화면 아래가 모자라면 위로 붙인다."""
        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = anchor.center().x() - self.width() // 2
        y = anchor.bottom() + 6
        if y + self.height() > area.bottom():
            y = anchor.top() - self.height() - 6
        self.move(max(area.left(), min(x, area.right() - self.width())), max(area.top(), y))
        self.show()
        self.activateWindow()
        self.setFocus()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        dark = MENU.key == "black"
        panel = self._panel()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawRoundedRect(panel.translated(0, 4), 16, 16)
        p.setPen(QPen(QColor(255, 255, 255, 36) if dark else QColor(0, 0, 0, 24), 1))
        p.setBrush(QColor("#141414" if dark else "#FFFFFF"))
        p.drawRoundedRect(panel, 16, 16)
        p.setPen(QColor(MENU.label))
        f = ui_font(10, QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1)
        p.setFont(f)
        p.drawText(QRectF(24, 12, self.W - 32, 20), Qt.AlignmentFlag.AlignVCenter, tab_text(self.title).upper())
        for i, (action, label) in enumerate(self.choices):
            r = self._row_rect(i)
            on = i == self.index
            if on:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FFFFFF" if dark else "#141414"))
                p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            ink = ("#141414" if dark else "#FFFFFF") if on else ("#F2F2F2" if dark else "#141414")
            sub = ("#555555" if dark else "#BDBDBD") if on else ("#9A9A9A" if dark else "#6B6B6B")
            p.setPen(QColor(ink))
            p.setFont(ui_font(13, QFont.Weight.Bold))
            p.drawText(r.adjusted(14, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, tab_text(label))
            p.setPen(QColor(sub))
            p.setFont(ui_font(11))
            p.drawText(r.adjusted(0, 0, -14, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                       tab_text(NOTES.get(action, "")))
        p.end()

    def _row_at(self, pos: QPointF) -> int:
        for i in range(len(self.choices)):
            if self._row_rect(i).contains(pos):
                return i
        return -1

    def mouseMoveEvent(self, e):
        i = self._row_at(e.position())
        if i >= 0 and i != self.index:
            self.index = i
            self.update()

    def mouseReleaseEvent(self, e):
        i = self._row_at(e.position())
        if i >= 0:
            self._choose(i)
        elif not self._panel().contains(e.position()):
            self.close()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Down, Qt.Key.Key_Tab):
            self.index = (self.index + 1) % len(self.choices)
            self.update()
        elif e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Backtab):
            self.index = (self.index - 1) % len(self.choices)
            self.update()
        elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self._choose(self.index)
        elif e.key() == Qt.Key.Key_Escape:
            self.close()

    def _choose(self, i: int) -> None:
        self.done = True
        action = self.choices[i][0]
        self.close()
        self.chosen.emit(action)

    def closeEvent(self, e):
        if not self.done:
            self.done = True
            self.cancelled.emit()
        super().closeEvent(e)


class DropOverlay(QWidget):
    dropped = Signal(str, list)   # action, paths

    def __init__(self, layout: list[str] | None = None) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)
        self.setFixedSize(SIZE, SIZE)
        self.pinned = False
        self.merge_pdf = True
        self.lit: Bubble | None = None        # 점등된 칸(노란 선을 이 칸까지 긋는다)
        self._tab: ChoiceTab | None = None    # 2차 선택 탭이 떠 있는 동안은 숨기지 않는다
        self._hide_timer = QTimer(self, singleShot=True, interval=300, timeout=self._auto_hide)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self, duration=120,
                                        easingCurve=QEasingCurve.Type.OutCubic)

        c = SIZE / 2
        self._hub = _Hub(self)
        self._hub.move(int(c - HUB_D / 2), int(c - HUB_D / 2))
        self._hub.cancelled.connect(self.close_panel)
        self._hub.entered.connect(lambda: self._hub.set_text(CANCEL_TITLE, CANCEL_HINT, "calm"))
        self._hub.left.connect(self._show_idle)
        self._status = self._hub.detail  # 이전 이름 호환

        self.close_btn = _CloseButton(self)
        self.close_btn.move(int(c - 12), int(c - DISC_R + 5))
        self.close_btn.clicked.connect(self.close_panel)

        self.bubbles: list[Bubble] = []
        self.layout: list[str] = []                # 아홉 자리에 둔 칸(menu_layout)
        self.set_layout(layout or list(DEFAULT_LAYOUT))

    def set_layout(self, layout: list[str]) -> None:
        """칸 배치를 바꾼다(설정 창에서 저장하면 바로). 칸은 자리만 바뀌고 하는 일은 칸 키로 그대로 찾는다."""
        layout = normalize(layout)
        if layout == self.layout:
            return
        self.layout = layout
        if self._tab is not None:
            self._tab.close()
            self._tab = None
        for b in self.bubbles:
            b.hide()
            b.deleteLater()
        self.bubbles = []
        self.lit = None
        for seat, (angle, radius) in seat_positions(layout).items():
            self._place(Bubble(GROUPS[layout[seat]], self), angle, radius)
        self.update()

    def _place(self, bubble: Bubble, angle_deg: float, radius: float) -> None:
        c = SIZE / 2
        a = math.radians(angle_deg)
        bubble.angle = angle_deg
        x = c + radius * math.cos(a) - bubble.width() / 2
        y = c + radius * math.sin(a) - bubble.height() / 2
        bubble.move(round(x), round(y))
        bubble.show()
        bubble.dropped.connect(self._on_group_drop)
        bubble.hovered.connect(self._on_hover)
        bubble.left.connect(self._on_leave)
        bubble.activated.connect(self._pick_files)
        self.bubbles.append(bubble)

    def _bubble(self, key: str) -> Bubble | None:
        return next((b for b in self.bubbles if b.group.key == key), None)

    # ---- 그리기: 그림자 + 원판 + 칸 고리 + 점등된 칸까지 노란 선 ----
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(SIZE / 2, SIZE / 2)
        shadow_c = c + QPointF(0, 7)
        grad = QRadialGradient(shadow_c, DISC_R + 18)
        edge = DISC_R / (DISC_R + 18)
        grad.setColorAt(0.0, QColor(0, 0, 0, MENU.shadow))
        grad.setColorAt(edge, QColor(0, 0, 0, int(MENU.shadow * 0.7)))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawEllipse(shadow_c, DISC_R + 18, DISC_R + 18)
        disk = QRadialGradient(QPointF(c.x(), c.y() - DISC_R * 0.24), DISC_R * 1.4)
        disk.setColorAt(0, QColor(MENU.disk_top))
        disk.setColorAt(1, QColor(MENU.disk_bottom))
        p.setPen(QPen(QColor(MENU.edge), 1.5))
        p.setBrush(disk)
        p.drawEllipse(c, DISC_R, DISC_R)
        p.setPen(QPen(QColor(MENU.track), TRACK_W))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, RING_RADIUS, RING_RADIUS)
        if self.lit is not None:
            self._paint_link(p, c, self.lit)
        p.end()

    def _paint_link(self, p: QPainter, c: QPointF, bubble: Bubble) -> None:
        """가운데 원 가장자리에서 점등된 칸 테두리 바로 앞까지 노란 선."""
        a = math.radians(bubble.angle)
        ca, sa = math.cos(a), math.sin(a)
        center = QPointF(bubble.geometry().center())
        half_w, half_h = bubble.pill_w / 2, PILL_H / 2
        reach = min(half_w / max(abs(ca), 0.01), half_h / max(abs(sa), 0.01)) + 7
        start = c + QPointF(ca, sa) * (HUB_R + 3)
        end = center - QPointF(ca, sa) * reach
        p.setPen(QPen(QColor(HIGHLIGHT), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(start, end)

    def _set_lit(self, bubble: Bubble | None) -> None:
        self.lit = bubble
        self.update()

    # ---- 안내 ----
    def _show_idle(self) -> None:
        if self._tab is None:
            self._hub.set_text(IDLE_TITLE, PINNED_HINT if self.pinned else IDLE_HINT)

    def _on_hover(self, key: str, paths: list) -> None:
        group = GROUPS[key]
        reason = unavailable_reason(group, paths)
        self._set_lit(None if reason else self._bubble(key))
        self._hub.set_text(CANT_TITLE if reason else hover_title(group, paths),
                           reason or describe_short(group, paths, self.merge_pdf), "sad" if reason else "wow")

    def _on_leave(self) -> None:
        if self._tab is None:
            self._set_lit(None)
            self._show_idle()

    # ---- 동작 ----
    def _pick_files(self, key: str) -> None:
        """드래그 대신 파일 선택 창으로 고르기 (드래그가 어려운 사용자를 위한 대안 조작)."""
        files, _ = QFileDialog.getOpenFileNames(
            self, "Choose files", "",
            "All files (*)" if key == "zip" else
            "Supported files (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff *.gif *.heic *.heif *.pdf *.hwp *.hwpx "
            "*.docx *.doc *.rtf *.odt *.xlsx *.xls *.xlsm *.csv *.ods *.pptx *.ppt *.odp *.mp4 *.mov *.m4v *.wmv "
            "*.avi *.mkv *.zip);;All files (*)")
        if files:
            paths = [Path(f) for f in files]
            reason = unavailable_reason(GROUPS[key], paths)
            if reason:
                self._hub.set_text(CANT_TITLE, reason, "sad")
            else:
                self._on_group_drop(key, paths)

    def _on_group_drop(self, key: str, paths: list) -> None:
        choices = available_actions(GROUPS[key], paths)
        if len(choices) == 1:
            self._bubble(key).set_state("idle")
            self._set_lit(None)
            if not self.pinned:
                self.hide()
            self._emit(choices[0][0], paths)
            return
        # 드롭 처리(탐색기의 드래그 루프)를 막지 않도록, 탭은 이벤트가 끝난 뒤에 띄운다
        QTimer.singleShot(0, lambda: self._ask_choice(GROUPS[key], choices, paths))

    def _ask_choice(self, group: Group, choices: list[tuple[str, str]], paths: list) -> None:
        bubble = self._bubble(group.key)
        for b in self.bubbles:
            b.set_state("hover" if b is bubble else "dim")
        self._set_lit(bubble)
        self._hub.set_text(group.name, PICK_BELOW, "wow")
        tab = ChoiceTab(TAB_SIZE if group.key == "compress" else (TAB_ZIP if group.key == "zip" else TAB_CONVERT), choices)
        self._tab = tab
        tab.chosen.connect(lambda action: self._finish_choice(action, paths))
        tab.cancelled.connect(lambda: self._finish_choice(None, paths))
        top_left = bubble.mapToGlobal(QPoint(0, 0))
        tab.show_below(QRect(top_left, bubble.size()))

    def _finish_choice(self, action: str | None, paths: list) -> None:
        if self._tab is None:
            return
        self._tab = None
        for b in self.bubbles:
            b.set_state("idle")
        self._set_lit(None)
        if not self.pinned:
            self.hide()
        if action:
            self._emit(action, paths)
        else:
            self._show_idle()

    def _emit(self, action: str, paths: list) -> None:
        self.dropped.emit(action, paths)
        self._show_idle()

    # 배경(칸 사이 틈)에서는 드롭을 받지 않는다. 가운데(허브)는 취소 영역으로 따로 처리
    def dragEnterEvent(self, e):
        if _local_paths(e):
            e.accept()

    def dragMoveEvent(self, e):
        e.ignore()

    def dropEvent(self, e):
        e.ignore()

    # ---- 표시 ----
    def _present(self) -> None:
        # 드래그 중 메뉴는 포커스를 뺏지 않고, 고정 메뉴는 키보드(Tab/Enter)로 조작할 수 있게 한다
        self.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, not self.pinned)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not self.pinned)
        self.close_btn.setVisible(self.pinned)
        self._set_lit(None)
        self._show_idle()
        for b in self.bubbles:
            b.set_state("idle")
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self._fade.stop()
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()

    def _center_on(self, pos: QPoint) -> None:
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = max(area.left(), min(pos.x() - SIZE // 2, area.right() - SIZE))
        y = max(area.top(), min(pos.y() - SIZE // 2, area.bottom() - SIZE))
        self.move(QPoint(x, y))

    def show_near_cursor(self) -> None:
        """커서가 가운데 원 위에 오도록 띄운다: 원하는 칸 방향으로 조금만 끌면 된다."""
        if self._tab is not None:
            return
        self._hide_timer.stop()
        self.pinned = False
        self._center_on(QCursor.pos())
        self._present()

    def show_pinned(self) -> None:
        """트레이에서 연 고정 메뉴: 아무 프로그램에서나 파일을 끌어다 놓거나 칸을 클릭한다."""
        self._hide_timer.stop()
        self.pinned = True
        self._center_on(QGuiApplication.primaryScreen().availableGeometry().center())
        self._present()
        self.activateWindow()

    def schedule_hide(self) -> None:
        if not self.pinned:
            self._hide_timer.start()  # 드롭 처리가 끝날 시간을 준 뒤 숨김

    def _auto_hide(self) -> None:
        if not self.pinned and self._tab is None:
            self.hide()

    def close_panel(self) -> None:
        self.pinned = False
        if self._tab is not None:
            self._tab.close()
        self.hide()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close_panel()
