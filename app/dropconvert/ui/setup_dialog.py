"""설치·업데이트 창(내려받아 푼 폴더에서 JunPongdang.exe를 처음 실행했을 때)과 제거 확인.

맨 위에서 화면 언어(한국어 / ENGLISH)를 고른다. 처음 골라져 있는 쪽은 저장된 언어, 없으면 Windows 표시 언어.
누르는 즉시 이 창의 글자가 그 언어로 바뀌고, 설치하면 설정에 저장된다(설정 창에서 바꿀 수 있다).
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel,
                               QMessageBox, QProgressBar, QPushButton, QVBoxLayout)

from .. import APP_NAME, __version__, selfinstall
from ..i18n import LANGUAGES, language, set_language, tr
from . import theme
from .icon import make_icon, make_pixmap
from .stamp import Stamp

_WIDTH = 500


class SetupDialog(QDialog):
    def __init__(self) -> None:
        super().__init__()
        self.updating = selfinstall.is_installed()
        self.setWindowIcon(make_icon())
        self.setFixedWidth(_WIDTH)
        self.setStyleSheet(f"""
            QDialog {{ background: {theme.BACKGROUND}; }}
            QLabel {{ color: {theme.INK}; background: transparent; }}
            QLabel#note {{ color: {theme.SECONDARY}; }}
            QLabel#path {{ color: {theme.SECONDARY}; background: {theme.FILL}; border-radius: 10px; padding: 8px 12px; }}
            QCheckBox {{ color: {theme.INK}; spacing: 10px; }}
            QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 6px; border: 2px solid {theme.DISABLED};
                                   background: {theme.SURFACE}; }}
            QCheckBox::indicator:checked {{ border: 2px solid {theme.ACCENT}; background: {theme.ACCENT};
                                           image: url({theme.check_mark_path()}); }}
            QCheckBox::indicator:focus {{ border-color: {theme.HIGHLIGHT}; }}
            QPushButton {{ border: none; border-radius: {theme.RADIUS_BUTTON}px; padding: 0 22px; min-height: 44px;
                          background: {theme.FILL}; color: {theme.INK}; }}
            QPushButton:hover {{ background: {theme.HAIRLINE}; }}
            QPushButton#primary {{ background: {theme.ACCENT}; color: {theme.ON_ACCENT}; }}
            QPushButton#primary:hover {{ background: {theme.ACCENT_HOVER}; }}
            QPushButton:focus {{ border: 2px solid {theme.HIGHLIGHT}; }}
            QPushButton#segment {{ background: transparent; color: {theme.SECONDARY}; border-radius: 9px; min-height: 38px; }}
            QPushButton#segment:checked {{ background: {theme.ACCENT}; color: {theme.ON_ACCENT}; }}
            QFrame#segments {{ background: {theme.FILL}; border-radius: {theme.RADIUS_BUTTON}px; }}
            QProgressBar {{ border: none; border-radius: 5px; background: {theme.HAIRLINE}; max-height: 10px; }}
            QProgressBar::chunk {{ border-radius: 5px; background: {theme.ACCENT}; }}
        """)
        choices = selfinstall.previous_choices()

        # 언어(맨 위): 두 언어 이름은 늘 그 언어로 쓴다
        self.lang_label = QLabel("언어 · LANGUAGE", objectName="note")
        self.lang_label.setFont(theme.ui_font(13, QFont.Weight.Bold))
        seg = QFrame(objectName="segments")
        seg_row = QHBoxLayout(seg)
        seg_row.setContentsMargins(4, 4, 4, 4)
        seg_row.setSpacing(4)
        self._lang = QButtonGroup(self)
        current = choices.language or language()
        set_language(current)
        for key, label in LANGUAGES.items():
            b = QPushButton(label, objectName="segment")
            b.setCheckable(True)
            b.setChecked(key == current)
            b.setProperty("key", key)
            b.setFont(theme.ui_font(15, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self._lang.addButton(b)
            seg_row.addWidget(b, 1)
        self._lang.buttonClicked.connect(self._on_language)

        logo = QLabel()
        logo.setPixmap(make_pixmap(64))
        self.title = QLabel()
        self.title.setFont(theme.ui_font(24, QFont.Weight.Bold))
        self.subtitle = QLabel(objectName="note")
        self.subtitle.setFont(theme.ui_font(14))
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(self.title)
        titles.addWidget(self.subtitle)
        titles.addWidget(Stamp(11), 0, Qt.AlignmentFlag.AlignLeft)
        head = QHBoxLayout()
        head.setSpacing(16)
        head.addWidget(logo)
        head.addLayout(titles, 1)

        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setFont(theme.ui_font(15))
        self.path = QLabel(str(selfinstall.install_dir()), objectName="path")
        self.path.setWordWrap(True)
        self.path.setFont(theme.ui_font(13))

        self.desktop = QCheckBox()
        self.desktop.setChecked(choices.desktop)
        self.autostart = QCheckBox()
        self.autostart.setChecked(choices.autostart)
        for box in (self.desktop, self.autostart):
            box.setFont(theme.ui_font(15))
            box.setCursor(Qt.CursorShape.PointingHandCursor)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()

        self.ok = QPushButton(objectName="primary")
        self.cancel = QPushButton()
        for b in (self.ok, self.cancel):
            b.setFont(theme.ui_font(15, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ok.setDefault(True)
        self.ok.clicked.connect(self._install)
        self.cancel.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.cancel)
        buttons.addWidget(self.ok)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(12)
        layout.addWidget(self.lang_label)
        layout.addWidget(seg)
        layout.addSpacing(8)
        layout.addLayout(head)
        layout.addWidget(self.note)
        layout.addWidget(self.path)
        layout.addWidget(self.desktop)
        layout.addWidget(self.autostart)
        layout.addWidget(self.bar)
        layout.addSpacing(4)
        layout.addLayout(buttons)
        self._retranslate()

    def _retranslate(self) -> None:
        verb = tr("업데이트") if self.updating else tr("설치")
        self.setWindowTitle(f"{APP_NAME} {verb}")
        self.title.setText(f"{APP_NAME} {verb}")
        self.subtitle.setText(f"{tr('버전')} {__version__} · {tr('무료')}")
        text = (tr("이미 설치된 프로그램을 새 판으로 바꿉니다. 설정은 그대로 남습니다.")
                if self.updating else tr("이 PC의 내 사용자 폴더에 설치합니다(관리자 권한 필요 없음)."))
        self.note.setText(f"{text}\n{tr('실행 중인 프로그램은 잠시 닫힙니다.')}")
        self.desktop.setText(tr("바탕화면에 바로가기 만들기"))
        self.autostart.setText(tr("Windows를 켤 때 자동으로 실행"))
        self.ok.setText(verb)
        self.cancel.setText(tr("취소"))

    def _on_language(self, button: QPushButton) -> None:
        set_language(button.property("key"))
        self._retranslate()

    def chosen_language(self) -> str:
        b = self._lang.checkedButton()
        return b.property("key") if b else language()

    def _set_busy(self, busy: bool) -> None:
        for w in (self.ok, self.cancel, self.desktop, self.autostart, *self._lang.buttons()):
            w.setEnabled(not busy)
        self.bar.setVisible(busy)
        if busy:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        else:
            QApplication.restoreOverrideCursor()

    def _progress(self, done: int, total: int) -> None:
        self.bar.setMaximum(total)
        self.bar.setValue(done)
        QApplication.processEvents()

    def _install(self) -> None:
        self._set_busy(True)
        try:
            result = selfinstall.install(
                selfinstall.Choices(desktop=self.desktop.isChecked(), autostart=self.autostart.isChecked(),
                                    language=self.chosen_language()),
                self._progress)
        except Exception as e:  # 잠긴 파일·권한 문제: 무엇이 안 됐는지 알려 주고 창은 닫지 않는다
            self._set_busy(False)
            QMessageBox.warning(self, APP_NAME, f"{tr('설치하지 못했습니다.')}\n\n{e}")
            return
        QApplication.restoreOverrideCursor()
        selfinstall.launch_installed(result.folder)
        notes = "".join(f"\n- {w}" for w in result.warnings)
        done = tr("업데이트를 마쳤습니다.") if self.updating else tr("설치를 마쳤습니다.")
        QMessageBox.information(
            self, APP_NAME,
            f"{done} {tr('{app}을 실행했습니다(작업 표시줄 트레이).').format(app=APP_NAME)}\n\n"
            + tr("내려받은 압축 파일과 푼 폴더는 이제 지워도 됩니다.")
            + (f"\n\n{tr('다만 다음은 하지 못했습니다:')}{notes}" if notes else ""))
        self.accept()


def _app() -> QApplication:
    app = QApplication.instance() or QApplication([])
    theme.force_light(app)
    app.setWindowIcon(make_icon())
    theme.load_fonts()
    return app


def run_setup_dialog() -> int:
    app = _app()
    dialog = SetupDialog()
    dialog.show()
    app.exec()
    return 0 if dialog.result() == QDialog.DialogCode.Accepted else 1


def run_uninstall() -> int:
    _app()
    answer = QMessageBox.question(
        None, f"{APP_NAME} {tr('제거')}",
        tr("{app}을 이 PC에서 제거할까요?\n설정도 함께 지웁니다(만든 결과 파일·캡처는 그대로 남습니다).").format(app=APP_NAME))
    if answer != QMessageBox.StandardButton.Yes:
        return 1
    selfinstall.uninstall()
    QMessageBox.information(None, APP_NAME, tr("{app}을 제거했습니다.").format(app=APP_NAME))
    selfinstall.remove_after_exit()  # 안내를 닫은 뒤: 이 프로세스가 끝나면 프로그램 폴더를 지운다
    return 0
