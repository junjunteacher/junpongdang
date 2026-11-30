"""영상 편집 창의 재생 화면: 재생기의 프레임을 받아 이 위젯 안에 직접 그린다(비율 유지, 남는 곳은 검정).

Qt의 QVideoWidget은 Windows에서 별도 창으로 그려져, 창이 작거나 배치가 바뀌면 아래 막대·버튼을 덮어 버렸다.
직접 그리면 다른 위젯 위로 넘치지 않고, 화면 캡처(테스트)에도 찍힌다.
"""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtMultimedia import QVideoFrame, QVideoSink
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..i18n import tr

MIN_H = 160


class VideoView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self._on_frame)
        self._image = QImage()
        self.setMinimumHeight(MIN_H)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAccessibleName(tr("영상 재생 화면"))

    def sizeHint(self) -> QSize:
        return QSize(640, 360)

    def clear(self) -> None:
        self._image = QImage()
        self.update()

    def has_picture(self) -> bool:
        return not self._image.isNull()

    def _on_frame(self, frame: QVideoFrame) -> None:
        if frame.isValid():
            self._image = frame.toImage()
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("black"))
        if not self._image.isNull():
            size = self._image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect((self.width() - size.width()) // 2, (self.height() - size.height()) // 2,
                           size.width(), size.height())
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(target, self._image)
        p.end()
