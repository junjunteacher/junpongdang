"""Windows 작업 표시줄 버튼의 진행 막대 (ITaskbarList3).

pywin32에는 이 인터페이스가 없어 ctypes로 COM vtable을 직접 호출한다.
메인(UI) 스레드에서만 사용한다. 실패해도 앱 동작에는 영향이 없도록 조용히 무시한다.
"""
from __future__ import annotations

import ctypes
import uuid
from ctypes import HRESULT, POINTER, c_int, c_ulonglong, c_void_p, wintypes

_CLSID_TaskbarList = uuid.UUID("56FDF344-FD6D-11d0-958A-006097C9A090")
_IID_ITaskbarList3 = uuid.UUID("EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF")
_CLSCTX_INPROC_SERVER = 1

# TBPFLAG
NONE, INDETERMINATE, NORMAL, ERROR, PAUSED = 0, 0x1, 0x2, 0x4, 0x8

# vtable 순서: IUnknown(0-2), ITaskbarList(3 HrInit, 4-7), ITaskbarList2(8), ITaskbarList3(9 SetProgressValue, 10 SetProgressState)
_HR_INIT, _SET_VALUE, _SET_STATE = 3, 9, 10


class _GUID(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]

    @classmethod
    def of(cls, u: uuid.UUID) -> "_GUID":
        g = cls()
        ctypes.memmove(g.bytes, u.bytes_le, 16)
        return g


def _method(ptr: c_void_p, index: int, *argtypes):
    vtable = ctypes.cast(ptr, POINTER(POINTER(c_void_p))).contents
    return ctypes.WINFUNCTYPE(HRESULT, c_void_p, *argtypes)(vtable[index])


class TaskbarProgress:
    def __init__(self) -> None:
        self._ptr = c_void_p()
        try:
            ole32 = ctypes.OleDLL("ole32")
            ole32.CoCreateInstance(ctypes.byref(_GUID.of(_CLSID_TaskbarList)), None, _CLSCTX_INPROC_SERVER,
                                   ctypes.byref(_GUID.of(_IID_ITaskbarList3)), ctypes.byref(self._ptr))
            _method(self._ptr, _HR_INIT)(self._ptr)
        except OSError:
            self._ptr = c_void_p()

    @property
    def available(self) -> bool:
        return bool(self._ptr)

    def set_state(self, hwnd: int, state: int) -> None:
        if self._ptr:
            try:
                _method(self._ptr, _SET_STATE, wintypes.HWND, c_int)(self._ptr, hwnd, state)
            except OSError:
                pass

    def set_value(self, hwnd: int, done: int, total: int) -> None:
        if self._ptr and total > 0:
            try:
                _method(self._ptr, _SET_VALUE, wintypes.HWND, c_ulonglong, c_ulonglong)(
                    self._ptr, hwnd, max(0, done), total)
            except OSError:
                pass

    # Release는 일부러 하지 않는다: 앱 수명 동안 하나만 쓰고, 종료 시점(__del__)에는 COM이 이미
    # 정리되어 있어 Release 호출이 프로세스를 죽인다(segfault). 프로세스가 끝나면 OS가 회수한다.
