"""준퐁당: 파일을 끌다가 Q — 문서·이미지 변환, PDF 편집·합치기, ZIP 묶기·풀기, 화면 녹화·캡처, 영상 자르기, 영상 받기(유튜브·스레드), 영상 용량 줄이기, 한글 문서 합치기·나누기·일괄 바꾸기를 하는 Windows 앱.

이수훈 님의 Plopp(AGPL-3.0)을 바탕으로 junjunT가 만든 파생 앱이다(brand.py).
"""

from .brand import AUTHOR, AUTHOR_EMAIL, BRAND_LINE, COPYRIGHT  # noqa: F401
from .brand import current as _current_brand

BRAND = _current_brand()
APP_NAME = BRAND.app_name   # 화면에 보이는 이름: 준퐁당
APP_ID = BRAND.app_id       # exe·설치 폴더·설정 폴더·레지스트리·뮤텍스 이름: JunPongdang (영문)
LEGACY_APP_NAMES = BRAND.legacy_names  # 이전 이름: 설정 이어받기·자동 실행 정리에 사용
# 한글 자동화 보안 모듈의 등록값 이름(HKCU\Software\HNC\HwpAutomation\Modules). 앱마다 따로 쓴다
HWP_MODULE_NAME = f"{APP_ID}_FilePathChecker"
__version__ = "1.3.0"
