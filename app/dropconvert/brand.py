"""앱 이름과 제작자 정보: 준퐁당(made by junjunT).

준퐁당은 이수훈 님이 AGPL-3.0으로 공개한 Plopp(https://plopp-sh.vercel.app)을 바탕으로 junjunT가 고치고 기능을 더한 파생 앱이다.
원작의 저작권 표시와 라이선스(AGPL-3.0)는 그대로 유지하고, 고친 소스도 같은 라이선스로 설치 폴더 app\\dropconvert에 함께 넣는다.

화면에 보이는 이름(APP_NAME)은 한글 '준퐁당'이고, 파일·폴더·레지스트리에 쓰는 이름(APP_ID)은 영문 'JunPongdang'이다.
(exe 이름·설치 폴더·레지스트리 키·뮤텍스에 한글이 들어가면 cmd·taskkill·일부 보안 프로그램에서 문제가 생길 수 있다.)
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Brand:
    key: str
    app_name: str                     # 화면에 보이는 이름
    app_id: str                       # exe·폴더·레지스트리·뮤텍스 이름(영문)
    legacy_names: tuple[str, ...] = ()  # 이전 이름(설정 이어받기·옛 설치판 정리). 준퐁당은 첫 판이라 없다
    # 새 버전 확인 주소(앞에서부터 차례로 시도). 비어 있으면 확인 기능 자체가 없다
    update_sources: tuple[str, ...] = ()
    # 알림을 누르면 여는 업데이트 안내. 서버 응답이 아니라 여기 고정한 주소만 연다
    update_page: str = ""


# 배포: GitHub 릴리스(junjunteacher). 릴리스 API 응답의 tag_name(v1.0.0)만 읽는다
REPO = "junjunteacher/junpongdang"
JUNPONGDANG = Brand("JUNPONGDANG", "준퐁당", "JunPongdang",
                    update_sources=(f"https://api.github.com/repos/{REPO}/releases/latest",),
                    update_page=f"https://github.com/{REPO}/releases/latest")

# 제작자·저작권 (정보 창, 설치 창, 프로그램 목록에 표시)
AUTHOR = "junjunT"
AUTHOR_EMAIL = "caoo1234@gmail.com"
BRAND_LINE = "made by junjunT"
# 원작: Plopp (이수훈, AGPL-3.0). 파생 저작물이므로 원작자 표시를 유지한다
ORIGINAL_NAME = "Plopp"
ORIGINAL_AUTHOR = "이수훈"
ORIGINAL_EMAIL = "akazhoon@gmail.com"
ORIGINAL_SITE = "https://plopp-sh.vercel.app"
# PDF 엔진 PyMuPDF와 원작이 AGPL이라 앱 전체도 AGPL-3.0으로 공개한다(소스는 설치 폴더 app\dropconvert에 들어 있다)
LICENSE_NAME = "AGPL-3.0"
COPYRIGHT = f"© 2026 {AUTHOR} · {LICENSE_NAME} 무료 배포 (원작 Plopp © 2026 {ORIGINAL_AUTHOR})"


def copyright_text() -> str:
    """화면에 보일 저작권 줄(영어판은 'free'). COPYRIGHT는 파일 정보 등 언어와 상관없는 곳에 쓴다."""
    from .i18n import tr

    return f"© 2026 {AUTHOR} · {LICENSE_NAME} {tr('무료 배포')}"


def original_text() -> str:
    """원작 표시 줄."""
    from .i18n import tr

    return tr("원작: {name} © 2026 {author} ({license})").format(name=ORIGINAL_NAME, author=ORIGINAL_AUTHOR,
                                                                   license=LICENSE_NAME)


def current() -> Brand:
    return JUNPONGDANG
