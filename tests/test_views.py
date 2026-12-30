from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from PyQt6.QtCore import QPointF, QRect, Qt
from PyQt6.QtGui import QColor, QPixmap, QWheelEvent
from PyQt6.QtWidgets import QScrollArea

import utils.functions as uf
from classes.core.audio_analyzer import SharedAudioManager
from classes.core.config_manager import ConfigManager
from classes.core.device_manager import DeviceManager
from classes.core.video_processor import (
    SUPPORTED_MODES,
    VideoProcessor,
    compute_dimensions,
    compute_preview_dimensions,
)
from classes.shortcut_signals import ShortcutSignals
from classes.ui.floating_toolbar import FloatingToolbar
from classes.ui.icons import get_icon, get_svg_pixmap
from classes.ui.modern_widgets import (
    ColorSwatchBar,
    HoverAnimatedButton,
    ModernComboBox,
    SettingsCard,
    SmoothMenu,
    SmoothVUMeter,
    ToggleSwitch,
)
from classes.ui.system_tray import SystemTrayIcon
from classes.ui.theme import get_app_stylesheet
from classes.views.launcher import Launcher
from classes.views.pip_widget import PipCameraWidget


@pytest.fixture(autouse=True)
def reset_singletons():
    ConfigManager._instance = None
    SharedAudioManager.stop_all()
    yield
    SharedAudioManager.stop_all()
    ConfigManager._instance = None


class TestCoreImprovements:
    def test_disambiguates_duplicate_camera_names(self):
        """Duas câmeras com o mesmo nome recebem sufixos distintos preservando índices reais."""
        mock_graph = MagicMock()
        mock_graph.get_input_devices.return_value = [
            "Logitech C920",
            "OBS Virtual",
            "Logitech C920",
        ]
        with (
            patch("classes.core.device_manager.IS_WINDOWS", True),
            patch("pygrabber.dshow_graph.FilterGraph", return_value=mock_graph),
        ):
            cams = DeviceManager.get_cameras_with_indices()
            assert cams == [
                (0, "Logitech C920"),
                (1, "OBS Virtual"),
                (2, "Logitech C920 (#2)"),
            ]

    def test_video_processor_mirror_false_preserves_orientation(self):
        """Quando mirror=False, pixels brancos à esquerda permanecem à esquerda."""
        frame = np.zeros((100, 100, 3), dtype=np.uint8)
        frame[:, :10] = 255
        img = VideoProcessor.process_frame(frame, 100, 50, 50, 100, 100, mirror=False)
        assert img is not None
        assert img.pixelColor(0, 0).red() == 255
        assert img.pixelColor(99, 0).red() == 0

    def test_compute_dimensions_all_supported_modes(self):
        for mode in SUPPORTED_MODES:
            w, h = compute_dimensions(320, mode)
            assert w > 0 and h > 0
            pw, ph = compute_preview_dimensions(320, 260, mode)
            assert 1 <= pw <= 320 and 1 <= ph <= 260

        assert compute_dimensions(320, "16:9 (Widescreen)") == (320, 180)
        assert compute_dimensions(320, "9:16 (Vertical)") == (180, 320)

    def test_shared_audio_manager_refcounting(self, qtbot):
        """Múltiplos widgets usando o mesmo microfone compartilham um único AudioAnalyzer."""
        mock_stream = MagicMock()
        with patch(
            "classes.core.audio_analyzer.sd.InputStream", return_value=mock_stream
        ) as mock_cls:
            a1 = SharedAudioManager.acquire(0, sensitivity=2.0)
            a2 = SharedAudioManager.acquire(0, sensitivity=3.0)
            assert a1 is not None
            assert a1 is a2
            assert mock_cls.call_count == 1
            assert a1.sensitivity == 3.0

            SharedAudioManager.release(0)
            # Ainda há 1 consumidor ativo
            mock_stream.stop.assert_not_called()

            SharedAudioManager.release(0)
            mock_stream.stop.assert_called_once()

    def test_config_manager_update_many_single_debounce(self, qtbot):
        cm = ConfigManager()
        cm._save_timer.start = MagicMock()
        cm.update_many(
            global_updates={"border_color": "#112233", "show_border": False},
            mode_key="Cam_Círculo",
            mode_updates={"size": 400, "zoom": 150},
        )
        assert cm.get("border_color") == "#112233"
        assert cm.get("show_border") is False
        cam_cfg = cm.get("Cam_Círculo")
        assert cam_cfg is not None
        assert cam_cfg["size"] == 400
        cm._save_timer.start.assert_called_once_with(200)

    def test_multi_monitor_negative_coordinates_accepted(self, qtbot):
        """Coordenadas negativas em monitores à esquerda/acima são consideradas válidas."""
        left_screen = MagicMock()
        left_screen.geometry.return_value = QRect(-1920, 0, 1920, 1080)
        primary_screen = MagicMock()
        primary_screen.geometry.return_value = QRect(0, 0, 1920, 1080)
        screens = [left_screen, primary_screen]

        assert uf.is_rect_visible_on_screens(-500, 200, 300, 300, screens=screens)
        assert not uf.is_rect_visible_on_screens(5000, 5000, 300, 300, screens=screens)

        x, y = uf.get_valid_window_pos(-500, 200, 300, 300, screens=screens)
        assert (x, y) == (-500, 200)

    def test_save_and_load_utf8_atomic(self, tmp_path):
        cfg = tmp_path / "pip_config.json"
        with (
            patch.object(uf, "BASE_DIR", str(tmp_path)),
            patch.object(uf, "CONFIG_FILE", str(cfg)),
        ):
            uf.save_all_configs({"last_mode": "Círculo", "camera": "Câmera Padrão"})
            loaded = uf.load_all_configs()
            assert loaded["last_mode"] == "Círculo"
            assert loaded["camera"] == "Câmera Padrão"
            # Nenhum arquivo .tmp deve restar
            assert list(tmp_path.glob("*.tmp")) == []


class TestUIComponentsUpgrades:
    def test_floating_toolbar_states_and_adapt_size(self, qtbot):
        tb = FloatingToolbar()
        qtbot.add_widget(tb)
        assert tb.btn_border_vis is not None
        assert tb.btn_minus.toolTip() != ""
        assert tb.btn_cam.toolTip() != ""

        tb.update_states(
            is_mic_muted=True, use_avatar=True, is_audio_mode=True, show_border=False
        )
        w, h = tb.adapt_to_size(130, 130)
        assert w > 0 and h > 0
        assert tb.btn_close.width() == 20

    def test_system_tray_quick_action_signals(self, qtbot):
        tray = SystemTrayIcon("assets/pipcam_icon.ico")
        assert tray.toggle_visibility_action is not None
        assert tray.toggle_avatar_action is not None
        assert tray.toggle_mic_action is not None
        assert tray.toggle_click_through_action is not None
        with qtbot.wait_signal(tray.toggle_visibility_requested):
            tray.toggle_visibility_action.trigger()
        with qtbot.wait_signal(tray.toggle_avatar_requested):
            tray.toggle_avatar_action.trigger()
        with qtbot.wait_signal(tray.toggle_mic_requested):
            tray.toggle_mic_action.trigger()
        with qtbot.wait_signal(tray.toggle_click_through_requested):
            tray.toggle_click_through_action.trigger()

    def test_modern_widgets_and_svg_icons(self, qtbot):
        """Valida ToggleSwitch, SmoothVUMeter, ColorSwatchBar, SettingsCard e ícones SVG."""
        pix = get_svg_pixmap("camera", "#5B7CFA", 18)
        assert not pix.isNull()
        icon = get_icon("mic-off", "#FFFFFF", 16)
        assert not icon.isNull()
        assert "LauncherWindow" in get_app_stylesheet()

        toggle = ToggleSwitch("Ativar")
        qtbot.add_widget(toggle)
        assert toggle.isChecked() is False
        toggle.setChecked(True)
        assert toggle.isChecked() is True

        vu = SmoothVUMeter()
        qtbot.add_widget(vu)
        vu.set_level(0.75)
        vu.set_threshold(0.15)
        assert vu.value() == 75

        swatches = ColorSwatchBar()
        qtbot.add_widget(swatches)
        with qtbot.wait_signal(swatches.color_selected) as blocker:
            next(iter(swatches._buttons.values())).click()
        assert blocker.args[0].startswith("#")

        card = SettingsCard("Teste", "camera")
        qtbot.add_widget(card)
        card_toggle = ToggleSwitch()
        card.add_toggle_row("Opção", card_toggle, "Subtítulo")
        card.set_row_visible(card_toggle, False)
        assert card._rows[card_toggle].isHidden()

        btn = HoverAnimatedButton("Teste")
        qtbot.add_widget(btn)
        btn._animate_hover(1.0, 50)
        assert btn._anim.endValue() == 1.0

        combo = ModernComboBox()
        qtbot.add_widget(combo)
        combo.addItems(["A", "B"])
        combo.show()
        combo.showPopup()
        assert combo._popup_anim is not None
        combo.hidePopup()

        menu = SmoothMenu()
        qtbot.add_widget(menu)
        assert bool(menu.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))

        tb = FloatingToolbar()
        qtbot.add_widget(tb)
        tb.fade_in()
        assert tb.isVisible()
        tb.fade_out()
        assert tb._fade_anim is not None


class TestPipCameraWidget:
    def _make_widget(self, qtbot, tmp_path, **overrides):
        launcher_mock = MagicMock()
        launcher_mock.shortcut_manager = ShortcutSignals()
        launcher_mock.active_pips = []

        # Cria uma imagem de avatar real temporária
        avatar_file = tmp_path / "avatar.png"
        pix = QPixmap(120, 120)
        pix.fill(QColor(80, 120, 200))
        pix.save(str(avatar_file))

        params = {
            "size_val": 300,
            "cam_index": 0,
            "launcher": launcher_mock,
            "mode": "Círculo",
            "mode_key": "OBS_Virtual_Camera_Círculo",
            "pos_x": 100,
            "pos_y": 100,
            "avatar_path": str(avatar_file),
            "use_avatar_default": True,
            "cam_name": "OBS_Virtual_Camera",
        }
        params.update(overrides)

        with patch("classes.views.pip_widget.CameraWorker") as mock_worker_cls:
            mock_worker = MagicMock()
            mock_worker_cls.return_value = mock_worker
            widget = PipCameraWidget(**params)
            qtbot.add_widget(widget)
            return widget, mock_worker, launcher_mock

    def test_close_event_cleans_up_worker_and_signals(self, qtbot, tmp_path):
        """Chamar widget.close() diretamente deve disparar _cleanup_resources via closeEvent."""
        widget, mock_worker, _ = self._make_widget(qtbot, tmp_path)
        widget.close()
        mock_worker.stop.assert_called_once()
        assert widget._cleaned_up is True

    def test_widget_fade_in_on_start_and_fade_out_on_close(self, qtbot, tmp_path):
        """Widget inicia com fade-in suave (0 -> 1) e fecha com fade-out (1 -> 0) restaurando o Launcher."""
        widget, mock_worker, launcher_mock = self._make_widget(qtbot, tmp_path)
        launcher_mock.isVisible.return_value = False
        widget.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        assert widget.windowOpacity() == 0.0

        widget.show()
        qtbot.waitUntil(lambda: widget.windowOpacity() >= 0.99, timeout=1000)

        widget.close_and_return()
        assert widget._closing_with_fade is True
        mock_worker.request_stop.assert_called_once()
        qtbot.waitUntil(lambda: widget._cleaned_up is True, timeout=1000)
        mock_worker.stop.assert_called_once()
        launcher_mock.refresh_launcher_ui.assert_called_once_with(rescan_devices=False)
        launcher_mock.restore_from_tray.assert_called_once()

    def test_toggle_format_preserves_underscore_in_cam_name(self, qtbot, tmp_path):
        widget, _, _ = self._make_widget(qtbot, tmp_path)
        widget._initializing = False
        widget.toggle_format()
        assert widget.mode == "1:1 (Quadrado)"
        assert widget.mode_key == "OBS_Virtual_Camera_1:1 (Quadrado)"

    def test_toggle_border_visibility_persists_config(self, qtbot, tmp_path):
        widget, _, _ = self._make_widget(qtbot, tmp_path, show_border=True)
        widget.toggle_border_visibility()
        assert widget.show_border is False
        assert widget.config_manager.get("show_border") is False

    def test_avatar_cache_avoids_redundant_reprocessing(self, qtbot, tmp_path):
        widget, _, _ = self._make_widget(qtbot, tmp_path, use_avatar_default=True)
        with patch("classes.views.pip_widget.process_avatar") as mock_proc:
            # Segunda chamada com os mesmos parâmetros deve atingir o cache
            widget._render_avatar_if_needed()
            mock_proc.assert_not_called()

    def test_stores_negative_multi_monitor_coordinates(self, qtbot, tmp_path):
        widget, _, _ = self._make_widget(qtbot, tmp_path)
        widget._initializing = False
        widget.move(-400, -200)
        widget.store_current_state()
        saved = widget.config_manager.configs.get(widget.mode_key, {})
        assert saved.get("x") == -400
        assert saved.get("y") == -200

    def test_resize_supports_full_launcher_range(self, qtbot, tmp_path):
        widget, _, _ = self._make_widget(qtbot, tmp_path, size_val=140)
        widget.resize_widget(-20)
        assert widget.base_width == 120
        # Não reduz abaixo do mínimo de 120px em nenhum formato
        widget.resize_widget(-40)
        assert widget.base_width == 120
        assert widget.curr_w >= 120 and widget.curr_h >= 120

        # Em 16:9 e 9:16, garante ambos os lados >= 120px mesmo ao reduzir durante o uso
        widget.set_format("16:9 (Widescreen)")
        widget.resize_widget(-200)
        assert widget.curr_w >= 120 and widget.curr_h >= 120
        widget.set_format("9:16 (Vertical)")
        widget.resize_widget(-200)
        assert widget.curr_w >= 120 and widget.curr_h >= 120

        widget.set_format("Círculo")
        widget.base_width = 120
        widget.resize_widget(1000)
        assert widget.base_width == 1120

    def test_pip_widget_actions_shortcuts_snap_and_menu(self, qtbot, tmp_path):
        """Cobre toggles, hotkeys, drag/snap, visibilidade, áudio e menu de contexto do PipCameraWidget."""
        from PyQt6.QtCore import QPoint
        from PyQt6.QtGui import QContextMenuEvent, QMouseEvent

        widget, _, launcher_mock = self._make_widget(
            qtbot, tmp_path, use_avatar_default=False, border_mode="Cor Sólida"
        )
        widget._initializing = False
        widget.show()
        qtbot.wait(20)

        # Toggles de mic, mirror, border mode, audio level e status de câmera
        widget.toggle_mic()
        assert widget.is_mic_muted is True
        widget.toggle_mirror()
        assert widget.mirror_video is False

        with (
            patch(
                "classes.views.pip_widget.SharedAudioManager.acquire",
                return_value=MagicMock(),
            ),
            patch("classes.views.pip_widget.SharedAudioManager.release"),
        ):
            widget.mic_device = 0
            widget.toggle_border_mode()
            assert widget.border_mode == "Sinalizador de Áudio"
            widget.is_mic_muted = False
            widget._on_audio_level_changed(0.8)
            assert widget.current_border_color == "#2ecc71"
            widget.toggle_border_mode()
            assert widget.border_mode == "Cor Sólida"

        widget._on_camera_status_changed(False, "Sem sinal")
        assert widget.video_label.text() == "Sem sinal"

        # Hotkeys com hotkey_focus_only
        widget.hotkey_focus_only = True
        widget.activateWindow()
        widget._hk_resize(20)
        widget._hk_toggle_mic()
        widget._hk_toggle_border_visibility()
        widget._hk_toggle_border_mode()
        widget._hk_toggle_format()
        widget._hk_toggle_avatar()

        # Troca de câmera
        with patch(
            "classes.views.pip_widget.DeviceManager.get_next_available_camera",
            return_value=(1, "Webcam Secundária"),
        ):
            widget.toggle_camera()
            assert widget.cam_index == 1
            assert widget.cam_name == "Webcam Secundária"

        # Toggle visibility (fade-out -> hide -> fade-in -> show)
        widget.toggle_visibility()
        qtbot.wait_until(lambda: not widget.isVisible(), timeout=1000)
        widget.toggle_visibility()
        qtbot.wait_until(lambda: widget.windowOpacity() >= 0.99, timeout=1000)

        # Hover enter/leave, drag + snap magnético, duplo clique
        widget.enterEvent(None)
        widget.leaveEvent(None)
        press = QMouseEvent(
            QMouseEvent.Type.MouseButtonPress,
            QPointF(20, 20),
            QPointF(120, 120),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        move = QMouseEvent(
            QMouseEvent.Type.MouseMove,
            QPointF(30, 30),
            QPointF(140, 140),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        release = QMouseEvent(
            QMouseEvent.Type.MouseButtonRelease,
            QPointF(30, 30),
            QPointF(140, 140),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        widget.mousePressEvent(press)
        widget.mouseMoveEvent(move)
        widget.mouseReleaseEvent(release)
        sx, sy = widget._apply_magnetic_snap(5, 5)
        assert sx >= 0 and sy >= 0

        widget.mouseDoubleClickEvent(press)
        launcher_mock.restore_from_tray.assert_called()

        # Menu de contexto (mockando exec para não bloquear)
        with patch("classes.views.pip_widget.SmoothMenu.exec"):
            ev_ctx = QContextMenuEvent(
                QContextMenuEvent.Reason.Mouse, QPoint(20, 20), QPoint(120, 120)
            )
            widget.contextMenuEvent(ev_ctx)

        # apply_live_settings cobrindo todas as chaves
        widget.apply_live_settings(
            {
                "border_color": "#112233",
                "border_width": 8,
                "show_border": True,
                "mirror_video": True,
                "snap_to_edges": True,
                "hide_toolbar": True,
                "keep_camera_on_avatar": True,
                "hotkey_focus_only": False,
                "audio_sensitivity": 3.0,
                "audio_threshold": 0.02,
                "avatar_zoom": 150,
                "avatar_pan_x": 40,
                "avatar_pan_y": 60,
                "hotkeys": {"toggle_avatar": "alt+a"},
                "target_cam_index": widget.cam_index,
                "zoom": 140,
                "pan_x": 45,
                "pan_y": 55,
                "size": 260,
            }
        )
        assert widget.base_width == 260

    def test_wheel_event_resize_zoom_and_opacity(self, qtbot, tmp_path):
        from PyQt6.QtCore import QPoint

        widget, _, _ = self._make_widget(qtbot, tmp_path, size_val=300)
        widget._initializing = False

        # Scroll normal com delta positivo (+120)

        ev_resize = QWheelEvent(
            QPointF(50, 50),
            QPointF(50, 50),
            QPoint(0, 0),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        widget.wheelEvent(ev_resize)
        assert widget.base_width == 320

        ev_zoom = QWheelEvent(
            QPointF(50, 50),
            QPointF(50, 50),
            QPoint(0, 0),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.ControlModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        widget.wheelEvent(ev_zoom)
        assert widget.avatar_zoom == 110

    def test_toggle_click_through_and_live_settings(self, qtbot, tmp_path):
        widget, _, launcher_mock = self._make_widget(qtbot, tmp_path)
        widget.show()
        qtbot.wait(20)
        widget.toggle_click_through()
        assert widget.click_through is True
        assert bool(widget.windowFlags() & Qt.WindowType.WindowTransparentForInput)
        launcher_mock.on_pip_click_through_changed.assert_called_with(widget)

        widget.toggle_click_through()
        assert widget.click_through is False
        assert not bool(widget.windowFlags() & Qt.WindowType.WindowTransparentForInput)

        widget.apply_live_settings(
            {
                "border_color": "#ff00ff",
                "border_width": 10,
                "mirror_video": False,
                "target_cam_index": 0,
                "zoom": 180,
            }
        )
        assert widget.border_color == "#ff00ff"
        assert widget.border_width == 10.0
        assert widget.mirror_video is False
        assert widget.zoom == 180

    def test_keep_within_screen_drag_resize_format_and_toggle(self, qtbot, tmp_path):
        """Valida manter widget dentro da área útil ao arrastar, redimensionar, trocar formato e alternar toggle."""
        from PyQt6.QtCore import QPoint
        from PyQt6.QtGui import QMouseEvent

        mock_screen = MagicMock()
        mock_screen.geometry.return_value = QRect(0, 0, 1920, 1080)
        mock_screen.availableGeometry.return_value = QRect(0, 0, 1920, 1040)

        with patch(
            "PyQt6.QtGui.QGuiApplication.screens", return_value=[mock_screen]
        ):
            widget, _, _ = self._make_widget(
                qtbot,
                tmp_path,
                size_val=300,
                snap_to_edges=False,
                keep_within_screen=True,
            )
            widget._initializing = False

            # Move parcialmente fora pela direita e por baixo (sobre barra de tarefas)
            widget.move(1800, 850)
            widget.old_pos = QPoint(1800, 850)
            release = QMouseEvent(
                QMouseEvent.Type.MouseButtonRelease,
                QPointF(10, 10),
                QPointF(1810, 860),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            )
            widget.mouseReleaseEvent(release)
            assert (widget.x(), widget.y()) == (1620, 740)

            # Aumentar tamanho encostado na borda ajusta posição para não vazar
            widget.resize_widget(100)
            assert widget.curr_w == 400 and widget.curr_h == 400
            assert (widget.x(), widget.y()) == (1520, 640)

            # Trocar para formato vertical (mais alto) ajusta Y para respeitar a barra de tarefas
            widget.set_format("9:16 (Vertical)")
            assert widget.x() + widget.curr_w <= 1920
            assert widget.y() + widget.curr_h <= 1040

            # Desativando toggle permite sair da tela ao arrastar
            widget.apply_live_settings({"keep_within_screen": False})
            assert widget.keep_within_screen is False
            widget.move(-150, 100)
            widget.old_pos = QPoint(-150, 100)
            widget.mouseReleaseEvent(release)
            assert widget.x() == -150

            # Reativando toggle via live settings traz imediatamente para dentro da tela
            widget.apply_live_settings({"keep_within_screen": True})
            assert widget.keep_within_screen is True
            assert widget.x() == 0
            assert widget.y() == 100

    def test_keep_within_screen_with_snap_animation_and_screen_change(
        self, qtbot, tmp_path
    ):
        """Valida interação clamp + snap magnético, deslize suave e reação a mudança de área útil."""
        from PyQt6.QtCore import QPoint
        from PyQt6.QtGui import QMouseEvent

        mock_screen = MagicMock()
        mock_screen.geometry.return_value = QRect(0, 0, 1920, 1080)
        mock_screen.availableGeometry.return_value = QRect(0, 0, 1920, 1040)

        with patch(
            "PyQt6.QtGui.QGuiApplication.screens", return_value=[mock_screen]
        ):
            widget, _, _ = self._make_widget(
                qtbot,
                tmp_path,
                size_val=300,
                snap_to_edges=True,
                keep_within_screen=True,
            )
            widget.show()
            qtbot.wait(20)

            # Solta fora pela direita/base com snap_to_edges=True -> clamp + margem 12px com animação
            widget.move(1800, 850)
            widget.old_pos = QPoint(1800, 850)
            release = QMouseEvent(
                QMouseEvent.Type.MouseButtonRelease,
                QPointF(10, 10),
                QPointF(1810, 860),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.NoModifier,
            )
            widget.mouseReleaseEvent(release)
            # Mesmo durante o deslize, target_pos e o estado persistido já refletem o destino final
            assert (widget.target_pos.x(), widget.target_pos.y()) == (1608, 728)
            saved = widget.config_manager.get_mode_config(widget.mode_key)
            assert (saved["x"], saved["y"]) == (1608, 728)
            qtbot.wait_until(
                lambda: (widget.x(), widget.y()) == (1608, 728), timeout=1000
            )

            # Simula mudança de resolução / barra de tarefas maior -> widget se reposiciona sozinho
            mock_screen.geometry.return_value = QRect(0, 0, 1280, 720)
            mock_screen.availableGeometry.return_value = QRect(0, 0, 1280, 680)
            widget._on_screen_geometry_changed()
            assert (widget.target_pos.x(), widget.target_pos.y()) == (980, 380)
            qtbot.wait_until(
                lambda: (widget.x(), widget.y()) == (980, 380), timeout=1000
            )

    def test_avatar_individual_mirror_and_border_settings_in_pip_widget(
        self, qtbot, tmp_path
    ):
        """PipCameraWidget aplica espelhamento, cor de borda e modo de áudio individuais do avatar."""
        img2 = tmp_path / "avatar2.png"
        p2 = QPixmap(120, 120)
        p2.fill(QColor(220, 90, 90))
        p2.save(str(img2))

        widget, _, _ = self._make_widget(
            qtbot,
            tmp_path,
            size_val=360,
            mode="16:9 (Widescreen)",
            use_avatar_default=True,
            border_mode="Cor Sólida",
            border_color="#4d6fc4",
            avatar_mirror=True,
            avatar_mode="Círculo",
            avatar_size=240,
            avatar_border_mode="Cor Sólida",
            avatar_border_color="#f43f5e",
        )
        widget._initializing = False
        widget.show()
        qtbot.wait(20)

        assert widget._effective_mode() == "Círculo"
        assert widget.base_width == 240
        assert widget.curr_w == 240 and widget.curr_h == 240
        assert widget._effective_border_mode() == "Cor Sólida"
        assert widget.current_border_color == "#f43f5e"

        # Alternar para webcam muda apenas a fonte de vídeo, sem alterar shape, tamanho nem borda do widget aberto
        widget.config_manager.configs["last_mode"] = "16:9 (Widescreen)"
        widget.config_manager.configs["border_color"] = "#4d6fc4"
        widget.toggle_avatar()
        assert widget.use_avatar is False
        assert widget._effective_mode() == "Círculo"
        assert widget.base_width == 240
        assert widget.curr_w == widget.curr_h
        assert widget.current_border_color == "#f43f5e"
        # Não sobrescreve configurações globais da câmera/aparência que o usuário não alterou
        assert widget.config_manager.get("last_mode") == "16:9 (Widescreen)"
        assert widget.config_manager.get("border_color") == "#4d6fc4"

        widget.toggle_avatar()
        assert widget.use_avatar is True
        assert widget._effective_mode() == "Círculo"
        assert widget.curr_w == widget.curr_h

        # Troca ao vivo para segundo avatar com formato vertical, tamanho próprio e Sinalizador de Áudio próprio
        with (
            patch(
                "classes.views.pip_widget.SharedAudioManager.acquire",
                return_value=MagicMock(),
            ) as mock_acq,
            patch("classes.views.pip_widget.SharedAudioManager.release") as mock_rel,
        ):
            widget.mic_device = 0
            widget.apply_live_settings(
                {
                    "avatar_path": str(img2),
                    "avatar_zoom": 160,
                    "avatar_mirror": False,
                    "avatar_mode": "9:16 (Vertical)",
                    "avatar_size": 320,
                    "avatar_border_mode": "Sinalizador de Áudio",
                    "avatar_border_color": "",
                }
            )
            assert widget.avatar_path == str(img2)
            assert widget.avatar_zoom == 160
            assert widget.avatar_mirror is False
            assert widget._effective_mode() == "9:16 (Vertical)"
            assert widget.base_width == 320
            assert widget.curr_h > widget.curr_w
            assert widget._effective_border_mode() == "Sinalizador de Áudio"
            mock_acq.assert_called_once()

            widget._on_audio_level_changed(0.75)
            assert widget.current_border_color == "#2ecc71"

            # Alternar formato no widget com avatar customizado muda apenas o shape do avatar
            widget.toggle_format()
            assert widget.avatar_mode == "Círculo"
            assert widget.mode == "Círculo"
            assert widget.config_manager.get("last_mode") == "16:9 (Widescreen)"

            # Alternar modo da borda no widget com avatar customizado volta para Cor Sólida
            widget.toggle_border_mode()
            assert widget.avatar_border_mode == "Cor Sólida"
            mock_rel.assert_called_once()

            # Espelhar em modo avatar alterna avatar_mirror sem alterar mirror_video
            prev_vid_mirror = widget.mirror_video
            widget.toggle_mirror()
            assert widget.avatar_mirror is True
            assert widget.mirror_video is prev_vid_mirror

            # Alternar use_avatar ao vivo via Launcher (apply_live_settings)
            widget.apply_live_settings({"use_avatar": False})
            assert widget.use_avatar is False
            widget.apply_live_settings({"use_avatar": True})
            assert widget.use_avatar is True

    def test_toggle_avatar_crossfade_opaque_and_clean(self, qtbot, tmp_path):
        """Alternar entre Câmera e Avatar executa cross-fade 100% opaco e limpa o estado ao terminar."""
        from classes.core.video_processor import blend_pixmaps

        p1 = QPixmap(60, 60)
        p1.fill(QColor(255, 0, 0, 255))
        p2 = QPixmap(60, 60)
        p2.fill(QColor(0, 0, 255, 255))
        mid = blend_pixmaps(p1, p2, 0.5)
        mid_pixel = mid.toImage().pixelColor(30, 30)
        assert mid_pixel.alpha() == 255
        assert 100 <= mid_pixel.red() <= 155
        assert 100 <= mid_pixel.blue() <= 155

        widget, _, _ = self._make_widget(qtbot, tmp_path, use_avatar_default=False)
        widget.show()
        qtbot.wait(20)

        # Simula frame inicial da câmera
        cam_img = QPixmap(120, 120)
        cam_img.fill(QColor(220, 40, 40))
        widget._on_frame_ready(cam_img.toImage())

        # Câmera -> Avatar inicia cross-fade
        widget.toggle_avatar()
        assert widget.use_avatar is True
        assert widget._crossfade_anim is not None
        qtbot.wait_until(lambda: widget._crossfade_anim is None, timeout=1000)
        assert widget._crossfade_from is None

        # Avatar -> Câmera aguarda 1º frame real e então dissolve para o vídeo
        widget.toggle_avatar()
        assert widget.use_avatar is False
        assert widget._pending_camera_crossfade is True
        widget._on_frame_ready(cam_img.toImage())
        assert widget._pending_camera_crossfade is False
        assert widget._crossfade_anim is not None
        qtbot.wait_until(lambda: widget._crossfade_anim is None, timeout=1000)
        assert widget._crossfade_from is None


class TestLauncherView:
    def test_launcher_populates_once_and_restores_show_border(self, qtbot):
        """Launcher consulta hardware em passada única e restaura show_border corretamente."""
        cm = ConfigManager()
        cm.configs["show_border"] = False
        cm.configs["border_width"] = 10

        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[(0, "Webcam A"), (1, "Webcam B")],
            ) as mock_cams,
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[(0, "Mic A")],
            ) as mock_mics,
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
            patch("classes.views.launcher.CameraWorker"),
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            launcher = Launcher()
            qtbot.add_widget(launcher)

            # Populado exatamente 1 vez na inicialização (sem varredura O(N^2) duplicada)
            assert mock_cams.call_count == 1
            assert mock_mics.call_count == 1
            assert launcher.cam_combo.count() == 2
            assert launcher.check_show_border.isChecked() is False
            assert launcher.border_width_slider.value() == 10
            assert launcher.minimumHeight() <= 600

            # Ao retornar do widget (rescan_devices=False), não re-escaneia hardware
            launcher.refresh_launcher_ui(rescan_devices=False)
            assert mock_cams.call_count == 1
            assert mock_mics.call_count == 1

    def test_launcher_circle_color_skips_redundant_stylesheet(self, qtbot):
        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            launcher = Launcher()
            qtbot.add_widget(launcher)

            launcher.mic_level_circle.setStyleSheet = MagicMock()
            launcher._set_circle_color("#2ecc71")
            launcher._set_circle_color("#2ecc71")
            launcher._set_circle_color("#2ecc71")
            launcher.mic_level_circle.setStyleSheet.assert_called_once()

    def test_launcher_start_pip_handles_no_camera_safely(self, qtbot):
        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            launcher = Launcher()
            qtbot.add_widget(launcher)
            launcher.start_pip()
            assert launcher.active_pips == []

    def test_launcher_sidebar_collapse_and_expand(self, qtbot):
        """Recolher a sidebar alterna para modo somente ícones (68px) e persiste no ConfigManager."""
        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            launcher = Launcher()
            qtbot.add_widget(launcher)

            assert launcher.sidebar.maximumWidth() == launcher.SIDEBAR_EXPANDED_W
            assert launcher.nav_camera.text() == "Câmera"

            launcher.toggle_sidebar()
            assert launcher._sidebar_collapsed is True
            assert launcher.sidebar.maximumWidth() == launcher.SIDEBAR_COLLAPSED_W
            assert launcher.nav_camera.text() == ""
            assert launcher.nav_camera.toolTip() == "Câmera"
            assert launcher.config_manager.get("sidebar_collapsed") is True

            launcher.toggle_sidebar()
            assert launcher._sidebar_collapsed is False
            assert launcher.sidebar.maximumWidth() == launcher.SIDEBAR_EXPANDED_W
            assert launcher.nav_camera.text() == "Câmera"

    def test_launcher_live_preview_reflects_settings(self, qtbot):
        """Alterações no Launcher atualizam Modo Slim, toolbar e badge do preview ao vivo."""
        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[(0, "Webcam A"), (1, "Webcam B")],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
            patch("classes.views.launcher.CameraWorker"),
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            launcher = Launcher()
            qtbot.add_widget(launcher)

            launcher.check_hide_toolbar.setChecked(True)
            assert launcher.preview_label._hide_toolbar is True
            assert "Slim" in launcher.preview_specs_label.text()

            launcher._preview_adjust_size(40)
            assert launcher.size_input.text() == "340"
            assert "340 × 340 px" in launcher.preview_specs_label.text()

            launcher._preview_cycle_format()
            assert launcher.mode_combo.currentText() == "1:1 (Quadrado)"

    def test_full_settings_persistence_roundtrip(self, qtbot):
        """Todas as configurações alteradas no Launcher persistem em disco e restauram após reiniciar."""
        cams = [(0, "Webcam A"), (1, "Webcam B")]
        mics_before = [(0, "Mic Antigo"), (3, "HyperX SoloCast")]
        # Simula mudança de índice USB do microfone no Windows após reiniciar
        mics_after = [(0, "Mic Antigo"), (7, "HyperX SoloCast")]

        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=cams,
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=mics_before,
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.AudioAnalyzer"),
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            mock_hk_cls.return_value.get_active_hotkeys.return_value = {}
            l1 = Launcher()
            qtbot.add_widget(l1)

            l1.cam_combo.setCurrentText("Webcam B")
            l1.mode_combo.setCurrentText("16:9 (Widescreen)")
            l1.size_input.setText("420")
            l1.zoom_slider.setValue(180)
            l1.pan_slider.setValue(35)
            l1.pan_x_slider.setValue(65)
            l1.check_mirror.setChecked(False)

            l1.border_mode_combo.setCurrentText("Sinalizador de Áudio")
            l1.check_show_border.setChecked(False)
            l1.color_input.setText("#2ecc71")
            l1.border_width_slider.setValue(11)
            l1.avatar_zoom_slider.setValue(220)
            l1.avatar_pan_slider.setValue(20)
            l1.avatar_pan_x_slider.setValue(80)

            l1.mic_combo.setCurrentText("HyperX SoloCast")
            l1.audio_sensitivity_slider.setValue(45)
            l1.audio_threshold_slider.setValue(25)
            l1.check_mic_muted.setChecked(True)
            l1.check_hide_toolbar.setChecked(True)
            l1.check_hide_on_start.setChecked(False)
            l1.check_minimize_to_tray.setChecked(False)
            l1.check_snap_edges.setChecked(False)
            l1.check_keep_cam_avatar.setChecked(True)
            l1.check_hotkey_focus_only.setChecked(True)
            l1.check_auto_start.setChecked(True)
            l1.toggle_sidebar()
            l1.pages.setCurrentIndex(l1.PAGE_AUDIO_SYSTEM)
            l1.show()
            qtbot.wait(20)
            l1.resize(1040, 640)
            qtbot.wait(20)

            # Fecha janela -> deve gravar tudo no disco imediatamente
            l1.close()

            # Não deve fabricar coordenadas (0, 0) para um modo nunca posicionado
            mode_saved = l1.config_manager.configs["Webcam B_16:9 (Widescreen)"]
            assert "x" not in mode_saved and "y" not in mode_saved

        # Reseta Singleton e recarrega tudo do JSON em disco
        ConfigManager._instance = None

        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=cams,
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=mics_after,
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.AudioAnalyzer"),
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            mock_hk_cls.return_value.get_active_hotkeys.return_value = {}
            l2 = Launcher()
            qtbot.add_widget(l2)

            assert l2.cam_combo.currentText() == "Webcam B"
            assert l2.mode_combo.currentText() == "16:9 (Widescreen)"
            assert l2.size_input.text() == "420"
            assert l2.zoom_slider.value() == 180
            assert l2.pan_slider.value() == 35
            assert l2.pan_x_slider.value() == 65
            assert l2.check_mirror.isChecked() is False
            assert l2.border_mode_combo.currentText() == "Sinalizador de Áudio"
            assert l2.check_show_border.isChecked() is False
            assert l2.color_input.text() == "#2ecc71"
            assert l2.border_width_slider.value() == 11
            assert l2.avatar_zoom_slider.value() == 220
            assert l2.avatar_pan_slider.value() == 20
            assert l2.avatar_pan_x_slider.value() == 80
            # Microfone restaurado pelo NOME mesmo após índice USB mudar (3 -> 7)
            assert l2.mic_combo.currentText() == "HyperX SoloCast"
            assert l2.mic_combo.currentData() == 7
            assert l2.audio_sensitivity_slider.value() == 45
            assert l2.audio_threshold_slider.value() == 25
            assert l2.check_mic_muted.isChecked() is True
            assert l2.check_hide_toolbar.isChecked() is True
            assert l2.check_hide_on_start.isChecked() is False
            assert l2.check_minimize_to_tray.isChecked() is False
            assert l2.check_snap_edges.isChecked() is False
            assert l2.check_keep_cam_avatar.isChecked() is True
            assert l2.check_hotkey_focus_only.isChecked() is True
            assert l2.check_auto_start.isChecked() is True
            assert l2._sidebar_collapsed is True
            assert l2.pages.currentIndex() == l2.PAGE_AUDIO_SYSTEM
            assert l2.width() == 1040
            assert l2.height() == 640

            # Ocultar e restaurar (como ao iniciar/fechar o widget) mantém tamanho normal sem maximizar
            l2.show()
            qtbot.wait(20)
            l2.move(120, 90)
            l2.resize(980, 600)
            qtbot.wait(20)
            l2._was_maximized = l2.isMaximized()
            l2._capture_normal_geometry()
            l2.hide()
            l2.restore_from_tray()
            qtbot.wait(20)
            assert l2.isMaximized() is False
            assert l2.width() == 980
            assert l2.height() == 600

    def test_sidebar_section_switch_fade_in_and_cleanup(self, qtbot):
        """Alternar entre as 4 sessões da sidebar dispara fade-in no conteúdo e no cabeçalho, limpando os effects ao concluir."""
        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.SharedAudioManager.acquire"),
            patch("classes.views.launcher.SharedAudioManager.release"),
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            launcher = Launcher()
            qtbot.add_widget(launcher)
            launcher.show()
            qtbot.wait(20)

            assert launcher.pages.count() == 5
            assert launcher.nav_avatars.text() == "Avatares"
            assert launcher.nav_widgets.text() == "Widgets"

            launcher._switch_page(launcher.PAGE_AVATARS)
            assert launcher.pages.currentIndex() == launcher.PAGE_AVATARS
            assert launcher.pages._fade_anim is not None
            assert launcher._header_fade_anim is not None
            assert launcher._page_header_widget.graphicsEffect() is not None

            launcher._switch_page(launcher.PAGE_WIDGETS)
            assert launcher.pages.currentIndex() == launcher.PAGE_WIDGETS

            # Troca rápida antes de concluir o fade anterior não deixa effect preso
            launcher._switch_page(launcher.PAGE_APPEARANCE)
            assert launcher.pages.currentIndex() == launcher.PAGE_APPEARANCE
            assert launcher.pages._fade_anim is not None

            launcher._switch_page(launcher.PAGE_AUDIO_SYSTEM)
            assert launcher.pages.currentIndex() == launcher.PAGE_AUDIO_SYSTEM

            qtbot.wait_until(
                lambda: (
                    launcher.pages._fade_anim is None
                    and launcher._header_fade_anim is None
                ),
                timeout=1000,
            )
            assert launcher._page_header_widget.graphicsEffect() is None
            for i in range(launcher.pages.count()):
                page = launcher.pages.widget(i)
                assert page is not None
                assert page.graphicsEffect() is None
                inner = page.widget() if isinstance(page, QScrollArea) else None
                if inner is not None:
                    assert inner.graphicsEffect() is None

    def test_avatar_options_enable_and_disable_without_hiding(self, qtbot, tmp_path):
        """Sem avatares os controles ficam visíveis porém desabilitados; ao adicionar foto, habilitam suavemente e ao remover voltam a desabilitar."""
        img = tmp_path / "avatar_opt.png"
        pix = QPixmap(120, 120)
        pix.fill(QColor(100, 130, 220))
        pix.save(str(img))

        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.SharedAudioManager.acquire"),
            patch("classes.views.launcher.SharedAudioManager.release"),
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            launcher = Launcher()
            qtbot.add_widget(launcher)
            launcher.show()
            launcher._switch_page(launcher.PAGE_AVATARS)
            qtbot.wait_until(lambda: launcher.pages._fade_anim is None, timeout=1000)

            # Sem avatar na biblioteca: controles visíveis porém desabilitados
            assert launcher.avatar_zoom_slider.isVisible() is True
            assert launcher.avatar_zoom_slider.isEnabled() is False
            assert launcher.avatar_pan_slider.isEnabled() is False
            assert launcher.avatar_pan_x_slider.isEnabled() is False
            assert launcher.avatar_name_input.isEnabled() is False
            assert launcher.check_avatar_mirror.isEnabled() is False
            assert launcher.avatar_border_mode_combo.isEnabled() is False
            assert launcher.btn_preview_avatar.isEnabled() is False
            assert launcher.check_use_avatar.isEnabled() is False

            # Adiciona foto: fade-in direto por cor (sem QGraphicsOpacityEffect) e controles habilitados
            group = launcher._avatar_options_group
            launcher._import_avatar_files([str(img)])
            assert group._fade_anim is not None
            assert group.graphicsEffect() is None
            qtbot.wait_until(lambda: group._fade_anim is None, timeout=1000)
            assert group._progress == 1.0
            assert launcher.avatar_zoom_slider.isVisible() is True
            assert launcher.avatar_zoom_slider.isEnabled() is True
            assert launcher.avatar_pan_slider.isEnabled() is True
            assert launcher.avatar_pan_x_slider.isEnabled() is True
            assert launcher.avatar_name_input.isEnabled() is True
            assert launcher.check_avatar_mirror.isEnabled() is True
            assert launcher.avatar_border_mode_combo.isEnabled() is True
            assert launcher.btn_preview_avatar.isEnabled() is True
            assert launcher.check_use_avatar.isEnabled() is True

            # Switcher de Modo Avatar já inicia ativo ao importar foto e sincroniza bidirecionalmente
            assert launcher.check_use_avatar.isChecked() is True
            assert launcher.btn_preview_avatar.isChecked() is True
            launcher.check_use_avatar.setChecked(False)
            assert launcher.btn_preview_avatar.isChecked() is False
            assert launcher.config_manager.get("use_avatar") is False
            assert launcher.status_pill.text() == "● SEM CÂMERA"
            launcher.check_use_avatar.setChecked(True)
            assert launcher.btn_preview_avatar.isChecked() is True
            assert launcher.config_manager.get("use_avatar") is True

            # Limpar nome e finalizar edição restaura o nome de fallback do arquivo
            launcher.avatar_name_input.setText("")
            launcher._on_avatar_name_editing_finished()
            assert launcher.avatar_name_input.text() != ""

            # Remove foto: fade-out direto por cor e controles permanecem visíveis, porém desabilitados
            launcher._remove_selected_avatar()
            assert group._fade_anim is not None
            assert group.graphicsEffect() is None
            qtbot.wait_until(lambda: group._fade_anim is None, timeout=1000)
            assert group._progress == 0.0
            assert launcher.avatar_zoom_slider.isVisible() is True
            assert launcher.avatar_zoom_slider.isEnabled() is False
            assert launcher.avatar_pan_slider.isEnabled() is False
            assert launcher.avatar_pan_x_slider.isEnabled() is False

    def test_avatar_library_individual_configs_and_persistence(self, qtbot, tmp_path):
        """Múltiplos avatares mantêm configurações individuais (nome, zoom, pan, espelho, borda) ao alternar e reiniciar."""
        img1 = tmp_path / "avatar_work.png"
        img2 = tmp_path / "avatar_stream.png"
        for p, col in ((img1, QColor(50, 90, 200)), (img2, QColor(200, 80, 90))):
            pix = QPixmap(120, 120)
            pix.fill(col)
            pix.save(str(p))

        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.AudioAnalyzer"),
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            l1 = Launcher()
            qtbot.add_widget(l1)

            with patch(
                "classes.views.launcher.QFileDialog.getOpenFileNames",
                return_value=([str(img1), str(img2)], ""),
            ):
                l1.choose_avatars()

            assert l1.avatar_gallery.tile_count() == 2
            avatars = l1.all_configs["avatars"]
            id1, id2 = avatars[0]["id"], avatars[1]["id"]

            # Configura Avatar 2 (atualmente selecionado) com formato 9:16, tamanho 260, Sinalizador de Áudio e espelho
            l1.avatar_name_input.setText("Stream Live")
            l1.avatar_mode_combo.setCurrentText("9:16 (Vertical)")
            l1.avatar_size_input.setText("260")
            l1.avatar_zoom_slider.setValue(180)
            l1.avatar_pan_slider.setValue(30)
            l1.avatar_pan_x_slider.setValue(70)
            l1.check_avatar_mirror.setChecked(True)
            l1.avatar_border_mode_combo.setCurrentText("Sinalizador de Áudio")

            # Alterna para Avatar 1 mesmo com preview desativado: ativa o preview automaticamente
            l1.btn_preview_avatar.setChecked(False)
            l1._on_avatar_selected(id1)
            assert l1.btn_preview_avatar.isChecked() is True
            l1.avatar_name_input.setText("Reunião")
            l1.avatar_mode_combo.setCurrentText("16:9 (Widescreen)")
            l1.avatar_size_input.setText("440")
            l1.avatar_zoom_slider.setValue(240)
            l1.avatar_pan_slider.setValue(40)
            l1.avatar_pan_x_slider.setValue(60)
            l1.check_avatar_mirror.setChecked(False)
            l1.avatar_border_mode_combo.setCurrentText("Cor Sólida")
            l1._on_avatar_swatch_selected("#f43f5e")

            # Verifica que o preview usa formato, tamanho e cor exclusivos do Avatar 1
            assert l1._get_effective_preview_mode() == "16:9 (Widescreen)"
            assert l1._get_effective_preview_size() == 440
            assert l1._get_effective_preview_border_color() == "#f43f5e"

            # Mesmo clicando no avatar já selecionado quando preview estava desligado, reativa e atualiza o preview
            l1.btn_preview_avatar.setChecked(False)
            l1._on_avatar_selected(id1)
            assert l1.btn_preview_avatar.isChecked() is True
            assert l1.status_pill.text() == "● AVATAR"

            # Na aba Câmera com Modo Avatar ativo, mudar o Formato em Dispositivo e Formato atualiza o preview e o avatar
            l1.mode_combo.setCurrentText("4:3 (Retângulo)")
            assert l1.avatar_mode_combo.currentText() == "4:3 (Retângulo)"
            assert l1._get_effective_preview_mode() == "4:3 (Retângulo)"
            # Restaura para 16:9 via textActivated mesmo se já estivesse em 4:3
            l1.avatar_mode_combo.setCurrentText("16:9 (Widescreen)")
            assert l1._get_effective_preview_mode() == "16:9 (Widescreen)"
            l1._on_mode_activated("4:3 (Retângulo)")
            assert l1.avatar_mode_combo.currentText() == "4:3 (Retângulo)"
            assert l1._get_effective_preview_mode() == "4:3 (Retângulo)"
            l1.avatar_mode_combo.setCurrentText("16:9 (Widescreen)")

            # Alterna de volta para Avatar 2 pelo dropdown do painel de pré-visualização e confirma preservação
            idx2 = l1.preview_avatar_combo.findData(id2)
            assert idx2 != -1
            assert l1.preview_avatar_combo.itemText(idx2) == "Stream Live"
            l1.preview_avatar_combo.setCurrentIndex(idx2)
            l1._on_preview_avatar_combo_activated(idx2)
            assert l1.avatar_name_input.text() == "Stream Live"
            assert l1.avatar_mode_combo.currentText() == "9:16 (Vertical)"
            assert l1.avatar_size_input.text() == "260"
            assert l1._get_effective_preview_mode() == "9:16 (Vertical)"
            assert l1._get_effective_preview_size() == 260
            assert l1.avatar_zoom_slider.value() == 180
            assert l1.avatar_pan_slider.value() == 30
            assert l1.avatar_pan_x_slider.value() == 70
            assert l1.check_avatar_mirror.isChecked() is True
            assert l1.avatar_border_mode_combo.currentText() == "Sinalizador de Áudio"
            assert l1._get_effective_preview_border_mode() == "Sinalizador de Áudio"

            # Switcher de sincronização ao vivo controla se seleção de avatar afeta widgets ativos
            mock_active_pip = MagicMock()
            l1.active_pips.append(mock_active_pip)

            # Com sync ligado (padrão), selecionar avatar envia avatar_path ao widget ativo
            assert l1.check_sync_avatar_live.isChecked() is True
            l1._on_avatar_selected(id1)
            assert "avatar_path" in mock_active_pip.apply_live_settings.call_args[0][0]
            mock_active_pip.apply_live_settings.reset_mock()

            # Com sync desligado, selecionar/editar avatar NÃO envia chaves de avatar ao widget ativo
            l1.check_sync_avatar_live.setChecked(False)
            l1._on_avatar_selected(id2)
            sent_payload = mock_active_pip.apply_live_settings.call_args[0][0]
            assert "avatar_path" not in sent_payload
            assert "avatar_mode" not in sent_payload
            assert "avatar_size" not in sent_payload
            assert "use_avatar" not in sent_payload
            l1.active_pips.clear()

            l1.close()

        # Recarrega do disco após reiniciar
        ConfigManager._instance = None
        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.AudioAnalyzer"),
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            l2 = Launcher()
            qtbot.add_widget(l2)

            assert l2.avatar_gallery.tile_count() == 2
            assert l2._selected_avatar_id == id2
            assert l2.check_sync_avatar_live.isChecked() is False
            assert l2.avatar_name_input.text() == "Stream Live"
            assert l2.avatar_mode_combo.currentText() == "9:16 (Vertical)"
            assert l2.avatar_size_input.text() == "260"
            assert l2.avatar_zoom_slider.value() == 180
            assert l2.check_avatar_mirror.isChecked() is True
            assert l2.avatar_border_mode_combo.currentText() == "Sinalizador de Áudio"

            l2._on_avatar_selected(id1)
            assert l2.avatar_name_input.text() == "Reunião"
            assert l2.avatar_mode_combo.currentText() == "16:9 (Widescreen)"
            assert l2.avatar_size_input.text() == "440"
            assert l2.avatar_zoom_slider.value() == 240
            assert l2.check_avatar_mirror.isChecked() is False
            assert l2.avatar_border_mode_combo.currentText() == "Cor Sólida"
            assert l2.avatar_color_input.text() == "#f43f5e"

    def test_reset_framing_restores_zoom_y_and_x(self, qtbot, tmp_path):
        """Botão Redefinir no card Enquadramento restaura Zoom=100 (1.0x), Y=50 e X=50 e persiste."""
        av_file = tmp_path / "reset_av.png"
        av_pix = QPixmap(120, 120)
        av_pix.fill(QColor(80, 120, 200))
        av_pix.save(str(av_file))

        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[(0, "Webcam A")],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.SharedAudioManager.acquire"),
            patch("classes.views.launcher.SharedAudioManager.release"),
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            launcher = Launcher()
            qtbot.add_widget(launcher)

            launcher.zoom_slider.setValue(240)
            launcher.pan_slider.setValue(15)
            launcher.pan_x_slider.setValue(85)

            launcher.btn_reset_framing.click()

            assert launcher.zoom_slider.value() == 100
            assert launcher.pan_slider.value() == 50
            assert launcher.pan_x_slider.value() == 50
            assert launcher.zoom_label.text() == "1.0x"
            assert launcher.pan_label.text() == "Centro"
            assert launcher.pan_x_label.text() == "Centro"

            cam_cfg = launcher.config_manager.get_mode_config(
                f"Webcam A_{launcher.mode_combo.currentText()}"
            )
            assert cam_cfg["zoom"] == 100
            assert cam_cfg["pan_y"] == 50
            assert cam_cfg["pan_x"] == 50

            # Com a janela visível, a redefinição anima os 3 sliders suavemente até os padrões
            launcher.show()
            qtbot.wait(20)
            launcher.zoom_slider.setValue(300)
            launcher.pan_slider.setValue(10)
            launcher.pan_x_slider.setValue(90)

            launcher.btn_reset_framing.click()
            assert launcher._framing_reset_anim is not None

            qtbot.wait_until(lambda: launcher._framing_reset_anim is None, timeout=1200)
            assert launcher.zoom_slider.value() == 100
            assert launcher.pan_slider.value() == 50
            assert launcher.pan_x_slider.value() == 50

            # Também valida o botão Redefinir Enquadramento na seção Avatares (retorno animado + espelho)
            launcher._import_avatar_files([str(av_file)])
            launcher.btn_preview_avatar.setChecked(True)
            launcher._update_avatar_controls_visibility(animate=False)
            assert launcher.btn_reset_avatar_framing.isEnabled() is True

            launcher.avatar_zoom_slider.setValue(260)
            launcher.avatar_pan_slider.setValue(20)
            launcher.avatar_pan_x_slider.setValue(80)
            launcher.check_avatar_mirror.setChecked(True)
            launcher.btn_reset_avatar_framing.click()
            assert launcher._avatar_framing_reset_anim is not None

            qtbot.wait_until(
                lambda: launcher._avatar_framing_reset_anim is None, timeout=1200
            )
            assert launcher.avatar_zoom_slider.value() == 100
            assert launcher.avatar_pan_slider.value() == 50
            assert launcher.avatar_pan_x_slider.value() == 50
            assert launcher.check_avatar_mirror.isChecked() is False
            assert launcher.avatar_zoom_label.text() == "1.0x"
            assert launcher.avatar_pan_label.text() == "Centro"
            assert launcher.avatar_pan_x_label.text() == "Centro"
            assert launcher.config_manager.get("avatar_zoom") == 100
            assert launcher.config_manager.get("avatar_pan_y") == 50
            assert launcher.config_manager.get("avatar_pan_x") == 50
            assert launcher.config_manager.get("avatar_mirror") is False

    def test_preview_resize_controls_scale_preview_and_clamp_to_stage(self, qtbot):
        """Aumentar/diminuir na pré-visualização altera o tamanho visual real e limita ao espaço disponível do palco."""
        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.SharedAudioManager.acquire"),
            patch("classes.views.launcher.SharedAudioManager.release"),
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            launcher = Launcher()
            qtbot.add_widget(launcher)
            launcher.show()
            qtbot.wait(20)

            launcher.mode_combo.setCurrentText("Círculo")
            launcher.size_input.setText("140")
            w_small, h_small, clamped_small = launcher._get_preview_render_size()
            assert (w_small, h_small) == (140, 140)
            assert clamped_small is False

            # Botão '+' aumenta o tamanho real e visual do preview
            launcher.preview_label.toolbar.btn_plus.click()
            assert launcher.size_input.text() == "160"
            w_med, h_med, clamped_med = launcher._get_preview_render_size()
            assert (w_med, h_med) == (160, 160)
            assert w_med > w_small
            assert clamped_med is False

            # Botão '-' diminui de volta
            launcher.preview_label.toolbar.btn_minus.click()
            assert launcher.size_input.text() == "140"

            # Tamanho maior que o palco fica limitado ao espaço disponível sem estourar a interface
            launcher.size_input.setText("1200")
            w_max, h_max, clamped_max = launcher._get_preview_render_size()
            assert clamped_max is True
            assert w_max <= launcher.preview_label.width()
            assert h_max <= launcher.preview_label.height()
            assert "máx. preview" in launcher.preview_specs_label.text()

    def test_launcher_actions_dialogs_start_pip_and_tray_flows(self, qtbot, tmp_path):
        """Cobre interações de preview, filtros, atalhos, escolha de avatar/cor, start_pip, tray e reset."""
        avatar_src = tmp_path / "src_avatar.png"
        pix = QPixmap(120, 120)
        pix.fill(QColor(60, 160, 100))
        pix.save(str(avatar_src))

        with (
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[(0, "Webcam A"), (1, "Webcam B")],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_cameras",
                return_value=["Webcam A", "Webcam B"],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[(0, "Mic A")],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones",
                return_value=["Mic A"],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.SharedAudioManager.acquire"),
            patch("classes.views.launcher.SharedAudioManager.release"),
            patch("classes.views.launcher.SharedAudioManager.stop_all"),
            patch("classes.views.launcher.PipCameraWidget") as mock_pip_cls,
            patch("classes.views.launcher.AVATAR_DIR", str(tmp_path / "avatars")),
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            mock_hk_cls.return_value.setup_global_hotkeys.return_value = []
            mock_hk_cls.return_value.get_active_hotkeys.return_value = {}

            launcher = Launcher()
            qtbot.add_widget(launcher)
            launcher.show()
            qtbot.wait(20)

            # Preview live interactions: ciclo de formato, borda, câmera, zoom, cor, swatches
            launcher._preview_cycle_format()
            launcher._preview_toggle_border_mode()
            launcher._preview_cycle_camera()
            launcher._preview_adjust_zoom(20)
            launcher._on_color_text_changed("#2ecc71")
            launcher._on_swatch_selected("#5b7cfa")
            launcher._on_color_input_edited()
            launcher._on_size_editing_finished()
            launcher._on_sensitivity_changed(30)
            launcher._on_threshold_changed(15)
            launcher._on_mic_level_changed(0.5)

            # Frame de vídeo e status no preview
            frame_pix = QPixmap(160, 160)
            frame_pix.fill(QColor(120, 80, 200))
            launcher._on_preview_frame_ready(frame_pix.toImage())
            launcher._on_preview_status_changed(False, "Sem sinal")

            # Escolha de avatar e cor via diálogos mockados
            with patch(
                "classes.views.launcher.QFileDialog.getOpenFileNames",
                return_value=([str(avatar_src)], ""),
            ):
                launcher.choose_avatar()
                assert launcher._current_avatar_path().endswith("src_avatar.png")
            launcher._preview_toggle_avatar()

            with patch(
                "classes.views.launcher.QColorDialog.getColor",
                return_value=QColor("#ff5500"),
            ):
                launcher.choose_color()
                assert launcher.color_input.text() == "#ff5500"
                launcher.choose_avatar_color()
                assert launcher.avatar_color_input.text() == "#ff5500"

            # Refresh de dispositivos, filtros e diálogo de atalhos
            launcher.refresh_devices()
            with patch("classes.views.launcher.FilterDialog") as mock_flt:
                mock_flt.return_value.exec.return_value = True
                mock_flt.return_value.get_selected_items.return_value = ["Webcam B"]
                launcher.open_camera_filters()
                mock_flt.return_value.get_selected_items.return_value = []
                launcher.open_mic_filters()

            with patch("classes.views.launcher.HotkeyDialog") as mock_hk_dlg:
                mock_hk_dlg.return_value.exec.return_value = True
                mock_hk_dlg.return_value.get_hotkeys.return_value = {
                    "toggle_avatar": "ctrl+alt+a"
                }
                launcher.open_hotkey_dialog()

            # Iniciar widget (single-cam com ocultar desativado para testar live sync)
            mock_pip = MagicMock()
            mock_pip.cam_index = launcher.cam_combo.currentData()
            mock_pip.mode = "Círculo"
            mock_pip.base_width = 300
            mock_pip.zoom = 100
            mock_pip.pan_x = 50
            mock_pip.pan_y = 50
            mock_pip.mirror_video = True
            mock_pip.border_color = "#5b7cfa"
            mock_pip.border_width = 6.0
            mock_pip.avatar_path = ""
            mock_pip.use_avatar = False
            mock_pip.avatar_zoom = 100
            mock_pip.avatar_pan_x = 50
            mock_pip.avatar_pan_y = 50
            mock_pip.border_mode = "Cor Sólida"
            mock_pip.show_border = True
            mock_pip.is_mic_muted = False
            mock_pip_cls.return_value = mock_pip

            launcher.check_hide_on_start.setChecked(False)
            launcher.start_pip()
            assert mock_pip in launcher.active_pips
            assert launcher.btn_close_pips.isVisible() is True

            # Simula travamento Click-Through: exibe botão de destravar no Launcher e permite destravar
            mock_pip.click_through = True
            launcher.on_pip_click_through_changed(mock_pip)
            assert launcher.btn_unlock_click_through.isVisible() is True
            launcher.unlock_all_click_through()
            mock_pip.toggle_click_through.assert_called_once()
            mock_pip.toggle_click_through.reset_mock()
            mock_pip.click_through = False
            launcher._sync_active_pips_ui()
            assert launcher.btn_unlock_click_through.isHidden() is True

            # Ações rápidas do Tray
            launcher._tray_toggle_visibility()
            launcher._tray_toggle_avatar()
            launcher._tray_toggle_mic()
            launcher._tray_toggle_click_through()
            mock_pip.toggle_visibility.assert_called_once()
            mock_pip.toggle_avatar.assert_called_once()
            mock_pip.toggle_mic.assert_called_once()
            mock_pip.toggle_click_through.assert_called_once()

            # Remoção individual via remove_pip_from_list (sincroniza preview com próxima câmera)
            launcher.remove_pip_from_list(mock_pip)
            assert mock_pip not in launcher.active_pips

            # Re-adiciona e valida close_all_pips pelo Launcher
            launcher.active_pips.append(mock_pip)
            launcher._sync_active_pips_ui()
            assert launcher.btn_close_pips.isVisible() is True
            launcher.close_all_pips()
            mock_pip.close.assert_called_once()
            assert launcher.active_pips == []
            assert launcher.btn_close_pips.isHidden() is True

            with (
                patch("classes.views.launcher.BASE_DIR", str(tmp_path / "reset_base")),
                patch(
                    "classes.views.launcher.ModernMessageDialog.question",
                    return_value=16384,  # QMessageBox.StandardButton.Yes
                ),
                patch("classes.views.launcher.ModernMessageDialog.information"),
                patch("classes.views.launcher.ModernMessageDialog.critical") as mock_crit,
                patch(
                    "classes.views.launcher.QProcess.startDetached", return_value=True
                ) as mock_restart,
                patch("classes.views.launcher.QGuiApplication.quit"),
            ):
                from utils.logger import setup_logging, shutdown_logging

                reset_base = tmp_path / "reset_base"
                reset_logs = reset_base / "logs"
                reset_logs.mkdir(parents=True, exist_ok=True)
                shutdown_logging()
                setup_logging(str(reset_logs))
                launcher.confirm_reset_settings()
                mock_crit.assert_not_called()
                mock_restart.assert_called_once()
                assert not reset_base.exists()

    def test_appearance_presets_opacity_and_avatar_bg_flow(self, qtbot, tmp_path):
        """Valida presets 1-clique, efeitos de aparência, opacidade Click-Through e fundo de avatar."""
        from classes.core.config_manager import ConfigManager

        ConfigManager._instance = None
        av_dir = tmp_path / "avatars"
        bg_dir = tmp_path / "backgrounds"
        av_dir.mkdir()
        bg_dir.mkdir()

        with (
            patch("classes.views.launcher.AVATAR_DIR", str(av_dir)),
            patch("utils.functions.BACKGROUND_DIR", str(bg_dir)),
            patch(
                "classes.views.launcher.DeviceManager.get_cameras_with_indices",
                return_value=[(0, "Cam 0")],
            ),
            patch(
                "classes.views.launcher.DeviceManager.get_microphones_with_indices",
                return_value=[(1, "Mic 1")],
            ),
            patch("classes.views.launcher.HotkeyManager") as mock_hk,
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.AudioAnalyzer"),
            patch("classes.views.pip_widget.CameraWorker"),
            patch("classes.views.pip_widget.SharedAudioManager.acquire", return_value=None),
            patch("classes.views.pip_widget.SharedAudioManager.release"),
        ):
            mock_hk.return_value.signals = ShortcutSignals()
            mock_hk.return_value.get_active_hotkeys.return_value = {}
            launcher = Launcher()
            qtbot.add_widget(launcher)

            # Aplica presets 1-clique
            launcher.apply_appearance_preset("Streamer")
            assert launcher.border_style_combo.currentText() == "Gradiente"
            assert launcher.check_drop_shadow.isChecked() is True
            assert launcher.corner_radius_slider.value() == 22

            launcher.apply_appearance_preset("Discord")
            assert launcher.border_mode_combo.currentText() == "Sinalizador de Áudio"
            assert launcher.check_audio_glow.isChecked() is True

            launcher.apply_appearance_preset("Reunião")
            assert launcher.check_show_border.isChecked() is False

            # Ajusta opacidade e fundo padrão de avatar
            launcher.widget_opacity_slider.setValue(85)
            launcher.ct_opacity_slider.setValue(50)
            launcher.avatar_bg_mode_combo.setCurrentText("Gradiente")
            launcher.save_current_launcher_settings()

            saved = launcher.config_manager.configs
            assert saved["widget_opacity"] == 85
            assert saved["click_through_opacity"] == 50
            assert saved["avatar_bg_mode"] == "Gradiente"

            # Verifica comportamento de opacidade no PipCameraWidget com Click-Through
            pip = PipCameraWidget(
                size_val=240,
                cam_index=0,
                launcher=launcher,
                mode="1:1 (Quadrado)",
                mode_key="Cam 0_1:1 (Quadrado)",
                pos_x=100,
                pos_y=100,
                widget_opacity=85,
                click_through_opacity=50,
                border_style="Gradiente",
                corner_radius=20,
                drop_shadow=True,
                audio_idle_color="#111111",
                audio_active_color="#00ff88",
                audio_glow=True,
                show_mute_badge=True,
            )
            qtbot.add_widget(pip)
            assert pip._target_window_opacity() == pytest.approx(0.85)
            pip.toggle_click_through()
            assert pip.click_through is True
            assert pip._target_window_opacity() == pytest.approx(0.50)

            pip.apply_live_settings(
                {
                    "widget_opacity": 90,
                    "click_through_opacity": 40,
                    "corner_radius": 10,
                    "drop_shadow": False,
                    "border_style": "Sólida",
                    "audio_glow": False,
                    "show_mute_badge": False,
                    "avatar_bg_mode": "Cor Sólida",
                    "avatar_bg_color": "#223344",
                }
            )
            assert pip.widget_opacity == 90
            assert pip.click_through_opacity == 40
            assert pip.corner_radius == 10
            assert pip.border_style == "Sólida"
            assert pip._target_window_opacity() == pytest.approx(0.40)

            # Ajustes de imagem OpenCV e reset no Launcher
            launcher.video_filter_combo.setCurrentText("Quente")
            launcher.brightness_slider.setValue(20)
            launcher.contrast_slider.setValue(120)
            launcher.saturation_slider.setValue(80)
            pip.apply_live_settings(launcher._collect_live_settings())
            assert pip.video_filter == "Quente"
            assert pip.video_brightness == 20
            assert pip.video_contrast == 120
            assert pip.video_saturation == 80

            launcher._reset_image_adjustments()
            assert launcher.video_filter_combo.currentText() == "Natural"
            assert launcher.brightness_slider.value() == 0
            assert launcher.contrast_slider.value() == 100
            assert launcher.saturation_slider.value() == 100

            # Fundo virtual da webcam (IA + Chroma Key) e live sync no widget
            launcher.vbg_mode_combo.setCurrentText("Desfoque (Blur)")
            launcher.vbg_engine_combo.setCurrentText("Chroma Key")
            launcher.vbg_blur_slider.setValue(31)
            launcher.vbg_chroma_tol_slider.setValue(55)
            pip.apply_live_settings(launcher._collect_live_settings())
            assert pip.virtual_bg_mode == "Desfoque (Blur)"
            assert pip.virtual_bg_engine == "Chroma Key"
            assert pip.virtual_bg_blur == 31
            assert pip.virtual_bg_chroma_tolerance == 55

            # Dropdown de avatar no preview não limpa o modelo ao selecionar avatar existente
            img1 = tmp_path / "p1.png"
            img2 = tmp_path / "p2.png"
            p_tmp = QPixmap(64, 64)
            p_tmp.fill(QColor("#ef4444"))
            p_tmp.save(str(img1))
            p_tmp.fill(QColor("#3b82f6"))
            p_tmp.save(str(img2))
            launcher._import_avatar_files([str(img1), str(img2)])
            assert launcher.preview_avatar_combo.count() == 2
            assert launcher.check_use_avatar._knob_pos == 1.0
            with patch.object(
                launcher.preview_avatar_combo,
                "clear",
                wraps=launcher.preview_avatar_combo.clear,
            ) as mock_clear:
                launcher._on_preview_avatar_combo_activated(0)
                mock_clear.assert_not_called()
            assert launcher.preview_avatar_combo.currentIndex() == 0
            pip.close()
