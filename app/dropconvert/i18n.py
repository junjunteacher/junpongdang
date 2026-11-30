"""화면 언어: 한국어(ko) / English(en) 두 가지.

코드 안의 화면 글자는 한국어로 쓰고 tr("한국어")로 감싼다. 영어로 고르면 locales/의 사전에서 찾아 바꾸고,
사전에 없으면 한국어를 그대로 보여 준다(tests/test_i18n.py가 빠진 번역을 잡는다).
언어는 설치 창에서 처음 고르고(처음 선택된 쪽은 Windows 표시 언어), 설정 창에서 바꾼다.
앱이 시작할 때 한 번 정해지며, 바꾸면 테마처럼 앱을 다시 시작해 적용한다.
이 모듈은 Qt를 불러오지 않는다(설정만 읽는 곳에서도 쓴다).
"""
from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path

LANGUAGES = {"ko": "한국어", "en": "ENGLISH"}
_KOREAN_PRIMARY_LANG = 0x12  # Windows LANGID의 기본 언어 번호(한국어)
_lang: str | None = None
_en: dict[str, str] | None = None


def windows_language() -> str:
    """Windows 표시 언어가 한국어면 ko, 아니면 en."""
    try:
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except (AttributeError, OSError):
        return "en"
    return "ko" if langid & 0x3FF == _KOREAN_PRIMARY_LANG else "en"


def _saved_language() -> str:
    from . import APP_ID, LEGACY_APP_NAMES

    base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    for name in (APP_ID, *LEGACY_APP_NAMES):
        try:
            raw = json.loads((base / name / "settings.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        lang = raw.get("language") if isinstance(raw, dict) else None
        return lang if lang in LANGUAGES else ""
    return ""


def language() -> str:
    global _lang
    if _lang is None:
        _lang = _saved_language() or windows_language()
    return _lang


def set_language(lang: str) -> None:
    """지금 프로세스의 언어를 바꾼다(설치 창이 고른 즉시 글자를 바꿀 때). 저장은 settings가 한다."""
    global _lang
    _lang = lang if lang in LANGUAGES else "en"


def _english() -> dict[str, str]:
    global _en
    if _en is None:
        from .locales import EN

        _en = EN
    return _en


def tr(text: str, context: str = "") -> str:
    """context: 같은 한국어가 화면마다 다른 영어여야 할 때(예: '{n}쪽' → 시트 이름 'Page {n}' / 쪽 수 '{n} pages').
    사전 키는 'context|한국어'이고, 없으면 한국어 키를 찾는다."""
    if language() == "ko":
        return text
    en = _english()
    if context and (hit := en.get(f"{context}|{text}")):
        return hit
    return en.get(text, text)


def is_korean() -> bool:
    return language() == "ko"
