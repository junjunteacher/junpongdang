"""한글·MS Office COM 자동화 공통 기반.

외부 프로그램은 숨은 확인 창 하나로 영원히 멈출 수 있다. 그래서
1. 세션마다 새 프로세스를 띄우고(DispatchEx) 그 PID를 기억한다.
2. 모든 호출에 감시 타이머를 붙여, 제한 시간을 넘기면 그 PID만 종료한다.
   (사용자가 직접 열어 둔 한글/Office 창은 건드리지 않는다)
"""
from __future__ import annotations

import ctypes
import os
import threading
from ctypes import wintypes
from pathlib import Path
from typing import Any, Callable, TypeVar

from ..i18n import tr
from . import ConversionError

T = TypeVar("T")

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_psapi = ctypes.WinDLL("psapi", use_last_error=True)
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_PROCESS_TERMINATE = 0x0001


def _image_path(pid: int) -> str:
    h = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if _kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        _kernel32.CloseHandle(h)


def _image_name(pid: int) -> str:
    return Path(_image_path(pid)).name.lower()


def _all_pids() -> list[int]:
    arr = (wintypes.DWORD * 4096)()
    needed = wintypes.DWORD()
    _psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(needed))
    return [arr[i] for i in range(needed.value // ctypes.sizeof(wintypes.DWORD)) if arr[i]]


def pids_under(folder: Path) -> set[int]:
    """그 폴더 안의 실행 파일로 돌고 있는 프로세스(설치 폴더를 바꾸기 전에 닫을 것)."""
    prefix = os.path.normcase(os.path.abspath(folder)) + os.sep
    return {pid for pid in _all_pids() if os.path.normcase(_image_path(pid)).startswith(prefix)}


def pids_of(exe_name: str) -> set[int]:
    target = exe_name.lower()
    return {pid for pid in _all_pids() if _image_name(pid) == target}


def terminate(pid: int) -> None:
    h = _kernel32.OpenProcess(_PROCESS_TERMINATE, False, pid)
    if h:
        _kernel32.TerminateProcess(h, 1)
        _kernel32.CloseHandle(h)


class _DialogAnswerer(threading.Thread):
    """우리가 띄운 프로세스에 확인 창이 뜨면 단축키(Alt+키)로 긍정 응답한다.

    메인 창은 숨겨 두므로, 그 프로세스에서 '보이는' 최상위 창은 확인 창뿐이다.
    한글의 확인 창은 WPF라 버튼 메시지가 통하지 않아 접근키(Alt+Y)를 보낸다.
    """

    def __init__(self, pids: set[int], vk: int) -> None:
        super().__init__(daemon=True)
        self.pids, self.vk = pids, vk
        self.answered = 0
        self._stop_event = threading.Event()

    def run(self) -> None:
        import win32api
        import win32con
        import win32gui
        import win32process

        last: dict[int, float] = {}

        def visit(hwnd, _):
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid in self.pids and win32gui.IsWindowVisible(hwnd):
                import time

                now = time.monotonic()
                if now - last.get(hwnd, 0) > 1.0:  # 같은 창에 연타하지 않기
                    last[hwnd] = now
                    lp = 1 | (win32api.MapVirtualKey(self.vk, 0) << 16) | (1 << 29)
                    win32api.PostMessage(hwnd, win32con.WM_SYSKEYDOWN, self.vk, lp)
                    win32api.PostMessage(hwnd, win32con.WM_SYSKEYUP, self.vk, lp | (3 << 30))
                    self.answered += 1
            return True

        while not self._stop_event.wait(0.3):
            try:
                win32gui.EnumWindows(visit, None)
            except Exception:
                pass

    def stop(self) -> None:
        self._stop_event.set()


class ComApp:
    """with 블록 하나 = 자동화 프로세스 하나. COM 객체는 만든 스레드에서만 쓴다."""

    prog_id = ""
    exe_name = ""
    display_name = ""
    timeout = 180  # 초: 문서 하나를 열고 저장하는 데 허용하는 시간
    answer_key: int | None = None  # 확인 창에 자동으로 보낼 Alt+키 (None이면 사용 안 함)

    def __init__(self) -> None:
        self.app: Any = None
        self.dead = False
        self._pids: set[int] = set()
        self._answerer: _DialogAnswerer | None = None

    def __enter__(self):
        try:
            import pythoncom
            import win32com.client
        except ImportError as e:
            raise ConversionError(tr("문서 변환 구성요소(pywin32)가 없습니다")) from e
        pythoncom.CoInitialize()
        self._pythoncom = pythoncom
        before = pids_of(self.exe_name)
        try:
            self.app = win32com.client.DispatchEx(self.prog_id)
        except Exception as e:
            pythoncom.CoUninitialize()
            raise ConversionError(tr("이 변환에는 {app}이(가) 설치되어 있어야 합니다").format(app=tr(self.display_name))) from e
        self._pids = pids_of(self.exe_name) - before
        if not self._pids:
            # 새 프로세스를 확인할 수 없으면(이미 떠 있던 프로그램이 응답한 경우) 사용자의 창을
            # 숨기거나 확인 창에 대신 답할 위험이 있으므로 진행하지 않는다
            self.app = None
            pythoncom.CoUninitialize()
            # PowerPoint처럼 창을 하나만 띄우는 프로그램은 이미 열려 있으면 새로 실행되지 않는다
            raise ConversionError(tr("{app}이(가) 이미 열려 있어 변환할 수 없습니다. "
                                     "{app} 창을 모두 닫은 뒤 다시 시도해 주세요.").format(app=tr(self.display_name)))
        if self.answer_key:
            self._answerer = _DialogAnswerer(self._pids, self.answer_key)
            self._answerer.start()
        try:
            self.call(self.setup, timeout=60)
        except ConversionError:
            self.__exit__(None, None, None)
            raise
        return self

    def setup(self) -> None:
        """하위 클래스: 창 숨기기, 경고 끄기 등."""

    def call(self, fn: Callable[[], T], timeout: float | None = None, what: str = "") -> T:
        if self.dead:
            raise ConversionError(tr("{app}이(가) 응답하지 않아 중단했습니다").format(app=tr(self.display_name)))
        timer = threading.Timer(timeout or self.timeout, self.kill)
        timer.daemon = True
        timer.start()
        try:
            return fn()
        except ConversionError:
            raise
        except Exception as e:
            if self.dead:
                raise ConversionError(
                    tr("{app}이(가) 응답하지 않아 중단했습니다{what}. 확인 창이 떠 있었거나 문서가 너무 클 수 있습니다.")
                    .format(app=tr(self.display_name), what=f": {what}" if what else "")) from e
            raise ConversionError(tr("{app} 처리 중 오류{what}: {error}").format(
                app=tr(self.display_name), what=f"({what})" if what else "", error=e)) from e
        finally:
            timer.cancel()

    def kill(self) -> None:
        self.dead = True
        for pid in self._pids:
            terminate(pid)

    def quit(self) -> None:
        self.app.Quit()

    def __exit__(self, *exc) -> None:
        if not self.dead and self.app is not None:
            try:
                self.call(self.quit, timeout=20)
            except ConversionError:
                pass
        if self._answerer:
            self._answerer.stop()
        # Quit 뒤에도 남아 있으면 정리(우리가 띄운 PID만)
        for pid in self._pids & pids_of(self.exe_name):
            terminate(pid)
        self.app = None
        self._pythoncom.CoUninitialize()


def temp_sibling(out: Path, suffix: str | None = None) -> Path:
    """결과 파일 옆의 임시 경로(같은 드라이브라 os.replace가 원자적)."""
    return out.with_name(f".{out.stem}.part{suffix or out.suffix}")


def finish(tmp: Path, out: Path) -> Path:
    if not tmp.exists() or tmp.stat().st_size == 0:
        tmp.unlink(missing_ok=True)
        raise ConversionError(tr("결과 파일이 만들어지지 않았습니다: {name}").format(name=out.name))
    os.replace(tmp, out)
    return out
