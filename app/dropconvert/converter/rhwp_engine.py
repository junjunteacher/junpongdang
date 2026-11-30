"""앱에 함께 넣은 rhwp 엔진(MIT, github.com/edwardkim/rhwp)으로 한컴 없이 HWP/HWPX를 변환한다.

한컴 COM은 설치·등록 상태와 보안 확인 창에 따라 가끔 실패하므로, HWP 계열 변환은 이 엔진을 먼저 쓴다.
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..i18n import tr
from . import ConversionError
from .automation import finish, temp_sibling

TIMEOUT_S = 180       # 한 번 실행(짧은 문서 전체 또는 한 쪽)의 한도
PARALLEL_MIN_PAGES = 10  # 이보다 긴 문서는 쪽마다 따로 그려 동시에 변환(381쪽 281초 → 116초)
MAX_WORKERS = 6          # 8개 넘게 늘려도 빨라지지 않음
MB_PER_WORKER = 400      # 큰 문서 한 쪽 그릴 때 최대 약 200MB, 여유 두 배
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# STATUS_DLL_NOT_FOUND: rhwp.exe 옆 VC++ 런타임 DLL이 없고 PC에도 설치돼 있지 않을 때(부호 있는/없는 값)
_MISSING_DLL_CODES = {0xC0000135, -0x3FFFFECB}
_SAC_KEY = r"SYSTEM\CurrentControlSet\Control\CI\Policy"
# 코드 무결성 정책(스마트 앱 컨트롤·App Control)이 실행을 막음 / 그룹 정책이 막음
_POLICY_BLOCKED = {4551, 1260}
_SAC_MESSAGE = ("스마트 앱 컨트롤이 켜진 PC에서는 내장 HWP 엔진을 쓸 수 없습니다. "
                "한컴오피스 한글이 설치되어 있어야 HWP 문서를 변환할 수 있습니다")
# 저장 후 다시 읽어 내용이 같은지 확인(다르면 exit 3/4) — 깨진 문서를 결과로 내놓지 않는다
_SAVE_COMMANDS = {("hwp", "HWPX"): "export-hwpx", ("hwpx", "HWP"): "convert"}


class NoRetry(ConversionError):
    """한컴으로 다시 시도해도 소용없는 실패(문서 자체 문제·사용자 취소)."""


class UnreadableDocument(NoRetry):
    """암호 문서·빈 파일처럼 한컴으로도 열 수 없는 경우."""


class Cancelled(NoRetry):
    """사용자가 작업을 취소함."""


def _running_from_source() -> bool:
    """transformer\\src\\dropconvert 에서 실행 중인지(배포본이 아닌지)."""
    return not getattr(sys, "frozen", False) and Path(__file__).resolve().parents[2].name == "src"


def find_exe() -> Path | None:
    candidates = []
    # 개발·테스트(소스 폴더에서 실행)일 때만 위치를 바꿀 수 있다. 배포본(GW exe, SH 설치본)은
    # 함께 설치된 엔진만 쓴다(다른 exe로 바꿔치기 방지)
    if _running_from_source() and (env := os.environ.get("DROPCONVERT_RHWP")):
        candidates.append(Path(env))
    if base := getattr(sys, "_MEIPASS", None):  # PyInstaller로 묶인 exe의 내부 폴더
        candidates.append(Path(base) / "rhwp" / "rhwp.exe")
    candidates.append(Path(__file__).resolve().parents[3] / "vendor" / "rhwp" / "rhwp.exe")
    return next((p for p in candidates if p.is_file()), None)


def available() -> bool:
    return find_exe() is not None


def smart_app_control_on() -> bool:
    """스마트 앱 컨트롤이 '켜짐'인지(0 끔, 1 켬, 2 평가). 켜진 PC는 서명 없는 rhwp.exe를 막고 차단 알림을 띄운다."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _SAC_KEY) as key:
            return winreg.QueryValueEx(key, "VerifiedAndReputablePolicyState")[0] == 1
    except OSError:
        return False


def _run(args: list[str], what: str) -> bytes:
    if smart_app_control_on():  # 실행해 봤자 막히고 알림만 뜬다: 한컴으로 넘긴다(jobs.Session)
        raise ConversionError(tr(_SAC_MESSAGE))
    exe = find_exe()
    if exe is None:
        raise ConversionError(tr("HWP 변환 엔진(rhwp.exe)이 없습니다. 프로그램을 다시 설치해 주세요"))
    try:
        proc = subprocess.run([str(exe), *args], capture_output=True, timeout=TIMEOUT_S,
                              creationflags=_NO_WINDOW, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise ConversionError(tr("변환 시간이 너무 오래 걸려 멈췄습니다: {what}").format(what=what)) from None
    except OSError as e:
        if getattr(e, "winerror", None) in _POLICY_BLOCKED:
            raise ConversionError(tr(_SAC_MESSAGE)) from None
        raise ConversionError(tr("HWP 변환 엔진을 실행하지 못했습니다: {error}").format(error=e)) from None
    if proc.returncode in _MISSING_DLL_CODES:
        raise ConversionError(tr("HWP 변환 엔진에 필요한 구성요소(VC++ 런타임)가 없습니다. "
                                 "설치 파일을 다시 실행해 주세요")) from None
    if proc.returncode != 0:
        raise _error_for(proc.stderr or proc.stdout, what)
    return proc.stdout


def _error_for(output: bytes, what: str) -> ConversionError:
    text = output.decode("utf-8", "replace")
    if "비밀번호" in text or "암호 문서" in text:
        return UnreadableDocument(
            tr("암호가 걸린 문서라 변환할 수 없습니다. 한글에서 암호를 푼 뒤 다시 시도해 주세요: {what}").format(what=what))
    if "EMPTY_FILE" in text:
        return UnreadableDocument(tr("빈 파일입니다(0바이트): {what}").format(what=what))
    if "UNSUPPORTED_FILE_FORMAT" in text:
        return ConversionError(tr("한글 문서가 아니거나 손상된 파일입니다: {what}").format(what=what))
    lines = [ln for ln in text.strip().splitlines() if ln.startswith("오류")]
    return ConversionError(tr("문서를 변환하지 못했습니다: {what}").format(what=what) + (f"\n{lines[0]}" if lines else ""))


def page_count(src: Path) -> int:
    out = _run(["info", str(src.resolve()), "--json"], src.name)
    try:
        return int(json.loads(out.decode("utf-8", "replace"))["pageCount"])
    except (ValueError, KeyError, TypeError):
        raise ConversionError(tr("문서 쪽 수를 알 수 없습니다: {name}").format(name=src.name)) from None


def _free_memory_mb() -> int:
    class MemoryStatus(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

    status = MemoryStatus(dwLength=ctypes.sizeof(MemoryStatus))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return 0
    return status.ullAvailPhys // (1024 * 1024)


def worker_count(pages: int, cpus: int | None = None, free_mb: int | None = None) -> int:
    """CPU 수와 남은 메모리에 맞춰 동시에 돌릴 rhwp 수(최소 1)."""
    cpus = cpus or os.cpu_count() or 1
    free_mb = _free_memory_mb() if free_mb is None else free_mb
    return max(1, min(MAX_WORKERS, cpus - 1, pages, free_mb // MB_PER_WORKER))


StopFn = Callable[[], bool]


def _export_pages(src: Path, pages: int, out: Path, should_stop: StopFn | None) -> None:
    """쪽마다 따로 PDF로 그린 뒤 순서대로 합친다. 한 쪽이라도 실패하거나 취소되면 남은 쪽은 그리지 않는다."""
    import pymupdf

    halt = threading.Event()
    with tempfile.TemporaryDirectory(prefix="dropconvert_rhwp_") as td:
        part = [Path(td) / f"{i:05d}.pdf" for i in range(pages)]

        def one(i: int) -> None:
            if halt.is_set():
                return
            if should_stop and should_stop():
                halt.set()
                raise Cancelled(tr("취소했습니다: {name}").format(name=src.name))
            try:
                _run(["export-pdf", str(src.resolve()), "-p", str(i), "-o", str(part[i])],
                     tr("{name} {page}쪽").format(name=src.name, page=i + 1))
            except ConversionError:
                halt.set()
                raise

        with ThreadPoolExecutor(worker_count(pages)) as pool:
            futures = [pool.submit(one, i) for i in range(pages)]
            for f in futures:
                f.result()  # 첫 오류(또는 취소)를 그대로 올린다; halt로 남은 쪽은 바로 끝난다
        merged = pymupdf.open()
        try:
            for p in part:
                with pymupdf.open(p) as page_doc:
                    merged.insert_pdf(page_doc)
            merged.save(out, garbage=3, deflate=True)  # 쪽마다 넣은 글꼴 조각 중복 정리
        finally:
            merged.close()


def to_pdf(src: Path, out: Path, should_stop: StopFn | None = None) -> Path:
    """긴 문서는 쪽마다 동시에 변환하고, 그 사이 should_stop()이 참이 되면 Cancelled."""
    tmp = temp_sibling(out)
    try:
        pages = page_count(src)
        if pages > PARALLEL_MIN_PAGES:
            _export_pages(src, pages, tmp, should_stop)
        else:
            _run(["export-pdf", str(src.resolve()), "-o", str(tmp.resolve())], src.name)
        return finish(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)


def can_convert(src: Path, fmt: str) -> bool:
    return (src.suffix.lower().lstrip("."), fmt) in _SAVE_COMMANDS


def convert(src: Path, out: Path, fmt: str) -> Path:
    """HWP → HWPX, HWPX → HWP 저장. 그 밖의 조합은 ConversionError."""
    cmd = _SAVE_COMMANDS.get((src.suffix.lower().lstrip("."), fmt))
    if cmd is None:
        raise ConversionError(tr("이 변환은 한컴오피스 한글이 필요합니다: {name}").format(name=src.name))
    tmp = temp_sibling(out)
    try:
        _run([cmd, str(src.resolve()), str(tmp.resolve()), "--verify"], src.name)
        return finish(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
