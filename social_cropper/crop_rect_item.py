from __future__ import annotations

from typing import Callable, Optional, Tuple

from PyQt6 import QtGui, QtWidgets, QtCore
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtWidgets import QGraphicsRectItem


class CropRectItem(QGraphicsRectItem):
    """Draggable + resizable crop rect locked to an aspect ratio and image bounds."""

    HANDLE_BASE_SIZE = 16.0  # desired on-screen size in px
    HANDLE_MIN_SCENE = 8.0
    HANDLE_MAX_SCENE = 64.0
    MIN_EDGE = 20.0
    SNAP_THRESHOLD = 8.0

    def __init__(
        self,
        rect: QRectF,
        aspect: Tuple[int, int],
        image_bounds: QRectF,
        *,
        min_size: Optional[Tuple[Optional[float], Optional[float]]] = None,
        parent=None,
    ):
        super().__init__(QRectF(0, 0, rect.width(), rect.height()), parent)
        self.image_bounds = image_bounds
        self.setFlags(
            QGraphicsRectItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsRectItem.GraphicsItemFlag.ItemIsMovable
        )
        self.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setBrush(QtGui.QBrush(QtGui.QColor(0, 0, 0, 0)))
        self.setPen(QtGui.QPen(QtGui.QColor(255, 128, 0), 2, Qt.PenStyle.SolidLine))
        self.aspect_w, self.aspect_h = aspect
        self._min_width_px: Optional[float] = None
        self._min_height_px: Optional[float] = None
        self._resizing = False
        self.setAcceptHoverEvents(True)
        self._geometry_callback: Optional[Callable[["CropRectItem"], None]] = None
        self._snap_rects: Tuple[QRectF, ...] = tuple()
        self._suppress_snap = False
        self.setPos(rect.topLeft())
        if min_size:
            self._set_min_size(min_size)
        self._clamp_to_image()

    def itemChange(self, change, value):
        if change == QGraphicsRectItem.GraphicsItemChange.ItemPositionChange and self.image_bounds:
            candidate = QPointF(value)
            candidate = self._clamp_position(candidate)
            if not self._suppress_snap:
                candidate = self._apply_snap(candidate)
            candidate = self._clamp_position(candidate)
            return candidate
        result = super().itemChange(change, value)
        if change == QGraphicsRectItem.GraphicsItemChange.ItemPositionHasChanged:
            self._notify_geometry_changed()
        return result

    def set_constraints(
        self,
        aspect: Tuple[int, int],
        *,
        min_size: Optional[Tuple[Optional[float], Optional[float]]] = None,
    ) -> None:
        self.aspect_w, self.aspect_h = aspect
        self._set_min_size(min_size)
        self._clamp_to_image()

    def _set_min_size(
        self, min_size: Optional[Tuple[Optional[float], Optional[float]]]
    ) -> None:
        if min_size is None:
            self._min_width_px = None
            self._min_height_px = None
            return
        width, height = min_size
        self._min_width_px = float(width) if width and width > 0 else None
        self._min_height_px = float(height) if height and height > 0 else None

    def _clamp_to_image(self) -> None:
        if not self.image_bounds:
            return
        self.setPos(self._clamp_position(self.pos()))
        self._resize_to_width(self.rect().width())
        self.setPos(self._clamp_position(self.pos()))
        self._notify_geometry_changed()

    def _resize_to_width(self, desired_width: float) -> None:
        width, height = self._clamp_dimensions(desired_width)
        self._set_rect_size(width, height)

    def _set_rect_size(self, width: float, height: float) -> None:
        width = max(0.0, width)
        height = max(0.0, height)
        current = self.rect()
        if abs(current.width() - width) < 1e-3 and abs(current.height() - height) < 1e-3:
            return
        self.prepareGeometryChange()
        super().setRect(QRectF(0, 0, width, height))
        self._notify_geometry_changed()

    def _clamp_dimensions(self, desired_width: float) -> Tuple[float, float]:
        aspect_w = float(self.aspect_w)
        aspect_h = float(self.aspect_h)
        min_width_req = self.MIN_EDGE
        if self._min_width_px:
            min_width_req = max(min_width_req, self._min_width_px)
        if self._min_height_px and self._min_height_px > 0 and aspect_h > 0 and aspect_w > 0:
            min_width_req = max(min_width_req, self._min_height_px * (aspect_w / aspect_h))

        if aspect_w <= 0 or aspect_h <= 0:
            width = max(min_width_req, desired_width)
            return width, max(min_width_req, self.rect().height())

        ratio = aspect_h / aspect_w
        width = max(min_width_req, desired_width)

        if self.image_bounds:
            avail_width = max(0.0, self.image_bounds.right() - self.pos().x())
            avail_height = max(0.0, self.image_bounds.bottom() - self.pos().y())
            if avail_width <= 0 or avail_height <= 0:
                return 0.0, 0.0
            max_width = min(avail_width, avail_height / ratio)
            max_width = max(0.0, max_width)
            if max_width > 0:
                width = min(width, max_width)
                if width < min_width_req:
                    width = max_width

        height = width * ratio
        return width, height

    def _clamp_position(self, candidate: QPointF) -> QPointF:
        if not self.image_bounds:
            return candidate
        rect = self.rect()
        min_x = self.image_bounds.left()
        min_y = self.image_bounds.top()
        max_x = self.image_bounds.right() - rect.width()
        max_y = self.image_bounds.bottom() - rect.height()
        if max_x < min_x:
            max_x = min_x
        if max_y < min_y:
            max_y = min_y
        new_x = min(max(candidate.x(), min_x), max_x)
        new_y = min(max(candidate.y(), min_y), max_y)
        return QPointF(new_x, new_y)

    def set_geometry_callback(self, callback: Optional[Callable[["CropRectItem"], None]]) -> None:
        self._geometry_callback = callback

    def set_snap_targets(self, rects: Tuple[QRectF, ...]) -> None:
        self._snap_rects = rects

    def load_scene_rect(self, rect: QRectF) -> None:
        self._suppress_snap = True
        try:
            self.setPos(rect.topLeft())
            self._set_rect_size(rect.width(), rect.height())
            self.setPos(self._clamp_position(rect.topLeft()))
        finally:
            self._suppress_snap = False

    def _notify_geometry_changed(self) -> None:
        if self._geometry_callback:
            self._geometry_callback(self)

    def _apply_snap(self, candidate: QPointF) -> QPointF:
        if not self._snap_rects:
            return candidate

        width = self.rect().width()
        height = self.rect().height()
        if width <= 0 or height <= 0:
            return candidate

        left = candidate.x()
        top = candidate.y()
        right = left + width
        bottom = top + height
        center_x = left + width / 2.0
        center_y = top + height / 2.0

        best_dx: Optional[float] = None
        best_dy: Optional[float] = None

        def consider_delta(current_best: Optional[float], delta: float) -> Optional[float]:
            if abs(delta) <= self.SNAP_THRESHOLD:
                if current_best is None or abs(delta) < abs(current_best):
                    return delta
            return current_best

        for rect in self._snap_rects:
            t_left = rect.left()
            t_right = rect.right()
            t_top = rect.top()
            t_bottom = rect.bottom()
            t_center_x = rect.center().x()
            t_center_y = rect.center().y()

            # Horizontal snapping candidates
            best_dx = consider_delta(best_dx, t_left - left)
            best_dx = consider_delta(best_dx, t_right - left)
            best_dx = consider_delta(best_dx, t_left - right)
            best_dx = consider_delta(best_dx, t_right - right)
            best_dx = consider_delta(best_dx, t_center_x - center_x)

            # Vertical snapping candidates
            best_dy = consider_delta(best_dy, t_top - top)
            best_dy = consider_delta(best_dy, t_bottom - top)
            best_dy = consider_delta(best_dy, t_top - bottom)
            best_dy = consider_delta(best_dy, t_bottom - bottom)
            best_dy = consider_delta(best_dy, t_center_y - center_y)

        snapped = QPointF(candidate)
        if best_dx is not None:
            snapped.setX(snapped.x() + best_dx)
        if best_dy is not None:
            snapped.setY(snapped.y() + best_dy)
        return snapped

    def _current_handle_size(self) -> float:
        scale = 1.0
        scene = self.scene()
        if scene is not None:
            views = scene.views()
            if views:
                transform = views[0].transform()
                sx = abs(transform.m11())
                sy = abs(transform.m22())
                approx = (sx + sy) / 2.0
                if approx > 0:
                    scale = approx
        size = self.HANDLE_BASE_SIZE / scale
        size = max(self.HANDLE_MIN_SCENE, min(self.HANDLE_MAX_SCENE, size))
        return size

    def _handle_rect(self) -> QRectF:
        r = self.rect()
        size = self._current_handle_size()
        return QRectF(
            r.right() - size,
            r.bottom() - size,
            size,
            size,
        )

    def paint(self, painter: QtGui.QPainter, option, widget=None):
        super().paint(painter, option, widget)
        r = self.rect()
        painter.setPen(QtGui.QPen(QtGui.QColor(255, 230, 0, 220), 2, Qt.PenStyle.DotLine))
        for i in range(1, 3):
            x = r.left() + r.width() * i / 3
            y = r.top() + r.height() * i / 3
            painter.drawLine(QtCore.QPointF(x, r.top()), QtCore.QPointF(x, r.bottom()))
            painter.drawLine(QtCore.QPointF(r.left(), y), QtCore.QPointF(r.right(), y))
        painter.setBrush(QtGui.QBrush(QtGui.QColor(255, 128, 0)))
        painter.setPen(QtGui.QPen(QtGui.QColor(20, 20, 20), 1))
        painter.drawRect(self._handle_rect())

    def hoverMoveEvent(self, event: QtWidgets.QGraphicsSceneHoverEvent) -> None:
        if self._handle_rect().contains(event.pos()):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().hoverMoveEvent(event)

    def hoverLeaveEvent(self, event: QtWidgets.QGraphicsSceneHoverEvent) -> None:
        self.setCursor(Qt.CursorShape.ArrowCursor)
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event: QtWidgets.QGraphicsSceneMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._handle_rect().contains(event.pos()):
            self._resizing = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QtWidgets.QGraphicsSceneMouseEvent) -> None:
        if self._resizing:
            scene_pt = event.scenePos()
            desired_width = scene_pt.x() - self.pos().x()
            desired_width = max(self.MIN_EDGE, desired_width)
            self._resize_to_width(desired_width)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QtWidgets.QGraphicsSceneMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._resizing:
            self._resizing = False
            self._clamp_to_image()
            event.accept()
            return
        super().mouseReleaseEvent(event)
