"""설치 파일(Setup.exe) 없이 앱이 스스로 설치·업데이트·제거한다(준퐁당).

스마트 앱 컨트롤은 서명도 평판도 없는 exe를 막는다. 직접 만든 Setup.exe도 그래서 막혔다.
배포본은 Python 재단이 서명한 pythonw.exe의 이름만 JunPongdang.exe로 바꿔 넣고(내용·서명 그대로),
내려받아 푼 폴더에서 처음 실행하면 이 모듈이 사용자 폴더(%LOCALAPPDATA%\\Programs)에 복사·등록한다.
관리자 권한은 쓰지 않는다(HKCU만). 예전 Inno Setup 설치판 위에 덮어쓰면 그 파일·제거 항목을 정리한다.
"""
from __future__ import annotations

import ctypes
import dataclasses
import os
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .i18n import tr
from . import APP_ID, APP_NAME, AUTHOR, AUTHOR_EMAIL, HWP_MODULE_NAME, LEGACY_APP_NAMES, __version__

_UNINSTALL_ROOT = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
# 0.2.2까지 쓰던 Inno Setup 설치판의 제거 항목(installer/converter.iss의 AppId): 덮어쓸 때 지운다
_INNO_KEYS = {
    "SH_Converter": "{4F1B7C2A-3E6D-4B8F-A2C1-7D9E5F3A6B21}_is1",
}
_HNC_KEY = r"Software\HNC\HwpAutomation\Modules"
_HNC_VALUE = HWP_MODULE_NAME  # hwp.py가 RegisterModule("FilePathCheckDLL", 이 이름)으로 불러 쓴다
# 0.3.1까지 GW·SH·EDU가 함께 쓰던 이름: 이 앱(또는 옛 이름) 폴더의 DLL을 가리킬 때만 지운다(다른 앱의 등록은 그대로)
_HNC_SHARED_VALUE = "FilePathCheckerModule"
_HNC_DLL = Path("hwp_security") / "FilePathCheckerModuleExample.dll"
_CLASSES = r"Software\Classes"
_MUICACHE = _CLASSES + r"\Local Settings\Software\Microsoft\Windows\Shell\MuiCache"  # 셸이 기억한 exe 이름·회사
_RETRIES = 20          # 방금 닫은 앱·백신이 파일 잠금을 풀 때까지 다시 시도
_RETRY_WAIT_S = 0.25
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_SHCNE_ASSOCCHANGED = 0x08000000
_REGISTERED_APPS = r"Software\RegisteredApplications"  # Windows 설정 '기본 앱' 목록에 이 앱이 보이게

ProgressFn = Callable[[int, int], None]


@dataclass(frozen=True)
class Choices:
    desktop: bool = True
    autostart: bool = True
    language: str = ""   # 설치 창에서 고른 화면 언어(ko/en). 비어 있으면 그대로 둔다


@dataclass(frozen=True)
class Installed:
    folder: Path
    warnings: tuple[str, ...] = ()  # 설치는 됐지만 하지 못한 일(바로가기·자동 실행·옛 판 정리)


def exe_name() -> str:
    return f"{APP_ID}.exe"


def install_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "Programs" / APP_ID


def running_dir() -> Path:
    return Path(sys.executable).resolve().parent


def _same(a: Path, b: Path) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _inside(path: Path, folder: Path) -> bool:
    return os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(os.path.abspath(folder)) + os.sep)


def needs_install() -> bool:
    """내려받아 푼 폴더에서 실행했는지(설치 폴더 밖). 설치 폴더에서 실행하면 바로 앱을 띄운다."""
    return not _same(running_dir(), install_dir())


def is_installed() -> bool:
    """이 형식으로 설치됐거나, 예전 Inno Setup 설치판(SH는 exe 없이 runtime\\pythonw.exe로 실행)이 있는지."""
    folder = install_dir()
    return (folder / exe_name()).is_file() or (folder / "unins000.exe").is_file()


# ---- 바로가기 ----------------------------------------------------------------
def _shell_folder(csidl_name: str) -> Path:
    from win32com.shell import shell, shellcon

    return Path(shell.SHGetFolderPath(0, getattr(shellcon, csidl_name), None, 0))


def shortcut_paths(name: str = APP_NAME) -> dict[str, Path]:
    return {"programs": _shell_folder("CSIDL_PROGRAMS") / f"{name}.lnk",
            "desktop": _shell_folder("CSIDL_DESKTOPDIRECTORY") / f"{name}.lnk"}


def _make_shortcut(link: Path, target: Path, icon: Path) -> None:
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        sc = win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(link))
        sc.TargetPath = str(target)
        sc.WorkingDirectory = str(target.parent)
        sc.IconLocation = f"{icon},0"
        sc.Description = f"{APP_NAME} {__version__}"
        sc.Save()
    finally:
        pythoncom.CoUninitialize()


def previous_choices() -> Choices:
    """업데이트할 때는 예전 선택(바탕화면 바로가기·자동 실행)을 그대로 쓴다. 처음이면 둘 다 켬."""
    if not is_installed():
        return Choices()
    from . import settings as settings_store

    try:
        desktop = shortcut_paths()["desktop"].exists()
    except Exception:  # 셸 폴더를 못 읽어도 설치는 계속(기본값)
        desktop = True
    saved = settings_store.load()
    return Choices(desktop=desktop, autostart=saved.autostart, language=saved.language)


# ---- 파일 ------------------------------------------------------------------
def stop_running() -> None:
    """설치 폴더의 파일을 바꾸기 전에 실행 중인 앱을 닫는다(이 설치 과정 자신은 제외).
    설치 폴더 안의 실행 파일은 이름과 상관없이 닫는다: 예전 SH는 runtime\\pythonw.exe로, 변환 중이면 rhwp.exe도 돈다."""
    from .converter.automation import pids_under, terminate

    for pid in pids_under(install_dir()) - {os.getpid()}:
        terminate(pid)
    taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
    subprocess.run([str(taskkill), "/F", "/IM", exe_name(), "/FI", f"PID ne {os.getpid()}"],
                   capture_output=True, creationflags=_NO_WINDOW, check=False)


def _retry(action: Callable[[], None], what: str) -> None:
    for _ in range(_RETRIES - 1):
        try:
            action()
            return
        except OSError:
            time.sleep(_RETRY_WAIT_S)
    try:
        action()
    except OSError as e:
        raise OSError(f"{what}: {e}") from None


def _clear(dst: Path) -> None:
    """예전 판 프로그램 파일을 지운다(새 판에서 빠진 파일이 남아 오류를 내지 않게). 설정은 %APPDATA%라 무관."""
    if not _same(dst, install_dir()):
        raise ValueError(tr("설치 폴더가 아닌 곳은 지우지 않습니다: {path}").format(path=dst))

    def remove() -> None:
        if dst.exists():
            shutil.rmtree(dst)

    _retry(remove, tr("예전 프로그램 파일을 지우지 못했습니다. 컴퓨터를 다시 시작한 뒤 다시 실행해 주세요"))


def _files(src: Path) -> list[Path]:
    return [p for p in src.rglob("*") if p.is_file() and "__pycache__" not in p.parts]


def copy_tree(src: Path, dst: Path, progress: ProgressFn | None = None) -> None:
    """내용만 복사한다(인터넷에서 받은 파일 표시 Zone.Identifier는 옮기지 않음)."""
    files = _files(src)
    for i, f in enumerate(files, 1):
        target = dst / f.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        _retry(lambda f=f, target=target: shutil.copyfile(f, target),
               tr("파일을 복사하지 못했습니다: {name}").format(name=f.name))
        if progress:
            progress(i, len(files))


# ---- 레지스트리 --------------------------------------------------------------
def _set(path: str, name: str, value: str | int) -> None:
    kind = winreg.REG_DWORD if isinstance(value, int) else winreg.REG_SZ
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
        winreg.SetValueEx(key, name, 0, kind, value)


def _delete_tree(path: str) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_ALL_ACCESS) as key:
            while True:
                try:
                    child = winreg.EnumKey(key, 0)
                except OSError:
                    break
                _delete_tree(f"{path}\\{child}")
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
    except FileNotFoundError:
        pass


def _delete_value(path: str, name: str) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, name)
    except FileNotFoundError:
        pass


def _read_value(path: str, name: str) -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return str(winreg.QueryValueEx(key, name)[0])
    except OSError:
        return None


def _forget_hnc_value(name: str, folder: Path) -> None:
    """한글 보안 모듈 등록값이 이 폴더의 DLL을 가리킬 때만 지운다."""
    value = _read_value(_HNC_KEY, name)
    if value and _inside(Path(value), folder):
        _delete_value(_HNC_KEY, name)


def _forget_shared_hnc(folder: Path) -> None:
    """예전 공유 이름의 한글 보안 모듈 등록이 이 폴더의 DLL을 가리킬 때만 지운다."""
    _forget_hnc_value(_HNC_SHARED_VALUE, folder)


# ---- 이전 이름으로 설치된 판(준퐁당은 첫 판이라 LEGACY_APP_NAMES가 비어 있다) ----------------
def _is_our_program(folder: Path, name: str) -> bool:
    """지우기 전에 확인: 이 앱의 예전 판(자체 설치판 exe, 또는 Inno 설치판의 제거 프로그램·runtime)이 든 폴더인지."""
    return any((folder / f).is_file() for f in (f"{name}.exe", "unins000.exe", r"runtime\pythonw.exe"))


def remove_legacy() -> list[str]:
    """이전 이름으로 설치된 판을 정리한다(Inno 설치판·자체 설치판 모두). 그대로 두면 두 판이 함께 떠서
    트레이·드래그 단축키가 둘이 되고 프로그램 목록에도 둘 다 남는다. 예전 이름 목록에 없는 앱은 건드리지 않는다.
    정리하지 못한 것은 설치를 막지 않고 돌려준다(설치 창이 알린다)."""
    from .converter.automation import pids_under, terminate

    problems: list[str] = []
    for name in LEGACY_APP_NAMES:
        folder = install_dir().parent / name
        if inno := _INNO_KEYS.get(name):
            _delete_tree(f"{_UNINSTALL_ROOT}\\{inno}")
        _delete_tree(f"{_UNINSTALL_ROOT}\\{name}")
        forget_pdf_handler(name)  # PDF 연결·'기본 앱' 목록 등록
        _forget_app_identity(folder / f"{name}.exe", name)
        _forget_shared_hnc(folder)
        _forget_hnc_value(f"{name}_FilePathChecker", folder)  # 0.3.2~ 앱마다 따로 쓰던 한글 보안 모듈 이름
        try:
            for link in shortcut_paths(name).values():
                link.unlink(missing_ok=True)
        except Exception as e:  # 셸 폴더를 못 읽어도 나머지 정리·설치는 계속
            problems.append(tr("{name} 바로가기를 지우지 못했습니다: {error}").format(name=name, error=e))
        if not folder.is_dir() or not _is_our_program(folder, name) or _inside(running_dir(), folder):
            continue
        for pid in pids_under(folder) - {os.getpid()}:
            terminate(pid)
        try:
            _retry(lambda folder=folder: shutil.rmtree(folder), tr("예전 {name} 폴더를 지우지 못했습니다").format(name=name))
        except OSError as e:
            problems.append(str(e))
    return problems


def _icon(dst: Path) -> Path:
    return dst / "assets" / "junpongdang.ico"


def _register_app_identity(exe: Path, icon: Path, prog: str) -> None:
    """'연결 프로그램'·'다른 앱 선택'에 Python 대신 이 앱의 이름·아이콘이 보이게 한다.
    exe는 서명된 pythonw.exe를 이름만 바꾼 것이라 그 안의 아이콘·이름(FileDescription)이 Python이다.
    exe를 고치면 서명이 깨지므로 레지스트리로 덮어쓴다(모두 HKCU, 제거 때 지운다)."""
    _set(f"{prog}\\Application", "ApplicationName", APP_NAME)       # Windows 8~ 연결 프로그램 목록
    _set(f"{prog}\\Application", "ApplicationIcon", f"{icon},0")
    _set(f"{prog}\\Application", "ApplicationCompany", AUTHOR)
    app = f"{_CLASSES}\\Applications\\{exe.name}"                    # '다른 앱 선택'·찾아보기로 고른 경우
    _set(app, "FriendlyAppName", APP_NAME)
    _set(f"{app}\\DefaultIcon", "", f"{icon},0")
    _set(f"{app}\\SupportedTypes", ".pdf", "")
    _set(f"{app}\\shell\\open\\command", "", f'"{exe}" "%1"')
    _set(_MUICACHE, f"{exe}.FriendlyAppName", APP_NAME)             # Windows가 exe에서 읽어 둔 'Python'을 바로잡는다
    _set(_MUICACHE, f"{exe}.ApplicationCompany", AUTHOR)
    # 알림(토스트) 머리의 앱 이름·아이콘: app.py가 SetCurrentProcessExplicitAppUserModelID(APP_NAME)로 쓰는 ID에 붙인다.
    # 등록하지 않으면 이름만 나오고 아이콘 자리가 빈다
    aumid = f"{_CLASSES}\\AppUserModelId\\{APP_ID}"
    _set(aumid, "DisplayName", APP_NAME)
    _set(aumid, "IconUri", str(icon))


def _forget_app_identity(exe: Path, name: str = APP_ID) -> None:
    _delete_tree(f"{_CLASSES}\\AppUserModelId\\{name}")
    _delete_tree(f"{_CLASSES}\\Applications\\{exe.name}")
    for suffix in (".FriendlyAppName", ".ApplicationCompany"):
        _delete_value(_MUICACHE, f"{exe}{suffix}")


def _capabilities(name: str = APP_ID) -> str:
    return f"Software\\{name}\\Capabilities"


def register_pdf_handler(dst: Path) -> None:
    """PDF '연결 프로그램' 목록과 Windows 설정 '기본 앱' 목록에 이 앱을 올린다(기본 PDF 프로그램은 바꾸지 않음).
    설치할 때와, 설정의 [PDF 기본 앱으로 정하기](default_app.py)가 부른다."""
    exe, icon = dst / exe_name(), _icon(dst)
    prog = f"{_CLASSES}\\{APP_ID}.pdf"
    _set(prog, "", tr("PDF 문서"))  # Windows '연결 프로그램'에 보이는 글자: 설치·설정할 때의 화면 언어로
    _set(f"{prog}\\DefaultIcon", "", f"{icon},0")
    _set(f"{prog}\\shell\\open", "FriendlyAppName", tr("{app} PDF 보기·편집").format(app=APP_NAME))
    _set(f"{prog}\\shell\\open\\command", "", f'"{exe}" "%1"')
    _set(f"{_CLASSES}\\.pdf\\OpenWithProgids", f"{APP_ID}.pdf", "")
    caps = _capabilities()
    _set(caps, "ApplicationName", APP_NAME)
    _set(caps, "ApplicationDescription", tr("PDF 보기·편집, 문서·이미지 변환"))
    _set(caps, "ApplicationIcon", f"{icon},0")
    _set(f"{caps}\\FileAssociations", ".pdf", f"{APP_ID}.pdf")
    _set(_REGISTERED_APPS, APP_ID, caps)
    _register_app_identity(exe, icon, prog)
    ctypes.windll.shell32.SHChangeNotify(_SHCNE_ASSOCCHANGED, 0, None, None)


def forget_pdf_handler(name: str = APP_ID) -> None:
    """PDF 연결을 지운다. 이 앱이 기본 PDF 프로그램이었으면 Windows가 원래 프로그램(보통 Edge)으로 되돌린다."""
    _delete_tree(f"{_CLASSES}\\{name}.pdf")
    _delete_value(f"{_CLASSES}\\.pdf\\OpenWithProgids", f"{name}.pdf")
    _delete_tree(_capabilities(name))
    _delete_value(_REGISTERED_APPS, name)
    ctypes.windll.shell32.SHChangeNotify(_SHCNE_ASSOCCHANGED, 0, None, None)


def _register(dst: Path) -> None:
    exe, icon = dst / exe_name(), _icon(dst)
    if inno := _INNO_KEYS.get(APP_ID):
        _delete_tree(f"{_UNINSTALL_ROOT}\\{inno}")
    size_kb = sum(f.stat().st_size for f in _files(dst)) // 1024
    entry = f"{_UNINSTALL_ROOT}\\{APP_ID}"
    for name, value in {
        "DisplayName": APP_NAME, "DisplayVersion": __version__, "Publisher": AUTHOR,
        "Contact": AUTHOR_EMAIL, "DisplayIcon": str(icon), "InstallLocation": str(dst),
        "UninstallString": f'"{exe}" -m dropconvert --uninstall', "NoModify": 1, "NoRepair": 1,
        "EstimatedSize": size_kb,
    }.items():
        _set(entry, name, value)
    register_pdf_handler(dst)
    # 한글 자동화 보안 모듈(한컴 공식 배포 예제): 앱 전용 한글에서 '파일 접근 허용' 확인 창이 뜨지 않게
    _forget_shared_hnc(dst)  # 0.3.1까지의 공유 이름 등록(이 앱을 가리키는 것만)
    if (dst / _HNC_DLL).is_file():
        _set(_HNC_KEY, _HNC_VALUE, str(dst / _HNC_DLL))
    ctypes.windll.shell32.SHChangeNotify(_SHCNE_ASSOCCHANGED, 0, None, None)


def _apply_choices(dst: Path, choices: Choices) -> list[str]:
    """바로가기·자동 실행. 프로그램은 이미 설치·등록된 뒤라, 실패해도 설치 실패로 보지 않고 알릴 내용만 돌려준다."""
    from . import autostart
    from . import settings as settings_store

    problems: list[str] = []
    exe, icon = dst / exe_name(), _icon(dst)
    try:
        links = shortcut_paths()
        _make_shortcut(links["programs"], exe, icon)
        if choices.desktop:
            _make_shortcut(links["desktop"], exe, icon)
        else:
            links["desktop"].unlink(missing_ok=True)
    except Exception as e:  # 셸 폴더·COM 문제(정책으로 막힌 PC 등)
        problems.append(tr("바로가기를 만들지 못했습니다: {error}").format(error=e))
    try:
        # 앱의 자동 실행 기본값은 켜짐이라, 끄기를 고르면 설정에도 저장해야 첫 실행 때 다시 등록하지 않는다
        saved = settings_store.load()
        settings_store.save(dataclasses.replace(saved, autostart=choices.autostart,
                                                language=choices.language or saved.language))
        autostart.set_enabled(choices.autostart, command=f'"{exe}" {autostart.AUTOSTART_ARG}')
    except OSError as e:
        problems.append(tr("자동 실행 설정을 저장하지 못했습니다(설정 창에서 다시 켤 수 있습니다): {error}").format(error=e))
    return problems


def install(choices: Choices, progress: ProgressFn | None = None) -> Installed:
    src, dst = running_dir(), install_dir()
    stop_running()
    warnings = remove_legacy()
    _clear(dst)
    copy_tree(src, dst, progress)
    _register(dst)
    warnings += _apply_choices(dst, choices)
    return Installed(dst, tuple(warnings))


def launch_installed(dst: Path) -> None:
    subprocess.Popen([str(dst / exe_name())], cwd=dst, close_fds=True,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


# ---- 제거 ------------------------------------------------------------------
def uninstall() -> None:
    """프로그램 목록의 '제거' → `JunPongdang.exe -m dropconvert --uninstall`."""
    from . import autostart
    from . import settings as settings_store

    dst = install_dir()
    stop_running()
    autostart.set_enabled(False)
    _delete_tree(f"{_UNINSTALL_ROOT}\\{APP_ID}")
    forget_pdf_handler()
    _forget_app_identity(dst / exe_name())
    registered = _read_value(_HNC_KEY, _HNC_VALUE)
    if registered and _same(Path(registered), dst / _HNC_DLL):  # 이 앱이 등록한 값만 지운다
        _delete_value(_HNC_KEY, _HNC_VALUE)
    _forget_shared_hnc(dst)
    try:
        for link in shortcut_paths().values():
            link.unlink(missing_ok=True)
    except Exception:  # 셸 폴더를 못 읽어도 나머지 제거는 계속
        pass
    shutil.rmtree(settings_store.settings_path().parent, ignore_errors=True)
    ctypes.windll.shell32.SHChangeNotify(_SHCNE_ASSOCCHANGED, 0, None, None)
    # 프로그램 폴더는 이 프로세스가 끝난 뒤 remove_after_exit()가 지운다(제거 창이 안내를 닫은 뒤 부른다)


_REMOVE_TRIES = 60  # 약 1초 간격: 이 프로세스가 끝나고 백신 검사가 파일을 놓을 때까지 다시 시도


def _removal_command(dst: Path) -> str:
    cmd = os.environ.get("ComSpec") or str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "cmd.exe")
    return (f'"{cmd}" /c for /l %i in (1,1,{_REMOVE_TRIES}) do @(ping -n 2 127.0.0.1 >nul'
            f' & rmdir /s /q "{dst}" 2>nul & if not exist "{dst}" exit)')


def remove_after_exit() -> None:
    """실행 중인 자기 파일은 지울 수 없으므로, 이 프로세스가 끝난 뒤 Windows 명령 창(cmd)이 설치 폴더를 지운다.
    한 번만 시도하면 그 순간 아직 살아 있는 이 프로세스(안내 창)가 파일을 잡고 있어 폴더가 남는다."""
    subprocess.Popen(_removal_command(install_dir()), cwd=tempfile.gettempdir(), close_fds=True,
                     creationflags=_NO_WINDOW)


def run_setup() -> int:
    from .ui.setup_dialog import run_setup_dialog

    return run_setup_dialog()
