import os
import shutil
import uuid

import utils.functions as uf
from classes.core.video_processor import SUPPORTED_MODES
from utils.logger import get_logger

logger = get_logger("avatar_manager")

VALID_AVATAR_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

AVATAR_MODE_DEFAULT = ""
AVATAR_MODE_DEFAULT_LABEL = "Padrão (Câmera)"
AVATAR_MODE_UI_OPTIONS = [AVATAR_MODE_DEFAULT_LABEL, *SUPPORTED_MODES]

DEFAULT_AVATAR_SIZE = 300
MIN_AVATAR_SIZE = 120
MAX_AVATAR_SIZE = 2000

AVATAR_BORDER_MODE_DEFAULT = ""
AVATAR_BORDER_MODE_SOLID = "Cor Sólida"
AVATAR_BORDER_MODE_AUDIO = "Sinalizador de Áudio"

AVATAR_BORDER_MODE_DEFAULT_LABEL = "Padrão (Aparência)"
AVATAR_BORDER_MODE_UI_OPTIONS = [
    AVATAR_BORDER_MODE_DEFAULT_LABEL,
    AVATAR_BORDER_MODE_SOLID,
    AVATAR_BORDER_MODE_AUDIO,
]

_VALID_BORDER_MODES = {
    AVATAR_BORDER_MODE_DEFAULT,
    AVATAR_BORDER_MODE_SOLID,
    AVATAR_BORDER_MODE_AUDIO,
}

AVATAR_BG_MODE_DEFAULT = ""
AVATAR_BG_MODE_TRANSPARENT = "Transparente"
AVATAR_BG_MODE_SOLID = "Cor Sólida"
AVATAR_BG_MODE_GRADIENT = "Gradiente"
AVATAR_BG_MODE_IMAGE = "Imagem"

AVATAR_BG_MODE_DEFAULT_LABEL = "Padrão (Aparência)"
AVATAR_BG_GLOBAL_UI_OPTIONS = [
    AVATAR_BG_MODE_TRANSPARENT,
    AVATAR_BG_MODE_SOLID,
    AVATAR_BG_MODE_GRADIENT,
    AVATAR_BG_MODE_IMAGE,
]
AVATAR_BG_ITEM_UI_OPTIONS = [
    AVATAR_BG_MODE_DEFAULT_LABEL,
    *AVATAR_BG_GLOBAL_UI_OPTIONS,
]

_VALID_BG_MODES = {
    AVATAR_BG_MODE_DEFAULT,
    AVATAR_BG_MODE_TRANSPARENT,
    AVATAR_BG_MODE_SOLID,
    AVATAR_BG_MODE_GRADIENT,
    AVATAR_BG_MODE_IMAGE,
}


def avatar_mode_to_ui_label(mode: str | None) -> str:
    """Converte o formato interno do avatar para o rótulo exibido na UI."""
    if mode in SUPPORTED_MODES:
        return str(mode)
    return AVATAR_MODE_DEFAULT_LABEL


def ui_label_to_avatar_mode(label: str | None) -> str:
    """Converte o rótulo de formato selecionado na UI para o valor interno persistido."""
    if label in SUPPORTED_MODES:
        return str(label)
    return AVATAR_MODE_DEFAULT


def border_mode_to_ui_label(mode: str | None) -> str:
    """Converte o valor interno de border_mode do avatar para o rótulo exibido na UI."""
    if mode in (AVATAR_BORDER_MODE_SOLID, AVATAR_BORDER_MODE_AUDIO):
        return mode
    return AVATAR_BORDER_MODE_DEFAULT_LABEL


def ui_label_to_border_mode(label: str | None) -> str:
    """Converte o rótulo selecionado na UI para o valor interno persistido."""
    if label in (AVATAR_BORDER_MODE_SOLID, AVATAR_BORDER_MODE_AUDIO):
        return label
    return AVATAR_BORDER_MODE_DEFAULT


def bg_mode_to_ui_label(mode: str | None) -> str:
    """Converte o modo de fundo interno do avatar para o rótulo exibido na UI."""
    if mode in AVATAR_BG_GLOBAL_UI_OPTIONS:
        return str(mode)
    return AVATAR_BG_MODE_DEFAULT_LABEL


def ui_label_to_bg_mode(label: str | None) -> str:
    """Converte o rótulo de fundo selecionado na UI para o valor interno persistido."""
    if label in AVATAR_BG_GLOBAL_UI_OPTIONS:
        return str(label)
    return AVATAR_BG_MODE_DEFAULT


def _default_name_from_path(path: str) -> str:
    stem = os.path.splitext(os.path.basename(path))[0].strip()
    return stem or "Avatar"


def _norm_path(path: str) -> str:
    if not path:
        return ""
    return os.path.normcase(os.path.abspath(path))


def _clamp_int(value, min_val: int, max_val: int, default: int) -> int:
    try:
        return max(min_val, min(max_val, int(value)))
    except (ValueError, TypeError):
        return default


def normalize_avatar(entry: dict) -> dict:
    """Normaliza e valida um dicionário de avatar garantindo todas as chaves esperadas."""
    raw = entry if isinstance(entry, dict) else {}
    path = str(raw.get("path", "") or "").strip()
    avatar_id = str(raw.get("id", "") or "").strip() or uuid.uuid4().hex[:12]
    name = str(raw.get("name", "") or "").strip() or _default_name_from_path(path)
    zoom = _clamp_int(raw.get("zoom", 100), 100, 500, 100)
    pan_x = _clamp_int(raw.get("pan_x", 50), 0, 100, 50)
    pan_y = _clamp_int(raw.get("pan_y", 50), 0, 100, 50)
    mirror = bool(raw.get("mirror", False))

    mode = str(raw.get("mode", "") or "").strip()
    if mode not in SUPPORTED_MODES:
        mode = AVATAR_MODE_DEFAULT

    size = _clamp_int(
        raw.get("size", DEFAULT_AVATAR_SIZE),
        MIN_AVATAR_SIZE,
        MAX_AVATAR_SIZE,
        DEFAULT_AVATAR_SIZE,
    )

    border_mode = str(raw.get("border_mode", "") or "").strip()
    if border_mode not in _VALID_BORDER_MODES:
        border_mode = AVATAR_BORDER_MODE_DEFAULT

    border_color = str(raw.get("border_color", "") or "").strip()

    bg_mode = str(raw.get("bg_mode", "") or "").strip()
    if bg_mode not in _VALID_BG_MODES:
        bg_mode = AVATAR_BG_MODE_DEFAULT
    bg_color = str(raw.get("bg_color", "") or "").strip()
    bg_color_2 = str(raw.get("bg_color_2", "") or "").strip()
    bg_image = str(raw.get("bg_image", "") or "").strip()
    talking_path = str(raw.get("talking_path", "") or "").strip()
    pngtuber_bounce = bool(raw.get("pngtuber_bounce", True))

    return {
        "id": avatar_id,
        "name": name,
        "path": path,
        "talking_path": talking_path,
        "pngtuber_bounce": pngtuber_bounce,
        "zoom": zoom,
        "pan_x": pan_x,
        "pan_y": pan_y,
        "mirror": mirror,
        "mode": mode,
        "size": size,
        "border_mode": border_mode,
        "border_color": border_color,
        "bg_mode": bg_mode,
        "bg_color": bg_color,
        "bg_color_2": bg_color_2,
        "bg_image": bg_image,
    }


def _sync_flat_keys_from_avatar(configs: dict, avatar: dict | None) -> None:
    """Mantém as chaves planas legadas sincronizadas com o avatar selecionado."""
    if avatar is None:
        return
    configs["avatar_path"] = avatar["path"]
    configs["avatar_talking_path"] = avatar.get("talking_path", "")
    configs["avatar_pngtuber_bounce"] = bool(avatar.get("pngtuber_bounce", True))
    configs["avatar_zoom"] = avatar["zoom"]
    configs["avatar_pan_x"] = avatar["pan_x"]
    configs["avatar_pan_y"] = avatar["pan_y"]
    configs["avatar_mirror"] = avatar["mirror"]
    configs["avatar_mode"] = avatar["mode"]
    configs["avatar_size"] = avatar["size"]
    configs["avatar_border_mode"] = avatar["border_mode"]
    configs["avatar_border_color"] = avatar["border_color"]
    configs["avatar_item_bg_mode"] = avatar["bg_mode"]
    configs["avatar_item_bg_color"] = avatar["bg_color"]
    configs["avatar_item_bg_color_2"] = avatar["bg_color_2"]
    configs["avatar_item_bg_image"] = avatar["bg_image"]


class AvatarManager:
    """
    Gerencia a biblioteca de avatares salvos do usuário:
    - Importação (single/batch) com cópia segura para AVATAR_DIR
    - Migração automática de `avatar_path` legado e imagens existentes em AVATAR_DIR
    - Seleção, edição individual (nome, zoom, pan X/Y, espelhar, borda) e remoção
    """

    @staticmethod
    def _resolve_avatar_dir(avatar_dir: str | None = None) -> str:
        return avatar_dir if avatar_dir is not None else uf.AVATAR_DIR

    @classmethod
    def sync_configs(cls, configs: dict, avatar_dir: str | None = None) -> bool:
        """
        Normaliza `configs["avatars"]`, migra legado caso necessário e garante
        consistência entre `selected_avatar_id` e as chaves legadas.
        """
        changed = False
        raw_list = configs.get("avatars")
        if not isinstance(raw_list, list):
            raw_list = []
            changed = True

        seen_ids: set[str] = set()
        avatars: list[dict] = []
        for item in raw_list:
            if not isinstance(item, dict):
                changed = True
                continue
            norm = normalize_avatar(item)
            if not norm["path"]:
                changed = True
                continue
            while norm["id"] in seen_ids:
                norm["id"] = uuid.uuid4().hex[:12]
                changed = True
            seen_ids.add(norm["id"])
            if norm != item:
                changed = True
            avatars.append(norm)

        existing_paths = {_norm_path(a["path"]) for a in avatars}

        # Migração de avatar_path legado caso exista em disco e ainda não esteja na biblioteca
        legacy_path = str(configs.get("avatar_path", "") or "").strip()
        if (
            legacy_path
            and os.path.isfile(legacy_path)
            and _norm_path(legacy_path) not in existing_paths
        ):
            migrated = normalize_avatar(
                {
                    "id": uuid.uuid4().hex[:12],
                    "name": _default_name_from_path(legacy_path),
                    "path": legacy_path,
                    "zoom": configs.get("avatar_zoom", 100),
                    "pan_x": configs.get("avatar_pan_x", 50),
                    "pan_y": configs.get("avatar_pan_y", 50),
                    "mirror": configs.get("avatar_mirror", False),
                    "mode": configs.get("avatar_mode", AVATAR_MODE_DEFAULT),
                    "size": configs.get("avatar_size", DEFAULT_AVATAR_SIZE),
                    "border_mode": configs.get("avatar_border_mode", ""),
                    "border_color": configs.get("avatar_border_color", ""),
                }
            )
            avatars.insert(0, migrated)
            existing_paths.add(_norm_path(legacy_path))
            if not configs.get("selected_avatar_id"):
                configs["selected_avatar_id"] = migrated["id"]
            changed = True

        # Na primeira inicialização, importa fotos que já estejam na pasta de avatares
        if not avatars and not configs.get("avatars_migrated", False):
            target_dir = cls._resolve_avatar_dir(avatar_dir)
            if os.path.isdir(target_dir):
                try:
                    for filename in sorted(os.listdir(target_dir)):
                        full_path = os.path.join(target_dir, filename)
                        ext = os.path.splitext(filename)[1].lower()
                        if (
                            os.path.isfile(full_path)
                            and ext in VALID_AVATAR_EXTENSIONS
                            and _norm_path(full_path) not in existing_paths
                        ):
                            entry = normalize_avatar(
                                {
                                    "id": uuid.uuid4().hex[:12],
                                    "name": _default_name_from_path(full_path),
                                    "path": full_path,
                                }
                            )
                            avatars.append(entry)
                            existing_paths.add(_norm_path(full_path))
                            changed = True
                except OSError as e:
                    logger.warning("Erro ao escanear diretório de avatares: %s", e)
            configs["avatars_migrated"] = True
            changed = True

        configs["avatars"] = avatars

        # Valida selected_avatar_id
        selected_id = str(configs.get("selected_avatar_id", "") or "").strip()
        valid_ids = {a["id"] for a in avatars}
        if avatars:
            if selected_id not in valid_ids:
                selected_id = avatars[0]["id"]
                configs["selected_avatar_id"] = selected_id
                changed = True
            selected = cls.get_avatar(configs, selected_id)
            _sync_flat_keys_from_avatar(configs, selected)
        else:
            if selected_id:
                configs["selected_avatar_id"] = ""
                changed = True

        return changed

    @staticmethod
    def get_avatars(configs: dict) -> list[dict]:
        avatars = configs.get("avatars")
        return avatars if isinstance(avatars, list) else []

    @classmethod
    def get_avatar(cls, configs: dict, avatar_id: str) -> dict | None:
        if not avatar_id:
            return None
        for item in cls.get_avatars(configs):
            if item.get("id") == avatar_id:
                return item
        return None

    @classmethod
    def get_selected_avatar(cls, configs: dict) -> dict | None:
        selected_id = str(configs.get("selected_avatar_id", "") or "").strip()
        found = cls.get_avatar(configs, selected_id)
        if found is not None:
            return found
        avatars = cls.get_avatars(configs)
        return avatars[0] if avatars else None

    @classmethod
    def _copy_to_avatar_dir(
        cls, source_path: str, avatar_id: str, avatar_dir: str
    ) -> str:
        os.makedirs(avatar_dir, exist_ok=True)
        src_abs = os.path.abspath(source_path)
        dir_abs = os.path.abspath(avatar_dir)

        # Se o arquivo já está dentro de AVATAR_DIR e ainda não é usado por outro avatar, reutiliza
        filename = os.path.basename(src_abs)
        dest_path = os.path.join(dir_abs, filename)

        if _norm_path(src_abs) == _norm_path(dest_path):
            return dest_path

        if os.path.exists(dest_path):
            stem, ext = os.path.splitext(filename)
            dest_path = os.path.join(dir_abs, f"{stem}_{avatar_id[:6]}{ext}")

        shutil.copy2(src_abs, dest_path)
        return dest_path

    @classmethod
    def add_avatar(
        cls,
        configs: dict,
        source_path: str,
        *,
        name: str | None = None,
        avatar_dir: str | None = None,
        select: bool = True,
    ) -> dict | None:
        """Copia uma foto para AVATAR_DIR, registra na biblioteca e retorna o novo avatar."""
        source_path = (source_path or "").strip()
        if not source_path or not os.path.isfile(source_path):
            return None

        ext = os.path.splitext(source_path)[1].lower()
        if ext not in VALID_AVATAR_EXTENSIONS:
            logger.warning("Extensão de avatar não suportada: %s", source_path)
            return None

        target_dir = cls._resolve_avatar_dir(avatar_dir)
        avatar_id = uuid.uuid4().hex[:12]

        try:
            dest_path = cls._copy_to_avatar_dir(source_path, avatar_id, target_dir)
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao copiar avatar '%s': %s", source_path, e)
            return None

        entry = normalize_avatar(
            {
                "id": avatar_id,
                "name": (name or "").strip() or _default_name_from_path(source_path),
                "path": dest_path,
                "zoom": 100,
                "pan_x": 50,
                "pan_y": 50,
                "mirror": False,
                "mode": AVATAR_MODE_DEFAULT,
                "size": DEFAULT_AVATAR_SIZE,
                "border_mode": AVATAR_BORDER_MODE_DEFAULT,
                "border_color": "",
            }
        )

        avatars = configs.get("avatars")
        if not isinstance(avatars, list):
            avatars = []
            configs["avatars"] = avatars
        avatars.append(entry)
        configs["avatars_migrated"] = True

        if select or not configs.get("selected_avatar_id"):
            configs["selected_avatar_id"] = entry["id"]
            _sync_flat_keys_from_avatar(configs, entry)

        return entry

    @classmethod
    def add_avatars(
        cls,
        configs: dict,
        source_paths: list[str],
        *,
        avatar_dir: str | None = None,
    ) -> list[dict]:
        """Adiciona múltiplas fotos de uma vez, selecionando a última adicionada."""
        added: list[dict] = []
        for path in source_paths:
            entry = cls.add_avatar(configs, path, avatar_dir=avatar_dir, select=False)
            if entry is not None:
                added.append(entry)

        if added:
            configs["selected_avatar_id"] = added[-1]["id"]
            _sync_flat_keys_from_avatar(configs, added[-1])
        return added

    @classmethod
    def select_avatar(cls, configs: dict, avatar_id: str) -> dict | None:
        """Define o avatar ativo e sincroniza as chaves legadas."""
        entry = cls.get_avatar(configs, avatar_id)
        if entry is None:
            return None
        configs["selected_avatar_id"] = entry["id"]
        _sync_flat_keys_from_avatar(configs, entry)
        return entry

    @classmethod
    def update_avatar(cls, configs: dict, avatar_id: str, **updates) -> dict | None:
        """Atualiza campos individuais de um avatar específico."""
        avatars = cls.get_avatars(configs)
        for idx, item in enumerate(avatars):
            if item.get("id") == avatar_id:
                merged = dict(item)
                for key in (
                    "name",
                    "zoom",
                    "pan_x",
                    "pan_y",
                    "mirror",
                    "mode",
                    "size",
                    "border_mode",
                    "border_color",
                    "bg_mode",
                    "bg_color",
                    "bg_color_2",
                    "bg_image",
                    "talking_path",
                    "pngtuber_bounce",
                ):
                    if key in updates:
                        merged[key] = updates[key]
                normalized = normalize_avatar(merged)
                avatars[idx] = normalized
                if configs.get("selected_avatar_id") == avatar_id:
                    _sync_flat_keys_from_avatar(configs, normalized)
                return normalized
        return None

    @classmethod
    def remove_avatar(
        cls,
        configs: dict,
        avatar_id: str,
        *,
        avatar_dir: str | None = None,
        delete_file: bool = True,
    ) -> bool:
        """Remove um avatar da biblioteca (e apaga sua cópia gerenciada em AVATAR_DIR)."""
        avatars = cls.get_avatars(configs)
        target_idx = -1
        for idx, item in enumerate(avatars):
            if item.get("id") == avatar_id:
                target_idx = idx
                break
        if target_idx == -1:
            return False

        removed = avatars.pop(target_idx)
        removed_paths = [
            p
            for p in (removed.get("path", ""), removed.get("talking_path", ""))
            if p and os.path.isfile(p)
        ]

        if delete_file and removed_paths:
            target_dir = os.path.abspath(cls._resolve_avatar_dir(avatar_dir))
            for removed_path in removed_paths:
                still_referenced = any(
                    _norm_path(a.get("path", "")) == _norm_path(removed_path)
                    or _norm_path(a.get("talking_path", ""))
                    == _norm_path(removed_path)
                    for a in avatars
                )
                try:
                    common = os.path.commonpath(
                        [os.path.abspath(removed_path), target_dir]
                    )
                except ValueError:
                    common = ""
                if not still_referenced and _norm_path(common) == _norm_path(
                    target_dir
                ):
                    try:
                        os.remove(removed_path)
                    except OSError as e:
                        logger.warning(
                            "Não foi possível remover arquivo de avatar: %s", e
                        )

        if configs.get("selected_avatar_id") == avatar_id:
            if avatars:
                next_idx = min(target_idx, len(avatars) - 1)
                next_avatar = avatars[next_idx]
                configs["selected_avatar_id"] = next_avatar["id"]
                _sync_flat_keys_from_avatar(configs, next_avatar)
            else:
                configs["selected_avatar_id"] = ""
                configs["avatar_path"] = ""
                configs["avatar_talking_path"] = ""
                configs["avatar_pngtuber_bounce"] = True
                configs["use_avatar"] = False
                configs["avatar_zoom"] = 100
                configs["avatar_pan_x"] = 50
                configs["avatar_pan_y"] = 50
                configs["avatar_mirror"] = False
                configs["avatar_mode"] = AVATAR_MODE_DEFAULT
                configs["avatar_size"] = DEFAULT_AVATAR_SIZE
                configs["avatar_border_mode"] = AVATAR_BORDER_MODE_DEFAULT
                configs["avatar_border_color"] = ""
                configs["avatar_item_bg_mode"] = AVATAR_BG_MODE_DEFAULT
                configs["avatar_item_bg_color"] = ""
                configs["avatar_item_bg_color_2"] = ""
                configs["avatar_item_bg_image"] = ""

        return True

    @classmethod
    def import_talking_image(
        cls,
        configs: dict,
        avatar_id: str,
        source_path: str,
        *,
        avatar_dir: str | None = None,
    ) -> str:
        """Importa a imagem secundária (falando) para modo PNGTuber de um avatar."""
        source_path = (source_path or "").strip()
        if not source_path or not os.path.isfile(source_path):
            return ""
        ext = os.path.splitext(source_path)[1].lower()
        if ext not in VALID_AVATAR_EXTENSIONS:
            return ""
        if cls.get_avatar(configs, avatar_id) is None:
            return ""
        target_dir = cls._resolve_avatar_dir(avatar_dir)
        try:
            dest_path = cls._copy_to_avatar_dir(
                source_path, f"talk_{uuid.uuid4().hex[:8]}", target_dir
            )
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao copiar imagem PNGTuber '%s': %s", source_path, e)
            return ""
        cls.update_avatar(configs, avatar_id, talking_path=dest_path)
        return dest_path

    @classmethod
    def import_custom_mask(
        cls, source_path: str, *, mask_dir: str | None = None
    ) -> str:
        """Copia uma máscara PNG personalizada para CUSTOM_MASK_DIR e retorna o caminho."""
        source_path = (source_path or "").strip()
        if not source_path or not os.path.isfile(source_path):
            return ""
        ext = os.path.splitext(source_path)[1].lower()
        if ext not in {".png", ".webp"}:
            return ""
        target_dir = mask_dir if mask_dir is not None else uf.CUSTOM_MASK_DIR
        try:
            return cls._copy_to_avatar_dir(
                source_path, f"mask_{uuid.uuid4().hex[:8]}", target_dir
            )
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao copiar máscara personalizada '%s': %s", source_path, e)
            return ""

    @classmethod
    def import_background_image(
        cls, source_path: str, *, bg_dir: str | None = None
    ) -> str:
        """Copia uma imagem de fundo para BACKGROUND_DIR e retorna o caminho persistido."""
        source_path = (source_path or "").strip()
        if not source_path or not os.path.isfile(source_path):
            return ""
        ext = os.path.splitext(source_path)[1].lower()
        if ext not in VALID_AVATAR_EXTENSIONS:
            return ""
        target_dir = bg_dir if bg_dir is not None else uf.BACKGROUND_DIR
        try:
            return cls._copy_to_avatar_dir(
                source_path, uuid.uuid4().hex[:12], target_dir
            )
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao copiar imagem de fundo '%s': %s", source_path, e)
            return ""
