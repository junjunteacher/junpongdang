"""배포본의 JunPongdang.exe(= Python 재단이 서명한 pythonw.exe를 이름만 바꾼 것)로 실행될 때 앱을 시작한다.

스마트 앱 컨트롤은 서명도 평판도 없는 exe를 막는다. 직접 만든 exe(PyInstaller·Setup.exe) 대신
서명된 pythonw.exe를 그대로 쓰되, 인자 없이(더블클릭·바로가기) 또는 PDF 경로만 받아 실행되면
Python이 할 일을 고르기 전에 여기서 앱(또는 처음 실행 때 설치)을 띄우고 끝낸다.
`JunPongdang.exe -m dropconvert --selftest`처럼 Python 옵션으로 시작하면 손대지 않는다.
build.ps1이 배포본의 app 폴더(sys.path에 있음)에 복사한다.
"""
import os
import sys


def _launch() -> None:
    if os.path.basename(sys.executable).lower() in ("python.exe", "pythonw.exe"):
        return
    # exe가 runtime 폴더 밖(배포본 맨 위)에 있어 Python이 이 폴더를 site 폴더로 보지 않는다:
    # 직접 등록해야 그 안의 .pth(pywin32의 DLL 경로 설정 등)가 적용된다
    import site

    site.addsitedir(os.path.join(os.path.dirname(sys.executable), "runtime", "Lib", "site-packages"))
    args = sys.orig_argv[1:]
    if args and args[0].startswith("-"):
        return
    sys.argv = [sys.executable, *args]
    from dropconvert.launch import run

    os._exit(run())  # 여기서 끝내야 Python이 PDF 경로를 스크립트로 실행하려 들지 않는다


_launch()
