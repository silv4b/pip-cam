from unittest.mock import MagicMock, patch

import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent, QKeySequence

from classes.core.hotkey_manager import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    HotkeyManager,
    format_hotkey_display,
    parse_hotkey_win32,
)
from classes.ui.hotkey_dialog import HotkeyDialog
from utils.functions import DEFAULT_HOTKEYS


@pytest.fixture(autouse=True)
def reset_hotkey_manager():
    if HotkeyManager._instance is not None:
        HotkeyManager._instance.cleanup()
    HotkeyManager._instance = None
    yield
    if HotkeyManager._instance is not None:
        HotkeyManager._instance.cleanup()
    HotkeyManager._instance = None


class TestParseHotkeyWin32:
    def test_parses_standard_alt_letter(self):
        assert parse_hotkey_win32("alt+s") == (MOD_ALT, ord("S"))

    def test_parses_multiple_modifiers(self):
        assert parse_hotkey_win32("ctrl+shift+alt+f") == (
            MOD_CONTROL | MOD_SHIFT | MOD_ALT,
            ord("F"),
        )

    def test_parses_plus_and_equals(self):
        assert parse_hotkey_win32("alt+=") == (MOD_ALT, 0xBB)
        assert parse_hotkey_win32("alt++") == (MOD_ALT, 0xBB)
        assert parse_hotkey_win32("alt+-") == (MOD_ALT, 0xBD)

    def test_parses_function_keys(self):
        assert parse_hotkey_win32("ctrl+f1") == (MOD_CONTROL, 0x70)
        assert parse_hotkey_win32("alt+f12") == (MOD_ALT, 0x7B)

    def test_invalid_or_empty_returns_none(self):
        assert parse_hotkey_win32("") is None
        assert parse_hotkey_win32("   ") is None
        assert parse_hotkey_win32("alt+") is None
        assert parse_hotkey_win32("alt+unknownkey") is None


class TestFormatHotkeyDisplay:
    def test_formats_readable_labels(self):
        assert format_hotkey_display("alt+s") == "Alt+S"
        assert format_hotkey_display("ctrl+alt+f") == "Ctrl+Alt+F"
        assert format_hotkey_display("alt+=") == "Alt++"
        assert format_hotkey_display("alt++") == "Alt++"
        assert format_hotkey_display("") == ""


class TestHotkeyManager:
    def test_win32_registration_and_cleanup(self, qtbot):
        """No Windows com QApplication, usa Win32 RegisterHotKey e libera tudo no cleanup()."""
        mock_user32 = MagicMock()
        mock_user32.RegisterHotKey.return_value = 1

        with (
            patch("classes.core.hotkey_manager.IS_WINDOWS", True),
            patch("ctypes.windll", create=True) as mock_windll,
        ):
            mock_windll.user32 = mock_user32
            mgr = HotkeyManager()
            mgr.setup_global_hotkeys(
                {"toggle_visibility": "ctrl+alt+s", "toggle_mic": ""}
            )

            assert mgr._backend == "win32"
            assert mock_user32.RegisterHotKey.called
            active = mgr.get_active_hotkeys()
            assert active["toggle_visibility"] == "ctrl+alt+s"
            assert active["toggle_mic"] == ""

            registered_count = len(mgr._win32_ids)
            assert registered_count > 0

            mgr.cleanup()
            assert mgr._backend == "none"
            assert mgr._win32_ids == []
            assert mock_user32.UnregisterHotKey.call_count == registered_count

    def test_keyboard_fallback_on_non_windows(self, qtbot):
        """Em Linux/macOS, usa fallback via biblioteca keyboard."""
        mock_kb = MagicMock()
        with (
            patch("classes.core.hotkey_manager.IS_WINDOWS", False),
            patch.dict("sys.modules", {"keyboard": mock_kb}),
        ):
            mgr = HotkeyManager()
            mgr.setup_global_hotkeys({"toggle_visibility": "alt+s"})
            assert mgr._backend == "keyboard"
            assert mock_kb.add_hotkey.called

            mgr.cleanup()
            mock_kb.unhook_all.assert_called()


class TestHotkeyDialog:
    def test_dialog_loads_and_resets_defaults(self, qtbot):
        custom = dict(DEFAULT_HOTKEYS)
        custom["toggle_visibility"] = "ctrl+alt+h"
        dialog = HotkeyDialog(custom)
        qtbot.add_widget(dialog)

        assert dialog.get_hotkeys()["toggle_visibility"] == "ctrl+alt+h"

        dialog.reset_defaults()
        assert (
            dialog.get_hotkeys()["toggle_visibility"]
            == DEFAULT_HOTKEYS["toggle_visibility"]
        )

    def test_dialog_rejects_duplicate_hotkeys(self, qtbot):
        dialog = HotkeyDialog(DEFAULT_HOTKEYS)
        qtbot.add_widget(dialog)

        # Atribui mesmo atalho a duas ações
        dialog.editors["toggle_visibility"].setKeySequence(QKeySequence("Ctrl+Alt+Z"))
        dialog.editors["toggle_avatar"].setKeySequence(QKeySequence("Ctrl+Alt+Z"))

        with patch("classes.ui.hotkey_dialog.ModernMessageDialog.warning") as mock_warn:
            dialog._validate_and_accept()
            mock_warn.assert_called_once()
            assert dialog.result() == 0

    def test_recorder_clear_and_capture_new_shortcut(self, qtbot):
        """Clicar em limpar e pressionar nova combinação atualiza visualmente e no valor salvo."""
        dialog = HotkeyDialog(DEFAULT_HOTKEYS)
        qtbot.add_widget(dialog)
        dialog.show()

        editor = dialog.editors["toggle_avatar"]
        dialog._clear_and_focus(editor)
        assert editor.hotkey() == ""
        assert editor.text() == ""

        ev = QKeyEvent(
            QEvent.Type.KeyPress,
            int(Qt.Key.Key_K),
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
        )
        editor.keyPressEvent(ev)
        assert editor.hotkey() == "ctrl+alt+k"
        assert editor.text() == "Ctrl+Alt+K"

        # Tecla de função isolada (F9) também deve ser aceita
        ev_f9 = QKeyEvent(
            QEvent.Type.KeyPress,
            int(Qt.Key.Key_F9),
            Qt.KeyboardModifier.NoModifier,
        )
        editor.keyPressEvent(ev_f9)
        assert editor.hotkey() == "f9"
        assert editor.text() == "F9"

    def test_recorder_ignores_win_vk_table_on_non_windows(self, qtbot):
        """Fora do Windows (macOS/Linux), usa Qt.Key em vez da tabela de VK do Windows."""
        dialog = HotkeyDialog(DEFAULT_HOTKEYS)
        qtbot.add_widget(dialog)
        editor = dialog.editors["toggle_avatar"]

        # No macOS, Space tem nativeVirtualKey 0x31 (que no Windows seria '1')
        ev_space = QKeyEvent(
            QEvent.Type.KeyPress,
            int(Qt.Key.Key_Space),
            Qt.KeyboardModifier.AltModifier,
            0,
            0x31,
            0,
        )
        with patch("classes.ui.hotkey_dialog.IS_WINDOWS", False):
            editor.keyPressEvent(ev_space)

        assert editor.hotkey() == "alt+space"

    def test_win32_falls_back_to_keyboard_when_all_registrations_fail(self, qtbot):
        """Se RegisterHotKey falhar para todos os atalhos, faz fallback automático para keyboard."""
        mock_user32 = MagicMock()
        mock_user32.RegisterHotKey.return_value = 0
        mock_kb = MagicMock()

        with (
            patch("classes.core.hotkey_manager.IS_WINDOWS", True),
            patch("ctypes.windll", create=True) as mock_windll,
            patch.dict("sys.modules", {"keyboard": mock_kb}),
        ):
            mock_windll.user32 = mock_user32
            mgr = HotkeyManager()
            mgr.setup_global_hotkeys({"toggle_visibility": "ctrl+alt+k"})
            assert mgr._backend == "keyboard"
            assert mock_kb.add_hotkey.called
