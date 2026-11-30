"""화면 녹화: 파일 이름·영역 좌표·시간 표시 계산(화면 없이 시험할 수 있는 부분).

녹화 자체는 ui/screen_recorder.py가 Qt 멀티미디어(Windows 기본 H.264 인코더)로 한다.
"""
from __future__ import annotations

import struct
from datetime import datetime
from pathlib import Path

VIDEO_SUFFIX = ".mp4"
MIN_SIDE = 16  # 이보다 작은 영역은 녹화하지 않는다(인코더가 거부)


def recording_path(folder: Path, now: datetime) -> Path:
    """`녹화_날짜_시각.mp4`. 같은 이름이 있으면 ` (2)`, ` (3)`… 을 붙인다."""
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"녹화_{now:%Y-%m-%d_%H%M%S}"
    path, n = folder / f"{stem}{VIDEO_SUFFIX}", 2
    while path.exists():
        path, n = folder / f"{stem} ({n}){VIDEO_SUFFIX}", n + 1
    return path


def frame_rect(area: tuple[int, int, int, int], screen: tuple[int, int, int, int],
               frame: tuple[int, int]) -> tuple[int, int, int, int]:
    """고른 영역(화면 전체 논리 좌표)을 그 모니터 녹화 프레임의 픽셀 좌표로.

    H.264는 가로·세로가 짝수여야 해서 짝수로 내린다. 모니터 밖으로 나간 부분은 잘라 낸다.
    area·screen: (x, y, 너비, 높이), frame: 프레임 (너비, 높이).
    """
    ax, ay, aw, ah = area
    sx, sy, sw, sh = screen
    fw, fh = frame
    kx, ky = fw / sw, fh / sh
    left = max(0, round((ax - sx) * kx))
    top = max(0, round((ay - sy) * ky))
    right = min(fw, round((ax - sx + aw) * kx))
    bottom = min(fh, round((ay - sy + ah) * ky))
    width, height = max(0, right - left) // 2 * 2, max(0, bottom - top) // 2 * 2
    return left, top, width, height


def elapsed_text(ms: int) -> str:
    """녹화 시간 표시: 59:59까지는 `분:초`, 넘으면 `시:분:초`."""
    seconds = max(0, ms) // 1000
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


# ---- 녹화 파일의 색 정보 표시 ----
# Qt 녹화기는 화면(RGB)을 늘 BT.601 기준으로 영상 색(YUV)으로 바꾸는데, 파일에 그 사실을 적지 않는다.
# 표시가 없으면 재생 프로그램은 HD 크기 영상을 BT.709로 읽어 초록이 어둡고 빨강이 주황빛으로 보인다.
# 그래서 녹화가 끝나면 영상 설명(avc1)에 'colr' 상자(nclx: BT.709 원색·전송, BT.601 행렬, 제한 범위)를 넣는다.
_CONTAINERS = {b"moov", b"trak", b"mdia", b"minf", b"stbl"}
_VISUAL_ENTRY_FIELDS = 78  # avc1 상자 머리 뒤 고정 필드 길이(그 뒤에 avcC 등 하위 상자)
_COLR_BT601 = struct.pack(">I4s4sHHHB", 19, b"colr", b"nclx", 1, 1, 6, 0)


def _box(buf: bytes, i: int) -> tuple[int, bytes, int]:
    """(상자 크기, 종류, 머리 길이)."""
    size, kind = struct.unpack_from(">I4s", buf, i)
    if size == 1:
        return struct.unpack_from(">Q", buf, i + 8)[0], kind, 16
    return (len(buf) - i if size == 0 else size), kind, 8


def _children(buf: bytes, start: int, end: int):
    i = start
    while i + 8 <= end:
        size, kind, head = _box(buf, i)
        if size < head or i + size > end:
            raise ValueError("상자 크기가 맞지 않습니다")
        yield i, size, kind, head
        i += size


def _find_video_entry(buf: bytes) -> tuple[list[int], int, int]:
    """(조상 상자 위치들, avc1 위치, avc1 크기). 영상 트랙이 없으면 ValueError."""
    for moov, msize, kind, head in _children(buf, 0, len(buf)):
        if kind != b"moov":
            continue
        for trak, tsize, tkind, thead in _children(buf, moov + head, moov + msize):
            if tkind != b"trak":
                continue
            path, cur, end, hd = [moov, trak], trak, trak + tsize, thead
            for want in (b"mdia", b"minf", b"stbl", b"stsd"):
                found = next(((i, s, h) for i, s, k, h in _children(buf, cur + hd, end) if k == want), None)
                if found is None:
                    break
                cur, size, hd = found
                end = cur + size
                path.append(cur)
            else:
                for entry, esize, ekind, ehead in _children(buf, cur + hd + 8, end):  # stsd: 버전·개수 8바이트
                    if ekind in (b"avc1", b"avc3"):
                        return path, entry, esize
    raise ValueError("영상 트랙(avc1)을 찾지 못했습니다")


def _shift_chunk_offsets(buf: bytearray, delta: int) -> None:
    """moov가 mdat 앞에 있으면 영상·소리 데이터 위치(stco·co64)를 delta만큼 민다."""
    def walk(start: int, end: int) -> None:
        for i, size, kind, head in _children(buf, start, end):
            if kind in _CONTAINERS:
                walk(i + head, i + size)
            elif kind in (b"stco", b"co64"):
                count = struct.unpack_from(">I", buf, i + head + 4)[0]
                fmt, width = (">I", 4) if kind == b"stco" else (">Q", 8)
                for n in range(count):
                    at = i + head + 8 + n * width
                    struct.pack_into(fmt, buf, at, struct.unpack_from(fmt, buf, at)[0] + delta)
    walk(0, len(buf))


def read_colr(path: Path) -> bytes | None:
    """영상 설명(avc1)에 든 색 정보 상자('colr') 그대로. 없거나 읽을 수 없으면 None."""
    try:
        buf = path.read_bytes()
        _, entry, esize = _find_video_entry(buf)
        for i, size, kind, _ in _children(buf, entry + 8 + _VISUAL_ENTRY_FIELDS, entry + esize):
            if kind == b"colr":
                return bytes(buf[i:i + size])
    except (OSError, ValueError, struct.error):
        return None
    return None


def write_colr(path: Path, colr: bytes) -> bool:
    """영상 설명(avc1)에 색 정보 상자를 넣는다. 이미 있으면 바꾸지 않는다(False). 실패하면 ValueError·OSError."""
    buf = bytearray(path.read_bytes())
    ancestors, entry, esize = _find_video_entry(buf)
    if any(k == b"colr" for _, _, k, _ in _children(buf, entry + 8 + _VISUAL_ENTRY_FIELDS, entry + esize)):
        return False
    for at in ancestors + [entry]:
        if struct.unpack_from(">I", buf, at)[0] == 1:
            raise ValueError("64비트 크기 상자는 고치지 않습니다")
    delta = len(colr)
    moov = ancestors[0]
    mdat_after = any(k == b"mdat" and i > moov for i, _, k, _ in _children(buf, 0, len(buf)))
    for at in ancestors + [entry]:
        struct.pack_into(">I", buf, at, struct.unpack_from(">I", buf, at)[0] + delta)
    buf[entry + esize:entry + esize] = colr
    if mdat_after:
        _shift_chunk_offsets(buf, delta)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(buf)
    tmp.replace(path)
    return True


def tag_bt601(path: Path) -> bool:
    """녹화 파일에 BT.601 색 정보 표시를 넣는다. 이미 있으면 바꾸지 않는다(False). 실패하면 ValueError·OSError."""
    return write_colr(path, _COLR_BT601)
