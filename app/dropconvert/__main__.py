"""진입점. 시작하다 예상 못 한 오류가 나면 영어 오류 창 대신 한국어 안내를 띄우고 기록을 남긴다.

이 파일은 표준 라이브러리만 쓴다: 앱 모듈(PySide6 등)을 불러오다 실패해도 안내는 띄울 수 있어야 한다.
"""
import ctypes
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path


def _app_name() -> str:
    return "JunPongdang"  # brand.py의 APP_ID와 같다(여기서는 앱 모듈을 불러오지 않으려고 따로 적는다)


def _report_startup_error() -> None:
    name = _app_name()
    folder = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / name
    log = folder / "error.log"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as f:
            f.write(f"\n===== {datetime.now():%Y-%m-%d %H:%M:%S} (Windows {sys.getwindowsversion().build}) =====\n")
            f.write(traceback.format_exc())
    except OSError:
        log = None
    if "--selftest" in sys.argv:  # 빌드 점검 중에는 창을 띄우지 않고 실패 코드만
        return
    where = f"\n\n오류 기록: {log}" if log else ""
    ctypes.windll.user32.MessageBoxW(
        None,
        f"준퐁당({name})을 시작하지 못했습니다.\n\n"
        "프로그램 파일 일부가 없거나 손상되었을 수 있습니다. 설치 파일을 다시 실행해 주세요"
        "(설정은 그대로 남습니다).\n문제가 계속되면 아래 기록 파일을 만든 사람에게 보내 주세요." + where,
        name, 0x10)


if __name__ == "__main__":
    try:
        from dropconvert.app import main

        main()
    except SystemExit:
        raise
    except BaseException:
        _report_startup_error()
        sys.exit(1)
