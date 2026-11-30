"""영상 용량 줄이기(준퐁당 1.2): FFmpeg로 다시 압축하되 화질을 숫자로 확인한다.

원칙(이미지·PDF 압축과 같다)
1. 원본은 바꾸지 않는다. 결과는 `이름_small.mp4`.
2. 다시 압축한 뒤 원본과 같은 장면 몇 개를 뽑아 화질 유사도(SSIM)를 잰다. 기준 밑이면 경고한다.
3. 결과가 원본보다 5% 이상 작지 않으면(이미 잘 압축된 영상) 결과를 버리고 원본을 유지한다.
4. 기본은 H.264+AAC MP4: PowerPoint·한글·학교 PC 기본 플레이어에서 바로 열린다. H.265는 고를 때만.

방식
- 화질 우선(고화질·균형·작게): CRF(화질 고정) 압축. 원본이 필요 이상으로 큰 영상(휴대폰 촬영·화면 녹화)일수록 많이 준다.
- 목표 용량: "100MB 이하"처럼 정하면 비트레이트를 계산해 2번 읽어 압축(2-pass)한다. 너무 작으면 해상도를 낮춘다.
- 그래픽 카드(NVIDIA·Intel·AMD) 인코더가 있으면 '빠르게'를 골랐을 때만 쓴다(같은 용량에서 화질은 조금 낮다).
FFmpeg는 영상 받기와 같은 부품(dl_engine.ffmpeg_dir)을 쓴다.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .. import dl_engine
from ..i18n import tr
from .naming import output_path

log = logging.getLogger(__name__)

MIN_SAVING = 0.05
SAMPLE_POINTS = (0.12, 0.38, 0.62, 0.88)  # 화질 비교에 쓸 장면(길이 비율)
COMPARE_LONG_SIDE = 960                    # 비교는 이 크기로 줄여서(속도)
AUDIO_KBPS = 128
MIN_VIDEO_KBPS = 120

ProgressFn = Callable[[float, str], None]  # 0~1, 단계 글


@dataclass(frozen=True)
class Preset:
    key: str
    label: str
    crf: int           # x264 기준(H.265는 +4)
    min_ssim: float    # 이보다 낮으면 경고


PRESETS = {
    "high": Preset("high", "고화질 (조금 줄이기)", 20, 0.965),
    "balanced": Preset("balanced", "균형 (추천)", 23, 0.95),
    "small": Preset("small", "가장 작게", 27, 0.92),
}
MODES = ("high", "balanced", "small", "target")
ACTION_MODES = {"compress_high": "high", "compress_balanced": "balanced", "compress_max": "small"}
HEIGHTS = (0, 1080, 720, 480)  # 0 = 원본 그대로


@dataclass
class Options:
    mode: str = "balanced"
    target_mb: float = 100.0
    height: int = 0            # 0 = 원본
    codec: str = "h264"        # h264 / hevc
    fast: bool = False         # 그래픽 카드 인코더
    audio: str = "keep"        # keep / remove


@dataclass
class Info:
    path: Path
    duration: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 30.0
    vcodec: str = ""
    acodec: str = ""
    abitrate: int = 0          # bps
    size: int = 0
    has_audio: bool = False
    has_video: bool = False

    @property
    def total_kbps(self) -> float:
        return self.size * 8 / 1000 / self.duration if self.duration else 0.0


@dataclass
class Result:
    ok: bool
    src: Path
    out: Path | None = None
    before: int = 0
    after: int = 0
    ssim: float | None = None
    kept_original: bool = False
    cancelled: bool = False
    message: str = ""
    warnings: list[str] = field(default_factory=list)
    frames: list[tuple[Path, Path]] = field(default_factory=list)  # (원본, 결과) 비교 그림

    @property
    def saving(self) -> float:
        return 1 - self.after / self.before if self.before else 0.0


class CompressError(Exception):
    pass


def _flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def available() -> bool:
    return dl_engine.has_ffmpeg() or bool(os.environ.get("JUNPONGDANG_FFMPEG_DIR"))


def _run(args: list[str], timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, timeout=timeout, creationflags=_flags(),
                          stdin=subprocess.DEVNULL)


def probe(path: Path) -> Info:
    out = _run([str(dl_engine.ffmpeg_exe("ffprobe")), "-v", "error", "-print_format", "json",
                "-show_format", "-show_streams", str(path)], timeout=60)
    if out.returncode != 0:
        raise CompressError("영상 정보를 읽지 못했습니다(손상되었거나 영상이 아닌 파일).")
    data = json.loads(out.stdout.decode("utf-8", "replace") or "{}")
    info = Info(path, size=path.stat().st_size)
    fmt = data.get("format", {})
    try:
        info.duration = float(fmt.get("duration") or 0)
    except ValueError:
        pass
    for st in data.get("streams", []):
        if st.get("codec_type") == "video" and not info.has_video and st.get("disposition", {}).get("attached_pic") != 1:
            info.has_video = True
            info.vcodec = st.get("codec_name", "")
            info.width, info.height = int(st.get("width") or 0), int(st.get("height") or 0)
            rot = 0
            for sd in st.get("side_data_list", []) or []:
                if "rotation" in sd:
                    rot = int(float(sd["rotation"]))
            if abs(rot) in (90, 270):  # 세로로 찍은 휴대폰 영상: 실제 보이는 크기로
                info.width, info.height = info.height, info.width
            num, _, den = (st.get("avg_frame_rate") or "30/1").partition("/")
            try:
                info.fps = float(num) / float(den or 1) or 30.0
            except (ValueError, ZeroDivisionError):
                info.fps = 30.0
            if not info.duration:
                try:
                    info.duration = float(st.get("duration") or 0)
                except ValueError:
                    pass
        elif st.get("codec_type") == "audio" and not info.has_audio:
            info.has_audio = True
            info.acodec = st.get("codec_name", "")
            try:
                info.abitrate = int(st.get("bit_rate") or 0)
            except ValueError:
                info.abitrate = 0
    if not info.has_video:
        raise CompressError("영상이 들어 있지 않은 파일입니다.")
    if info.duration <= 0:
        raise CompressError("영상 길이를 알 수 없습니다.")
    return info


# ---- 그래픽 카드 인코더 ----
_HW_CACHE: dict[str, str | None] = {}
_HW_ORDER = {"h264": ("h264_nvenc", "h264_qsv", "h264_amf"), "hevc": ("hevc_nvenc", "hevc_qsv", "hevc_amf")}


def hardware_encoder(codec: str) -> str | None:
    """실제로 1프레임 압축해 보고 되는 그래픽 카드 인코더를 고른다(목록에 있어도 장치가 없으면 실패한다)."""
    if codec in _HW_CACHE:
        return _HW_CACHE[codec]
    found = None
    for enc in _HW_ORDER.get(codec, ()):
        try:
            r = _run([str(dl_engine.ffmpeg_exe()), "-hide_banner", "-v", "error", "-f", "lavfi", "-i",
                      "color=black:s=256x256:d=0.1", "-frames:v", "1", "-c:v", enc, "-f", "null", "-"], timeout=20)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0:
            found = enc
            break
    _HW_CACHE[codec] = found
    return found


# ---- 계획 ----
@dataclass
class Plan:
    height: int            # 0 = 그대로
    width_out: int
    height_out: int
    encoder: str
    crf: int | None
    video_kbps: int | None
    audio: str             # copy / aac / none
    two_pass: bool
    notes: list[str] = field(default_factory=list)


def _scaled(info: Info, height: int) -> tuple[int, int]:
    if not height or height >= info.height:
        return info.width, info.height
    w = round(info.width * height / info.height / 2) * 2
    return max(2, w), height


def make_plan(info: Info, opts: Options) -> Plan:
    notes: list[str] = []
    height = opts.height if opts.height and opts.height < info.height else 0
    if opts.audio == "remove" or not info.has_audio:
        audio = "none"
    elif info.acodec == "aac" and 0 < info.abitrate <= 192_000:
        audio = "copy"   # 이미 알맞은 AAC면 그대로(소리 화질 손실 없음)
    else:
        audio = "aac"
    audio_kbps = 0 if audio == "none" else (info.abitrate // 1000 if audio == "copy" else AUDIO_KBPS)
    hw = hardware_encoder(opts.codec) if opts.fast else None
    if opts.fast and not hw:
        notes.append("그래픽 카드 압축을 쓸 수 없어 일반 방식으로 압축합니다.")
    encoder = hw or ("libx265" if opts.codec == "hevc" else "libx264")

    if opts.mode != "target":
        preset = PRESETS.get(opts.mode, PRESETS["balanced"])
        crf = preset.crf + (4 if opts.codec == "hevc" else 0)
        w, h = _scaled(info, height)
        return Plan(height, w, h, encoder, crf, None, audio, False, notes)

    target_bits = opts.target_mb * 1024 * 1024 * 8 * 0.96  # 컨테이너 몫 4% 남김
    if target_bits >= info.size * 8:
        raise CompressError("이미 목표 용량보다 작은 영상입니다.")
    vkbps = int(target_bits / info.duration / 1000 - audio_kbps)
    if audio == "aac" and vkbps < 600:  # 아주 작게 줄일 때는 소리도 조금 줄인다
        audio_kbps = 64
        vkbps = int(target_bits / info.duration / 1000 - audio_kbps)
    if vkbps < MIN_VIDEO_KBPS:
        need = (MIN_VIDEO_KBPS + audio_kbps) * 1000 * info.duration / 8 / 1024 / 1024 / 0.96
        raise CompressError(tr("목표 용량이 너무 작습니다. 이 길이의 영상은 최소 약 {mb}MB가 필요합니다.").format(mb=f"{max(need, 0.1):.1f}"))
    # 화소당 비트가 너무 적으면 화면이 뭉개진다 → 해상도를 단계적으로 낮춘다
    w, h = _scaled(info, height)
    factor = 0.6 if opts.codec == "hevc" else 1.0
    for cand in (h, 1080, 720, 540, 480, 360):
        if cand > h:
            continue
        cw, ch = _scaled(info, cand)
        bpp = vkbps * 1000 / (cw * ch * min(info.fps, 60)) / factor
        if bpp >= 0.045 or cand == 360:
            if ch != h:
                notes.append(tr("목표 용량에 맞추려고 해상도를 {h}p로 낮췄습니다.").format(h=ch))
            w, h = cw, ch
            height = ch if ch < info.height else 0
            break
    return Plan(height, w, h, encoder, None, vkbps, "aac" if audio == "aac" else audio,
                encoder in ("libx264", "libx265"), notes)


def _video_args(plan: Plan) -> list[str]:
    enc = plan.encoder
    args = ["-c:v", enc]
    if enc == "libx264":
        args += ["-preset", "medium", "-profile:v", "high"]
    elif enc == "libx265":
        args += ["-preset", "medium", "-tag:v", "hvc1", "-x265-params", "log-level=error"]
    elif enc.endswith("_nvenc"):
        args += ["-preset", "p5"]
    if plan.crf is not None:
        if enc in ("libx264", "libx265"):
            args += ["-crf", str(plan.crf)]
        elif enc.endswith("_nvenc"):
            args += ["-rc", "vbr", "-cq", str(plan.crf + 1), "-b:v", "0"]
        elif enc.endswith("_qsv"):
            args += ["-global_quality", str(plan.crf + 1)]
        elif enc.endswith("_amf"):
            args += ["-rc", "cqp", "-qp_i", str(plan.crf), "-qp_p", str(plan.crf + 2), "-qp_b", str(plan.crf + 4)]
    else:
        k = plan.video_kbps
        args += ["-b:v", f"{k}k", "-maxrate", f"{int(k * 1.6)}k", "-bufsize", f"{int(k * 2)}k"]
    if plan.height:
        args += ["-vf", f"scale=-2:{plan.height}:flags=lanczos"]
    args += ["-pix_fmt", "yuv420p"]
    return args


def _audio_args(plan: Plan, target_audio_kbps: int = AUDIO_KBPS) -> list[str]:
    if plan.audio == "none":
        return ["-an"]
    if plan.audio == "copy":
        return ["-c:a", "copy"]
    return ["-c:a", "aac", "-b:a", f"{target_audio_kbps}k"]


def _ffmpeg(args: list[str], duration: float, progress: Callable[[float], None] | None,
            cancel: threading.Event | None) -> tuple[int, str]:
    """ffmpeg를 실행하며 -progress 출력으로 진행률을 알린다. (종료 코드, 오류 끝부분)"""
    full = [str(dl_engine.ffmpeg_exe()), "-hide_banner", "-nostdin", "-y", "-v", "error",
            "-progress", "pipe:1", "-nostats", *args]
    log.info("ffmpeg %s", " ".join(full[1:]))
    proc = subprocess.Popen(full, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                            creationflags=_flags(), encoding="utf-8", errors="replace", bufsize=1)
    err_lines: list[str] = []

    def read_err():
        assert proc.stderr is not None
        for line in proc.stderr:
            err_lines.append(line.rstrip())
            del err_lines[:-30]

    t = threading.Thread(target=read_err, daemon=True)
    t.start()
    assert proc.stdout is not None
    for line in proc.stdout:
        if cancel is not None and cancel.is_set():
            proc.kill()
            break
        key, _, val = line.strip().partition("=")
        if key in ("out_time_us", "out_time_ms") and progress and duration > 0:
            try:
                progress(min(1.0, int(val) / 1_000_000 / duration))
            except ValueError:
                pass
    code = proc.wait()
    t.join(timeout=2)
    return code, "\n".join(err_lines[-8:])


def _grab(src: Path, at: float, out: Path, size: tuple[int, int] | None) -> bool:
    vf = ["-vf", f"scale={size[0]}:{size[1]}:flags=bicubic"] if size else []
    r = _run([str(dl_engine.ffmpeg_exe()), "-hide_banner", "-v", "error", "-y", "-ss", f"{at:.3f}", "-i", str(src),
              "-frames:v", "1", *vf, str(out)], timeout=60)
    return r.returncode == 0 and out.exists()


def measure(src: Info, out: Path, work: Path) -> tuple[float | None, list[tuple[Path, Path]]]:
    """같은 장면을 원본·결과에서 뽑아 SSIM 평균과 비교 그림 쌍을 돌려준다."""
    from PIL import Image

    from .quality import similarity

    try:
        oi = probe(out)
    except CompressError:
        return None, []
    w, h = oi.width, oi.height
    if max(w, h) > COMPARE_LONG_SIDE:
        r = COMPARE_LONG_SIDE / max(w, h)
        w, h = round(w * r / 2) * 2, round(h * r / 2) * 2
    scores: list[float] = []
    pairs: list[tuple[Path, Path]] = []
    for n, frac in enumerate(SAMPLE_POINTS):
        at = src.duration * frac
        a, b = work / f"orig_{n}.png", work / f"new_{n}.png"
        if not (_grab(src.path, at, a, (w, h)) and _grab(out, at, b, (w, h))):
            continue
        try:
            with Image.open(a) as ia, Image.open(b) as ib:
                scores.append(similarity(ia.convert("RGB"), ib.convert("RGB")))
            pairs.append((a, b))
        except (OSError, ValueError) as e:
            log.info("화질 비교 실패: %r", e)
    return (sum(scores) / len(scores) if scores else None), pairs


def compress(src: Path, opts: Options, out_dir: Path | None = None, progress: ProgressFn | None = None,
             cancel: threading.Event | None = None, work_dir: Path | None = None) -> Result:
    def say(frac: float, text: str) -> None:
        if progress:
            progress(frac, text)

    before = src.stat().st_size
    res = Result(False, src, before=before)
    try:
        say(0.0, "영상 정보 읽는 중")
        info = probe(src)
        plan = make_plan(info, opts)
    except CompressError as e:
        res.message = str(e)
        return res
    res.warnings += plan.notes
    out = output_path(src, "small", ".mp4", out_dir)
    tmp = out.with_name(f".{out.stem}.part.mp4")
    work = work_dir or Path(tempfile.mkdtemp(prefix="jp_vc_"))
    work.mkdir(parents=True, exist_ok=True)
    common_in = ["-i", str(src), "-map", "0:v:0"] + ([] if plan.audio == "none" else ["-map", "0:a:0?"])
    audio_kbps = AUDIO_KBPS
    if opts.mode == "target" and plan.audio == "aac" and plan.video_kbps and plan.video_kbps < 600:
        audio_kbps = 64
    tail = ["-map_metadata", "0", "-movflags", "+faststart", str(tmp)]
    try:
        if plan.two_pass:
            passlog = str(work / "pass")
            null = "NUL" if sys.platform == "win32" else "/dev/null"
            code, err = _ffmpeg(["-i", str(src), "-map", "0:v:0", *_video_args(plan), "-pass:v", "1",
                                 "-passlogfile:v", passlog, "-an", "-f", "mp4", null], info.duration,
                                lambda f: say(f * 0.45, "1차 분석 중"), cancel)
            if code == 0 and not (cancel and cancel.is_set()):
                code, err = _ffmpeg([*common_in, *_video_args(plan), "-pass:v", "2", "-passlogfile:v", passlog,
                                     *_audio_args(plan, audio_kbps), *tail], info.duration,
                                    lambda f: say(0.45 + f * 0.47, "압축하는 중"), cancel)
        else:
            code, err = _ffmpeg([*common_in, *_video_args(plan), *_audio_args(plan, audio_kbps), *tail],
                                info.duration, lambda f: say(f * 0.92, "압축하는 중"), cancel)
        if cancel is not None and cancel.is_set():
            tmp.unlink(missing_ok=True)
            res.cancelled = True
            res.message = "취소했습니다."
            return res
        if code != 0 or not tmp.exists():
            tmp.unlink(missing_ok=True)
            log.warning("ffmpeg 실패: %s", err)
            if plan.encoder not in ("libx264", "libx265"):
                # 그래픽 카드 인코더가 이 영상에서 실패하면 일반 방식으로 한 번 더
                return compress(src, Options(**{**opts.__dict__, "fast": False}), out_dir, progress, cancel, work)
            res.message = tr("압축하지 못했습니다.") + " " + (err.splitlines()[-1][:160] if err else "")
            return res
        after = tmp.stat().st_size
        if opts.mode != "target" and after > before * (1 - MIN_SAVING):
            tmp.unlink(missing_ok=True)
            res.ok = True
            res.kept_original = True
            res.after = before
            res.message = "이미 잘 압축된 영상이라 더 줄이면 화질만 나빠집니다. 원본을 그대로 두었습니다."
            return res
        os.replace(tmp, out)
        res.out, res.after, res.ok = out, after, True
        say(0.93, "화질 확인 중")
        res.ssim, res.frames = measure(info, out, work)
        if opts.mode == "target":
            limit = opts.target_mb * 1024 * 1024
            if after > limit * 1.03:
                res.warnings.append(tr("목표({mb}MB)보다 조금 큽니다. 목표를 조금 더 낮춰 다시 해 보세요.").format(mb=f"{opts.target_mb:.0f}"))
        floor = PRESETS.get(opts.mode, PRESETS["small"]).min_ssim if opts.mode != "target" else 0.90
        if res.ssim is not None and res.ssim < floor:
            res.warnings.append("원본과 화질 차이가 눈에 띌 수 있습니다. [비교]로 확인해 보세요.")
        say(1.0, "완료")
        return res
    except (OSError, subprocess.SubprocessError) as e:
        tmp.unlink(missing_ok=True)
        log.warning("압축 실패: %r", e)
        res.message = "FFmpeg를 실행하지 못했습니다. 부품을 다시 설치해 주세요."
        return res


def cleanup_old_work() -> None:
    """지난번에 남은 비교 그림 폴더를 지운다."""
    base = Path(tempfile.gettempdir())
    for d in base.glob("jp_vc_*"):
        shutil.rmtree(d, ignore_errors=True)


def human_mb(n: int) -> str:
    return f"{n / 1024 / 1024:.1f}MB" if n >= 1024 * 1024 else f"{n / 1024:.0f}KB"
