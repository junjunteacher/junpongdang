"""영상 자르기·붙이기: Windows에 들어 있는 영상 편집 기능(MediaComposition)으로 MP4를 만든다.

따로 영상 엔진을 넣지 않아 앱 용량·라이선스·스마트 앱 컨트롤 걱정이 없다(연결은 pywinrt, MIT).
조각(Clip)마다 원본 파일과 남길 구간을 받아 순서대로 이어 H.264 MP4로 저장한다. 원본은 바꾸지 않는다.
Windows 편집기는 원본의 색 정보 표시를 결과에 옮기지 않아, 저장 뒤 첫 조각의 표시를 옮겨 적는다.
"""
from __future__ import annotations

import asyncio
import logging
import threading
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Callable

from ..i18n import tr
from ..recorder import read_colr, write_colr
from . import ConversionError
from .naming import unique_path

log = logging.getLogger(__name__)
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".wmv", ".avi", ".mkv", ".3gp"}
OUTPUT_SUFFIX = ".mp4"
MIN_CLIP_MS = 100  # 이보다 짧은 조각은 만들지 않는다

ProgressFn = Callable[[float], None]  # 0~100


def is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTS


@dataclass(frozen=True)
class Clip:
    """원본 영상에서 남길 구간(밀리초). end_ms는 원본 길이를 넘지 않게 부르는 쪽이 맞춘다."""
    path: Path
    start_ms: int
    end_ms: int

    @property
    def length_ms(self) -> int:
        return max(0, self.end_ms - self.start_ms)

    def checked(self, duration_ms: int) -> "Clip":
        """원본 길이 안으로 맞춘 새 조각. 너무 짧으면 ConversionError."""
        start = min(max(0, self.start_ms), duration_ms)
        end = min(max(start, self.end_ms), duration_ms)
        if end - start < MIN_CLIP_MS:
            raise ConversionError(tr("{name}: 남길 구간이 너무 짧습니다").format(name=self.path.name))
        return Clip(self.path, start, end)


def edited_path(first: Path) -> Path:
    """첫 영상 옆에 `이름_편집.mp4`(영어판은 `이름_edited.mp4`, 있으면 _1, _2…)."""
    return unique_path(first.with_name(f"{first.stem}{tr('_편집')}{OUTPUT_SUFFIX}"))


def total_ms(clips: list[Clip]) -> int:
    return sum(c.length_ms for c in clips)


async def _render(clips: list[Clip], out: Path, progress: ProgressFn | None, cancel: threading.Event | None) -> int:
    from winrt.windows.media.editing import MediaClip, MediaComposition, MediaTrimmingPreference
    from winrt.windows.storage import CreationCollisionOption, StorageFile, StorageFolder

    composition = MediaComposition()
    for clip in clips:
        file = await StorageFile.get_file_from_path_async(str(clip.path))
        media = await MediaClip.create_from_file_async(file)
        duration = int(media.original_duration.total_seconds() * 1000)
        clip = clip.checked(duration)
        media.trim_time_from_start = timedelta(milliseconds=clip.start_ms)
        media.trim_time_from_end = timedelta(milliseconds=duration - clip.end_ms)
        composition.clips.append(media)
    folder = await StorageFolder.get_folder_from_path_async(str(out.parent))
    target = await folder.create_file_async(out.name, CreationCollisionOption.REPLACE_EXISTING)
    operation = composition.render_to_file_async(target, MediaTrimmingPreference.PRECISE)
    if progress is not None:
        operation.progress = lambda _op, value: progress(float(value))
    watcher = None
    if cancel is not None:
        async def watch() -> None:
            while not cancel.is_set():
                await asyncio.sleep(0.2)
            operation.cancel()
        watcher = asyncio.ensure_future(watch())
    try:
        return int(await operation)
    finally:
        if watcher is not None:
            watcher.cancel()


def render(clips: list[Clip], out: Path | None = None, progress: ProgressFn | None = None,
           cancel: threading.Event | None = None) -> Path:
    """조각들을 이어 MP4로 저장하고 그 경로를 돌려준다. 실패하면 ConversionError(만들다 만 파일은 지운다)."""
    if not clips:
        raise ConversionError(tr("편집할 영상이 없습니다"))
    for clip in clips:
        if not clip.path.is_file():
            raise ConversionError(tr("영상을 찾을 수 없습니다: {name}").format(name=clip.path.name))
    out = out or edited_path(clips[0].path)
    try:
        failure = asyncio.run(_render(clips, out, progress, cancel))
    except ConversionError:
        out.unlink(missing_ok=True)
        raise
    except Exception as e:  # Windows 편집기 오류(지원하지 않는 형식·코덱 등)·취소
        out.unlink(missing_ok=True)
        if cancel is not None and cancel.is_set():
            raise ConversionError(tr("영상 저장을 취소했습니다")) from e
        log.warning("영상 편집 실패: %r", e)
        raise ConversionError(tr("이 영상은 편집할 수 없습니다(Windows가 열 수 없는 형식일 수 있습니다)")) from e
    if failure != 0 or not out.is_file() or out.stat().st_size == 0:
        out.unlink(missing_ok=True)
        raise ConversionError(tr("영상을 저장하지 못했습니다(오류 {code})").format(code=failure))
    _copy_color_tag(clips[0].path, out)
    return out


def _copy_color_tag(source: Path, out: Path) -> None:
    colr = read_colr(source)
    if colr is None:
        return
    try:
        write_colr(out, colr)
    except (OSError, ValueError) as e:
        log.warning("편집한 영상 색 정보 표시 실패: %r", e)
