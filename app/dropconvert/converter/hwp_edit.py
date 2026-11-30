"""한글 문서 편집(준퐁당 1.3): 합치기 · 나누기 · 쪽 빼기 · 여러 파일 일괄 바꾸기.

모두 한컴오피스 한글 COM 자동화(HwpApp)로 한다. 한글이 직접 열고 저장하므로 서식·표·그림이 그대로다.
- 합치기: 첫 문서를 열고 문서 끝에 나머지를 InsertFile(구역·글자·문단·스타일 유지). 구역째 넣으므로
  파일마다 새 쪽에서 시작하고 용지 방향·여백도 각자 유지된다.
- 나누기·쪽 빼기: 문서를 열어 남기지 않을 쪽들을 뒤에서부터 지운다(쪽 번호가 밀리지 않게).
  쪽의 시작 위치는 '찾아가기(Goto, 쪽)'로 얻는다. 표가 두 쪽에 걸치면 표 단위로 잘려 경고를 남긴다.
- 일괄 바꾸기: 문서마다 '모두 바꾸기'. 바꾸기 전 본문 글자에서 찾을 말의 개수를 센다(대략).
원본은 바꾸지 않는다(일괄 바꾸기에서 '원본에 바로 저장'을 고른 경우만 예외).
"""
from __future__ import annotations

import logging
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..i18n import tr
from . import ConversionError
from .automation import finish, temp_sibling
from .hwp import HWP, HWPX, PDF, HwpApp
from .naming import output_path

log = logging.getLogger(__name__)

FORMATS = {"hwp": (HWP, ".hwp"), "hwpx": (HWPX, ".hwpx"), "pdf": (PDF, ".pdf")}
OPEN_ARGS = "forceopen:true;versionwarning:false;suspendpassword:true"
ProgressFn = Callable[[int, int, str], None]  # (지금, 전체, 글)


def fmt_for(src: Path, choice: str) -> tuple[str, str]:
    """저장 형식: 'same'이면 원본과 같은 형식."""
    if choice == "same":
        return FORMATS["hwpx" if src.suffix.lower() == ".hwpx" else "hwp"]
    return FORMATS[choice]


# ---- 쪽 범위 ----
def parse_ranges(text: str, total: int) -> list[tuple[int, int]]:
    """'1-3, 5, 7-' → [(1,3),(5,5),(7,total)]. 1부터 센다. 틀리면 ValueError(안내 글)."""
    ranges: list[tuple[int, int]] = []
    text = (text or "").replace("~", "-").replace("–", "-").replace("쪽", "").replace(" ", "")
    if not text:
        raise ValueError(tr("쪽 범위를 적어 주세요. 예) 1-3, 4-10"))
    for part in re.split(r"[,，;/]+", text):
        if not part:
            continue
        m = re.fullmatch(r"(\d*)-(\d*)|(\d+)", part)
        if not m:
            raise ValueError(tr("쪽 범위를 읽을 수 없습니다: {part}").format(part=part))
        if m.group(3):
            a = b = int(m.group(3))
        else:
            a = int(m.group(1)) if m.group(1) else 1
            b = int(m.group(2)) if m.group(2) else total
        if a > b:
            a, b = b, a
        if a < 1 or b > total:
            raise ValueError(tr("{part}: 이 문서는 1~{total}쪽입니다.").format(part=part, total=total))
        ranges.append((a, b))
    if not ranges:
        raise ValueError(tr("쪽 범위를 적어 주세요. 예) 1-3, 4-10"))
    return ranges


def chunks(total: int, size: int) -> list[tuple[int, int]]:
    size = max(1, size)
    return [(a, min(total, a + size - 1)) for a in range(1, total + 1, size)]


def blocks_to_delete(keep: set[int], total: int) -> list[tuple[int, int]]:
    """남길 쪽의 여집합을 연속 구간으로, 뒤쪽 구간부터."""
    out: list[tuple[int, int]] = []
    p = 1
    while p <= total:
        if p in keep:
            p += 1
            continue
        a = p
        while p <= total and p not in keep:
            p += 1
        out.append((a, p - 1))
    return list(reversed(out))


def range_tag(a: int, b: int) -> str:
    return f"p{a}" if a == b else f"p{a}-{b}"


@dataclass
class Output:
    path: Path
    pages: int | None = None
    note: str = ""


@dataclass
class EditResult:
    outputs: list[Output] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ReplaceResult:
    src: Path
    found: dict[str, int] = field(default_factory=dict)  # 찾을 말 → 바꾸기 전 개수(대략)
    out: Path | None = None
    error: str = ""

    @property
    def total(self) -> int:
        return sum(self.found.values())


class HwpEditor(HwpApp):
    """한 세션(한글 프로세스 하나)에서 여러 작업을 한다. with 블록 안에서만 쓴다(만든 스레드에서)."""

    timeout = 300

    def setup(self) -> None:
        super().setup()
        try:
            # 한글이 띄우는 메시지 상자에 자동으로 '확인/예'(숨은 창에서 멈추지 않게)
            self.app.SetMessageBoxMode(0x2FFF1)
        except Exception as e:  # 오래된 한글
            log.info("SetMessageBoxMode 없음: %r", e)

    # ---- 기본 동작(모두 self.call 안에서 부른다) ----
    def _open(self, src: Path) -> None:
        if not self.app.Open(str(src.resolve()), "", OPEN_ARGS):
            raise ConversionError(tr("한글에서 열 수 없습니다(암호가 걸렸거나 손상됨): {name}").format(name=src.name))

    def _save(self, out: Path, fmt: str) -> Path:
        tmp = temp_sibling(out)
        try:
            if not self.app.SaveAs(str(tmp.resolve()), fmt, ""):
                raise ConversionError(tr("한글에서 {fmt}로 저장하지 못했습니다: {name}").format(fmt=fmt, name=out.name))
            return finish(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)

    def _close(self) -> None:
        try:
            self.app.Clear(1)  # 변경 내용 버리고 닫기
        except Exception:
            pass

    def _pages(self) -> int:
        return int(self.app.PageCount)

    def _goto_page(self, n: int) -> tuple[int, int, int]:
        hwp = self.app
        pset = hwp.HParameterSet.HGotoE
        hwp.HAction.GetDefault("Goto", pset.HSet)
        pset.HSet.SetItem("DialogResult", n)
        pset.SetSelectionIndex = 1  # 1 = 쪽
        hwp.HAction.Execute("Goto", pset.HSet)
        return self._body_pos()

    def _body_pos(self) -> tuple[int, int, int]:
        """지금 캐럿 위치를 본문 기준으로. 표·글상자 안이면 밖으로 나온다(표 앞 위치)."""
        hwp = self.app
        lst, para, pos = hwp.GetPos()
        tries = 0
        while lst != 0 and tries < 4:
            hwp.HAction.Run("CloseEx")
            lst, para, pos = hwp.GetPos()
            tries += 1
        return int(lst), int(para), int(pos)

    def _doc_end(self) -> tuple[int, int, int]:
        self.app.MovePos(3, 0, 0)  # moveDocEnd
        return self._body_pos()

    def _delete_block(self, a: int, b: int, total: int) -> bool:
        """a~b쪽을 지운다. 표가 경계에 걸쳐 정확히 못 지웠으면 False."""
        hwp = self.app
        exact = True
        if a == 1:
            start = (0, 0, 0)
        else:
            start = self._goto_page(a)
        end = self._doc_end() if b >= total else self._goto_page(b + 1)
        if end[1:] <= start[1:]:
            return False
        if a > 1 and start[1:] == (0, 0):
            exact = False
        hwp.SetPos(0, start[1], start[2])
        if not hwp.SelectText(start[1], start[2], end[1], end[2]):
            return False
        hwp.HAction.Run("Delete")
        if b >= total and a > 1:
            # 마지막까지 지우면 남은 빈 문단(쪽 나누기 속성)이 빈 쪽을 만들 수 있다: 빈 문단일 때만 지운다
            lst, para, pos = self._doc_end()
            if pos == 0 and para > 0:
                hwp.HAction.Run("DeleteBack")
        return exact

    # ---- 공개 작업 ----
    def page_count(self, src: Path, pdf_out: Path | None = None) -> int:
        """쪽 수(+원하면 미리보기용 PDF)."""
        def work():
            self._open(src)
            try:
                n = self._pages()
                if pdf_out is not None:
                    self._save(pdf_out, PDF)
                return n
            finally:
                self._close()
        return self.call(work, what=src.name)

    def merge(self, srcs: list[Path], out: Path, fmt: str, progress: ProgressFn | None = None) -> Output:
        if len(srcs) < 2:
            raise ConversionError(tr("합칠 문서를 2개 이상 넣어 주세요."))

        def work():
            hwp = self.app
            self._open(srcs[0])
            try:
                for i, src in enumerate(srcs[1:], start=2):
                    if progress:
                        progress(i - 1, len(srcs), src.name)
                    hwp.MovePos(3, 0, 0)
                    pset = hwp.HParameterSet.HInsertFile
                    hwp.HAction.GetDefault("InsertFile", pset.HSet)
                    pset.filename = str(src.resolve())
                    pset.KeepSection = 1    # 구역째: 새 쪽에서 시작, 용지 방향·여백 유지
                    pset.KeepCharshape = 1
                    pset.KeepParashape = 1
                    pset.KeepStyle = 1
                    if not hwp.HAction.Execute("InsertFile", pset.HSet):
                        raise ConversionError(tr("문서를 끼워 넣지 못했습니다: {name}").format(name=src.name))
                if progress:
                    progress(len(srcs), len(srcs), tr("저장하는 중"))
                pages = self._pages()
                self._save(out, fmt)
                return Output(out, pages)
            finally:
                self._close()
        return self.call(work, timeout=120 + 60 * len(srcs), what=srcs[0].name)

    def keep_pages(self, src: Path, keep: set[int], out: Path, fmt: str) -> Output:
        """keep(1부터)에 든 쪽만 남겨 out으로 저장."""
        def work():
            self._open(src)
            try:
                total = self._pages()
                keep_ok = {p for p in keep if 1 <= p <= total}
                if not keep_ok:
                    raise ConversionError(tr("남길 쪽이 없습니다."))
                exact = True
                for a, b in blocks_to_delete(keep_ok, total):
                    exact = self._delete_block(a, b, total) and exact
                pages = self._pages()
                note = ""
                if not exact or pages != len(keep_ok):
                    note = tr("표나 그림이 쪽 경계에 걸쳐 있어 앞뒤 쪽 내용이 조금 섞였을 수 있습니다({got}쪽, 예상 {want}쪽).").format(
                        got=pages, want=len(keep_ok))
                self._save(out, fmt)
                return Output(out, pages, note)
            finally:
                self._close()
        return self.call(work, what=src.name)

    def text_of(self) -> str:
        try:
            return str(self.app.GetTextFile("UNICODE", "") or "")
        except Exception:
            return ""

    def replace(self, src: Path, pairs: list[tuple[str, str]], out: Path | None, fmt: str,
                count_only: bool = False) -> ReplaceResult:
        res = ReplaceResult(src)

        def work():
            hwp = self.app
            self._open(src)
            try:
                text = self.text_of()
                for find, _ in pairs:
                    res.found[find] = text.count(find)
                if count_only or res.total == 0:
                    return res
                for find, repl in pairs:
                    if not res.found.get(find):
                        continue
                    hwp.MovePos(2, 0, 0)  # moveDocBegin
                    pset = hwp.HParameterSet.HFindReplace
                    hwp.HAction.GetDefault("AllReplace", pset.HSet)
                    pset.FindString = find
                    pset.ReplaceString = repl
                    pset.IgnoreMessage = 1
                    pset.Direction = hwp.FindDir("AllDoc")
                    pset.MatchCase = 0
                    pset.WholeWordOnly = 0
                    pset.UseWildCards = 0
                    pset.FindRegExp = 0
                    pset.FindJaso = 0
                    pset.ReplaceMode = 1
                    hwp.HAction.Execute("AllReplace", pset.HSet)
                if out is not None:
                    self._save(out, fmt)
                    res.out = out
                return res
            finally:
                self._close()
        return self.call(work, what=src.name)


# ---- 창에서 부르는 묶음 작업 ----
def merge_files(srcs: list[Path], fmt_choice: str, out_dir: Path | None = None,
                progress: ProgressFn | None = None) -> EditResult:
    fmt, ext = fmt_for(srcs[0], fmt_choice)
    out = output_path(srcs[0], "merged", ext, out_dir)
    with HwpEditor() as ed:
        o = ed.merge(srcs, out, fmt, progress)
    return EditResult([o])


def split_file(src: Path, ranges: list[tuple[int, int]], fmt_choice: str, out_dir: Path | None = None,
               progress: ProgressFn | None = None) -> EditResult:
    fmt, ext = fmt_for(src, fmt_choice)
    res = EditResult()
    with HwpEditor() as ed:
        for i, (a, b) in enumerate(ranges, start=1):
            if progress:
                progress(i - 1, len(ranges), tr("{a}~{b}쪽").format(a=a, b=b))
            out = output_path(src, range_tag(a, b), ext, out_dir)
            o = ed.keep_pages(src, set(range(a, b + 1)), out, fmt)
            res.outputs.append(o)
            if o.note:
                res.warnings.append(f"{out.name}: {o.note}")
    return res


def keep_selected(src: Path, keep: set[int], tag: str, fmt_choice: str, out_dir: Path | None = None) -> EditResult:
    fmt, ext = fmt_for(src, fmt_choice)
    out = output_path(src, tag, ext, out_dir)
    with HwpEditor() as ed:
        o = ed.keep_pages(src, keep, out, fmt)
    return EditResult([o], [o.note] if o.note else [])


def replace_files(srcs: list[Path], pairs: list[tuple[str, str]], overwrite: bool, count_only: bool,
                  out_dir: Path | None = None, progress: ProgressFn | None = None,
                  cancelled: Callable[[], bool] | None = None) -> list[ReplaceResult]:
    results: list[ReplaceResult] = []
    with HwpEditor() as ed:
        for i, src in enumerate(srcs):
            if cancelled and cancelled():
                break
            if progress:
                progress(i, len(srcs), src.name)
            fmt, ext = fmt_for(src, "same")
            if count_only:
                out = None
            elif overwrite:
                out = src.with_name(f".{src.stem}_jp_tmp{ext}")  # 한글을 닫은 뒤 원본과 바꿔치기
            else:
                out = output_path(src, "바꿈", ext, out_dir)
            try:
                r = ed.replace(src, pairs, out, fmt, count_only)
                if overwrite and r.out is not None:
                    backup_dir = src.parent / BACKUP_DIR
                    backup_dir.mkdir(exist_ok=True)
                    shutil.copy2(src, backup_dir / _backup_name(backup_dir, src))
                    os.replace(r.out, src)
                    r.out = src
                results.append(r)
            except (ConversionError, OSError) as e:
                if out is not None and overwrite:
                    out.unlink(missing_ok=True)
                results.append(ReplaceResult(src, error=str(e)))
                if ed.dead:
                    break
    return results


BACKUP_DIR = "_바꾸기전_원본"


def _backup_name(folder: Path, src: Path) -> str:
    """백업 폴더 안에서 겹치지 않는 이름(같은 파일을 여러 번 바꾸면 _1, _2 …)."""
    cand = folder / src.name
    n = 1
    while cand.exists():
        cand = folder / f"{src.stem}_{n}{src.suffix}"
        n += 1
    return cand.name


def find_hwp_files(folder: Path, recursive: bool = True) -> list[Path]:
    pat = "**/*" if recursive else "*"
    return sorted(p for p in folder.glob(pat)
                  if p.suffix.lower() in (".hwp", ".hwpx") and p.is_file() and not p.name.startswith(("~", "."))
                  and BACKUP_DIR not in p.parts)
