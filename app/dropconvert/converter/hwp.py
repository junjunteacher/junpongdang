"""한컴오피스 한글 COM 자동화.

한컴 자체 엔진으로 열고 저장하므로 표·글꼴·레이아웃이 가장 정확하다.
한글은 HWP/HWPX뿐 아니라 PDF·DOCX도 열 수 있어서, PDF → 한글 변환에도 쓴다.
"""
from __future__ import annotations

import logging
from pathlib import Path

from .. import HWP_MODULE_NAME
from ..i18n import tr
from . import ConversionError
from .automation import ComApp, finish, temp_sibling

log = logging.getLogger(__name__)

# SaveAs 형식 이름
HWP, HWPX, PDF = "HWP", "HWPX", "PDF"


class HwpApp(ComApp):
    prog_id = "HWPFrame.HwpObject"
    exe_name = "hwp.exe"
    display_name = "한컴오피스 한글"
    # 한글 확인 창의 긍정 버튼은 Y: 보안 확인 '접근 허용(Y)', 호환 문서 저장 '계속(Y)'
    answer_key = 0x59

    def __init__(self) -> None:
        super().__init__()
        # 한글 버전마다 등록 이름·실행 파일이 다를 수 있다: 실제로 설치된 것을 찾아 쓴다
        if found := find_hancom():
            self.prog_id, self.exe_name = found

    def setup(self) -> None:
        # 보안 승인 모듈이 등록돼 있으면 파일 접근 확인 창을 생략한다. 실패해도(모듈 없음·64비트 한글 등)
        # 확인 창에 Y로 대신 답하는 장치가 있어 변환은 되지만, 원인을 찾을 수 있게 기록은 남긴다
        try:
            ok = bool(self.app.RegisterModule("FilePathCheckDLL", HWP_MODULE_NAME))
        except Exception as e:
            ok = False
            log.warning("한글 보안 모듈 등록 중 오류: %r", e)
        if not ok:
            log.warning("한글 보안 모듈을 등록하지 못했습니다: 파일 접근 확인 창에 자동으로 답합니다")
        self.app.XHwpWindows.Item(0).Visible = False

    def convert(self, src: Path, out: Path, fmt: str) -> Path:
        """src를 열어 fmt 형식으로 out에 저장. 원본은 저장하지 않고 닫는다."""
        hwp = self.app
        tmp = temp_sibling(out)

        def work():
            opened = hwp.Open(str(src.resolve()), "", "forceopen:true;versionwarning:false;suspendpassword:true")
            if not opened:
                raise ConversionError(tr("한글에서 열 수 없습니다(암호가 걸렸거나 손상됨): {name}").format(name=src.name))
            try:
                if not hwp.SaveAs(str(tmp.resolve()), fmt, ""):
                    raise ConversionError(tr("한글에서 {fmt}로 저장하지 못했습니다: {name}").format(fmt=fmt, name=src.name))
            finally:
                hwp.Clear(1)  # 변경 내용 버리고 닫기

        try:
            self.call(work, what=src.name)
            return finish(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)

    def to_pdf(self, src: Path, out: Path) -> Path:
        return self.convert(src, out, PDF)


_MAX_VERSIONED = 9  # HWPFrame.HwpObject.1 ~ .9 (한글 2024는 .2)


def _default_value(path: str, view: int = 0) -> str | None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, path, 0, winreg.KEY_READ | view) as key:
            value = winreg.QueryValueEx(key, "")[0]
            return str(value) if value else None
    except OSError:
        return None


def _exe_from_command(command: str) -> Path | None:
    """LocalServer32 값('"C:\\...\\Hwp.exe" -Automation' 또는 따옴표 없는 형태)에서 실행 파일 경로만."""
    command = command.strip()
    if command.startswith('"'):
        return Path(command[1:].split('"', 1)[0])
    end = command.lower().find(".exe")
    return Path(command[:end + 4]) if end >= 0 else None


def _server_exe(prog_id: str) -> Path | None:
    """ProgID가 가리키는 한글 실행 파일. 지운 버전의 등록 정보만 남아 파일이 없으면 None."""
    import winreg

    clsid = _default_value(f"{prog_id}\\CLSID")
    if not clsid:
        return None
    # 32비트 한글은 WOW6432Node 쪽에 등록된다: 64비트·32비트 보기를 모두 본다
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        command = _default_value(f"CLSID\\{clsid}\\LocalServer32", view)
        exe = _exe_from_command(command) if command else None
        if exe and exe.is_file():
            return exe
    return None


def _prog_id_candidates() -> list[str]:
    """버전과 무관한 이름 → 현재 버전 → 번호 붙은 이름(큰 번호부터). 한글 버전마다 등록 방식이 조금씩 달라서."""
    base = HwpApp.prog_id
    ids = [base]
    if cur := _default_value(f"{base}\\CurVer"):
        ids.append(cur)
    ids += [f"{base}.{n}" for n in range(_MAX_VERSIONED, 0, -1)]
    return list(dict.fromkeys(ids))


def find_hancom() -> tuple[str, str] | None:
    """설치된 한글(버전 무관)의 (ProgID, 실행 파일 이름). 실행 파일이 실제로 있는 것만."""
    for prog_id in _prog_id_candidates():
        if exe := _server_exe(prog_id):
            return prog_id, exe.name
    return None


def hancom_available() -> bool:
    return find_hancom() is not None
