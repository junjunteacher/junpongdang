"""PDF 쪽 편집(순서 바꾸기·삭제·회전)을 새 파일로 저장. UI와 분리된 엔진."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..i18n import tr
from . import ConversionError
from .naming import output_path, write_atomic
from .pdf import open_pdf


@dataclass(frozen=True)
class PageRef:
    index: int          # 원본 PDF의 쪽 번호(0부터)
    rotation: int = 0   # 원래 회전에 더할 각도(90의 배수)


def page_count(src: Path) -> int:
    doc = open_pdf(src)
    try:
        return doc.page_count
    finally:
        doc.close()


def save_edited(src: Path, pages: list[PageRef], out: Path | None = None) -> Path:
    """pages 순서대로 쪽을 골라 새 PDF로 저장. 원본은 바꾸지 않는다."""
    if not pages:
        raise ConversionError(tr("남은 쪽이 없어 저장할 수 없습니다"))
    doc = open_pdf(src)
    try:
        n = doc.page_count
        if any(not 0 <= p.index < n for p in pages):
            raise ConversionError(tr("원본 PDF가 그사이 바뀌었습니다. 다시 열어 주세요."))
        doc.select([p.index for p in pages])
        for i, p in enumerate(pages):
            if p.rotation % 360:
                page = doc[i]
                page.set_rotation((page.rotation + p.rotation) % 360)
        out = out or output_path(src, "edited", ".pdf")
        write_atomic(out, doc.tobytes(garbage=3, deflate=True))
    finally:
        doc.close()
    return out
