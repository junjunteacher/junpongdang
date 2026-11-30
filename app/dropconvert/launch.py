"""JunPongdang.exe(이름만 바꾼 서명된 pythonw.exe)의 시작점: 설치 폴더 밖이면 설치, 안이면 앱.

installer/sitecustomize.py가 부른다. 반환값은 종료 코드.
"""
from __future__ import annotations

import ctypes
import logging
import sys

_MIN_WINDOWS_BUILD = 17763  # Windows 10 1809: 화면 부품(Qt 6)이 요구한다


def _windows_too_old() -> bool:
    """Qt를 불러오기 전에 Windows 기본 안내 창으로 알린다(오래된 Windows에서는 Qt 6이 아예 뜨지 않는다)."""
    if sys.getwindowsversion().build >= _MIN_WINDOWS_BUILD:
        return False
    from . import APP_NAME
    from .i18n import tr

    ctypes.windll.user32.MessageBoxW(
        None, tr("{app}는 Windows 10(1809 이상) 또는 Windows 11에서 실행됩니다.\n"
                 "Windows를 업데이트한 뒤 다시 실행해 주세요.").format(app=APP_NAME), APP_NAME, 0x30)
    return True


def run() -> int:
    from .__main__ import _report_startup_error

    if _windows_too_old():
        return 1
    try:
        from . import selfinstall

        if selfinstall.needs_install():  # 내려받아 푼 폴더에서 실행: 사용자 폴더에 설치(또는 업데이트)
            return selfinstall.run_setup()
        from .app import main

        main()
        return 0
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except BaseException:
        _report_startup_error()
        return 1
    finally:
        logging.shutdown()  # os._exit로 끝나므로 기록을 여기서 비운다
