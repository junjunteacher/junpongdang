from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
from PIL import Image

from ..i18n import tr
from . import ConversionError
from .formats import TARGETS
from .image import encode, frame_count, load_image
from .naming import output_path, unique_dir, write_atomic

A4 = (595.0, 842.0)  # pt


def open_pdf(path: Path) -> fitz.Document:
    try:
        doc = fitz.open(path)
    except Exception as e:
        raise ConversionError(tr("PDF를 열 수 없습니다: {name}").format(name=path.name)) from e
    if doc.needs_pass:
        doc.close()
        raise ConversionError(tr("암호가 걸린 PDF는 처리할 수 없습니다: {name}").format(name=path.name))
    return doc


def _image_stream(path: Path, frame: int = 0) -> tuple[bytes, tuple[int, int]]:
    """PDF에 넣을 이미지 바이트. JPEG 원본은 재인코딩 없이, 나머지는 무손실 PNG로 넣는다."""
    img = load_image(path, frame)
    is_jpeg = path.suffix.lower() in (".jpg", ".jpeg")
    if is_jpeg:
        with Image.open(path) as raw:
            unrotated = raw.size == img.size and raw.getexif().get(0x0112, 1) == 1
            plain_mode = raw.mode in ("RGB", "L")
        if unrotated and plain_mode:
            return path.read_bytes(), img.size
        return encode(img, "JPEG", quality=95), img.size
    return encode(img, "PNG"), img.size


def images_to_pdf(paths: list[Path], out: Path) -> Path:
    """이미지들을 A4 페이지(방향 자동)에 꽉 맞춰 한 PDF로 만든다."""
    doc = fitz.open()
    try:
        # 여러 장이 든 TIFF(팩스·스캔)는 모든 장을 쪽으로 넣는다(GIF 애니메이션은 첫 장면만)
        pages = [(p, f) for p in paths
                 for f in range(frame_count(p) if p.suffix.lower() in (".tif", ".tiff") else 1)]
        for p, f in pages:
            data, (w, h) = _image_stream(p, f)
            pw, ph = A4 if h >= w else (A4[1], A4[0])
            page = doc.new_page(width=pw, height=ph)
            scale = min(pw / w, ph / h)
            iw, ih = w * scale, h * scale
            x, y = (pw - iw) / 2, (ph - ih) / 2
            page.insert_image(fitz.Rect(x, y, x + iw, y + ih), stream=data)
        write_atomic(out, doc.tobytes(garbage=3, deflate=True))
    finally:
        doc.close()
    return out


def _add_image_page(doc: fitz.Document, p: Path, frame: int) -> None:
    data, (w, h) = _image_stream(p, frame)
    pw, ph = A4 if h >= w else (A4[1], A4[0])
    page = doc.new_page(width=pw, height=ph)
    scale = min(pw / w, ph / h)
    iw, ih = w * scale, h * scale
    x, y = (pw - iw) / 2, (ph - ih) / 2
    page.insert_image(fitz.Rect(x, y, x + iw, y + ih), stream=data)


def merge_to_pdf(paths: list[Path], out: Path) -> Path:
    """PDF와 이미지를 놓은 순서대로 한 PDF로 합친다(준퐁당). PDF는 쪽을 그대로 옮기고, 이미지는 A4 쪽으로 넣는다."""
    doc = fitz.open()
    try:
        for p in paths:
            if p.suffix.lower() == ".pdf":
                src = open_pdf(p)
                try:
                    doc.insert_pdf(src)
                finally:
                    src.close()
                continue
            frames = frame_count(p) if p.suffix.lower() in (".tif", ".tiff") else 1
            for f in range(frames):
                _add_image_page(doc, p, f)
        if doc.page_count == 0:
            raise ConversionError(tr("합칠 쪽이 없습니다"))
        write_atomic(out, doc.tobytes(garbage=3, deflate=True))
    finally:
        doc.close()
    return out


def pdf_to_images(src: Path, target: str, *, dpi: int = 200, quality: int = 92,
                  out_dir: Path | None = None, name_from: Path | None = None) -> list[Path]:
    """PDF 각 페이지를 이미지로. 1페이지면 원본 옆에, 여러 페이지면 `이름_pages` 폴더에 저장.

    name_from: 결과 이름과 위치의 기준 파일(HWP를 임시 PDF로 거쳐 올 때 원래 HWP 경로).
    """
    ext, fmt = TARGETS[target]
    base = name_from or src
    doc = open_pdf(src)
    try:
        n = doc.page_count
        if n == 0:
            raise ConversionError(tr("페이지가 없는 문서입니다: {name}").format(name=base.name))
        if n == 1:
            targets = [output_path(base, "converted", ext, out_dir)]
        else:
            folder = unique_dir((out_dir or base.parent) / f"{base.stem}_pages")
            folder.mkdir(parents=True)
            width = max(3, len(str(n)))
            targets = [folder / f"{base.stem}_p{i + 1:0{width}d}{ext}" for i in range(n)]
        for page, out in zip(doc, targets):
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            mode = "L" if pix.n == 1 else "RGB"
            img = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
            write_atomic(out, encode(img, fmt, quality=quality))
        return targets
    finally:
        doc.close()
