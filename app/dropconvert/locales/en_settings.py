"""설정 창(ui/settings_dialog.py)."""
EN = {
    "설정": "Settings",
    "화면": "Display",
    "테마": "Theme",
    "블랙": "Black",
    "화이트": "White",
    "언어": "Language",
    "저장하면 앱이 잠깐 꺼졌다가 다시 켜지며 적용됩니다. 변환 메뉴의 칸 이름은 어느 언어에서나 영어로 보입니다.":
        "Saving restarts the app briefly to apply. Slot names in the convert menu are always shown in English.",
    "변환 메뉴 여는 방법": "How to open the convert menu",
    "드래그 중 Q 키 (추천)": "Press Q while dragging (recommended)",
    "파일을 끄는 동안 Q를 누르면 메뉴가 열립니다. 메뉴 밖에 놓으면 평소 드래그와 똑같이 동작합니다.":
        "Press Q while dragging a file to open the menu. Dropping outside the menu works like a normal drag.",
    "Ctrl+Shift + 드래그": "Ctrl+Shift + drag",
    "메뉴 밖에 놓으면 탐색기가 바로가기를 만듭니다.": "Dropping outside the menu makes File Explorer create a shortcut.",
    "왼쪽 Alt + 드래그": "Left Alt + drag",
    "관리자 권한으로 실행된 창 위에서는 단축키가 동작하지 않습니다. 트레이 아이콘 우클릭 > '변환 메뉴 열기 (고정)'을 쓰세요.":
        "Shortcuts don't work over windows running as administrator. "
        "Right-click the tray icon > 'Open convert menu (pinned)' instead.",
    "결과 파일 저장 위치": "Where to save results",
    "비워 두면 원본과 같은 폴더": "Leave empty to use the original file's folder",
    "폴더 선택": "Choose folder",
    "원본은 바뀌지 않습니다. 이름 뒤에 _converted 또는 _compressed가 붙은 새 파일이 생깁니다.":
        "Originals are never changed. A new file ending in _converted or _compressed is created.",
    "형식 바꾸기": "Converting",
    "JPG·WEBP 품질": "JPG·WEBP quality",
    "높을수록 선명하고 용량이 큼": "Higher is sharper but larger",
    "PDF를 이미지로": "PDF to images",
    "인쇄용 300, 화면용 150": "300 for print, 150 for screen",
    "여러 이미지를 PDF로 바꿀 때 한 파일로 묶기": "Combine several images into one PDF",
    "화면 캡처": "Screenshot",
    "녹화": "Recording",
    "비워 두면 처음 저장할 때 묻습니다": "Leave empty to be asked the first time you save",
    "영역을 고르면 바로 클립보드에 복사됩니다. 옆에 뜨는 [저장]을 누르면 이 폴더에 PNG로 저장됩니다.":
        "The area you select is copied to the clipboard right away. Press [Save] next to it to save a PNG here.",
    "화면 녹화할 때 컴퓨터 소리도 녹음": "Record computer sound while recording the screen",
    "화면 녹화할 때 마이크 소리도 녹음": "Record the microphone while recording the screen",
    "컴퓨터 소리는 동영상·수업 자료처럼 스피커로 나오는 소리입니다. 녹화한 영상(MP4)도 이 폴더에 저장됩니다.":
        "Computer sound is whatever plays through your speakers, like videos. Recordings (MP4) are saved here too.",
    "PDF 기본 앱": "Default PDF app",
    "PDF 기본 앱으로 정하기": "Make default PDF app",
    "기본 앱 해제": "Remove as default",
    "Windows 설정 창이 열리면 [기본값으로 설정]을 눌러 주세요(Windows 보안상 마지막 한 번은 직접 눌러야 합니다). 해제하면 원래 PDF 프로그램으로 돌아갑니다.":
        "When Windows Settings opens, click [Set default] (Windows requires you to do this last step yourself). "
        "Removing it returns PDFs to your previous program.",
    "설치한 앱에서만 정할 수 있습니다.": "Only available in the installed app.",
    "지금 PDF 파일을 열면 이 앱이 열립니다.": "PDF files currently open in this app.",
    "지금 PDF 파일은 다른 프로그램으로 열립니다.": "PDF files currently open in another program.",
    "Windows 설정을 열지 못했습니다": "Could not open Windows Settings",
    "시작": "Startup",
    "Windows를 켤 때 자동으로 실행": "Start automatically with Windows",
    "새 버전이 나오면 알림": "Notify me about new versions",
    "하루 한 번 최신 버전 번호만 확인합니다. 개인정보는 보내지 않고, 설치는 직접 하실 때만 됩니다. 인터넷이 막힌 PC에서는 조용히 넘어갑니다.":
        "Checks only the latest version number once a day. No personal data is sent, and nothing installs unless "
        "you do it. Offline PCs simply skip the check.",
    "오픈소스 라이선스": "Open-source licenses",
    "취소": "Cancel",
    "저장": "Save",
    "결과 파일을 저장할 폴더": "Folder for results",
    "캡처를 저장할 폴더": "Folder for screenshots",
    "변환 메뉴 칸": "Menu slots",
    "칸을 끌어 원하는 자리에 놓으면 서로 자리를 바꿉니다. 오른쪽 '빼 둔 칸'에 놓으면 메뉴에서 빠지고, 다시 빈자리로 끌어 오면 들어갑니다. 칸을 누른 뒤 옮길 자리를 눌러도 됩니다. 자리만 바뀌고 하는 일은 그대로입니다.":
        "Drag a slot onto another spot to swap them. Drop it in 'Hidden' on the right to remove it from the menu, "
        "and drag it back to an empty spot to add it again. You can also click a slot, then click where it should go. "
        "Only the position changes; each slot works the same.",
    "기본 배치로": "Reset layout",
    "변환 메뉴 칸 배치": "Menu slot layout",
    "빼 둔 칸": "Hidden",
    "여기로 끌어 놓으면 메뉴에서 빠집니다": "Drop here to remove from the menu",
    "칸을 하나 이상 남겨 두세요.": "Keep at least one slot.",
}
