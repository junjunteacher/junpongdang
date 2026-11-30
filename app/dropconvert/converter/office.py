"""MS Office(Word/Excel/PowerPoint) COM 자동화.

알PDF의 OfficeCreator와 같은 방식: 설치된 Office로 문서를 열어 PDF로 내보낸다.
"""
from __future__ import annotations

import re
from pathlib import Path

from .automation import ComApp, finish, temp_sibling

WORD_EXTS = {".docx", ".doc", ".rtf", ".odt"}
EXCEL_EXTS = {".xlsx", ".xls", ".xlsm", ".csv", ".ods"}
PPT_EXTS = {".pptx", ".ppt", ".odp"}
MAX_SLIDE_PT = 4032.0  # PowerPoint 슬라이드 한 변 최대 56인치
_PLAIN_NUMBER = re.compile(r"-?(0|[1-9]\d{0,14})(\.\d+)?")


def excel_cell(value: str | None):
    """표에서 꺼낸 글자를 Excel에 넣을 값으로. 평범한 숫자만 숫자로, 나머지는 글자 그대로.

    그냥 넣으면 Excel이 '1-2'를 날짜로, '007'을 7로, '=A1'을 수식으로 바꿔 버린다.
    앞에 '를 붙이면 Excel은 글자로 저장하고 '는 화면에 보이지 않는다.
    """
    text = (value or "").strip()
    if not text:
        return ""
    if _PLAIN_NUMBER.fullmatch(text):
        return float(text)
    return "'" + text


def fit_slides(sizes: list[tuple[float, float]]) -> tuple[tuple[float, float], list[tuple[float, float, float, float]]]:
    """슬라이드 크기(모든 쪽을 담는 크기, 한도 이내)와 쪽마다 (left, top, width, height)."""
    sw, sh = max(w for w, _ in sizes), max(h for _, h in sizes)
    shrink = min(1.0, MAX_SLIDE_PT / sw, MAX_SLIDE_PT / sh)
    sw, sh = sw * shrink, sh * shrink
    boxes = []
    for w, h in sizes:
        scale = min(sw / w, sh / h)  # 비율 유지
        bw, bh = w * scale, h * scale
        boxes.append(((sw - bw) / 2, (sh - bh) / 2, bw, bh))
    return (sw, sh), boxes


class WordApp(ComApp):
    prog_id = "Word.Application"
    exe_name = "winword.exe"
    display_name = "MS Word"

    def setup(self) -> None:
        self.app.Visible = False
        self.app.DisplayAlerts = 0

    def to_pdf(self, src: Path, out: Path) -> Path:
        tmp = temp_sibling(out)

        def work():
            # FileName, ConfirmConversions, ReadOnly, AddToRecentFiles
            doc = self.app.Documents.Open(str(src.resolve()), False, True, False)
            try:
                doc.ExportAsFixedFormat(str(tmp.resolve()), 17)  # wdExportFormatPDF
            finally:
                doc.Close(0)  # wdDoNotSaveChanges

        try:
            self.call(work, what=src.name)
            return finish(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)


class ExcelApp(ComApp):
    prog_id = "Excel.Application"
    exe_name = "excel.exe"
    display_name = "MS Excel"

    def setup(self) -> None:
        self.app.Visible = False
        self.app.DisplayAlerts = False

    def to_pdf(self, src: Path, out: Path) -> Path:
        tmp = temp_sibling(out)

        def work():
            wb = self.app.Workbooks.Open(str(src.resolve()), 0, True)  # UpdateLinks=0, ReadOnly
            try:
                wb.ExportAsFixedFormat(0, str(tmp.resolve()))  # xlTypePDF, 모든 시트
            finally:
                wb.Close(False)

        try:
            self.call(work, what=src.name)
            return finish(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)

    def write_tables(self, sheets: list[tuple[str, list[list[str]]]], out: Path) -> Path:
        """[(시트 이름, 2차원 표)]를 새 통합 문서로 저장."""
        tmp = temp_sibling(out)

        def work():
            wb = self.app.Workbooks.Add()
            try:
                while wb.Worksheets.Count < len(sheets):
                    wb.Worksheets.Add(After=wb.Worksheets(wb.Worksheets.Count))
                for i, (name, rows) in enumerate(sheets, 1):
                    ws = wb.Worksheets(i)
                    ws.Name = name[:31]
                    if not rows:
                        continue
                    width = max(len(r) for r in rows)
                    grid = tuple(tuple(excel_cell(c) for c in r) + ("",) * (width - len(r)) for r in rows)
                    ws.Range(ws.Cells(1, 1), ws.Cells(len(grid), width)).Value = grid
                    ws.Columns.AutoFit()
                wb.SaveAs(str(tmp.resolve()), 51)  # xlOpenXMLWorkbook
            finally:
                wb.Close(False)

        try:
            self.call(work, what=out.name)
            return finish(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)


class PowerPointApp(ComApp):
    prog_id = "PowerPoint.Application"
    exe_name = "powerpnt.exe"
    display_name = "MS PowerPoint"

    def quit(self) -> None:
        if self.app.Presentations.Count == 0:
            self.app.Quit()

    def to_pdf(self, src: Path, out: Path) -> Path:
        tmp = temp_sibling(out)

        def work():
            # FileName, ReadOnly, Untitled, WithWindow
            pres = self.app.Presentations.Open(str(src.resolve()), True, False, False)
            try:
                pres.SaveAs(str(tmp.resolve()), 32)  # ppSaveAsPDF
            finally:
                pres.Close()

        try:
            self.call(work, what=src.name)
            return finish(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)

    def images_to_pptx(self, images: list[Path], sizes_pt: list[tuple[float, float]], out: Path) -> Path:
        """쪽 이미지마다 슬라이드 하나. 쪽 크기가 섞여 있어도 비율을 유지해 가운데 맞춘다."""
        tmp = temp_sibling(out)
        (sw, sh), boxes = fit_slides(sizes_pt)

        def work():
            pres = self.app.Presentations.Add(False)  # WithWindow=False
            try:
                pres.PageSetup.SlideWidth, pres.PageSetup.SlideHeight = sw, sh
                for i, (img, (left, top, w, h)) in enumerate(zip(images, boxes), 1):
                    slide = pres.Slides.Add(i, 12)  # ppLayoutBlank
                    slide.Shapes.AddPicture(str(img.resolve()), False, True, left, top, w, h)
                pres.SaveAs(str(tmp.resolve()), 24)  # ppSaveAsOpenXMLPresentation
            finally:
                pres.Close()

        try:
            self.call(work, what=out.name)
            return finish(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)


def app_for(path: Path) -> type[ComApp] | None:
    ext = path.suffix.lower()
    if ext in WORD_EXTS:
        return WordApp
    if ext in EXCEL_EXTS:
        return ExcelApp
    if ext in PPT_EXTS:
        return PowerPointApp
    return None
