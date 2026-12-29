import os

from PyQt6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QColor, QDragEnterEvent, QDropEvent, QMouseEvent, QPixmap

from classes.core.avatar_manager import (
    AVATAR_BORDER_MODE_AUDIO,
    AVATAR_BORDER_MODE_DEFAULT,
    AVATAR_BORDER_MODE_DEFAULT_LABEL,
    AVATAR_BORDER_MODE_SOLID,
    AVATAR_MODE_DEFAULT,
    AVATAR_MODE_DEFAULT_LABEL,
    AvatarManager,
    avatar_mode_to_ui_label,
    border_mode_to_ui_label,
    normalize_avatar,
    ui_label_to_avatar_mode,
    ui_label_to_border_mode,
)
from classes.ui.avatar_widgets import AvatarGalleryWidget, AvatarTileWidget


def _create_image(path, color: QColor | None = None):
    pix = QPixmap(120, 120)
    pix.fill(color if color is not None else QColor(80, 140, 220))
    pix.save(str(path))
    return str(path)


class TestAvatarManager:
    def test_border_mode_label_conversions(self):
        assert border_mode_to_ui_label("") == AVATAR_BORDER_MODE_DEFAULT_LABEL
        assert border_mode_to_ui_label(None) == AVATAR_BORDER_MODE_DEFAULT_LABEL
        assert (
            border_mode_to_ui_label(AVATAR_BORDER_MODE_SOLID)
            == AVATAR_BORDER_MODE_SOLID
        )
        assert (
            border_mode_to_ui_label(AVATAR_BORDER_MODE_AUDIO)
            == AVATAR_BORDER_MODE_AUDIO
        )

        assert (
            ui_label_to_border_mode(AVATAR_BORDER_MODE_DEFAULT_LABEL)
            == AVATAR_BORDER_MODE_DEFAULT
        )
        assert (
            ui_label_to_border_mode(AVATAR_BORDER_MODE_SOLID)
            == AVATAR_BORDER_MODE_SOLID
        )
        assert (
            ui_label_to_border_mode(AVATAR_BORDER_MODE_AUDIO)
            == AVATAR_BORDER_MODE_AUDIO
        )
        assert ui_label_to_border_mode("Qualquer") == AVATAR_BORDER_MODE_DEFAULT

        assert avatar_mode_to_ui_label("") == AVATAR_MODE_DEFAULT_LABEL
        assert avatar_mode_to_ui_label(None) == AVATAR_MODE_DEFAULT_LABEL
        assert avatar_mode_to_ui_label("16:9 (Widescreen)") == "16:9 (Widescreen)"
        assert ui_label_to_avatar_mode(AVATAR_MODE_DEFAULT_LABEL) == AVATAR_MODE_DEFAULT
        assert ui_label_to_avatar_mode("9:16 (Vertical)") == "9:16 (Vertical)"
        assert ui_label_to_avatar_mode("Inválido") == AVATAR_MODE_DEFAULT

    def test_normalize_avatar_clamps_values_and_defaults(self):
        norm = normalize_avatar(
            {
                "path": "/tmp/foto_teste.png",
                "zoom": 999,
                "pan_x": -10,
                "pan_y": 250,
                "mirror": 1,
                "border_mode": "Inválido",
                "border_color": " #ff00aa ",
            }
        )
        assert norm["name"] == "foto_teste"
        assert norm["zoom"] == 500
        assert norm["pan_x"] == 0
        assert norm["pan_y"] == 100
        assert norm["mirror"] is True
        assert norm["border_mode"] == AVATAR_BORDER_MODE_DEFAULT
        assert norm["border_color"] == "#ff00aa"
        assert len(norm["id"]) > 0

    def test_add_multiple_avatars_handles_collisions_and_invalid_files(self, tmp_path):
        av_dir = tmp_path / "avatars"
        dir_a = tmp_path / "src_a"
        dir_b = tmp_path / "src_b"
        dir_a.mkdir()
        dir_b.mkdir()

        img1 = _create_image(dir_a / "perfil.png", QColor(200, 60, 60))
        img2 = _create_image(dir_b / "perfil.png", QColor(60, 200, 60))
        bad_txt = tmp_path / "notas.txt"
        bad_txt.write_text("not an image", encoding="utf-8")

        configs = {"avatars": [], "selected_avatar_id": ""}
        added = AvatarManager.add_avatars(
            configs,
            [img1, img2, str(bad_txt), str(tmp_path / "inexistente.png")],
            avatar_dir=str(av_dir),
        )

        assert len(added) == 2
        assert len(configs["avatars"]) == 2
        assert added[0]["path"] != added[1]["path"]
        assert os.path.isfile(added[0]["path"])
        assert os.path.isfile(added[1]["path"])
        assert configs["selected_avatar_id"] == added[1]["id"]
        assert configs["avatar_path"] == added[1]["path"]

    def test_individual_updates_and_selection_sync(self, tmp_path):
        av_dir = tmp_path / "avatars"
        img1 = _create_image(tmp_path / "um.png")
        img2 = _create_image(tmp_path / "dois.png")

        configs = {"avatars": [], "selected_avatar_id": ""}
        a1 = AvatarManager.add_avatar(
            configs, img1, name="Trabalho", avatar_dir=str(av_dir)
        )
        a2 = AvatarManager.add_avatar(
            configs, img2, name="Game", avatar_dir=str(av_dir)
        )
        assert a1 is not None and a2 is not None

        AvatarManager.update_avatar(
            configs,
            a1["id"],
            zoom=210,
            pan_x=30,
            pan_y=70,
            mirror=True,
            mode="16:9 (Widescreen)",
            size=420,
            border_mode=AVATAR_BORDER_MODE_SOLID,
            border_color="#f43f5e",
        )
        AvatarManager.update_avatar(
            configs,
            a2["id"],
            zoom=140,
            mirror=False,
            mode="9:16 (Vertical)",
            size=260,
            border_mode=AVATAR_BORDER_MODE_AUDIO,
        )

        # Seleciona a1 e valida chaves legadas sincronizadas
        sel1 = AvatarManager.select_avatar(configs, a1["id"])
        assert sel1 is not None
        assert configs["avatar_zoom"] == 210
        assert configs["avatar_pan_x"] == 30
        assert configs["avatar_pan_y"] == 70
        assert configs["avatar_mirror"] is True
        assert configs["avatar_mode"] == "16:9 (Widescreen)"
        assert configs["avatar_size"] == 420
        assert configs["avatar_border_mode"] == AVATAR_BORDER_MODE_SOLID
        assert configs["avatar_border_color"] == "#f43f5e"

        # Seleciona a2 e valida isolamento completo entre avatares
        sel2 = AvatarManager.select_avatar(configs, a2["id"])
        assert sel2 is not None
        assert configs["avatar_zoom"] == 140
        assert configs["avatar_mirror"] is False
        assert configs["avatar_mode"] == "9:16 (Vertical)"
        assert configs["avatar_size"] == 260
        assert configs["avatar_border_mode"] == AVATAR_BORDER_MODE_AUDIO

        assert AvatarManager.select_avatar(configs, "id_inexistente") is None
        assert AvatarManager.update_avatar(configs, "id_inexistente", zoom=200) is None

    def test_remove_avatar_deletes_managed_file_and_updates_selection(self, tmp_path):
        av_dir = tmp_path / "avatars"
        img1 = _create_image(tmp_path / "a.png")
        img2 = _create_image(tmp_path / "b.png")

        configs = {"avatars": [], "selected_avatar_id": "", "use_avatar": True}
        a1 = AvatarManager.add_avatar(configs, img1, avatar_dir=str(av_dir))
        a2 = AvatarManager.add_avatar(configs, img2, avatar_dir=str(av_dir))
        assert a1 is not None and a2 is not None

        managed_a2 = a2["path"]
        assert os.path.isfile(managed_a2)
        assert (
            AvatarManager.remove_avatar(configs, a2["id"], avatar_dir=str(av_dir))
            is True
        )
        assert not os.path.exists(managed_a2)
        assert configs["selected_avatar_id"] == a1["id"]
        assert configs["avatar_path"] == a1["path"]

        # Remover o último avatar limpa estado e desativa use_avatar
        assert (
            AvatarManager.remove_avatar(configs, a1["id"], avatar_dir=str(av_dir))
            is True
        )
        assert configs["avatars"] == []
        assert configs["selected_avatar_id"] == ""
        assert configs["avatar_path"] == ""
        assert configs["use_avatar"] is False
        assert (
            AvatarManager.remove_avatar(configs, "inexistente", avatar_dir=str(av_dir))
            is False
        )

    def test_sync_configs_migrates_legacy_path_and_existing_avatar_dir(self, tmp_path):
        av_dir = tmp_path / "avatars"
        av_dir.mkdir()
        legacy_img = _create_image(tmp_path / "legacy.png")
        _create_image(av_dir / "existente.png")

        # Caso 1: migra avatar_path legado preservando zoom/pan
        cfg_legacy = {
            "avatar_path": legacy_img,
            "avatar_zoom": 175,
            "avatar_pan_x": 25,
            "avatar_pan_y": 80,
            "avatars": [],
        }
        assert AvatarManager.sync_configs(cfg_legacy, avatar_dir=str(av_dir)) is True
        assert len(cfg_legacy["avatars"]) == 1
        assert cfg_legacy["avatars"][0]["zoom"] == 175
        assert cfg_legacy["avatars"][0]["pan_x"] == 25
        assert cfg_legacy["avatars"][0]["pan_y"] == 80
        assert cfg_legacy["selected_avatar_id"] == cfg_legacy["avatars"][0]["id"]

        # Caso 2: sem avatar_path legado, descobre fotos já salvas em AVATAR_DIR na primeira vez
        cfg_dir = {"avatar_path": "", "avatars": []}
        assert AvatarManager.sync_configs(cfg_dir, avatar_dir=str(av_dir)) is True
        assert len(cfg_dir["avatars"]) == 1
        assert cfg_dir["avatars"][0]["name"] == "existente"
        assert cfg_dir["avatars_migrated"] is True


class TestAvatarGalleryWidgets:
    def test_gallery_empty_populate_select_update_and_remove(self, qtbot, tmp_path):
        img1 = _create_image(tmp_path / "av1.png", QColor(90, 120, 240))
        img2 = _create_image(tmp_path / "av2.png", QColor(40, 200, 120))

        gallery = AvatarGalleryWidget()
        qtbot.add_widget(gallery)
        gallery.resize(380, 200)
        gallery.show()

        # Estado vazio exibe dropzone clicável
        assert gallery.tile_count() == 0
        assert gallery._empty_zone.isVisible() is True

        avatars = [
            normalize_avatar(
                {
                    "id": "av1",
                    "name": "Avatar Um",
                    "path": img1,
                    "border_mode": AVATAR_BORDER_MODE_SOLID,
                    "border_color": "#f43f5e",
                }
            ),
            normalize_avatar(
                {
                    "id": "av2",
                    "name": "Avatar Dois",
                    "path": img2,
                    "border_mode": AVATAR_BORDER_MODE_AUDIO,
                }
            ),
        ]

        gallery.set_avatars(avatars, "av1")
        assert gallery.tile_count() == 2
        assert gallery._empty_zone.isHidden() is True

        tile2 = gallery.get_tile("av2")
        assert isinstance(tile2, AvatarTileWidget)

        # Clique no tile emite avatar_selected
        with qtbot.wait_signal(gallery.avatar_selected) as sel_blocker:
            press = QMouseEvent(
                QMouseEvent.Type.MouseButtonPress,
                QPointF(20, 20),
                QPointF(20, 20),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            tile2.mousePressEvent(press)
        assert sel_blocker.args == ["av2"]

        # Clique no botão remover emite avatar_remove_requested
        with qtbot.wait_signal(gallery.avatar_remove_requested) as rem_blocker:
            tile2.btn_remove.click()
        assert rem_blocker.args == ["av2"]

        # Hover enter/leave e atualização individual de tile + refresh de borda global
        tile2.enterEvent(None)
        tile2.leaveEvent(None)
        tile2.set_selected(True)
        avatars[0]["name"] = "Renomeado"
        avatars[0]["mirror"] = True
        avatars[0]["mode"] = "16:9 (Widescreen)"
        gallery.update_tile(avatars[0])
        tile1 = gallery.get_tile("av1")
        assert tile1 is not None
        assert tile1._thumb_logical_w > tile1._thumb_logical_h
        gallery.refresh_global_border(
            "#2ecc71", AVATAR_BORDER_MODE_AUDIO, global_mode="9:16 (Vertical)"
        )
        gallery.resize(260, 200)
        gallery.repaint()

        # Tile com arquivo ausente renderiza placeholder sem erro
        missing_av = normalize_avatar(
            {
                "id": "missing",
                "name": "Ausente",
                "path": str(tmp_path / "nao_existe.png"),
            }
        )
        gallery.set_avatars([missing_av], "missing")
        missing_tile = gallery.get_tile("missing")
        assert missing_tile is not None
        missing_tile.repaint()

        # Limpar galeria volta para o estado vazio
        gallery.set_avatars([], "")
        assert gallery.tile_count() == 0
        assert gallery._empty_zone.isVisible() is True

    def test_gallery_drag_and_drop_emits_valid_images(self, qtbot, tmp_path):
        img = _create_image(tmp_path / "drop.png")
        bad = tmp_path / "readme.txt"
        bad.write_text("x", encoding="utf-8")

        gallery = AvatarGalleryWidget()
        qtbot.add_widget(gallery)
        gallery.show()

        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(img), QUrl.fromLocalFile(str(bad))])

        enter_ev = QDragEnterEvent(
            QPoint(10, 10),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        gallery.dragEnterEvent(enter_ev)
        assert enter_ev.isAccepted() is True

        with qtbot.wait_signal(gallery.files_dropped) as blocker:
            drop_ev = QDropEvent(
                QPointF(10, 10),
                Qt.DropAction.CopyAction,
                mime,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            gallery.dropEvent(drop_ev)
        assert len(blocker.args[0]) == 1
        assert blocker.args[0][0].endswith("drop.png")

    def test_avatar_background_fields_and_import(self, tmp_path):
        """Testa normalização, persistência por avatar e cópia de imagem de fundo."""
        from classes.core.avatar_manager import (
            AVATAR_BG_MODE_DEFAULT,
            AVATAR_BG_MODE_GRADIENT,
            AVATAR_BG_MODE_IMAGE,
            bg_mode_to_ui_label,
            ui_label_to_bg_mode,
        )

        assert ui_label_to_bg_mode(bg_mode_to_ui_label("")) == AVATAR_BG_MODE_DEFAULT
        assert (
            ui_label_to_bg_mode(bg_mode_to_ui_label(AVATAR_BG_MODE_GRADIENT))
            == AVATAR_BG_MODE_GRADIENT
        )

        av_dir = tmp_path / "avatars"
        bg_dir = tmp_path / "backgrounds"
        img = _create_image(tmp_path / "av.png")
        bg_src = _create_image(tmp_path / "bg.png", QColor(20, 40, 80))

        copied_bg = AvatarManager.import_background_image(bg_src, bg_dir=str(bg_dir))
        assert copied_bg and os.path.isfile(copied_bg)
        assert AvatarManager.import_background_image(str(tmp_path / "missing.png")) == ""

        configs = {"avatars": [], "selected_avatar_id": ""}
        av = AvatarManager.add_avatar(configs, img, avatar_dir=str(av_dir))
        assert av is not None
        updated = AvatarManager.update_avatar(
            configs,
            av["id"],
            bg_mode=AVATAR_BG_MODE_IMAGE,
            bg_color="#112233",
            bg_color_2="#445566",
            bg_image=copied_bg,
        )
        assert updated is not None
        assert updated["bg_mode"] == AVATAR_BG_MODE_IMAGE
        assert updated["bg_image"] == copied_bg
        assert configs["avatar_item_bg_mode"] == AVATAR_BG_MODE_IMAGE
        assert configs["avatar_item_bg_image"] == copied_bg
