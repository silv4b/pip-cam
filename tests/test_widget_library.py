import os
from unittest.mock import patch

import pytest
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QMouseEvent, QPixmap

import utils.functions as uf
from classes.core.audio_analyzer import SharedAudioManager
from classes.core.avatar_manager import (
    AVATAR_BORDER_MODE_AUDIO,
    AVATAR_BORDER_MODE_SOLID,
)
from classes.core.config_manager import ConfigManager
from classes.core.video_processor import BORDER_STYLE_GRADIENT, BORDER_STYLE_SOLID
from classes.core.widget_manager import (
    WidgetManager,
    normalize_widget,
    normalize_widget_settings,
)
from classes.shortcut_signals import ShortcutSignals
from classes.ui.widget_library_widgets import (
    WidgetGalleryWidget,
    WidgetNameDialog,
    WidgetTileWidget,
)
from classes.views.launcher import Launcher


@pytest.fixture(autouse=True)
def reset_singletons():
    ConfigManager._instance = None
    SharedAudioManager.stop_all()
    yield
    SharedAudioManager.stop_all()
    ConfigManager._instance = None


def _make_pixmap(color: QColor | None = None) -> QPixmap:
    pix = QPixmap(120, 120)
    pix.fill(color if color is not None else QColor(91, 124, 250))
    return pix


class TestWidgetManager:
    def test_normalize_settings_clamps_and_defaults(self):
        norm = normalize_widget_settings(
            {
                "mode": "Inválido",
                "size": 9999,
                "zoom": 40,
                "pan_x": -10,
                "pan_y": 250,
                "border_width": 99,
                "border_color": "  #FF00AA ",
                "corner_radius": -5,
                "widget_opacity": 10,
                "video_brightness": 100,
                "video_contrast": 10,
                "video_saturation": 500,
            }
        )
        assert norm["mode"] == "Círculo"
        assert norm["size"] == 2000
        assert norm["zoom"] == 100
        assert norm["pan_x"] == 0
        assert norm["pan_y"] == 100
        assert norm["border_width"] == 14
        assert norm["border_color"] == "#ff00aa"
        assert norm["corner_radius"] == 0
        assert norm["widget_opacity"] == 30
        assert norm["video_brightness"] == 50
        assert norm["video_contrast"] == 50
        assert norm["video_saturation"] == 200

    def test_settings_equal_ignores_avatar_details_when_camera_mode(self):
        a = normalize_widget_settings(
            {"use_avatar": False, "avatar_zoom": 100, "border_color": "#5B7CFA"}
        )
        b = normalize_widget_settings(
            {"use_avatar": False, "avatar_zoom": 250, "border_color": "#5b7cfa"}
        )
        assert WidgetManager.settings_equal(a, b) is True

        c = normalize_widget_settings({"use_avatar": False, "border_color": "#2ecc71"})
        assert WidgetManager.settings_equal(a, c) is False

        # Com ignore_keys explícito
        d = normalize_widget_settings({"use_avatar": False, "camera_name": "Outra Cam"})
        assert WidgetManager.settings_equal(a, d, ignore_keys={"camera_name"}) is True

    def test_add_update_duplicate_remove_and_thumbnail_lifecycle(self, tmp_path):
        thumb_dir = tmp_path / "thumbs"
        configs = {"widget_presets": [], "selected_widget_id": ""}

        s1 = normalize_widget_settings(
            {"mode": "16:9 (Widescreen)", "size": 360, "border_color": "#f43f5e"}
        )
        w1 = WidgetManager.add_widget(
            configs,
            "Live Stream",
            s1,
            thumbnail_pixmap=_make_pixmap(QColor(244, 63, 94)),
            thumb_dir=str(thumb_dir),
        )
        assert configs["selected_widget_id"] == w1["id"]
        assert os.path.isfile(w1["thumbnail"])
        assert len(WidgetManager.get_widgets(configs)) == 1

        # Suggest name gera nome único
        assert WidgetManager.suggest_name(configs, s1) == "Widget 16:9"

        # Update in-place
        s1_mod = dict(s1, size=420, border_color="#2ecc71")
        updated = WidgetManager.update_widget(
            configs,
            w1["id"],
            name="Live Atualizada",
            settings=s1_mod,
            thumbnail_pixmap=_make_pixmap(QColor(46, 204, 113)),
            thumb_dir=str(thumb_dir),
        )
        assert updated is not None
        assert updated["name"] == "Live Atualizada"
        assert updated["settings"]["size"] == 420
        assert updated["settings"]["border_color"] == "#2ecc71"

        # Duplicate cria cópia independente com própria miniatura
        dup = WidgetManager.duplicate_widget(
            configs, w1["id"], thumb_dir=str(thumb_dir)
        )
        assert dup is not None
        assert dup["id"] != w1["id"]
        assert dup["name"] == "Live Atualizada (Cópia)"
        assert dup["thumbnail"] != w1["thumbnail"]
        assert os.path.isfile(dup["thumbnail"])

        # Remove apaga miniatura gerenciada e limpa seleção quando ativo
        dup_thumb = dup["thumbnail"]
        assert (
            WidgetManager.remove_widget(configs, dup["id"], thumb_dir=str(thumb_dir))
            is True
        )
        assert not os.path.exists(dup_thumb)
        assert configs["selected_widget_id"] == ""
        assert os.path.isfile(w1["thumbnail"])
        assert (
            WidgetManager.remove_widget(
                configs, "inexistente", thumb_dir=str(thumb_dir)
            )
            is False
        )

    def test_sync_configs_deduplicates_ids_and_validates_selection(self):
        configs = {
            "widget_presets": [
                {"id": "dup", "name": "A", "settings": {}},
                {"id": "dup", "name": "B", "settings": {}},
                "invalido",
            ],
            "selected_widget_id": "nao_existe",
        }
        assert WidgetManager.sync_configs(configs) is True
        widgets = configs["widget_presets"]
        assert len(widgets) == 2
        assert widgets[0]["id"] != widgets[1]["id"]
        assert configs["selected_widget_id"] == ""


class TestWidgetLibraryUI:
    def test_gallery_empty_populate_select_dirty_and_remove(self, qtbot, tmp_path):
        gallery = WidgetGalleryWidget()
        qtbot.add_widget(gallery)
        gallery.resize(420, 220)
        gallery.show()

        assert gallery.tile_count() == 0
        assert gallery._empty_zone.isVisible() is True

        with qtbot.wait_signal(gallery.save_current_clicked):
            press = QMouseEvent(
                QMouseEvent.Type.MouseButtonPress,
                QPointF(20, 20),
                QPointF(20, 20),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            gallery._empty_zone.mousePressEvent(press)

        thumb_file = tmp_path / "w1.png"
        _make_pixmap(QColor(91, 124, 250)).save(str(thumb_file))

        w1 = normalize_widget(
            {
                "id": "w1",
                "name": "Reunião",
                "thumbnail": str(thumb_file),
                "settings": {"mode": "Círculo", "size": 300},
            }
        )
        w2 = normalize_widget(
            {
                "id": "w2",
                "name": "Avatar Live",
                "thumbnail": "",
                "settings": {
                    "mode": "16:9 (Widescreen)",
                    "size": 380,
                    "use_avatar": True,
                    "border_style": BORDER_STYLE_GRADIENT,
                },
            }
        )

        gallery.set_widgets([w1, w2], "w1", dirty_id="w1")
        assert gallery.tile_count() == 2
        assert gallery._empty_zone.isHidden() is True

        tile1 = gallery.get_tile("w1")
        tile2 = gallery.get_tile("w2")
        assert isinstance(tile1, WidgetTileWidget)
        assert isinstance(tile2, WidgetTileWidget)
        assert tile1._is_selected is True
        assert tile1._is_dirty is True

        with qtbot.wait_signal(gallery.widget_selected) as sel_blocker:
            press = QMouseEvent(
                QMouseEvent.Type.MouseButtonPress,
                QPointF(20, 20),
                QPointF(20, 20),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            tile2.mousePressEvent(press)
        assert sel_blocker.args == ["w2"]

        with qtbot.wait_signal(gallery.widget_remove_requested) as rem_blocker:
            tile2.btn_remove.click()
        assert rem_blocker.args == ["w2"]

        tile2.enterEvent(None)
        tile2.leaveEvent(None)
        gallery.set_dirty_id("")
        assert tile1._is_dirty is False

    def test_widget_name_dialog_validation(self, qtbot):
        dlg = WidgetNameDialog("Widget Círculo")
        qtbot.add_widget(dlg)
        assert dlg.get_name() == "Widget Círculo"
        assert dlg.btn_confirm.isEnabled() is True

        dlg.name_input.setText("   ")
        assert dlg.btn_confirm.isEnabled() is False

        dlg.name_input.setText("Meu Setup")
        assert dlg.btn_confirm.isEnabled() is True
        assert dlg.get_name() == "Meu Setup"


class TestLauncherWidgetLibraryIntegration:
    def test_save_select_modify_update_and_save_as_new_flow(self, qtbot, tmp_path):
        cfg_file = tmp_path / "pip_config.json"
        av_dir = tmp_path / "avatars"
        thumb_dir = tmp_path / "widget_thumbs"
        av_dir.mkdir()
        thumb_dir.mkdir()

        with (
            patch.object(uf, "BASE_DIR", str(tmp_path)),
            patch.object(uf, "CONFIG_FILE", str(cfg_file)),
            patch.object(uf, "AVATAR_DIR", str(av_dir)),
            patch.object(uf, "WIDGET_THUMB_DIR", str(thumb_dir)),
            patch(
                "classes.core.device_manager.DeviceManager.get_cameras_with_indices",
                return_value=[(0, "Cam Principal"), (1, "Cam Secundária")],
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

            # Estado inicial: botão exibe "Salvar Widget" e "Salvar Novo" fica oculto
            assert launcher.btn_save_widget.text() == "Salvar Widget"
            assert launcher.btn_save_widget_as_new.isHidden() is True
            assert launcher.widget_gallery.tile_count() == 0

            # Configura um widget personalizado no preview
            launcher.mode_combo.setCurrentText("16:9 (Widescreen)")
            launcher.size_input.setText("380")
            launcher.zoom_slider.setValue(140)
            launcher.color_input.setText("#f43f5e")
            launcher.border_style_combo.setCurrentText(BORDER_STYLE_GRADIENT)
            launcher.color_2_input.setText("#06b6d4")
            launcher.border_width_slider.setValue(10)
            launcher.corner_radius_slider.setValue(32)
            launcher.check_drop_shadow.setChecked(True)
            launcher.widget_opacity_slider.setValue(85)
            launcher.check_hide_toolbar.setChecked(True)

            # Salva na biblioteca
            saved_1 = launcher.save_current_widget_as_new(name="Live Neon")
            assert saved_1 is not None
            assert launcher.widget_gallery.tile_count() == 1
            assert launcher._selected_widget_id == saved_1["id"]
            assert launcher.btn_save_widget.text() == "Salvar Widget"
            assert launcher.btn_save_widget_as_new.isHidden() is True
            assert launcher.preview_widget_combo.currentData() == saved_1["id"]

            # Cria um segundo widget com configurações bem diferentes
            launcher.mode_combo.setCurrentText("Círculo")
            launcher.size_input.setText("260")
            launcher.zoom_slider.setValue(100)
            launcher.color_input.setText("#2ecc71")
            launcher.border_style_combo.setCurrentText(BORDER_STYLE_SOLID)
            launcher.check_drop_shadow.setChecked(False)
            launcher.widget_opacity_slider.setValue(100)
            launcher.check_hide_toolbar.setChecked(False)

            # Ao modificar o widget "Live Neon" carregado, o botão vira "Atualizar Widget"
            assert launcher.btn_save_widget.text() == "Atualizar Widget"
            assert launcher.btn_save_widget_as_new.isHidden() is False
            assert launcher.btn_revert_widget.isEnabled() is True

            # Salva como NOVO widget (sem sobrescrever "Live Neon")
            saved_2 = launcher.save_current_widget_as_new(name="Reunião Clean")
            assert saved_2 is not None
            assert saved_2["id"] != saved_1["id"]
            assert launcher.widget_gallery.tile_count() == 2
            assert launcher.btn_save_widget.text() == "Salvar Widget"
            assert launcher.btn_save_widget_as_new.isHidden() is True

            # Escolhe "Live Neon" direto da biblioteca -> restaura TODAS as configs
            assert launcher.apply_widget_preset(saved_1["id"]) is True
            assert launcher.mode_combo.currentText() == "16:9 (Widescreen)"
            assert launcher.size_input.text() == "380"
            assert launcher.zoom_slider.value() == 140
            assert launcher.color_input.text().lower() == "#f43f5e"
            assert launcher.border_style_combo.currentText() == BORDER_STYLE_GRADIENT
            assert launcher.border_width_slider.value() == 10
            assert launcher.corner_radius_slider.value() == 32
            assert launcher.check_drop_shadow.isChecked() is True
            assert launcher.widget_opacity_slider.value() == 85
            assert launcher.check_hide_toolbar.isChecked() is True
            assert launcher.btn_save_widget.text() == "Salvar Widget"
            assert launcher.btn_save_widget_as_new.isHidden() is True

            # Modifica o widget escolhido -> botão muda para "Atualizar Widget"
            launcher.border_width_slider.setValue(12)
            assert launcher.btn_save_widget.text() == "Atualizar Widget"
            assert launcher.btn_save_widget_as_new.isHidden() is False

            # Se reverter manualmente ao valor original, volta a ser "Salvar Widget"
            launcher.border_width_slider.setValue(10)
            assert launcher.btn_save_widget.text() == "Salvar Widget"
            assert launcher.btn_save_widget_as_new.isHidden() is True

            # Modifica novamente e clica no botão "Atualizar Widget"
            launcher.border_width_slider.setValue(12)
            launcher.color_input.setText("#a855f7")
            assert launcher.btn_save_widget.text() == "Atualizar Widget"
            launcher.btn_save_widget.click()

            # Não criou um terceiro widget; atualizou "Live Neon" in-place
            assert launcher.widget_gallery.tile_count() == 2
            assert launcher.btn_save_widget.text() == "Salvar Widget"
            assert launcher.btn_save_widget_as_new.isHidden() is True
            reloaded_w1 = WidgetManager.get_widget(launcher.all_configs, saved_1["id"])
            assert reloaded_w1 is not None
            assert reloaded_w1["settings"]["border_width"] == 12
            assert reloaded_w1["settings"]["border_color"] == "#a855f7"

            # Descartar alterações restaura o valor salvo
            launcher.border_width_slider.setValue(4)
            assert launcher.btn_save_widget.text() == "Atualizar Widget"
            launcher._revert_selected_widget()
            assert launcher.border_width_slider.value() == 12
            assert launcher.btn_save_widget.text() == "Salvar Widget"

            # Renomear, duplicar e remover
            launcher.widget_name_input.setText("Live Violeta")
            renamed = WidgetManager.get_widget(launcher.all_configs, saved_1["id"])
            assert renamed is not None
            assert renamed["name"] == "Live Violeta"

            launcher._duplicate_selected_widget()
            assert launcher.widget_gallery.tile_count() == 3

            # Remover o widget duplicado selecionado limpa seleção e volta a "Salvar Widget"
            launcher._remove_selected_widget()
            assert launcher.widget_gallery.tile_count() == 2
            assert launcher._selected_widget_id == ""
            assert launcher.btn_save_widget.text() == "Salvar Widget"

    def test_avatar_widget_preset_and_preview_combo_selection(self, qtbot, tmp_path):
        cfg_file = tmp_path / "pip_config.json"
        av_dir = tmp_path / "avatars"
        thumb_dir = tmp_path / "widget_thumbs"
        av_dir.mkdir()
        thumb_dir.mkdir()

        av_img = tmp_path / "foto_av.png"
        _make_pixmap(QColor(80, 160, 220)).save(str(av_img))

        with (
            patch.object(uf, "BASE_DIR", str(tmp_path)),
            patch.object(uf, "CONFIG_FILE", str(cfg_file)),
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

            # Importa avatar e configura modo Avatar
            launcher._import_avatar_files([str(av_img)])
            launcher.avatar_zoom_slider.setValue(180)
            launcher.avatar_border_mode_combo.setCurrentText(AVATAR_BORDER_MODE_AUDIO)
            w_av = launcher.save_current_widget_as_new(name="Avatar Podcast")
            assert w_av is not None
            assert w_av["settings"]["use_avatar"] is True
            assert w_av["settings"]["avatar_zoom"] == 180
            assert w_av["settings"]["avatar_border_mode"] == AVATAR_BORDER_MODE_AUDIO

            # Desvincula via combo rápido do preview ("Personalizado")
            launcher._on_preview_widget_combo_activated(0)
            assert launcher._selected_widget_id == ""
            assert launcher.btn_save_widget.text() == "Salvar Widget"

            # Desliga modo avatar e altera borda
            launcher.check_use_avatar.setChecked(False)
            launcher.avatar_zoom_slider.setValue(100)
            launcher.avatar_border_mode_combo.setCurrentText(AVATAR_BORDER_MODE_SOLID)

            # Re-seleciona via combo rápido do preview -> restaura avatar + zoom + áudio
            combo_idx = launcher.preview_widget_combo.findData(w_av["id"])
            assert combo_idx > 0
            launcher._on_preview_widget_combo_activated(combo_idx)
            assert launcher._selected_widget_id == w_av["id"]
            assert launcher.btn_preview_avatar.isChecked() is True
            assert launcher.avatar_zoom_slider.value() == 180
            assert (
                launcher.avatar_border_mode_combo.currentText()
                == AVATAR_BORDER_MODE_AUDIO
            )
            assert launcher.btn_save_widget.text() == "Salvar Widget"

    def test_launcher_keep_within_screen_toggle_and_preset(self, qtbot, tmp_path):
        """Toggle 'Manter dentro da tela' persiste nas configurações e nos presets da Biblioteca de Widgets."""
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

            assert launcher.check_keep_within_screen.isChecked() is True
            assert launcher._collect_live_settings()["keep_within_screen"] is True

            launcher.check_keep_within_screen.setChecked(False)
            assert launcher._collect_live_settings()["keep_within_screen"] is False

            w_free = launcher.save_current_widget_as_new(name="Livre")
            assert w_free is not None
            assert w_free["settings"]["keep_within_screen"] is False

            launcher.check_keep_within_screen.setChecked(True)
            assert launcher._widget_is_dirty is True

            launcher.apply_widget_preset(w_free["id"])
            assert launcher.check_keep_within_screen.isChecked() is False
