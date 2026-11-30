"""변환 엔진(converter/)과 자체 설치(selfinstall.py)의 안내·오류 메시지."""
EN = {
    # converter/jobs.py: 동작 이름
    "PDF로 변환": "Convert to PDF",
    "JPG로 변환": "Convert to JPG",
    "PNG로 변환": "Convert to PNG",
    "WEBP로 변환": "Convert to WEBP",
    "BMP로 변환": "Convert to BMP",
    "긴 이미지 한 장(PNG)으로 변환": "Convert to one long image (PNG)",
    "긴 이미지 한 장(JPG)으로 변환": "Convert to one long image (JPG)",
    "한글(HWP)로 변환": "Convert to Hangul (HWP)",
    "한글(HWPX)로 변환": "Convert to Hangul (HWPX)",
    "Word로 변환": "Convert to Word",
    "Excel로 변환": "Convert to Excel",
    "PowerPoint로 변환": "Convert to PowerPoint",
    "텍스트로 변환": "Convert to text",
    "웹 문서(HTML)로 변환": "Convert to web page (HTML)",
    "용량 줄이기(고화질)": "Shrink file (high quality)",
    "용량 줄이기(균형)": "Shrink file (balanced)",
    "용량 줄이기(최대)": "Shrink file (maximum)",
    # converter/jobs.py: 결과·안내
    "한컴 없이 저장함: 세로쓰기 등 일부 서식이 달라질 수 있습니다":
        "Saved without Hancom Office: some formatting, such as vertical text, may look different",
    "지원하지 않는 파일입니다: {name}": "This file type isn't supported: {name}",
    "문서가 아닙니다: {name}": "This isn't a document: {name}",
    "이미지 {count}장 묶기": "Combining {count} images",
    "취소함: 남은 {count}개는 처리하지 않았습니다": "Canceled: {count} remaining file(s) were not processed",
    "저장 권한이 없습니다: {name}": "No permission to save here: {name}",
    "{name} 처리 중 오류: {error}": "Error while processing {name}: {error}",
    " 외 {count}개": " and {count} more",
    "이미지 {count}장 → {name}": "{count} images → {name}",
    "지원하지 않는 변환입니다: {name}": "This conversion isn't supported: {name}",
    "{name}은(는) 이미 그 형식입니다": "{name} is already in that format",
    "이 형식은 용량 줄이기를 지원하지 않습니다: {name}": "Shrinking isn't available for this file type: {name}",
    "{name}은(는) {target}(으)로 바꿀 수 없습니다": "\"{target}\" isn't available for {name}",
    # converter/automation.py, hwp.py
    "한컴오피스 한글": "Hancom Office Hangul",
    "문서 변환 구성요소(pywin32)가 없습니다": "A component needed for document conversion (pywin32) is missing",
    "이 변환에는 {app}이(가) 설치되어 있어야 합니다": "{app} must be installed for this conversion",
    "{app}이(가) 이미 열려 있어 변환할 수 없습니다. {app} 창을 모두 닫은 뒤 다시 시도해 주세요.":
        "Can't convert because {app} is already open. Please close all {app} windows and try again.",
    "{app}이(가) 응답하지 않아 중단했습니다": "Stopped because {app} isn't responding",
    "{app}이(가) 응답하지 않아 중단했습니다{what}. 확인 창이 떠 있었거나 문서가 너무 클 수 있습니다.":
        "Stopped because {app} isn't responding{what}. A dialog may have been open, or the document may be too large.",
    "{app} 처리 중 오류{what}: {error}": "{app} error{what}: {error}",
    "결과 파일이 만들어지지 않았습니다: {name}": "The output file wasn't created: {name}",
    "한글에서 열 수 없습니다(암호가 걸렸거나 손상됨): {name}":
        "Hangul can't open this file (it may be password-protected or damaged): {name}",
    "한글에서 {fmt}로 저장하지 못했습니다: {name}": "Hangul couldn't save it as {fmt}: {name}",
    # converter/compress.py, hwp_compress.py
    "여러 장이 든 이미지는 용량 줄이기를 지원하지 않습니다: {name}":
        "Shrinking isn't available for images with multiple frames: {name}",
    "이미 최적화된 파일이라 화질을 지키며 더 줄일 수 없습니다":
        "This file is already optimized and can't get smaller without losing quality",
    "긴 변을 {px}px로 줄임": "Longest side reduced to {px}px",
    "이미 최적화된 PDF라 화질을 지키며 더 줄일 수 없습니다":
        "This PDF is already optimized and can't get smaller without losing quality",
    "고해상도 그림 {count}개는 {dpi}DPI로 낮춤": "{count} high-resolution image(s) reduced to {dpi} DPI",
    "문서 안 그림이 이미 작아서 화질을 지키며 더 줄일 수 없습니다":
        "The images in this document are already small and can't get smaller without losing quality",
    # converter/export.py
    "글자를 찾지 못했습니다. 스캔한 그림 문서일 수 있습니다.":
        "No text found. This may be a scanned document.",
    "sheet|{n}쪽": "Page {n}",
    "{n}쪽-표{i}": "Page {n}-Table {i}",
    "표나 글자를 찾지 못했습니다. 스캔한 그림 문서일 수 있습니다.":
        "No tables or text found. This may be a scanned document.",
    # converter/image.py, pdf.py
    "이미지를 열 수 없습니다: {name}": "Can't open this image: {name}",
    "이미지 파일이 손상되었거나 읽을 수 없습니다: {name}": "This image is damaged or can't be read: {name}",
    "지원하지 않는 변환 형식: {target}": "Unsupported conversion format: {target}",
    "{name}은(는) 이미 {fmt} 형식입니다": "{name} is already a {fmt} file",
    "PDF를 열 수 없습니다: {name}": "Can't open this PDF: {name}",
    "암호가 걸린 PDF는 처리할 수 없습니다: {name}": "Password-protected PDFs can't be processed: {name}",
    "페이지가 없는 문서입니다: {name}": "This document has no pages: {name}",
    # converter/rhwp_engine.py
    "스마트 앱 컨트롤이 켜진 PC에서는 내장 HWP 엔진을 쓸 수 없습니다. "
    "한컴오피스 한글이 설치되어 있어야 HWP 문서를 변환할 수 있습니다":
        "The built-in HWP engine can't run while Smart App Control is on. "
        "Hancom Office Hangul must be installed to convert HWP documents",
    "HWP 변환 엔진(rhwp.exe)이 없습니다. 프로그램을 다시 설치해 주세요":
        "The HWP conversion engine (rhwp.exe) is missing. Please reinstall the app",
    "변환 시간이 너무 오래 걸려 멈췄습니다: {what}": "Stopped because the conversion took too long: {what}",
    "HWP 변환 엔진을 실행하지 못했습니다: {error}": "Couldn't start the HWP conversion engine: {error}",
    "HWP 변환 엔진에 필요한 구성요소(VC++ 런타임)가 없습니다. 설치 파일을 다시 실행해 주세요":
        "A component the HWP conversion engine needs (VC++ runtime) is missing. Please run the installer again",
    "암호가 걸린 문서라 변환할 수 없습니다. 한글에서 암호를 푼 뒤 다시 시도해 주세요: {what}":
        "This document is password-protected and can't be converted. "
        "Remove the password in Hangul and try again: {what}",
    "빈 파일입니다(0바이트): {what}": "This file is empty (0 bytes): {what}",
    "한글 문서가 아니거나 손상된 파일입니다: {what}": "This isn't a Hangul document, or the file is damaged: {what}",
    "문서를 변환하지 못했습니다: {what}": "Couldn't convert the document: {what}",
    "문서 쪽 수를 알 수 없습니다: {name}": "Couldn't read the page count: {name}",
    "취소했습니다: {name}": "Canceled: {name}",
    "{name} {page}쪽": "{name} page {page}",
    "이 변환은 한컴오피스 한글이 필요합니다: {name}": "This conversion needs Hancom Office Hangul: {name}",
    # selfinstall.py
    "설치 폴더가 아닌 곳은 지우지 않습니다: {path}": "Won't delete anything outside the install folder: {path}",
    "예전 프로그램 파일을 지우지 못했습니다. 컴퓨터를 다시 시작한 뒤 다시 실행해 주세요":
        "Couldn't remove the old program files. Please restart your computer and run this again",
    "파일을 복사하지 못했습니다: {name}": "Couldn't copy a file: {name}",
    "{name} 바로가기를 지우지 못했습니다: {error}": "Couldn't remove the {name} shortcuts: {error}",
    "예전 {name} 폴더를 지우지 못했습니다": "Couldn't remove the old {name} folder",
    "바로가기를 만들지 못했습니다: {error}": "Couldn't create shortcuts: {error}",
    "자동 실행 설정을 저장하지 못했습니다(설정 창에서 다시 켤 수 있습니다): {error}":
        "Couldn't save the start-automatically setting (you can turn it on again in Settings): {error}",

    # selfinstall.register_pdf_handler: Windows '연결 프로그램'·'기본 앱'에 보이는 이름
    "PDF 문서": "PDF document",
    "{app} PDF 보기·편집": "{app} view & edit PDF",
    "PDF 보기·편집, 문서·이미지 변환": "View & edit PDF, convert documents and images",
}
