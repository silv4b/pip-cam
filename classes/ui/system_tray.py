from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon


class SystemTrayIcon(QSystemTrayIcon):
    """
    Ícone da bandeja do sistema que mantém o aplicativo acessível mesmo quando
    o Launcher está oculto. Oferece ações rápidas para controlar os widgets
    ativos, restaurar o Setup ou encerrar a aplicação.
    """

    restore_requested = pyqtSignal()
    quit_requested = pyqtSignal()
    toggle_visibility_requested = pyqtSignal()
    toggle_avatar_requested = pyqtSignal()
    toggle_mic_requested = pyqtSignal()
    toggle_click_through_requested = pyqtSignal()
    close_widgets_requested = pyqtSignal()
    widget_preset_requested = pyqtSignal(str)

    def __init__(self, icon_path, parent=None):
        """
        Inicializa o ícone da bandeja com o menu de contexto.

        Args:
            icon_path (str): Caminho para o arquivo de ícone a ser exibido.
            parent (QObject, optional): Objeto pai do ícone.
        """
        super().__init__(QIcon(icon_path), parent)
        self.setToolTip("PiP Cam")

        # ==========================================
        # Sessão de Menu de Contexto
        # ==========================================
        self._menu = QMenu()
        self.restore_action = self._menu.addAction("Abrir Setup")
        self._menu.addSeparator()

        self.toggle_visibility_action = self._menu.addAction("Mostrar / Ocultar Câmera")
        self.toggle_avatar_action = self._menu.addAction("Alternar Modo Avatar")
        self.toggle_mic_action = self._menu.addAction("Mutar / Desmutar Microfone")
        self.toggle_click_through_action = self._menu.addAction(
            "Travar Posição (Alt+L)"
        )
        self.widgets_menu = QMenu("Widgets Salvos", self._menu)
        self._menu.addMenu(self.widgets_menu)
        self.update_widget_presets([])
        self.close_widgets_action = self._menu.addAction("Fechar Câmera(s)")
        self._menu.addSeparator()
        self.quit_action = self._menu.addAction("Sair")

        if self.restore_action is not None:
            self.restore_action.triggered.connect(self.restore_requested.emit)
        if self.toggle_visibility_action is not None:
            self.toggle_visibility_action.triggered.connect(
                self.toggle_visibility_requested.emit
            )
        if self.toggle_avatar_action is not None:
            self.toggle_avatar_action.triggered.connect(
                self.toggle_avatar_requested.emit
            )
        if self.toggle_mic_action is not None:
            self.toggle_mic_action.triggered.connect(self.toggle_mic_requested.emit)
        if self.toggle_click_through_action is not None:
            self.toggle_click_through_action.triggered.connect(
                self.toggle_click_through_requested.emit
            )
        if self.close_widgets_action is not None:
            self.close_widgets_action.triggered.connect(
                self.close_widgets_requested.emit
            )
        if self.quit_action is not None:
            self.quit_action.triggered.connect(self.quit_requested.emit)

        self.setContextMenu(self._menu)

        # Um clique simples no ícone também restaura o Setup
        self.activated.connect(self._on_activated)

    def update_widget_presets(
        self, widgets: list[dict], selected_id: str = ""
    ) -> None:
        """Popula o submenu 'Widgets Salvos' da bandeja com os presets da Biblioteca."""
        self.widgets_menu.clear()
        if not widgets:
            empty_act = self.widgets_menu.addAction("Nenhum widget salvo")
            if empty_act is not None:
                empty_act.setEnabled(False)
            return
        for w in widgets:
            wid = str(w.get("id", "") or "")
            name = str(w.get("name", "Widget") or "Widget")
            act = self.widgets_menu.addAction(name)
            if act is not None:
                act.setCheckable(True)
                act.setChecked(bool(selected_id and wid == selected_id))
                act.triggered.connect(
                    lambda _checked=False, target_id=wid: (
                        self.widget_preset_requested.emit(target_id)
                    )
                )

    def set_click_through_state(self, locked: bool, hotkey_display: str = ""):
        """Atualiza o rótulo da ação na bandeja conforme o estado de travamento."""
        if self.toggle_click_through_action is None:
            return
        suffix = f" ({hotkey_display})" if hotkey_display else " (Click-Through)"
        prefix = "Destravar Posição" if locked else "Travar Posição"
        self.toggle_click_through_action.setText(f"{prefix}{suffix}")

    def notify_click_through(self, enabled: bool, hotkey_display: str = ""):
        """Exibe aviso nativo explicando como sair do modo Click-Through."""
        if not enabled:
            return
        if hotkey_display:
            body = (
                f"Cliques agora atravessam a câmera.\n"
                f"Pressione {hotkey_display} ou use o ícone na bandeja para destravar."
            )
        else:
            body = (
                "Cliques agora atravessam a câmera.\n"
                "Use o ícone na bandeja do sistema ou o Setup para destravar."
            )
        self.showMessage(
            "PiP Cam — Modo Click-Through ativado",
            body,
            QSystemTrayIcon.MessageIcon.Information,
            4500,
        )

    def _on_activated(self, reason):
        """Restaura o Setup quando o usuário clica uma vez (Trigger) no ícone."""
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.restore_requested.emit()
