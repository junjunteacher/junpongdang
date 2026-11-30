"""트레이 앱(app.py)·녹화 흐름(ui/recording.py)·드래그 트리거(drag_detector.py)·시작 검사(launch.py)."""
EN = {
    # 변환 결과 요약
    "화질 유사도 {pct}%": "quality match {pct}%",
    "처리할 파일이 없습니다": "No files to process",
    "{label} 실패": "{label} failed",
    "{label}: {done}개 완료, {failed}개 실패": "{label}: {done} done, {failed} failed",
    "{label} 완료": "{label} done",
    "외 {count}개": "and {count} more",
    "알 수 없는 오류: {error}": "Unexpected error: {error}",
    "{label} 중 {done}/{total}": "{label}: {done}/{total}",
    "(클릭하면 결과 위치 열기)": "(Click to open the result)",
    # 시작 알림·상태
    "{app} 실행 중": "{app} is running",
    "{trigger}로 변환 패널을 열 수 있습니다.": "Use {trigger} to open the convert panel.",
    "{key}로 화면 일부를 캡처할 수 있습니다.": "Press {key} to capture part of the screen.",
    "트레이 아이콘을 클릭하면 PDF 보기·편집 창이 열립니다.": "Click the tray icon to open the PDF viewer & editor.",
    "드래그 단축키를 쓸 수 없습니다": "Drag shortcut isn't available",
    "보안 프로그램이 마우스·키보드 감지를 막은 것 같습니다.\n"
    "트레이 아이콘 우클릭 > '변환 메뉴 열기 (고정)'으로 변환할 수 있습니다.":
        "A security program seems to be blocking mouse and keyboard detection.\n"
        "You can still convert: right-click the tray icon > 'Open convert menu (pinned)'.",
    "단축키 꺼짐": "Shortcut off",
    # 트레이 메뉴
    "단축키 사용": "Use shortcut",
    "변환 메뉴 열기 (고정)": "Open convert menu (pinned)",
    "화면 캡처": "Screenshot",
    "화면 녹화": "Record screen",
    "녹화 끝내기": "Stop recording",
    "PDF 보기·편집": "View & edit PDF",
    "영상 자르기·붙이기": "Cut & join videos",
    "진행 창 보기": "Show progress window",
    "설정…": "Settings…",
    "정보": "About",
    "끝내기": "Quit",
    "새 버전 {version} 받기": "Get new version {version}",
    # 설정·다시 시작
    "설정을 저장하지 못했습니다": "Couldn't save settings",
    "이번 실행 동안만 적용됩니다.": "They'll apply only until you close the app.",
    "자동 실행 설정에 실패했습니다: {error}": "Couldn't change the start-with-Windows setting: {error}",
    "새 테마·언어는 앱을 다시 시작하면 적용됩니다.\n지금 다시 시작할까요?":
        "The new theme or language will apply after a restart.\nRestart now?",
    "지금은 다시 시작할 수 없습니다": "Can't restart right now",
    "변환·녹화가 끝난 뒤 트레이 메뉴 > 종료 후 다시 실행해 주세요.":
        "When converting or recording is done, choose Quit from the tray menu and start the app again.",
    "다시 시작하지 못했습니다": "Couldn't restart",
    "트레이 메뉴 > 종료 후 다시 실행해 주세요.": "Please choose Quit from the tray menu and start the app again.",
    # 캡처·녹화
    "캡처 실패": "Screenshot failed",
    "캡처를 저장할 폴더를 골라 주세요 (처음 한 번만 묻습니다. 설정에서 바꿀 수 있어요)":
        "Choose a folder for screenshots (asked only once; you can change it in Settings)",
    "캡처 저장 실패": "Couldn't save screenshot",
    "저장 폴더를 쓸 수 없습니다: {error}": "Can't write to the save folder: {error}",
    "파일을 쓰지 못했습니다: {path}": "Couldn't write the file: {path}",
    "캡처 저장됨": "Screenshot saved",
    "(클릭하면 저장 위치 열기)": "(Click to open the folder)",
    "녹화 실패": "Recording failed",
    "녹화 저장됨": "Recording saved",
    "이 버전에는 화면 녹화 부품이 없습니다. 새 버전을 설치해 주세요.":
        "This version doesn't include screen recording. Please install the latest version.",
    # 새 버전 알림
    "{app} 새 버전 {version}": "{app} {version} is available",
    "지금 쓰는 버전은 {version}입니다.": "You're using version {version}.",
    "이 알림을 누르면 업데이트 방법 안내가 열립니다. 받은 zip의 exe를 실행하면 설정은 그대로 두고 업데이트됩니다.":
        "Click here to see how to update. Run the exe from the downloaded zip to update; your settings are kept.",
    # 시작 검사
    "{app}는 Windows 전용입니다.": "{app} runs on Windows only.",
    "{app}가 이미 실행 중입니다. 작업 표시줄 트레이를 확인하세요.":
        "{app} is already running. Check the system tray on the taskbar.",
    "시스템 트레이를 사용할 수 없습니다.": "The system tray isn't available.",
    "{app}는 Windows 10(1809 이상) 또는 Windows 11에서 실행됩니다.\n"
    "Windows를 업데이트한 뒤 다시 실행해 주세요.":
        "{app} needs Windows 10 (version 1809 or later) or Windows 11.\n"
        "Please update Windows and try again.",
    # 드래그 트리거
    "드래그 중 Q 키": "Q key while dragging",
    "Ctrl+Shift + 드래그": "Ctrl+Shift + drag",
    "왼쪽 Alt + 드래그": "Left Alt + drag",
}
