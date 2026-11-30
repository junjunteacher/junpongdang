"""영상 자르기·붙이기 사용법 창: 편집 창의 [? 도움말] 버튼이나 F1로 연다.

단계마다 번호 + 굵은 제목 + 설명, 아래에 단축키. 버튼 이름은 편집 창에 보이는 글자와 똑같이 쓴다(tr로 같은 번역).
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from .. import APP_NAME
from ..i18n import tr
from .theme import (ACCENT, ACCENT_HOVER, BACKGROUND, FILL, HAIRLINE, INK, ON_ACCENT, RADIUS_BUTTON, RADIUS_CARD,
                    SECONDARY, SURFACE, ui_font)

DIALOG_W = 600
_SCREEN_MARGIN = 140   # 화면보다 길면 이만큼 남기고 스크롤


def _steps() -> list[tuple[str, str]]:
    b = lambda text: f"<b>[{tr(text)}]</b>"  # noqa: E731  편집 창 버튼 이름 그대로
    return [
        (tr("영상 넣기"),
         tr("변환 메뉴의 Edit 칸에 영상을 놓거나, 이 창에 끌어 넣거나, {add}를 누릅니다. "
            "여러 개를 넣으면 목록 순서대로 이어 붙습니다.").format(add=b("영상 추가"))),
        (tr("보면서 자르기"),
         tr("{play}을 누르고, 자르고 싶은 곳에서 {cut}를 누릅니다. 그 자리에서 영상이 두 조각으로 나뉘어 "
            "오른쪽 조각 목록에 생깁니다. 아래 막대를 누르거나 끌면 원하는 위치로 갑니다.")
         .format(play=b("재생"), cut=b("여기서 자르기"))),
        (tr("필요 없는 부분 빼기"),
         tr("버릴 조각을 목록에서 고르고 {remove}를 누릅니다. 앞이나 뒤만 조금 버리려면 그 위치에서 "
            "{start} 또는 {end}를 누르거나, '남길 구간' 막대의 양 끝 손잡이를 끕니다.")
         .format(remove=b("이 조각 빼기"), start=b("시작을 여기로"), end=b("끝을 여기로"))),
        (tr("순서 정하기"),
         tr("조각 목록에서 끌어 순서를 바꾸거나 {up}·{down}를 누릅니다. 위에서부터 차례로 붙습니다.")
         .format(up=b("앞으로"), down=b("뒤로"))),
        (tr("확인하고 저장"),
         tr("{preview}로 고른 조각만 재생해 보고, {save}을 누릅니다. 원본은 그대로 두고 "
            "첫 영상 옆에 새 파일(이름 뒤에 '{suffix}')을 만듭니다.")
         .format(preview=b("조각 미리 보기"), save=b("MP4로 저장"), suffix=tr("_편집"))),
    ]


def _shortcuts() -> list[tuple[str, str]]:
    return [
        (tr("스페이스"), tr("재생·일시정지")),
        ("S", tr("여기서 자르기")),
        ("Delete", tr("이 조각 빼기")),
        ("Ctrl+Z", tr("되돌리기")),
        ("F1", tr("사용법 보기")),
    ]


class VideoHelpDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — {tr('영상 자르기·붙이기 사용법')}")
        self.setFixedWidth(DIALOG_W)
        self.setStyleSheet(f"""
            QDialog {{ background: {BACKGROUND}; }}
            QLabel {{ color: {INK}; background: transparent; }}
            QLabel#note {{ color: {SECONDARY}; }}
            QLabel#num {{ background: {ACCENT}; color: {ON_ACCENT}; border-radius: 15px; }}
            QLabel#key {{ background: {FILL}; color: {INK}; border: 1px solid {HAIRLINE}; border-bottom-width: 3px;
                          border-radius: 8px; padding: 2px 10px; }}
            QFrame#card {{ background: {SURFACE}; border: 1px solid {HAIRLINE}; border-radius: {RADIUS_CARD}px; }}
            QPushButton {{ border: none; border-radius: {RADIUS_BUTTON}px; padding: 0 26px; min-height: 44px;
                          background: {ACCENT}; color: {ON_ACCENT}; }}
            QPushButton:hover {{ background: {ACCENT_HOVER}; }}
            QPushButton:focus {{ border: 2px solid {INK}; }}
        """)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 20)
        outer.setSpacing(10)
        title = QLabel(tr("영상 자르기·붙이기 사용법"))
        title.setFont(ui_font(24, QFont.Weight.Bold))
        outer.addWidget(title)
        outer.addWidget(self._label(tr("자르기·빼기·순서 바꾸기는 원본을 건드리지 않습니다. "
                                       "잘못했으면 [되돌리기](Ctrl+Z)로 취소할 수 있습니다."), note=True))

        body = QWidget(objectName="helpBody")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(10)
        steps = QFrame(objectName="card")
        steps_lay = QVBoxLayout(steps)
        steps_lay.setContentsMargins(18, 16, 18, 16)
        steps_lay.setSpacing(14)
        for n, (head, text) in enumerate(_steps(), 1):
            steps_lay.addLayout(self._step(n, head, text))
        lay.addWidget(steps)
        lay.addWidget(self._section(tr("단축키")))
        keys = QFrame(objectName="card")
        grid = QGridLayout(keys)
        grid.setContentsMargins(18, 14, 18, 14)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        for row, (key, what) in enumerate(_shortcuts()):
            cap = QLabel(key, objectName="key")
            cap.setFont(ui_font(14, QFont.Weight.Bold))
            grid.addWidget(cap, row, 0, Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(self._label(what), row, 1)
        grid.setColumnStretch(1, 1)
        lay.addWidget(keys)

        scroll = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setObjectName("helpViewport")
        scroll.setStyleSheet("QScrollArea, #helpViewport, #helpBody { background: transparent; }")
        scroll.setWidget(body)
        screen = self.screen().availableGeometry().height() if self.screen() else 900
        scroll.setMinimumHeight(min(body.sizeHint().height() + 8, screen - 2 * _SCREEN_MARGIN))
        outer.addWidget(scroll, 1)

        row = QHBoxLayout()
        row.addStretch()
        ok = QPushButton(tr("알겠어요"))
        ok.setFont(ui_font(16, QFont.Weight.Bold))
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        outer.addLayout(row)

    def _step(self, n: int, head: str, text: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(14)
        num = QLabel(str(n), objectName="num")
        num.setFixedSize(30, 30)
        num.setAlignment(Qt.AlignmentFlag.AlignCenter)
        num.setFont(ui_font(15, QFont.Weight.Bold))
        row.addWidget(num, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        h = QLabel(head)
        h.setFont(ui_font(17, QFont.Weight.Bold))
        col.addWidget(h)
        col.addWidget(self._label(text, rich=True))
        row.addLayout(col, 1)
        return row

    @staticmethod
    def _section(text: str) -> QLabel:
        lbl = QLabel(text, objectName="note")
        lbl.setFont(ui_font(15, QFont.Weight.Bold))
        lbl.setContentsMargins(6, 6, 0, 0)
        return lbl

    @staticmethod
    def _label(text: str, note: bool = False, rich: bool = False) -> QLabel:
        lbl = QLabel(text, objectName="note" if note else "")
        lbl.setFont(ui_font(15))
        lbl.setWordWrap(True)
        lbl.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        return lbl
