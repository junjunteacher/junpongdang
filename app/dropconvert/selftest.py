"""배포본 자체 점검(`JunPongdang.exe -m dropconvert --selftest`).

개발 PC에서는 되는데 다른 PC에서만 터지는 문제(빠진 모듈·데이터 파일·DLL, 경로 처리)를
빌드할 때 드러내려고, 설치될 모습 그대로 모듈을 모두 불러오고 핵심 기능을 실제로 한 번씩 돌려 본다.
결과는 %TEMP%\\<앱 이름>_selftest.txt 에 남기고, 하나라도 실패하면 종료 코드 1.
Office·한글처럼 PC마다 있을 수도 없을 수도 있는 프로그램은 '있으면 연결되는지'만 보고 실패로 치지 않는다.
"""
from __future__ import annotations

import importlib
import pkgutil
import shutil
import subprocess
import sys
import tempfile
import traceback
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import APP_NAME, BRAND

_MIN_MODULES = 10  # 모듈 목록이 비정상적으로 적으면(exe에서 패키지 목록을 못 읽음) 실패로 본다
# rhwp.exe와 PyMuPDF(mupdfcpp64.dll)가 쓰는 VC++ 런타임: 엔진 옆과 실행 폴더(GW _internal, SH runtime)에 있어야 한다
_VC_DLLS = ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")


def _modules() -> list[str]:
    from . import converter, ui

    names = ["dropconvert.app", "dropconvert.hook", "dropconvert.capture", "dropconvert.settings",
             "dropconvert.autostart", "dropconvert.updater", "dropconvert.recorder"]
    for pkg in (converter, ui):
        names += [f"{pkg.__name__}.{m.name}" for m in pkgutil.iter_modules(pkg.__path__)]
    return names


def _check_imports() -> str:
    names = _modules()
    if len(names) < _MIN_MODULES:
        raise RuntimeError(f"모듈 목록이 {len(names)}개뿐입니다")
    failed = []
    for name in names:
        try:
            importlib.import_module(name)
        except Exception as e:  # 어떤 모듈이 왜 안 되는지 모두 모은다
            failed.append(f"{name}: {e!r}")
    if failed:
        raise RuntimeError("\n".join(failed))
    return f"{len(names)}개 모듈"


def _check_resources() -> str:
    from .converter import rhwp_engine
    from .ui import theme

    fonts = list(theme._fonts_dir().glob("Pretendard-*.otf"))
    if len(fonts) < 2:  # 보통·굵게
        raise RuntimeError(f"글꼴이 없습니다: {theme._fonts_dir()}")
    if BRAND.app_name != APP_NAME:
        raise RuntimeError("브랜드 정보가 어긋났습니다")
    exe = rhwp_engine.find_exe()
    if exe is None:
        raise RuntimeError("HWP 변환 엔진(rhwp.exe)이 없습니다")
    if not rhwp_engine._running_from_source():
        # VC++ 재배포 패키지가 없는 PC 대비: 개발 PC는 System32에 있어 실행만으로는 드러나지 않으므로 파일로 확인
        missing = [f"{d.name}\\{dll}" for d in (exe.parent, Path(sys.executable).parent if not
                                                 getattr(sys, "frozen", False) else Path(sys._MEIPASS))
                   for dll in _VC_DLLS if not (d / dll).is_file()]
        if missing:
            raise RuntimeError(f"VC++ 런타임 DLL이 함께 설치되지 않았습니다: {missing}")
    return f"글꼴 {len(fonts)}개, 앱 {APP_NAME}, rhwp·VC++ 런타임 있음"


def _check_qt() -> str:
    from PySide6.QtGui import QFontDatabase, QImageReader
    from PySide6.QtWidgets import QApplication

    from .ui import icon, mascot, theme

    app = QApplication.instance() or QApplication([sys.argv[0]])
    formats = {bytes(f).decode() for f in QImageReader.supportedImageFormats()}
    missing = {"png", "jpg", "ico"} - formats
    if missing:
        raise RuntimeError(f"Qt 이미지 형식 없음: {sorted(missing)}")
    if icon.make_icon().isNull() or mascot.pixmap(48).isNull():
        raise RuntimeError("아이콘을 그리지 못했습니다")
    theme.load_fonts()
    if theme.DISPLAY_FAMILY not in QFontDatabase.families():
        raise RuntimeError("앱 글꼴을 등록하지 못했습니다")
    del app
    return "이미지 형식·아이콘·글꼴"


def _check_recording() -> str:
    """화면 녹화 부품: Qt 멀티미디어(FFmpeg 백엔드)와 Windows H.264 인코더로 MP4를 만들 수 있는지."""
    from PySide6.QtMultimedia import QMediaFormat
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([sys.argv[0]])
    fmt = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
    encode = QMediaFormat.ConversionMode.Encode
    video = fmt.supportedVideoCodecs(encode)
    audio = fmt.supportedAudioCodecs(encode)
    if QMediaFormat.VideoCodec.H264 not in video or QMediaFormat.AudioCodec.AAC not in audio:
        raise RuntimeError(f"MP4 녹화 형식을 쓸 수 없습니다(영상 {len(video)}개, 소리 {len(audio)}개 형식)")
    import soundcard  # 컴퓨터 소리·마이크(WASAPI)
    from winrt.windows.media.editing import MediaComposition  # Windows 기본 영상 편집(자르기·붙이기)

    MediaComposition()
    speaker = soundcard.default_speaker()
    del app
    return f"MP4(H.264·AAC) 녹화·영상 편집 가능, 스피커 {speaker.name[:24]}"


def _check_conversions(work: Path) -> str:
    """한글·공백이 든 폴더에서 이미지↔PDF 변환과 용량 줄이기를 실제로 돌린다."""
    from PIL import Image, ImageDraw

    from .converter.jobs import Options, run

    src = work / "점검 사진 1.png"
    img = Image.new("RGB", (640, 480), (240, 244, 255))
    ImageDraw.Draw(img).ellipse((120, 80, 520, 400), fill=(61, 111, 230))
    img.save(src)
    opts = Options(out_dir=work / "결과 폴더")
    done = []
    for action in ("to_pdf", "to_jpg", "to_webp", "compress_high"):
        results = run([src], action, opts)
        if not results or not all(r.ok and r.outputs for r in results):
            raise RuntimeError(f"{action}: {[r.message for r in results]}")
        done.append(action)
    pdf = next(opts.out_dir.glob("*.pdf"))
    results = run([pdf], "to_png", opts)
    if not results or not all(r.ok and r.outputs for r in results):
        raise RuntimeError(f"PDF→PNG: {[r.message for r in results]}")
    return ", ".join(done + ["pdf→png"])


def _check_heif() -> str:
    import pi_heif as pillow_heif  # 읽기 전용판(LGPL)

    pillow_heif.register_heif_opener()
    return f"pi_heif {pillow_heif.__version__} (읽기 전용)"


def _check_rhwp() -> str:
    from .converter import rhwp_engine

    proc = subprocess.run([str(rhwp_engine.find_exe()), "--help"], capture_output=True, timeout=30,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not (proc.stdout or proc.stderr):
        raise RuntimeError(f"rhwp.exe가 응답하지 않습니다(종료 코드 {proc.returncode})")
    return "rhwp.exe 실행됨"


def _check_com() -> str:
    """pywin32가 동작하는지 + Office·한글이 등록돼 있는지(없어도 실패 아님, 프로그램은 띄우지 않음)."""
    import pythoncom
    import win32com.client  # noqa: F401  모듈이 온전히 불러와지는지

    pythoncom.CoInitialize()
    try:
        found = []
        for progid in ("HWPFrame.HwpObject", "Word.Application", "Excel.Application", "PowerPoint.Application"):
            try:
                pythoncom.MakeIID(progid)
                found.append(progid.split(".")[0])
            except pythoncom.com_error:
                pass
    finally:
        pythoncom.CoUninitialize()
    from .converter.hwp import find_hancom

    hancom = find_hancom()
    return ("COM 사용 가능, 설치된 프로그램: " + (", ".join(found) or "없음")
            + (f" / 한글 {hancom[0]} ({hancom[1]})" if hancom else " / 한글 실행 파일 없음"))


def _check_paths() -> str:
    from . import settings
    from .capture import capture_path

    folder = settings.settings_path().parent
    folder.mkdir(parents=True, exist_ok=True)
    probe = folder / ".selftest"
    probe.write_text("ok", encoding="utf-8")
    probe.unlink()
    name = capture_path(Path(tempfile.gettempdir()), datetime(2026, 1, 1)).name
    return f"설정 폴더 쓰기 가능({folder}), 캡처 이름 {name}"


def run() -> int:
    work = Path(tempfile.mkdtemp(prefix=f"{APP_NAME} 점검 "))
    checks: list[tuple[str, Callable[[], str]]] = [
        ("모듈", _check_imports), ("리소스", _check_resources), ("Qt", _check_qt),
        ("변환", lambda: _check_conversions(work)), ("HEIC", _check_heif), ("HWP 엔진", _check_rhwp),
        ("COM", _check_com), ("경로", _check_paths), ("녹화", _check_recording),
    ]
    lines, failed = [], 0
    for name, check in checks:
        try:
            lines.append(f"[통과] {name}: {check()}")
        except Exception:
            failed += 1
            lines.append(f"[실패] {name}\n{traceback.format_exc()}")
    shutil.rmtree(work, ignore_errors=True)
    head = (f"{APP_NAME} 자체 점검: {len(checks)}개 중 실패 {failed}개 "
            f"(Python {sys.version.split()[0]}, exe={bool(getattr(sys, 'frozen', False))})")
    report = Path(tempfile.gettempdir()) / f"{APP_NAME}_selftest.txt"
    report.write_text(head + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return 1 if failed else 0
