import ctypes
from collections.abc import Callable

from PyQt6.QtCore import QAbstractNativeEventFilter
from PyQt6.QtWidgets import QApplication, QWidget

from classes.shortcut_signals import ShortcutSignals
from utils.functions import DEFAULT_HOTKEYS, IS_WINDOWS
from utils.logger import get_logger

if IS_WINDOWS:
    import ctypes.wintypes

logger = get_logger("hotkey_manager")

# Constantes Win32 para RegisterHotKey
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_MODIFIER_MAP = {
    "alt": MOD_ALT,
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "meta": MOD_WIN,
    "super": MOD_WIN,
}

_SPECIAL_VK_MAP = {
    "=": 0xBB,  # VK_OEM_PLUS
    "plus": 0xBB,
    "+": 0xBB,
    "add": 0x6B,  # VK_ADD (numpad)
    "-": 0xBD,  # VK_OEM_MINUS
    "minus": 0xBD,
    "subtract": 0x6D,  # VK_SUBTRACT (numpad)
    "space": 0x20,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "insert": 0x2D,
    "ins": 0x2D,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pgup": 0x21,
    "pagedown": 0x22,
    "pgdown": 0x22,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
    ";": 0xBA,
    "'": 0xDE,
    "[": 0xDB,
    "]": 0xDD,
    "\\": 0xDC,
    "`": 0xC0,
}

for _i in range(1, 13):
    _SPECIAL_VK_MAP[f"f{_i}"] = 0x6F + _i


def parse_hotkey_win32(hotkey_str: str) -> tuple[int, int] | None:
    """
    Converte uma string de atalho (ex.: 'ctrl+alt+s', 'alt+=') para (modifiers, vk_code)
    compatível com a Win32 API RegisterHotKey.
    """
    if not hotkey_str or not isinstance(hotkey_str, str):
        return None

    normalized = hotkey_str.strip().lower().replace(" ", "")
    if not normalized:
        return None

    if normalized.endswith("++"):
        parts = [p for p in normalized[:-2].split("+") if p]
        parts.append("plus")
    else:
        parts = [p for p in normalized.split("+") if p]

    if not parts:
        return None

    modifiers = 0
    key_token = None
    for part in parts:
        if part in _MODIFIER_MAP:
            modifiers |= _MODIFIER_MAP[part]
        else:
            key_token = part

    if key_token is None:
        return None

    if len(key_token) == 1 and key_token.isascii() and key_token.isalnum():
        vk_code = ord(key_token.upper())
    elif key_token in _SPECIAL_VK_MAP:
        vk_code = _SPECIAL_VK_MAP[key_token]
    else:
        return None

    return modifiers, vk_code


def format_hotkey_display(hotkey_str: str) -> str:
    """Formata um atalho para exibição amigável em UI/tooltips (ex.: 'alt+s' -> 'Alt+S')."""
    if not hotkey_str:
        return ""
    if hotkey_str.lower().endswith("++"):
        prefix = hotkey_str[:-2]
        parts = [p.capitalize() for p in prefix.split("+") if p]
        parts.append("+")
        return "+".join(parts)
    parts = [p.strip() for p in hotkey_str.split("+") if p.strip()]
    formatted = []
    for p in parts:
        low = p.lower()
        if low in ("=", "plus"):
            formatted.append("+")
        elif low == "minus":
            formatted.append("-")
        elif low in ("ctrl", "control"):
            formatted.append("Ctrl")
        elif low == "alt":
            formatted.append("Alt")
        elif low == "shift":
            formatted.append("Shift")
        elif low in ("win", "meta", "super"):
            formatted.append("Win")
        else:
            formatted.append(p.upper() if len(p) <= 3 else p.capitalize())
    return "+".join(formatted)


class _Win32HotkeyFilter(QAbstractNativeEventFilter):
    """Filtro nativo de eventos Qt para capturar WM_HOTKEY no Windows."""

    def __init__(self, callbacks: dict[int, Callable[[], None]]):
        super().__init__()
        self._callbacks = callbacks

    def nativeEventFilter(self, eventType, message):
        if eventType in (b"windows_generic_MSG", "windows_generic_MSG"):
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY:
                    hk_id = int(msg.wParam)
                    cb = self._callbacks.get(hk_id)
                    if cb is not None:
                        cb()
                        return True, 0
            except Exception as e:  # noqa: BLE001
                logger.debug("Erro ao processar WM_HOTKEY: %s", e)
        return False, 0


class HotkeyManager:
    """
    Centraliza a gestão de atalhos globais utilizando o padrão Singleton.
    No Windows, utiliza Win32 RegisterHotKey associado a um HWND dedicado oculto
    (evitando descarte de WM_HOTKEY em loops modais). Em Linux/macOS ou fallback,
    utiliza a biblioteca `keyboard`.
    """

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self.signals = ShortcutSignals()
        self._active_hotkeys: dict[str, str] = dict(DEFAULT_HOTKEYS)
        self._win32_callbacks: dict[int, Callable[[], None]] = {}
        self._win32_ids: list[int] = []
        self._hotkey_hwnd_widget: QWidget | None = None
        self._hotkey_hwnd: int | None = None
        self._native_filter: _Win32HotkeyFilter | None = None
        self._backend: str = "none"
        self.last_failed_hotkeys: list[tuple[str, str]] = []
        self._initialized = True

    def get_active_hotkeys(self) -> dict[str, str]:
        """Retorna uma cópia do mapa atual de atalhos configurados."""
        return dict(self._active_hotkeys)

    def _build_action_callbacks(self) -> dict[str, Callable[[], None]]:
        return {
            "resize_up": lambda: self.signals.resize_signal.emit(20),
            "resize_down": lambda: self.signals.resize_signal.emit(-20),
            "toggle_visibility": lambda: self.signals.toggle_signal.emit(),
            "toggle_avatar": lambda: self.signals.toggle_avatar_signal.emit(),
            "toggle_mic": lambda: self.signals.toggle_mic_signal.emit(),
            "toggle_camera": lambda: self.signals.toggle_camera_signal.emit(),
            "toggle_format": lambda: self.signals.toggle_format_signal.emit(),
            "toggle_border_mode": lambda: self.signals.toggle_border_mode_signal.emit(),
            "toggle_border_visibility": (
                lambda: self.signals.toggle_border_visibility_signal.emit()
            ),
            "toggle_click_through": (
                lambda: self.signals.toggle_click_through_signal.emit()
            ),
            "next_widget_preset": (
                lambda: self.signals.next_widget_preset_signal.emit()
            ),
            "cycle_corner": lambda: self.signals.cycle_corner_signal.emit(),
            "toggle_freeze": lambda: self.signals.toggle_freeze_signal.emit(),
        }

    def setup_global_hotkeys(
        self, custom_hotkeys: dict[str, str] | None = None
    ) -> list[tuple[str, str]]:
        """
        Registra todos os atalhos globais configurados e retorna a lista de
        tuplas (acao, atalho) que falharam ao registrar (ex.: em uso por outro app).
        """
        self.cleanup()
        self.last_failed_hotkeys = []

        hotkeys = dict(DEFAULT_HOTKEYS)
        if custom_hotkeys is not None:
            for k, v in custom_hotkeys.items():
                if k in hotkeys:
                    hotkeys[k] = (v or "").strip()
        self._active_hotkeys = hotkeys

        action_callbacks = self._build_action_callbacks()

        # No Windows com QApplication ativa, usa RegisterHotKey nativo com HWND real
        app = QApplication.instance()
        if (
            IS_WINDOWS
            and app is not None
            and self._setup_win32_hotkeys(app, hotkeys, action_callbacks)
        ):
            self._backend = "win32"
            logger.info(
                "Atalhos globais inicializados via Win32 RegisterHotKey (%d ativos, %d falhas).",
                len(self._win32_ids),
                len(self.last_failed_hotkeys),
            )
            return list(self.last_failed_hotkeys)

        # Fallback (Linux/macOS ou se Win32 RegisterHotKey falhar completamente)
        self._setup_keyboard_hotkeys(hotkeys, action_callbacks)
        return list(self.last_failed_hotkeys)

    def _ensure_hotkey_hwnd(self) -> int | None:
        if self._hotkey_hwnd_widget is None:
            self._hotkey_hwnd_widget = QWidget()
            self._hotkey_hwnd_widget.setObjectName("PipCamHotkeyReceiver")
            # Garante alocação do HWND nativo sem exibir a janela
            self._hotkey_hwnd = int(self._hotkey_hwnd_widget.winId())
        return self._hotkey_hwnd

    def _setup_win32_hotkeys(
        self,
        app: QApplication,
        hotkeys: dict[str, str],
        action_callbacks: dict[str, Callable[[], None]],
    ) -> bool:
        try:
            user32 = ctypes.windll.user32
        except Exception as e:  # noqa: BLE001
            logger.warning("Win32 user32 indisponível, usando fallback keyboard: %s", e)
            return False

        hwnd = self._ensure_hotkey_hwnd()
        self._win32_callbacks.clear()
        self._win32_ids.clear()
        self.last_failed_hotkeys = []

        next_id = 100
        non_empty_count = 0

        for action, hk_str in hotkeys.items():
            if not hk_str:
                continue
            non_empty_count += 1
            parsed = parse_hotkey_win32(hk_str)
            if parsed is None:
                logger.warning("Atalho inválido ignorado: %s='%s'", action, hk_str)
                self.last_failed_hotkeys.append((action, hk_str))
                continue

            mods, vk = parsed
            reg_mods = (
                mods
                if action in ("resize_up", "resize_down")
                else (mods | MOD_NOREPEAT)
            )
            cb = action_callbacks[action]

            if user32.RegisterHotKey(hwnd, next_id, reg_mods, vk):
                self._win32_callbacks[next_id] = cb
                self._win32_ids.append(next_id)
                next_id += 1
            else:
                logger.warning(
                    "Não foi possível registrar atalho '%s' (%s) — pode estar em uso por outro app.",
                    hk_str,
                    action,
                )
                self.last_failed_hotkeys.append((action, hk_str))

            # Suporte automático ao teclado numérico (+ / -) para resize
            if (
                action == "resize_up"
                and vk == 0xBB
                and user32.RegisterHotKey(hwnd, next_id, mods, 0x6B)
            ) or (
                action == "resize_down"
                and vk == 0xBD
                and user32.RegisterHotKey(hwnd, next_id, mods, 0x6D)
            ):
                self._win32_callbacks[next_id] = cb
                self._win32_ids.append(next_id)
                next_id += 1

        # Se havia atalhos configurados mas NENHUM conseguiu registrar via Win32,
        # tenta fallback via keyboard
        if non_empty_count > 0 and not self._win32_ids:
            logger.warning(
                "Nenhum atalho registrado via Win32 RegisterHotKey; tentando fallback keyboard."
            )
            return False

        self._native_filter = _Win32HotkeyFilter(self._win32_callbacks)
        app.installNativeEventFilter(self._native_filter)
        return True

    def _setup_keyboard_hotkeys(
        self,
        hotkeys: dict[str, str],
        action_callbacks: dict[str, Callable[[], None]],
    ):
        try:
            import keyboard

            keyboard.unhook_all()
            self.last_failed_hotkeys = []
            for action, hk_str in hotkeys.items():
                if not hk_str:
                    continue
                cb = action_callbacks[action]
                try:
                    keyboard.add_hotkey(hk_str, cb)
                    if action == "resize_up" and hk_str.lower() == "alt+=":
                        keyboard.add_hotkey("alt+plus", cb)
                except Exception as inner_err:  # noqa: BLE001
                    logger.warning(
                        "Falha ao registrar atalho '%s' (%s) via keyboard: %s",
                        hk_str,
                        action,
                        inner_err,
                    )
                    self.last_failed_hotkeys.append((action, hk_str))
            self._backend = "keyboard"
            logger.info("Atalhos globais inicializados via biblioteca keyboard.")
        except Exception as e:  # noqa: BLE001
            self._backend = "none"
            logger.warning("Erro ao configurar atalhos globais: %s", e)

    def cleanup(self):
        """Remove todos os atalhos globais registrados e libera recursos do SO."""
        if self._backend == "win32":
            try:
                user32 = ctypes.windll.user32
                for hk_id in self._win32_ids:
                    user32.UnregisterHotKey(self._hotkey_hwnd, hk_id)
            except Exception as e:  # noqa: BLE001
                logger.debug("Erro ao liberar RegisterHotKey: %s", e)
            self._win32_ids.clear()
            self._win32_callbacks.clear()
            if self._native_filter is not None:
                app = QApplication.instance()
                if app is not None:
                    app.removeNativeEventFilter(self._native_filter)
                self._native_filter = None
        elif self._backend == "keyboard":
            try:
                import keyboard

                keyboard.unhook_all()
            except Exception as e:  # noqa: BLE001
                logger.debug("Erro ao chamar keyboard.unhook_all: %s", e)
        self._backend = "none"
