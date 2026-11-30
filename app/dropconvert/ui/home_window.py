"""시작 창: 바탕화면·작업 표시줄 아이콘이나 트레이 아이콘을 누르면 '무엇을 할까요?'를 큰 버튼으로 묻는다.

맨 위에 준퐁당 로고와 junjunT 도장, 오른쪽에 퐁당이. PDF 보기·편집과 영상 자르기·붙이기를 크게(주색 네모 아이콘 + 화살표), 그 아래 영상 받기(1.1)·영상 용량 줄이기(1.2)를 가로 카드로,
화면 녹화·캡처·클립보드 그림 저장·설정은 그 아래에 두고(준퐁당 추가: 클립보드 저장·변환 메뉴 열기·최근 결과), 누르면 이 창은 닫힌다.
처음 열었을 때 어느 버튼도 골라진 것처럼 보이지 않게 하고(초점은 창에), 키보드로 옮기면 굵은 테두리로 보인다.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import APP_NAME
from ..i18n import tr
from . import icons, mascot
from .icon import make_icon, make_pixmap
from .stamp import Stamp
from .theme import (ACCENT, BACKGROUND, FILL, HAIRLINE, INK, ON_ACCENT, RADIUS_CARD, SECONDARY, SURFACE, ui_font)

_ART = 60          # 큰 카드의 아이콘 칸
_ART_ICON = 30
_SMALL_ART = 40


def key_cap_style() -> str:
    """키보드 키 모양(아래 테두리가 두꺼운 작은 칸)."""
    return (f"color: {INK}; background: {SURFACE}; border: 1px solid {HAIRLINE}; border-bottom: 3px solid {HAIRLINE};"
            "border-radius: 6px; padding: 0px 7px;")


class HomeWindow(QWidget):
    pdf_requested = Signal()
    video_requested = Signal()
    record_requested = Signal()
    capture_requested = Signal()
    settings_requested = Signal()
    clipboard_requested = Signal()   # 클립보드 그림을 파일로
    menu_requested = Signal()        # 변환 메뉴 열기(고정)
    recent_requested = Signal(str)   # 최근 결과 경로
    download_requested = Signal()    # 영상 받기(준퐁당 1.1)
    compress_requested = Signal()    # 영상 용량 줄이기(준퐁당 1.2)
    hwp_requested = Signal()         # 한글 문서 편집(준퐁당 1.3)

    RECENT_SHOWN = 5

    def __init__(self, capture_key: str | None = None, record_key: str | None = None,
                 recent: list[str] | None = None) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowCloseButtonHint
                         | Qt.WindowType.WindowMinimizeButtonHint)  # 최대화는 필요 없다
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(make_icon())
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedWidth(680)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(f"""
            HomeWindow {{ background: {BACKGROUND}; }}
            QLabel {{ background: transparent; color: {INK}; }}
            QPushButton#big {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: {RADIUS_CARD + 4}px; }}
            QPushButton#big:hover {{ border: 2px solid {ACCENT}; }}
            QPushButton#big:focus {{ border: 3px solid {ACCENT}; }}
            QPushButton#big:pressed {{ background: {FILL}; }}
            QPushButton#small {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: 16px; }}
            QPushButton#small:hover {{ border: 2px solid {ACCENT}; }}
            QPushButton#small:focus {{ border: 3px solid {ACCENT}; }}
            QPushButton#small:pressed {{ background: {FILL}; }}
            QPushButton#recent {{ background: transparent; border: 1px solid transparent; border-radius: 10px; text-align: left;
                                  padding: 6px 10px; color: {INK}; }}
            QPushButton#recent:hover {{ background: {FILL}; }}
            QPushButton#recent:focus {{ border: 2px solid {ACCENT}; }}
            QFrame#recentCard {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: 16px; }}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(16)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(make_pixmap(40))
        brand.addWidget(logo)
        name = QLabel(APP_NAME)
        name.setFont(ui_font(22, QFont.Weight.Bold))
        brand.addWidget(name)
        brand.addSpacing(6)
        brand.addWidget(Stamp(12), 0, Qt.AlignmentFlag.AlignVCenter)
        brand.addStretch()
        root.addLayout(brand)

        head = QHBoxLayout()
        title = QLabel(tr("무엇을 할까요?"))
        title.setFont(ui_font(28, QFont.Weight.Bold))
        head.addWidget(title, 0, Qt.AlignmentFlag.AlignBottom)
        head.addStretch()
        face = QLabel()
        face.setPixmap(mascot.pixmap(60, "happy"))
        head.addWidget(face)
        root.addLayout(head)

        big = QHBoxLayout()
        big.setSpacing(16)
        big.addWidget(self._big("fmt-pdf", tr("PDF 보기·편집"), tr("쪽 돌리기·지우기·순서 바꾸기"), self.pdf_requested))
        big.addWidget(self._big("fmt-hangul", tr("한글 문서 편집"), tr("합치기·나누기·일괄 바꾸기"), self.hwp_requested))
        big.addWidget(self._big("scissors", tr("영상 자르기·붙이기"), tr("필요한 부분만 남기고 이어 붙이기"),
                                self.video_requested))
        root.addLayout(big)
        wide = QHBoxLayout()
        wide.setSpacing(16)
        wide.addWidget(self._wide("download", tr("영상 받기"), tr("유튜브·스레드 → MP4·MP3"),
                                  self.download_requested))
        wide.addWidget(self._wide("fmt-compress_balanced", tr("영상 용량 줄이기"), tr("화질은 지키고 용량만"),
                                  self.compress_requested))
        root.addLayout(wide)

        small = QGridLayout()
        small.setSpacing(12)
        for n, (icon, text, key, signal) in enumerate((
                ("record", tr("화면 녹화"), record_key, self.record_requested),
                ("camera", tr("화면 캡처"), capture_key, self.capture_requested),
                ("clipboard", tr("클립보드 그림 저장"), tr("복사한 그림을 PNG로"), self.clipboard_requested),
                ("menu-circle", tr("변환 메뉴 열기"), tr("끌어다 놓거나 칸 클릭"), self.menu_requested),
                ("fmt-zip", tr("ZIP 묶기·풀기"), tr("메뉴의 Zip 칸에 놓기"), self.menu_requested),
                ("settings", tr("설정"), None, self.settings_requested))):
            small.addWidget(self._small(icon, text, key, signal), n // 3, n % 3)
        root.addLayout(small)

        # 최근 결과(준퐁당): 방금 만든 파일을 바로 연다
        self._recent_card = QFrame(objectName="recentCard")
        lay = QVBoxLayout(self._recent_card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(2)
        head_row = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(icons.pixmap("clock", 16, SECONDARY, stroke=1.8))
        head_row.addWidget(ic)
        cap = QLabel(tr("최근 결과"))
        cap.setFont(ui_font(13, QFont.Weight.Bold))
        cap.setStyleSheet(f"color: {SECONDARY};")
        head_row.addWidget(cap)
        head_row.addStretch()
        lay.addLayout(head_row)
        self._recent_rows = QVBoxLayout()
        self._recent_rows.setSpacing(0)
        lay.addLayout(self._recent_rows)
        root.addWidget(self._recent_card)
        self.set_recent(recent or [])

        tip = QHBoxLayout()
        tip.setSpacing(6)
        before, after = tr("파일 변환은 파일을 끌다가 {Q} 를 누르면 열리는 메뉴에서 합니다.").split("{Q}")
        for part in (before, None, after):
            if part is None:
                cap = QLabel("Q")
                cap.setFont(ui_font(13, QFont.Weight.Bold))
                cap.setStyleSheet(key_cap_style())
                tip.addWidget(cap)
                continue
            lbl = QLabel(part.strip())
            lbl.setFont(ui_font(14))
            lbl.setStyleSheet(f"color: {SECONDARY};")
            tip.addWidget(lbl)
        tip.addStretch()
        root.addLayout(tip)

    def _big(self, icon: str, title: str, sub: str, signal) -> QPushButton:
        b = QPushButton(objectName="big")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setAccessibleName(title)
        b.setAccessibleDescription(sub)
        b.setMinimumHeight(196)
        lay = QVBoxLayout(b)
        lay.setContentsMargins(24, 22, 22, 20)
        lay.setSpacing(6)
        top = QHBoxLayout()
        art = QLabel()
        art.setFixedSize(_ART, _ART)
        art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        art.setStyleSheet(f"background: {ACCENT}; border-radius: 18px;")
        art.setPixmap(icons.pixmap(icon, _ART_ICON, ON_ACCENT, stroke=2.0))
        top.addWidget(art)
        top.addStretch()
        arrow = QLabel()
        arrow.setPixmap(icons.pixmap("arrow-right", 22, SECONDARY, stroke=2.0))
        top.addWidget(arrow, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(top)
        lay.addStretch()
        name = QLabel(title)
        name.setFont(ui_font(22, QFont.Weight.Bold))
        name.setWordWrap(True)
        lay.addWidget(name)
        desc = QLabel(sub)
        desc.setFont(ui_font(14))
        desc.setStyleSheet(f"color: {SECONDARY};")
        desc.setWordWrap(True)
        lay.addWidget(desc)
        self._pass_clicks(art, arrow, name, desc)
        b.clicked.connect(lambda: self._choose(signal))
        return b

    def _wide(self, icon: str, title: str, sub: str, signal) -> QPushButton:
        """가로로 긴 카드(영상 받기): 주색 네모 아이콘 + 이름·설명 한 줄 + 화살표."""
        b = QPushButton(objectName="big")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setAccessibleName(title)
        b.setAccessibleDescription(sub)
        b.setMinimumHeight(88)
        row = QHBoxLayout(b)
        row.setContentsMargins(20, 14, 20, 14)
        row.setSpacing(16)
        art = QLabel()
        art.setFixedSize(52, 52)
        art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        art.setStyleSheet(f"background: {ACCENT}; border-radius: 16px;")
        art.setPixmap(icons.pixmap(icon, 26, ON_ACCENT, stroke=2.0))
        row.addWidget(art)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        name = QLabel(title)
        name.setFont(ui_font(19, QFont.Weight.Bold))
        texts.addWidget(name)
        desc = QLabel(sub)
        desc.setFont(ui_font(14))
        desc.setStyleSheet(f"color: {SECONDARY};")
        texts.addWidget(desc)
        row.addLayout(texts, 1)
        arrow = QLabel()
        arrow.setPixmap(icons.pixmap("arrow-right", 22, SECONDARY, stroke=2.0))
        row.addWidget(arrow)
        self._pass_clicks(art, name, desc, arrow)
        b.clicked.connect(lambda: self._choose(signal))
        return b

    def _small(self, icon: str, text: str, key: str | None, signal) -> QPushButton:
        """아이콘(옅은 네모) + 이름(진하게) + 단축키(옅게, 아래 줄)."""
        b = QPushButton(objectName="small")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setAccessibleName(f"{text} ({key})" if key else text)
        b.setMinimumHeight(66)
        row = QHBoxLayout(b)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(12)
        art = QLabel()
        art.setFixedSize(_SMALL_ART, _SMALL_ART)
        art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        art.setStyleSheet(f"background: {FILL}; border-radius: 12px;")
        art.setPixmap(icons.pixmap(icon, 22, INK, stroke=1.8))
        row.addWidget(art)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        name = QLabel(text)
        name.setFont(ui_font(16, QFont.Weight.Bold))
        texts.addWidget(name)
        widgets = [art, name]
        if key:
            hint = QLabel(key)
            hint.setFont(ui_font(13))
            hint.setStyleSheet(f"color: {SECONDARY};")
            texts.addWidget(hint)
            widgets.append(hint)
        row.addLayout(texts)
        row.addStretch()
        self._pass_clicks(*widgets)
        b.clicked.connect(lambda: self._choose(signal))
        return b

    def set_recent(self, recent: list[str]) -> None:
        """최근 결과 줄을 다시 그린다(없으면 카드를 숨긴다). 파일 이름을 굵게, 폴더는 옅게."""
        while (item := self._recent_rows.takeAt(0)) is not None:
            if w := item.widget():
                w.deleteLater()
        shown = recent[:self.RECENT_SHOWN]
        self._recent_card.setVisible(bool(shown))
        for text in shown:
            p = Path(text)
            b = QPushButton(objectName="recent")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tr("탐색기에서 보기: {path}").format(path=text))
            b.setAccessibleName(p.name)
            row = QHBoxLayout(b)
            row.setContentsMargins(4, 0, 4, 0)
            row.setSpacing(10)
            name = QLabel(p.name)
            name.setFont(ui_font(14, QFont.Weight.Bold))
            folder = QLabel(QFontMetrics(ui_font(12)).elidedText(str(p.parent), Qt.TextElideMode.ElideMiddle, 320))
            folder.setFont(ui_font(12))
            folder.setStyleSheet(f"color: {SECONDARY};")
            folder.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(name)
            row.addWidget(folder, 1)
            self._pass_clicks(name, folder)
            b.clicked.connect(lambda _=False, t=text: self.recent_requested.emit(t))
            self._recent_rows.addWidget(b)

    @staticmethod
    def _pass_clicks(*widgets: QWidget) -> None:
        for w in widgets:
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def _choose(self, signal) -> None:
        self.close()  # 녹화·캡처할 때 이 창이 찍히지 않게 먼저 닫는다
        signal.emit()

    def show_front(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()  # 처음에는 어느 버튼도 골라진 것처럼 보이지 않게(Tab으로 옮긴다)
