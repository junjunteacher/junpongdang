"""영상 받기(준퐁당 1.1): 유튜브·인스타그램·페이스북·틱톡 등은 yt-dlp, 스레드는 직접 읽는다(dl_threads).

Qt를 불러오지 않는 순수 로직이다(화면은 ui/download_window.py).
부품(yt-dlp·Deno·FFmpeg)은 앱 안에 묶지 않고 처음 쓸 때 사용자 폴더에 내려받는다:
- 유튜브가 방식을 바꾸면 yt-dlp만 새로 받으면 된다(준퐁당 전체를 다시 배포하지 않는다).
- yt-dlp(Unlicense), Deno(MIT), FFmpeg(GPL, 별도 실행 파일) 모두 따로 실행되는 프로그램이라 라이선스가 섞이지 않는다.
부품 위치: %LOCALAPPDATA%\\JunPongdang\\engine
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import ssl
import subprocess
import sys
import threading
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import APP_ID, __version__

log = logging.getLogger(__name__)

TIMEOUT_S = 30
CHUNK = 256 * 1024
USER_AGENT = f"{APP_ID}/{__version__}"


# ---- 부품 위치 ----
def engine_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / APP_ID / "engine"


def ytdlp_path() -> Path:
    override = os.environ.get("JUNPONGDANG_YTDLP")  # 시험용(리눅스에서 시스템 yt-dlp를 쓸 때)
    return Path(override) if override else engine_dir() / "yt-dlp.exe"


def ffmpeg_dir() -> Path:
    override = os.environ.get("JUNPONGDANG_FFMPEG_DIR")  # 시험용(리눅스 FFmpeg)
    return Path(override) if override else engine_dir() / "ffmpeg"


def ffmpeg_exe(name: str = "ffmpeg") -> Path:
    """ffmpeg / ffprobe 실행 파일 경로(Windows는 .exe)."""
    d = ffmpeg_dir()
    exe = d / f"{name}.exe"
    return exe if exe.exists() or sys.platform == "win32" else d / name


def deno_path() -> Path:
    return engine_dir() / "deno.exe"


def has_ytdlp() -> bool:
    return ytdlp_path().exists() or bool(os.environ.get("JUNPONGDANG_YTDLP"))


def has_ffmpeg() -> bool:
    return (ffmpeg_dir() / "ffmpeg.exe").exists() or (ffmpeg_dir() / "ffmpeg").exists()


def has_deno() -> bool:
    return deno_path().exists()


@dataclass(frozen=True)
class Part:
    key: str
    name: str          # 화면에 보이는 이름
    url: str
    size_mb: int       # 대략(진행률 표시가 총량을 못 받을 때 안내용)
    zip_members: str = ""  # zip이면 꺼낼 파일 정규식(경로 끝 기준). 비어 있으면 받은 파일 그대로
    target: str = ""       # engine_dir 기준 저장 위치(파일 또는 폴더)


PARTS = (
    Part("ytdlp", "yt-dlp", "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe", 23,
         target="yt-dlp.exe"),
    Part("deno", "Deno", "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip",
         41, zip_members=r"(^|/)deno\.exe$", target="."),
    Part("ffmpeg", "FFmpeg",
         "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl-shared.zip",
         88, zip_members=r"/bin/(ffmpeg\.exe|ffprobe\.exe|[^/]+\.dll)$", target="ffmpeg"),
)


def missing_parts() -> list[Part]:
    have = {"ytdlp": ytdlp_path().exists(), "deno": has_deno(), "ffmpeg": has_ffmpeg()}
    return [p for p in PARTS if not have[p.key]]


class Cancelled(Exception):
    pass


def fetch(url: str, dest: Path, progress: Callable[[int, int], None] | None = None,
          cancel: threading.Event | None = None, headers: dict | None = None) -> Path:
    """https 주소를 dest로 받는다(임시 파일에 받은 뒤 바꿔치기). 학교망: Windows 인증서·프록시 설정을 따른다."""
    if not url.startswith("https://"):
        raise ValueError(f"https가 아닌 주소는 받지 않습니다: {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S, context=ssl.create_default_context()) as res, \
            open(tmp, "wb") as f:
        total = int(res.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancel is not None and cancel.is_set():
                f.close()
                tmp.unlink(missing_ok=True)
                raise Cancelled()
            chunk = res.read(CHUNK)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    os.replace(tmp, dest)
    return dest


def install_part(part: Part, progress: Callable[[int, int], None] | None = None,
                 cancel: threading.Event | None = None) -> None:
    base = engine_dir()
    base.mkdir(parents=True, exist_ok=True)
    if not part.zip_members:
        fetch(part.url, base / part.target, progress, cancel)
        return
    archive = fetch(part.url, base / f"{part.key}.zip", progress, cancel)
    try:
        out = (base / part.target).resolve()
        if part.target != ".":
            shutil.rmtree(out, ignore_errors=True)  # 옛 판 DLL이 섞이지 않게
        out.mkdir(parents=True, exist_ok=True)
        pat = re.compile(part.zip_members, re.IGNORECASE)
        found = 0
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                if info.is_dir() or not pat.search(info.filename):
                    continue
                name = Path(info.filename).name  # 폴더 구조는 버리고 이름만(zip-slip 차단)
                with z.open(info) as src, open(out / name, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                found += 1
        if not found:
            raise OSError(f"{part.name} 압축 파일에서 실행 파일을 찾지 못했습니다")
    finally:
        archive.unlink(missing_ok=True)


# ---- 주소 ----
_URL = re.compile(r"https?://[^\s<>\"'()\[\]{}]+", re.IGNORECASE)
SITES = (  # (키, 화면 이름, 호스트 정규식)
    ("youtube", "YouTube", r"(^|\.)(youtube\.com|youtu\.be|youtube-nocookie\.com)$"),
    ("threads", "Threads", r"(^|\.)threads\.(net|com)$"),
    ("instagram", "Instagram", r"(^|\.)(instagram\.com|instagr\.am)$"),
    ("facebook", "Facebook", r"(^|\.)(facebook\.com|fb\.watch|fb\.com)$"),
    ("tiktok", "TikTok", r"(^|\.)tiktok\.com$"),
    ("x", "X", r"(^|\.)(x\.com|twitter\.com)$"),
    ("naver", "NAVER TV", r"(^|\.)(tv\.naver\.com|naver\.me)$"),
)


def find_urls(text: str) -> list[str]:
    """붙여 넣은 글에서 주소만 골라낸다(순서 유지, 중복 제거). 끝의 마침표·쉼표는 뗀다."""
    seen: list[str] = []
    for m in _URL.finditer(text or ""):
        u = m.group(0).rstrip(".,;:!?…'\"")
        if u not in seen:
            seen.append(u)
    return seen


def host_of(url: str) -> str:
    m = re.match(r"https?://([^/:?#]+)", url, re.IGNORECASE)
    return (m.group(1) if m else "").lower()


def site_of(url: str) -> tuple[str, str]:
    host = host_of(url)
    for key, name, pat in SITES:
        if re.search(pat, host):
            return key, name
    return "other", host or "?"


# ---- 형식 ----
@dataclass(frozen=True)
class Format:
    key: str
    label: str
    audio_only: bool = False


FORMATS = (
    Format("mp4", "MP4 1080p (PPT·한글에서 잘 열림)"),
    Format("mp4_720", "MP4 720p (가볍게)"),
    Format("best", "최고 화질 (4K까지, 용량 큼)"),
    Format("mp3", "MP3 소리만", audio_only=True),
    Format("m4a", "M4A 소리만 (변환 없이 원음)", audio_only=True),
)
FORMAT_KEYS = tuple(f.key for f in FORMATS)
COOKIE_BROWSERS = ("", "firefox", "whale", "edge", "chrome")  # yt-dlp --cookies-from-browser 이름


def format_args(fmt: str, ffmpeg: bool) -> list[str]:
    """yt-dlp 형식 옵션. FFmpeg가 없으면 합치기·변환이 필요 없는 한 파일짜리로 받는다."""
    if fmt in ("mp3", "m4a"):
        if fmt == "mp3" and ffmpeg:
            return ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", "0"]
        if ffmpeg:
            return ["-f", "ba[ext=m4a]/ba/b", "-x", "--audio-format", "m4a"]
        return ["-f", "ba[ext=m4a]/ba[acodec^=mp4a]/b[ext=mp4]/b"]
    if not ffmpeg:
        return ["-f", "b[ext=mp4]/b"]
    if fmt == "best":
        return ["-f", "bv*+ba/b", "-S", "res,fps,ext:mp4:m4a", "--merge-output-format", "mp4"]
    height = 720 if fmt == "mp4_720" else 1080
    # H.264+AAC를 먼저 고른다: PowerPoint·한글·학교 PC 기본 플레이어에서 바로 재생된다
    return ["-f", f"bv*[height<={height}]+ba/b[height<={height}]/b",
            "-S", "vcodec:h264,res,acodec:aac", "--merge-output-format", "mp4"]


TITLE_TAG = "JPTITLE\t"
FILE_TAG = "JPFILE\t"
PROG_TAG = "JPPROG\t"


def build_args(url: str, fmt: str, folder: Path, *, ffmpeg: bool | None = None, deno: bool | None = None,
               cookies: str = "", insecure: bool = False, playlist: bool = False) -> list[str]:
    ffmpeg = has_ffmpeg() if ffmpeg is None else ffmpeg
    deno = has_deno() if deno is None else deno
    args = [str(ytdlp_path()),
            "--encoding", "utf-8", "--newline", "--progress", "--no-colors", "--ignore-config",
            "--no-mtime",  # 받은 시각을 파일 시각으로(최근 파일로 보이게)
            "--windows-filenames", "--trim-filenames", "120",
            "-P", str(folder), "-o", "%(title).90B [%(id)s].%(ext)s",
            "--no-simulate",
            "--print", f"before_dl:{TITLE_TAG}%(title)s",
            "--print", f"after_move:{FILE_TAG}%(filepath)s",
            "--progress-template",
            f"download:{PROG_TAG}%(info.format_id)s\t%(progress.downloaded_bytes)s\t%(progress.total_bytes)s"
            f"\t%(progress.total_bytes_estimate)s\t%(progress.speed)s\t%(progress.eta)s"]
    args += ["--yes-playlist"] if playlist else ["--no-playlist"]
    if ffmpeg:
        args += ["--ffmpeg-location", str(ffmpeg_dir())]
    if deno:
        args += ["--js-runtimes", f"deno:{deno_path()}"]
    if cookies:
        args += ["--cookies-from-browser", cookies]
    if insecure:
        args += ["--no-check-certificates"]
    args += format_args(fmt, ffmpeg)
    args += ["--", url]
    return args


# ---- yt-dlp 출력 읽기 ----
@dataclass
class Event:
    kind: str                 # title / progress / file / error / warning / info
    text: str = ""
    done: int = 0
    total: int = 0
    speed: float = 0.0
    eta: int = -1
    stream: str = ""


def _num(s: str) -> float:
    try:
        return float(s)
    except ValueError:
        return 0.0


def parse_line(line: str) -> Event | None:
    line = line.rstrip("\r\n")
    if not line:
        return None
    if line.startswith(TITLE_TAG):
        return Event("title", line[len(TITLE_TAG):])
    if line.startswith(FILE_TAG):
        return Event("file", line[len(FILE_TAG):])
    if line.startswith(PROG_TAG):
        parts = (line[len(PROG_TAG):].split("\t") + [""] * 6)[:6]
        fid, done, total, est, speed, eta = parts
        total_n = int(_num(total) or _num(est))
        return Event("progress", done=int(_num(done)), total=total_n, speed=_num(speed),
                     eta=int(_num(eta)) if eta not in ("", "NA", "None") else -1, stream=fid)
    if line.startswith("ERROR:"):
        return Event("error", line[6:].strip())
    if line.startswith("WARNING:"):
        return Event("warning", line[8:].strip())
    m = re.match(r"\[download\] (.+) has already been downloaded", line)
    if m:
        return Event("file", m.group(1).strip())
    m = re.match(r'\[(?:Merger|ExtractAudio|VideoConvertor)\] (?:Merging formats into|Destination:) "?(.+?)"?$', line)
    if m:
        return Event("info", "합치는 중" if "Merg" in line else "변환하는 중")
    return Event("info", line)


_ERRORS = (  # (찾을 글자, 안내) — 위에서부터 먼저 맞는 것
    ("CERTIFICATE_VERIFY_FAILED", "인증서 확인에 실패했습니다. 학교망 보안 장비 때문일 수 있습니다. "
                                  "아래 [고급]의 '인증서 오류 무시'를 켜고 다시 받아 보세요."),
    ("Sign in to confirm", "유튜브가 로봇 확인을 요구합니다. 잠시 뒤 다시 하거나, [고급]에서 로그인한 브라우저를 골라 보세요."),
    ("cookie database", "브라우저 로그인 정보를 읽지 못했습니다. 그 브라우저를 모두 닫고 다시 하거나 다른 브라우저(파이어폭스 권장)를 고르세요."),
    ("decrypt", "브라우저 로그인 정보를 읽지 못했습니다(크롬·엣지는 보안 때문에 막힐 수 있음). 파이어폭스로 로그인해 고르세요."),
    ("Could not copy", "브라우저가 켜져 있어 로그인 정보를 읽지 못했습니다. 그 브라우저를 모두 닫고 다시 받아 보세요."),
    ("Private video", "비공개 영상이라 받을 수 없습니다."),
    ("members-only", "채널 멤버십 전용 영상이라 받을 수 없습니다."),
    ("confirm your age", "연령 제한 영상입니다. [고급]에서 로그인한 브라우저를 골라야 받을 수 있습니다."),
    ("Video unavailable", "영상을 볼 수 없는 상태입니다(삭제·비공개·지역 제한)."),
    ("--cookies", "로그인해야 볼 수 있는 글입니다. [고급]에서 로그인한 브라우저를 골라 보세요."),
    ("Unsupported URL", "지원하지 않는 주소입니다. 글(게시물) 하나의 주소를 복사했는지 확인하세요."),
    ("is not a valid URL", "주소 모양이 올바르지 않습니다."),
    ("HTTP Error 403", "사이트가 받기를 막았습니다(403). [고급] → 엔진 업데이트 후 다시 해 보세요."),
    ("HTTP Error 429", "너무 자주 받아서 사이트가 잠시 막았습니다. 몇 분 뒤 다시 해 보세요."),
    ("ffmpeg", "FFmpeg 부품이 없거나 손상되었습니다. [부품 설치]를 다시 눌러 주세요."),
    ("HTTP Error 404", "영상을 찾을 수 없습니다(404). 주소가 맞는지 확인해 주세요."),
    ("getaddrinfo failed", "인터넷에 연결되어 있지 않습니다(망분리 PC에서는 받을 수 없습니다)."),
    ("Unable to download", "사이트에서 내용을 가져오지 못했습니다. 주소와 인터넷 연결을 확인해 주세요."),
    ("timed out", "연결 시간이 초과되었습니다. 인터넷 연결을 확인해 주세요."),
)


def friendly_error(text: str) -> str:
    low = text.lower()
    for needle, msg in _ERRORS:
        if needle.lower() in low:
            return msg
    return text[:300] or "알 수 없는 오류로 받지 못했습니다."


@dataclass
class Result:
    ok: bool
    files: list[Path] = field(default_factory=list)
    title: str = ""
    error: str = ""      # 원문(로그용)
    message: str = ""    # 화면 안내
    cancelled: bool = False


def _creationflags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def run_ytdlp(args: list[str], on_event: Callable[[Event], None],
              cancel: threading.Event | None = None, folder: Path | None = None) -> Result:
    """yt-dlp를 콘솔 창 없이 실행하고 한 줄씩 읽어 on_event로 넘긴다.
    취소하면 folder에 이번에 생긴 받다 만 조각(.part·.ytdl)을 지운다."""
    import time
    started = time.time() - 2
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    try:
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                creationflags=_creationflags(), env=env, bufsize=1,
                                encoding="utf-8", errors="replace")
    except OSError as e:
        return Result(False, error=repr(e), message="yt-dlp를 실행하지 못했습니다. [부품 설치]를 다시 눌러 주세요.")
    res = Result(False)
    errors: list[str] = []
    finished = threading.Event()
    if cancel is not None:
        def watch():
            while not finished.is_set():
                if cancel.wait(0.3):
                    if proc.poll() is None:
                        proc.kill()
                    return
        threading.Thread(target=watch, daemon=True).start()
    assert proc.stdout is not None
    for line in proc.stdout:
        ev = parse_line(line)
        if ev is None:
            continue
        if ev.kind == "title":
            res.title = ev.text
        elif ev.kind == "file":
            p = Path(ev.text)
            if p not in res.files:
                res.files.append(p)
        elif ev.kind == "error":
            errors.append(ev.text)
            log.info("yt-dlp 오류: %s", ev.text)
        on_event(ev)
    code = proc.wait()
    finished.set()
    if cancel is not None and cancel.is_set():
        res.cancelled = True
        res.message = "취소했습니다."
        if folder is not None:
            time.sleep(0.3)  # 프로세스가 파일을 놓을 때까지
            for f in list(folder.glob("*.part")) + list(folder.glob("*.ytdl")) + list(folder.glob("*.part-Frag*")):
                try:
                    if f.stat().st_mtime >= started:
                        f.unlink()
                except OSError:
                    pass
        return res
    res.files = [f for f in res.files if f.exists()] or res.files
    res.ok = code == 0 and bool(res.files)
    if not res.ok:
        res.error = "\n".join(errors) or f"yt-dlp 종료 코드 {code}"
        res.message = friendly_error(res.error)
    return res


def update_ytdlp(progress: Callable[[int, int], None] | None = None,
                 cancel: threading.Event | None = None) -> str:
    """yt-dlp만 새로 받는다(유튜브가 바뀌어 안 받아질 때). 새 버전 문자열을 돌려준다."""
    install_part(PARTS[0], progress, cancel)
    return ytdlp_version()


def ytdlp_version() -> str:
    if not has_ytdlp():
        return ""
    try:
        out = subprocess.run([str(ytdlp_path()), "--version"], capture_output=True, text=True, timeout=30,
                             creationflags=_creationflags())
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
