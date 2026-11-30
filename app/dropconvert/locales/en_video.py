"""영상 자르기·붙이기 창(ui/video_editor.py, seek_bar.py, range_slider.py, video_view.py, converter/video_edit.py)과
화면 녹화 엔진(ui/screen_recorder.py, audio_mixer.py)."""
EN = {
    # 영상 자르기·붙이기 창
    "동영상": "Videos",
    "길이 확인 중…": "Checking length…",
    "영상 자르기·붙이기": "Cut & join videos",
    "재생할 수 없습니다: {msg}": "Can't play this video: {msg}",
    "① 재생하다 자를 곳에서 [여기서 자르기]  ② 필요 없는 조각은 [이 조각 빼기]  "
    "③ [MP4로 저장] — 남은 조각이 목록 순서대로 붙습니다.":
        "① Play and press [Split here] where you want to cut  ② Remove clips you don't need with [Remove clip]  "
        "③ [Save as MP4] — the remaining clips are joined in list order.",
    "남길 구간": "Keep range",
    "재생": "Play",
    "일시정지": "Pause",
    "재생·일시정지 (스페이스)": "Play / pause (Space)",
    "여기서 자르기": "Split here",
    "지금 위치에서 영상을 두 조각으로 나눕니다 (S)": "Split the video into two clips at the current position (S)",
    "되돌리기": "Undo",
    "방금 한 자르기·빼기·순서 바꾸기를 취소 (Ctrl+Z)": "Undo the last split, removal or reorder (Ctrl+Z)",
    "시작을 여기로": "Start here",
    "이 조각이 지금 위치부터 시작하게 합니다(앞부분 버리기)":
        "Make this clip start at the current position (drops the beginning)",
    "끝을 여기로": "End here",
    "이 조각이 지금 위치에서 끝나게 합니다(뒷부분 버리기)": "Make this clip end at the current position (drops the ending)",
    "조각 미리 보기": "Preview clip",
    "고른 조각만 처음부터 끝까지 재생": "Play only the selected clip from start to end",
    "조각 목록": "Clips",
    "이 순서대로 붙습니다. 끌어서 순서를 바꿀 수 있습니다.": "Clips are joined in this order. Drag to reorder.",
    "영상 추가": "Add video",
    "뒤에 붙일 영상을 고릅니다(창에 끌어 넣어도 됩니다)": "Choose a video to add at the end (or drag it into this window)",
    "이 조각 빼기": "Remove clip",
    "고른 조각을 목록에서 뺍니다 (Delete). 원본 파일은 그대로이고 되돌리기로 살릴 수 있습니다":
        "Remove the selected clip from the list (Delete). "
        "The original file is kept, and you can bring it back with Undo",
    "앞으로": "Move up",
    "뒤로": "Move down",
    "저장 위치 열기": "Show in folder",
    "MP4로 저장": "Save as MP4",
    "모두 {time}": "Total {time}",
    "되돌렸습니다.": "Undone.",
    "붙일 영상 고르기": "Choose videos to add",
    "{name}: 열 수 없는 영상이라 목록에서 뺐습니다.": "{name}: This video can't be opened, so it was removed from the list.",
    "조각의 처음·끝과 너무 가까운 곳은 자를 수 없습니다. 재생 위치를 옮겨 주세요.":
        "You can't split too close to the start or end of a clip. Please move the play position.",
    "{time}에서 두 조각으로 나눴습니다. 필요 없는 조각을 골라 [이 조각 빼기]를 누르세요.":
        "Split into two clips at {time}. Select a clip you don't need and press [Remove clip].",
    "고른 조각: {start} ~ {end}  ({length})  · 파란 손잡이를 끌어 앞뒤를 줄일 수도 있습니다":
        "Selected clip: {start} ~ {end}  ({length})  · You can also drag the blue handles to trim it",
    "저장하는 중… 영상 길이에 따라 몇 분 걸릴 수 있습니다.": "Saving… This may take a few minutes for long videos.",
    "저장했습니다: {name}": "Saved: {name}",
    # 재생 위치·구간 막대, 재생 화면(화면 읽기 프로그램용 이름)
    "재생 위치": "Play position",
    "남길 구간과 재생 위치": "Keep range and play position",
    "영상 재생 화면": "Video player",
    # 저장(converter/video_edit.py) 오류
    "{name}: 남길 구간이 너무 짧습니다": "{name}: The keep range is too short",
    "편집할 영상이 없습니다": "There are no videos to edit",
    "영상을 찾을 수 없습니다: {name}": "Video not found: {name}",
    "영상 저장을 취소했습니다": "Video saving was canceled",
    "이 영상은 편집할 수 없습니다(Windows가 열 수 없는 형식일 수 있습니다)":
        "This video can't be edited (Windows may not support its format)",
    "영상을 저장하지 못했습니다(오류 {code})": "Couldn't save the video (error {code})",
    # 화면 녹화
    "녹화할 영역이 너무 작습니다.": "The recording area is too small.",
    "녹화 파일이 만들어지지 않았습니다.": "The recording file wasn't created.",
    "녹화하지 못했습니다: {message}": "Couldn't record: {message}",
    "화면을 가져오지 못했습니다: {message}": "Couldn't capture the screen: {message}",
    "소리를 녹음할 장치를 열지 못했습니다. 영상만 녹화됩니다.":
        "Couldn't open a sound device. Only video will be recorded.",

    "_편집": "_edited",  # 저장할 영상 파일 이름 뒤
    "도움말": "Help",
    "사용법 보기 (F1)": "How to use (F1)",
    "사용법 보기": "Show how to use",
    "영상 자르기·붙이기 사용법": "How to cut & join videos",
    "자르기·빼기·순서 바꾸기는 원본을 건드리지 않습니다. 잘못했으면 [되돌리기](Ctrl+Z)로 취소할 수 있습니다.":
        "Cutting, removing and reordering never touch the original. Made a mistake? Use [Undo] (Ctrl+Z).",
    "영상 넣기": "Add videos",
    "변환 메뉴의 Edit 칸에 영상을 놓거나, 이 창에 끌어 넣거나, {add}를 누릅니다. 여러 개를 넣으면 목록 순서대로 이어 붙습니다.":
        "Drop a video on the Edit slot of the menu, drag it into this window, or press {add}. "
        "Add several and they are joined in list order.",
    "보면서 자르기": "Watch and cut",
    "{play}을 누르고, 자르고 싶은 곳에서 {cut}를 누릅니다. 그 자리에서 영상이 두 조각으로 나뉘어 오른쪽 조각 목록에 생깁니다. 아래 막대를 누르거나 끌면 원하는 위치로 갑니다.":
        "Press {play}, then press {cut} where you want to split. The video splits into two pieces in the list "
        "on the right. Click or drag the bar below the video to jump to any point.",
    "필요 없는 부분 빼기": "Remove what you don't need",
    "버릴 조각을 목록에서 고르고 {remove}를 누릅니다. 앞이나 뒤만 조금 버리려면 그 위치에서 {start} 또는 {end}를 누르거나, '남길 구간' 막대의 양 끝 손잡이를 끕니다.":
        "Pick the piece to drop in the list and press {remove}. To trim just the start or end, press {start} "
        "or {end} at that point, or drag the handles at either end of the 'Keep range' bar.",
    "순서 정하기": "Set the order",
    "조각 목록에서 끌어 순서를 바꾸거나 {up}·{down}를 누릅니다. 위에서부터 차례로 붙습니다.":
        "Drag pieces in the list or press {up} / {down}. They are joined from top to bottom.",
    "확인하고 저장": "Check and save",
    "{preview}로 고른 조각만 재생해 보고, {save}을 누릅니다. 원본은 그대로 두고 첫 영상 옆에 새 파일(이름 뒤에 '{suffix}')을 만듭니다.":
        "Use {preview} to play just the selected piece, then press {save}. The original stays as it is; "
        "a new file (name ending in '{suffix}') is made next to the first video.",
    "단축키": "Shortcuts",
    "스페이스": "Space",
    "재생·일시정지": "Play / pause",
    "알겠어요": "Got it",
}
