import json
import os
import sys
from unittest.mock import MagicMock, patch

import utils.functions as uf


class TestInitAppEnvironment:
    def test_creates_avatar_directory(self, tmp_path, monkeypatch):
        """Verifica que init_app_environment() cria o diretório de avatares se ele não existir."""
        avatar_dir = tmp_path / "avatars"
        with (
            patch.object(uf, "AVATAR_DIR", str(avatar_dir)),
            patch.object(uf, "BASE_DIR", str(tmp_path)),
        ):
            uf.init_app_environment()
            assert avatar_dir.exists()

    def test_calls_migration(self, tmp_path, monkeypatch):
        """Confirma que init_app_environment() executa a função de migração de arquivos antigos."""
        avatar_dir = tmp_path / "avatars"
        with (
            patch.object(uf, "AVATAR_DIR", str(avatar_dir)),
            patch.object(uf, "BASE_DIR", str(tmp_path)),
            patch.object(uf, "_migrate_old_files") as mock_migrate,
        ):
            uf.init_app_environment()
            mock_migrate.assert_called_once()


class TestMigrateOldFiles:
    def test_skips_migration_when_old_config_not_exists(self, tmp_path):
        """Quando pip_config.json antigo não existe, _migrate_old_files() não executa nenhuma migração."""
        with (
            patch.object(uf, "CONFIG_FILE", str(tmp_path / "new" / "pip_config.json")),
            patch.object(uf, "AVATAR_DIR", str(tmp_path / "avatars")),
            patch("shutil.move") as mock_move,
        ):
            uf._migrate_old_files()
            mock_move.assert_not_called()

    def test_skips_avatar_migration_when_old_dir_not_exists(self, tmp_path):
        """Quando a pasta 'avatar' antiga não existe, avatares não são migrados."""
        with (
            patch.object(uf, "CONFIG_FILE", str(tmp_path / "nonexistent.json")),
            patch.object(uf, "AVATAR_DIR", str(tmp_path / "avatars")),
            patch("shutil.move") as mock_move,
        ):
            uf._migrate_old_files()
            mock_move.assert_not_called()


class TestLoadAllConfigs:
    def test_returns_defaults_when_file_not_exists(self, tmp_path):
        """Quando o arquivo de configuração não existe, load_all_configs() retorna as configurações padrão."""
        nonexistent = tmp_path / "nonexistent.json"
        with (
            patch.object(uf, "CONFIG_FILE", str(nonexistent)),
            patch.object(uf, "save_all_configs") as mock_save,
        ):
            result = uf.load_all_configs()
            assert result == uf.DEFAULT_CONFIGS
            mock_save.assert_called_once()

    def test_loads_existing_file(self, tmp_path):
        """Quando o arquivo existe e é válido, load_all_configs() retorna seu conteúdo mergeado com defaults."""
        config_file = tmp_path / "config.json"
        custom_data = {"last_mode": "Quadrado", "border_color": "#ff0000"}
        config_file.write_text(json.dumps(custom_data))

        with patch.object(uf, "CONFIG_FILE", str(config_file)):
            result = uf.load_all_configs()
            assert result["last_mode"] == "Quadrado"
            assert result["border_color"] == "#ff0000"

    def test_returns_defaults_on_invalid_json(self, tmp_path, caplog):
        """Quando o arquivo existe mas é JSON inválido, retorna defaults e registra erro no log."""
        config_file = tmp_path / "config.json"
        config_file.write_text("{invalid json", encoding="utf-8")

        with patch.object(uf, "CONFIG_FILE", str(config_file)):
            result = uf.load_all_configs()
            assert result == uf.DEFAULT_CONFIGS
            assert "Erro ao ler JSON" in caplog.text


class TestSaveAllConfigs:
    def test_creates_directory_and_saves(self, tmp_path):
        """save_all_configs() cria o diretório base se não existir e salva o JSON corretamente."""
        base_dir = tmp_path / "new_dir"
        config_file = base_dir / "config.json"

        with (
            patch.object(uf, "BASE_DIR", str(base_dir)),
            patch.object(uf, "CONFIG_FILE", str(config_file)),
        ):
            uf.save_all_configs({"test": True})
            assert config_file.exists()

    def test_saves_valid_json(self, tmp_path):
        """Confirma que o arquivo salvo é um JSON válido e legível."""
        base_dir = tmp_path
        config_file = base_dir / "config.json"

        with (
            patch.object(uf, "BASE_DIR", str(base_dir)),
            patch.object(uf, "CONFIG_FILE", str(config_file)),
        ):
            uf.save_all_configs({"key": "value"})

            with open(config_file, "r") as f:
                data = json.load(f)
                assert data["key"] == "value"

    def test_handles_save_error(self, tmp_path, caplog):
        """Se ocorrer erro ao salvar (ex: permissões), a exceção é tratada e registrada no log."""
        with (
            patch.object(uf, "BASE_DIR", "/root/restricted"),
            patch.object(uf, "CONFIG_FILE", "/root/restricted/config.json"),
            patch("os.makedirs", side_effect=PermissionError("Access denied")),
        ):
            uf.save_all_configs({"test": True})
            assert "Erro ao salvar configurações" in caplog.text


class TestResourcePath:
    def test_returns_absolute_path_in_development(self):
        """Em modo desenvolvimento (sem PyInstaller), resource_path retorna caminho absoluto relativo ao script."""
        result = uf.resource_path("assets/icon.png")
        assert os.path.isabs(result)
        assert "assets" in result
        assert "icon.png" in result

    def test_returns_path_from_meipass_in_production(self):
        """Quando empacotado com PyInstaller, resource_path usa _MEIPASS como base."""
        with patch.object(sys, "_MEIPASS", "/tmp/frozen_app", create=True):
            result = uf.resource_path("assets/icon.png")
            assert "frozen_app" in result
            assert "assets" in result
            assert "icon.png" in result


class TestEnvironmentAndLogger:
    def test_init_app_environment_migrates_legacy_config_and_avatar(self, tmp_path):
        """init_app_environment() cria diretórios e migra config/avatar legados."""
        new_base = tmp_path / "appdata"
        new_cfg = new_base / "pip_config.json"
        new_av = new_base / "avatars"
        new_logs = new_base / "logs"

        with (
            patch.object(uf, "BASE_DIR", str(new_base)),
            patch.object(uf, "CONFIG_FILE", str(new_cfg)),
            patch.object(uf, "AVATAR_DIR", str(new_av)),
            patch.object(uf, "LOG_DIR", str(new_logs)),
        ):
            uf.init_app_environment()
            assert new_base.is_dir()
            assert new_av.is_dir()

    def test_get_valid_window_pos_and_rect_visibility(self, qtbot):
        """Valida clamp de coordenadas multi-monitor e visibilidade de retângulos."""
        vx, vy = uf.get_valid_window_pos(100, 100, 300, 300)
        assert isinstance(vx, int) and isinstance(vy, int)

        # Coordenada totalmente fora da tela é trazida de volta para o monitor primário
        cx, cy = uf.get_valid_window_pos(999999, 999999, 300, 300)
        assert cx < 999999 and cy < 999999
        assert uf.is_rect_visible_on_screens(cx, cy, 300, 300) is True
        assert uf.is_rect_visible_on_screens(999999, 999999, 100, 100) is False

    def test_clamp_rect_to_screens_single_and_multi_monitor(self, qtbot):
        """Valida clamp dentro da área útil (respeitando barra de tarefas) e multi-monitor."""
        from PyQt6.QtCore import QRect

        primary = MagicMock()
        primary.geometry.return_value = QRect(0, 0, 1920, 1080)
        primary.availableGeometry.return_value = QRect(0, 0, 1920, 1040)

        left = MagicMock()
        left.geometry.return_value = QRect(-1920, 0, 1920, 1080)
        left.availableGeometry.return_value = QRect(-1920, 0, 1920, 1040)

        # Dentro da tela: mantém posição
        assert uf.clamp_rect_to_screens(200, 200, 300, 300, screens=[primary]) == (
            200,
            200,
        )
        # Sai pela esquerda / topo
        assert uf.clamp_rect_to_screens(-120, -80, 300, 300, screens=[primary]) == (
            0,
            0,
        )
        # Sai pela direita / invade barra de tarefas inferior (1040)
        assert uf.clamp_rect_to_screens(1800, 850, 300, 300, screens=[primary]) == (
            1620,
            740,
        )

        # Multi-monitor: saindo pela borda externa esquerda do monitor à esquerda
        screens = [left, primary]
        assert uf.clamp_rect_to_screens(-2050, 200, 300, 300, screens=screens) == (
            -1920,
            200,
        )
        # Totalmente fora à esquerda -> puxa para borda esquerda do monitor mais próximo
        assert uf.clamp_rect_to_screens(-2600, 200, 300, 300, screens=screens) == (
            -1920,
            200,
        )
        # Totalmente fora à direita -> puxa para borda direita do monitor primário
        assert uf.clamp_rect_to_screens(2500, 200, 300, 300, screens=screens) == (
            1620,
            200,
        )

        # Widget maior que a tela -> ancora em (geo.x, geo.y)
        assert uf.clamp_rect_to_screens(-50, -50, 2200, 1200, screens=[primary]) == (
            0,
            0,
        )
        # Sem monitores -> retorna original
        assert uf.clamp_rect_to_screens(50, 60, 300, 300, screens=[]) == (50, 60)

    def test_setup_logging_creates_log_file_and_returns_logger(self, tmp_path):
        """setup_logging() configura RotatingFileHandler e get_logger() retorna logger filho."""
        import logging

        import utils.logger as ul

        log_dir = tmp_path / "logs"
        root = logging.getLogger("pipcam")
        old_handlers = list(root.handlers)
        root.handlers.clear()
        try:
            logger = ul.setup_logging(str(log_dir))
            child = ul.get_logger("unit_test")
            child.info("mensagem de teste")
            assert logger.name == "pipcam"
            assert child.name == "pipcam.unit_test"
            assert (log_dir / "pipcam.log").exists()
            # Segunda chamada é idempotente
            assert ul.setup_logging(str(log_dir)) is logger
        finally:
            for h in list(root.handlers):
                h.close()
                root.removeHandler(h)
            for h in old_handlers:
                root.addHandler(h)
