"""화질 보존 우선 압축.

원칙
1. 무손실 방법(메타데이터 제거, 저장 최적화)을 먼저 시도한다.
2. 손실 압축은 원본 대비 화질 유사도(SSIM)가 단계 기준 이상인 후보만 채택한다.
   품질 값은 min_quality 아래로 내리지 않는다.
3. PDF의 글자/벡터는 절대 이미지로 바꾸지 않는다. 고해상도 이미지만 다시 압축한다.
4. 결과가 원본보다 5% 이상 작지 않으면 원본을 유지한다.
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz
from PIL import Image

from ..i18n import tr
from . import ConversionError
from .image import encode, has_alpha, load_image
from .naming import output_path, write_atomic
from .pdf import open_pdf
from .quality import similarity

MIN_SAVING = 0.05          # 전체 파일이 이만큼 이상 줄어야 결과로 인정
PDF_IMAGE_MIN_SAVING = 0.10  # PDF 내부 이미지 하나가 이만큼 이상 줄어야 교체


@dataclass(frozen=True)
class Level:
    key: str
    label: str
    min_similarity: float
    min_quality: int
    max_long_side: int | None   # 이미지 해상도 축소 상한(None = 축소 안 함)
    pdf_trigger_dpi: int        # PDF 내부 이미지가 이 DPI를 넘으면
    pdf_target_dpi: int         # 이 DPI로 줄인다


LEVELS = {
    "high": Level("high", "고화질", 0.985, 75, None, 300, 300),
    "balanced": Level("balanced", "균형", 0.97, 75, None, 220, 200),
    "max": Level("max", "최대 압축", 0.95, 70, 2560, 170, 150),
}


@dataclass
class CompressResult:
    src: Path
    output: Path | None      # None이면 원본 유지
    before: int
    after: int
    similarity: float
    message: str = ""
    note: str = ""            # 예: 해상도를 줄였음 (유사도는 줄인 해상도 기준이므로 따로 알린다)

    @property
    def kept_original(self) -> bool:
        return self.output is None


@dataclass
class _Candidate:
    data: bytes
    similarity: float


def _search_quality(reference: Image.Image, fmt: str, level: Level, icc: bytes | None,
                    hi: int = 95) -> _Candidate | None:
    """기준 유사도를 만족하는 가장 작은 파일이 되는 품질 값을 이진 탐색한다."""
    lo, best = level.min_quality, None
    while lo <= hi:
        q = (lo + hi) // 2
        data = encode(reference, fmt, quality=q, icc=icc)
        with Image.open(io.BytesIO(data)) as decoded:
            s = similarity(reference, decoded)
        if s >= level.min_similarity:
            best = _Candidate(data, s)
            hi = q - 1
        else:
            lo = q + 1
    return best


def _png_candidates(reference: Image.Image, level: Level, icc: bytes | None) -> list[_Candidate]:
    cands = [_Candidate(encode(reference, "PNG", icc=icc), 1.0)]  # 무손실
    if reference.mode in ("RGB", "RGBA"):
        method = Image.Quantize.FASTOCTREE if has_alpha(reference) else Image.Quantize.MEDIANCUT
        quant = reference.quantize(colors=256, method=method)
        restored = quant.convert(reference.mode)
        s = similarity(reference, restored)
        if s >= level.min_similarity:
            cands.append(_Candidate(encode(quant, "PNG", icc=icc), s))
    return cands


_IMAGE_TARGET = {
    ".jpg": (".jpg", "JPEG"), ".jpeg": (".jpg", "JPEG"),
    ".png": (".png", "PNG"),
    ".webp": (".webp", "WEBP"),
    ".bmp": (".png", "PNG"), ".tif": (".png", "PNG"), ".tiff": (".png", "PNG"),
    ".heic": (".jpg", "JPEG"), ".heif": (".jpg", "JPEG"),
}


def _best_candidate(img: Image.Image, fmt: str, level: Level) -> _Candidate | None:
    """화질 기준을 만족하는 가장 작은 인코딩 결과."""
    icc = img.info.get("icc_profile")
    reference = img
    if level.max_long_side and max(img.size) > level.max_long_side:
        scale = level.max_long_side / max(img.size)
        reference = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    if fmt == "PNG":
        cands = _png_candidates(reference, level, icc)
    else:
        c = _search_quality(reference, fmt, level, icc)
        cands = [c] if c else []
    return min(cands, key=lambda c: len(c.data), default=None)


def recompress_embedded(data: bytes, ext: str, level: Level) -> tuple[bytes, float] | None:
    """문서 안에 든 그림 하나를 같은 형식으로 다시 압축. 10% 이상 줄지 않으면 None."""
    fmt = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}.get(ext.lower())
    if fmt is None or len(data) < 20_000:
        return None
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            img = im.copy()
    except Exception:
        return None
    if img.mode in ("CMYK", "I", "F", "I;16") or img.width * img.height < 200 * 200:
        return None  # 색 변화 위험이 있거나 너무 작은 그림은 그대로
    best = _best_candidate(img, fmt, level)
    if best is None or len(best.data) > len(data) * (1 - PDF_IMAGE_MIN_SAVING):
        return None
    return best.data, best.similarity


def compress_image(src: Path, level: Level, out_dir: Path | None = None) -> CompressResult:
    ext = src.suffix.lower()
    if ext not in _IMAGE_TARGET:
        raise ConversionError(tr("이 형식은 용량 줄이기를 지원하지 않습니다: {name}").format(name=src.name))
    out_ext, fmt = _IMAGE_TARGET[ext]
    before = src.stat().st_size
    img = load_image(src)
    if getattr(img, "n_frames_original", 1) > 1:
        raise ConversionError(tr("여러 장이 든 이미지는 용량 줄이기를 지원하지 않습니다: {name}").format(name=src.name))
    best = _best_candidate(img, fmt, level)
    resized = bool(level.max_long_side and max(img.size) > level.max_long_side)
    if best is None or len(best.data) > before * (1 - MIN_SAVING):
        return CompressResult(src, None, before, before, 1.0,
                              tr("이미 최적화된 파일이라 화질을 지키며 더 줄일 수 없습니다"))
    out = output_path(src, "compressed", out_ext, out_dir)
    write_atomic(out, best.data)
    note = tr("긴 변을 {px}px로 줄임").format(px=level.max_long_side) if resized else ""
    return CompressResult(src, out, before, len(best.data), best.similarity, note=note)


# ---------------------------------------------------------------- PDF

def _effective_dpi(doc: fitz.Document, xref: int, width: int, height: int) -> float | None:
    dpi = None
    for page in doc:
        for rect in page.get_image_rects(xref):
            if rect.width <= 0 or rect.height <= 0:
                continue
            d = max(width / (rect.width / 72), height / (rect.height / 72))
            dpi = d if dpi is None else max(dpi, d)
    return dpi


def _pixmap_to_pil(pix: fitz.Pixmap) -> Image.Image:
    mode = "L" if pix.n == 1 else "RGB"
    return Image.frombytes(mode, (pix.width, pix.height), pix.samples)


def _recompress_pdf_image(doc: fitz.Document, xref: int, level: Level) -> tuple[bytes, float, bool] | None:
    info = doc.extract_image(xref)
    if not info or info.get("ext") in ("jbig2", "jb2"):
        return None
    w, h, orig_len = info["width"], info["height"], len(info["image"])
    if w * h < 200 * 200:
        return None
    dpi = _effective_dpi(doc, xref, w, h)
    if dpi is None:
        return None
    pix = fitz.Pixmap(doc, xref)
    if pix.alpha or pix.n - pix.alpha not in (1, 3):
        return None  # CMYK/특수 색공간/알파는 색 변화 위험이 있어 건드리지 않음
    original = _pixmap_to_pil(pix)

    reference, resized = original, False
    if dpi > level.pdf_trigger_dpi:
        scale = level.pdf_target_dpi / dpi
        reference = original.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
        resized = True

    cands = []
    jpeg = _search_quality(reference, "JPEG", level, None)
    if jpeg:
        cands.append(jpeg)
    if resized:
        cands.append(_Candidate(encode(reference, "PNG"), 1.0))
    best = min(cands, key=lambda c: len(c.data), default=None)
    if best is None or len(best.data) > orig_len * (1 - PDF_IMAGE_MIN_SAVING):
        return None
    return best.data, best.similarity, resized


def _save_pdf_bytes(doc: fitz.Document) -> bytes:
    try:
        return doc.tobytes(garbage=4, deflate=True, use_objstms=1)
    except TypeError:  # 구버전 PyMuPDF
        return doc.tobytes(garbage=4, deflate=True)


def compress_pdf(src: Path, level: Level, out_dir: Path | None = None) -> CompressResult:
    before = src.stat().st_size
    doc = open_pdf(src)
    try:
        worst = 1.0
        downscaled = 0
        done: set[int] = set()
        for page in doc:
            for item in page.get_images(full=True):
                xref, smask = item[0], item[1]
                if xref in done or smask:
                    continue
                done.add(xref)
                try:
                    result = _recompress_pdf_image(doc, xref, level)
                except Exception:
                    result = None  # 이미지 하나 실패해도 나머지는 계속
                if result:
                    data, s, resized = result
                    downscaled += resized
                    page.replace_image(xref, stream=data)
                    worst = min(worst, s)
        data = _save_pdf_bytes(doc)
    finally:
        doc.close()

    if len(data) > before * (1 - MIN_SAVING):
        return CompressResult(src, None, before, before, 1.0,
                              tr("이미 최적화된 PDF라 화질을 지키며 더 줄일 수 없습니다"))
    out = output_path(src, "compressed", ".pdf", out_dir)
    write_atomic(out, data)
    note = (tr("고해상도 그림 {count}개는 {dpi}DPI로 낮춤").format(count=downscaled, dpi=level.pdf_target_dpi)
            if downscaled else "")
    return CompressResult(src, out, before, len(data), worst, note=note)
