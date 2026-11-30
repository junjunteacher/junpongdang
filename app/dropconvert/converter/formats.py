"""지원 형식과 '어떤 입력을 어떤 동작에 쓸 수 있는가' 규칙 (패널과 엔진이 함께 쓴다)."""
from __future__ import annotations

from pathlib import Path

from .office import EXCEL_EXTS, PPT_EXTS, WORD_EXTS
from .video_edit import VIDEO_EXTS

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic", ".heif", ".tif", ".tiff", ".gif"}
PDF_EXTS = {".pdf"}
HWP_EXTS = {".hwp", ".hwpx"}
ARCHIVE_EXTS = {".zip"}

# 이미지 변환 대상 형식 -> (확장자, Pillow 포맷 이름)
TARGETS = {
    "jpg": (".jpg", "JPEG"),
    "png": (".png", "PNG"),
    "webp": (".webp", "WEBP"),
    "bmp": (".bmp", "BMP"),
}

IMAGE, PDF, HWP, WORD, EXCEL, PPT, VIDEO, ARCHIVE = "image", "pdf", "hwp", "word", "excel", "ppt", "video", "archive"
ANY = "*"  # zip_pack: 어떤 파일·폴더든 받는다
DOCUMENT_KINDS = {PDF, HWP, WORD, EXCEL, PPT}   # 페이지가 있는 문서
OFFICE_KINDS = {WORD, EXCEL, PPT}


def kind(path: Path) -> str | None:
    ext = path.suffix.lower()
    for k, exts in ((IMAGE, IMAGE_EXTS), (PDF, PDF_EXTS), (HWP, HWP_EXTS),
                    (WORD, WORD_EXTS), (EXCEL, EXCEL_EXTS), (PPT, PPT_EXTS), (VIDEO, VIDEO_EXTS),
                    (ARCHIVE, ARCHIVE_EXTS)):
        if ext in exts:
            return k
    return None


def is_image(path: Path) -> bool:
    return kind(path) == IMAGE


def is_pdf(path: Path) -> bool:
    return kind(path) == PDF


def is_hwp(path: Path) -> bool:
    return kind(path) == HWP


def is_office(path: Path) -> bool:
    return kind(path) in OFFICE_KINDS


def is_archive(path: Path) -> bool:
    return kind(path) == ARCHIVE


def is_supported(path: Path) -> bool:
    return kind(path) is not None


# 동작 -> 받을 수 있는 입력 종류
ACCEPTS: dict[str, set[str]] = {
    "to_pdf": {IMAGE, HWP, WORD, EXCEL, PPT},
    "merge_pdf": {PDF, IMAGE},  # 여러 PDF(·이미지)를 한 PDF로. 둘 이상일 때만 뜬다(overlay.available_actions)
    **{f"to_{t}": {IMAGE, *DOCUMENT_KINDS} for t in TARGETS},
    "to_long_png": set(DOCUMENT_KINDS),
    "to_long_jpg": set(DOCUMENT_KINDS),
    "to_hwp": {PDF, HWP, WORD},
    # 한글 문서 편집 창(준퐁당 1.3)으로 여는 동작: 합치기(둘 이상일 때만, overlay.available_actions), 편집
    "merge_hwp": {HWP},
    "edit_hwp": {HWP},
    "to_hwpx": {PDF, HWP, WORD},
    "to_docx": {PDF, HWP},
    "to_xlsx": {PDF, HWP, WORD, PPT},
    "to_pptx": {PDF, HWP, WORD, EXCEL},
    "to_txt": set(DOCUMENT_KINDS),
    "to_html": set(DOCUMENT_KINDS),
    "edit_pdf": {PDF},  # 변환이 아니라 PDF 보기·편집 창으로 연다
    "edit_video": {VIDEO},  # 영상 자르기·붙이기 창으로 연다
    "zip_pack": {ANY},      # 어떤 파일·폴더든 ZIP 하나로 묶는다(지원 형식이 아니어도)
    "zip_unpack": {ARCHIVE},  # ZIP을 같은 이름의 폴더로 푼다
    # 영상은 변환 작업이 아니라 '영상 용량 줄이기' 창으로 연다(app.start_job, 준퐁당 1.2)
    "compress_high": {IMAGE, PDF, HWP, VIDEO},
    "compress_balanced": {IMAGE, PDF, HWP, VIDEO},
    "compress_max": {IMAGE, PDF, HWP, VIDEO},
}

# 같은 형식으로의 변환은 의미 없음
_SAME = {
    "to_jpg": {".jpg", ".jpeg"}, "to_png": {".png"}, "to_webp": {".webp"}, "to_bmp": {".bmp"},
    "to_pdf": {".pdf"}, "to_hwp": {".hwp"}, "to_hwpx": {".hwpx"}, "to_docx": {".docx"},
}


def is_same_format(path: Path, target: str) -> bool:
    action = target if target.startswith("to_") else f"to_{target}"
    return path.suffix.lower() in _SAME.get(action, set())


def can_apply(action: str, path: Path) -> bool:
    if action == "zip_pack":
        return path.exists()  # 형식을 가리지 않는다(폴더도)
    k = kind(path)
    if action.startswith("compress_") and path.suffix.lower() == ".gif":
        return False  # GIF(애니메이션)는 용량 줄이기 미지원
    return k in ACCEPTS.get(action, set()) and not is_same_format(path, action)
