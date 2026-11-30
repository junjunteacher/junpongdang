"""PDF 보기·편집(ui/pdf_editor.py, converter/pdf_edit.py), 진행 창, 정보·라이선스 창, 화면 캡처 오버레이."""
EN = {
    # PDF 보기·편집 창
    "PDF 보기·편집": "View & edit PDF",
    "원래 {n}쪽": "was p.{n}",
    "{deg}° 회전": "rotated {deg}°",
    "쪽 목록": "Page list",
    "사이드바 보기: 썸네일 + 큰 화면": "Sidebar view: thumbnails + large preview",
    "격자 보기: 쪽을 한눈에 정리": "Grid view: see all pages at a glance",
    "다른 PDF 열기 (Ctrl+O)": "Open another PDF (Ctrl+O)",
    "이전 쪽 (PageUp)": "Previous page (PageUp)",
    "다음 쪽 (PageDown)": "Next page (PageDown)",
    "왼쪽으로 회전 (Ctrl+Shift+R)": "Rotate left (Ctrl+Shift+R)",
    "오른쪽으로 회전 (Ctrl+R)": "Rotate right (Ctrl+R)",
    "한 칸 앞으로 (Ctrl+←)": "Move earlier (Ctrl+←)",
    "한 칸 뒤로 (Ctrl+→)": "Move later (Ctrl+→)",
    "선택한 쪽 삭제 (Delete) — 되돌릴 수 있어요": "Delete selected pages (Delete) — you can undo",
    "되돌리기 (Ctrl+Z)": "Undo (Ctrl+Z)",
    "축소 (Ctrl+휠)": "Zoom out (Ctrl+Wheel)",
    "확대 (Ctrl+휠)": "Zoom in (Ctrl+Wheel)",
    "폭 맞춤": "Fit width",
    "폭에 맞추기": "Fit to width",
    "새 파일로 저장": "Save as new file",
    "원본은 그대로 두고 새 파일로 저장 (Ctrl+S)": "Save as a new file and keep the original (Ctrl+S)",
    "PDF를 여기로 끌어다 놓아 주세요": "Drag a PDF here",
    "모든 쪽을 보고, 순서를 바꾸거나 필요 없는 쪽을 지운 뒤 새 파일로 저장해요.":
        "See every page, reorder or delete the ones you don't need, then save as a new file.",
    "PDF 열기": "Open PDF",
    "모든 쪽을 지울 수는 없어요": "You can't delete every page",
    "{n}쪽을 지웠어요": "Deleted {n} page(s)",
    "되돌리기": "Undo",
    "되돌렸어요": "Undone",
    "저장하지 못했어요: {error}": "Couldn't save: {error}",
    "저장했어요 · {name}": "Saved · {name}",
    "폴더에서 보기": "Show in folder",
    "바꾼 내용을 새 파일로 저장할까요?": "Save your changes as a new file?",
    "저장하지 않으면 지금까지 바꾼 순서·삭제·회전이 사라져요. 원본 파일은 어느 쪽이든 그대로예요.":
        "If you don't save, your reordering, deletions and rotations will be lost. "
        "The original file stays unchanged either way.",
    "저장": "Save",
    "저장 안 함": "Don't save",
    "취소": "Cancel",
    "{name} (편집됨)": "{name} (edited)",
    "{n}쪽": "{n} pages",
    "불러오는 중 {done}/{total}": "Loading {done}/{total}",
    "{n}쪽 선택": "{n} selected",
    "편집됨": "Edited",
    # PDF 편집 엔진(저장 실패 시 화면에 보이는 오류)
    "남은 쪽이 없어 저장할 수 없습니다": "There are no pages left to save",
    "원본 PDF가 그사이 바뀌었습니다. 다시 열어 주세요.": "The original PDF has changed in the meantime. Please open it again.",
    # 진행 창
    "결과 위치 열기": "Open result folder",
    "지금 파일까지만 끝내고 멈춥니다": "Stops after the current file",
    "{label} 중": "{label}…",
    "준비 중…": "Getting ready…",
    "{done} / {total}개 완료": "{done} / {total} done",
    "대기 {n}개": "{n} waiting",
    "멈추는 중…": "Stopping…",
    # 정보 창
    "함께 쓴 오픈소스: PySide6(Qt, LGPL) · FFmpeg(LGPL, 화면 녹화) · PyMuPDF(AGPL) · Pillow · pi-heif\n"
    "NumPy · pynput · pywin32 · 글꼴: Pretendard(SIL OFL) · 아이콘: Lucide(ISC)":
        "Open source used: PySide6 (Qt, LGPL) · FFmpeg (LGPL, screen recording) · PyMuPDF (AGPL) · Pillow · pi-heif\n"
        "NumPy · pynput · pywin32 · Font: Pretendard (SIL OFL) · Icons: Lucide (ISC)",
    "{app} 정보": "About {app}",
    "버전 {version}": "Version {version}",
    "끌어다 놓고 Q — 파일 변환이 '퐁'": "Drag, press Q — files go 'plop'",
    "만든 사람": "Made by",
    "연락처": "Contact",
    "오픈소스 라이선스": "Open-source licenses",
    "이 앱(AGPL-3.0)과 함께 쓴 오픈소스의 출처·라이선스 전문":
        "Sources and full license texts for this app (AGPL-3.0) and the open source it uses",
    "확인": "OK",
    # 오픈소스 라이선스 창
    "실행 환경": "Runtime",
    "창·메뉴 화면": "Windows and menus",
    "license|화면 녹화": "Screen recording",
    "PDF 변환·편집": "PDF conversion & editing",
    "이미지 변환": "Image conversion",
    "아이폰 사진(HEIC) 읽기": "Reading iPhone photos (HEIC)",
    "이미지 계산": "Image processing",
    "드래그·단축키 감지": "Detecting drags and shortcuts",
    "Windows 기능(COM)": "Windows features (COM)",
    "pynput이 사용": "Used by pynput",
    "화면 녹화의 컴퓨터 소리·마이크": "Computer audio and microphone for screen recording",
    "영상 자르기·붙이기(Windows 기본 영상 편집 연결)": "Cut & join videos (uses the built-in Windows video editing)",
    "HWP 문서 읽기": "Reading HWP documents",
    "한글 자동화 보안 모듈(FilePathCheckerModuleExample)":
        "Hancom Office automation security module (FilePathCheckerModuleExample)",
    "한글과컴퓨터 배포": "Distributed by Hancom",
    "한글 자동화 파일 접근 승인": "File access approval for Hancom Office automation",
    "글꼴": "Fonts",
    "Lucide (일부 아이콘)": "Lucide (some icons)",
    "아이콘": "Icons",
    "Visual C++ 런타임": "Visual C++ Runtime",
    "Microsoft 재배포 허용": "Microsoft redistributable",
    "실행에 필요한 DLL": "DLLs needed to run",
    "이 앱은 GNU AGPL-3.0 라이선스로 무료 배포합니다. 소스 코드는 설치 폴더의 app\\dropconvert에 들어 있습니다. "
    "고쳐서 다른 사람에게 배포하면 고친 소스도 같은 라이선스로 공개해야 하며, 어떠한 보증도 없이 제공됩니다.":
        "This app is distributed free of charge under the GNU AGPL-3.0 license. The source code is in "
        "app\\dropconvert inside the install folder. If you modify it and share it with others, you must publish "
        "your modified source under the same license. It comes with no warranty of any kind.",
    "{app} 오픈소스 라이선스": "{app} open source licenses",
    "라이선스 전문 폴더 열기": "Open license texts folder",
    "닫기": "Close",
    # 화면 캡처 오버레이
    "드래그해서 영역을 고르면 바로 복사됩니다 · Esc 취소": "Drag to select an area — it's copied right away · Esc to cancel",
    "녹화할 영역을 드래그하세요 · 클릭하면 이 화면 전체 · Esc 취소":
        "Drag the area to record · Click for the whole screen · Esc to cancel",
    "화면을 찍지 못했습니다.": "Couldn't capture the screen.",
    "클립보드에 복사했어요": "Copied to clipboard",
    "Ctrl+V로 붙여넣기": "Paste with Ctrl+V",
    "무료 배포": "free",
}
