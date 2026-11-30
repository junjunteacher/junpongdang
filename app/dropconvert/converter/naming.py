from __future__ import annotations

import os
from pathlib import Path


def write_atomic(path: Path, data: bytes) -> Path:
    """같은 폴더의 임시 파일에 다 쓴 뒤 이름을 바꾼다. 도중에 실패해도 깨진 결과 파일이 남지 않는다."""
    tmp = path.with_name(f".{path.name}.part")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return path


def unique_path(path: Path) -> Path:
    """이미 존재하면 `이름_1.ext`, `이름_2.ext` ... 형태로 겹치지 않는 경로를 돌려준다."""
    if not path.exists():
        return path
    n = 1
    while True:
        candidate = path.with_name(f"{path.stem}_{n}{path.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def output_path(src: Path, tag: str, ext: str, out_dir: Path | None = None) -> Path:
    """원본 옆(또는 out_dir)에 `원본이름_tag.ext` 경로를 만든다. 원본은 절대 덮어쓰지 않는다."""
    folder = out_dir or src.parent
    return unique_path(folder / f"{src.stem}_{tag}{ext}")


def unique_dir(path: Path) -> Path:
    if not path.exists():
        return path
    n = 1
    while (candidate := path.with_name(f"{path.name}_{n}")).exists():
        n += 1
    return candidate
