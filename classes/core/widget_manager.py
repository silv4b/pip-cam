import os
import shutil
import uuid

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap

import utils.functions as uf
from classes.core.avatar_manager import (
    AVATAR_BG_GLOBAL_UI_OPTIONS,
    AVATAR_BG_MODE_DEFAULT,
    AVATAR_BG_MODE_TRANSPARENT,
    AVATAR_BORDER_MODE_AUDIO,
    AVATAR_BORDER_MODE_DEFAULT,
    AVATAR_BORDER_MODE_SOLID,
    AVATAR_MODE_DEFAULT,
)
from classes.core.background_processor import (
    VBG_ENGINE_AI,
    VBG_MODE_NONE,
    VIRTUAL_BG_ENGINES,
    VIRTUAL_BG_MODES,
)
from classes.core.video_processor import (
    BORDER_STYLE_SOLID,
    BORDER_STYLES,
    SUPPORTED_MODES,
    VIDEO_FILTER_NATURAL,
    VIDEO_FILTERS,
)
from utils.logger import get_logger

logger = get_logger("widget_manager")

DEFAULT_WIDGET_SIZE = 300
MIN_WIDGET_PRESET_SIZE = 120
MAX_WIDGET_PRESET_SIZE = 2000

_VALID_BORDER_MODES = {AVATAR_BORDER_MODE_SOLID, AVATAR_BORDER_MODE_AUDIO}
_VALID_AVATAR_BORDER_MODES = {
    AVATAR_BORDER_MODE_DEFAULT,
    AVATAR_BORDER_MODE_SOLID,
    AVATAR_BORDER_MODE_AUDIO,
}
_VALID_AVATAR_BG_ITEM_MODES = {
    AVATAR_BG_MODE_DEFAULT,
    *AVATAR_BG_GLOBAL_UI_OPTIONS,
}


def _clamp_int(value, min_val: int, max_val: int, default: int) -> int:
    try:
        return max(min_val, min(max_val, int(value)))
    except (ValueError, TypeError):
        return default


def _norm_color(value, default: str = "") -> str:
    txt = str(value or "").strip()
    return txt.lower() if txt else default.lower()


def _norm_path(path: str) -> str:
    if not path:
        return ""
    return os.path.normcase(os.path.abspath(path))


def normalize_widget_settings(raw: dict | None) -> dict:
    """
    Normaliza e valida o snapshot completo de configurações de um widget salvo,
    garantindo tipos consistentes para comparação de modificações (dirty check).
    """
    src = raw if isinstance(raw, dict) else {}

    mode = str(src.get("mode", "Círculo") or "Círculo").strip()
    if mode not in SUPPORTED_MODES:
        mode = "Círculo"

    size = _clamp_int(
        src.get("size", DEFAULT_WIDGET_SIZE),
        MIN_WIDGET_PRESET_SIZE,
        MAX_WIDGET_PRESET_SIZE,
        DEFAULT_WIDGET_SIZE,
    )
    zoom = _clamp_int(src.get("zoom", 100), 100, 500, 100)
    pan_x = _clamp_int(src.get("pan_x", 50), 0, 100, 50)
    pan_y = _clamp_int(src.get("pan_y", 50), 0, 100, 50)
    mirror_video = bool(src.get("mirror_video", True))
    raw_rot = src.get("camera_rotation", 0)
    try:
        camera_rotation = int(raw_rot) if int(raw_rot) in (0, 90, 180, 270) else 0
    except (ValueError, TypeError):
        camera_rotation = 0
    auto_framing = bool(src.get("auto_framing", False))
    camera_name = str(src.get("camera_name", "") or "").strip()

    use_avatar = bool(src.get("use_avatar", False))
    selected_avatar_id = str(src.get("selected_avatar_id", "") or "").strip()
    avatar_talking_path = str(src.get("avatar_talking_path", "") or "").strip()
    avatar_pngtuber_bounce = bool(src.get("avatar_pngtuber_bounce", True))
    avatar_mode = str(src.get("avatar_mode", "") or "").strip()
    if avatar_mode not in SUPPORTED_MODES:
        avatar_mode = AVATAR_MODE_DEFAULT
    avatar_size = _clamp_int(
        src.get("avatar_size", DEFAULT_WIDGET_SIZE),
        MIN_WIDGET_PRESET_SIZE,
        MAX_WIDGET_PRESET_SIZE,
        DEFAULT_WIDGET_SIZE,
    )
    avatar_zoom = _clamp_int(src.get("avatar_zoom", 100), 100, 500, 100)
    avatar_pan_x = _clamp_int(src.get("avatar_pan_x", 50), 0, 100, 50)
    avatar_pan_y = _clamp_int(src.get("avatar_pan_y", 50), 0, 100, 50)
    avatar_mirror = bool(src.get("avatar_mirror", False))

    avatar_border_mode = str(src.get("avatar_border_mode", "") or "").strip()
    if avatar_border_mode not in _VALID_AVATAR_BORDER_MODES:
        avatar_border_mode = AVATAR_BORDER_MODE_DEFAULT
    avatar_border_color = (
        _norm_color(src.get("avatar_border_color", ""))
        if avatar_border_mode == AVATAR_BORDER_MODE_SOLID
        else ""
    )

    avatar_item_bg_mode = str(src.get("avatar_item_bg_mode", "") or "").strip()
    if avatar_item_bg_mode not in _VALID_AVATAR_BG_ITEM_MODES:
        avatar_item_bg_mode = AVATAR_BG_MODE_DEFAULT
    avatar_item_bg_color = _norm_color(src.get("avatar_item_bg_color", ""))
    avatar_item_bg_color_2 = _norm_color(src.get("avatar_item_bg_color_2", ""))
    avatar_item_bg_image = str(src.get("avatar_item_bg_image", "") or "").strip()

    border_mode = str(
        src.get("border_mode", AVATAR_BORDER_MODE_SOLID) or AVATAR_BORDER_MODE_SOLID
    ).strip()
    if border_mode not in _VALID_BORDER_MODES:
        border_mode = AVATAR_BORDER_MODE_SOLID

    show_border = bool(src.get("show_border", True))
    border_style = str(
        src.get("border_style", BORDER_STYLE_SOLID) or BORDER_STYLE_SOLID
    ).strip()
    if border_style not in BORDER_STYLES:
        border_style = BORDER_STYLE_SOLID

    border_color = _norm_color(src.get("border_color", "#5b7cfa"), "#5b7cfa")
    border_color_2 = _norm_color(src.get("border_color_2", "#a855f7"), "#a855f7")
    border_gradient_angle = _clamp_int(src.get("border_gradient_angle", 45), 0, 360, 45)
    border_gradient_animate = bool(src.get("border_gradient_animate", False))
    border_gradient_speed = _clamp_int(src.get("border_gradient_speed", 2), 1, 10, 2)
    border_width = _clamp_int(src.get("border_width", 6), 2, 14, 6)

    audio_idle_color = _norm_color(src.get("audio_idle_color", "#2d2d2d"), "#2d2d2d")
    audio_active_color = _norm_color(
        src.get("audio_active_color", "#2ecc71"), "#2ecc71"
    )
    audio_glow = bool(src.get("audio_glow", True))
    audio_reactive_pulse = bool(src.get("audio_reactive_pulse", False))

    corner_radius = _clamp_int(src.get("corner_radius", 25), 0, 60, 25)
    drop_shadow = bool(src.get("drop_shadow", False))
    widget_opacity = _clamp_int(src.get("widget_opacity", 100), 30, 100, 100)
    click_through_opacity = _clamp_int(
        src.get("click_through_opacity", 65), 20, 100, 65
    )
    show_mute_badge = bool(src.get("show_mute_badge", True))
    lower_third_enabled = bool(src.get("lower_third_enabled", False))
    lower_third_title = str(src.get("lower_third_title", "") or "").strip()
    lower_third_subtitle = str(src.get("lower_third_subtitle", "") or "").strip()
    lower_third_color = _norm_color(src.get("lower_third_color", "#0f1117"), "#0f1117")
    custom_mask_path = str(src.get("custom_mask_path", "") or "").strip()

    avatar_bg_mode = str(
        src.get("avatar_bg_mode", AVATAR_BG_MODE_TRANSPARENT)
        or AVATAR_BG_MODE_TRANSPARENT
    ).strip()
    if avatar_bg_mode not in AVATAR_BG_GLOBAL_UI_OPTIONS:
        avatar_bg_mode = AVATAR_BG_MODE_TRANSPARENT
    avatar_bg_color = _norm_color(src.get("avatar_bg_color", "#161a24"), "#161a24")
    avatar_bg_color_2 = _norm_color(src.get("avatar_bg_color_2", "#5b7cfa"), "#5b7cfa")
    avatar_bg_image = str(src.get("avatar_bg_image", "") or "").strip()

    video_filter = str(
        src.get("video_filter", VIDEO_FILTER_NATURAL) or VIDEO_FILTER_NATURAL
    ).strip()
    if video_filter not in VIDEO_FILTERS:
        video_filter = VIDEO_FILTER_NATURAL
    video_brightness = _clamp_int(src.get("video_brightness", 0), -50, 50, 0)
    video_contrast = _clamp_int(src.get("video_contrast", 100), 50, 150, 100)
    video_saturation = _clamp_int(src.get("video_saturation", 100), 0, 200, 100)

    virtual_bg_mode = str(
        src.get("virtual_bg_mode", VBG_MODE_NONE) or VBG_MODE_NONE
    ).strip()
    if virtual_bg_mode not in VIRTUAL_BG_MODES:
        virtual_bg_mode = VBG_MODE_NONE
    virtual_bg_engine = str(
        src.get("virtual_bg_engine", VBG_ENGINE_AI) or VBG_ENGINE_AI
    ).strip()
    if virtual_bg_engine not in VIRTUAL_BG_ENGINES:
        virtual_bg_engine = VBG_ENGINE_AI
    virtual_bg_blur = _clamp_int(src.get("virtual_bg_blur", 21), 5, 55, 21)
    virtual_bg_color = _norm_color(src.get("virtual_bg_color", "#161a24"), "#161a24")
    virtual_bg_color_2 = _norm_color(
        src.get("virtual_bg_color_2", "#5b7cfa"), "#5b7cfa"
    )
    virtual_bg_image = str(src.get("virtual_bg_image", "") or "").strip()
    virtual_bg_chroma_color = _norm_color(
        src.get("virtual_bg_chroma_color", "#00ff00"), "#00ff00"
    )
    virtual_bg_chroma_tolerance = _clamp_int(
        src.get("virtual_bg_chroma_tolerance", 45), 5, 100, 45
    )

    hide_toolbar = bool(src.get("hide_toolbar", False))
    starts_muted = bool(src.get("starts_muted", False))
    snap_to_edges = bool(src.get("snap_to_edges", True))
    keep_within_screen = bool(src.get("keep_within_screen", True))
    keep_camera_on_avatar = bool(src.get("keep_camera_on_avatar", False))
    freeze_brb_mode = bool(src.get("freeze_brb_mode", False))
    freeze_brb_text = str(src.get("freeze_brb_text", "Volto já") or "Volto já").strip()
    exclude_from_capture = bool(src.get("exclude_from_capture", False))

    return {
        "camera_name": camera_name,
        "mode": mode,
        "size": size,
        "zoom": zoom,
        "pan_x": pan_x,
        "pan_y": pan_y,
        "mirror_video": mirror_video,
        "camera_rotation": camera_rotation,
        "auto_framing": auto_framing,
        "use_avatar": use_avatar,
        "selected_avatar_id": selected_avatar_id,
        "avatar_talking_path": avatar_talking_path,
        "avatar_pngtuber_bounce": avatar_pngtuber_bounce,
        "avatar_mode": avatar_mode,
        "avatar_size": avatar_size,
        "avatar_zoom": avatar_zoom,
        "avatar_pan_x": avatar_pan_x,
        "avatar_pan_y": avatar_pan_y,
        "avatar_mirror": avatar_mirror,
        "avatar_border_mode": avatar_border_mode,
        "avatar_border_color": avatar_border_color,
        "avatar_item_bg_mode": avatar_item_bg_mode,
        "avatar_item_bg_color": avatar_item_bg_color,
        "avatar_item_bg_color_2": avatar_item_bg_color_2,
        "avatar_item_bg_image": avatar_item_bg_image,
        "border_mode": border_mode,
        "show_border": show_border,
        "border_style": border_style,
        "border_color": border_color,
        "border_color_2": border_color_2,
        "border_gradient_angle": border_gradient_angle,
        "border_gradient_animate": border_gradient_animate,
        "border_gradient_speed": border_gradient_speed,
        "border_width": border_width,
        "audio_idle_color": audio_idle_color,
        "audio_active_color": audio_active_color,
        "audio_glow": audio_glow,
        "audio_reactive_pulse": audio_reactive_pulse,
        "corner_radius": corner_radius,
        "drop_shadow": drop_shadow,
        "widget_opacity": widget_opacity,
        "click_through_opacity": click_through_opacity,
        "show_mute_badge": show_mute_badge,
        "lower_third_enabled": lower_third_enabled,
        "lower_third_title": lower_third_title,
        "lower_third_subtitle": lower_third_subtitle,
        "lower_third_color": lower_third_color,
        "custom_mask_path": custom_mask_path,
        "avatar_bg_mode": avatar_bg_mode,
        "avatar_bg_color": avatar_bg_color,
        "avatar_bg_color_2": avatar_bg_color_2,
        "avatar_bg_image": avatar_bg_image,
        "video_filter": video_filter,
        "video_brightness": video_brightness,
        "video_contrast": video_contrast,
        "video_saturation": video_saturation,
        "virtual_bg_mode": virtual_bg_mode,
        "virtual_bg_engine": virtual_bg_engine,
        "virtual_bg_blur": virtual_bg_blur,
        "virtual_bg_color": virtual_bg_color,
        "virtual_bg_color_2": virtual_bg_color_2,
        "virtual_bg_image": virtual_bg_image,
        "virtual_bg_chroma_color": virtual_bg_chroma_color,
        "virtual_bg_chroma_tolerance": virtual_bg_chroma_tolerance,
        "hide_toolbar": hide_toolbar,
        "starts_muted": starts_muted,
        "snap_to_edges": snap_to_edges,
        "keep_within_screen": keep_within_screen,
        "keep_camera_on_avatar": keep_camera_on_avatar,
        "freeze_brb_mode": freeze_brb_mode,
        "freeze_brb_text": freeze_brb_text,
        "exclude_from_capture": exclude_from_capture,
    }


def normalize_widget(entry: dict | None) -> dict:
    """Normaliza e valida uma entrada completa da Biblioteca de Widgets."""
    raw = entry if isinstance(entry, dict) else {}
    widget_id = str(raw.get("id", "") or "").strip() or uuid.uuid4().hex[:12]
    name = str(raw.get("name", "") or "").strip() or "Widget"
    thumbnail = str(raw.get("thumbnail", "") or "").strip()
    settings = normalize_widget_settings(raw.get("settings"))
    return {
        "id": widget_id,
        "name": name,
        "thumbnail": thumbnail,
        "settings": settings,
    }


_AVATAR_DETAIL_KEYS = {
    "selected_avatar_id",
    "avatar_talking_path",
    "avatar_pngtuber_bounce",
    "avatar_mode",
    "avatar_size",
    "avatar_zoom",
    "avatar_pan_x",
    "avatar_pan_y",
    "avatar_mirror",
    "avatar_border_mode",
    "avatar_border_color",
    "avatar_item_bg_mode",
    "avatar_item_bg_color",
    "avatar_item_bg_color_2",
    "avatar_item_bg_image",
}


class WidgetManager:
    """
    Gerencia a Biblioteca de Widgets salvos do usuário:
    - Snapshot completo de configurações do preview
    - Seleção, atualização in-place (Atualizar Widget), duplicação e remoção
    - Comparação inteligente de modificações (dirty check)
    - Persistência e limpeza segura de miniaturas em WIDGET_THUMB_DIR
    """

    @staticmethod
    def _resolve_thumb_dir(thumb_dir: str | None = None) -> str:
        return thumb_dir if thumb_dir is not None else uf.WIDGET_THUMB_DIR

    @classmethod
    def sync_configs(cls, configs: dict) -> bool:
        """
        Normaliza `configs["widget_presets"]` e valida `selected_widget_id`.
        Diferente de avatares, `selected_widget_id == ""` é válido (modo personalizado).
        """
        changed = False
        raw_list = configs.get("widget_presets")
        if not isinstance(raw_list, list):
            raw_list = []
            changed = True

        seen_ids: set[str] = set()
        widgets: list[dict] = []
        for item in raw_list:
            if not isinstance(item, dict):
                changed = True
                continue
            norm = normalize_widget(item)
            while norm["id"] in seen_ids:
                norm["id"] = uuid.uuid4().hex[:12]
                changed = True
            seen_ids.add(norm["id"])
            if norm != item:
                changed = True
            widgets.append(norm)

        configs["widget_presets"] = widgets

        selected_id = str(configs.get("selected_widget_id", "") or "").strip()
        if (
            selected_id and selected_id not in seen_ids
        ) or "selected_widget_id" not in configs:
            configs["selected_widget_id"] = ""
            changed = True

        return changed

    @staticmethod
    def get_widgets(configs: dict) -> list[dict]:
        widgets = configs.get("widget_presets")
        return widgets if isinstance(widgets, list) else []

    @classmethod
    def get_widget(cls, configs: dict, widget_id: str) -> dict | None:
        if not widget_id:
            return None
        for item in cls.get_widgets(configs):
            if item.get("id") == widget_id:
                return item
        return None

    @classmethod
    def get_selected_widget(cls, configs: dict) -> dict | None:
        selected_id = str(configs.get("selected_widget_id", "") or "").strip()
        return cls.get_widget(configs, selected_id) if selected_id else None

    @classmethod
    def suggest_name(cls, configs: dict, settings: dict | None = None) -> str:
        """Gera um nome sugerido único para um novo widget salvo."""
        existing = {
            str(w.get("name", "")).strip().lower() for w in cls.get_widgets(configs)
        }
        norm = normalize_widget_settings(settings)
        mode_short = norm["mode"].split(" ", 1)[0]
        base = f"Avatar {mode_short}" if norm["use_avatar"] else f"Widget {mode_short}"
        if base.lower() not in existing:
            return base
        idx = 2
        while f"{base} {idx}".lower() in existing:
            idx += 1
        return f"{base} {idx}"

    @staticmethod
    def settings_equal(
        saved_settings: dict | None,
        current_settings: dict | None,
        *,
        ignore_keys: set[str] | None = None,
    ) -> bool:
        """
        Compara dois snapshots de configurações de widget.
        Quando ambos têm `use_avatar=False`, ignora detalhes internos do avatar
        para que edições na aba Avatares não marquem um widget de câmera como modificado.
        """
        a = normalize_widget_settings(saved_settings)
        b = normalize_widget_settings(current_settings)
        ignored = set(ignore_keys or ())
        if not a["use_avatar"] and not b["use_avatar"]:
            ignored.update(_AVATAR_DETAIL_KEYS)

        for key, val in a.items():
            if key in ignored:
                continue
            if b.get(key) != val:
                return False
        return True

    @classmethod
    def save_thumbnail(
        cls,
        widget_id: str,
        pixmap: QPixmap | None,
        *,
        thumb_dir: str | None = None,
    ) -> str:
        """Persiste uma miniatura PNG em WIDGET_THUMB_DIR e retorna seu caminho."""
        if not widget_id or pixmap is None or pixmap.isNull():
            return ""
        target_dir = cls._resolve_thumb_dir(thumb_dir)
        try:
            os.makedirs(target_dir, exist_ok=True)
            scaled = pixmap.scaled(
                160,
                160,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            dest = os.path.join(target_dir, f"{widget_id}.png")
            if scaled.save(dest, "PNG"):
                return dest
        except Exception as e:  # noqa: BLE001
            logger.warning("Erro ao salvar miniatura do widget '%s': %s", widget_id, e)
        return ""

    @classmethod
    def add_widget(
        cls,
        configs: dict,
        name: str,
        settings: dict,
        *,
        thumbnail_pixmap: QPixmap | None = None,
        thumbnail_path: str = "",
        thumb_dir: str | None = None,
        select: bool = True,
    ) -> dict:
        """Salva um novo widget completo na biblioteca e opcionalmente o seleciona."""
        widget_id = uuid.uuid4().hex[:12]
        clean_name = (name or "").strip() or cls.suggest_name(configs, settings)

        final_thumb = (thumbnail_path or "").strip()
        if thumbnail_pixmap is not None and not thumbnail_pixmap.isNull():
            saved_thumb = cls.save_thumbnail(
                widget_id, thumbnail_pixmap, thumb_dir=thumb_dir
            )
            if saved_thumb:
                final_thumb = saved_thumb

        entry = normalize_widget(
            {
                "id": widget_id,
                "name": clean_name,
                "thumbnail": final_thumb,
                "settings": settings,
            }
        )

        widgets = configs.get("widget_presets")
        if not isinstance(widgets, list):
            widgets = []
            configs["widget_presets"] = widgets
        widgets.append(entry)

        if select:
            configs["selected_widget_id"] = entry["id"]

        return entry

    @classmethod
    def select_widget(cls, configs: dict, widget_id: str) -> dict | None:
        """Define o widget ativo da biblioteca (ou limpa se widget_id == '')."""
        if not widget_id:
            configs["selected_widget_id"] = ""
            return None
        entry = cls.get_widget(configs, widget_id)
        if entry is None:
            return None
        configs["selected_widget_id"] = entry["id"]
        return entry

    @classmethod
    def update_widget(
        cls,
        configs: dict,
        widget_id: str,
        *,
        name: str | None = None,
        settings: dict | None = None,
        thumbnail_pixmap: QPixmap | None = None,
        thumbnail_path: str | None = None,
        thumb_dir: str | None = None,
    ) -> dict | None:
        """Atualiza nome, configurações e/ou miniatura de um widget existente."""
        widgets = cls.get_widgets(configs)
        for idx, item in enumerate(widgets):
            if item.get("id") == widget_id:
                merged = dict(item)
                if name is not None:
                    clean_name = str(name).strip()
                    if clean_name:
                        merged["name"] = clean_name
                if settings is not None:
                    merged["settings"] = normalize_widget_settings(settings)
                if thumbnail_pixmap is not None and not thumbnail_pixmap.isNull():
                    saved_thumb = cls.save_thumbnail(
                        widget_id, thumbnail_pixmap, thumb_dir=thumb_dir
                    )
                    if saved_thumb:
                        merged["thumbnail"] = saved_thumb
                elif thumbnail_path is not None:
                    merged["thumbnail"] = str(thumbnail_path).strip()

                normalized = normalize_widget(merged)
                widgets[idx] = normalized
                return normalized
        return None

    @classmethod
    def duplicate_widget(
        cls,
        configs: dict,
        widget_id: str,
        *,
        thumb_dir: str | None = None,
        select: bool = True,
    ) -> dict | None:
        """Cria uma cópia independente de um widget existente na biblioteca."""
        source = cls.get_widget(configs, widget_id)
        if source is None:
            return None

        base_name = f"{source['name']} (Cópia)"
        existing = {
            str(w.get("name", "")).strip().lower() for w in cls.get_widgets(configs)
        }
        new_name = base_name
        counter = 2
        while new_name.lower() in existing:
            new_name = f"{source['name']} (Cópia {counter})"
            counter += 1

        new_entry = cls.add_widget(
            configs,
            new_name,
            dict(source["settings"]),
            thumb_dir=thumb_dir,
            select=select,
        )

        src_thumb = source.get("thumbnail", "")
        if src_thumb and os.path.isfile(src_thumb):
            target_dir = cls._resolve_thumb_dir(thumb_dir)
            try:
                os.makedirs(target_dir, exist_ok=True)
                dest_thumb = os.path.join(target_dir, f"{new_entry['id']}.png")
                shutil.copy2(src_thumb, dest_thumb)
                new_entry["thumbnail"] = dest_thumb
            except OSError as e:
                logger.warning("Erro ao duplicar miniatura do widget: %s", e)

        return new_entry

    @classmethod
    def remove_widget(
        cls,
        configs: dict,
        widget_id: str,
        *,
        thumb_dir: str | None = None,
        delete_thumbnail: bool = True,
    ) -> bool:
        """Remove um widget da biblioteca e limpa sua miniatura gerenciada em disco."""
        widgets = cls.get_widgets(configs)
        target_idx = -1
        for idx, item in enumerate(widgets):
            if item.get("id") == widget_id:
                target_idx = idx
                break
        if target_idx == -1:
            return False

        removed = widgets.pop(target_idx)
        removed_thumb = removed.get("thumbnail", "")

        if delete_thumbnail and removed_thumb and os.path.isfile(removed_thumb):
            still_referenced = any(
                _norm_path(w.get("thumbnail", "")) == _norm_path(removed_thumb)
                for w in widgets
            )
            target_dir = os.path.abspath(cls._resolve_thumb_dir(thumb_dir))
            try:
                common = os.path.commonpath(
                    [os.path.abspath(removed_thumb), target_dir]
                )
            except ValueError:
                common = ""
            if not still_referenced and _norm_path(common) == _norm_path(target_dir):
                try:
                    os.remove(removed_thumb)
                except OSError as e:
                    logger.warning(
                        "Não foi possível remover miniatura de widget: %s", e
                    )

        if configs.get("selected_widget_id") == widget_id:
            configs["selected_widget_id"] = ""

        return True
