"""영상 받기(준퐁당 1.1) 글자: ui/download_window.py, dl_engine.py, dl_threads.py."""
EN = {
    # 시작 창·트레이
    "영상 받기": "Download video",
    "영상 받기 (유튜브·스레드)": "Download video (YouTube·Threads)",
    "유튜브·스레드·인스타그램 주소를 붙여 넣으면 MP4·MP3로 저장": "Paste a YouTube·Threads·Instagram link to save MP4·MP3",
    "영상 받기 완료": "Video downloaded",
    # 창
    "유튜브 · 스레드 · 인스타그램 · 페이스북": "YouTube · Threads · Instagram · Facebook",
    "영상 주소를 붙여 넣으세요 (여러 개면 한 줄에 하나씩)\n예) https://youtu.be/…   https://www.threads.com/@…/post/…":
        "Paste video links (one per line)\ne.g. https://youtu.be/…   https://www.threads.com/@…/post/…",
    "주소 붙여넣기": "Paste link",
    "지우기": "Clear",
    "주소 {n}개": "{n} link(s)",
    "클립보드에 주소가 없습니다": "No link in the clipboard",
    "클립보드에서 넣었습니다": "added from clipboard",
    "저장 위치": "Save to",
    "바꾸기": "Change",
    "열기": "Open",
    "저장할 폴더": "Folder to save to",
    "⬇  받기": "⬇  Download",
    "받기 목록": "Downloads",
    "끝난 것 지우기": "Clear finished",
    "아직 받은 영상이 없습니다. 주소를 넣고 [받기]를 누르세요.\n브라우저 주소창의 주소를 이 창으로 끌어다 놓아도 됩니다.":
        "Nothing downloaded yet. Paste a link and press [Download].\nYou can also drag a link from the browser's address bar here.",
    "고급 (로그인·학교망·엔진 업데이트)": "Advanced (sign-in · school network · engine update)",
    "로그인한 브라우저 쓰기": "Use a signed-in browser",
    "비공개 계정·연령 제한·로그인해야 보이는 글을 받을 때만 고르세요. 그 브라우저는 모두 닫은 뒤 받으세요(파이어폭스가 가장 잘 됩니다).":
        "Only for private accounts, age-restricted or sign-in-only posts. Close that browser first (Firefox works best).",
    "인증서 오류 무시 (학교망에서 '인증서' 오류로 실패할 때만)": "Ignore certificate errors (only if a school network causes 'certificate' errors)",
    "재생목록 주소면 목록 전체 받기": "Download the whole playlist for playlist links",
    "엔진 업데이트": "Update engine",
    "부품 폴더": "Components folder",
    "유튜브가 갑자기 안 받아지면 누르세요(yt-dlp 새 판을 받습니다).": "Press this if YouTube suddenly stops working (gets the latest yt-dlp).",
    "엔진: yt-dlp {v}": "Engine: yt-dlp {v}",
    "엔진: 아직 설치하지 않음": "Engine: not installed yet",
    "받는 중에는 업데이트할 수 없습니다.": "Can't update while downloading.",
    "본인 저작물·허락받은 자료·수업 목적(저작권법 제25조) 범위에서만 쓰세요. 유튜브 약관은 프리미엄 저장 외의 다운로드를 허용하지 않습니다.":
        "Use only for your own content, content you have permission for, or classroom fair use. "
        "YouTube's Terms of Service do not allow downloading except via YouTube Premium.",
    # 형식·브라우저
    "MP4 1080p (PPT·한글에서 잘 열림)": "MP4 1080p (plays in PowerPoint)",
    "MP4 720p (가볍게)": "MP4 720p (smaller)",
    "최고 화질 (4K까지, 용량 큼)": "Best quality (up to 4K, large)",
    "MP3 소리만": "MP3 audio only",
    "M4A 소리만 (변환 없이 원음)": "M4A audio only (original, no conversion)",
    "사용 안 함": "Don't use",
    "파이어폭스": "Firefox",
    "네이버 웨일": "NAVER Whale",
    "엣지": "Edge",
    "크롬": "Chrome",
    # 줄 상태
    "기다리는 중": "Waiting",
    "연결하는 중…": "Connecting…",
    "영상": "video",
    "소리": "audio",
    "남은 시간 {t}": "{t} left",
    "합치는 중": "Merging",
    "변환하는 중": "Converting",
    "완료 · {size} · {names}": "Done · {size} · {names}",
    "폴더": "Folder",
    "자르기": "Trim",
    "다시": "Retry",
    "목록에서 빼기": "Remove from list",
    "멈추는 중…": "Stopping…",
    "취소했습니다.": "Cancelled.",
    "받지 못했습니다.": "Download failed.",
    "받는 중 오류가 났습니다: {e}": "Error while downloading: {e}",
    "저장 폴더를 만들 수 없습니다: {f}": "Can't create the folder: {f}",
    # 부품
    "처음 한 번 부품을 내려받아야 합니다: {names} (약 {mb}MB). [받기]를 누르면 자동으로 설치합니다.":
        "Components are needed once: {names} (about {mb} MB). They install automatically when you press [Download].",
    "부품 설치": "Install components",
    "다시 설치": "Install again",
    "멈추기": "Stop",
    "{name} 받는 중… {done} / {total}": "Downloading {name}… {done} / {total}",
    "{name} 받는 중… {done}": "Downloading {name}… {done}",
    "부품 설치를 멈췄습니다.": "Component installation stopped.",
    "부품을 받지 못했습니다. 인터넷 연결을 확인해 주세요. ({error})": "Couldn't download components. Check your internet connection. ({error})",
    "인증서 확인에 실패해 부품을 받지 못했습니다(학교망 보안 장비). 다른 인터넷(휴대폰 핫스팟 등)에서 한 번만 설치해 주세요.":
        "Certificate check failed (school network security device). Install once on another connection (e.g. a phone hotspot).",
    "부품을 설치한 뒤 받습니다…": "Will download after installing components…",
    "부품(yt-dlp)이 없어 받지 못했습니다. 위의 [다시 설치]를 눌러 주세요.": "yt-dlp is missing. Press [Install again] above.",
    # 오류 안내(dl_engine·dl_threads)
    "인증서 확인에 실패했습니다. 학교망 보안 장비 때문일 수 있습니다. 아래 [고급]의 '인증서 오류 무시'를 켜고 다시 받아 보세요.":
        "Certificate check failed, possibly due to a school network device. Turn on 'Ignore certificate errors' under [Advanced] and retry.",
    "유튜브가 로봇 확인을 요구합니다. 잠시 뒤 다시 하거나, [고급]에서 로그인한 브라우저를 골라 보세요.":
        "YouTube asks to confirm you're not a bot. Try again later or choose a signed-in browser under [Advanced].",
    "브라우저 로그인 정보를 읽지 못했습니다. 그 브라우저를 모두 닫고 다시 하거나 다른 브라우저(파이어폭스 권장)를 고르세요.":
        "Couldn't read the browser's sign-in. Close that browser and retry, or choose another (Firefox recommended).",
    "브라우저 로그인 정보를 읽지 못했습니다(크롬·엣지는 보안 때문에 막힐 수 있음). 파이어폭스로 로그인해 고르세요.":
        "Couldn't read the browser's sign-in (Chrome·Edge may block it). Sign in with Firefox and choose it.",
    "브라우저가 켜져 있어 로그인 정보를 읽지 못했습니다. 그 브라우저를 모두 닫고 다시 받아 보세요.":
        "The browser is open, so its sign-in couldn't be read. Close it completely and retry.",
    "비공개 영상이라 받을 수 없습니다.": "This video is private.",
    "채널 멤버십 전용 영상이라 받을 수 없습니다.": "This video is for channel members only.",
    "연령 제한 영상입니다. [고급]에서 로그인한 브라우저를 골라야 받을 수 있습니다.":
        "Age-restricted video. Choose a signed-in browser under [Advanced].",
    "영상을 볼 수 없는 상태입니다(삭제·비공개·지역 제한).": "Video unavailable (deleted, private or region-locked).",
    "로그인해야 볼 수 있는 글입니다. [고급]에서 로그인한 브라우저를 골라 보세요.":
        "This post requires sign-in. Choose a signed-in browser under [Advanced].",
    "지원하지 않는 주소입니다. 글(게시물) 하나의 주소를 복사했는지 확인하세요.": "Unsupported link. Make sure you copied the link of a single post.",
    "주소 모양이 올바르지 않습니다.": "The link is not valid.",
    "사이트가 받기를 막았습니다(403). [고급] → 엔진 업데이트 후 다시 해 보세요.": "The site blocked the download (403). Try Advanced → Update engine.",
    "너무 자주 받아서 사이트가 잠시 막았습니다. 몇 분 뒤 다시 해 보세요.": "Too many requests; the site blocked you briefly. Try again in a few minutes.",
    "FFmpeg 부품이 없거나 손상되었습니다. [부품 설치]를 다시 눌러 주세요.": "FFmpeg is missing or damaged. Press [Install components] again.",
    "영상을 찾을 수 없습니다(404). 주소가 맞는지 확인해 주세요.": "Video not found (404). Check the link.",
    "인터넷에 연결되어 있지 않습니다(망분리 PC에서는 받을 수 없습니다).": "No internet connection (not possible on an isolated network PC).",
    "사이트에서 내용을 가져오지 못했습니다. 주소와 인터넷 연결을 확인해 주세요.": "Couldn't load the page. Check the link and your connection.",
    "연결 시간이 초과되었습니다. 인터넷 연결을 확인해 주세요.": "The connection timed out. Check your internet connection.",
    "yt-dlp를 실행하지 못했습니다. [부품 설치]를 다시 눌러 주세요.": "Couldn't run yt-dlp. Press [Install components] again.",
    "이 글에서 영상을 찾지 못했습니다. 사진만 있는 글이거나, 로그인해야 보이는 글일 수 있습니다.":
        "No video found in this post. It may be photos only, or visible only when signed in.",
    "스레드에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요.": "Couldn't connect to Threads. Check your internet connection.",
    "영상 파일을 받지 못했습니다. 잠시 뒤 다시 해 보세요.": "Couldn't download the video file. Try again later.",
    # 라이선스 창
    "yt-dlp (처음 받을 때 내려받음)": "yt-dlp (downloaded on first use)",
    "Deno (처음 받을 때 내려받음)": "Deno (downloaded on first use)",
    "FFmpeg 실행 파일 (처음 받을 때 내려받음)": "FFmpeg executables (downloaded on first use)",
    "유튜브 영상 주소 해독(yt-dlp가 사용)": "Decoding YouTube video URLs (used by yt-dlp)",
    "영상·소리 합치기, MP3 변환, 영상 용량 줄이기": "Merging video·audio, MP3 conversion, video shrinking",
}
