from __future__ import annotations

from typing import Callable, Iterable, List

from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from .models import QueuedExport


FormatEntryFunc = Callable[[int, QueuedExport], str]
QueueProvider = Callable[[], Iterable[QueuedExport]]
EditCallback = Callable[[int], None]
RemoveCallback = Callable[[List[int]], bool]
ClearCallback = Callable[[], bool]


class ExportQueueDialog(QDialog):
    def __init__(
        self,
        parent,
        queue_provider: QueueProvider,
        format_entry: FormatEntryFunc,
        on_edit: EditCallback,
        on_remove: RemoveCallback,
        on_clear: ClearCallback,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Queued Exports")
        self.setModal(True)

        self._queue_provider = queue_provider
        self._format_entry = format_entry
        self._on_edit = on_edit
        self._on_remove = on_remove
        self._on_clear = on_clear

        self._list_widget = QListWidget(self)
        self._list_widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

        self._edit_button = QPushButton("Edit Selected", self)
        self._remove_button = QPushButton("Remove Selected", self)
        self._clear_button = QPushButton("Clear Queue", self)

        button_row = QHBoxLayout()
        button_row.addWidget(self._edit_button)
        button_row.addWidget(self._remove_button)
        button_row.addWidget(self._clear_button)
        button_row.addStretch()

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        button_box.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self._list_widget)
        layout.addLayout(button_row)
        layout.addWidget(button_box)

        self._list_widget.itemSelectionChanged.connect(self._update_action_state)
        self._list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._edit_button.clicked.connect(self._edit_selected)
        self._remove_button.clicked.connect(self._remove_selected)
        self._clear_button.clicked.connect(self._clear_queue)

        self._refresh_list()

    def _queue_items(self) -> List[QueuedExport]:
        return list(self._queue_provider())

    def _refresh_list(self) -> None:
        self._list_widget.clear()
        for idx, entry in enumerate(self._queue_items()):
            self._list_widget.addItem(self._format_entry(idx, entry))
        has_items = self._list_widget.count() > 0
        self._clear_button.setEnabled(has_items)
        self._update_action_state()
        self.setWindowTitle(f"Queued Exports ({self._list_widget.count()})")

    def _selected_rows(self) -> List[int]:
        return sorted(
            {self._list_widget.row(item) for item in self._list_widget.selectedItems()},
            reverse=True,
        )

    def _update_action_state(self) -> None:
        has_selection = bool(self._list_widget.selectedItems())
        self._edit_button.setEnabled(has_selection)
        self._remove_button.setEnabled(has_selection)

    def _edit_selected(self) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        self._on_edit(rows[-1])
        self.accept()

    def _remove_selected(self) -> None:
        rows = self._selected_rows()
        if not rows:
            return
        if self._on_remove(list(rows)):
            self._refresh_list()

    def _clear_queue(self) -> None:
        if not self._queue_items():
            return
        parent = self.parent() or self
        confirm = QMessageBox.question(
            parent,
            "Clear Queue",
            "Remove all queued exports?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        if self._on_clear():
            self._refresh_list()

    def _on_item_double_clicked(self, item) -> None:
        if item is None:
            return
        row = self._list_widget.row(item)
        self._on_edit(row)
        self.accept()
