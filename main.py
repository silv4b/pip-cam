import sys

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication, QSplashScreen

from classes.ui.theme import get_app_stylesheet
from utils.functions import LOG_DIR, init_app_environment, resource_path
from utils.logger import setup_logging


def load_heavy_modules():
    """
    Carrega módulos pesados após exibir a splash screen para melhorar o tempo
    percebido de inicialização.
    """
    from classes.core.audio_analyzer import SharedAudioManager
    from classes.core.config_manager import ConfigManager
    from classes.core.hotkey_manager import HotkeyManager
    from classes.views.launcher import Launcher

    return Launcher, ConfigManager, HotkeyManager, SharedAudioManager


class AppStarter:
    """
    Inicializa a aplicação, exibe a splash screen sem atrasos artificiais
    e garante limpeza ordenada de recursos no encerramento (aboutToQuit).
    """

    def __init__(self, app):
        self.app = app
        self.launcher = None
        self.config_manager = None
        self.splash = None

    def show_splash(self):
        pixmap = QPixmap(resource_path("assets/pipcam_icon.png"))
        if pixmap.isNull():
            pixmap = QPixmap(128, 128)
            pixmap.fill(Qt.GlobalColor.darkBlue)
        else:
            pixmap = pixmap.scaled(
                128,
                128,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )

        self.splash = QSplashScreen(pixmap, Qt.WindowType.WindowStaysOnTopHint)
        self.splash.setWindowOpacity(0.0)
        self.splash.show()

        self.fade_in = QPropertyAnimation(self.splash, b"windowOpacity")
        self.fade_in.setDuration(140)
        self.fade_in.setStartValue(0.0)
        self.fade_in.setEndValue(1.0)
        self.fade_in.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.fade_in.start()

        QTimer.singleShot(0, self.load_modules)

    def load_modules(self):
        launcher_cls, config_cls, hotkey_cls, audio_mgr_cls = load_heavy_modules()

        self.config_manager = config_cls()
        hotkey_mgr = hotkey_cls()

        def _on_quit():
            hotkey_mgr.cleanup()
            audio_mgr_cls.stop_all()
            self.config_manager.save_now()

        self.app.aboutToQuit.connect(_on_quit)

        self.launcher = launcher_cls()
        self.launcher.show()

        if self.config_manager.get("auto_start_camera", False):
            QTimer.singleShot(100, self.launcher.start_pip)

        self.fade_out = QPropertyAnimation(self.splash, b"windowOpacity")
        self.fade_out.setDuration(160)
        self.fade_out.setStartValue(self.splash.windowOpacity())
        self.fade_out.setEndValue(0.0)
        self.fade_out.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.fade_out.finished.connect(
            lambda: self.splash.close() if self.splash else None
        )
        self.fade_out.start()


if __name__ == "__main__":
    init_app_environment()
    setup_logging(LOG_DIR)

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(get_app_stylesheet())

    starter = AppStarter(app)
    starter.show_splash()

    sys.exit(app.exec())
