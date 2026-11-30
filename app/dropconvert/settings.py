from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import APP_ID, LEGACY_APP_NAMES
from . import menu_layout as layouts
from .converter.jobs import Options
from .drag_detector import TRIGGERS

# ui.theme·ui.i18n과 같은 값(그 모듈들은 Qt를 불러오므로 설정만 읽을 때 부르지 않으려고 여기 따로 적는다)
THEMES = ("black", "white", "cream")
RECENT_MAX = 12
LANGUAGES = ("", "ko", "en")  # i18n.LANGUAGES + 아직 고르지 않음
DL_FORMATS = ("mp4", "mp4_720", "best", "mp3", "m4a")  # dl_engine.FORMAT_KEYS와 같게
DL_BROWSERS = ("", "firefox", "whale", "edge", "chrome")  # dl_engine.COOKIE_BROWSERS와 같게


def _appdata() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")


def settings_path() -> Path:
    return _appdata() / APP_ID / "settings.json"


def _legacy_path() -> Path | None:
    """이름을 바꾸기 전 설정 파일(있으면). 새 설정이 없을 때 한 번 이어받는다."""
    for name in LEGACY_APP_NAMES:
        p = _appdata() / name / "settings.json"
        if p.exists():
            return p
    return None


@dataclass
class Settings:
    trigger: str = "q"
    out_dir: str = ""          # 비어 있으면 원본과 같은 폴더
    quality: int = 92          # 형식 변환 시 JPG/WEBP 품질
    pdf_dpi: int = 200         # PDF → 이미지 해상도
    merge_pdf: bool = True     # 여러 이미지를 PDF 하나로
    autostart: bool = True     # 처음 실행하면 Windows 시작 시 자동 실행으로 등록(설정에서 끌 수 있음)
    enabled: bool = True
    capture_dir: str = ""      # 화면 캡처·녹화 저장 폴더. 비어 있으면 처음 저장할 때 묻는다
    record_mic: bool = True    # 화면 녹화할 때 마이크 소리도 녹음
    record_system_audio: bool = True  # 화면 녹화할 때 컴퓨터에서 나는 소리(동영상·수업 자료 소리)도 녹음
    update_check: bool = True  # 새 버전 확인(브랜드에 확인 주소가 있을 때만 동작)
    last_update_check: float = 0.0  # 마지막으로 확인한 시각(Unix 초)
    update_notified: str = ""  # 알림을 이미 띄운 버전(같은 버전은 매일 다시 알리지 않고 트레이 메뉴에만 둔다)
    # 화면(ui.theme). 앱이 시작할 때 읽으므로 바꾸면 다시 시작해야 적용된다
    theme: str = "white"       # 테마: white(기본) / black / cream — 창·변환 메뉴 모두
    language: str = ""         # 화면 언어: ko / en(설치 창에서 고름). 비어 있으면 Windows 표시 언어(i18n)
    # 변환 메뉴 9자리(맨 아래부터 시계 방향)에 둘 칸. 빈 문자열 = 뺀 칸(menu_layout). 바로 적용된다
    menu_layout: list[str] = field(default_factory=lambda: list(layouts.DEFAULT_LAYOUT))
    # 최근 결과(준퐁당): 변환·캡처·녹화로 만든 파일 경로, 새것이 앞. 시작 창에서 바로 연다
    recent: list[str] = field(default_factory=list)
    # 영상 받기(준퐁당 1.1): 저장 폴더(비면 다운로드\준퐁당), 형식, 로그인 브라우저, 인증서 오류 무시
    dl_dir: str = ""
    dl_format: str = "mp4"
    dl_cookies: str = ""
    dl_insecure: bool = False
    # 영상 용량 줄이기(준퐁당 1.2): 방식·목표 용량·해상도·형식·그래픽 카드
    vc_mode: str = "balanced"
    vc_target_mb: float = 100.0
    vc_height: int = 0
    vc_codec: str = "h264"
    vc_fast: bool = False

    def options(self) -> Options:
        return Options(out_dir=Path(self.out_dir) if self.out_dir else None,
                       quality=self.quality, pdf_dpi=self.pdf_dpi, merge_pdf=self.merge_pdf)

    def validated(self) -> "Settings":
        if self.trigger not in TRIGGERS:
            self.trigger = "q"
        self.quality = min(100, max(60, int(self.quality)))
        self.pdf_dpi = min(600, max(72, int(self.pdf_dpi)))
        self.last_update_check = max(0.0, float(self.last_update_check))
        self.update_notified = str(self.update_notified)
        if self.theme not in THEMES:
            self.theme = "white"
        if self.language not in LANGUAGES:
            self.language = ""
        self.menu_layout = layouts.normalize(self.menu_layout)
        if self.dl_format not in DL_FORMATS:
            self.dl_format = "mp4"
        if self.dl_cookies not in DL_BROWSERS:
            self.dl_cookies = ""
        self.dl_dir = str(self.dl_dir or "")
        self.dl_insecure = bool(self.dl_insecure)
        if self.vc_mode not in ("high", "balanced", "small", "target"):
            self.vc_mode = "balanced"
        try:
            self.vc_target_mb = min(4000.0, max(1.0, float(self.vc_target_mb)))
        except (TypeError, ValueError):
            self.vc_target_mb = 100.0
        if self.vc_height not in (0, 1080, 720, 480):
            self.vc_height = 0
        if self.vc_codec not in ("h264", "hevc"):
            self.vc_codec = "h264"
        self.vc_fast = bool(self.vc_fast)
        self.recent = [str(p) for p in self.recent if isinstance(p, str) and p][:RECENT_MAX] if isinstance(self.recent, list) else []
        return self

    def remember(self, path: Path) -> None:
        """최근 결과 맨 앞에 넣는다(있던 것은 앞으로)."""
        text = str(path)
        self.recent = [text] + [p for p in self.recent if p != text]
        del self.recent[RECENT_MAX:]


def load(path: Path | None = None, portable: bool = False) -> Settings:
    """portable(무설치판)이면 사용자가 직접 켜기 전까지 자동 실행을 등록하지 않는다.
    묻지 않고 Run 레지스트리에 자신을 등록하는 동작은 백신(V3 등)이 악성코드로 오인한다."""
    s = _load(path)
    if portable and not _autostart_chosen(path):
        s.autostart = False
    return s


def _autostart_chosen(path: Path | None) -> bool:
    try:
        raw = json.loads((path or settings_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(raw, dict) and "autostart" in raw


def _load(path: Path | None) -> Settings:
    from_legacy = False
    if path is None:
        path = settings_path()
        if not path.exists() and (legacy := _legacy_path()):
            path, from_legacy = legacy, True
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    if from_legacy:
        raw.pop("autostart", None)  # 새 이름으로 설치하면 자동 실행은 새 기본값(켜짐)을 따른다
    if isinstance(raw, dict):
        raw.pop("skin", None)  # 예전 테마 5종은 없앴다: 모두 새 기본(블랙)에서 시작
    known = {f.name for f in fields(Settings)}
    try:
        return Settings(**{k: v for k, v in raw.items() if k in known}).validated()
    except (TypeError, ValueError):
        return Settings()


def save(settings: Settings, path: Path | None = None) -> None:
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
