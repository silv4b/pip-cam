import io
import json
import urllib.error
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtGui import QColor, QContextMenuEvent, QImage, QPainter, QPixmap

import utils.functions as uf
from classes.core.audio_analyzer import SharedAudioManager
from classes.core.avatar_manager import AvatarManager
from classes.core.camera_worker import CameraWorker
from classes.core.config_manager import ConfigManager
from classes.core.face_tracker import FaceTracker
from classes.core.update_checker import (
    UpdateCheckerWorker,
    fetch_latest_release,
    is_newer_version,
    parse_version,
)
from classes.core.video_processor import (
    BORDER_STYLE_GRADIENT,
    MODE_CUSTOM_MASK,
    MODE_HEXAGON,
    MODE_SQUIRCLE,
    create_brb_image,
    create_masked_pixmap,
    process_frame,
    rotate_frame,
)
from classes.shortcut_signals import ShortcutSignals
from classes.ui.system_tray import SystemTrayIcon
from classes.views.launcher import Launcher
from classes.views.pip_widget import PipCameraWidget


@pytest.fixture(autouse=True)
def reset_singletons():
    ConfigManager._instance = None
    SharedAudioManager.stop_all()
    yield
    SharedAudioManager.stop_all()
    ConfigManager._instance = None


def _make_png(path, color: QColor, size: int = 120):
    pix = QPixmap(size, size)
    pix.fill(color)
    pix.save(str(path))
    return str(path)


def _make_alpha_circle_mask(path, size: int = 120):
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setBrush(QColor("#FFFFFF"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(20, 20, size - 40, size - 40)
    painter.end()
    pix.save(str(path))
    return str(path)


def _make_pip_widget(qtbot, tmp_path, **kwargs):
    cfg = tmp_path / "pip_config.json"
    img = _make_png(tmp_path / "av.png", QColor(90, 120, 240))
    launcher_mock = MagicMock()
    launcher_mock.shortcut_manager = ShortcutSignals()
    launcher_mock.active_pips = []

    with (
        patch.object(uf, "BASE_DIR", str(tmp_path)),
        patch.object(uf, "CONFIG_FILE", str(cfg)),
        patch("classes.views.pip_widget.CameraWorker") as mock_cw_cls,
        patch.object(
            SharedAudioManager, "acquire", return_value=None
        ),
    ):
        mock_cw = MagicMock()
        mock_cw_cls.return_value = mock_cw
        defaults = {
            "size_val": 260,
            "cam_index": 0,
            "launcher": launcher_mock,
            "mode": "Círculo",
            "mode_key": "Cam_Círculo",
            "pos_x": 100,
            "pos_y": 100,
            "avatar_path": img,
            "use_avatar_default": False,
        }
        defaults.update(kwargs)
        widget = PipCameraWidget(**defaults)
        qtbot.add_widget(widget)
        widget._initializing = False
        return widget, mock_cw, launcher_mock


# ==========================================
# Etapa 1: Atualizações, Cantos, Presets no Tray/Menu e PNGTuber
# ==========================================


class TestStage1Features:
    def test_update_checker_version_parsing_fetch_and_worker(self, qtbot):
        assert parse_version("v2.1.3") == (2, 1, 3)
        assert parse_version("2.0.0-beta.1") == (2, 0, 0)
        assert parse_version("") == (0,)
        assert is_newer_version("v2.1.0", "2.0.0") is True
        assert is_newer_version("v2.0.0", "2.0.0") is False
        assert is_newer_version("v1.9.9", "2.0.0") is False

        # Mock resposta HTTP válida
        payload = json.dumps(
            {
                "tag_name": "v2.2.0",
                "html_url": "https://github.com/silv4b/pip-cam/releases/tag/v2.2.0",
                "body": "Novidades",
            }
        ).encode("utf-8")

        class _FakeResp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with patch("urllib.request.urlopen", return_value=_FakeResp(payload)):
            info = fetch_latest_release()
            assert info is not None
            assert info["version"] == "v2.2.0"
            assert "v2.2.0" in info["url"]

        # Mock erro de rede -> None seguro
        with patch(
            "urllib.request.urlopen", side_effect=urllib.error.URLError("offline")
        ):
            assert fetch_latest_release() is None

        # Worker emitindo update_available
        seen_avail = []
        seen_done = []
        with patch(
            "classes.core.update_checker.fetch_latest_release",
            return_value={
                "version": "v2.5.0",
                "url": "https://example.com/v2.5.0",
                "notes": "Notas",
            },
        ):
            worker = UpdateCheckerWorker(current_version="2.0.0")
            worker.update_available.connect(lambda v, u, n: seen_avail.append((v, u)))
            worker.check_finished.connect(lambda h, m: seen_done.append((h, m)))
            worker.run()
        assert seen_avail == [("v2.5.0", "https://example.com/v2.5.0")]
        assert seen_done[0][0] is True

        # Worker quando já atualizado
        seen_done.clear()
        with patch(
            "classes.core.update_checker.fetch_latest_release",
            return_value={
                "version": "v2.0.0",
                "url": "https://example.com/v2.0.0",
                "notes": "",
            },
        ):
            worker2 = UpdateCheckerWorker(current_version="2.0.0")
            worker2.check_finished.connect(lambda h, m: seen_done.append((h, m)))
            worker2.run()
        assert seen_done[0][0] is False

    def test_corner_teleport_helpers_and_pip_widget(self, qtbot, tmp_path):
        screen = MagicMock()
        screen.geometry.return_value = QRect(0, 0, 1920, 1080)
        screen.availableGeometry.return_value = QRect(0, 0, 1920, 1040)

        assert uf.get_screen_corner_pos(
            500, 500, 300, 300, "top_left", margin=12, screens=[screen]
        ) == (12, 12)
        assert uf.get_screen_corner_pos(
            500, 500, 300, 300, "top_right", margin=12, screens=[screen]
        ) == (1608, 12)
        assert uf.get_screen_corner_pos(
            500, 500, 300, 300, "bottom_right", margin=12, screens=[screen]
        ) == (1608, 728)
        assert uf.get_screen_corner_pos(
            500, 500, 300, 300, "bottom_left", margin=12, screens=[screen]
        ) == (12, 728)

        # Ciclo horário a partir do superior esquerdo -> superior direito
        corner, nx, ny = uf.get_next_corner_pos(
            12, 12, 300, 300, margin=12, screens=[screen]
        )
        assert (corner, nx, ny) == ("top_right", 1608, 12)

        with patch("PyQt6.QtGui.QGuiApplication.screens", return_value=[screen]):
            widget, _, _ = _make_pip_widget(
                qtbot, tmp_path, size_val=300, snap_to_edges=True
            )
            widget.move_to_corner("bottom_right")
            assert (widget.x(), widget.y()) == (1608, 728)
            next_c = widget.cycle_corner()
            assert next_c == "bottom_left"
            assert (widget.x(), widget.y()) == (12, 728)

    def test_system_tray_widget_presets_submenu(self, qtbot, tmp_path):
        icon_file = _make_png(tmp_path / "icon.png", QColor(90, 120, 240), size=32)
        tray = SystemTrayIcon(icon_file)
        assert len(tray.widgets_menu.actions()) == 1
        assert tray.widgets_menu.actions()[0].isEnabled() is False

        picked = []
        tray.widget_preset_requested.connect(picked.append)
        tray.update_widget_presets(
            [{"id": "w1", "name": "Live"}, {"id": "w2", "name": "Reunião"}],
            selected_id="w2",
        )
        acts = tray.widgets_menu.actions()
        assert len(acts) == 2
        assert acts[0].isChecked() is False
        assert acts[1].isChecked() is True
        acts[0].trigger()
        assert picked == ["w1"]

    def test_pngtuber_talking_image_and_bounce(self, qtbot, tmp_path):
        av_dir = tmp_path / "avatars"
        idle_src = _make_png(tmp_path / "idle.png", QColor(40, 80, 200))
        talk_src = _make_png(tmp_path / "talk.png", QColor(240, 80, 60))

        configs: dict = {"avatars": [], "selected_avatar_id": ""}
        entry = AvatarManager.add_avatar(configs, idle_src, avatar_dir=str(av_dir))
        assert entry is not None

        copied_talk = AvatarManager.import_talking_image(
            configs, entry["id"], talk_src, avatar_dir=str(av_dir)
        )
        assert copied_talk != ""
        assert configs["avatar_talking_path"] == copied_talk

        widget, _, _ = _make_pip_widget(
            qtbot,
            tmp_path,
            avatar_path=entry["path"],
            avatar_talking_path=copied_talk,
            avatar_pngtuber_bounce=True,
            use_avatar_default=True,
            border_mode="Sinalizador de Áudio",
        )
        assert widget.avatar_talking_pixmap is not None
        assert widget._is_pngtuber_talking() is False

        # Ao falar acima do threshold, alterna para imagem talking
        widget._on_audio_level_changed(0.5)
        assert widget._is_pngtuber_talking() is True
        assert widget._current_avatar_source_pixmap() is widget.avatar_talking_pixmap

        # Ao mutar, volta para imagem em silêncio
        widget.toggle_mic()
        assert widget._is_pngtuber_talking() is False
        assert widget._current_avatar_source_pixmap() is widget.avatar_pixmap

        # Remoção do avatar apaga também a imagem talking gerenciada
        assert AvatarManager.remove_avatar(
            configs, entry["id"], avatar_dir=str(av_dir)
        )


# ==========================================
# Etapa 2: Auto-Framing, Rotação, Freeze/BRB e Captura
# ==========================================


class TestStage2Features:
    def test_face_tracker_ema_deadzone_and_reset(self):
        tracker = FaceTracker(detect_every=1, smoothing=0.5, deadzone=1.0)
        fake_cascade = MagicMock()
        # Rosto localizado à direita (x=180..220 numa largura 240 -> ~83%)
        fake_cascade.detectMultiScale.return_value = [(180, 40, 40, 40)]
        tracker._cascade = fake_cascade
        tracker._cascade_loaded = True

        frame = np.zeros((180, 240, 3), dtype=np.uint8)
        px, py = tracker.update(frame, 50, 50)
        assert px > 70
        assert py < 45

        # Reset restaura estado inicial
        tracker.reset(50, 50)
        assert tracker._has_fix is False
        # Frame vazio retorna fallback
        assert tracker.update(None, 42, 33) == (42, 33)

    def test_camera_rotation_and_worker_params(self, qtbot, tmp_path):
        rect = np.zeros((40, 80, 3), dtype=np.uint8)
        r90 = rotate_frame(rect, 90)
        assert r90.shape[:2] == (80, 40)
        r180 = rotate_frame(rect, 180)
        assert r180.shape[:2] == (40, 80)
        r270 = rotate_frame(rect, 270)
        assert r270.shape[:2] == (80, 40)

        qimg = process_frame(rect, 100, 50, 50, 120, 120, rotation=90)
        assert qimg is not None and qimg.width() == 120 and qimg.height() == 120

        cw = CameraWorker(cam_index=-1, rotation=90, auto_framing=True)
        assert cw._rotation == 90
        assert cw._auto_framing is True
        cw.update_params(rotation=180, auto_framing=False)
        assert cw._rotation == 180
        assert cw._auto_framing is False

        widget, mock_cw, _ = _make_pip_widget(qtbot, tmp_path)
        widget.rotate_camera()
        assert widget.camera_rotation == 90
        widget.toggle_auto_framing()
        assert widget.auto_framing is True
        assert mock_cw.update_params.called

    def test_freeze_frame_and_brb_mode(self, qtbot, tmp_path):
        base_img = QImage(200, 200, QImage.Format.Format_RGB888)
        base_img.fill(QColor("#336699"))
        brb_with_img = create_brb_image(base_img, 200, 200, "Volto já")
        assert not brb_with_img.isNull() and brb_with_img.width() == 200
        brb_empty = create_brb_image(None, 200, 200, "Pausa")
        assert not brb_empty.isNull()

        widget, _, _ = _make_pip_widget(
            qtbot, tmp_path, freeze_brb_mode=True, freeze_brb_text="Em breve"
        )
        widget.show()
        qtbot.wait(20)
        widget._last_video_image = base_img

        # Congela em modo BRB
        widget.toggle_freeze()
        assert widget.is_frozen is True
        frozen_pix = widget._current_pixmap
        assert frozen_pix is not None and not frozen_pix.isNull()

        # Novo frame ao vivo é ignorado visualmente enquanto congelado
        other_img = QImage(200, 200, QImage.Format.Format_RGB888)
        other_img.fill(QColor("#FF0000"))
        widget._on_frame_ready(other_img)
        assert widget._current_pixmap is frozen_pix

        # Descongela -> volta a renderizar o último frame vivo
        widget.toggle_freeze()
        assert widget.is_frozen is False

    def test_exclude_from_capture_win32_helper_and_widget(self, qtbot, tmp_path):
        mock_u32 = MagicMock()
        mock_u32.SetWindowDisplayAffinity.return_value = 1
        with (
            patch.object(uf, "IS_WINDOWS", True),
            patch("ctypes.windll", create=True) as mock_windll,
        ):
            mock_windll.user32 = mock_u32
            assert uf.set_window_exclude_from_capture(12345, True) is True
            mock_u32.SetWindowDisplayAffinity.assert_called_with(12345, 0x11)
            assert uf.set_window_exclude_from_capture(12345, False) is True
            mock_u32.SetWindowDisplayAffinity.assert_called_with(12345, 0x00)

        with patch.object(uf, "IS_WINDOWS", False):
            assert uf.set_window_exclude_from_capture(12345, True) is False

        with patch(
            "classes.views.pip_widget.set_window_exclude_from_capture",
            return_value=True,
        ) as mock_excl:
            widget, _, _ = _make_pip_widget(qtbot, tmp_path)
            widget.toggle_exclude_from_capture()
            assert widget.exclude_from_capture is True
            if uf.IS_WINDOWS:
                mock_excl.assert_called()


# ==========================================
# Etapa 3: Pulso de Áudio, Gradiente Animado, Lower-Third e Formas/Máscaras
# ==========================================


class TestStage3Features:
    def test_squircle_hexagon_and_custom_png_mask(self, qtbot, tmp_path):
        src = QImage(160, 160, QImage.Format.Format_RGB888)
        src.fill(QColor("#5B7CFA"))

        sq = create_masked_pixmap(src, 160, 160, MODE_SQUIRCLE, "#FFFFFF")
        assert not sq.isNull()
        assert sq.toImage().pixelColor(80, 80).alpha() == 255
        assert sq.toImage().pixelColor(0, 0).alpha() == 0

        hx = create_masked_pixmap(src, 160, 160, MODE_HEXAGON, "#FFFFFF")
        assert not hx.isNull()
        assert hx.toImage().pixelColor(80, 80).alpha() == 255
        assert hx.toImage().pixelColor(0, 0).alpha() == 0

        # Máscara PNG personalizada (círculo opaco no centro, cantos transparentes)
        mask_path = _make_alpha_circle_mask(tmp_path / "mask.png", size=120)
        copied_mask = AvatarManager.import_custom_mask(
            mask_path, mask_dir=str(tmp_path / "masks")
        )
        assert copied_mask != ""
        mask_pix = QPixmap(copied_mask)
        cm = create_masked_pixmap(
            src,
            160,
            160,
            MODE_CUSTOM_MASK,
            "#FFFFFF",
            custom_mask_pixmap=mask_pix,
        )
        assert not cm.isNull()
        assert cm.toImage().pixelColor(80, 80).alpha() == 255
        assert cm.toImage().pixelColor(2, 2).alpha() == 0

        # Sem máscara configurada, toggle_format pula 'Máscara Personalizada'
        widget, _, _ = _make_pip_widget(qtbot, tmp_path, mode="9:16 (Vertical)")
        widget.toggle_format()
        assert widget.mode == "Círculo"

        # Com máscara configurada, toggle_format inclui 'Máscara Personalizada'
        widget.apply_live_settings({"custom_mask_path": copied_mask})
        widget.set_format("9:16 (Vertical)")
        widget.toggle_format()
        assert widget.mode == MODE_CUSTOM_MASK

    def test_proportional_audio_pulse_animated_gradient_and_lower_third(
        self, qtbot, tmp_path
    ):
        src = QImage(240, 240, QImage.Format.Format_RGB888)
        src.fill(QColor("#223344"))

        pix = create_masked_pixmap(
            src,
            240,
            240,
            "1:1 (Quadrado)",
            "#2ecc71",
            border_width=6.0,
            glow_color="#2ecc71",
            audio_pulse=0.85,
            lower_third_enabled=True,
            lower_third_title="Bruno Silva",
            lower_third_subtitle="@pipcam",
            lower_third_color="#0F1117",
        )
        assert not pix.isNull()

        widget, _, _ = _make_pip_widget(
            qtbot,
            tmp_path,
            border_mode="Sinalizador de Áudio",
            audio_reactive_pulse=True,
            lower_third_enabled=True,
            lower_third_title="Bruno",
            lower_third_subtitle="@pipcam",
        )
        widget._on_audio_level_changed(0.25)
        assert widget._effective_audio_pulse() > 0.0

        # Gradiente animado
        widget.apply_live_settings(
            {
                "border_mode": "Cor Sólida",
                "border_style": BORDER_STYLE_GRADIENT,
                "border_gradient_animate": True,
                "border_gradient_speed": 5,
            }
        )
        widget.show()
        qtbot.wait(20)
        assert widget._grad_timer.isActive() is True
        angle_before = widget._animated_gradient_angle
        widget._on_gradient_tick()
        assert widget._animated_gradient_angle != angle_before

        # Menu de contexto inclui novos submenus sem erro
        with patch("classes.views.pip_widget.SmoothMenu.exec"):
            ev_ctx = QContextMenuEvent(
                QContextMenuEvent.Reason.Mouse, QPoint(20, 20), QPoint(120, 120)
            )
            widget.contextMenuEvent(ev_ctx)

    def test_launcher_all_stages_controls_presets_and_updates(self, qtbot, tmp_path):
        cfg = tmp_path / "pip_config.json"
        av_dir = tmp_path / "avatars"
        thumb_dir = tmp_path / "thumbs"
        mask_src = _make_alpha_circle_mask(tmp_path / "custom_mask.png")

        with (
            patch.object(uf, "BASE_DIR", str(tmp_path)),
            patch.object(uf, "CONFIG_FILE", str(cfg)),
            patch.object(uf, "AVATAR_DIR", str(av_dir)),
            patch.object(uf, "WIDGET_THUMB_DIR", str(thumb_dir)),
            patch.object(uf, "CUSTOM_MASK_DIR", str(tmp_path / "masks")),
            patch(
                "classes.core.device_manager.DeviceManager.get_cameras_with_indices",
                return_value=[(0, "Cam Principal")],
            ),
            patch(
                "classes.core.device_manager.DeviceManager.get_microphones_with_indices",
                return_value=[(0, "Mic Principal")],
            ),
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            launcher = Launcher()
            qtbot.add_widget(launcher)

            # Configura controles das Etapas 2 e 3
            launcher.rotation_combo.setCurrentIndex(
                launcher.rotation_combo.findData(90)
            )
            launcher.check_auto_framing.setChecked(True)
            launcher.check_freeze_brb_mode.setChecked(True)
            launcher.freeze_brb_text_input.setText("Já volto")
            launcher.check_exclude_capture.setChecked(True)
            launcher.border_style_combo.setCurrentText(BORDER_STYLE_GRADIENT)
            launcher.check_border_grad_animate.setChecked(True)
            launcher.grad_speed_slider.setValue(6)
            launcher.check_audio_reactive_pulse.setChecked(True)
            launcher.check_lower_third.setChecked(True)
            launcher.lower_third_title_input.setText("Bruno")
            launcher.lower_third_subtitle_input.setText("@silv4b")
            launcher._custom_mask_path = AvatarManager.import_custom_mask(
                mask_src, mask_dir=str(tmp_path / "masks")
            )

            w1 = launcher.save_current_widget_as_new(name="Studio Pro")
            assert w1 is not None
            assert w1["settings"]["camera_rotation"] == 90
            assert w1["settings"]["auto_framing"] is True
            assert w1["settings"]["freeze_brb_mode"] is True
            assert w1["settings"]["freeze_brb_text"] == "Já volto"
            assert w1["settings"]["exclude_from_capture"] is True
            assert w1["settings"]["border_gradient_animate"] is True
            assert w1["settings"]["border_gradient_speed"] == 6
            assert w1["settings"]["audio_reactive_pulse"] is True
            assert w1["settings"]["lower_third_enabled"] is True
            assert w1["settings"]["lower_third_title"] == "Bruno"

            # Salva segundo preset e testa ciclo rápido cycle_next_widget_preset
            launcher.check_auto_framing.setChecked(False)
            w2 = launcher.save_current_widget_as_new(name="Simples")
            assert w2 is not None
            assert launcher._selected_widget_id == w2["id"]

            cycled_id = launcher.cycle_next_widget_preset()
            assert cycled_id == w1["id"]
            assert launcher.check_auto_framing.isChecked() is True
            assert launcher.lower_third_title_input.text() == "Bruno"

            # Atualizações: callback de versão nova mostra botão de download
            launcher._on_update_available("v2.3.0", "https://example.com/rel", "Notas")
            assert "v2.3.0" in launcher.lbl_update_status.text()
            assert launcher.btn_open_release.isHidden() is False


class TestUXPolishRegressions:
    def test_corner_teleport_reanchors_on_resize_and_format_change(
        self, qtbot, tmp_path
    ):
        """Após teleporte para um canto, redimensionar ou trocar formato mantém o widget ancorado naquele canto."""
        from PyQt6.QtCore import QPointF
        from PyQt6.QtGui import QMouseEvent

        screen = MagicMock()
        screen.geometry.return_value = QRect(0, 0, 1920, 1080)
        screen.availableGeometry.return_value = QRect(0, 0, 1920, 1040)

        with patch("PyQt6.QtGui.QGuiApplication.screens", return_value=[screen]):
            widget, _, _ = _make_pip_widget(
                qtbot, tmp_path, size_val=300, snap_to_edges=True
            )
            widget.move_to_corner("bottom_right")
            assert (widget.x(), widget.y()) == (1608, 728)
            assert widget._pinned_corner == "bottom_right"

            # Diminuir tamanho reajusta para continuar no canto inferior direito
            widget.resize_widget(-100)
            assert (widget.curr_w, widget.curr_h) == (200, 200)
            assert (widget.x(), widget.y()) == (1708, 828)

            # Trocar formato para 16:9 reajusta para continuar no canto inferior direito
            widget.set_format("16:9 (Widescreen)")
            assert widget.x() + widget.curr_w == 1920 - 12
            assert widget.y() + widget.curr_h == 1040 - 12

            # Arrastar manualmente desvincula do canto teleportado
            widget.old_pos = QPoint(500, 500)
            move_ev = QMouseEvent(
                QMouseEvent.Type.MouseMove,
                QPointF(10, 10),
                QPointF(520, 520),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            widget.mouseMoveEvent(move_ev)
            assert widget._pinned_corner is None

    def test_frozen_frame_does_not_deform_on_format_change(self, qtbot):
        """Frame congelado mantém proporção via center-crop ao mudar formato (sem esticar/achatar)."""
        # Frame 300x150 (2:1): faixa central vermelha de 60px (x=120..180), laterais azuis
        img = QImage(300, 150, QImage.Format.Format_RGB888)
        img.fill(QColor(0, 0, 255))
        painter = QPainter(img)
        painter.fillRect(120, 0, 60, 150, QColor(255, 0, 0))
        painter.end()

        # Renderiza em 150x300 (1:2): com KeepAspectRatioByExpanding (2x), faixa vermelha vira 120px
        # (preenchendo x=15..135); com IgnoreAspectRatio viraria apenas 30px (x=60..90 -> x=35 seria azul)
        pix = create_masked_pixmap(
            img, 150, 300, "1:1 (Quadrado)", "#FFFFFF", show_border=False
        )
        out_img = pix.toImage()
        # Pixel em x=35, y=150 deve ser vermelho (preservou proporção sem achatar)
        c = out_img.pixelColor(35, 150)
        assert c.red() > 200 and c.blue() < 50

    def test_launcher_animated_gif_preview_glow_pad_and_reset_order(
        self, qtbot, tmp_path
    ):
        """Valida GIF animado no preview, tamanho estável com Glow e botão de redefinição no fim do card."""
        from PyQt6.QtGui import QMovie

        # GIF89a mínimo válido de 2 frames (1x1 px)
        gif_bytes = bytes(
            [
                0x47, 0x49, 0x46, 0x38, 0x39, 0x61, 0x01, 0x00, 0x01, 0x00,
                0x80, 0x00, 0x00, 0xFF, 0x00, 0x00, 0x00, 0xFF, 0x00, 0x21,
                0xFF, 0x0B, 0x4E, 0x45, 0x54, 0x53, 0x43, 0x41, 0x50, 0x45,
                0x32, 0x2E, 0x30, 0x03, 0x01, 0x00, 0x00, 0x00, 0x21, 0xF9,
                0x04, 0x00, 0x05, 0x00, 0x00, 0x00, 0x2C, 0x00, 0x00, 0x00,
                0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x02, 0x02, 0x44, 0x01,
                0x00, 0x21, 0xF9, 0x04, 0x00, 0x05, 0x00, 0x00, 0x00, 0x2C,
                0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0x02,
                0x02, 0x4C, 0x01, 0x00, 0x3B,
            ]
        )
        gif_path = tmp_path / "anim.gif"
        gif_path.write_bytes(gif_bytes)

        cfg = tmp_path / "pip_config.json"
        av_dir = tmp_path / "avatars"
        thumb_dir = tmp_path / "thumbs"

        with (
            patch.object(uf, "BASE_DIR", str(tmp_path)),
            patch.object(uf, "CONFIG_FILE", str(cfg)),
            patch.object(uf, "AVATAR_DIR", str(av_dir)),
            patch.object(uf, "WIDGET_THUMB_DIR", str(thumb_dir)),
            patch(
                "classes.core.device_manager.DeviceManager.get_cameras_with_indices",
                return_value=[(0, "Cam Principal")],
            ),
            patch(
                "classes.core.device_manager.DeviceManager.get_microphones_with_indices",
                return_value=[(0, "Mic Principal")],
            ),
            patch("classes.views.launcher.CameraWorker"),
            patch("classes.views.launcher.HotkeyManager") as mock_hk_cls,
        ):
            mock_hk_cls.return_value.signals = ShortcutSignals()
            launcher = Launcher()
            qtbot.add_widget(launcher)

            # 1. GIF animado inicia QMovie no preview quando em modo Avatar visível
            launcher._import_avatar_files([str(gif_path)])
            launcher.btn_preview_avatar.setChecked(True)
            launcher.show()
            qtbot.wait(20)
            assert launcher._cached_avatar_movie is not None
            assert launcher._cached_avatar_movie.state() == QMovie.MovieState.Running
            launcher.hide()
            assert launcher._cached_avatar_movie.state() != QMovie.MovieState.Running

            # 2. Marcar/desmarcar Glow não altera _reserve_preview_effect_pad
            launcher.border_mode_combo.setCurrentText("Sinalizador de Áudio")
            launcher.check_drop_shadow.setChecked(False)
            launcher.check_audio_glow.setChecked(False)
            pad_off = launcher._reserve_preview_effect_pad()
            launcher.check_audio_glow.setChecked(True)
            pad_on = launcher._reserve_preview_effect_pad()
            assert pad_off is True and pad_on is True

            # 3. Botão de redefinição de enquadramento é o último item do card
            crop_card = launcher.btn_reset_framing.parentWidget()
            assert crop_card is not None
            card_lay = crop_card.layout()
            assert card_lay is not None
            last_item = card_lay.itemAt(card_lay.count() - 1)
            assert last_item is not None and last_item.widget() is launcher.btn_reset_framing
