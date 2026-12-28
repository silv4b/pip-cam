from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from classes.ui.theme import apply_windows_dark_titlebar, get_app_stylesheet


class FilterDialog(QDialog):
    """
    Modal de diálogo moderno utilizado para listar dispositivos (câmeras ou microfones)
    e permitir que o usuário selecione quais deles deseja ocultar (ignorar).
    """

    def __init__(self, title, items_list, ignored_list, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setStyleSheet(get_app_stylesheet())
        self.setMinimumWidth(440)
        self.setMinimumHeight(400)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(18, 16, 18, 16)
        self._layout.setSpacing(12)

        header = QLabel(title)
        header.setObjectName("PageTitle")
        self._layout.addWidget(header)

        self.label = QLabel("Selecione os dispositivos que deseja ocultar das listas:")
        self.label.setObjectName("PageSubtitle")
        self._layout.addWidget(self.label)

        bulk_layout = QHBoxLayout()
        bulk_layout.setSpacing(8)
        self.btn_all = QPushButton("Marcar Todos")
        self.btn_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_none = QPushButton("Desmarcar Todos")
        self.btn_none.setCursor(Qt.CursorShape.PointingHandCursor)
        bulk_layout.addWidget(self.btn_all)
        bulk_layout.addWidget(self.btn_none)
        bulk_layout.addStretch()
        self._layout.addLayout(bulk_layout)

        self.btn_all.clicked.connect(lambda: self.set_all_checks(Qt.CheckState.Checked))
        self.btn_none.clicked.connect(
            lambda: self.set_all_checks(Qt.CheckState.Unchecked)
        )

        self.list_widget = QListWidget()
        for item_data in items_list or []:
            name = item_data[0] if isinstance(item_data, tuple) else item_data
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked
                if name in ignored_list
                else Qt.CheckState.Unchecked
            )
            self.list_widget.addItem(item)

        self._layout.addWidget(self.list_widget, 1)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self._layout.addWidget(self.buttons)

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_dark_titlebar(self)

    def set_all_checks(self, state):
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if item is not None:
                item.setCheckState(state)

    def get_selected_items(self):
        ignored = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                ignored.append(item.text())
        return ignored
