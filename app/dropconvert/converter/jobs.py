"""드롭된 파일 목록 + 동작(action)을 받아 실제 변환을 실행하는 진입점.

알PDF의 변환 레지스트리(변환 키 → 변환기)와 같은 구조: 동작 이름마다 처리 함수가 있고,
한글·Office 문서는 먼저 각 프로그램으로 PDF를 만든 뒤 PDF 기반 내보내기를 쓴다.
"""
from __future__ import annotations

import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..i18n import tr
from . import ConversionError, rhwp_engine
from .automation import ComApp
from .compress import LEVELS, compress_image, compress_pdf
from .export import page_sizes_pt, pdf_tables, pdf_to_html, pdf_to_long_image, pdf_to_text, save_page_pngs
from .formats import HWP, IMAGE, OFFICE_KINDS, PDF, TARGETS, can_apply, is_image, is_supported, kind
from .hwp import HWP as HWP_FMT, HWPX as HWPX_FMT, HwpApp, hancom_available
from .hwp_compress import compress_hwp, compress_hwpx
from .image import convert_image
from .naming import output_path
from .office import ExcelApp, PowerPointApp, app_for
from .pdf import images_to_pdf, merge_to_pdf, pdf_to_images
from .zipper import pack_zip, unpack_zip

class _Translated(dict):
    """값을 꺼낼 때 화면 언어로 바꿔 준다(언어가 정해지기 전에 이 모듈을 불러와도 맞게)."""

    def __getitem__(self, key):
        return tr(super().__getitem__(key))

    def get(self, key, default=None):
        return self[key] if key in self else default


# 값은 한국어 원문(영어 사전의 키)이고, 꺼낼 때 tr()로 바뀐다
ACTION_LABELS = _Translated({
    "to_pdf": "PDF로 변환",
    "merge_pdf": "PDF 한 파일로 합치기",
    "zip_pack": "ZIP으로 묶기", "zip_unpack": "ZIP 풀기",
    "to_jpg": "JPG로 변환", "to_png": "PNG로 변환", "to_webp": "WEBP로 변환", "to_bmp": "BMP로 변환",
    "to_long_png": "긴 이미지 한 장(PNG)으로 변환", "to_long_jpg": "긴 이미지 한 장(JPG)으로 변환",
    "to_hwp": "한글(HWP)로 변환", "to_hwpx": "한글(HWPX)로 변환",
    "to_docx": "Word로 변환", "to_xlsx": "Excel로 변환", "to_pptx": "PowerPoint로 변환",
    "to_txt": "텍스트로 변환", "to_html": "웹 문서(HTML)로 변환",
    "compress_high": "용량 줄이기(고화질)", "compress_balanced": "용량 줄이기(균형)",
    "compress_max": "용량 줄이기(최대)",
})

# 한글 SaveAs 형식 이름: Word 문서는 OOXML
DOCX_FMT = "OOXML"
# 한컴 없이 내장 엔진으로 한글 문서를 다시 저장했을 때 결과에 붙이는 안내
REBUILT_NOTE = "한컴 없이 저장함: 세로쓰기 등 일부 서식이 달라질 수 있습니다"


@dataclass
class Options:
    out_dir: Path | None = None
    quality: int = 92
    pdf_dpi: int = 200
    merge_pdf: bool = True


@dataclass
class JobResult:
    src: Path | None
    ok: bool
    message: str
    outputs: list[Path] = field(default_factory=list)
    before: int | None = None
    after: int | None = None
    similarity: float | None = None
    note: str = ""


def _natural_key(p: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


def expand(paths: list[Path]) -> tuple[list[Path], list[JobResult]]:
    """폴더는 바로 안의 지원 파일로 펼치고, 지원하지 않는 파일은 오류 결과로 분리한다."""
    files, skipped = [], []
    for p in paths:
        if p.is_dir():
            files.extend(sorted((c for c in p.iterdir() if c.is_file() and is_supported(c)
                                 and not c.name.startswith((".", "~$"))), key=_natural_key))
        elif p.is_file() and is_supported(p):
            files.append(p)
        else:
            skipped.append(JobResult(p, False, tr("지원하지 않는 파일입니다: {name}").format(name=p.name)))
    return files, skipped


class _Apps:
    """외부 프로그램을 필요할 때만 띄우고, 한 작업 안에서는 재사용한다. 멈춰서 종료된 경우 새로 띄운다."""

    def __init__(self) -> None:
        self._apps: dict[type[ComApp], ComApp] = {}

    def get(self, cls: type[ComApp]) -> ComApp:
        app = self._apps.get(cls)
        if app is not None and app.dead:
            app.__exit__(None, None, None)
            app = None
        if app is None:
            app = cls().__enter__()
            self._apps[cls] = app
        return app

    def close(self) -> None:
        for app in self._apps.values():
            app.__exit__(None, None, None)
        self._apps.clear()


class _Ctx:
    def __init__(self, opts: Options, tmp: Path) -> None:
        self.opts, self.tmp, self.apps = opts, tmp, _Apps()
        self._n = 0
        self.notes: set[str] = set()
        self._hancom_failed = False
        self.should_stop: Callable[[], bool] | None = None

    def scratch(self, suffix: str) -> Path:
        self._n += 1
        return self.tmp / f"{self._n:04d}{suffix}"

    def hwp(self) -> HwpApp:
        return self.apps.get(HwpApp)  # type: ignore[return-value]

    def _hancom(self, work: Callable[[HwpApp], Path]) -> Path | None:
        """한컴이 있으면 한컴으로(가장 정확). 없거나 어떤 이유로든 실패하면 None → 내장 엔진으로."""
        if self._hancom_failed or not hancom_available():
            return None
        try:
            return work(self.hwp())
        except ConversionError:  # 이 문서만의 문제(손상·암호·저장 실패): 다음 파일은 다시 한컴으로
            return None
        except Exception:  # COM 등록 깨짐·멈춤 등 한컴 자체 문제: 내장 엔진이 이어받는다
            self._hancom_failed = True  # 이번 작업의 나머지 파일은 한컴을 다시 띄우며 기다리지 않는다
            return None

    def hwp_to_pdf(self, src: Path, out: Path) -> Path:
        """PDF는 내장 rhwp로(한컴과 거의 같게 그리고, 한컴 창·보안 확인 팝업이 없음).
        rhwp가 못 읽는 문서만 한컴이 있으면 한컴으로 다시 시도한다."""
        try:
            return rhwp_engine.to_pdf(src, out, self.should_stop)
        except rhwp_engine.NoRetry:
            raise  # 암호·빈 파일은 한컴으로도 못 열고, 취소는 그대로 끝낸다
        except ConversionError:
            done = self._hancom(lambda app: app.to_pdf(src, out))
            if done:
                return done
            raise

    def hwp_convert(self, src: Path, out: Path, fmt: str) -> Path:
        """한컴 우선. 한컴이 안 되면 HWP↔HWPX만 rhwp로 저장(세로쓰기 등 일부 서식이 바뀔 수 있음)."""
        done = self._hancom(lambda app: app.convert(src, out, fmt))
        if done:
            return done
        if not rhwp_engine.can_convert(src, fmt):
            return self.hwp().convert(src, out, fmt)  # PDF·Word → 한글: 한컴만 가능(안내 오류를 그대로)
        self.notes.add(tr(REBUILT_NOTE))
        return rhwp_engine.convert(src, out, fmt)

    def take_notes(self) -> str:
        text = ", ".join(sorted(self.notes))
        self.notes.clear()
        return text

    def as_pdf(self, src: Path) -> Path:
        """어떤 문서든 PDF로 맞춘다(PDF는 그대로)."""
        k = kind(src)
        if k == PDF:
            return src
        if k == HWP:
            return self.hwp_to_pdf(src, self.scratch(".pdf"))
        if k in OFFICE_KINDS:
            return self.apps.get(app_for(src)).to_pdf(src, self.scratch(".pdf"))
        raise ConversionError(tr("문서가 아닙니다: {name}").format(name=src.name))


ProgressFn = Callable[[int, int, "str | None"], None]


def run(paths: list[Path], action: str, opts: Options | None = None,
        on_progress: ProgressFn | None = None,
        should_stop: Callable[[], bool] | None = None) -> list[JobResult]:
    """변환 실행.

    on_progress(완료 수, 전체 수, 지금 처리할 파일 이름)는 각 파일을 시작하기 직전에,
    그리고 모두 끝났을 때 (전체, 전체, None)으로 호출된다.
    should_stop()이 True가 되면 지금 파일까지만 끝내고 멈춘다(취소).
    """
    if action not in ACTION_LABELS:
        raise ValueError(f"알 수 없는 동작: {action}")
    opts = opts or Options()
    if opts.out_dir:
        opts.out_dir.mkdir(parents=True, exist_ok=True)
    if action == "zip_pack":  # 형식을 가리지 않고 폴더째 묶는다: 펼치지 않는다
        files = [p for p in paths if p.exists()]
        results = [JobResult(p, False, tr("파일이 없습니다: {name}").format(name=p.name)) for p in paths if not p.exists()]
    else:
        files, results = expand(paths)
    with tempfile.TemporaryDirectory(prefix="dropconvert_") as td:
        ctx = _Ctx(opts, Path(td))
        ctx.should_stop = should_stop  # 긴 HWP 문서는 변환 도중에도 취소된다
        try:
            steps: list[tuple[str, Callable[[], JobResult]]] = []
            todo = files
            if action == "merge_pdf":
                docs = [f for f in files if kind(f) in (PDF, IMAGE)]
                if len(docs) >= 2:  # 하나뿐이면 _one이 안내 오류를 낸다
                    steps.append((tr("{count}개 합치기").format(count=len(docs)),
                                  lambda: _guard(docs[0], lambda: _merge_pdfs(docs, opts))))
                    todo = [f for f in files if f not in docs]
            elif action == "zip_pack":
                if files:
                    steps.append((tr("{count}개 묶기").format(count=len(files)),
                                  lambda: _guard(files[0], lambda: _pack(files, opts, should_stop))))
                    todo = []
            elif action == "to_pdf" and opts.merge_pdf:
                images = sorted((f for f in files if is_image(f)), key=_natural_key)
                if len(images) > 1:
                    steps.append((tr("이미지 {count}장 묶기").format(count=len(images)),
                                  lambda: _guard(images[0], lambda: _merge_images(images, opts))))
                    todo = [f for f in files if not is_image(f)]
            steps += [(f.name, lambda f=f: _with_notes(ctx, _guard(f, lambda: _one(f, action, ctx)))) for f in todo]
            total = len(steps)
            for i, (name, step) in enumerate(steps):
                if should_stop and should_stop():
                    results.append(JobResult(None, False, tr("취소함: 남은 {count}개는 처리하지 않았습니다")
                                             .format(count=total - i)))
                    break
                if on_progress:
                    on_progress(i, total, name)
                results.append(step())
            if on_progress:
                on_progress(total, total, None)
        finally:
            ctx.apps.close()
    return results


def _guard(src: Path, fn) -> JobResult:
    try:
        return fn()
    except ConversionError as e:
        return JobResult(src, False, str(e))
    except PermissionError:
        return JobResult(src, False, tr("저장 권한이 없습니다: {name}").format(name=src.name))
    except Exception as e:  # 예상 못한 오류도 다른 파일 처리는 계속
        return JobResult(src, False, tr("{name} 처리 중 오류: {error}").format(name=src.name, error=e))


def _with_notes(ctx: _Ctx, r: JobResult) -> JobResult:
    notes = ctx.take_notes()  # 실패한 파일의 안내는 버린다
    if r.ok and notes:
        return replace(r, note=", ".join(n for n in (r.note, notes) if n))
    return r


def _ok(src: Path, outs: list[Path]) -> JobResult:
    more = tr(" 외 {count}개").format(count=len(outs) - 1) if len(outs) > 1 else ""
    return JobResult(src, True, f"{src.name} → {outs[0].name}{more}", outputs=outs)


def _merge_images(images: list[Path], opts: Options) -> JobResult:
    out = output_path(images[0], "merged", ".pdf", opts.out_dir)
    images_to_pdf(images, out)
    return JobResult(images[0], True, tr("이미지 {count}장 → {name}").format(count=len(images), name=out.name),
                     outputs=[out])


def _merge_pdfs(docs: list[Path], opts: Options) -> JobResult:
    out = output_path(docs[0], "merged", ".pdf", opts.out_dir)
    merge_to_pdf(docs, out)
    return JobResult(docs[0], True, tr("{count}개 → {name}").format(count=len(docs), name=out.name), outputs=[out])


def _pack(files: list[Path], opts: Options, should_stop) -> JobResult:
    out = pack_zip(files, opts.out_dir, should_stop)
    return JobResult(files[0], True, tr("{count}개 → {name}").format(count=len(files), name=out.name), outputs=[out])


def _one(src: Path, action: str, ctx: _Ctx) -> JobResult:
    opts = ctx.opts
    if not can_apply(action, src):
        raise ConversionError(_why_not(action, src))
    out_for = lambda ext: output_path(src, "converted", ext, opts.out_dir)  # noqa: E731

    if action == "zip_unpack":
        folder, count = unpack_zip(src, opts.out_dir)
        return JobResult(src, True, tr("{name} → {folder} 폴더 ({count}개)").format(name=src.name, folder=folder.name, count=count),
                         outputs=[folder])
    if action == "merge_pdf":  # 하나뿐이면 합칠 것이 없다(둘 이상은 run()이 한 단계로 처리)
        raise ConversionError(tr("합칠 파일이 둘 이상이어야 합니다: {name}").format(name=src.name))

    if action.startswith("compress_"):
        return _compress(src, LEVELS[action.removeprefix("compress_")], ctx)

    target = action.removeprefix("to_")
    if target in TARGETS:
        if kind(src) == IMAGE:
            return _ok(src, [convert_image(src, target, quality=opts.quality, out_dir=opts.out_dir)])
        return _ok(src, pdf_to_images(ctx.as_pdf(src), target, dpi=opts.pdf_dpi, quality=opts.quality,
                                      out_dir=opts.out_dir, name_from=src))
    if target in ("long_png", "long_jpg"):
        fmt = "PNG" if target == "long_png" else "JPEG"
        out = output_path(src, "long", ".png" if fmt == "PNG" else ".jpg", opts.out_dir)
        return _ok(src, [pdf_to_long_image(ctx.as_pdf(src), out, fmt, opts.pdf_dpi, opts.quality)])
    if target == "pdf":
        if kind(src) == IMAGE:
            return _ok(src, [images_to_pdf([src], out_for(".pdf"))])
        if kind(src) == HWP:
            return _ok(src, [ctx.hwp_to_pdf(src, out_for(".pdf"))])
        return _ok(src, [ctx.apps.get(app_for(src)).to_pdf(src, out_for(".pdf"))])
    if target in ("hwp", "hwpx"):
        fmt = HWP_FMT if target == "hwp" else HWPX_FMT
        return _ok(src, [ctx.hwp_convert(src, out_for(f".{target}"), fmt)])
    if target == "docx":
        return _ok(src, [ctx.hwp().convert(src, out_for(".docx"), DOCX_FMT)])
    if target == "xlsx":
        sheets = pdf_tables(ctx.as_pdf(src))
        return _ok(src, [ctx.apps.get(ExcelApp).write_tables(sheets, out_for(".xlsx"))])
    if target == "pptx":
        pdf = ctx.as_pdf(src)
        folder = ctx.scratch("_pages")
        folder.mkdir()
        pages = save_page_pngs(pdf, folder, dpi=max(150, min(opts.pdf_dpi, 220)))
        app = ctx.apps.get(PowerPointApp)
        return _ok(src, [app.images_to_pptx(pages, page_sizes_pt(pdf), out_for(".pptx"))])
    if target == "txt":
        return _ok(src, [pdf_to_text(ctx.as_pdf(src), out_for(".txt"))])
    if target == "html":
        return _ok(src, [pdf_to_html(ctx.as_pdf(src), out_for(".html"), src.stem)])
    raise ConversionError(tr("지원하지 않는 변환입니다: {name}").format(name=src.name))


def _compress(src: Path, level, ctx: _Ctx) -> JobResult:
    k, ext = kind(src), src.suffix.lower()
    if k == PDF:
        r = compress_pdf(src, level, ctx.opts.out_dir)
    elif ext == ".hwpx":
        r = compress_hwpx(src, level, ctx.opts.out_dir)
    elif ext == ".hwp":
        r = compress_hwp(src, level, ctx.hwp_convert, ctx.opts.out_dir)
    else:
        r = compress_image(src, level, ctx.opts.out_dir)
    if r.kept_original:
        return JobResult(src, True, f"{src.name}: {r.message}", before=r.before, after=r.before, similarity=1.0)
    return JobResult(src, True, f"{src.name} → {r.output.name}", outputs=[r.output],
                     before=r.before, after=r.after, similarity=r.similarity, note=r.note)


def _why_not(action: str, src: Path) -> str:
    from .formats import is_same_format

    if is_same_format(src, action):
        return tr("{name}은(는) 이미 그 형식입니다").format(name=src.name)
    if action.startswith("compress_"):
        return tr("이 형식은 용량 줄이기를 지원하지 않습니다: {name}").format(name=src.name)
    if action == "zip_unpack":
        return tr("ZIP 파일이 아닙니다: {name}").format(name=src.name)
    return tr("{name}은(는) {target}(으)로 바꿀 수 없습니다").format(
        name=src.name, target=ACTION_LABELS[action].removesuffix("로 변환"))
