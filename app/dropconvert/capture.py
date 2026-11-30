"""화면 영역 캡처: 전역 단축키와 좌표·파일 이름 계산.

단축키는 Windows RegisterHotKey로 등록한다(드래그 훅과 달리 항상 켜져 있어야 한다).
등록한 조합은 모든 앱에서 가로채므로, 왼손 한 손으로 누를 수 있으면서 일반 프로그램이 쓰지 않는 Alt+`(숫자 1 왼쪽 키)를 쓴다.
피한 조합: Ctrl+`(Excel 수식 표시·VS Code 터미널), Ctrl+Q(Word 단락 서식 지우기·Excel 빠른 분석),
Shift+Q(대문자 Q 입력), Ctrl+Shift+A(크롬 탭 검색), Ctrl+Alt+A(카카오톡 캡처), Win+Shift+S(Windows 캡처 도구).
Alt+`를 다른 프로그램이 먼저 등록해 두었으면 Shift+PrtSc(Windows가 비워 둔 PrtSc 조합)로 대신한다.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

_MOD_ALT, _MOD_CONTROL, _MOD_SHIFT, _MOD_NOREPEAT = 0x0001, 0x0002, 0x0004, 0x4000
_VK_BACKTICK, _VK_SNAPSHOT = 0xC0, 0x2C  # ` 키, PrtSc
_WM_HOTKEY = 0x0312
_HOTKEY_ID = 0xC0DE
_RECORD_HOTKEY_ID = 0xC0DF
# 앞에서부터 시도: 다른 프로그램이 먼저 등록해 두었으면 다음 조합으로
HOTKEY_CHOICES = [("Alt+`", _MOD_ALT, _VK_BACKTICK), ("Shift+PrtSc", _MOD_SHIFT, _VK_SNAPSHOT)]
# 화면 녹화: 캡처 단축키에 Shift만 더한 짝. 막혀 있으면 Ctrl+Shift+PrtSc
RECORD_HOTKEY_CHOICES = [("Alt+Shift+`", _MOD_ALT | _MOD_SHIFT, _VK_BACKTICK),
                         ("Ctrl+Shift+PrtSc", _MOD_CONTROL | _MOD_SHIFT, _VK_SNAPSHOT)]


def to_pixel_rect(rect: tuple[int, int, int, int], logical: tuple[int, int],
                  pixels: tuple[int, int]) -> tuple[int, int, int, int]:
    """화면 위 논리 좌표(x, y, 너비, 높이)를 찍은 이미지의 실제 픽셀 좌표로. 화면 밖은 잘라낸다."""
    sx, sy = pixels[0] / logical[0], pixels[1] / logical[1]
    x, y, w, h = rect
    left, top = max(0, round(x * sx)), max(0, round(y * sy))
    right, bottom = min(pixels[0], round((x + w) * sx)), min(pixels[1], round((y + h) * sy))
    return left, top, max(0, right - left), max(0, bottom - top)


def capture_path(folder: Path, now: datetime, prefix: str = "캡처") -> Path:
    """`캡처_날짜_시각.png`. 같은 이름이 있으면 ` (2)`, ` (3)`… 을 붙인다. prefix로 다른 이름(붙여넣기 등)도 만든다."""
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{prefix}_{now:%Y-%m-%d_%H%M%S}"
    path, n = folder / f"{stem}.png", 2
    while path.exists():
        path, n = folder / f"{stem} ({n}).png", n + 1
    return path


class CaptureHotkey(QWidget):
    """보이지 않는 창 하나로 전역 단축키를 받는다. WM_HOTKEY는 등록한 창으로 온다."""

    pressed = Signal()

    def __init__(self, choices: list[tuple[str, int, int]] | None = None, hotkey_id: int = _HOTKEY_ID) -> None:
        super().__init__()
        self._choices = choices or HOTKEY_CHOICES
        self._id = hotkey_id
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.label: str | None = None  # 실제로 등록된 조합. 모두 실패하면 None

    def _hwnd(self) -> wintypes.HWND:
        return wintypes.HWND(int(self.winId()))

    def register(self) -> str | None:
        """등록한 조합 이름. 후보가 모두 다른 프로그램에 잡혀 있으면 None."""
        if self.label is None:
            for label, mods, vk in self._choices:
                if self._user32.RegisterHotKey(self._hwnd(), self._id, mods | _MOD_NOREPEAT, vk):
                    self.label = label
                    break
        return self.label

    def unregister(self) -> None:
        if self.label is not None:
            self._user32.UnregisterHotKey(self._hwnd(), self._id)
            self.label = None

    def nativeEvent(self, event_type, message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == _WM_HOTKEY and msg.wParam == self._id:
            self.pressed.emit()
            return True, 0
        return super().nativeEvent(event_type, message)


def record_hotkey() -> CaptureHotkey:
    """화면 녹화 단축키(캡처와 다른 번호로 따로 등록)."""
    return CaptureHotkey(RECORD_HOTKEY_CHOICES, _RECORD_HOTKEY_ID)
