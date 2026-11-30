"""Windows 전역 마우스/키보드 훅 → DragDetector → Qt 시그널.

훅 콜백은 별도 스레드에서 빠르게 끝나야 하므로(늦으면 Windows가 훅을 해제함)
판정만 하고 UI 작업은 Qt 시그널로 메인 스레드에 넘긴다.
"""
from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

from pynput import keyboard, mouse
from PySide6.QtCore import QObject, Signal

from .drag_detector import DragDetector

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.WindowFromPoint.argtypes = [wintypes.POINT]
_user32.WindowFromPoint.restype = wintypes.HWND
_user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
_user32.GetAncestor.restype = wintypes.HWND
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_user32.GetAsyncKeyState.restype = ctypes.c_short

_GA_ROOT = 2
_VK_Q = 0x51
_VK_SHIFT, _VK_CONTROL, _VK_LMENU = 0x10, 0x11, 0xA4
_WM_KEYDOWN, _WM_SYSKEYDOWN = 0x0100, 0x0104


def root_window_class(x: int, y: int) -> str:
    hwnd = _user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    if not hwnd:
        return ""
    root = _user32.GetAncestor(hwnd, _GA_ROOT) or hwnd
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(root, buf, 256)
    return buf.value


def _pressed(vk: int) -> bool:
    return bool(_user32.GetAsyncKeyState(vk) & 0x8000)


def current_modifiers() -> frozenset[str]:
    mods = set()
    if _pressed(_VK_CONTROL):
        mods.add("ctrl")
    if _pressed(_VK_SHIFT):
        mods.add("shift")
    if _pressed(_VK_LMENU):  # 오른쪽 Alt는 한/영 키로 쓰이므로 왼쪽만
        mods.add("alt")
    return frozenset(mods)


class GlobalDragHook(QObject):
    show_requested = Signal()
    hide_requested = Signal()

    def __init__(self, trigger: str = "q") -> None:
        super().__init__()
        self._detector = DragDetector(trigger)
        self._lock = threading.Lock()
        self._mouse: mouse.Listener | None = None
        self._kb: keyboard.Listener | None = None
        self._running = False
        self.enabled = True

    def set_trigger(self, trigger: str) -> None:
        with self._lock:
            self._detector.set_trigger(trigger)
        self._sync_keyboard()

    def start(self) -> None:
        self._running = True
        self._mouse = mouse.Listener(on_click=self._on_click, on_move=self._on_move)
        self._mouse.start()
        self._sync_keyboard()

    def healthy(self) -> bool:
        """전역 마우스·키보드 감지가 살아 있는지. 보안 프로그램이 훅을 막으면 감지 스레드가 조용히 끝난다."""
        listeners = [self._mouse] + ([self._kb] if self._kb is not None else [])
        return all(lst is not None and lst.is_alive() for lst in listeners)

    def stop(self) -> None:
        self._running = False
        self._sync_keyboard()
        if self._mouse:
            self._mouse.stop()

    def _sync_keyboard(self) -> None:
        """키보드 전역 훅은 Q 트리거일 때만 건다. Ctrl+Shift·Alt는 마우스를 끄는 동안 키 상태만 읽으므로
        필요 없고, 키보드 훅은 백신이 키로거로 의심하는 가장 큰 이유라 쓰지 않을 때는 걸지 않는다."""
        want = self._running and self._detector.trigger == "q"
        if want and self._kb is None:
            self._kb = keyboard.Listener(win32_event_filter=self._kb_filter)
            self._kb.start()
        elif not want and self._kb is not None:
            self._kb.stop()
            self._kb = None

    # --- 훅 스레드 콜백 (빠르게!) ---
    def _on_click(self, x, y, button, pressed):
        if button != mouse.Button.left:
            return
        if pressed:
            cls = root_window_class(x, y) if self.enabled else ""
            with self._lock:
                self._detector.press(x, y, cls)
        else:
            with self._lock:
                was_active = self._detector.release()
            if was_active:
                self.hide_requested.emit()

    def _on_move(self, x, y):
        with self._lock:
            mods = current_modifiers() if self._detector.wants_modifiers else frozenset()
            show = self._detector.move(x, y, mods)
        if show:
            self.show_requested.emit()

    def _kb_filter(self, msg, data):
        if data.vkCode != _VK_Q:
            return True
        with self._lock:
            decision = self._detector.key_q(msg in (_WM_KEYDOWN, _WM_SYSKEYDOWN))
        if decision.show:
            self.show_requested.emit()
        if decision.suppress and self._kb is not None:
            self._kb.suppress_event()  # 예외로 동작: 이후 코드는 실행되지 않음
        return True
