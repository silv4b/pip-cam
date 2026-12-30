from PyQt6.QtCore import QObject, pyqtSignal


class ShortcutSignals(QObject):
    """
    Define os sinais Qt que serão emitidos pelo HotkeyManager
    e consumidos pelas Views (como o PipCameraWidget).
    """

    resize_signal = pyqtSignal(int)
    toggle_signal = pyqtSignal()
    toggle_avatar_signal = pyqtSignal()
    toggle_mic_signal = pyqtSignal()
    toggle_camera_signal = pyqtSignal()
    toggle_format_signal = pyqtSignal()
    toggle_border_mode_signal = pyqtSignal()
    toggle_border_visibility_signal = pyqtSignal()
    toggle_click_through_signal = pyqtSignal()
    next_widget_preset_signal = pyqtSignal()
    cycle_corner_signal = pyqtSignal()
    toggle_freeze_signal = pyqtSignal()
