"""PDF를 기준으로 한 내보내기: 텍스트, HTML, 긴 이미지 한 장, 표 추출, 페이지 이미지.

한글·Office 문서는 먼저 각 프로그램으로 PDF를 만든 뒤 이 함수들을 쓴다.
"""
from __future__ import annotations

import html
from pathlib import Path

from PIL import Image

from ..i18n import tr
from . import ConversionError
from .image import encode
from .naming import unique_path, write_atomic
from .pdf import open_pdf

LONG_IMAGE_MAX_PIXELS = 120_000_000  # 긴 이미지 한 장의 상한(메모리 보호)


def pdf_to_text(pdf: Path, out: Path) -> Path:
    doc = open_pdf(pdf)
    try:
        pages = [page.get_text("text", sort=True).rstrip() for page in doc]
    finally:
        doc.close()
    if not any(pages):
        raise ConversionError(tr("글자를 찾지 못했습니다. 스캔한 그림 문서일 수 있습니다."))
    text = "\n\n\f".join(pages) + "\n"
    return write_atomic(out, text.encode("utf-8-sig"))  # BOM: 메모장·Excel에서 한글이 안 깨지게


def pdf_to_html(pdf: Path, out: Path, title: str) -> Path:
    doc = open_pdf(pdf)
    try:
        bodies = [page.get_text("xhtml") for page in doc]
    finally:
        doc.close()
    sep = '\n<hr class="page-break">\n'
    page = (
        "<!doctype html>\n<html lang=\"ko\"><head><meta charset=\"utf-8\">"
        f"<title>{html.escape(title)}</title>"
        "<style>body{max-width:860px;margin:2rem auto;padding:0 1rem;font-family:'Malgun Gothic',sans-serif;"
        "line-height:1.6}img{max-width:100%}hr.page-break{border:0;border-top:1px dashed #ccc;margin:2rem 0}"
        "</style></head><body>\n" + sep.join(bodies) + "\n</body></html>\n"
    )
    return write_atomic(out, page.encode("utf-8"))


def render_pages(pdf: Path, dpi: int) -> list[Image.Image]:
    doc = open_pdf(pdf)
    try:
        imgs = []
        for page in doc:
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            imgs.append(Image.frombytes("L" if pix.n == 1 else "RGB", (pix.width, pix.height), pix.samples))
        return imgs
    finally:
        doc.close()


def pdf_to_long_image(pdf: Path, out: Path, fmt: str, dpi: int, quality: int) -> Path:
    """모든 페이지를 세로로 이어 붙인 이미지 한 장 (알PDF의 SingleImageConvert와 같은 기능)."""
    doc = open_pdf(pdf)
    try:
        sizes = [(p.rect.width * dpi / 72, p.rect.height * dpi / 72) for p in doc]
    finally:
        doc.close()
    total = max(w for w, _ in sizes) * sum(h for _, h in sizes)
    if total > LONG_IMAGE_MAX_PIXELS:
        dpi = max(50, int(dpi * (LONG_IMAGE_MAX_PIXELS / total) ** 0.5))
    pages = render_pages(pdf, dpi)
    width = max(p.width for p in pages)
    canvas = Image.new("RGB", (width, sum(p.height for p in pages)), "white")
    y = 0
    for p in pages:
        canvas.paste(p.convert("RGB"), ((width - p.width) // 2, y))
        y += p.height
    if fmt == "JPEG" and canvas.height > 65000:
        fmt = "PNG"  # JPEG은 한 변 65,535px 제한
    ext = ".jpg" if fmt == "JPEG" else ".png"
    final = out if out.suffix == ext else unique_path(out.with_suffix(ext))  # 형식이 바뀌면 이름 충돌 다시 확인
    return write_atomic(final, encode(canvas, fmt, quality=quality))


def pdf_tables(pdf: Path) -> list[tuple[str, list[list[str]]]]:
    """페이지마다 표를 찾아 시트로. 표가 없는 페이지는 글자 줄을 한 열로 넣는다."""
    doc = open_pdf(pdf)
    sheets: list[tuple[str, list[list[str]]]] = []
    try:
        for n, page in enumerate(doc, 1):
            found = page.find_tables()
            tables = [t.extract() for t in found.tables]
            if tables:
                for i, rows in enumerate(tables, 1):
                    name = tr("{n}쪽", "sheet").format(n=n) if len(tables) == 1 else tr("{n}쪽-표{i}").format(n=n, i=i)
                    sheets.append((name, [[(c or "").strip() for c in r] for r in rows]))
            else:
                lines = [ln for ln in page.get_text("text", sort=True).splitlines() if ln.strip()]
                if lines:
                    sheets.append((tr("{n}쪽", "sheet").format(n=n), [[ln] for ln in lines]))
    finally:
        doc.close()
    if not sheets:
        raise ConversionError(tr("표나 글자를 찾지 못했습니다. 스캔한 그림 문서일 수 있습니다."))
    return sheets[:255]  # Excel 통합 문서의 실용적 시트 수 한도


def page_sizes_pt(pdf: Path) -> list[tuple[float, float]]:
    doc = open_pdf(pdf)
    try:
        return [(float(p.rect.width), float(p.rect.height)) for p in doc]
    finally:
        doc.close()


def save_page_pngs(pdf: Path, folder: Path, dpi: int) -> list[Path]:
    paths = []
    for i, img in enumerate(render_pages(pdf, dpi), 1):
        p = folder / f"page{i:04d}.png"
        p.write_bytes(encode(img, "PNG", optimize=False))
        paths.append(p)
    return paths
