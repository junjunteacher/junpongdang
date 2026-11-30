"""새 버전 확인(brand.update_sources가 있을 때만).

하는 일은 버전 번호를 한 번 묻는 것뿐이다. 받기·설치는 하지 않고, 알림을 누르면 브라우저로 brand.update_page(한국어 안내)를 연다
(자동 설치는 서명 없이 하면 가짜 업데이트를 실행할 위험이 생긴다).
학교망을 생각한 장치:
- 기기 ID·사용자 정보를 보내지 않는다(요청 머리글은 앱 이름·버전뿐).
- 망분리(업무망)처럼 인터넷이 없으면 짧은 타임아웃 뒤 조용히 실패한다. 오류 창을 띄우지 않는다.
- Windows 인증서 저장소를 쓴다(ssl.create_default_context): 학교 SSL 검사 장비의 루트 인증서를 믿게 된다.
- 프록시는 urllib이 Windows 인터넷 설정에서 읽는다.
"""
from __future__ import annotations

import http.client
import json
import logging
import re
import ssl
import urllib.request
from dataclasses import dataclass
from typing import Callable

log = logging.getLogger(__name__)

CHECK_INTERVAL_S = 24 * 60 * 60   # 하루 한 번
TIMEOUT_S = 5                     # 인터넷이 막힌 PC에서 오래 붙잡지 않게
MAX_RESPONSE_BYTES = 256 * 1024   # GitHub 릴리스 응답은 수십 KB. 이보다 크면 이상한 응답으로 본다
_VERSION = re.compile(r"^v?(\d+(?:\.\d+){0,3})$")


@dataclass(frozen=True)
class Release:
    version: str  # "0.4.0" (앞의 v는 뗀다). 응답에서는 버전만 쓴다: 여는 주소는 앱에 고정(brand.update_page)


def parse_version(text: object) -> tuple[int, ...] | None:
    """"v0.3.2"·"0.3.2" → (0, 3, 2). 베타 표시(-beta 등)가 붙었거나 모양이 다르면 None."""
    m = _VERSION.match(text.strip()) if isinstance(text, str) else None
    return tuple(int(p) for p in m.group(1).split(".")) if m else None


def is_newer(latest: str, current: str) -> bool:
    new, cur = parse_version(latest), parse_version(current)
    if new is None or cur is None:
        return False
    width = max(len(new), len(cur))  # 0.4 와 0.4.0 을 같게 본다
    return new + (0,) * (width - len(new)) > cur + (0,) * (width - len(cur))


def is_due(last_check: float, now: float, interval: float = CHECK_INTERVAL_S) -> bool:
    """마지막 확인에서 interval이 지났는지. 시계가 뒤로 갔으면(배터리 방전 등) 다시 확인한다."""
    return last_check <= 0 or now < last_check or now - last_check >= interval


def parse_release(data: object) -> Release | None:
    """소개 사이트 응답({"version"})과 GitHub 응답({"tag_name"})을 모두 읽는다."""
    if not isinstance(data, dict):
        return None
    raw = data.get("version") or data.get("tag_name")
    if parse_version(raw) is None:
        return None
    return Release(version=raw.strip().lstrip("v"))


def fetch_json(url: str, user_agent: str, timeout: float = TIMEOUT_S) -> object:
    if not url.startswith("https://"):
        raise ValueError(f"https가 아닌 주소는 묻지 않습니다: {url}")
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": user_agent})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as res:
        body = res.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("응답이 너무 큽니다")
    return json.loads(body.decode("utf-8"))


def check(sources: tuple[str, ...], user_agent: str,
          fetch: Callable[[str, str], object] = fetch_json) -> Release | None:
    """주소를 차례로 물어 처음 읽힌 릴리스를 돌려준다. 모두 실패하면 None(로그만 남김)."""
    for src in sources:
        try:
            release = parse_release(fetch(src, user_agent))
        # 연결 실패·타임아웃·인증서·HTTP 오류(URLError는 OSError)·응답 끊김(HTTPException)·잘못된 JSON
        except (OSError, http.client.HTTPException, ValueError) as e:
            log.info("새 버전 확인 실패(%s): %r", src, e)
            continue
        if release:
            return release
        log.info("새 버전 확인: %s 응답에 버전이 없습니다", src)
    return None
