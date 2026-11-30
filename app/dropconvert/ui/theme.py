"""디자인 토큰: 준퐁당. 테마는 화이트(기본)·블랙·크림 세 가지이고, 창·변환 메뉴·알림 모두 같은 테마를 따른다.

블랙: 검정 바탕 + 흰 글자, 주 버튼은 흰색. 화이트: 밝은 회색 바탕 + 검정 글자, 주 버튼은 검정.
두 테마 모두 포인트는 노랑 #FFB020(선·점·테두리·배지에만, 글자색으로 쓰지 않음), 글꼴은 Pretendard 하나.
특정 회사 제품을 흉내 내지 않도록 이름·로고·전용 글꼴·아이콘은 쓰지 않는다(아이콘·퐁이는 직접 그림).
글자 대비는 WCAG AA(4.5:1)를 지킨다(tests/test_brand_theme.py가 확인).
테마는 앱이 시작할 때 설정 파일에서 한 번 읽어 아래 모듈 상수로 풀어 둔다. 바꾸면 앱을 다시 시작해야 적용된다.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication

from .. import APP_ID, LEGACY_APP_NAMES

HIGHLIGHT = "#FFB020"  # 포인트 노랑: 선·점·테두리·배지에만 쓴다(글자색으로 쓰지 않음)


@dataclass(frozen=True)
class Palette:
    key: str
    dark: bool          # Qt 기본 창(확인 창 등)도 어두운 색으로 그릴지
    ink: str            # 본문 글자
    secondary: str      # 보조 글자
    disabled: str       # 쓸 수 없는 것의 글자
    hairline: str       # 가는 구분선·카드 테두리
    surface: str        # 카드
    background: str     # 창 바탕
    fill: str           # 옅은 채움(보조 버튼·도구 묶음)
    accent: str         # 주 버튼(검정 / 어둡게에서는 흰색)
    accent_hover: str
    accent_soft: str    # 고른 것의 옅은 바탕(연노랑)
    on_accent: str      # 주 버튼 위 글자
    toggle_on: str
    danger: str
    success: str
    success_soft: str
    danger_soft: str


PALETTES = {
    "black": Palette("black", True, ink="#F5F5F5", secondary="#A3A3A3", disabled="#5C5C5C", hairline="#333333",
                     surface="#222222", background="#171717", fill="#2C2C2C", accent="#F5F5F5", accent_hover="#FFFFFF",
                     accent_soft="#3A3016", on_accent="#141414", toggle_on="#FFB020", danger="#FF6B6F",
                     success="#4CD08A", success_soft="#163A26", danger_soft="#45191B"),
    "white": Palette("white", False, ink="#141414", secondary="#555555", disabled="#BDBDBD", hairline="#E3E3E3",
                     surface="#FFFFFF", background="#F7F7F7", fill="#F1F1F1", accent="#141414", accent_hover="#2E2E2E",
                     accent_soft="#FFF4D6", on_accent="#FFFFFF", toggle_on="#141414", danger="#D93036",
                     success="#2F9E6A", success_soft="#E3F6EC", danger_soft="#FFE6E3"),
    # 크림(준퐁당 추가): 따뜻한 미색 바탕 + 먹색 글자. 종이 느낌으로 오래 봐도 눈이 편하다
    "cream": Palette("cream", False, ink="#1E1A14", secondary="#6B6257", disabled="#C9C0B4", hairline="#E6DECF",
                     surface="#FFFCF5", background="#F6EFE2", fill="#EFE6D6", accent="#1E1A14", accent_hover="#3A332B",
                     accent_soft="#FFF1CC", on_accent="#FFFCF5", toggle_on="#1E1A14", danger="#C8102E",
                     success="#2F8F5B", success_soft="#E2F2E6", danger_soft="#FBE3E2"),
}
THEMES = ("black", "white", "cream")
DEFAULT_THEME = "white"  # 준퐁당 기본은 밝은 화이트(블랙·크림은 설정에서)


@dataclass(frozen=True)
class MenuColors:
    """변환 메뉴(원형) 색. 가운데 원은 두 테마 모두 검정 + 퐁이(앱 아이콘과 같은 얼굴)."""
    key: str
    disk_top: str
    disk_bottom: str
    edge: str
    track: str          # 칸이 놓이는 고리
    chip: str
    chip_edge: str
    text: str
    on_chip: str        # 가리킨 칸(점등)
    on_text: str
    label: str          # 'SHRINK SIZE' 글자
    close: str
    shadow: int         # 그림자 진하기(0~255)
    disabled_text: str


# 투명도가 있는 색은 Qt 형식 #AARRGGBB(앞 두 자리가 투명도)로 쓴다(CSS의 #RRGGBBAA와 순서가 다르다)
MENUS = {  # 테마와 같은 이름
    "black": MenuColors("black", "#1E1E1E", "#101010", "#1FFFFFFF", "#0BFFFFFF", "#262626", "#14FFFFFF", "#F2F2F2",
                        "#FFFFFF", "#141414", HIGHLIGHT, "#8A8A8A", 90, "#6A6A6A"),
    "white": MenuColors("white", "#FFFFFF", "#F6F6F6", "#14000000", "#0A000000", "#F1F1F1", "#0D000000", "#141414",
                        "#141414", "#FFFFFF", "#8A5F00", "#8A8A8A", 40, "#ADADAD"),
    "cream": MenuColors("cream", "#FFFCF5", "#F3EBDC", "#14000000", "#0A000000", "#EFE6D6", "#0D000000", "#1E1A14",
                        "#1E1A14", "#FFFCF5", "#8A5F00", "#8A8A8A", 40, "#B3A99B"),
}
HUB = "#0A0A0A"            # 메뉴 가운데 원
HUB_TEXT = "#FFFFFF"
HUB_SUB = "#A8A8A8"


def _settings_raw() -> dict:
    """설정 파일을 직접 읽는다: 이 모듈은 화면이 뜨기 전에 불리므로 settings 모듈(변환 엔진까지 불러옴)을 쓰지 않는다.
    새 이름의 설정이 아직 없으면 예전 이름(EDU_Converter 등)의 설정을 본다(settings.py와 같은 순서)."""
    base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    for name in (APP_ID, *LEGACY_APP_NAMES):
        try:
            raw = json.loads((base / name / "settings.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        return raw if isinstance(raw, dict) else {}
    return {}


def theme_from(raw: dict) -> str:
    theme = raw.get("theme")
    return theme if theme in THEMES else DEFAULT_THEME


THEME = theme_from(_settings_raw())
PALETTE = PALETTES[THEME]
MENU = MENUS[THEME]
DARK = PALETTE.dark

INK = PALETTE.ink
SECONDARY = PALETTE.secondary
DISABLED = PALETTE.disabled
HAIRLINE = PALETTE.hairline
SURFACE = PALETTE.surface
BACKGROUND = PALETTE.background
FILL = PALETTE.fill
ACCENT = PALETTE.accent
ACCENT_HOVER = PALETTE.accent_hover
ACCENT_SOFT = PALETTE.accent_soft
ON_ACCENT = PALETTE.on_accent
TOGGLE_ON = PALETTE.toggle_on
DANGER = PALETTE.danger
SUCCESS = PALETTE.success
SUCCESS_SOFT = PALETTE.success_soft
DANGER_SOFT = PALETTE.danger_soft
# 테마와 상관없이 같은 색: 퐁이 얼굴, 캡처·녹화 화면 위 안내(어떤 화면 위에서도 보이게 검정 알약)
MASCOT_INK = "#141414"
LABEL_BG = "#141414"
RECORD_RED = "#E5383B"  # 녹화 중 점·정지 버튼(흰 글자 4.5:1 이상)

RADIUS_CARD = 18
RADIUS_BUTTON = 12
TITLE_PX = 28

# ---- 글꼴 -----------------------------------------------------------------
DISPLAY_FAMILY = "Pretendard"   # 제목·버튼
TEXT_FAMILY = "Pretendard"      # 설명·본문
_FALLBACK = ["Malgun Gothic", "Segoe UI"]
_FONT_FILES = ("*.ttf", "*.otf")
_loaded = False


def _fonts_dir() -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "assets" / "fonts"
    return Path(__file__).resolve().parents[3] / "assets" / "fonts"


def load_fonts() -> None:
    """앱 시작 시 한 번: 함께 넣은 글꼴을 등록한다(설치 없이 앱 안에서만 쓴다)."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    folder = _fonts_dir()
    for pattern in _FONT_FILES:
        for f in folder.glob(pattern):
            QFontDatabase.addApplicationFont(str(f))


def ui_font(px: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """DemiBold 이상은 굵게(Bold), 나머지는 고른 굵기."""
    load_fonts()
    f = QFont()
    f.setFamilies([DISPLAY_FAMILY, *_FALLBACK])
    f.setPixelSize(px)
    f.setWeight(QFont.Weight.Bold if weight >= QFont.Weight.DemiBold else weight)
    # Pretendard는 기본 힌팅에서 작은 한글의 가로획이 사라진다(13px 이하 '그'가 'ㄱ'처럼). 전체 힌팅이면 또렷하다
    f.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    return f


def check_mark_path() -> str:
    """체크 상자 안의 ✓ 그림(주 버튼 위 글자색). 스타일시트 image:url()은 파일만 받으므로 임시 폴더에 한 번 만든다."""
    import tempfile

    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QImage, QPainter, QPen

    path = Path(tempfile.gettempdir()) / f"junpongdang_check_{THEME}.png"
    if not path.exists():
        img = QImage(36, 36, QImage.Format.Format_ARGB32)
        img.fill(0)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(ON_ACCENT), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline([QPointF(8, 19), QPointF(15, 26), QPointF(28, 10)])
        p.end()
        img.save(str(path))
    return path.as_posix()


def force_light(app: QGuiApplication) -> None:
    """Windows 다크/라이트 설정과 상관없이 고른 화면 모드의 밝기로 Qt 기본 창(확인 창 등)을 그린다.
    앱 화면은 테마 색으로 직접 칠하므로 기본 창도 같은 밝기여야 글자가 바탕에 묻히지 않는다(이름은 예전 그대로)."""
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark if DARK else Qt.ColorScheme.Light)
