"""'탐색기에서 파일을 끄는 중 + 트리거 키' 판정 로직 (OS 훅과 분리된 순수 로직)."""
from __future__ import annotations

from dataclasses import dataclass

from .i18n import tr

# 탐색기 창, 바탕화면
EXPLORER_CLASSES = frozenset({"CabinetWClass", "ExploreWClass", "Progman", "WorkerW"})

TRIGGERS = {
    "q": tr("드래그 중 Q 키"),
    "ctrl+shift": tr("Ctrl+Shift + 드래그"),
    "alt": tr("왼쪽 Alt + 드래그"),
}
_MOD_COMBOS = {"ctrl+shift": frozenset({"ctrl", "shift"}), "alt": frozenset({"alt"})}


@dataclass(frozen=True)
class KeyDecision:
    show: bool = False      # 변환 메뉴를 띄워야 함
    suppress: bool = False  # 이 키 입력을 다른 프로그램에 전달하지 않음


class DragDetector:
    def __init__(self, trigger: str = "q", threshold: int = 8) -> None:
        self.set_trigger(trigger)
        self.threshold = threshold
        self._q_down = False
        self._reset()

    def set_trigger(self, trigger: str) -> None:
        if trigger not in TRIGGERS:
            raise ValueError(f"알 수 없는 트리거: {trigger}")
        self.trigger = trigger

    def _reset(self) -> None:
        self._button_down = False
        self._eligible = False
        self._dragging = False
        self._origin = (0, 0)
        self.active = False

    @property
    def wants_modifiers(self) -> bool:
        """마우스 이동 때 수정키 상태를 조회할 필요가 있는지(불필요한 시스템 호출을 줄이기 위함)."""
        return self._dragging and self._eligible and not self.active and self.trigger in _MOD_COMBOS

    def press(self, x: int, y: int, window_class: str) -> None:
        self._reset()
        self._button_down = True
        self._eligible = window_class in EXPLORER_CLASSES
        self._origin = (x, y)

    def move(self, x: int, y: int, mods: frozenset[str] = frozenset()) -> bool:
        if not self._button_down:
            return False
        if not self._dragging:
            dx, dy = x - self._origin[0], y - self._origin[1]
            if dx * dx + dy * dy < self.threshold * self.threshold:
                return False
            self._dragging = True
        if not self._eligible or self.active:
            return False
        if self.trigger == "q":
            ok = self._q_down
        else:
            ok = mods == _MOD_COMBOS[self.trigger]
        if ok:
            self.active = True
        return ok

    def key_q(self, down: bool) -> KeyDecision:
        self._q_down = down
        if self.trigger != "q" or not (self._button_down and self._eligible):
            return KeyDecision()
        # 탐색기에서 마우스를 누르고 있는 동안의 Q는 가로챈다(파일 이름 검색/입력 방지)
        if down and self._dragging and not self.active:
            self.active = True
            return KeyDecision(show=True, suppress=True)
        return KeyDecision(suppress=True)

    def release(self) -> bool:
        """마우스를 놓음. 패널이 떠 있었다면 True."""
        was_active = self.active
        self._reset()
        return was_active
