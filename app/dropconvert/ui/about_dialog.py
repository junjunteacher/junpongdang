"""정보 창: 앱 이름·버전·제작자(junjunT)·저작권, 함께 쓴 오픈소스(원작 표시는 오픈소스 라이선스 창에 둔다). 트레이 아이콘 우클릭 메뉴 '정보'에서 연다."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import APP_NAME, AUTHOR, AUTHOR_EMAIL, __version__
from ..brand import copyright_text
from ..i18n import tr
from .icon import make_pixmap
from .stamp import Stamp
from .theme import (ACCENT, ACCENT_HOVER, BACKGROUND, FILL, HAIRLINE, INK, ON_ACCENT, RADIUS_CARD, SECONDARY, SURFACE,
                    ui_font)


NOTICES = tr(
    "함께 쓴 오픈소스: PySide6(Qt, LGPL) · FFmpeg(LGPL, 화면 녹화) · PyMuPDF(AGPL) · Pillow · pi-heif\n"
    "NumPy · pynput · pywin32 · 글꼴: Pretendard(SIL OFL) · 아이콘: Lucide(ISC)"
)


class AboutDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("{app} 정보").format(app=APP_NAME))
        self.setFixedWidth(420)
        self.setStyleSheet(f"""
            QDialog {{ background: {BACKGROUND}; }}
            QFrame#card {{ background: {SURFACE}; border-radius: {RADIUS_CARD}px; }}
            QFrame#rule {{ background: {HAIRLINE}; }}
            QLabel {{ color: {INK}; background: transparent; }}
            QLabel#muted {{ color: {SECONDARY}; }}
            QPushButton {{ background: {ACCENT}; color: {ON_ACCENT}; border: none; border-radius: 16px; padding: 0 22px;
                           min-height: 34px; max-height: 34px; }}
            QPushButton:hover {{ background: {ACCENT_HOVER}; }}
            QPushButton#text {{ background: transparent; color: {ACCENT}; padding: 0 10px; }}
            QPushButton#text:hover {{ background: {FILL}; }}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 16)
        card = QFrame(objectName="card")
        root.addWidget(card)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 24, 24, 20)
        lay.setSpacing(6)

        icon = QLabel()
        pm = make_pixmap(144)
        pm.setDevicePixelRatio(2.0)
        icon.setPixmap(pm)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name = QLabel(APP_NAME)
        name.setFont(ui_font(24, QFont.Weight.DemiBold))
        stamp = Stamp(12)
        version = QLabel(tr("버전 {version}").format(version=__version__), objectName="muted")
        version.setFont(ui_font(13))
        tagline = QLabel(tr("끌어다 놓고 Q — 파일이 '퐁당'"), objectName="muted")
        tagline.setFont(ui_font(14))
        for w in (icon, name, version, tagline):
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(w)
        lay.addWidget(stamp, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addSpacing(10)
        rule = QFrame(objectName="rule")
        rule.setFixedHeight(2)
        lay.addWidget(rule)
        lay.addSpacing(8)

        for label, value in ((tr("만든 사람"), AUTHOR),
                             (tr("연락처"),
                              f'<a href="mailto:{AUTHOR_EMAIL}" style="color:{ACCENT}; text-decoration:none">'
                              f"{AUTHOR_EMAIL}</a>")):
            row = QHBoxLayout()
            k = QLabel(label, objectName="muted")
            k.setFont(ui_font(13))
            k.setFixedWidth(72)
            v = QLabel(value)
            v.setFont(ui_font(14, QFont.Weight.DemiBold))
            v.setTextFormat(Qt.TextFormat.RichText)
            v.setOpenExternalLinks(True)
            v.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
            row.addWidget(k)
            row.addWidget(v, 1)
            lay.addLayout(row)
        lay.addSpacing(10)
        copyright_ = QLabel(copyright_text())
        copyright_.setFont(ui_font(13, QFont.Weight.DemiBold))
        copyright_.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(copyright_)
        notices = QLabel(NOTICES, objectName="muted")
        notices.setFont(ui_font(12))
        notices.setWordWrap(True)
        notices.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(notices)

        buttons = QHBoxLayout()
        licenses = QPushButton(tr("오픈소스 라이선스"), objectName="text")
        licenses.setFont(ui_font(13))
        licenses.setCursor(Qt.CursorShape.PointingHandCursor)
        licenses.setToolTip(tr("이 앱(AGPL-3.0)과 함께 쓴 오픈소스의 출처·라이선스 전문"))
        licenses.clicked.connect(self._show_licenses)
        buttons.addWidget(licenses)
        buttons.addStretch()
        ok = QPushButton(tr("확인"))
        ok.setFont(ui_font(13, QFont.Weight.DemiBold))
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        buttons.addWidget(ok)
        root.addSpacing(4)
        root.addLayout(buttons)

    def _show_licenses(self) -> None:
        from .licenses_dialog import LicensesDialog

        LicensesDialog(self).exec()
