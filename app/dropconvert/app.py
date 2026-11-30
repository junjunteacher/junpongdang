"""트레이 상주 앱(준퐁당): 훅 → 변환 메뉴 → 백그라운드 변환 → 알림. 클립보드 그림 저장·최근 결과도 여기서 맡는다."""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QStandardPaths, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtGui import QAction, QDesktopServices, QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox, QSystemTrayIcon

from . import APP_ID, APP_NAME, BRAND, __version__, autostart, updater
from . import settings as settings_store
from .capture import CaptureHotkey, capture_path, record_hotkey
from .recorder import elapsed_text
from .converter.jobs import ACTION_LABELS as _ACTION_LABELS, JobResult, run
from .drag_detector import TRIGGERS
from .i18n import tr
from .ui.icon import make_icon
from .ui.overlay import DropOverlay
from .ui.progress_window import ProgressWindow
from .ui import icons, theme
from .ui.settings_dialog import SettingsDialog


log = logging.getLogger(__name__)
_MUTEX = None  # 중복 실행 방지 이름표(_already_running이 잡고, 다시 시작할 때 놓는다)
HOOK_CHECK_MS = 3000  # 시작 후 이만큼 지나 감지 스레드가 살아 있는지 본다
UPDATE_FIRST_MS = 60_000             # 새 버전 첫 확인: 시작 직후 부팅·로그인 부하를 피해 1분 뒤
UPDATE_RECHECK_MS = 6 * 60 * 60_000  # 며칠씩 켜 둔 PC도 하루 한 번은 확인되게 6시간마다 '하루 지났나'를 본다


def menu_icon(name: str) -> QIcon:
    return QIcon(icons.pixmap(name, 18, theme.INK, stroke=1.8))


def tray_menu_style() -> str:
    """트레이·오른쪽 클릭 메뉴: 테마 색 카드 + 고른 줄은 옅은 채움."""
    return (f"QMenu {{ background: {theme.SURFACE}; color: {theme.INK}; border: 1px solid {theme.HAIRLINE};"
            f" border-radius: 12px; padding: 6px; }}"
            f"QMenu::item {{ padding: 9px 22px 9px 12px; border-radius: 8px; }}"
            f"QMenu::item:selected {{ background: {theme.FILL}; }}"
            f"QMenu::item:disabled {{ color: {theme.SECONDARY}; }}"
            f"QMenu::icon {{ padding-left: 10px; }}"
            f"QMenu::separator {{ height: 1px; background: {theme.HAIRLINE}; margin: 5px 10px; }}")


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return str(n)


def describe(r: JobResult) -> str:
    if r.ok and r.outputs and r.before is not None and r.after is not None:
        pct = (1 - r.after / r.before) * 100
        note = f", {r.note}" if r.note else ""
        return (f"{r.src.name}: {human_size(r.before)} → {human_size(r.after)} (−{pct:.0f}%), "
                + tr("화질 유사도 {pct}%").format(pct=f"{r.similarity * 100:.1f}") + note)
    if r.ok and r.note:
        return f"{r.message} ({r.note})"
    return r.message


def summarize(action: str, results: list[JobResult]) -> tuple[str, str, bool]:
    """(제목, 본문, 오류 여부)"""
    failed = [r for r in results if not r.ok]
    label = _ACTION_LABELS.get(action, action)
    if not results:
        return label, tr("처리할 파일이 없습니다"), True
    if len(failed) == len(results):
        title = tr("{label} 실패").format(label=label)
    elif failed:
        title = tr("{label}: {done}개 완료, {failed}개 실패").format(label=label, done=len(results) - len(failed),
                                                                  failed=len(failed))
    else:
        title = tr("{label} 완료").format(label=label)
    lines = [describe(r) for r in failed + [r for r in results if r.ok]]
    body = "\n".join(lines[:4]) + ("\n" + tr("외 {count}개").format(count=len(lines) - 4) if len(lines) > 4 else "")
    return title, body, bool(failed)


class _Signals(QObject):
    started = Signal(object)                     # job
    progress = Signal(object, int, int, object)  # job, 완료 수, 전체 수, 지금 파일 이름(None 가능)
    done = Signal(object, str, list)             # job, action, results


class _Job(QRunnable):
    def __init__(self, action: str, paths: list[Path], opts) -> None:
        super().__init__()
        self.action, self.paths, self.opts = action, paths, opts
        self.signals = _Signals()
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        self.signals.started.emit(self)
        try:
            results = run(self.paths, self.action, self.opts,
                          on_progress=lambda done, total, name: self.signals.progress.emit(self, done, total, name),
                          should_stop=self._cancel.is_set)
        except Exception as e:  # 마지막 방어선: 앱이 죽지 않도록
            results = [JobResult(None, False, tr("알 수 없는 오류: {error}").format(error=e))]
        self.signals.done.emit(self, self.action, results)


class TrayApp(QObject):
    _update_checked = Signal(object)  # 확인 스레드 → 화면 스레드 (Release 또는 None)

    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        self.settings = settings_store.load(portable=autostart.is_portable())
        self._click_url: str | None = None  # 마지막 알림을 누르면 열 주소(없으면 결과 위치를 연다)
        self._update: updater.Release | None = None  # 찾은 새 버전
        self._update_checking = False
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)  # 드롭 순서대로 하나씩 처리
        self._jobs: list[_Job] = []  # 드롭한 순서. 맨 앞이 지금 처리 중인 작업
        self._last_output: Path | None = None

        self.editor = None  # PDF 보기·편집 창(처음 열 때 만든다)
        self.video_editor = None  # 영상 자르기·붙이기 창(열 때 만들고 닫으면 지운다)
        self.home = None  # 시작 창(무엇을 할까요?)
        self.compressor = None  # 영상 용량 줄이기 창(1.2)
        self.hwp_editor = None  # 한글 문서 편집 창(1.3)
        self.downloader = None  # 영상 받기 창(처음 열 때 만든다. 닫아도 받는 중이면 숨겨 두고 계속 받는다)
        self._ipc = QLocalServer(self)  # 두 번째 실행이 넘겨준 PDF 경로를 받는다
        QLocalServer.removeServer(IPC_NAME)
        if not self._ipc.listen(IPC_NAME):  # 실패해도 앱은 동작한다('연결 프로그램'으로 연 PDF만 못 넘겨받음)
            log.warning("PDF 열기 통로를 만들지 못했습니다: %s", self._ipc.errorString())
        self._ipc.newConnection.connect(self._on_ipc)

        self.progress = ProgressWindow()
        self.progress.cancel_requested.connect(self._cancel_current)
        self.progress.open_requested.connect(self._open_last_output)

        self.overlay = DropOverlay(self.settings.menu_layout)
        self.overlay.merge_pdf = self.settings.merge_pdf
        self.overlay.dropped.connect(self.start_job)

        from .hook import GlobalDragHook  # Windows 전용 모듈

        self.hook = GlobalDragHook(self.settings.trigger)
        self.hook.enabled = self.settings.enabled
        self.hook.show_requested.connect(self.overlay.show_near_cursor)
        self.hook.hide_requested.connect(self.overlay.schedule_hide)

        self._capture = None  # 진행 중인 화면 캡처(한 번에 하나)
        self._toast = None    # 캡처 뒤 [저장] 카드
        self.capture_hotkey = CaptureHotkey()
        self.capture_hotkey.pressed.connect(self.start_capture)
        capture_key = self.capture_hotkey.register()
        from .ui.recording import RecordingController  # 녹화 부품(Qt 멀티미디어)은 녹화할 때 불러온다

        self.recording = RecordingController(self.capture_folder, lambda: self.settings.record_mic,
                                             lambda: self.settings.record_system_audio)
        self.recording.state_changed.connect(self._on_recording_state)
        self.recording.saved.connect(self._on_recording_saved)
        self.recording.failed.connect(lambda message: self.notify(tr("녹화 실패"), message, error=True))
        self.record_hotkey = record_hotkey()
        self.record_hotkey.pressed.connect(self.recording.toggle)
        self.record_hotkey.register()

        self.tray = QSystemTrayIcon(make_icon(), self)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.messageClicked.connect(self._on_message_clicked)
        self._build_menu()
        self.tray.show()
        self.hook.start()
        QTimer.singleShot(HOOK_CHECK_MS, self._check_hook)
        if BRAND.update_sources:
            self._update_checked.connect(self._on_update_checked)
            QTimer.singleShot(UPDATE_FIRST_MS, self._check_update)
            self._update_timer = QTimer(self, interval=UPDATE_RECHECK_MS)
            self._update_timer.timeout.connect(self._check_update)
            self._update_timer.start()
        if self.settings.autostart:
            # 이름·exe 위치가 바뀌었어도 자동 실행이 지금 exe를 가리키게 다시 등록(옛 이름 등록은 정리)
            try:
                autostart.set_enabled(True)
            except OSError:
                pass
        self.notify(tr("{app} 실행 중").format(app=APP_NAME),
                    tr("{trigger}로 변환 패널을 열 수 있습니다.").format(trigger=TRIGGERS[self.settings.trigger]) + "\n"
                    + (tr("{key}로 화면 일부를 캡처할 수 있습니다.").format(key=capture_key) + "\n" if capture_key else "")
                    +
                    tr("트레이 아이콘을 클릭하면 시작 창(PDF 편집·ZIP·녹화·캡처)이 열립니다."))

    def _check_hook(self) -> None:
        if not self.hook.healthy():
            log.warning("전역 마우스·키보드 감지가 멈췄습니다(보안 프로그램 차단 가능)")
            self.notify(tr("드래그 단축키를 쓸 수 없습니다"),
                        tr("보안 프로그램이 마우스·키보드 감지를 막은 것 같습니다.\n"
                           "트레이 아이콘 우클릭 > '변환 메뉴 열기 (고정)'으로 변환할 수 있습니다."), error=True)

    def _save_settings(self) -> bool:
        """설정 저장. 폴더가 막혀 있어도(OneDrive 동기화·백신 잠금 등) 앱은 계속 쓸 수 있게 알리기만 한다."""
        try:
            settings_store.save(self.settings)
            return True
        except OSError as e:
            log.warning("설정 저장 실패: %r", e)
            self.notify(tr("설정을 저장하지 못했습니다"), tr("이번 실행 동안만 적용됩니다.") + f"\n{e}", error=True)
            return False

    # ---- 메뉴 ----
    def _build_menu(self) -> None:
        menu = QMenu()
        menu.setStyleSheet(tray_menu_style())
        menu.setFont(theme.ui_font(14))
        self._status = QAction(menu)
        self._status.setEnabled(False)
        menu.addAction(self._status)
        self._update_action = QAction(menu)  # 새 버전을 찾으면 보인다(알림을 놓쳐도 여기서 받을 수 있게)
        self._update_action.triggered.connect(self._open_update)
        self._update_action.setVisible(False)
        menu.addAction(self._update_action)
        menu.addSeparator()
        self._enabled = QAction(tr("단축키 사용"), menu, checkable=True, checked=self.settings.enabled)
        self._enabled.toggled.connect(self._set_enabled)
        menu.addAction(self._enabled)
        menu.addAction(menu_icon("fmt-edit"), tr("변환 메뉴 열기 (고정)"), self.overlay.show_pinned)
        menu.addSeparator()
        key = self.capture_hotkey.label
        self._record_action = menu.addAction(menu_icon("record"), self._record_label(), self.recording.toggle)
        menu.addAction(menu_icon("camera"), f"{tr('화면 캡처')}\t{key}" if key else tr("화면 캡처"), self.start_capture)
        menu.addAction(menu_icon("clipboard"), tr("클립보드 그림을 파일로 저장"), self.save_clipboard_image)
        menu.addAction(menu_icon("download"), tr("영상 받기 (유튜브·스레드)"), self.open_downloader)
        menu.addAction(menu_icon("fmt-compress_balanced"), tr("영상 용량 줄이기"), lambda: self.open_video_compressor())
        menu.addAction(menu_icon("fmt-hangul"), tr("한글 문서 편집 (합치기·나누기·바꾸기)"), lambda: self.open_hwp_editor())
        menu.addSeparator()
        menu.addAction(menu_icon("fmt-pdf"), tr("PDF 보기·편집"), lambda: self.open_editor())
        menu.addAction(menu_icon("scissors"), tr("영상 자르기·붙이기"), lambda: self.open_video_editor([]))
        menu.addAction(menu_icon("film"), tr("진행 창 보기"), self._show_progress)
        menu.addSeparator()
        menu.addAction(menu_icon("settings"), tr("설정…"), self.open_settings)
        menu.addAction(menu_icon("info"), tr("정보"), self.open_about)
        menu.addSeparator()
        menu.addAction(tr("끝내기"), self.quit)
        self._menu = menu
        self.tray.setContextMenu(menu)
        self._refresh_status()

    def _refresh_status(self) -> None:
        state = TRIGGERS[self.settings.trigger] if self.settings.enabled else tr("단축키 꺼짐")
        self._status.setText(f"{APP_NAME} — {state}")
        self.tray.setToolTip(f"{APP_NAME}\n{state}")

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            # 변환 패널은 드래그·단축키로 여니, 아이콘 클릭은 시작 창(PDF 편집·영상 편집·녹화…)으로
            self.open_home()

    def _set_enabled(self, on: bool) -> None:
        self.settings.enabled = on
        self.hook.enabled = on
        self._save_settings()
        self._refresh_status()

    def open_about(self) -> None:
        from .ui.about_dialog import AboutDialog

        AboutDialog().exec()

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.settings)
        if not dlg.exec():
            return
        new = dlg.result_settings(self.settings)
        if new.autostart != self.settings.autostart:
            try:
                autostart.set_enabled(new.autostart)
            except OSError as e:
                QMessageBox.warning(None, APP_NAME, tr("자동 실행 설정에 실패했습니다: {error}").format(error=e))
                new.autostart = self.settings.autostart
        look_changed = (new.theme, new.language) != (self.settings.theme, self.settings.language)
        self.settings = new
        self.overlay.merge_pdf = new.merge_pdf
        self.overlay.set_layout(new.menu_layout)  # 칸 배치는 바로 적용
        self.hook.set_trigger(new.trigger)
        saved = self._save_settings()
        self._refresh_status()
        if look_changed and saved:  # 테마·언어는 시작할 때 읽으므로 다시 시작해야 적용된다
            ask = QMessageBox.question(None, APP_NAME, tr("새 테마·언어는 앱을 다시 시작하면 적용됩니다.\n지금 다시 시작할까요?"),
                                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if ask == QMessageBox.StandardButton.Yes:
                self.restart()

    def restart(self) -> None:
        """같은 방식으로 새로 띄우고 이 앱은 끈다. 진행 중인 변환이 있으면 끝난 뒤에 하라고 알린다."""
        if self._jobs or self.recording.recording:
            self.notify(tr("지금은 다시 시작할 수 없습니다"), tr("변환·녹화가 끝난 뒤 트레이 메뉴 > 종료 후 다시 실행해 주세요."),
                        error=True)
            return
        _release_single_instance()  # 새로 뜰 앱이 '이미 실행 중'으로 막히지 않게
        try:
            subprocess.Popen(_relaunch_command(), close_fds=True,
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        except OSError as e:
            log.warning("다시 시작 실패: %r", e)
            _already_running()  # 다시 잡아 둔다(이 앱은 계속 실행)
            self.notify(tr("다시 시작하지 못했습니다"), tr("트레이 메뉴 > 종료 후 다시 실행해 주세요.") + f"\n{e}", error=True)
            return
        self.quit()

    # ---- 작업 ----
    def start_job(self, action: str, paths: list) -> None:
        if action == "edit_pdf":  # 변환이 아니라 보기·편집 창으로
            pdfs = [Path(p) for p in paths if str(p).lower().endswith(".pdf")]
            self.open_editor(pdfs[0] if pdfs else None)
            return
        if action == "edit_video":  # 영상 자르기·붙이기 창으로
            self.open_video_editor([Path(p) for p in paths])
            return
        if action in ("edit_hwp", "merge_hwp"):  # 한글 문서 편집 창으로(1.3)
            self.open_hwp_editor([Path(p) for p in paths], "merge" if action == "merge_hwp" else None)
            return
        if action.startswith("compress_"):  # 영상은 '영상 용량 줄이기' 창으로, 나머지는 평소처럼
            from .converter.video_edit import is_video
            videos = [Path(p) for p in paths if is_video(Path(p))]
            if videos:
                from .converter.video_compress import ACTION_MODES
                self.open_video_compressor(videos, ACTION_MODES.get(action))
                paths = [p for p in paths if not is_video(Path(p))]
                if not paths:
                    return
        job = _Job(action, [Path(p) for p in paths], self.settings.options())
        job.setAutoDelete(False)
        # 람다가 아닌 이 객체(메인 스레드)의 메서드에 연결해야 Qt가 메인 스레드로 넘겨(queued) 실행한다.
        # 람다로 연결하면 작업 스레드에서 바로 실행되어 UI를 건드리다 앱이 죽을 수 있다.
        job.signals.started.connect(self._on_started)
        job.signals.progress.connect(self._on_progress)
        job.signals.done.connect(self._on_done)
        self._jobs.append(job)
        if len(self._jobs) > 1:  # 앞 작업이 진행 중: 대기 개수만 갱신
            self.progress.set_queued(self._queued())
        self.pool.start(job)

    def _queued(self) -> int:
        return max(0, len(self._jobs) - 1)

    def _on_started(self, job: _Job) -> None:
        self.progress.start(_ACTION_LABELS.get(job.action, job.action), self._queued())

    def _on_progress(self, job: _Job, done: int, total: int, current: str | None) -> None:
        label = _ACTION_LABELS.get(job.action, job.action)
        state = tr("{label} 중 {done}/{total}").format(label=label, done=done, total=total)
        self.tray.setToolTip(f"{APP_NAME}\n{state}")
        self.progress.update_progress(done, total, current, self._queued())

    def _on_done(self, job: _Job, action: str, results: list[JobResult]) -> None:
        if job in self._jobs:
            self._jobs.remove(job)
        if not self._jobs:
            self._refresh_status()  # 진행률 툴팁을 원래대로
        outputs = [o for r in results for o in r.outputs]
        self._last_output = outputs[0] if len(outputs) == 1 else (outputs[0].parent if outputs else None)
        self._remember(*outputs)
        title, body, error = summarize(action, results)
        self.progress.finish(title, body, error, bool(outputs), self._queued())
        if not self.progress.isVisible() or self.progress.isMinimized():
            # 진행 창을 닫았거나 내려 두었으면 알림으로 결과를 알린다
            self.notify(title, body + ("\n" + tr("(클릭하면 결과 위치 열기)") if outputs else ""), error)

    # ---- 화면 캡처: 고르면 바로 클립보드로, 원하면 [저장] ----
    def start_capture(self) -> None:
        if self._capture is not None:  # 이미 영역을 고르는 중
            return
        from .ui.capture_overlay import CaptureSession  # 필요할 때만 불러온다

        if self._toast is not None:
            self._toast.close()
        self._capture = CaptureSession()
        self._capture.captured.connect(self._on_captured)
        self._capture.failed.connect(self._on_capture_failed)
        self._capture.finished.connect(self._on_capture_finished)
        self._capture.start()

    def _on_captured(self, image, area) -> None:
        from .ui.capture_overlay import CaptureToast

        self.app.clipboard().setPixmap(image)
        self._toast = CaptureToast(image, area)
        self._toast.save_requested.connect(lambda: self.save_capture(image))
        self._toast.destroyed.connect(self._on_toast_closed)
        self._toast.show_for_a_while()

    def _on_toast_closed(self) -> None:
        self._toast = None

    def _on_capture_failed(self, message: str) -> None:
        self.notify(tr("캡처 실패"), message, error=True)

    def _on_capture_finished(self) -> None:
        self._capture = None

    def capture_folder(self, ask: bool = True) -> Path | None:
        """캡처 저장 폴더. 아직 정하지 않았으면(처음 한 번) 골라 달라고 묻고 설정에 남긴다. 고르지 않으면 None."""
        if self.settings.capture_dir:
            return Path(self.settings.capture_dir)
        if not ask:
            return None
        pictures = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        chosen = QFileDialog.getExistingDirectory(
            None, tr("캡처를 저장할 폴더를 골라 주세요 (처음 한 번만 묻습니다. 설정에서 바꿀 수 있어요)"),
            pictures or str(Path.home()))
        if not chosen:
            return None
        self.settings.capture_dir = chosen
        self._save_settings()
        return Path(chosen)

    def save_capture(self, image) -> None:
        folder = self.capture_folder()
        if folder is None:  # 폴더 고르기를 취소: 클립보드에는 그대로 남아 있다
            return
        try:
            path = capture_path(folder, datetime.now())
        except OSError as e:
            self.notify(tr("캡처 저장 실패"), tr("저장 폴더를 쓸 수 없습니다: {error}").format(error=e), error=True)
            return
        if not image.save(str(path), "PNG"):
            self.notify(tr("캡처 저장 실패"), tr("파일을 쓰지 못했습니다: {path}").format(path=path), error=True)
            return
        self._last_output = path
        self._remember(path)
        self.notify(tr("캡처 저장됨"), f"{path.name}\n" + tr("(클릭하면 저장 위치 열기)"))

    # ---- 클립보드 그림 저장(준퐁당): 카톡·웹에서 복사한 그림, Win+Shift+S로 찍은 화면을 바로 PNG 파일로 ----
    def save_clipboard_image(self) -> None:
        image = self.app.clipboard().image()
        if image.isNull():
            self.notify(tr("클립보드에 그림이 없습니다"), tr("그림을 복사한 뒤(또는 Win+Shift+S로 화면을 찍은 뒤) 다시 눌러 주세요."),
                        error=True)
            return
        folder = self.capture_folder()
        if folder is None:
            return
        try:
            path = capture_path(folder, datetime.now(), prefix=tr("붙여넣기"))
        except OSError as e:
            self.notify(tr("저장 실패"), tr("저장 폴더를 쓸 수 없습니다: {error}").format(error=e), error=True)
            return
        if not image.save(str(path), "PNG"):
            self.notify(tr("저장 실패"), tr("파일을 쓰지 못했습니다: {path}").format(path=path), error=True)
            return
        self._last_output = path
        self._remember(path)
        self.notify(tr("클립보드 그림 저장됨"), f"{path.name} ({image.width()}×{image.height()})\n" + tr("(클릭하면 저장 위치 열기)"))

    def _remember(self, *paths: Path) -> None:
        """최근 결과 목록(시작 창)에 넣고 조용히 저장한다."""
        if not paths:
            return
        for p in reversed(paths[:3]):  # 쪽마다 파일이 생기는 변환은 앞의 몇 개만
            self.settings.remember(p)
        try:
            settings_store.save(self.settings)
        except OSError as e:
            log.info("최근 결과 저장 실패: %r", e)
        if self.home is not None:
            self.home.set_recent(self.settings.recent)

    # ---- 화면 녹화: 영역 고르기 → 녹화 막대 → 저장 알림 (ui/recording.py) ----
    def _record_label(self) -> str:
        if self.recording.recording:
            return tr("녹화 끝내기")
        key = self.record_hotkey.label
        return f"{tr('화면 녹화')}\t{key}" if key else tr("화면 녹화")

    def _on_recording_state(self, _recording: bool) -> None:
        self._record_action.setText(self._record_label())

    def _on_recording_saved(self, path: Path, length_ms: int) -> None:
        self._last_output = path
        self._remember(path)
        self.notify(tr("녹화 저장됨"), f"{path.name} ({elapsed_text(length_ms)})\n" + tr("(클릭하면 저장 위치 열기)"))

    def open_editor(self, path: Path | None = None) -> None:
        from .ui.pdf_editor import PdfEditor  # 필요할 때만 불러온다

        if self.editor is None:
            self.editor = PdfEditor()
        self.editor.open_file(path)

    def open_video_editor(self, paths: list[Path] | None = None) -> None:
        from .ui.video_editor import VideoEditor  # 필요할 때만 불러온다(Qt 멀티미디어)

        if self.video_editor is None:
            self.video_editor = VideoEditor(paths or [])
            self.video_editor.destroyed.connect(self._on_video_editor_closed)
            self.video_editor.saved.connect(self._on_video_saved)
        else:
            self.video_editor.add_files(paths or [])
        self.video_editor.showNormal()
        self.video_editor.raise_()
        self.video_editor.activateWindow()

    def _on_video_editor_closed(self) -> None:
        self.video_editor = None

    def _on_video_saved(self, path: Path) -> None:
        self._last_output = path
        self._remember(path)

    def open_home(self) -> None:
        """시작 창: PDF 보기·편집 / 영상 자르기·붙이기 / 녹화·캡처·설정을 큰 버튼으로 고른다."""
        from .ui.home_window import HomeWindow

        if self.home is None:
            self.home = HomeWindow(self.capture_hotkey.label, self.record_hotkey.label, self.settings.recent)
            self.home.destroyed.connect(self._on_home_closed)
            self.home.pdf_requested.connect(lambda: self.open_editor())
            self.home.video_requested.connect(lambda: self.open_video_editor())
            # 창이 사라진 뒤에 화면을 찍도록 조금 늦게 시작한다
            self.home.record_requested.connect(lambda: QTimer.singleShot(HOME_CLOSE_MS, self.recording.toggle))
            self.home.capture_requested.connect(lambda: QTimer.singleShot(HOME_CLOSE_MS, self.start_capture))
            self.home.settings_requested.connect(self.open_settings)
            self.home.clipboard_requested.connect(self.save_clipboard_image)
            self.home.recent_requested.connect(self._open_recent)
            self.home.menu_requested.connect(self.overlay.show_pinned)
            self.home.download_requested.connect(self.open_downloader)
            self.home.compress_requested.connect(lambda: self.open_video_compressor())
            self.home.hwp_requested.connect(lambda: self.open_hwp_editor())
        self.home.show_front()

    # ---- 영상 받기(준퐁당 1.1): 유튜브·스레드·인스타그램·페이스북 → MP4·MP3 (ui/download_window.py) ----
    def open_downloader(self) -> None:
        from .ui.download_window import DownloadWindow  # 필요할 때만 불러온다

        if self.downloader is None:
            self.downloader = DownloadWindow(self.settings)
            self.downloader.downloaded.connect(self._on_downloaded)
            self.downloader.edit_requested.connect(self.open_video_editor)
            self.downloader.settings_changed.connect(self._save_settings_quietly)
            self.downloader.destroyed.connect(self._on_downloader_closed)
        self.downloader.show_front()

    # ---- 영상 용량 줄이기(준퐁당 1.2): ui/compress_window.py ----
    def open_video_compressor(self, paths: list[Path] | None = None, mode: str | None = None) -> None:
        from .ui.compress_window import CompressWindow

        if self.compressor is None:
            self.compressor = CompressWindow(self.settings)
            self.compressor.compressed.connect(self._on_compressed)
            self.compressor.settings_changed.connect(self._save_settings_quietly)
        if mode:
            self.compressor.set_mode(mode)
        if paths:
            self.compressor.add_files(paths)
        self.compressor.show_front()

    # ---- 한글 문서 편집(준퐁당 1.3): ui/hwp_editor.py ----
    def open_hwp_editor(self, paths: list[Path] | None = None, tab: str | None = None) -> None:
        from .ui.hwp_editor import HwpEditorWindow

        if self.hwp_editor is None:
            self.hwp_editor = HwpEditorWindow(self.settings)
            self.hwp_editor.produced.connect(self._on_hwp_produced)
        if tab:
            self.hwp_editor.show_tab(tab)
        elif paths:
            self.hwp_editor.show_tab("merge" if len(paths) > 1 else "split")
        if paths:
            self.hwp_editor.add_paths(paths)
        self.hwp_editor.show_front()

    def _on_hwp_produced(self, paths: list) -> None:
        files = [Path(p) for p in paths if p]
        if files:
            self._last_output = files[0]
            self._remember(*files)

    def _on_compressed(self, paths: list) -> None:
        files = [Path(p) for p in paths if p]
        if not files:
            return
        self._last_output = files[0]
        self._remember(*files)
        if self.compressor is None or not self.compressor.isVisible():
            self.notify(tr("영상 용량 줄이기 완료"), f"{files[0].name}\n" + tr("(클릭하면 저장 위치 열기)"))

    def _on_downloader_closed(self) -> None:
        self.downloader = None

    def _on_downloaded(self, paths: list) -> None:
        files = [Path(p) for p in paths]
        if not files:
            return
        self._last_output = files[0]
        self._remember(*files)
        if self.downloader is None or not self.downloader.isVisible():
            self.notify(tr("영상 받기 완료"), f"{files[0].name}\n" + tr("(클릭하면 저장 위치 열기)"))

    def _save_settings_quietly(self) -> None:
        try:
            settings_store.save(self.settings)
        except OSError as e:
            log.info("설정 저장 실패: %r", e)

    def _on_home_closed(self) -> None:
        self.home = None

    def _open_recent(self, text: str) -> None:
        """최근 결과를 탐색기에서 보여 준다(파일이면 골라서, 없어졌으면 목록에서 뺀다)."""
        target = Path(text)
        if not target.exists():
            self.settings.recent = [p for p in self.settings.recent if p != text]
            if self.home is not None:
                self.home.set_recent(self.settings.recent)
            self.notify(tr("파일이 없습니다"), tr("옮겨졌거나 지워진 것 같습니다: {name}").format(name=target.name), error=True)
            return
        self._last_output = target
        self._open_last_output()

    def _on_ipc(self) -> None:
        sock = self._ipc.nextPendingConnection()
        if sock is None:
            return

        def read():
            text = bytes(sock.readAll()).decode("utf-8", "replace").strip()
            sock.disconnectFromServer()
            if text == HOME_MESSAGE:  # 바탕화면·작업 표시줄 아이콘으로 다시 실행
                self.open_home()
            elif text.startswith(VIDEO_PREFIX):  # '연결 프로그램'으로 연 영상
                self.open_video_editor([Path(p) for p in text[len(VIDEO_PREFIX):].splitlines() if p])
            elif text:
                self.open_editor(Path(text))

        sock.readyRead.connect(read)

    def _cancel_current(self) -> None:
        if self._jobs:
            self._jobs[0].cancel()

    def _show_progress(self) -> None:
        self.progress.showNormal()
        self.progress.raise_()

    def notify(self, title: str, body: str, error: bool = False, url: str | None = None) -> None:
        """url을 주면 알림을 눌렀을 때 그 주소를 연다. 없으면 마지막 결과 위치를 연다."""
        self._click_url = url
        icon = QSystemTrayIcon.MessageIcon.Warning if error else QSystemTrayIcon.MessageIcon.Information
        self.tray.showMessage(title, body, icon, 6000)

    def _on_message_clicked(self) -> None:
        if self._click_url:
            self._open_url(self._click_url)
        else:
            self._open_last_output()

    def _open_url(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    # ---- 새 버전 확인 (EDU) ----
    def _check_update(self) -> None:
        if (self._update_checking or not self.settings.update_check
                or not updater.is_due(self.settings.last_update_check, time.time())):
            return
        self._update_checking = True
        sources, agent = BRAND.update_sources, f"{APP_ID}/{__version__}"  # 머리글은 ASCII여야 한다(한글 이름 X)
        # 변환 작업 줄(QThreadPool, 한 번에 하나)을 막지 않게 따로 띄운다. 최대 몇 초 걸리고 끝난다
        threading.Thread(target=lambda: self._update_checked.emit(updater.check(sources, agent)),
                         name="update-check", daemon=True).start()

    def _on_update_checked(self, release: updater.Release | None) -> None:
        self._update_checking = False
        self.settings.last_update_check = time.time()  # 실패해도 기록: 인터넷이 없는 PC에서 계속 다시 묻지 않게
        if release and updater.is_newer(release.version, __version__):
            self._update = release
            self._update_action.setText(tr("새 버전 {version} 받기").format(version=release.version))
            self._update_action.setVisible(True)
            if self.settings.update_notified != release.version:
                self.settings.update_notified = release.version
                self.notify(tr("{app} 새 버전 {version}").format(app=APP_NAME, version=release.version),
                            tr("지금 쓰는 버전은 {version}입니다.").format(version=__version__) + "\n"
                            + tr("이 알림을 누르면 업데이트 방법 안내가 열립니다. "
                                 "받은 zip의 exe를 실행하면 설정은 그대로 두고 업데이트됩니다."),
                            url=BRAND.update_page)
        try:  # 조용히 저장: 업데이트 확인 때문에 '설정 저장 실패' 알림을 띄우지 않는다
            settings_store.save(self.settings)
        except OSError as e:
            log.info("업데이트 확인 시각 저장 실패: %r", e)

    def _open_update(self) -> None:
        if self._update:
            self._open_url(BRAND.update_page)

    def _open_last_output(self) -> None:
        target = self._last_output
        if not target or not target.exists():
            return
        if target.is_file():
            subprocess.Popen(["explorer", "/select,", str(target)])
        else:
            os.startfile(target)

    def quit(self) -> None:
        self.recording.stop(then=self._quit_now)  # 녹화 중이면 저장을 마친 뒤 끈다

    def _quit_now(self) -> None:
        if self.downloader is not None:
            self.downloader.shutdown()
        if self.compressor is not None:
            self.compressor.shutdown()  # 받는 중인 yt-dlp를 끝낸다(남아 돌지 않게)
        self.hook.stop()
        self.capture_hotkey.unregister()
        self.record_hotkey.unregister()
        self.tray.hide()
        self.app.quit()


def _already_running() -> bool:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    global _MUTEX  # 프로세스가 끝날 때까지 핸들 유지
    _MUTEX = kernel32.CreateMutexW(None, False, f"Local\\{APP_ID}SingleInstance")
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


def _release_single_instance() -> None:
    global _MUTEX
    if _MUTEX:
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(_MUTEX))
        _MUTEX = None


def _relaunch_command() -> list[str]:
    """지금과 같은 방식의 실행 명령. 설치판은 JunPongdang.exe(이름만 바꾼 pythonw.exe)를 인자 없이 실행하면
    app\\sitecustomize.py가 앱을 띄운다. 개발 중(python.exe·pythonw.exe)에는 -m dropconvert."""
    exe = Path(sys.executable)
    if exe.stem.lower() in ("python", "pythonw"):
        return [str(exe), "-m", "dropconvert"]
    return [str(exe)]


def _session_id() -> int:
    """같은 PC에 여러 사용자가 로그인해 있어도(빠른 사용자 전환) 서로의 PDF 열기 통로가 겹치지 않게."""
    sid = ctypes.c_ulong(0)
    ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid))
    return sid.value


IPC_NAME = f"{APP_ID}_open_{_session_id()}"
HOME_MESSAGE = "home"         # 두 번째 실행이 보내는 '시작 창을 띄워 달라'
VIDEO_PREFIX = "video\n"      # 뒤에 영상 경로를 한 줄씩
HOME_CLOSE_MS = 250            # 시작 창이 닫히고 화면에서 사라질 때까지 기다리는 시간


def _pdf_argument() -> Path | None:
    """'연결 프로그램'이나 명령줄로 넘어온 PDF 경로."""
    for arg in sys.argv[1:]:
        p = Path(arg)
        if p.suffix.lower() == ".pdf" and p.exists():
            return p.resolve()
    return None


def _video_arguments() -> list[Path]:
    """'연결 프로그램'이나 명령줄로 넘어온 영상 경로들."""
    from .converter.video_edit import is_video

    return [Path(a).resolve() for a in sys.argv[1:] if is_video(Path(a)) and Path(a).exists()]


def _send_to_running(message: Path | str) -> bool:
    sock = QLocalSocket()
    sock.connectToServer(IPC_NAME)
    if not sock.waitForConnected(1500):
        return False
    sock.write(str(message).encode("utf-8"))
    sock.waitForBytesWritten(1500)
    sock.disconnectFromServer()
    return True


LOG_BYTES = 1_000_000  # 기록 파일 하나의 크기 한도(넘으면 하나만 남기고 새로 쓴다)


def _setup_log() -> None:
    """다른 PC에서 생긴 문제를 찾을 수 있게 경고 이상을 %LOCALAPPDATA%\\<앱>\\app.log 에 남긴다(실패해도 앱은 실행)."""
    from logging.handlers import RotatingFileHandler

    folder = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / APP_ID
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(folder / "app.log", maxBytes=LOG_BYTES, backupCount=1, encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.WARNING, handlers=[handler])


def main() -> None:
    if sys.platform != "win32":
        sys.exit(tr("{app}는 Windows 전용입니다.").format(app=APP_NAME))
    if "--selftest" in sys.argv:
        from .selftest import run as selftest

        sys.exit(selftest())
    if "--uninstall" in sys.argv:  # 프로그램 목록의 '제거'(GW 배포본: selfinstall이 등록)
        from .ui.setup_dialog import run_uninstall

        sys.exit(run_uninstall())
    _setup_log()
    # 작업 표시줄이 이 앱을 python.exe와 섞지 않고 자기 아이콘·진행 막대로 묶어 보이게 한다
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (AttributeError, OSError):
        pass
    app = QApplication(sys.argv)
    theme.force_light(app)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(make_icon())
    pdf, videos = _pdf_argument(), _video_arguments()
    autostarted = autostart.AUTOSTART_ARG in sys.argv[1:]
    if _already_running():
        if autostarted:
            return  # 이미 켜져 있다(로그인 때 두 번 불린 경우)
        message = pdf or (VIDEO_PREFIX + "\n".join(map(str, videos)) if videos else HOME_MESSAGE)
        if _send_to_running(message):
            return  # 이미 켜진 앱이 편집기·시작 창으로 연다
        QMessageBox.information(None, APP_NAME,
                                tr("{app}가 이미 실행 중입니다. 작업 표시줄 트레이를 확인하세요.").format(app=APP_NAME))
        return
    if not QSystemTrayIcon.isSystemTrayAvailable():
        QMessageBox.critical(None, APP_NAME, tr("시스템 트레이를 사용할 수 없습니다."))
        return
    tray = TrayApp(app)
    if pdf:
        tray.open_editor(pdf)
    elif videos:
        tray.open_video_editor(videos)
    elif not autostarted:  # 바탕화면·시작 메뉴 아이콘으로 켰으면 무엇을 할지 묻는다
        tray.open_home()
    sys.exit(app.exec())
