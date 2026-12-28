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
            "Travar Posição (Click-Through)"
        )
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
        if self.quit_action is not None:
            self.quit_action.triggered.connect(self.quit_requested.emit)

        self.setContextMenu(self._menu)

        # Um clique simples no ícone também restaura o Setup
        self.activated.connect(self._on_activated)

    def _on_activated(self, reason):
        """Restaura o Setup quando o usuário clica uma vez (Trigger) no ícone."""
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.restore_requested.emit()
