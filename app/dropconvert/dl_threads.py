"""스레드(Threads) 영상 받기: yt-dlp에 스레드 지원이 없어 공개 글의 페이지를 직접 읽는다.

공개 글 페이지에 들어 있는 영상 주소(video_versions·og:video)를 찾아 MP4를 받는다.
- 로그인해야 보이는 글, 사진만 있는 글은 받지 못한다(안내만 한다).
- 여러 영상이 있는 글은 글 본문의 영상만(답글·추천 글 영상은 빼려고 글 코드 근처의 영상을 먼저 고른다).
스레드 페이지 구조가 바뀌면 이 파일의 정규식만 고치면 된다.
"""
from __future__ import annotations

import html
import json
import re
import ssl
import threading
import urllib.request
from pathlib import Path
from typing import Callable

from . import dl_engine

UAS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",  # 미리보기용 요약을 주는 경우가 있다
)
MAX_HTML = 8 * 1024 * 1024

_VIDEO_VERSIONS = re.compile(r'"video_versions"\s*:\s*\[(.*?)\]', re.S)
_URL_IN = re.compile(r'"url"\s*:\s*"((?:[^"\\]|\\.)+)"')
_OG_VIDEO = re.compile(r'<meta[^>]+property="og:video(?::secure_url|:url)?"[^>]+content="([^"]+)"', re.I)
_OG_TITLE = re.compile(r'<meta[^>]+property="og:(?:description|title)"[^>]+content="([^"]*)"', re.I)
_CODE = re.compile(r"/post/([A-Za-z0-9_-]+)")


class ThreadsError(Exception):
    pass


def is_threads(url: str) -> bool:
    return dl_engine.site_of(url)[0] == "threads"


def post_code(url: str) -> str:
    m = _CODE.search(url)
    return m.group(1) if m else ""


def _unescape(s: str) -> str:
    try:
        return json.loads(f'"{s}"')
    except ValueError:
        return s.replace("\\/", "/").replace("\\u0026", "&")


def find_videos(page: str, code: str = "") -> list[str]:
    """페이지 글에서 영상 주소를 찾는다. 글 코드가 있으면 그 코드가 처음 나온 뒤의 영상을 앞에 둔다."""
    blocks: list[tuple[int, str]] = []
    for m in _VIDEO_VERSIONS.finditer(page):
        urls = [_unescape(u) for u in _URL_IN.findall(m.group(1))]
        urls = [u for u in urls if u.startswith("https://")]
        if urls:
            blocks.append((m.start(), urls[0]))  # 첫 번째가 가장 좋은 화질
    if code and blocks:
        at = page.find(f'"code":"{code}"')
        if at >= 0:
            # 글 코드 근처(앞뒤)에서 가까운 순으로
            blocks.sort(key=lambda b: abs(b[0] - at))
    found: list[str] = []
    for _, u in blocks:
        if u not in found:
            found.append(u)
    for u in _OG_VIDEO.findall(page):
        u = html.unescape(u)
        if u.startswith("https://") and u not in found:
            found.append(u)
    return found


def find_title(page: str) -> str:
    m = _OG_TITLE.search(page)
    return html.unescape(m.group(1)).strip() if m else ""


def _get(url: str, ua: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
                                               "Accept": "text/html,application/xhtml+xml"})
    with urllib.request.urlopen(req, timeout=dl_engine.TIMEOUT_S, context=ssl.create_default_context()) as res:
        return res.read(MAX_HTML).decode("utf-8", errors="replace")


def safe_name(text: str, limit: int = 60) -> str:
    text = re.sub(r"[\\/:*?\"<>|\r\n\t]+", " ", text).strip().strip(".")
    text = re.sub(r"\s+", " ", text)
    return text[:limit].rstrip() or "threads"


def download(url: str, folder: Path, on_event: Callable[[dl_engine.Event], None],
             cancel: threading.Event | None = None) -> dl_engine.Result:
    code = post_code(url)
    page_url = url.replace("threads.net", "threads.com")
    videos: list[str] = []
    title = ""
    last_error = ""
    for ua in UAS:
        try:
            page = _get(page_url, ua)
        except OSError as e:
            last_error = repr(e)
            continue
        title = title or find_title(page)
        videos = find_videos(page, code)
        if videos:
            break
    if not videos:
        msg = ("이 글에서 영상을 찾지 못했습니다. 사진만 있는 글이거나, 로그인해야 보이는 글일 수 있습니다."
               if not last_error else "스레드에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요.")
        return dl_engine.Result(False, error=last_error or "no video", message=msg)
    title = title or f"threads {code}"
    on_event(dl_engine.Event("title", title))
    target = folder / f"{safe_name(title)} [{code or 'threads'}].mp4"
    n = 1
    while target.exists():
        n += 1
        target = folder / f"{safe_name(title)} [{code or 'threads'}] ({n}).mp4"

    def progress(done: int, total: int) -> None:
        on_event(dl_engine.Event("progress", done=done, total=total, stream="mp4"))

    try:
        dl_engine.fetch(videos[0], target, progress, cancel,
                        headers={"User-Agent": UAS[0], "Referer": "https://www.threads.com/"})
    except dl_engine.Cancelled:
        return dl_engine.Result(False, cancelled=True, message="취소했습니다.")
    except OSError as e:
        return dl_engine.Result(False, error=repr(e), message="영상 파일을 받지 못했습니다. 잠시 뒤 다시 해 보세요.")
    on_event(dl_engine.Event("file", str(target)))
    return dl_engine.Result(True, files=[target], title=title)
