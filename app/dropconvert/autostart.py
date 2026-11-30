"""Windows 시작 시 자동 실행 (HKCU Run 레지스트리, 관리자 권한 불필요)."""
from __future__ import annotations

import sys
import winreg
from pathlib import Path

from . import APP_ID, LEGACY_APP_NAMES

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
# Windows 시작 때 켜졌다는 표시: 이때는 시작 창을 띄우지 않는다. '-'로 시작하면 이름만 바꾼 pythonw가
# 자기 옵션으로 읽어 버려(installer/sitecustomize.py) '/'로 쓴다
AUTOSTART_ARG = "/autostart"


def launch_command() -> str:
    exe = Path(sys.executable)
    # 배포본의 JunPongdang.exe(이름만 바꾼 서명된 pythonw: 인자 없이 실행하면 앱이 뜬다)
    if getattr(sys, "frozen", False) or exe.stem.lower() == APP_ID.lower():
        return f'"{exe}" {AUTOSTART_ARG}'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw if pythonw.exists() else sys.executable}" -m dropconvert {AUTOSTART_ARG}'


def is_portable() -> bool:
    """무설치판(zip을 풀어 바로 실행)인지. 설치판은 exe 옆에 Inno Setup 제거 프로그램이 있다."""
    if not getattr(sys, "frozen", False):
        return False
    return not any(Path(sys.executable).parent.glob("unins*.exe"))


def set_enabled(enabled: bool, command: str | None = None) -> None:
    """command: 등록할 실행 명령(기본은 지금 실행 중인 앱). 설치할 때는 설치 위치의 exe를 넘긴다."""
    # 새 사용자 프로필에는 Run 키가 아직 없을 수 있다: 열지 말고 만든다(있으면 그대로 연다)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        for old in LEGACY_APP_NAMES:  # 이전 이름으로 등록된 자동 실행(옛 exe)은 지운다
            try:
                winreg.DeleteValue(key, old)
            except FileNotFoundError:
                pass
        if enabled:
            winreg.SetValueEx(key, APP_ID, 0, winreg.REG_SZ, command or launch_command())
        else:
            try:
                winreg.DeleteValue(key, APP_ID)
            except FileNotFoundError:
                pass
