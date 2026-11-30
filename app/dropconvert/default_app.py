"""PDF 기본 앱 정하기·해제 (설정 창의 'PDF 기본 앱').

Windows 10·11은 프로그램이 스스로 기본 앱이 되지 못하게 막는다(사용자 선택 값을 보호).
그래서 [정하기]는 이 앱을 '기본 앱' 목록에 올린 뒤 Windows 설정의 이 앱 화면을 열어, 사용자가 '기본값으로 설정'을
한 번 누르게 한다. [해제]는 PDF 연결 등록을 지워 Windows가 원래 프로그램(보통 Edge)으로 되돌리게 한다.
"""
from __future__ import annotations

import os
import sys
from urllib.parse import quote

from . import APP_ID, selfinstall

PROGID = f"{APP_ID}.pdf"
_FILE_EXTS = r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.pdf"
_SETTINGS_FOR_APP = "ms-settings:defaultapps?registeredAppUser={}"   # Windows 11: 이 앱의 기본 앱 화면
_SETTINGS = "ms-settings:defaultapps"                                 # Windows 10: 기본 앱 화면
_WIN11_BUILD = 22000


def current_progid() -> str | None:
    """지금 PDF를 열 때 Windows가 쓰는 프로그램(사용자가 고른 값).
    Windows 11 24H2부터는 UserChoiceLatest\\ProgId 아래에, 그 전에는 UserChoice에 둔다."""
    for key in ("UserChoiceLatest\\ProgId", "UserChoiceLatest", "UserChoice"):
        progid = selfinstall._read_value(f"{_FILE_EXTS}\\{key}", "ProgId")
        if progid:
            return progid
    return None


def is_default() -> bool:
    return current_progid() == PROGID


def can_change() -> bool:
    """설치한 앱에서만(압축을 푼 폴더·개발 중에는 등록할 실행 파일 위치가 없다)."""
    return selfinstall.is_installed()


def settings_uri() -> str:
    if sys.getwindowsversion().build >= _WIN11_BUILD:
        return _SETTINGS_FOR_APP.format(quote(APP_ID))
    return _SETTINGS


def make_default() -> None:
    """이 앱을 기본 앱 목록에 올리고 Windows 설정을 연다. 마지막 '기본값으로 설정'은 사용자가 누른다."""
    selfinstall.register_pdf_handler(selfinstall.install_dir())
    os.startfile(settings_uri())


def remove_default() -> None:
    """PDF 연결을 지운다(이 앱이 기본이었으면 Windows가 원래 프로그램으로 되돌린다). [정하기]로 다시 등록된다."""
    selfinstall.forget_pdf_handler()
