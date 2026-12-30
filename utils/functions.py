import copy
import json
import os
import platform
import shutil
import sys
import tempfile
from contextlib import contextmanager

from utils.logger import get_logger

logger = get_logger("functions")

# ==========================================
# Constantes de Plataforma
# ==========================================
IS_WINDOWS = os.name == "nt"
IS_LINUX = os.name == "posix" and platform.system() in ("Linux", "Darwin")
IS_MACOS = platform.system() == "Darwin"
SYSTEM = platform.system()

# ==========================================
# Configurações de Diretórios Centralizados
# ==========================================
if IS_WINDOWS:
    APPDATA = os.environ.get("APPDATA", os.path.expanduser("~\\AppData\\Roaming"))
    BASE_DIR = os.path.join(APPDATA, "PiP_Cam")
else:
    BASE_DIR = os.path.join(os.path.expanduser("~"), ".pip_cam_config")

CONFIG_FILE = os.path.join(BASE_DIR, "pip_config.json")
AVATAR_DIR = os.path.join(BASE_DIR, "avatars")
BACKGROUND_DIR = os.path.join(BASE_DIR, "backgrounds")
WIDGET_THUMB_DIR = os.path.join(BASE_DIR, "widget_thumbs")
CUSTOM_MASK_DIR = os.path.join(BASE_DIR, "masks")
LOG_DIR = os.path.join(BASE_DIR, "logs")

APP_VERSION = "2.0.0"


# ==========================================
# Migração de Versões Antigas
# ==========================================
def _migrate_local_base_dir():
    """
    Migra o diretório legado 'pip_cam_config' local para o AppData no Windows,
    caso exista localmente e o destino ainda não exista.
    """
    if not IS_WINDOWS:
        return
    local_base_dir = "pip_cam_config"
    if os.path.exists(local_base_dir) and not os.path.exists(BASE_DIR):
        try:
            os.makedirs(os.path.dirname(BASE_DIR), exist_ok=True)
            shutil.move(local_base_dir, BASE_DIR)
            logger.info(
                "Migrado diretório de configuração: %s -> %s", local_base_dir, BASE_DIR
            )
        except Exception as e:  # noqa: BLE001
            logger.warning("Erro ao migrar diretório local para AppData: %s", e)


def _migrate_old_files():
    """
    Migra arquivos de configuração e avatares antigos do diretório local
    para o novo diretório centralizado em AppData ou ~/.pip_cam_config.
    """
    try:
        migrated = False
        old_config = "pip_config.json"
        if os.path.exists(old_config) and not os.path.exists(CONFIG_FILE):
            os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
            shutil.move(old_config, CONFIG_FILE)
            logger.info("Migrado: %s -> %s", old_config, CONFIG_FILE)
            migrated = True

        old_avatar_dir = "avatar"
        if os.path.exists(old_avatar_dir):
            os.makedirs(AVATAR_DIR, exist_ok=True)
            for file in os.listdir(old_avatar_dir):
                old_path = os.path.join(old_avatar_dir, file)
                new_path = os.path.join(AVATAR_DIR, file)
                if not os.path.exists(new_path):
                    shutil.move(old_path, new_path)
            try:
                os.rmdir(old_avatar_dir)
            except OSError:
                pass
            logger.info("Migrados avatares de %s para %s", old_avatar_dir, AVATAR_DIR)
            migrated = True

        if migrated and os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                content = f.read()

            escaped_avatar_dir = AVATAR_DIR.replace("\\", "\\\\")
            new_content = content.replace('"avatar/', f'"{escaped_avatar_dir}/')
            new_content = new_content.replace(
                "\\\\avatar\\\\", f"{escaped_avatar_dir}\\\\"
            )

            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                f.write(new_content)
            logger.info("Caminhos internos de avatares atualizados no config.")

    except Exception as e:  # noqa: BLE001
        logger.warning("Erro na migração: %s", e)


def init_app_environment():
    """
    Inicializa as pastas e variáveis do sistema, executando migrações se necessário.
    Garante que os diretórios de configuração e avatares existam sem efeitos colaterais no import.
    """
    _migrate_local_base_dir()
    os.makedirs(AVATAR_DIR, exist_ok=True)
    _migrate_old_files()


# ==========================================
# Configurações Padrão
# ==========================================
DEFAULT_HOTKEYS = {
    "resize_up": "alt+=",
    "resize_down": "alt+-",
    "toggle_visibility": "alt+s",
    "toggle_avatar": "alt+a",
    "toggle_mic": "alt+m",
    "toggle_camera": "alt+c",
    "toggle_format": "alt+f",
    "toggle_border_mode": "alt+d",
    "toggle_border_visibility": "alt+b",
    "toggle_click_through": "alt+l",
    "next_widget_preset": "alt+w",
    "cycle_corner": "alt+q",
    "toggle_freeze": "alt+p",
}

DEFAULT_CONFIGS = {
    "border_color": "#4d6fc4",
    "border_color_2": "#A855F7",
    "border_style": "Sólida",
    "border_gradient_angle": 45,
    "border_gradient_animate": False,
    "border_gradient_speed": 2,
    "border_mode": "Cor Sólida",
    "border_width": 6,
    "show_border": True,
    "audio_idle_color": "#2d2d2d",
    "audio_active_color": "#2ecc71",
    "audio_glow": True,
    "audio_reactive_pulse": False,
    "corner_radius": 25,
    "drop_shadow": False,
    "widget_opacity": 100,
    "click_through_opacity": 65,
    "show_mute_badge": True,
    "lower_third_enabled": False,
    "lower_third_title": "",
    "lower_third_subtitle": "",
    "lower_third_color": "#0F1117",
    "custom_mask_path": "",
    "avatar_bg_mode": "Transparente",
    "avatar_bg_color": "#161A24",
    "avatar_bg_color_2": "#5B7CFA",
    "avatar_bg_image": "",
    "video_brightness": 0,
    "video_contrast": 100,
    "video_saturation": 100,
    "video_filter": "Natural",
    "virtual_bg_mode": "Nenhum",
    "virtual_bg_engine": "IA (Automático)",
    "virtual_bg_blur": 21,
    "virtual_bg_color": "#161A24",
    "virtual_bg_color_2": "#5B7CFA",
    "virtual_bg_image": "",
    "virtual_bg_chroma_color": "#00ff00",
    "virtual_bg_chroma_tolerance": 45,
    "mirror_video": True,
    "camera_rotation": 0,
    "auto_framing": False,
    "freeze_brb_mode": False,
    "freeze_brb_text": "Volto já",
    "exclude_from_capture": False,
    "check_updates_on_start": True,
    "last_mode": "Círculo",
    "last_camera_name": "",
    "use_avatar": False,
    "avatar_path": "",
    "avatar_talking_path": "",
    "avatar_pngtuber_bounce": True,
    "avatar_zoom": 100,
    "avatar_pan_x": 50,
    "avatar_pan_y": 50,
    "avatar_mirror": False,
    "avatar_mode": "",
    "avatar_size": 300,
    "avatar_border_mode": "",
    "avatar_border_color": "",
    "avatar_item_bg_mode": "",
    "avatar_item_bg_color": "",
    "avatar_item_bg_color_2": "",
    "avatar_item_bg_image": "",
    "avatars": [],
    "selected_avatar_id": "",
    "sync_avatar_to_active_widget": True,
    "widget_presets": [],
    "selected_widget_id": "",
    "multi_cam_mode": False,
    "hide_toolbar": False,
    "hide_launcher_on_start": True,
    "minimize_to_tray": True,
    "sidebar_collapsed": False,
    "snap_to_edges": True,
    "keep_within_screen": True,
    "click_through": False,
    "keep_camera_on_avatar": False,
    "hotkey_focus_only": False,
    "auto_start_camera": False,
    "starts_muted": False,
    "ignored_cameras": [],
    "ignored_mics": [],
    "mic_device": -1,
    "mic_device_name": "",
    "audio_sensitivity": 2.0,
    "audio_threshold": 0.01,
    "launcher_page": 0,
    "launcher_maximized": False,
    "hotkeys": copy.deepcopy(DEFAULT_HOTKEYS),
}


def get_default_configs():
    """Retorna uma cópia limpa das configurações padrão."""
    return copy.deepcopy(DEFAULT_CONFIGS)


# ==========================================
# Operações de I/O (UTF-8 e Escrita Atômica)
# ==========================================
def load_all_configs():
    """
    Carrega as configurações do JSON com encoding UTF-8.
    Se o arquivo não existir ou for inválido, cria/retorna as configurações padrão.

    Returns:
        dict: Dicionário contendo todas as configurações da aplicação.
    """
    defaults = get_default_configs()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if not isinstance(data, dict):
                    raise TypeError("Conteúdo JSON não é um objeto.")
                merged = {**defaults, **data}
                # Mescla dicionário de hotkeys para preservar novas ações padrão
                saved_hotkeys = data.get("hotkeys")
                if isinstance(saved_hotkeys, dict):
                    merged["hotkeys"] = {**DEFAULT_HOTKEYS, **saved_hotkeys}
                return merged
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao ler JSON: %s. Usando padrões.", e)
            return defaults

    save_all_configs(defaults)
    return defaults


def save_all_configs(configs):
    """
    Salva o dicionário completo de configurações no disco em formato JSON UTF-8
    utilizando escrita atômica (arquivo temporário + os.replace) para evitar corrupção.

    Args:
        configs (dict): Dicionário com as configurações a serem salvas.
    """
    tmp_path = None
    try:
        target_dir = os.path.dirname(CONFIG_FILE) or BASE_DIR
        os.makedirs(target_dir, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target_dir,
            prefix="pip_config_",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = tmp_file.name
            json.dump(configs, tmp_file, indent=4, ensure_ascii=False)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, CONFIG_FILE)
        tmp_path = None
    except Exception as e:  # noqa: BLE001
        logger.error("Erro ao salvar configurações: %s", e)
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


# ==========================================
# Geometria Multi-Monitor
# ==========================================
def is_rect_visible_on_screens(x, y, width, height, screens=None):
    """
    Verifica se um retângulo (x, y, width, height) possui interseção útil
    com qualquer monitor disponível (suportando coordenadas negativas em multi-monitor).

    Args:
        x (int): Posição X da janela.
        y (int): Posição Y da janela.
        width (int): Largura da janela.
        height (int): Altura da janela.
        screens (list, optional): Lista de QScreen (usa QGuiApplication.screens() por padrão).

    Returns:
        bool: True se pelo menos uma área mínima da janela está visível em alguma tela.
    """
    from PyQt6.QtCore import QRect
    from PyQt6.QtGui import QGuiApplication

    if screens is None:
        screens = QGuiApplication.screens()
    if not screens:
        return True

    win_rect = QRect(int(x), int(y), max(1, int(width)), max(1, int(height)))
    min_visible = min(50, max(1, min(width, height) // 2))

    for screen in screens:
        inter = win_rect.intersected(screen.geometry())
        if inter.width() >= min_visible and inter.height() >= min_visible:
            return True
    return False


def _find_target_screen(x, y, width, height, screens=None):
    """
    Seleciona o monitor mais apropriado para um retângulo (x, y, width, height):
    1. O monitor que contém o centro do retângulo;
    2. Caso contrário, o monitor com maior área de interseção;
    3. Caso esteja totalmente fora de todos os monitores, o monitor mais próximo.
    """
    from PyQt6.QtCore import QPoint, QRect
    from PyQt6.QtGui import QGuiApplication

    if screens is None:
        screens = QGuiApplication.screens()
    if not screens:
        return None

    w = max(1, int(width))
    h = max(1, int(height))
    cx = int(x) + w // 2
    cy = int(y) + h // 2
    center = QPoint(cx, cy)

    for screen in screens:
        if screen.geometry().contains(center):
            return screen

    win_rect = QRect(int(x), int(y), w, h)
    best_screen = None
    best_area = 0
    for screen in screens:
        inter = win_rect.intersected(screen.geometry())
        if not inter.isEmpty():
            area = inter.width() * inter.height()
            if area > best_area:
                best_area = area
                best_screen = screen
    if best_screen is not None:
        return best_screen

    best_dist = None
    for screen in screens:
        g = screen.geometry()
        dx = max(g.x() - cx, 0, cx - (g.x() + g.width()))
        dy = max(g.y() - cy, 0, cy - (g.y() + g.height()))
        dist_sq = dx * dx + dy * dy
        if best_dist is None or dist_sq < best_dist:
            best_dist = dist_sq
            best_screen = screen
    return best_screen


def clamp_rect_to_screens(x, y, width, height, screens=None):
    """
    Ajusta (x, y) para manter o retângulo completamente dentro da área útil
    (availableGeometry, respeitando a barra de tarefas) do monitor correspondente.
    Suporta múltiplos monitores e coordenadas negativas.
    """
    target = _find_target_screen(x, y, width, height, screens=screens)
    if target is None:
        return int(x), int(y)

    geo = target.availableGeometry()
    w = max(1, int(width))
    h = max(1, int(height))

    min_x = geo.x()
    max_x = geo.x() + max(0, geo.width() - w)
    min_y = geo.y()
    max_y = geo.y() + max(0, geo.height() - h)

    clamped_x = max(min_x, min(int(x), max_x))
    clamped_y = max(min_y, min(int(y), max_y))
    return clamped_x, clamped_y


CORNER_ORDER = ("top_left", "top_right", "bottom_right", "bottom_left")


def get_screen_corner_pos(x, y, width, height, corner, margin=12, screens=None):
    """
    Calcula a posição (cx, cy) para encaixar o widget em um dos 4 cantos da área útil
    (respeitando a barra de tarefas) do monitor onde o widget se encontra.
    """
    target = _find_target_screen(x, y, width, height, screens=screens)
    if target is None:
        return int(x), int(y)

    geo = target.availableGeometry()
    w = max(1, int(width))
    h = max(1, int(height))
    m = max(0, int(margin))

    left_x = geo.x() + min(m, max(0, geo.width() - w))
    right_x = geo.x() + max(0, geo.width() - w - m)
    top_y = geo.y() + min(m, max(0, geo.height() - h))
    bottom_y = geo.y() + max(0, geo.height() - h - m)

    coords = {
        "top_left": (left_x, top_y),
        "top_right": (right_x, top_y),
        "bottom_right": (right_x, bottom_y),
        "bottom_left": (left_x, bottom_y),
    }
    return coords.get(str(corner), (left_x, top_y))


def get_next_corner_pos(x, y, width, height, margin=12, screens=None):
    """
    Identifica o canto mais próximo da posição atual e retorna (corner_name, nx, ny)
    para o próximo canto no sentido horário.
    """
    positions = {
        c: get_screen_corner_pos(x, y, width, height, c, margin=margin, screens=screens)
        for c in CORNER_ORDER
    }
    closest = min(
        CORNER_ORDER,
        key=lambda c: (positions[c][0] - int(x)) ** 2 + (positions[c][1] - int(y)) ** 2,
    )
    next_idx = (CORNER_ORDER.index(closest) + 1) % len(CORNER_ORDER)
    next_corner = CORNER_ORDER[next_idx]
    nx, ny = positions[next_corner]
    return next_corner, nx, ny


def set_window_exclude_from_capture(hwnd: int, exclude: bool) -> bool:
    """
    Aplica/remove WDA_EXCLUDEFROMCAPTURE (0x11) na janela via Win32 SetWindowDisplayAffinity
    para ocultá-la de gravações e compartilhamentos de tela no Windows 10 2004+/11.
    Retorna True se aplicado com sucesso; False em outras plataformas ou em caso de erro.
    """
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        import ctypes

        wda_none = 0x00000000
        wda_exclude_from_capture = 0x00000011
        affinity = wda_exclude_from_capture if exclude else wda_none
        result = ctypes.windll.user32.SetWindowDisplayAffinity(int(hwnd), affinity)
        return bool(result)
    except Exception as e:  # noqa: BLE001
        logger.debug("Falha ao aplicar SetWindowDisplayAffinity: %s", e)
        return False


def get_valid_window_pos(saved_x, saved_y, width, height, screens=None):
    """
    Retorna (saved_x, saved_y) se a posição estiver visível em qualquer tela conectada;
    caso contrário retorna a posição centralizada no monitor principal.
    """
    from PyQt6.QtGui import QGuiApplication

    if screens is None:
        screens = QGuiApplication.screens()

    if (
        saved_x is not None
        and saved_y is not None
        and is_rect_visible_on_screens(saved_x, saved_y, width, height, screens)
    ):
        return int(saved_x), int(saved_y)

    primary = QGuiApplication.primaryScreen()
    if primary is not None:
        geo = primary.availableGeometry()
        return (
            geo.x() + max(0, (geo.width() - width) // 2),
            geo.y() + max(0, (geo.height() - height) // 2),
        )
    return 100, 100


def resource_path(relative_path):
    """
    Retorna o caminho absoluto para o recurso, funcionando tanto no ambiente de
    desenvolvimento quanto no executável empacotado pelo PyInstaller.

    Args:
        relative_path (str): Caminho relativo do recurso (ex: 'assets/icon.png').

    Returns:
        str: Caminho absoluto para o recurso.
    """
    try:
        base_path = sys._MEIPASS  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


@contextmanager
def block_signals(*widgets):
    """
    Context manager que bloqueia os sinais de um ou mais widgets Qt,
    evitando que setters disparem eventos durante alterações em lote.
    """
    prev_states = [w.blockSignals(True) for w in widgets]
    try:
        yield
    finally:
        for w, prev in zip(widgets, prev_states, strict=False):
            w.blockSignals(prev)
