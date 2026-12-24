from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QGraphicsRectItem


class QueueOverlayItem(QGraphicsRectItem):
    """Clickable overlay representing a queued crop rectangle."""

    def __init__(
        self,
        rect,
        index: int,
        on_activate: Optional[Callable[[int], None]] = None,
    ) -> None:
        super().__init__(rect)
        self.index = index
        self._on_activate = on_activate
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIsMovable, False)

    def mousePressEvent(self, event):  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._on_activate:
            self._on_activate(self.index)
            event.accept()
            return
        super().mousePressEvent(event)

