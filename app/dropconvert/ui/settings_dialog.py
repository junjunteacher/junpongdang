"""설정 창: 창 바탕 위에 둥근 카드로 항목을 묶는다. 맨 위는 화면(테마 블랙/화이트/크림·언어 한국어/ENGLISH)."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QEvent, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QCheckBox, QDialog, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton, QScrollArea, QSpinBox,
                               QVBoxLayout, QWidget)

from .. import APP_NAME, BRAND
from ..capture import HOTKEY_CHOICES, RECORD_HOTKEY_CHOICES
from ..i18n import LANGUAGES, language, tr
from ..menu_layout import DEFAULT_LAYOUT
from ..settings import Settings
from .icon import make_pixmap
from .menu_editor import MenuEditor
from .theme import (ACCENT, ACCENT_HOVER, BACKGROUND, DISABLED, FILL, HAIRLINE, HIGHLIGHT, INK, ON_ACCENT,
                    RADIUS_BUTTON, RADIUS_CARD, SECONDARY, SURFACE, TITLE_PX, TOGGLE_ON, ui_font)
from .theme_preview import ThemeOption

TRIGGER_CHOICES = [
    ("q", "드래그 중 Q 키 (추천)",
     "파일을 끄는 동안 Q를 누르면 메뉴가 열립니다. 메뉴 밖에 놓으면 평소 드래그와 똑같이 동작합니다."),
    ("ctrl+shift", "Ctrl+Shift + 드래그", "메뉴 밖에 놓으면 탐색기가 바로가기를 만듭니다."),
    ("alt", "왼쪽 Alt + 드래그", "메뉴 밖에 놓으면 탐색기가 바로가기를 만듭니다."),
]
THEME_CHOICES = [("white", "화이트"), ("cream", "크림"), ("black", "블랙")]


class Switch(QCheckBox):
    """토글 스위치. 글자는 왼쪽, 스위치는 오른쪽 끝."""

    TRACK_W, TRACK_H = 46, 28

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(38)

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        return QSize(hint.width() + self.TRACK_W, max(hint.height(), 38))

    def hitButton(self, pos) -> bool:  # 줄 어디를 눌러도 켜고 끔
        return self.rect().contains(pos)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor(INK) if self.isEnabled() else QColor(SECONDARY))
        p.setFont(self.font())
        text_rect = self.rect().adjusted(0, 0, -(self.TRACK_W + 12), 0)
        p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
                   self.text())
        x = self.width() - self.TRACK_W - 1
        y = (self.height() - self.TRACK_H) / 2
        track = QRectF(x, y, self.TRACK_W, self.TRACK_H)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(TOGGLE_ON) if self.isChecked() else QColor(DISABLED))
        p.drawRoundedRect(track, self.TRACK_H / 2, self.TRACK_H / 2)
        knob = self.TRACK_H - 6
        kx = x + self.TRACK_W - knob - 3 if self.isChecked() else x + 3
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(kx, y + 3, knob, knob))
        if self.hasFocus():
            p.setPen(QColor(HIGHLIGHT))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(track.adjusted(-3, -3, 3, 3), self.TRACK_H / 2 + 3, self.TRACK_H / 2 + 3)
        p.end()


_STYLE = f"""
QDialog {{ background: {BACKGROUND}; }}
QLabel {{ color: {INK}; background: transparent; }}
QLabel#section {{ color: {SECONDARY}; }}
QLabel#note {{ color: {SECONDARY}; }}
QFrame#card {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: {RADIUS_CARD}px; }}
QFrame#rule {{ background: {HAIRLINE}; border: none; }}
QRadioButton {{ color: {INK}; spacing: 10px; background: transparent; }}
QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 10px; border: 2px solid {DISABLED};
                          background: {SURFACE}; }}
QRadioButton::indicator:checked {{ width: 8px; height: 8px; border: 6px solid {ACCENT}; background: {SURFACE}; }}
QRadioButton::indicator:focus {{ border-color: {HIGHLIGHT}; }}
QLineEdit, QSpinBox {{
    background: {FILL}; color: {INK}; border: 2px solid transparent; border-radius: 10px;
    selection-background-color: {ACCENT}; selection-color: {ON_ACCENT}; min-height: 38px;
}}
QLineEdit {{ padding: 0 12px; }}
QSpinBox {{ padding: 0 12px 0 6px; }}
/* 화살표 숨김: NoButtons를 쓰면 스타일시트와 겹쳐 입력 영역이 1px로 줄어드는 Qt 문제가 있어 폭 0으로 감춘다 */
QSpinBox::up-button, QSpinBox::down-button {{ width: 0px; border: none; image: none; }}
QLineEdit:focus, QSpinBox:focus {{ border: 2px solid {ACCENT}; }}
QPushButton {{ border: none; border-radius: {RADIUS_BUTTON}px; padding: 0 20px; min-height: 44px; max-height: 44px; }}
QPushButton#secondary {{ background: {FILL}; color: {INK}; }}
QPushButton#secondary:hover {{ background: {HAIRLINE}; }}
QPushButton#secondary:disabled {{ color: {DISABLED}; }}
QPushButton#text {{ background: transparent; color: {INK}; padding: 6px 10px; text-decoration: underline; }}
QPushButton#text:hover {{ background: {FILL}; }}
QPushButton#text:disabled {{ color: {DISABLED}; }}
QPushButton#primary {{ background: {ACCENT}; color: {ON_ACCENT}; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: {FILL}; color: {DISABLED}; }}
QPushButton#segment {{ background: transparent; color: {SECONDARY}; border-radius: 9px; min-height: 40px;
                       max-height: 40px; }}
QPushButton#segment:checked {{ background: {ACCENT}; color: {ON_ACCENT}; }}
QFrame#segments {{ background: {FILL}; border-radius: {RADIUS_BUTTON}px; }}
QPushButton:focus {{ border: 2px solid {HIGHLIGHT}; }}
"""


# 글자 크기: 읽기 편하게 넉넉히(본문 16px, 설명·구역 이름 15px)
BODY_PX, NOTE_PX = 16, 15
DIALOG_W = 620

_DIALOG_CHROME = 240  # 창 제목줄 + 머리(로고·제목) + 아래 버튼 줄 + 여백


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{tr('설정')} — {APP_NAME}")
        self.setStyleSheet(_STYLE)
        self.setFont(ui_font(BODY_PX))
        self.setFixedWidth(DIALOG_W)
        s = settings

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(make_pixmap(40))
        title = QLabel(tr("설정"))
        title.setFont(ui_font(TITLE_PX, QFont.Weight.Bold))
        head.addWidget(logo)
        head.addWidget(title)
        head.addStretch()
        root.addLayout(head)
        root.addSpacing(4)

        # 항목이 화면보다 길면(작은 노트북 화면) 카드 부분만 스크롤하고 [취소]·[저장]은 항상 보이게
        outer = root
        scroll = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(objectName="scrollBody")
        scroll.viewport().setObjectName("scrollViewport")
        scroll.setStyleSheet("QScrollArea, #scrollViewport, #scrollBody { background: transparent; }")
        root = QVBoxLayout(body)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        # 화면: 테마·언어. 바꾸면 앱을 다시 시작해 적용한다(TrayApp.open_settings가 묻는다)
        card = self._card(root, tr("화면"))
        card.addWidget(QLabel(tr("테마")))
        self._theme = QButtonGroup(self)
        row = QHBoxLayout()
        row.setSpacing(12)
        for key, label in THEME_CHOICES:
            opt = ThemeOption(key, tr(label))
            opt.setChecked(key == s.theme)
            self._theme.addButton(opt)
            row.addWidget(opt, 1)
        card.addLayout(row)
        card.addSpacing(6)
        card.addWidget(QLabel(tr("언어")))
        self._language = QButtonGroup(self)
        seg = QFrame(objectName="segments")
        seg_row = QHBoxLayout(seg)
        seg_row.setContentsMargins(4, 4, 4, 4)
        seg_row.setSpacing(4)
        current = s.language or language()
        for key, label in LANGUAGES.items():
            b = QPushButton(label, objectName="segment")
            b.setCheckable(True)
            b.setChecked(key == current)
            b.setProperty("key", key)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self._language.addButton(b)
            seg_row.addWidget(b, 1)
        card.addWidget(seg)
        card.addWidget(self._note(tr("저장하면 앱이 잠깐 꺼졌다가 다시 켜지며 적용됩니다. "
                                     "변환 메뉴의 칸 이름은 어느 언어에서나 영어로 보입니다.")))

        # 메뉴 여는 방법
        card = self._card(root, tr("변환 메뉴 여는 방법"))
        self._trigger = QButtonGroup(self)
        for i, (key, label, note) in enumerate(TRIGGER_CHOICES):
            if i:
                card.addWidget(self._rule())
            rb = QRadioButton(tr(label))
            rb.setMinimumHeight(34)  # 아래 설명 글과 겹치지 않게
            rb.setProperty("key", key)
            rb.setChecked(key == s.trigger)
            self._trigger.addButton(rb)
            card.addWidget(rb)
            card.addWidget(self._note(tr(note), indent=30))
        root.addWidget(self._note(tr("관리자 권한으로 실행된 창 위에서는 단축키가 동작하지 않습니다. "
                                     "트레이 아이콘 우클릭 > '변환 메뉴 열기 (고정)'을 쓰세요."), indent=14))

        # 변환 메뉴 칸: 쓰는 칸만 넣고 원하는 자리로(원 위 아홉 자리 안에서만)
        card = self._card(root, tr("변환 메뉴 칸"))
        self.menu_editor = MenuEditor(s.menu_layout)
        card.addWidget(self.menu_editor, 0, Qt.AlignmentFlag.AlignHCenter)
        card.addWidget(self._note(tr("칸을 끌어 원하는 자리에 놓으면 서로 자리를 바꿉니다. "
                                     "오른쪽 '빼 둔 칸'에 놓으면 메뉴에서 빠지고, 다시 빈자리로 끌어 오면 들어갑니다. "
                                     "칸을 누른 뒤 옮길 자리를 눌러도 됩니다. 자리만 바뀌고 하는 일은 그대로입니다.")))
        row = QHBoxLayout()
        reset = QPushButton(tr("기본 배치로"), objectName="secondary")
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.clicked.connect(lambda: self.menu_editor.set_layout(list(DEFAULT_LAYOUT)))
        row.addWidget(reset)
        row.addStretch()
        card.addLayout(row)

        # 저장 위치
        card = self._card(root, tr("결과 파일 저장 위치"))
        row = QHBoxLayout()
        self.out_dir = QLineEdit(s.out_dir)
        self.out_dir.setPlaceholderText(tr("비워 두면 원본과 같은 폴더"))
        browse = QPushButton(tr("폴더 선택"), objectName="secondary")
        browse.setCursor(Qt.CursorShape.PointingHandCursor)
        browse.clicked.connect(self._browse)
        row.addWidget(self.out_dir, 1)
        row.addWidget(browse)
        card.addLayout(row)
        card.addWidget(self._note(tr("원본은 바뀌지 않습니다. 이름 뒤에 _converted 또는 _compressed가 붙은 새 파일이 생깁니다.")))

        # 형식 바꾸기
        card = self._card(root, tr("형식 바꾸기"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        self.quality = QSpinBox(minimum=60, maximum=100, value=s.quality)
        self.pdf_dpi = QSpinBox(minimum=72, maximum=600, singleStep=50, value=s.pdf_dpi, suffix=" DPI")
        for w in (self.quality, self.pdf_dpi):
            w.setFixedWidth(120)
            w.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        for r, (label, widget, note) in enumerate([
                (tr("JPG·WEBP 품질"), self.quality, tr("높을수록 선명하고 용량이 큼")),
                (tr("PDF를 이미지로"), self.pdf_dpi, tr("인쇄용 300, 화면용 150"))]):
            grid.addWidget(QLabel(label), r, 0)
            grid.addWidget(self._note(note), r, 1)
            grid.addWidget(widget, r, 2)
        grid.setColumnStretch(1, 1)
        card.addLayout(grid)
        card.addWidget(self._rule())
        self.merge_pdf = Switch(tr("여러 이미지를 PDF로 바꿀 때 한 파일로 묶기"))
        self.merge_pdf.setChecked(s.merge_pdf)
        card.addWidget(self.merge_pdf)

        # 화면 캡처·녹화
        card = self._card(root, f"{tr('화면 캡처')} ({HOTKEY_CHOICES[0][0]}) · {tr('녹화')} ({RECORD_HOTKEY_CHOICES[0][0]})")
        row = QHBoxLayout()
        self.capture_dir = QLineEdit(s.capture_dir)
        self.capture_dir.setPlaceholderText(tr("비워 두면 처음 저장할 때 묻습니다"))
        browse = QPushButton(tr("폴더 선택"), objectName="secondary")
        browse.setCursor(Qt.CursorShape.PointingHandCursor)
        browse.clicked.connect(self._browse_capture)
        row.addWidget(self.capture_dir, 1)
        row.addWidget(browse)
        card.addLayout(row)
        card.addWidget(self._note(tr("영역을 고르면 바로 클립보드에 복사됩니다. 옆에 뜨는 [저장]을 누르면 이 폴더에 PNG로 저장됩니다.")))
        card.addWidget(self._rule())
        self.record_system_audio = Switch(tr("화면 녹화할 때 컴퓨터 소리도 녹음"))
        self.record_system_audio.setChecked(s.record_system_audio)
        card.addWidget(self.record_system_audio)
        self.record_mic = Switch(tr("화면 녹화할 때 마이크 소리도 녹음"))
        self.record_mic.setChecked(s.record_mic)
        card.addWidget(self.record_mic)
        card.addWidget(self._note(tr("컴퓨터 소리는 동영상·수업 자료처럼 스피커로 나오는 소리입니다. "
                                     "녹화한 영상(MP4)도 이 폴더에 저장됩니다.")))

        # PDF 기본 앱: 누르는 즉시 적용([저장]과 상관없음)
        card = self._card(root, tr("PDF 기본 앱"))
        self._pdf_state = QLabel()
        self._pdf_state.setWordWrap(True)
        card.addWidget(self._pdf_state)
        row = QHBoxLayout()
        self._pdf_make = QPushButton(tr("PDF 기본 앱으로 정하기"), objectName="primary")
        self._pdf_make.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pdf_make.clicked.connect(self._make_pdf_default)
        self._pdf_remove = QPushButton(tr("기본 앱 해제"), objectName="text")
        self._pdf_remove.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pdf_remove.clicked.connect(self._remove_pdf_default)
        row.addWidget(self._pdf_make)
        row.addWidget(self._pdf_remove)
        row.addStretch()
        card.addLayout(row)
        self._pdf_note = self._note(tr("Windows 설정 창이 열리면 [기본값으로 설정]을 눌러 주세요(Windows 보안상 마지막 한 번은 "
                                       "직접 눌러야 합니다). 해제하면 원래 PDF 프로그램으로 돌아갑니다."))
        card.addWidget(self._pdf_note)
        self._refresh_pdf_default()

        # 시작
        card = self._card(root, tr("시작"))
        self.autostart = Switch(tr("Windows를 켤 때 자동으로 실행"))
        self.autostart.setChecked(s.autostart)
        card.addWidget(self.autostart)
        self.update_check = None  # 확인 주소가 없으면 항목 자체를 두지 않는다
        if BRAND.update_sources:
            card.addWidget(self._rule())
            self.update_check = Switch(tr("새 버전이 나오면 알림"))
            self.update_check.setChecked(s.update_check)
            card.addWidget(self.update_check)
            card.addWidget(self._note(tr("하루 한 번 최신 버전 번호만 확인합니다. 개인정보는 보내지 않고, "
                                         "설치는 직접 하실 때만 됩니다. 인터넷이 막힌 PC에서는 조용히 넘어갑니다.")))

        # 카드가 다 들어가면 스크롤 없이, 화면보다 길면 화면 높이에 맞춘다
        screen = self.screen().availableGeometry().height()
        scroll.setMinimumHeight(min(body.sizeHint().height(), screen - _DIALOG_CHROME))

        outer.addSpacing(10)
        buttons = QHBoxLayout()
        licenses = QPushButton(tr("오픈소스 라이선스"), objectName="text")  # 함께 쓴 오픈소스의 출처·라이선스
        licenses.setCursor(Qt.CursorShape.PointingHandCursor)
        licenses.clicked.connect(self._show_licenses)
        buttons.addWidget(licenses)
        buttons.addStretch()
        cancel = QPushButton(tr("취소"), objectName="secondary")
        cancel.clicked.connect(self.reject)
        save = QPushButton(tr("저장"), objectName="primary")
        save.setFont(ui_font(BODY_PX, QFont.Weight.Bold))
        save.setDefault(True)
        save.clicked.connect(self.accept)
        for b in (cancel, save):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            buttons.addWidget(b)
        outer.addLayout(buttons)
        self._apply_body_font()

    # ---- PDF 기본 앱 (default_app.py) ----
    def _refresh_pdf_default(self) -> None:
        from .. import default_app

        if not default_app.can_change():
            self._pdf_state.setText(tr("설치한 앱에서만 정할 수 있습니다."))
            self._pdf_make.setEnabled(False)
            self._pdf_remove.setEnabled(False)
            return
        on = default_app.is_default()
        self._pdf_state.setText(tr("지금 PDF 파일을 열면 이 앱이 열립니다.") if on
                                else tr("지금 PDF 파일은 다른 프로그램으로 열립니다."))
        self._pdf_make.setEnabled(not on)
        self._pdf_remove.setEnabled(True)

    def _make_pdf_default(self) -> None:
        from .. import default_app

        try:
            default_app.make_default()
        except OSError as e:
            self._pdf_state.setText(f"{tr('Windows 설정을 열지 못했습니다')}: {e}")

    def _remove_pdf_default(self) -> None:
        from .. import default_app

        default_app.remove_default()
        self._refresh_pdf_default()

    def changeEvent(self, e):
        # Windows 설정에서 고르고 돌아오면 상태를 다시 읽는다
        if e.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and hasattr(self, "_pdf_state"):
            self._refresh_pdf_default()
        super().changeEvent(e)

    def _show_licenses(self) -> None:
        from .licenses_dialog import LicensesDialog

        LicensesDialog(self).exec()

    def _apply_body_font(self) -> None:
        """스타일시트로 꾸민 위젯에는 창 글꼴이 내려가지 않아(Qt) 버튼·스위치·입력 칸이 Windows 기본 9pt로 작게 나왔다.
        글꼴을 따로 정하지 않은 것에만 본문 글꼴을 직접 준다(저장 버튼처럼 굵게 정한 것은 그대로)."""
        body = ui_font(BODY_PX)
        for spin in self.findChildren(QSpinBox):  # 숫자 칸은 안쪽 입력 칸에도 따로 준다
            spin.setFont(body)
            spin.lineEdit().setFont(body)
        for w in self.findChildren(QAbstractButton) + self.findChildren(QLineEdit) + self.findChildren(QLabel):
            if w.font().pixelSize() < 0:  # 포인트 크기 = 물려받은 기본 글꼴
                w.setFont(body)

    def _card(self, root: QVBoxLayout, section: str) -> QVBoxLayout:
        """구역 이름(회색 굵은 글자) + 둥근 카드. 카드 안 레이아웃을 돌려준다."""
        label = QLabel(section, objectName="section")
        label.setFont(ui_font(NOTE_PX, QFont.Weight.Bold))
        label.setContentsMargins(6, 10, 0, 0)
        root.addWidget(label)
        card = QFrame(objectName="card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)
        root.addWidget(card)
        return lay

    @staticmethod
    def _note(text: str, indent: int = 0) -> QLabel:
        lbl = QLabel(text, objectName="note")
        lbl.setFont(ui_font(NOTE_PX))
        lbl.setStyleSheet(f"color: {SECONDARY};")
        lbl.setWordWrap(True)
        lbl.setContentsMargins(indent, 0, 0, 0)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        return lbl

    @staticmethod
    def _rule() -> QFrame:
        f = QFrame(objectName="rule")
        f.setFixedHeight(1)
        return f

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("결과 파일을 저장할 폴더"), self.out_dir.text())
        if d:
            self.out_dir.setText(d)

    def _browse_capture(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("캡처를 저장할 폴더"), self.capture_dir.text())
        if d:
            self.capture_dir.setText(d)

    def result_settings(self, base: Settings) -> Settings:
        checked = self._trigger.checkedButton()
        theme = self._theme.checkedButton()
        lang = self._language.checkedButton()
        # base에서 복사해 창에 없는 값(단축키 켜짐·마지막 업데이트 확인 시각 등)을 잃지 않는다
        return replace(base, trigger=checked.property("key") if checked else base.trigger,
                       out_dir=self.out_dir.text().strip(),
                       quality=self.quality.value(), pdf_dpi=self.pdf_dpi.value(),
                       merge_pdf=self.merge_pdf.isChecked(), autostart=self.autostart.isChecked(),
                       capture_dir=self.capture_dir.text().strip(), record_mic=self.record_mic.isChecked(),
                       record_system_audio=self.record_system_audio.isChecked(),
                       update_check=self.update_check.isChecked() if self.update_check else base.update_check,
                       theme=theme.theme if theme else base.theme,
                       language=lang.property("key") if lang else base.language,
                       menu_layout=self.menu_editor.value(),
                       ).validated()
