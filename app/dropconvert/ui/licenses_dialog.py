"""오픈소스 라이선스 창: 이 앱의 라이선스(AGPL-3.0)와 함께 쓴 오픈소스의 출처를 보여 준다.

설정 창 맨 아래와 정보 창의 [오픈소스 라이선스]에서 연다. 라이선스 전문은 설치 폴더 licenses에 있다.
목록(COMPONENTS)을 바꾸면 assets/licenses/THIRD_PARTY_NOTICES.txt도 함께 고친다.
"""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from .. import APP_NAME
from ..brand import copyright_text, original_text
from ..i18n import tr
from .theme import (ACCENT, ACCENT_HOVER, BACKGROUND, FILL, HAIRLINE, INK, ON_ACCENT, RADIUS_CARD, SECONDARY,
                    SURFACE, _fonts_dir, ui_font)

# (이름, 라이선스, 하는 일, 출처)
COMPONENTS = (
    ("Python 3.12", "PSF License", tr("실행 환경"), "https://www.python.org"),
    ("PySide6 · Qt 6", "LGPL-3.0", tr("창·메뉴 화면"), "https://www.qt.io/qt-for-python"),
    ("Qt Multimedia · FFmpeg", "LGPL-3.0 · LGPL-2.1+", tr("화면 녹화", "license"), "https://ffmpeg.org"),
    ("PyMuPDF · MuPDF", "AGPL-3.0", tr("PDF 변환·편집"), "https://github.com/pymupdf/PyMuPDF"),
    ("Pillow", "MIT-CMU", tr("이미지 변환"), "https://python-pillow.org"),
    ("pi-heif · libheif · libde265", "BSD-3-Clause · LGPL-3.0", tr("아이폰 사진(HEIC) 읽기"),
     "https://github.com/bigcat88/pillow_heif"),
    ("NumPy", "BSD-3-Clause", tr("이미지 계산"), "https://numpy.org"),
    ("pynput", "LGPL-3.0", tr("드래그·단축키 감지"), "https://github.com/moses-palmer/pynput"),
    ("pywin32", "PSF License", tr("Windows 기능(COM)"), "https://github.com/mhammond/pywin32"),
    ("six", "MIT", tr("pynput이 사용"), "https://github.com/benjaminp/six"),
    ("soundcard · cffi · pycparser", "BSD-3-Clause · MIT-0 · BSD-3-Clause", tr("화면 녹화의 컴퓨터 소리·마이크"),
     "https://github.com/bastibe/SoundCard"),
    ("pywinrt (winrt-runtime · winrt-Windows.*) · typing_extensions", "MIT · PSF-2.0",
     tr("영상 자르기·붙이기(Windows 기본 영상 편집 연결)"), "https://github.com/pywinrt/pywinrt"),
    ("rhwp", "MIT", tr("HWP 문서 읽기"), "https://github.com/edwardkim/rhwp"),
    (tr("한글 자동화 보안 모듈(FilePathCheckerModuleExample)"), tr("한글과컴퓨터 배포"),
     tr("한글 자동화 파일 접근 승인"),
     "https://developer.hancom.com"),
    (tr("yt-dlp (처음 받을 때 내려받음)"), "Unlicense", tr("영상 받기"), "https://github.com/yt-dlp/yt-dlp"),
    (tr("Deno (처음 받을 때 내려받음)"), "MIT", tr("유튜브 영상 주소 해독(yt-dlp가 사용)"), "https://deno.com"),
    (tr("FFmpeg 실행 파일 (처음 받을 때 내려받음)"), "GPL-3.0", tr("영상·소리 합치기, MP3 변환, 영상 용량 줄이기"),
     "https://github.com/yt-dlp/FFmpeg-Builds"),
    ("Pretendard", "SIL OFL 1.1", tr("글꼴"), "https://github.com/orioncactus/pretendard"),
    (tr("Lucide (일부 아이콘)"), "ISC", tr("아이콘"), "https://lucide.dev"),
    (tr("Visual C++ 런타임"), tr("Microsoft 재배포 허용"), tr("실행에 필요한 DLL"),
     "https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files"),
)

APP_LICENSE_TEXT = tr(
    "이 앱은 GNU AGPL-3.0 라이선스로 무료 배포합니다. 소스 코드는 설치 폴더의 app\\dropconvert에 들어 있습니다. "
    "고쳐서 다른 사람에게 배포하면 고친 소스도 같은 라이선스로 공개해야 하며, 어떠한 보증도 없이 제공됩니다. "
    "준퐁당은 이수훈 님의 Plopp(AGPL-3.0, https://plopp-sh.vercel.app)을 바탕으로 junjunT가 고치고 기능을 더한 파생 앱입니다."
)


def licenses_dir() -> Path:
    """라이선스 전문 폴더: 배포본은 설치 폴더의 licenses, 개발 중에는 assets/licenses."""
    root = _fonts_dir().parents[1]
    installed = root / "licenses"
    return installed if installed.is_dir() else root / "assets" / "licenses"


class LicensesDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("{app} 오픈소스 라이선스").format(app=APP_NAME))
        self.setMinimumSize(620, 560)
        self.setStyleSheet(f"""
            QDialog {{ background: {BACKGROUND}; }}
            QFrame#card {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: {RADIUS_CARD}px; }}
            QFrame#rule {{ background: {HAIRLINE}; }}
            QLabel {{ color: {INK}; background: transparent; }}
            QLabel#muted {{ color: {SECONDARY}; }}
            QScrollArea, #licViewport, #licBody {{ background: transparent; border: none; }}
            QPushButton {{ border: none; border-radius: 12px; padding: 0 20px; min-height: 44px; max-height: 44px; }}
            QPushButton#primary {{ background: {ACCENT}; color: {ON_ACCENT}; }}
            QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
            QPushButton#text {{ background: transparent; color: {INK}; padding: 0 10px; text-decoration: underline; }}
            QPushButton#text:hover {{ background: {FILL}; }}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(10)
        title = QLabel(tr("오픈소스 라이선스"))
        title.setFont(ui_font(22, QFont.Weight.DemiBold))
        root.addWidget(title)

        app_card = self._card(root)
        head = QLabel(copyright_text())
        head.setFont(ui_font(15, QFont.Weight.DemiBold))
        app_card.addWidget(head)
        app_card.addWidget(self._text(original_text()))  # 원작 표시(AGPL 고지): 여기와 THIRD_PARTY_NOTICES.txt에 둔다
        app_card.addWidget(self._text(APP_LICENSE_TEXT))

        scroll = QScrollArea(widgetResizable=True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # 글자는 줄바꿈(옆으로 넘치지 않게)
        scroll.viewport().setObjectName("licViewport")
        body = QWidget(objectName="licBody")
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._components_card())
        lay.addStretch()
        root.addWidget(scroll, 1)

        buttons = QHBoxLayout()
        folder = QPushButton(tr("라이선스 전문 폴더 열기"), objectName="text")
        folder.setFont(ui_font(15))
        folder.setCursor(Qt.CursorShape.PointingHandCursor)
        folder.clicked.connect(lambda: os.startfile(licenses_dir()))
        buttons.addWidget(folder)
        buttons.addStretch()
        ok = QPushButton(tr("닫기"), objectName="primary")
        ok.setFont(ui_font(15, QFont.Weight.DemiBold))
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        buttons.addWidget(ok)
        root.addLayout(buttons)

    def _card(self, root: QVBoxLayout) -> QVBoxLayout:
        card = QFrame(objectName="card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(6)
        root.addWidget(card)
        return lay

    @staticmethod
    def _text(text: str) -> QLabel:
        lbl = QLabel(text, objectName="muted")
        lbl.setFont(ui_font(14))
        lbl.setWordWrap(True)
        return lbl

    def _components_card(self) -> QFrame:
        card = QFrame(objectName="card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 12, 18, 12)
        lay.setSpacing(0)
        for i, (name, license_, role, url) in enumerate(COMPONENTS):
            if i:
                rule = QFrame(objectName="rule")
                rule.setFixedHeight(1)
                lay.addWidget(rule)
            row = QVBoxLayout()
            row.setContentsMargins(0, 9, 0, 9)
            row.setSpacing(2)
            top = QHBoxLayout()
            n = QLabel(name)
            n.setFont(ui_font(15, QFont.Weight.DemiBold))
            n.setWordWrap(True)
            lic = QLabel(license_)
            lic.setFont(ui_font(14, QFont.Weight.DemiBold))
            lic.setStyleSheet(f"color: {INK};")
            top.addWidget(n, 1)
            top.addWidget(lic)
            row.addLayout(top)
            # 하는 일과 주소를 두 줄로: 긴 주소가 한 줄을 넘겨 창 밖으로 밀리지 않게
            link = QLabel(f'{role}<br><a href="{url}" style="color:{SECONDARY}">{url}</a>', objectName="muted")
            link.setFont(ui_font(13))
            link.setTextFormat(Qt.TextFormat.RichText)
            link.setOpenExternalLinks(True)
            link.setWordWrap(True)
            row.addWidget(link)
            lay.addLayout(row)
        return card
