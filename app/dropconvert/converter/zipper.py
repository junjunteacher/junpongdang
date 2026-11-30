"""ZIP 묶기·풀기(준퐁당). 표준 라이브러리 zipfile만 쓴다.

묶기: 놓은 파일·폴더를 하나의 ZIP으로(폴더는 안의 모든 파일을 상대 경로 그대로). 이름은 첫 항목 이름을 따른다.
      한 폴더만 놓으면 `폴더이름.zip`, 그 밖에는 `첫이름_bundle.zip`. 같은 이름이 있으면 _1, _2…(naming.unique_path).
풀기: `이름` 폴더(있으면 `이름_1`…)에 푼다. 한글 Windows(알집·탐색기)로 만든 ZIP은 파일 이름이 CP949라
      zipfile이 기본으로는 cp437로 잘못 읽는다: metadata_encoding="cp949"로 연다(UTF-8 표시가 있는 항목은 그대로). 폴더 밖으로 나가는 경로(zip slip)는 막는다.
"""
from __future__ import annotations

import os
import zipfile
from collections.abc import Callable
from pathlib import Path

from ..i18n import tr
from . import ConversionError
from .naming import unique_dir, unique_path

_SKIP_NAMES = {"Thumbs.db", "desktop.ini", ".DS_Store"}


def _walk(root: Path) -> list[tuple[Path, str]]:
    """폴더 안의 모든 파일과 ZIP 안에서의 이름(폴더 이름부터)."""
    items: list[tuple[Path, str]] = []
    for base, dirs, files in os.walk(root):
        dirs.sort()
        rel_base = Path(base).relative_to(root.parent)
        if not files and not dirs:  # 빈 폴더도 남긴다
            items.append((Path(base), rel_base.as_posix() + "/"))
        for name in sorted(files):
            if name in _SKIP_NAMES:
                continue
            items.append((Path(base) / name, (rel_base / name).as_posix()))
    return items


def zip_name(paths: list[Path], out_dir: Path | None = None) -> Path:
    first = paths[0]
    folder = out_dir or first.parent
    if len(paths) == 1 and first.is_dir():
        return unique_path(folder / f"{first.name}.zip")
    return unique_path(folder / f"{first.stem}_bundle.zip")


def _unique_arcname(arcname: str, seen: set[str]) -> str:
    if arcname not in seen:
        return arcname
    stem, dot, ext = arcname.rpartition(".")
    if not dot or "/" in ext:
        stem, dot, ext = arcname, "", ""
    n = 2
    while (candidate := f"{stem}_{n}{dot}{ext}") in seen:
        n += 1
    return candidate


def pack_zip(paths: list[Path], out_dir: Path | None = None, should_stop: Callable[[], bool] | None = None) -> Path:
    if not paths:
        raise ConversionError(tr("묶을 파일이 없습니다"))
    out = zip_name(paths, out_dir)
    entries: list[tuple[Path, str]] = []
    seen: set[str] = set()
    for p in paths:
        if p.is_dir():
            entries += _walk(p)
        elif p.is_file():
            entries.append((p, p.name))
    if not entries:
        raise ConversionError(tr("묶을 파일이 없습니다"))
    tmp = out.with_name(f".{out.name}.part")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for src, arcname in entries:
                if should_stop and should_stop():
                    raise ConversionError(tr("취소했습니다"))
                arcname = _unique_arcname(arcname, seen)  # 같은 이름의 파일을 두 폴더에서 끌어온 경우 _2, _3…
                seen.add(arcname)
                if arcname.endswith("/"):
                    zf.writestr(zipfile.ZipInfo(arcname), b"")
                elif os.path.abspath(src) == os.path.abspath(tmp):
                    continue  # 만들고 있는 자기 자신은 넣지 않는다
                else:
                    zf.write(src, arcname)
        os.replace(tmp, out)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return out


def _safe_target(folder: Path, name: str) -> Path | None:
    """folder 밖으로 나가는 이름(../, 절대 경로, 드라이브)은 None."""
    name = name.replace("\\", "/")
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts) or ":" in parts[0]:
        return None
    target = folder.joinpath(*parts)
    try:
        target.resolve().relative_to(folder.resolve())
    except ValueError:
        return None
    return target


def unpack_zip(src: Path, out_dir: Path | None = None) -> tuple[Path, int]:
    """ZIP을 `이름` 폴더에 푼다. (폴더, 푼 파일 수)."""
    try:
        # UTF-8 표시(0x800)가 없는 이름은 cp949로 읽는다(한글 Windows·알집이 만든 ZIP). 표시가 있으면 UTF-8 그대로
        zf = zipfile.ZipFile(src, metadata_encoding="cp949")
    except (zipfile.BadZipFile, OSError, UnicodeDecodeError) as e:
        raise ConversionError(tr("ZIP 파일을 열 수 없습니다: {name}").format(name=src.name)) from e
    folder = unique_dir((out_dir or src.parent) / src.stem)
    count = 0
    with zf:
        if any(i.flag_bits & 0x1 for i in zf.infolist()):
            raise ConversionError(tr("암호가 걸린 ZIP은 풀 수 없습니다: {name}").format(name=src.name))
        folder.mkdir(parents=True)
        for info in zf.infolist():
            name = info.filename
            target = _safe_target(folder, name)
            if target is None:
                continue
            if name.endswith("/") or info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as f, open(target, "wb") as o:
                while chunk := f.read(1 << 20):
                    o.write(chunk)
            count += 1
    return folder, count
