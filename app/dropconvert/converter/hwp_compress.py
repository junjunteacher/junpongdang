"""한글 문서 용량 줄이기: 문서 안의 그림만 화질 기준을 지키며 다시 압축한다.

- HWPX는 zip 묶음이라 BinData 폴더의 그림을 직접 바꾼다. 글자·표·서식은 바이트 그대로 둔다.
- HWP(바이너리)는 HWPX를 거쳐 줄인 뒤 다시 HWP로 저장한다.
"""
from __future__ import annotations

import tempfile
import zipfile
from collections.abc import Callable
from pathlib import Path

from ..i18n import tr
from .compress import MIN_SAVING, CompressResult, Level, recompress_embedded
from .hwp import HWP, HWPX
from .naming import output_path, write_atomic

Convert = Callable[[Path, Path, str], Path]


def _shrink_hwpx(src: Path, level: Level) -> tuple[bytes, float, int]:
    """(새 zip 바이트, 가장 낮은 유사도, 바꾼 그림 수)"""
    import io

    worst, changed = 1.0, 0
    buf = io.BytesIO()
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(buf, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info)
            if info.filename.lower().startswith("bindata/"):
                result = recompress_embedded(data, Path(info.filename).suffix, level)
                if result:
                    data, s = result
                    worst = min(worst, s)
                    changed += 1
            # mimetype은 압축 없이 맨 앞(원래 순서 유지)에 둬야 한글이 형식을 인식한다
            zout.writestr(info, data, compress_type=info.compress_type)
    return buf.getvalue(), worst, changed


def compress_hwpx(src: Path, level: Level, out_dir: Path | None = None) -> CompressResult:
    before = src.stat().st_size
    data, similarity, _ = _shrink_hwpx(src, level)
    if len(data) > before * (1 - MIN_SAVING):
        return CompressResult(src, None, before, before, 1.0,
                              tr("문서 안 그림이 이미 작아서 화질을 지키며 더 줄일 수 없습니다"))
    out = output_path(src, "compressed", ".hwpx", out_dir)
    write_atomic(out, data)
    return CompressResult(src, out, before, len(data), similarity)


def compress_hwp(src: Path, level: Level, convert: Convert, out_dir: Path | None = None) -> CompressResult:
    """convert(src, out, 형식)으로 HWPX를 거쳐 줄인 뒤 다시 HWP로 저장(내장 rhwp 우선, 안 되면 한컴)."""
    before = src.stat().st_size
    with tempfile.TemporaryDirectory(prefix="dropconvert_") as td:
        as_hwpx = convert(src, Path(td) / "doc.hwpx", HWPX)
        data, similarity, changed = _shrink_hwpx(as_hwpx, level)
        if changed == 0:  # 무손실로 줄인 그림은 유사도가 1.0이므로 유사도가 아니라 바꾼 개수로 판단
            return CompressResult(src, None, before, before, 1.0,
                                  tr("문서 안 그림이 이미 작아서 화질을 지키며 더 줄일 수 없습니다"))
        shrunk = Path(td) / "shrunk.hwpx"
        shrunk.write_bytes(data)
        out = output_path(src, "compressed", ".hwp", out_dir)
        convert(shrunk, out, HWP)
    after = out.stat().st_size
    if after > before * (1 - MIN_SAVING):
        out.unlink(missing_ok=True)
        return CompressResult(src, None, before, before, 1.0,
                              tr("문서 안 그림이 이미 작아서 화질을 지키며 더 줄일 수 없습니다"))
    return CompressResult(src, out, before, after, similarity)
