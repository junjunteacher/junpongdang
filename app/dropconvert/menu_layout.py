"""변환 메뉴 칸 배치: 원 위 10자리에 어떤 칸을 둘지(빈자리 = 뺀 칸).

자리는 아래 왼쪽부터 시계 방향(왼쪽 → 위 → 오른쪽 → 아래 오른쪽) 순서다. 설정(settings.json)에 10칸 목록으로 저장하고,
설정 창의 메뉴 편집기에서 끌어 옮기거나 뺀다. 칸은 자리만 바뀌고 하는 일은 그대로다(칸 키로 동작을 찾는다).
Qt를 불러오지 않는다(설정만 읽는 곳에서도 쓴다).
"""
from __future__ import annotations

SLOT_KEYS = ("compress", "pdf", "image", "hangul", "word", "excel", "ppt", "text", "zip", "edit")
DEFAULT_LAYOUT = SLOT_KEYS  # 기본 배치: 아래 왼쪽 Size, 왼쪽 PDF부터 시계 방향, 아래 오른쪽 Edit
SEATS = len(DEFAULT_LAYOUT)
EMPTY = ""


def normalize(layout: object) -> list[str]:
    """저장된 값을 10자리 목록으로 고친다. 모르는 칸·겹친 칸은 빈자리로, 모두 비면 기본 배치로.
    9칸짜리(원작 Plopp 설정)는 끝에 Zip 칸을 더해 10칸으로 늘린다."""
    if isinstance(layout, (list, tuple)) and len(layout) == SEATS - 1:
        layout = [*layout[:-1], "zip", layout[-1]]
    if not isinstance(layout, (list, tuple)) or len(layout) != SEATS:
        return list(DEFAULT_LAYOUT)
    seen: set[str] = set()
    result = []
    for key in layout:
        if isinstance(key, str) and key in SLOT_KEYS and key not in seen:
            seen.add(key)
            result.append(key)
        else:
            result.append(EMPTY)
    return result if seen else list(DEFAULT_LAYOUT)


def hidden(layout: list[str]) -> list[str]:
    """메뉴에서 뺀 칸(기본 순서대로)."""
    return [k for k in SLOT_KEYS if k not in layout]
