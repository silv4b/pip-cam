import os

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PyQt6.QtGui import QAction, QGuiApplication, QImage, QMovie, QPixmap
from PyQt6.QtWidgets import QLabel, QWidget

from classes.core.audio_analyzer import SharedAudioManager
from classes.core.avatar_manager import (
    AVATAR_BG_GLOBAL_UI_OPTIONS,
    AVATAR_BG_MODE_IMAGE,
    AVATAR_BG_MODE_TRANSPARENT,
    AVATAR_BORDER_MODE_AUDIO,
    AVATAR_BORDER_MODE_SOLID,
    AvatarManager,
)
from classes.core.background_processor import VBG_ENGINE_AI, VBG_MODE_NONE
from classes.core.camera_worker import CameraWorker
from classes.core.config_manager import ConfigManager
from classes.core.device_manager import DeviceManager
from classes.core.hotkey_manager import format_hotkey_display
from classes.core.video_processor import (
    BORDER_STYLE_GRADIENT,
    BORDER_STYLE_SOLID,
    MODE_CUSTOM_MASK,
    SUPPORTED_MODES,
    SUPPORTED_ROTATIONS,
    VIDEO_FILTER_NATURAL,
    VideoProcessor,
    blend_pixmaps,
    compute_dimensions,
    create_brb_image,
    min_base_size_for_mode,
    process_avatar,
)
from classes.core.widget_manager import WidgetManager
from classes.ui.floating_toolbar import FloatingToolbar
from classes.ui.icons import get_icon
from classes.ui.modern_widgets import SmoothMenu
from classes.ui.theme import COLORS
from utils.functions import (
    IS_MACOS,
    IS_WINDOWS,
    clamp_rect_to_screens,
    get_next_corner_pos,
    get_screen_corner_pos,
    get_valid_window_pos,
    set_window_exclude_from_capture,
)
from utils.logger import get_logger

logger = get_logger("pip_widget")

MIN_WIDGET_SIZE = 120
MAX_WIDGET_SIZE = 2000
SNAP_THRESHOLD = 18
SNAP_MARGIN = 12


class PipCameraWidget(QWidget):
    """
    O Widget principal da aplicação (overlay flutuante de câmera/avatar).
    Usa captura assíncrona em QThread (CameraWorker), cache de avatar com CPU ~0%,
    AudioAnalyzer compartilhado, suporte completo a múltiplos monitores,
    menu de contexto, scroll interativo, snap magnético e modo click-through.
    """

    def __init__(
        self,
        size_val,
        cam_index,
        launcher,
        mode,
        mode_key,
        pos_x,
        pos_y,
        zoom=100,
        pan_x=50,
        pan_y=50,
        border_color="#4d6fc4",
        avatar_path="",
        avatar_talking_path="",
        avatar_pngtuber_bounce=True,
        avatar_id="",
        use_avatar_default=False,
        border_mode="Cor Sólida",
        mic_device=-1,
        starts_muted=False,
        hide_toolbar=False,
        show_border=True,
        avatar_zoom=100,
        avatar_pan_x=50,
        avatar_pan_y=50,
        avatar_mirror=False,
        avatar_mode="",
        avatar_size=None,
        avatar_border_mode="",
        avatar_border_color="",
        cam_name="",
        border_width=6.0,
        border_style=BORDER_STYLE_SOLID,
        border_color_2="#A855F7",
        border_gradient_angle=45,
        border_gradient_animate=False,
        border_gradient_speed=2,
        audio_idle_color="#2d2d2d",
        audio_active_color="#2ecc71",
        audio_glow=True,
        audio_reactive_pulse=False,
        corner_radius=25,
        drop_shadow=False,
        widget_opacity=100,
        click_through_opacity=65,
        show_mute_badge=True,
        lower_third_enabled=False,
        lower_third_title="",
        lower_third_subtitle="",
        lower_third_color="#0F1117",
        custom_mask_path="",
        avatar_bg_mode=AVATAR_BG_MODE_TRANSPARENT,
        avatar_bg_color="#161A24",
        avatar_bg_color_2="#5B7CFA",
        avatar_bg_image="",
        avatar_item_bg_mode="",
        avatar_item_bg_color="",
        avatar_item_bg_color_2="",
        avatar_item_bg_image="",
        video_brightness=0,
        video_contrast=100,
        video_saturation=100,
        video_filter=VIDEO_FILTER_NATURAL,
        virtual_bg_mode=VBG_MODE_NONE,
        virtual_bg_engine=VBG_ENGINE_AI,
        virtual_bg_blur=21,
        virtual_bg_color="#161A24",
        virtual_bg_color_2="#5B7CFA",
        virtual_bg_image="",
        virtual_bg_chroma_color="#00ff00",
        virtual_bg_chroma_tolerance=45,
        mirror_video=True,
        camera_rotation=0,
        auto_framing=False,
        freeze_brb_mode=False,
        freeze_brb_text="Volto já",
        exclude_from_capture=False,
        snap_to_edges=True,
        keep_within_screen=True,
        click_through=False,
        keep_camera_on_avatar=False,
        hotkey_focus_only=False,
    ):
        super().__init__()

        # ==========================================
        # Sessão de Inicialização de Estado
        # ==========================================
        self.launcher = launcher
        self.config_manager = ConfigManager()

        self._global_mode = mode
        self._global_size = int(size_val)
        self._global_border_color = border_color or "#4d6fc4"
        self._global_border_mode = border_mode

        self.cam_index = cam_index
        self.cam_name = cam_name or (
            mode_key.rsplit("_", 1)[0] if "_" in mode_key else ""
        )

        self.zoom = int(zoom)
        self.pan_x = int(pan_x)
        self.pan_y = int(pan_y)
        self.mirror_video = bool(mirror_video)
        rot_int = int(camera_rotation) if camera_rotation is not None else 0
        self.camera_rotation = rot_int if rot_int in SUPPORTED_ROTATIONS else 0
        self.auto_framing = bool(auto_framing)
        self.is_frozen = False
        self.freeze_brb_mode = bool(freeze_brb_mode)
        self.freeze_brb_text = str(freeze_brb_text or "Volto já").strip() or "Volto já"
        self.exclude_from_capture = bool(exclude_from_capture)
        self._frozen_image: QImage | None = None
        self.video_brightness = max(-50, min(50, int(video_brightness)))
        self.video_contrast = max(50, min(150, int(video_contrast)))
        self.video_saturation = max(0, min(200, int(video_saturation)))
        self.video_filter = str(video_filter or VIDEO_FILTER_NATURAL)
        self.virtual_bg_mode = str(virtual_bg_mode or VBG_MODE_NONE)
        self.virtual_bg_engine = str(virtual_bg_engine or VBG_ENGINE_AI)
        self.virtual_bg_blur = max(5, min(55, int(virtual_bg_blur)))
        self.virtual_bg_color = str(virtual_bg_color or "#161A24")
        self.virtual_bg_color_2 = str(virtual_bg_color_2 or "#5B7CFA")
        self.virtual_bg_image = str(virtual_bg_image or "")
        self.virtual_bg_chroma_color = str(virtual_bg_chroma_color or "#00ff00")
        self.virtual_bg_chroma_tolerance = max(
            5, min(100, int(virtual_bg_chroma_tolerance))
        )

        self.avatar_path = avatar_path
        self.avatar_talking_path = str(avatar_talking_path or "").strip()
        self.avatar_pngtuber_bounce = bool(avatar_pngtuber_bounce)
        self.avatar_id = str(avatar_id or "").strip()
        self.avatar_zoom = int(avatar_zoom)
        self.avatar_pan_x = int(avatar_pan_x)
        self.avatar_pan_y = int(avatar_pan_y)
        self.avatar_mirror = bool(avatar_mirror)
        self.avatar_mode = str(avatar_mode or "").strip()
        self.avatar_size: int | None = (
            max(MIN_WIDGET_SIZE, min(MAX_WIDGET_SIZE, int(avatar_size)))
            if avatar_size is not None
            else None
        )
        self.avatar_border_mode = str(avatar_border_mode or "").strip()
        self.avatar_border_color = str(avatar_border_color or "").strip()
        self.use_avatar = False

        self.border_width = float(border_width)
        self.border_style = str(border_style or BORDER_STYLE_SOLID)
        self.border_color_2 = str(border_color_2 or "#A855F7")
        self.border_gradient_angle = int(border_gradient_angle)
        self.border_gradient_animate = bool(border_gradient_animate)
        self.border_gradient_speed = max(1, min(10, int(border_gradient_speed)))
        self._animated_gradient_angle = float(self.border_gradient_angle)
        self.audio_idle_color = str(audio_idle_color or "#2d2d2d")
        self.audio_active_color = str(audio_active_color or "#2ecc71")
        self.audio_glow = bool(audio_glow)
        self.audio_reactive_pulse = bool(audio_reactive_pulse)
        self._last_rendered_pulse: float = 0.0
        self.corner_radius = max(0, min(60, int(corner_radius)))
        self.drop_shadow = bool(drop_shadow)
        self.widget_opacity = max(30, min(100, int(widget_opacity)))
        self.click_through_opacity = max(20, min(100, int(click_through_opacity)))
        self.show_mute_badge = bool(show_mute_badge)
        self.lower_third_enabled = bool(lower_third_enabled)
        self.lower_third_title = str(lower_third_title or "").strip()
        self.lower_third_subtitle = str(lower_third_subtitle or "").strip()
        self.lower_third_color = str(lower_third_color or "#0F1117").strip() or "#0F1117"
        self.custom_mask_path = str(custom_mask_path or "").strip()
        self._cached_mask_path = ""
        self._cached_mask_pixmap: QPixmap | None = None
        self.show_border = bool(show_border)

        self._global_avatar_bg_mode = str(avatar_bg_mode or AVATAR_BG_MODE_TRANSPARENT)
        self._global_avatar_bg_color = str(avatar_bg_color or "#161A24")
        self._global_avatar_bg_color_2 = str(avatar_bg_color_2 or "#5B7CFA")
        self._global_avatar_bg_image = str(avatar_bg_image or "")
        self.avatar_item_bg_mode = str(avatar_item_bg_mode or "").strip()
        self.avatar_item_bg_color = str(avatar_item_bg_color or "").strip()
        self.avatar_item_bg_color_2 = str(avatar_item_bg_color_2 or "").strip()
        self.avatar_item_bg_image = str(avatar_item_bg_image or "").strip()
        self._cached_bg_path = ""
        self._cached_bg_pixmap: QPixmap | None = None
        self._is_audio_active = False

        self.hide_toolbar_flag = bool(hide_toolbar)
        self.snap_to_edges = bool(snap_to_edges)
        self.keep_within_screen = bool(keep_within_screen)
        self.click_through = bool(click_through)
        self.keep_camera_on_avatar = bool(keep_camera_on_avatar)
        self.hotkey_focus_only = bool(hotkey_focus_only)
        self.is_mic_muted = bool(starts_muted)

        # Estado do áudio
        self.audio_level = 0.0
        self.audio_sensitivity = float(
            self.config_manager.configs.get("audio_sensitivity", 2.0)
        )
        self.audio_threshold = float(
            self.config_manager.configs.get("audio_threshold", 0.01)
        )
        self.mic_device = mic_device if mic_device is not None else -1
        self.audio_analyzer = None
        self._audio_acquired_device: int | None = None

        # Cache de avatar e último frame de vídeo
        self.avatar_pixmap: QPixmap | None = None
        self.avatar_talking_pixmap: QPixmap | None = None
        self._avatar_movie: QMovie | None = None
        self._avatar_talking_movie: QMovie | None = None
        self._avatar_bounce_y: float = 0.0
        self._bounce_anim: QVariantAnimation | None = None
        self._avatar_cache_key: tuple | None = None
        self._avatar_cached_pixmap: QPixmap | None = None
        self._last_video_image: QImage | None = None
        self._camera_connected = True
        self._status_message = ""
        self._cleaned_up = False
        self._returning_to_launcher = False
        self._closing_with_fade = False
        self._fade_anim: QPropertyAnimation | None = None
        self._pos_anim: QPropertyAnimation | None = None
        self._pinned_corner: str | None = None
        self._watched_screens: list = []
        self._grad_timer = QTimer(self)
        self._grad_timer.setInterval(33)
        self._grad_timer.timeout.connect(self._on_gradient_tick)
        self._current_pixmap: QPixmap | None = None
        self._crossfade_from: QPixmap | None = None
        self._crossfade_progress: float = 1.0
        self._crossfade_anim: QVariantAnimation | None = None
        self._pending_camera_crossfade = False

        self._load_avatar_pixmap(self.avatar_path, allow_default=use_avatar_default)
        self._load_talking_pixmap(self.avatar_talking_path)

        # Define estado ativo inicial do widget (se iniciado em modo avatar, adota o perfil do avatar
        # e o mantém estável caso o usuário apenas alterne para a webcam)
        self._using_avatar_custom_mode = bool(
            self.use_avatar and self.avatar_pixmap and self.avatar_mode in SUPPORTED_MODES
        )
        self._using_avatar_custom_size = bool(
            self.use_avatar and self.avatar_pixmap and self.avatar_size is not None
        )
        self._using_avatar_custom_border = bool(
            self.use_avatar
            and self.avatar_pixmap
            and self.avatar_border_mode
            in (AVATAR_BORDER_MODE_SOLID, AVATAR_BORDER_MODE_AUDIO)
        )
        self._last_synced_use_avatar = self.use_avatar

        self.mode = self.avatar_mode if self._using_avatar_custom_mode else mode
        self.mode_key = (
            f"{self.cam_name}_{self.mode}" if self.cam_name else mode_key
        )
        min_base = min_base_size_for_mode(self.mode, MIN_WIDGET_SIZE)
        initial_size = (
            self.avatar_size
            if (self._using_avatar_custom_size and self.avatar_size is not None)
            else int(size_val)
        )
        self.base_width = max(min_base, min(MAX_WIDGET_SIZE, int(initial_size)))

        self.border_mode = (
            self.avatar_border_mode
            if self._using_avatar_custom_border
            else self._global_border_mode
        )
        self.border_color = (
            self.avatar_border_color
            if (
                self._using_avatar_custom_border
                and self.avatar_border_mode == AVATAR_BORDER_MODE_SOLID
                and self.avatar_border_color
            )
            else self._global_border_color
        )
        self.current_border_color = self.border_color

        self.target_pos = QPoint(int(pos_x), int(pos_y))
        self.old_pos: QPoint | None = None
        self._initializing = True

        # ==========================================
        # Sessão de Configuração da Janela
        # ==========================================
        self._apply_window_flags()
        if IS_MACOS:
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setWindowOpacity(0.0)

        self.video_label = QLabel(self)
        self.video_label.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.video_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_label.setStyleSheet(
            "color: white; font-weight: bold; background: transparent;"
        )

        # ==========================================
        # Sessão de Toolbar e Sinais
        # ==========================================
        self.controls_container = FloatingToolbar(self)
        self.controls_container.close_requested.connect(self.close_and_return)
        self.controls_container.resize_requested.connect(self.resize_widget)
        self.controls_container.camera_toggled.connect(self.toggle_camera)
        self.controls_container.mic_toggled.connect(self.toggle_mic)
        self.controls_container.avatar_toggled.connect(self.toggle_avatar)
        self.controls_container.format_toggled.connect(self.toggle_format)
        self.controls_container.border_mode_toggled.connect(self.toggle_border_mode)
        self.controls_container.border_visibility_toggled.connect(
            self.toggle_border_visibility
        )
        self.controls_container.update_tooltips(self.config_manager.get("hotkeys", {}))
        self.controls_container.hide()

        eff_mode = self._effective_mode()
        self.curr_w, self.curr_h = compute_dimensions(
            max(min_base_size_for_mode(eff_mode, MIN_WIDGET_SIZE), self.base_width),
            eff_mode,
        )
        self.update_ui_geometry()
        self._recompute_border_color()
        self._sync_toolbar_states()

        # ==========================================
        # Áudio Compartilhado e Captura Assíncrona
        # ==========================================
        self._sync_audio_attachment()

        self.camera_worker = CameraWorker(
            cam_index=self.cam_index,
            zoom=self.zoom,
            pan_x=self.pan_x,
            pan_y=self.pan_y,
            target_w=self.curr_w,
            target_h=self.curr_h,
            mirror=self.mirror_video,
            fps=30,
            brightness=self.video_brightness,
            contrast=self.video_contrast,
            saturation=self.video_saturation,
            video_filter=self.video_filter,
            vbg_mode=self.virtual_bg_mode,
            vbg_engine=self.virtual_bg_engine,
            vbg_blur=self.virtual_bg_blur,
            vbg_color=self.virtual_bg_color,
            vbg_color_2=self.virtual_bg_color_2,
            vbg_image=self.virtual_bg_image,
            vbg_chroma_color=self.virtual_bg_chroma_color,
            vbg_chroma_tolerance=self.virtual_bg_chroma_tolerance,
            rotation=self.camera_rotation,
            auto_framing=self.auto_framing,
        )
        self.camera_worker.frame_ready.connect(self._on_frame_ready)
        self.camera_worker.status_changed.connect(self._on_camera_status_changed)

        if self.use_avatar and self.avatar_pixmap:
            self.camera_worker.set_paused(
                True, release_device=not self.keep_camera_on_avatar
            )
            self._render_avatar_if_needed()

        self.camera_worker.start()

        # Conecta aos sinais globais do launcher gerados pelo HotkeyManager
        self._connect_shortcuts()
        self._connect_screen_signals()

    # ==========================================
    # Sessão de Inicialização Auxiliar
    # ==========================================

    def _apply_window_flags(self):
        flags = (
            Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
        )
        if self.click_through:
            flags |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)

    def _stop_avatar_movies(self):
        for movie in (self._avatar_movie, self._avatar_talking_movie):
            if movie is not None:
                try:
                    movie.stop()
                except Exception:  # noqa: BLE001, S110
                    pass

    def _sync_avatar_movies(self):
        should_play = self.use_avatar and self.isVisible() and not self._cleaned_up
        active_talk = (
            self._is_pngtuber_talking() and self._avatar_talking_movie is not None
        )
        if self._avatar_movie is not None:
            if should_play and not active_talk:
                if self._avatar_movie.state() != QMovie.MovieState.Running:
                    self._avatar_movie.start()
            elif self._avatar_movie.state() == QMovie.MovieState.Running:
                self._avatar_movie.stop()
        if self._avatar_talking_movie is not None:
            if should_play and active_talk:
                if self._avatar_talking_movie.state() != QMovie.MovieState.Running:
                    self._avatar_talking_movie.start()
            elif self._avatar_talking_movie.state() == QMovie.MovieState.Running:
                self._avatar_talking_movie.stop()

    def _create_movie_if_animated(self, path: str) -> QMovie | None:
        if not path or not os.path.isfile(path):
            return None
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".gif", ".webp"):
            return None
        movie = QMovie(path, parent=self)
        if not movie.isValid():
            return None
        if movie.frameCount() > 1 or ext == ".gif":
            movie.setCacheMode(QMovie.CacheMode.CacheAll)
            movie.jumpToFrame(0)
            if not movie.currentPixmap().isNull():
                movie.frameChanged.connect(self._on_avatar_movie_frame)
                return movie
        return None

    def _on_avatar_movie_frame(self, _frame_number: int = 0):
        if not self.use_avatar or self._cleaned_up or not self.isVisible():
            return
        self._avatar_cache_key = None
        self._render_avatar_if_needed()

    def _load_avatar_pixmap(self, path: str, allow_default: bool = False):
        if self._avatar_movie is not None:
            try:
                self._avatar_movie.stop()
                self._avatar_movie.frameChanged.disconnect(self._on_avatar_movie_frame)
            except Exception:  # noqa: BLE001, S110
                pass
            self._avatar_movie = None
        self.avatar_path = path or ""
        self._avatar_cache_key = None
        self._avatar_cached_pixmap = None
        if self.avatar_path and os.path.exists(self.avatar_path):
            movie = self._create_movie_if_animated(self.avatar_path)
            if movie is not None:
                self._avatar_movie = movie
                self.avatar_pixmap = movie.currentPixmap()
                if allow_default:
                    self.use_avatar = True
                return
            pix = QPixmap(self.avatar_path)
            if not pix.isNull():
                self.avatar_pixmap = pix
                if allow_default:
                    self.use_avatar = True
                return
        self.avatar_pixmap = None
        if not self.avatar_pixmap:
            self.use_avatar = False

    def _load_talking_pixmap(self, path: str):
        if self._avatar_talking_movie is not None:
            try:
                self._avatar_talking_movie.stop()
                self._avatar_talking_movie.frameChanged.disconnect(
                    self._on_avatar_movie_frame
                )
            except Exception:  # noqa: BLE001, S110
                pass
            self._avatar_talking_movie = None
        self.avatar_talking_path = str(path or "").strip()
        self._avatar_cache_key = None
        self._avatar_cached_pixmap = None
        if self.avatar_talking_path and os.path.exists(self.avatar_talking_path):
            movie = self._create_movie_if_animated(self.avatar_talking_path)
            if movie is not None:
                self._avatar_talking_movie = movie
                self.avatar_talking_pixmap = movie.currentPixmap()
                return
            pix = QPixmap(self.avatar_talking_path)
            if not pix.isNull():
                self.avatar_talking_pixmap = pix
                return
        self.avatar_talking_pixmap = None

    def _is_pngtuber_talking(self) -> bool:
        return bool(
            self.use_avatar
            and self._is_audio_active
            and not self.is_mic_muted
            and self.avatar_talking_pixmap is not None
        )

    def _current_avatar_source_pixmap(self) -> QPixmap | None:
        if self._is_pngtuber_talking():
            if self._avatar_talking_movie is not None:
                pix = self._avatar_talking_movie.currentPixmap()
                if not pix.isNull():
                    return pix
            return self.avatar_talking_pixmap
        if self._avatar_movie is not None:
            pix = self._avatar_movie.currentPixmap()
            if not pix.isNull():
                return pix
        return self.avatar_pixmap

    def _trigger_pngtuber_bounce(self):
        if not self.use_avatar or not self.avatar_pngtuber_bounce or not self.isVisible():
            return
        if self._bounce_anim is not None:
            self._bounce_anim.stop()
        anim = QVariantAnimation(self)
        anim.setDuration(190)
        anim.setStartValue(0.0)
        anim.setKeyValueAt(0.35, -7.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(self._on_bounce_tick)
        anim.finished.connect(self._on_bounce_finished)
        self._bounce_anim = anim
        anim.start()

    def _on_bounce_tick(self, value: float):
        self._avatar_bounce_y = float(value)
        if self.use_avatar and self.avatar_pixmap:
            self._render_avatar_if_needed()

    def _on_bounce_finished(self):
        self._bounce_anim = None
        self._avatar_bounce_y = 0.0
        if self.use_avatar and self.avatar_pixmap:
            self._render_avatar_if_needed()

    def _attach_audio(self):
        if self.mic_device == -1:
            return
        if self._audio_acquired_device == self.mic_device and self.audio_analyzer:
            return
        self._detach_audio()
        analyzer = SharedAudioManager.acquire(self.mic_device, self.audio_sensitivity)
        if analyzer is not None:
            self.audio_analyzer = analyzer
            self._audio_acquired_device = self.mic_device
            self.audio_analyzer.level_changed.connect(self._on_audio_level_changed)

    def _detach_audio(self):
        if self.audio_analyzer is not None:
            try:
                self.audio_analyzer.level_changed.disconnect(
                    self._on_audio_level_changed
                )
            except Exception:  # noqa: BLE001, S110
                pass
            self.audio_analyzer = None
        if self._audio_acquired_device is not None:
            SharedAudioManager.release(self._audio_acquired_device)
            self._audio_acquired_device = None
        self.audio_level = 0.0

    def _connect_shortcuts(self):
        if not hasattr(self.launcher, "shortcut_manager"):
            return
        mgr = self.launcher.shortcut_manager
        mgr.resize_signal.connect(self._hk_resize)
        mgr.toggle_signal.connect(self.toggle_visibility)
        mgr.toggle_avatar_signal.connect(self._hk_toggle_avatar)
        mgr.toggle_mic_signal.connect(self._hk_toggle_mic)
        mgr.toggle_camera_signal.connect(self._hk_toggle_camera)
        mgr.toggle_format_signal.connect(self._hk_toggle_format)
        mgr.toggle_border_mode_signal.connect(self._hk_toggle_border_mode)
        mgr.toggle_border_visibility_signal.connect(self._hk_toggle_border_visibility)
        if hasattr(mgr, "toggle_click_through_signal"):
            mgr.toggle_click_through_signal.connect(self.toggle_click_through)
        if hasattr(mgr, "next_widget_preset_signal"):
            mgr.next_widget_preset_signal.connect(self._hk_next_widget_preset)
        if hasattr(mgr, "cycle_corner_signal"):
            mgr.cycle_corner_signal.connect(self._hk_cycle_corner)
        if hasattr(mgr, "toggle_freeze_signal"):
            mgr.toggle_freeze_signal.connect(self._hk_toggle_freeze)

    def _disconnect_shortcuts(self):
        if not hasattr(self.launcher, "shortcut_manager"):
            return
        mgr = self.launcher.shortcut_manager
        connections = [
            (mgr.resize_signal, self._hk_resize),
            (mgr.toggle_signal, self.toggle_visibility),
            (mgr.toggle_avatar_signal, self._hk_toggle_avatar),
            (mgr.toggle_mic_signal, self._hk_toggle_mic),
            (mgr.toggle_camera_signal, self._hk_toggle_camera),
            (mgr.toggle_format_signal, self._hk_toggle_format),
            (mgr.toggle_border_mode_signal, self._hk_toggle_border_mode),
            (mgr.toggle_border_visibility_signal, self._hk_toggle_border_visibility),
        ]
        if hasattr(mgr, "toggle_click_through_signal"):
            connections.append(
                (mgr.toggle_click_through_signal, self.toggle_click_through)
            )
        if hasattr(mgr, "next_widget_preset_signal"):
            connections.append(
                (mgr.next_widget_preset_signal, self._hk_next_widget_preset)
            )
        if hasattr(mgr, "cycle_corner_signal"):
            connections.append((mgr.cycle_corner_signal, self._hk_cycle_corner))
        if hasattr(mgr, "toggle_freeze_signal"):
            connections.append((mgr.toggle_freeze_signal, self._hk_toggle_freeze))
        for sig, slot in connections:
            try:
                sig.disconnect(slot)
            except Exception:  # noqa: BLE001, S110
                pass

    def _should_handle_hotkey(self) -> bool:
        """
        No modo multi-câmera com hotkey_focus_only ativo, aplica atalhos apenas
        ao widget focado ou sob o ponteiro do mouse.
        """
        if not self.hotkey_focus_only:
            return True
        active_pips = getattr(self.launcher, "active_pips", [])
        if len(active_pips) <= 1:
            return True
        return self.isActiveWindow() or self.underMouse()

    def _hk_resize(self, delta: int):
        if self._should_handle_hotkey():
            self.resize_widget(delta)

    def _hk_toggle_avatar(self):
        if self._should_handle_hotkey():
            self.toggle_avatar()

    def _hk_toggle_mic(self):
        if self._should_handle_hotkey():
            self.toggle_mic()

    def _hk_toggle_camera(self):
        if self._should_handle_hotkey():
            self.toggle_camera()

    def _hk_toggle_format(self):
        if self._should_handle_hotkey():
            self.toggle_format()

    def _hk_toggle_border_mode(self):
        if self._should_handle_hotkey():
            self.toggle_border_mode()

    def _hk_toggle_border_visibility(self):
        if self._should_handle_hotkey():
            self.toggle_border_visibility()

    def _hk_next_widget_preset(self):
        if (
            self._should_handle_hotkey()
            and self.launcher is not None
            and hasattr(self.launcher, "cycle_next_widget_preset")
        ):
            self.launcher.cycle_next_widget_preset()

    def _hk_cycle_corner(self):
        if self._should_handle_hotkey():
            self.cycle_corner()

    def _hk_toggle_freeze(self):
        if self._should_handle_hotkey():
            self.toggle_freeze()

    # ==========================================
    # Sessão de Renderização (Vídeo e Avatar Cacheado)
    # ==========================================

    def _effective_mode(self) -> str:
        """Retorna o formato geométrico ativo deste widget."""
        return self.mode

    def _effective_border_mode(self) -> str:
        """Retorna o modo de borda ativo deste widget."""
        return self.border_mode

    def _effective_border_color(self) -> str:
        """Retorna a cor de borda ativa deste widget no modo Cor Sólida."""
        return self.border_color

    def _sync_audio_attachment(self):
        """Anexa ou libera o AudioAnalyzer compartilhado conforme borda de áudio ou modo PNGTuber."""
        needs_audio = (
            self._effective_border_mode() == AVATAR_BORDER_MODE_AUDIO
            or (self.use_avatar and self.avatar_talking_pixmap is not None)
        )
        if needs_audio and self.mic_device != -1:
            self._attach_audio()
        else:
            self._detach_audio()

    def _recompute_border_color(self) -> bool:
        """Recalcula a cor efetiva da borda e estado de fala (áudio/PNGTuber)."""
        prev_audio_active = self._is_audio_active
        if self.is_mic_muted:
            self._is_audio_active = False
        else:
            self._is_audio_active = self.audio_level > self.audio_threshold

        if self._effective_border_mode() == AVATAR_BORDER_MODE_AUDIO:
            if self.is_mic_muted:
                new_color = "#e74c3c"
            else:
                new_color = (
                    self.audio_active_color
                    if self._is_audio_active
                    else self.audio_idle_color
                )
        else:
            new_color = self._effective_border_color()

        changed = (
            new_color != self.current_border_color
            or self._is_audio_active != prev_audio_active
        )
        self.current_border_color = new_color
        return changed

    def _effective_audio_pulse(self) -> float:
        """Retorna intensidade proporcional [0.0..1.0] para pulso de borda/glow ao falar."""
        if (
            not self.audio_reactive_pulse
            or self.is_mic_muted
            or self._effective_border_mode() != AVATAR_BORDER_MODE_AUDIO
            or not self._is_audio_active
        ):
            return 0.0
        excess = max(0.0, self.audio_level - self.audio_threshold)
        denom = max(0.05, 0.35 - self.audio_threshold)
        return max(0.12, min(1.0, excess / denom))

    def _effective_gradient_angle(self) -> int:
        if (
            self.border_gradient_animate
            and self._effective_border_style() == BORDER_STYLE_GRADIENT
        ):
            return int(self._animated_gradient_angle) % 360
        return int(self.border_gradient_angle) % 360

    def _sync_gradient_timer(self):
        should_run = (
            self.isVisible()
            and not self._cleaned_up
            and self.show_border
            and self._effective_border_style() == BORDER_STYLE_GRADIENT
            and self.border_gradient_animate
        )
        if should_run:
            if not self._grad_timer.isActive():
                self._grad_timer.start()
        elif self._grad_timer.isActive():
            self._grad_timer.stop()

    def _on_gradient_tick(self):
        if self._cleaned_up or not self.isVisible():
            self._grad_timer.stop()
            return
        self._animated_gradient_angle = (
            self._animated_gradient_angle + self.border_gradient_speed * 2.0
        ) % 360.0
        self._repaint_current_visual()

    def _effective_custom_mask(self) -> QPixmap | None:
        if not self.custom_mask_path:
            return None
        if self.custom_mask_path != self._cached_mask_path:
            self._cached_mask_path = self.custom_mask_path
            if os.path.isfile(self.custom_mask_path):
                loaded = QPixmap(self.custom_mask_path)
                self._cached_mask_pixmap = loaded if not loaded.isNull() else None
            else:
                self._cached_mask_pixmap = None
        return self._cached_mask_pixmap

    def _repaint_current_visual(self):
        if self.use_avatar and self.avatar_pixmap:
            self._render_avatar_if_needed()
        elif self.is_frozen:
            self._paint_frozen_frame()
        elif self._last_video_image is not None:
            self._paint_video_image(self._last_video_image)

    def _effective_border_style(self) -> str:
        if self._effective_border_mode() == AVATAR_BORDER_MODE_AUDIO:
            return BORDER_STYLE_SOLID
        return self.border_style

    def _effective_glow_color(self) -> str:
        if (
            self.audio_glow
            and self._effective_border_mode() == AVATAR_BORDER_MODE_AUDIO
            and self._is_audio_active
            and not self.is_mic_muted
        ):
            return self.audio_active_color
        return ""

    def _reserve_effect_pad(self) -> bool:
        return bool(
            self.drop_shadow
            or (
                self.audio_glow
                and self._effective_border_mode() == AVATAR_BORDER_MODE_AUDIO
            )
        )

    def _effective_avatar_bg(self) -> tuple[str, str, str, QPixmap | None]:
        if self.avatar_item_bg_mode in AVATAR_BG_GLOBAL_UI_OPTIONS:
            bg_mode = self.avatar_item_bg_mode
            bg_c1 = self.avatar_item_bg_color or self._global_avatar_bg_color
            bg_c2 = self.avatar_item_bg_color_2 or self._global_avatar_bg_color_2
            bg_img = self.avatar_item_bg_image or self._global_avatar_bg_image
        else:
            bg_mode = self._global_avatar_bg_mode
            bg_c1 = self._global_avatar_bg_color
            bg_c2 = self._global_avatar_bg_color_2
            bg_img = self._global_avatar_bg_image

        bg_pix = None
        if bg_mode == AVATAR_BG_MODE_IMAGE and bg_img:
            if bg_img != self._cached_bg_path:
                self._cached_bg_path = bg_img
                if os.path.isfile(bg_img):
                    loaded = QPixmap(bg_img)
                    self._cached_bg_pixmap = loaded if not loaded.isNull() else None
                else:
                    self._cached_bg_pixmap = None
            bg_pix = self._cached_bg_pixmap
        return bg_mode, bg_c1, bg_c2, bg_pix

    def _target_window_opacity(self) -> float:
        pct = self.click_through_opacity if self.click_through else self.widget_opacity
        return max(0.15, min(1.0, float(pct) / 100.0))

    def _sync_toolbar_states(self):
        self.controls_container.update_states(
            is_mic_muted=self.is_mic_muted,
            use_avatar=self.use_avatar,
            is_audio_mode=(self._effective_border_mode() == AVATAR_BORDER_MODE_AUDIO),
            show_border=self.show_border,
        )

    def _on_audio_level_changed(self, level: float):
        self.audio_level = level
        was_active = self._is_audio_active
        state_changed = self._recompute_border_color()
        if (
            self._is_audio_active
            and not was_active
            and self.use_avatar
            and (
                self.avatar_talking_pixmap is not None
                or self._effective_border_mode() == AVATAR_BORDER_MODE_AUDIO
            )
        ):
            self._trigger_pngtuber_bounce()
        if state_changed:
            self._sync_avatar_movies()

        pulse = self._effective_audio_pulse()
        pulse_changed = (
            self.audio_reactive_pulse and abs(pulse - self._last_rendered_pulse) >= 0.04
        )
        if state_changed or pulse_changed:
            self._last_rendered_pulse = pulse
            self._repaint_current_visual()

    def _cancel_crossfade(self):
        if self._crossfade_anim is not None:
            self._crossfade_anim.stop()
            self._crossfade_anim = None
        self._crossfade_from = None
        self._crossfade_progress = 1.0
        self._pending_camera_crossfade = False

    def _start_crossfade(self, from_pix: QPixmap | None, duration_ms: int = 240):
        if self._crossfade_anim is not None:
            self._crossfade_anim.stop()
            self._crossfade_anim = None
        if from_pix is None or from_pix.isNull() or not self.isVisible():
            self._crossfade_from = None
            self._crossfade_progress = 1.0
            return
        self._crossfade_from = from_pix.copy()
        self._crossfade_progress = 0.0
        anim = QVariantAnimation(self)
        anim.setDuration(duration_ms)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(self._on_crossfade_tick)
        anim.finished.connect(self._on_crossfade_finished)
        self._crossfade_anim = anim
        anim.start()

    def _on_crossfade_tick(self, progress: float):
        self._crossfade_progress = float(progress)
        if self._current_pixmap is not None:
            self._present_pixmap(self._current_pixmap)

    def _on_crossfade_finished(self):
        self._crossfade_anim = None
        self._crossfade_from = None
        self._crossfade_progress = 1.0
        if self._current_pixmap is not None:
            self.video_label.setText("")
            self.video_label.setPixmap(self._current_pixmap)

    def _present_pixmap(self, pixmap: QPixmap):
        self._current_pixmap = pixmap
        if (
            self._crossfade_from is not None
            and not self._crossfade_from.isNull()
            and self._crossfade_progress < 1.0
            and self._crossfade_from.size() == pixmap.size()
        ):
            display = blend_pixmaps(
                self._crossfade_from, pixmap, self._crossfade_progress
            )
        else:
            display = pixmap
        self.video_label.setText("")
        self.video_label.setPixmap(display)

    def _on_frame_ready(self, qimage: QImage):
        """Recebe frame já processado da CameraWorker e aplica a máscara na UI."""
        try:
            if not self.use_avatar and self.isVisible():
                self._last_video_image = qimage
                if self.is_frozen:
                    return
                if self._pending_camera_crossfade:
                    self._pending_camera_crossfade = False
                    self._start_crossfade(self._crossfade_from)
                self._paint_video_image(qimage)
        finally:
            self.camera_worker.mark_frame_consumed()

    def _paint_frozen_frame(self):
        base = self._frozen_image if self._frozen_image is not None else self._last_video_image
        if self.freeze_brb_mode:
            brb = create_brb_image(base, self.curr_w, self.curr_h, self.freeze_brb_text)
            self._paint_video_image(brb)
        elif base is not None:
            self._paint_video_image(base)
        else:
            brb = create_brb_image(None, self.curr_w, self.curr_h, self.freeze_brb_text)
            self._paint_video_image(brb)

    def _on_camera_status_changed(self, connected: bool, message: str):
        self._camera_connected = connected
        self._status_message = message
        if not connected and not self.use_avatar:
            self._cancel_crossfade()
            self.video_label.setPixmap(QPixmap())
            self.video_label.setText(message or "Câmera sem sinal")

    def _paint_video_image(self, qimage: QImage):
        pulse = self._effective_audio_pulse()
        self._last_rendered_pulse = pulse
        pixmap = VideoProcessor.create_masked_pixmap(
            qimage,
            self.curr_w,
            self.curr_h,
            self._effective_mode(),
            self.current_border_color,
            border_width=self.border_width,
            show_border=self.show_border,
            corner_radius=self.corner_radius,
            border_style=self._effective_border_style(),
            border_color_2=self.border_color_2,
            border_gradient_angle=self._effective_gradient_angle(),
            drop_shadow=self.drop_shadow,
            glow_color=self._effective_glow_color(),
            reserve_effect_pad=self._reserve_effect_pad(),
            show_mute_badge=(self.show_mute_badge and self.is_mic_muted),
            audio_pulse=pulse,
            lower_third_enabled=self.lower_third_enabled,
            lower_third_title=self.lower_third_title,
            lower_third_subtitle=self.lower_third_subtitle,
            lower_third_color=self.lower_third_color,
            custom_mask_pixmap=self._effective_custom_mask(),
        )
        self._present_pixmap(pixmap)

    def _render_avatar_if_needed(self):
        """Renderiza o avatar somente quando algum parâmetro visual muda (CPU ~0% parado)."""
        source_pix = self._current_avatar_source_pixmap()
        if not self.use_avatar or source_pix is None or source_pix.isNull():
            return

        eff_mode = self._effective_mode()
        eff_style = self._effective_border_style()
        eff_angle = self._effective_gradient_angle()
        glow_col = self._effective_glow_color()
        pulse = self._effective_audio_pulse()
        self._last_rendered_pulse = pulse
        reserve_pad = self._reserve_effect_pad()
        mute_badge = self.show_mute_badge and self.is_mic_muted
        bg_mode, bg_c1, bg_c2, bg_pix = self._effective_avatar_bg()
        bg_img_key = (
            self.avatar_item_bg_image or self._global_avatar_bg_image
            if bg_mode == AVATAR_BG_MODE_IMAGE
            else ""
        )
        talking = self._is_pngtuber_talking()
        movie_frame = (
            self._avatar_talking_movie.currentFrameNumber()
            if (talking and self._avatar_talking_movie is not None)
            else (
                self._avatar_movie.currentFrameNumber()
                if self._avatar_movie is not None
                else -1
            )
        )
        cache_key = (
            self.avatar_path,
            self.avatar_talking_path if talking else "",
            talking,
            movie_frame,
            round(self._avatar_bounce_y, 1),
            self.avatar_zoom,
            self.avatar_pan_x,
            self.avatar_pan_y,
            self.avatar_mirror,
            self.curr_w,
            self.curr_h,
            eff_mode,
            self.current_border_color,
            self.border_width,
            self.show_border,
            self.corner_radius,
            eff_style,
            self.border_color_2,
            eff_angle,
            self.drop_shadow,
            glow_col,
            round(pulse, 2),
            reserve_pad,
            mute_badge,
            bg_mode,
            bg_c1,
            bg_c2,
            bg_img_key,
            self.lower_third_enabled,
            self.lower_third_title,
            self.lower_third_subtitle,
            self.lower_third_color,
            self.custom_mask_path,
        )
        if (
            cache_key == self._avatar_cache_key
            and self._avatar_cached_pixmap is not None
        ):
            self._present_pixmap(self._avatar_cached_pixmap)
            return

        qimage = process_avatar(
            source_pix,
            self.avatar_zoom,
            self.avatar_pan_x,
            self.avatar_pan_y,
            self.curr_w,
            self.curr_h,
            mirror=self.avatar_mirror,
        )
        pixmap = VideoProcessor.create_masked_pixmap(
            qimage,
            self.curr_w,
            self.curr_h,
            eff_mode,
            self.current_border_color,
            border_width=self.border_width,
            show_border=self.show_border,
            corner_radius=self.corner_radius,
            border_style=eff_style,
            border_color_2=self.border_color_2,
            border_gradient_angle=eff_angle,
            drop_shadow=self.drop_shadow,
            glow_color=glow_col,
            reserve_effect_pad=reserve_pad,
            bg_mode=bg_mode,
            bg_color=bg_c1,
            bg_color_2=bg_c2,
            bg_pixmap=bg_pix,
            show_mute_badge=mute_badge,
            audio_pulse=pulse,
            lower_third_enabled=self.lower_third_enabled,
            lower_third_title=self.lower_third_title,
            lower_third_subtitle=self.lower_third_subtitle,
            lower_third_color=self.lower_third_color,
            custom_mask_pixmap=self._effective_custom_mask(),
            content_offset_y=self._avatar_bounce_y,
        )
        self._avatar_cache_key = cache_key
        self._avatar_cached_pixmap = pixmap
        self._present_pixmap(pixmap)

    def _push_worker_params(self):
        if hasattr(self, "camera_worker") and self.camera_worker is not None:
            self.camera_worker.update_params(
                zoom=self.zoom,
                pan_x=self.pan_x,
                pan_y=self.pan_y,
                target_w=self.curr_w,
                target_h=self.curr_h,
                mirror=self.mirror_video,
                brightness=self.video_brightness,
                contrast=self.video_contrast,
                saturation=self.video_saturation,
                video_filter=self.video_filter,
                vbg_mode=self.virtual_bg_mode,
                vbg_engine=self.virtual_bg_engine,
                vbg_blur=self.virtual_bg_blur,
                vbg_color=self.virtual_bg_color,
                vbg_color_2=self.virtual_bg_color_2,
                vbg_image=self.virtual_bg_image,
                vbg_chroma_color=self.virtual_bg_chroma_color,
                vbg_chroma_tolerance=self.virtual_bg_chroma_tolerance,
                rotation=self.camera_rotation,
                auto_framing=self.auto_framing,
            )

    def _refresh_display(self):
        self._recompute_border_color()
        self._sync_toolbar_states()
        self._sync_gradient_timer()
        self._sync_avatar_movies()
        self._repaint_current_visual()

    # ==========================================
    # Sessão de Ações (Toggles e Live Sync)
    # ==========================================

    def apply_live_settings(self, settings: dict):
        """
        Aplica alterações feitas no Launcher em tempo real no widget aberto,
        alterando apenas o que o usuário efetivamente mudou.
        """
        prev_mode = self.mode

        if "border_color" in settings:
            new_global_color = settings["border_color"] or "#4d6fc4"
            if new_global_color != self._global_border_color:
                self._global_border_color = new_global_color
                if not self._using_avatar_custom_border:
                    self.border_color = new_global_color
        if "border_mode" in settings:
            new_global_bmode = settings["border_mode"] or "Cor Sólida"
            if new_global_bmode != self._global_border_mode:
                self._global_border_mode = new_global_bmode
                if not self._using_avatar_custom_border:
                    self.border_mode = new_global_bmode
        if "last_mode" in settings and settings["last_mode"] in SUPPORTED_MODES:
            new_global_mode = settings["last_mode"]
            if new_global_mode != self._global_mode:
                self._global_mode = new_global_mode
                if not self._using_avatar_custom_mode:
                    self.mode = new_global_mode
                    if self.cam_name:
                        self.mode_key = f"{self.cam_name}_{self.mode}"
        if "border_width" in settings:
            self.border_width = float(settings["border_width"])
        if "border_style" in settings:
            self.border_style = str(settings["border_style"] or BORDER_STYLE_SOLID)
        if "border_color_2" in settings:
            self.border_color_2 = str(settings["border_color_2"] or "#A855F7")
        if "border_gradient_angle" in settings:
            self.border_gradient_angle = int(settings["border_gradient_angle"])
            if not self.border_gradient_animate:
                self._animated_gradient_angle = float(self.border_gradient_angle)
        if "border_gradient_animate" in settings:
            self.border_gradient_animate = bool(settings["border_gradient_animate"])
        if "border_gradient_speed" in settings:
            self.border_gradient_speed = max(
                1, min(10, int(settings["border_gradient_speed"]))
            )
        if "audio_idle_color" in settings:
            self.audio_idle_color = str(settings["audio_idle_color"] or "#2d2d2d")
        if "audio_active_color" in settings:
            self.audio_active_color = str(settings["audio_active_color"] or "#2ecc71")
        if "audio_glow" in settings:
            self.audio_glow = bool(settings["audio_glow"])
        if "audio_reactive_pulse" in settings:
            self.audio_reactive_pulse = bool(settings["audio_reactive_pulse"])
        if "corner_radius" in settings:
            self.corner_radius = max(0, min(60, int(settings["corner_radius"])))
        if "drop_shadow" in settings:
            self.drop_shadow = bool(settings["drop_shadow"])
        if "lower_third_enabled" in settings:
            self.lower_third_enabled = bool(settings["lower_third_enabled"])
        if "lower_third_title" in settings:
            self.lower_third_title = str(settings["lower_third_title"] or "").strip()
        if "lower_third_subtitle" in settings:
            self.lower_third_subtitle = str(
                settings["lower_third_subtitle"] or ""
            ).strip()
        if "lower_third_color" in settings:
            self.lower_third_color = (
                str(settings["lower_third_color"] or "#0F1117").strip() or "#0F1117"
            )
        if "custom_mask_path" in settings:
            self.custom_mask_path = str(settings["custom_mask_path"] or "").strip()
        opacity_changed = False
        if "widget_opacity" in settings:
            new_op = max(30, min(100, int(settings["widget_opacity"])))
            if new_op != self.widget_opacity:
                self.widget_opacity = new_op
                opacity_changed = True
        if "click_through_opacity" in settings:
            new_ct_op = max(20, min(100, int(settings["click_through_opacity"])))
            if new_ct_op != self.click_through_opacity:
                self.click_through_opacity = new_ct_op
                opacity_changed = True
        if opacity_changed and self.isVisible() and not self._closing_with_fade:
            self.setWindowOpacity(self._target_window_opacity())
        if "show_mute_badge" in settings:
            self.show_mute_badge = bool(settings["show_mute_badge"])
        if "avatar_bg_mode" in settings:
            self._global_avatar_bg_mode = str(
                settings["avatar_bg_mode"] or AVATAR_BG_MODE_TRANSPARENT
            )
        if "avatar_bg_color" in settings:
            self._global_avatar_bg_color = str(settings["avatar_bg_color"] or "#161A24")
        if "avatar_bg_color_2" in settings:
            self._global_avatar_bg_color_2 = str(
                settings["avatar_bg_color_2"] or "#5B7CFA"
            )
        if "avatar_bg_image" in settings:
            self._global_avatar_bg_image = str(settings["avatar_bg_image"] or "")
        if "avatar_item_bg_mode" in settings:
            self.avatar_item_bg_mode = str(settings["avatar_item_bg_mode"] or "").strip()
        if "avatar_item_bg_color" in settings:
            self.avatar_item_bg_color = str(
                settings["avatar_item_bg_color"] or ""
            ).strip()
        if "avatar_item_bg_color_2" in settings:
            self.avatar_item_bg_color_2 = str(
                settings["avatar_item_bg_color_2"] or ""
            ).strip()
        if "avatar_item_bg_image" in settings:
            self.avatar_item_bg_image = str(
                settings["avatar_item_bg_image"] or ""
            ).strip()
        if "show_border" in settings:
            self.show_border = bool(settings["show_border"])
        if "mirror_video" in settings:
            self.mirror_video = bool(settings["mirror_video"])
        if "camera_rotation" in settings:
            rot_int = int(settings["camera_rotation"])
            self.camera_rotation = rot_int if rot_int in SUPPORTED_ROTATIONS else 0
        if "auto_framing" in settings:
            self.auto_framing = bool(settings["auto_framing"])
        if "freeze_brb_mode" in settings:
            self.freeze_brb_mode = bool(settings["freeze_brb_mode"])
        if "freeze_brb_text" in settings:
            self.freeze_brb_text = (
                str(settings["freeze_brb_text"] or "Volto já").strip() or "Volto já"
            )
        if "exclude_from_capture" in settings:
            new_excl = bool(settings["exclude_from_capture"])
            if new_excl != self.exclude_from_capture:
                self.exclude_from_capture = new_excl
                self._apply_capture_exclusion()
        if "avatar_talking_path" in settings:
            new_talk = str(settings["avatar_talking_path"] or "").strip()
            if new_talk != self.avatar_talking_path:
                self._load_talking_pixmap(new_talk)
        if "avatar_pngtuber_bounce" in settings:
            self.avatar_pngtuber_bounce = bool(settings["avatar_pngtuber_bounce"])
        if "video_brightness" in settings:
            self.video_brightness = max(-50, min(50, int(settings["video_brightness"])))
        if "video_contrast" in settings:
            self.video_contrast = max(50, min(150, int(settings["video_contrast"])))
        if "video_saturation" in settings:
            self.video_saturation = max(0, min(200, int(settings["video_saturation"])))
        if "video_filter" in settings:
            self.video_filter = str(settings["video_filter"] or VIDEO_FILTER_NATURAL)
        if "virtual_bg_mode" in settings:
            self.virtual_bg_mode = str(settings["virtual_bg_mode"] or VBG_MODE_NONE)
        if "virtual_bg_engine" in settings:
            self.virtual_bg_engine = str(settings["virtual_bg_engine"] or VBG_ENGINE_AI)
        if "virtual_bg_blur" in settings:
            self.virtual_bg_blur = max(5, min(55, int(settings["virtual_bg_blur"])))
        if "virtual_bg_color" in settings:
            self.virtual_bg_color = str(settings["virtual_bg_color"] or "#161A24")
        if "virtual_bg_color_2" in settings:
            self.virtual_bg_color_2 = str(settings["virtual_bg_color_2"] or "#5B7CFA")
        if "virtual_bg_image" in settings:
            self.virtual_bg_image = str(settings["virtual_bg_image"] or "")
        if "virtual_bg_chroma_color" in settings:
            self.virtual_bg_chroma_color = str(
                settings["virtual_bg_chroma_color"] or "#00ff00"
            )
        if "virtual_bg_chroma_tolerance" in settings:
            self.virtual_bg_chroma_tolerance = max(
                5, min(100, int(settings["virtual_bg_chroma_tolerance"]))
            )
        if "snap_to_edges" in settings:
            self.snap_to_edges = bool(settings["snap_to_edges"])
        keep_within_changed = False
        if "keep_within_screen" in settings:
            new_keep_within = bool(settings["keep_within_screen"])
            if new_keep_within != self.keep_within_screen:
                self.keep_within_screen = new_keep_within
                keep_within_changed = True
        if "hide_toolbar" in settings:
            self.hide_toolbar_flag = bool(settings["hide_toolbar"])
            if self.hide_toolbar_flag:
                self.controls_container.hide()
        if "keep_camera_on_avatar" in settings:
            self.keep_camera_on_avatar = bool(settings["keep_camera_on_avatar"])
            if self.use_avatar:
                self.camera_worker.set_paused(
                    True, release_device=not self.keep_camera_on_avatar
                )
        if "hotkey_focus_only" in settings:
            self.hotkey_focus_only = bool(settings["hotkey_focus_only"])
        if "mic_device" in settings and settings["mic_device"] is not None:
            self.mic_device = int(settings["mic_device"])
        if "audio_sensitivity" in settings:
            self.audio_sensitivity = float(settings["audio_sensitivity"])
            SharedAudioManager.set_sensitivity(self.audio_sensitivity)
        if "audio_threshold" in settings:
            self.audio_threshold = float(settings["audio_threshold"])

        avatar_switched = False
        source_toggled = False
        prev_pix = None
        if "avatar_path" in settings and settings["avatar_path"] != self.avatar_path:
            if self.use_avatar:
                prev_pix = self.video_label.pixmap()
                if prev_pix.isNull() and self._current_pixmap is not None:
                    prev_pix = self._current_pixmap
            was_using_avatar = self.use_avatar
            self._load_avatar_pixmap(settings["avatar_path"])
            if "selected_avatar_id" in settings:
                self.avatar_id = str(settings["selected_avatar_id"] or "").strip()
            if was_using_avatar and self.avatar_pixmap is not None:
                self.use_avatar = True
                avatar_switched = True
            elif was_using_avatar and self.avatar_pixmap is None:
                self.use_avatar = False
                self._last_synced_use_avatar = False
                self.camera_worker.set_paused(False, release_device=False)
        elif "selected_avatar_id" in settings and not self.avatar_id:
            self.avatar_id = str(settings["selected_avatar_id"] or "").strip()

        if "use_avatar" in settings:
            desired_use_avatar = bool(settings["use_avatar"])
            if desired_use_avatar != self._last_synced_use_avatar:
                self._last_synced_use_avatar = desired_use_avatar
                if desired_use_avatar and self.avatar_pixmap and not self.use_avatar:
                    if prev_pix is None:
                        prev_pix = self.video_label.pixmap()
                        if prev_pix.isNull() and self._current_pixmap is not None:
                            prev_pix = self._current_pixmap
                    self.use_avatar = True
                    source_toggled = True
                    self._pending_camera_crossfade = False
                    self.camera_worker.set_paused(
                        True,
                        release_device=not self.keep_camera_on_avatar,
                        release_delay_s=0.0 if self.keep_camera_on_avatar else 10.0,
                    )
                elif not desired_use_avatar and self.use_avatar:
                    if prev_pix is None:
                        prev_pix = self.video_label.pixmap()
                        if prev_pix.isNull() and self._current_pixmap is not None:
                            prev_pix = self._current_pixmap
                    self.use_avatar = False
                    source_toggled = True
                    self.camera_worker.set_paused(False, release_device=False)

        if "avatar_zoom" in settings:
            self.avatar_zoom = int(settings["avatar_zoom"])
        if "avatar_pan_x" in settings:
            self.avatar_pan_x = int(settings["avatar_pan_x"])
        if "avatar_pan_y" in settings:
            self.avatar_pan_y = int(settings["avatar_pan_y"])
        if "avatar_mirror" in settings:
            self.avatar_mirror = bool(settings["avatar_mirror"])

        av_mode_changed = False
        if "avatar_mode" in settings:
            new_av_mode = str(settings["avatar_mode"] or "").strip()
            if new_av_mode != self.avatar_mode:
                self.avatar_mode = new_av_mode
                av_mode_changed = True

        av_size_changed = False
        if "avatar_size" in settings and settings["avatar_size"] is not None:
            new_av_size = max(
                MIN_WIDGET_SIZE, min(MAX_WIDGET_SIZE, int(settings["avatar_size"]))
            )
            if new_av_size != self.avatar_size:
                self.avatar_size = new_av_size
                av_size_changed = True

        av_border_changed = False
        if "avatar_border_mode" in settings:
            new_av_bmode = str(settings["avatar_border_mode"] or "").strip()
            if new_av_bmode != self.avatar_border_mode:
                self.avatar_border_mode = new_av_bmode
                av_border_changed = True
        if "avatar_border_color" in settings:
            new_av_bcolor = str(settings["avatar_border_color"] or "").strip()
            if new_av_bcolor != self.avatar_border_color:
                self.avatar_border_color = new_av_bcolor
                av_border_changed = True

        # Aplica mudanças de shape/tamanho/borda do avatar somente quando o usuário troca de avatar
        # ou edita explicitamente o avatar enquanto ele está ativo no widget
        avatar_size_applied = False
        if self.use_avatar and self.avatar_pixmap:
            if avatar_switched or av_mode_changed:
                if self.avatar_mode in SUPPORTED_MODES:
                    self._using_avatar_custom_mode = True
                    self.mode = self.avatar_mode
                else:
                    self._using_avatar_custom_mode = False
                    self.mode = self._global_mode
                if self.cam_name:
                    self.mode_key = f"{self.cam_name}_{self.mode}"

            if (avatar_switched or av_size_changed) and self.avatar_size is not None:
                self._using_avatar_custom_size = True
                min_base = min_base_size_for_mode(self.mode, MIN_WIDGET_SIZE)
                clamped_av_size = max(min_base, min(MAX_WIDGET_SIZE, self.avatar_size))
                if clamped_av_size != self.base_width:
                    self.base_width = clamped_av_size
                    avatar_size_applied = True

            if avatar_switched or av_border_changed:
                if self.avatar_border_mode in (
                    AVATAR_BORDER_MODE_SOLID,
                    AVATAR_BORDER_MODE_AUDIO,
                ):
                    self._using_avatar_custom_border = True
                    self.border_mode = self.avatar_border_mode
                    if (
                        self.avatar_border_mode == AVATAR_BORDER_MODE_SOLID
                        and self.avatar_border_color
                    ):
                        self.border_color = self.avatar_border_color
                    else:
                        self.border_color = self._global_border_color
                else:
                    self._using_avatar_custom_border = False
                    self.border_mode = self._global_border_mode
                    self.border_color = self._global_border_color

        if "hotkeys" in settings:
            self.controls_container.update_tooltips(settings["hotkeys"])

        self._sync_audio_attachment()
        shape_changed = self.mode != prev_mode
        if (
            (avatar_switched or source_toggled)
            and not shape_changed
            and not avatar_size_applied
            and prev_pix is not None
            and not prev_pix.isNull()
        ):
            if self.use_avatar or (
                self.keep_camera_on_avatar and self._last_video_image is not None
            ):
                self._start_crossfade(prev_pix)
            elif self.isVisible():
                self._cancel_crossfade()
                self._crossfade_from = prev_pix.copy()
                self._pending_camera_crossfade = True

        # Zoom/pan/tamanho da câmera só se aplicam se for a mesma câmera selecionada no Launcher
        size_changed = shape_changed or avatar_size_applied
        if settings.get("target_cam_index") == self.cam_index:
            if "zoom" in settings:
                self.zoom = int(settings["zoom"])
            if "pan_x" in settings:
                self.pan_x = int(settings["pan_x"])
            if "pan_y" in settings:
                self.pan_y = int(settings["pan_y"])
            if "size" in settings:
                new_global_size = int(settings["size"])
                if new_global_size != self._global_size:
                    self._global_size = new_global_size
                    if not self._using_avatar_custom_size:
                        min_base = min_base_size_for_mode(self.mode, MIN_WIDGET_SIZE)
                        clamped_size = max(
                            min_base, min(MAX_WIDGET_SIZE, new_global_size)
                        )
                        if clamped_size != self.base_width:
                            self.base_width = clamped_size
                            size_changed = True

        if size_changed:
            self.update_ui_geometry()
        else:
            if keep_within_changed and self.keep_within_screen:
                self._enforce_screen_bounds(persist=True, animate=True)
            self._push_worker_params()
            self._refresh_display()

    def toggle_avatar(self):
        """Alterna apenas a fonte entre Câmera e Avatar com cross-fade suave, preservando formato e demais configurações do widget."""
        if self.avatar_pixmap and not self.avatar_pixmap.isNull():
            prev_pix = self.video_label.pixmap()
            if prev_pix.isNull() and self._current_pixmap is not None:
                prev_pix = self._current_pixmap

            self.use_avatar = not self.use_avatar
            self._last_synced_use_avatar = self.use_avatar
            self._sync_audio_attachment()

            if self.use_avatar:
                self.is_frozen = False
                self._frozen_image = None
                self._pending_camera_crossfade = False
                self.camera_worker.set_paused(
                    True,
                    release_device=not self.keep_camera_on_avatar,
                    release_delay_s=0.0 if self.keep_camera_on_avatar else 10.0,
                )
                self._start_crossfade(prev_pix)
                self._refresh_display()
            else:
                self._sync_avatar_movies()
                self.camera_worker.set_paused(False, release_device=False)
                if self.keep_camera_on_avatar and self._last_video_image is not None:
                    self._start_crossfade(prev_pix)
                    self._refresh_display()
                else:
                    # Aguarda o 1º frame real da webcam reaberta mantendo o avatar até dissolver
                    self._cancel_crossfade()
                    if not prev_pix.isNull() and self.isVisible():
                        self._crossfade_from = prev_pix.copy()
                        self._pending_camera_crossfade = True
                    self._recompute_border_color()
                    self._sync_toolbar_states()
            self.store_current_state()

    def toggle_mic(self):
        """Muta/Desmuta visualmente o microfone, forçando a borda a ficar vermelha."""
        self.is_mic_muted = not self.is_mic_muted
        self._refresh_display()
        self.store_current_state()

    def toggle_mirror(self):
        """Alterna o espelhamento horizontal da fonte ativa (Avatar ou Vídeo)."""
        if self.use_avatar and self.avatar_pixmap:
            self.avatar_mirror = not self.avatar_mirror
            self._refresh_display()
        else:
            self.mirror_video = not self.mirror_video
            self._push_worker_params()
        self.store_current_state()

    def set_camera_rotation(self, degrees: int):
        """Define a rotação da webcam (0°, 90°, 180°, 270°)."""
        deg = int(degrees) % 360
        if deg not in SUPPORTED_ROTATIONS or deg == self.camera_rotation:
            return
        self.camera_rotation = deg
        self._push_worker_params()
        self.store_current_state()

    def rotate_camera(self, step: int = 90):
        """Rotaciona a webcam em incrementos de 90°."""
        self.set_camera_rotation((self.camera_rotation + int(step)) % 360)

    def toggle_auto_framing(self):
        """Ativa/desativa o auto-enquadramento facial (Auto-Framing)."""
        self.auto_framing = not self.auto_framing
        self._push_worker_params()
        self.store_current_state()

    def toggle_freeze(self):
        """Congela o último frame da câmera ou exibe o overlay 'Volto já' (BRB)."""
        if self.use_avatar:
            return
        self.is_frozen = not self.is_frozen
        if self.is_frozen:
            self._frozen_image = (
                self._last_video_image.copy()
                if self._last_video_image is not None
                else None
            )
            self._paint_frozen_frame()
        else:
            self._frozen_image = None
            if self._last_video_image is not None:
                self._paint_video_image(self._last_video_image)

    def _apply_capture_exclusion(self) -> bool:
        """Aplica/remove WDA_EXCLUDEFROMCAPTURE na janela do widget (Windows)."""
        if not IS_WINDOWS:
            return False
        try:
            hwnd = int(self.winId())
        except Exception:  # noqa: BLE001
            return False
        return set_window_exclude_from_capture(hwnd, self.exclude_from_capture)

    def toggle_exclude_from_capture(self):
        """Alterna ocultar o widget de gravações e compartilhamentos de tela."""
        self.exclude_from_capture = not self.exclude_from_capture
        self._apply_capture_exclusion()
        self.config_manager.set_global(
            "exclude_from_capture", self.exclude_from_capture
        )

    def move_to_corner(self, corner: str):
        """Teleporta o widget com deslize suave para um dos 4 cantos do monitor atual."""
        self._pinned_corner = str(corner)
        margin = SNAP_MARGIN if self.snap_to_edges else 0
        nx, ny = get_screen_corner_pos(
            self.x(), self.y(), self.curr_w, self.curr_h, corner, margin=margin
        )
        self._move_to(nx, ny, animate=True)
        self.store_current_state()

    def cycle_corner(self) -> str:
        """Move o widget para o próximo canto no sentido horário e retorna o nome do canto."""
        margin = SNAP_MARGIN if self.snap_to_edges else 0
        corner, nx, ny = get_next_corner_pos(
            self.x(), self.y(), self.curr_w, self.curr_h, margin=margin
        )
        self._pinned_corner = corner
        self._move_to(nx, ny, animate=True)
        self.store_current_state()
        return corner

    def toggle_camera(self):
        """Pula para a próxima câmera ativa disponível no sistema."""
        try:
            configs = self.config_manager.configs
            ignored = configs.get("ignored_cameras", [])

            new_index, new_cam_name = DeviceManager.get_next_available_camera(
                self.cam_index, ignored
            )

            if new_index == -1 or new_cam_name is None:
                logger.info(
                    "Nenhuma câmera disponível (todas filtradas ou desconectadas)."
                )
                return

            if new_index != self.cam_index:
                self.store_current_state()
                self.cam_index = new_index
                self.cam_name = new_cam_name
                self.mode_key = f"{new_cam_name}_{self.mode}"

                mode_cfg = configs.get(self.mode_key, configs.get(self.mode, {}))
                min_base = min_base_size_for_mode(self.mode, MIN_WIDGET_SIZE)
                self.base_width = max(
                    min_base,
                    min(MAX_WIDGET_SIZE, int(mode_cfg.get("size", self.base_width))),
                )
                self.zoom = int(mode_cfg.get("zoom", 100))
                self.pan_x = int(mode_cfg.get("pan_x", 50))
                self.pan_y = int(mode_cfg.get("pan_y", 50))
                self.mirror_video = bool(
                    mode_cfg.get("mirror", configs.get("mirror_video", True))
                )

                self.avatar_zoom = int(configs.get("avatar_zoom", 100))
                self.avatar_pan_x = int(configs.get("avatar_pan_x", 50))
                self.avatar_pan_y = int(configs.get("avatar_pan_y", 50))

                self.update_ui_geometry()

                if "x" in mode_cfg and "y" in mode_cfg:
                    vx, vy = get_valid_window_pos(
                        mode_cfg["x"], mode_cfg["y"], self.curr_w, self.curr_h
                    )
                    if self.keep_within_screen:
                        vx, vy = self._clamp_to_screen(vx, vy)
                    self.target_pos = QPoint(vx, vy)
                    self.move(self.target_pos)

                self._push_worker_params()
                self.camera_worker.switch_camera(self.cam_index)
                if self.use_avatar:
                    self.camera_worker.set_paused(
                        True, release_device=not self.keep_camera_on_avatar
                    )
                self.config_manager.set_global("last_camera_name", new_cam_name)
                self.update()
                logger.info(
                    "Câmera alterada: %s | Zoom: %s%% | Pan: (%s%%, %s%%)",
                    new_cam_name,
                    self.zoom,
                    self.pan_x,
                    self.pan_y,
                )
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao trocar câmera: %s", e)

    def set_format(self, new_mode: str):
        """Define diretamente o formato geométrico do widget e persiste apenas no escopo ativo."""
        if new_mode not in SUPPORTED_MODES or new_mode == self.mode:
            return

        self.store_current_state()
        self.mode = new_mode

        if not self.cam_name:
            all_cams = DeviceManager.get_cameras()
            self.cam_name = (
                all_cams[self.cam_index] if 0 <= self.cam_index < len(all_cams) else ""
            )

        self.mode_key = f"{self.cam_name}_{self.mode}"

        if self.use_avatar and self._using_avatar_custom_mode:
            self.avatar_mode = new_mode
            sel_id = self.avatar_id or self.config_manager.get("selected_avatar_id", "")
            if sel_id:
                AvatarManager.update_avatar(
                    self.config_manager.configs, sel_id, mode=self.avatar_mode
                )
            self.update_ui_geometry()
            self.config_manager.set_global("avatar_mode", self.avatar_mode)
            logger.info("Formato do avatar alterado para: %s", self.avatar_mode)
            return

        self._using_avatar_custom_mode = False
        self._global_mode = new_mode
        configs = self.config_manager.configs
        mode_cfg = configs.get(self.mode_key, configs.get(self.mode, {}))
        min_base = min_base_size_for_mode(self.mode, MIN_WIDGET_SIZE)
        self.base_width = max(
            min_base,
            min(MAX_WIDGET_SIZE, int(mode_cfg.get("size", self.base_width))),
        )
        self.zoom = int(mode_cfg.get("zoom", 100))
        self.pan_x = int(mode_cfg.get("pan_x", 50))
        self.pan_y = int(mode_cfg.get("pan_y", 50))
        self.avatar_zoom = int(configs.get("avatar_zoom", 100))
        self.avatar_pan_x = int(configs.get("avatar_pan_x", 50))
        self.avatar_pan_y = int(configs.get("avatar_pan_y", 50))

        self.update_ui_geometry()
        self._push_worker_params()
        self._refresh_display()
        self.config_manager.set_global("last_mode", self.mode)
        logger.info("Formato alterado para: %s", self.mode)

    def toggle_format(self):
        """Alterna ciclicamente entre os formatos suportados (ignora máscara personalizada vazia)."""
        modes = (
            list(SUPPORTED_MODES)
            if self.custom_mask_path
            else [m for m in SUPPORTED_MODES if m != MODE_CUSTOM_MASK]
        )
        try:
            current_idx = modes.index(self.mode)
            next_idx = (current_idx + 1) % len(modes)
        except ValueError:
            next_idx = 0
        self.set_format(modes[next_idx])

    def toggle_border_mode(self):
        """Alterna entre 'Cor Sólida' e 'Sinalizador de Áudio' (Modo Discord)."""
        self.border_mode = (
            AVATAR_BORDER_MODE_AUDIO
            if self.border_mode == AVATAR_BORDER_MODE_SOLID
            else AVATAR_BORDER_MODE_SOLID
        )

        if self.use_avatar and self._using_avatar_custom_border:
            self.avatar_border_mode = self.border_mode
            sel_id = self.avatar_id or self.config_manager.get("selected_avatar_id", "")
            if sel_id:
                AvatarManager.update_avatar(
                    self.config_manager.configs,
                    sel_id,
                    border_mode=self.avatar_border_mode,
                )
            self._sync_audio_attachment()
            self._refresh_display()
            self.config_manager.set_global(
                "avatar_border_mode", self.avatar_border_mode
            )
            logger.info(
                "Modo de borda do avatar alterado para: %s", self.avatar_border_mode
            )
            return

        self._using_avatar_custom_border = False
        self._global_border_mode = self.border_mode
        self._sync_audio_attachment()
        self._refresh_display()
        self.config_manager.set_global("border_mode", self.border_mode)
        logger.info("Modo de borda alterado para: %s", self.border_mode)

    def toggle_border_visibility(self):
        """Ativa ou desativa a renderização visual da borda e persiste a preferência."""
        self.show_border = not self.show_border
        self._refresh_display()
        self.config_manager.set_global("show_border", self.show_border)

    def toggle_click_through(self):
        """
        Alterna o modo Click-Through (travar posição e atravessar cliques do mouse).
        """
        self.click_through = not self.click_through
        was_visible = self.isVisible()
        current_pos = self.target_pos if self._is_pos_animating() else self.pos()
        self._cancel_pos_animation()
        self.target_pos = current_pos
        self.controls_container.hide()
        self._apply_window_flags()
        if IS_MACOS:
            self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        if was_visible:
            self.show()
            self.move(self.target_pos)
            self._apply_capture_exclusion()
            self._refresh_display()
            self._start_fade(
                self.windowOpacity(),
                self._target_window_opacity(),
                140,
                QEasingCurve.Type.OutCubic,
            )
            if not self.click_through:
                self.raise_()
                self.activateWindow()
        self.config_manager.set_global("click_through", self.click_through)
        if self.launcher is not None and hasattr(
            self.launcher, "on_pip_click_through_changed"
        ):
            self.launcher.on_pip_click_through_changed(self)
        logger.info("Modo Click-Through: %s", self.click_through)

    def _start_fade(
        self,
        start_val: float,
        end_val: float,
        duration_ms: int,
        curve: QEasingCurve.Type,
        on_finished=None,
    ):
        if self._fade_anim is not None:
            self._fade_anim.stop()
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(duration_ms)
        anim.setStartValue(float(start_val))
        anim.setEndValue(float(end_val))
        anim.setEasingCurve(curve)
        if on_finished is not None:
            anim.finished.connect(on_finished)
        self._fade_anim = anim
        anim.start()

    def toggle_visibility(self):
        """Esconde ou mostra a janela com animação suave de fade in/out."""
        if self._closing_with_fade:
            return

        if self.isVisible():
            if not self._is_pos_animating():
                self.target_pos = self.pos()
            self._cancel_pos_animation()
            self._start_fade(
                self.windowOpacity(),
                0.0,
                150,
                QEasingCurve.Type.InCubic,
                on_finished=self._on_fade_out_finished,
            )
        else:
            self.setWindowOpacity(0.0)
            self.show()
            self.move(self.target_pos)
            self.activateWindow()
            if not self.use_avatar:
                self.camera_worker.set_paused(False, release_device=False)
            self._start_fade(
                0.0, self._target_window_opacity(), 180, QEasingCurve.Type.OutCubic
            )

    def _on_fade_out_finished(self):
        self.hide()
        self._grad_timer.stop()
        self._stop_avatar_movies()
        if not self.use_avatar:
            self.camera_worker.set_paused(True, release_device=False)

    # ==========================================
    # Sessão de Geometria, Snap e Persistência
    # ==========================================

    def showEvent(self, event):
        super().showEvent(event)
        was_initializing = self._initializing
        if self.keep_within_screen:
            cx, cy = self._clamp_to_screen(self.target_pos.x(), self.target_pos.y())
            self.target_pos = QPoint(cx, cy)
        self.move(self.target_pos)
        self._apply_capture_exclusion()
        self.activateWindow()
        self.raise_()
        self._initializing = False
        self._sync_gradient_timer()
        self._sync_avatar_movies()
        if self.use_avatar and self.avatar_pixmap:
            self._render_avatar_if_needed()
        target_op = self._target_window_opacity()
        if was_initializing:
            self._start_fade(0.0, target_op, 180, QEasingCurve.Type.OutCubic)
        elif self.windowOpacity() < 0.05 and (
            self._fade_anim is None
            or self._fade_anim.state() != QPropertyAnimation.State.Running
        ):
            self._start_fade(0.0, target_op, 160, QEasingCurve.Type.OutCubic)

    def update_ui_geometry(self):
        """
        Recalcula proporções reais da janela com base no formato efetivo e adapta/centraliza
        a FloatingToolbar para caber mesmo em widgets pequenos.
        """
        self._cancel_crossfade()
        prev_w = getattr(self, "curr_w", self.width())
        prev_h = getattr(self, "curr_h", self.height())
        base_pos = self.target_pos if self._is_pos_animating() else self.pos()
        prev_cx = base_pos.x() + prev_w // 2
        prev_cy = base_pos.y() + prev_h // 2
        eff_mode = self._effective_mode()
        min_base = min_base_size_for_mode(eff_mode, MIN_WIDGET_SIZE)
        effective_base = max(min_base, min(MAX_WIDGET_SIZE, int(self.base_width)))
        if eff_mode == self.mode:
            self.base_width = effective_base
        self.curr_w, self.curr_h = compute_dimensions(effective_base, eff_mode)
        self.setFixedSize(self.curr_w, self.curr_h)
        self.video_label.setGeometry(0, 0, self.curr_w, self.curr_h)

        container_w, container_h = self.controls_container.adapt_to_size(
            self.curr_w, self.curr_h, mode=eff_mode
        )
        self.controls_container.setGeometry(
            int((self.curr_w - container_w) / 2),
            int((self.curr_h - container_h) / 2),
            container_w,
            container_h,
        )
        self._push_worker_params()
        if self._initializing:
            if self.keep_within_screen:
                cx, cy = self._clamp_to_screen(
                    self.target_pos.x(), self.target_pos.y()
                )
                self.target_pos = QPoint(cx, cy)
        else:
            self._cancel_pos_animation()
            if self._pinned_corner is not None:
                margin = SNAP_MARGIN if self.snap_to_edges else 0
                anchor_x = prev_cx - self.curr_w // 2
                anchor_y = prev_cy - self.curr_h // 2
                nx, ny = get_screen_corner_pos(
                    anchor_x,
                    anchor_y,
                    self.curr_w,
                    self.curr_h,
                    self._pinned_corner,
                    margin=margin,
                )
                self._move_to(nx, ny, animate=False)
            else:
                self._enforce_screen_bounds(persist=False, animate=False)
            self._refresh_display()
            self.store_current_state()

    def resize_widget(self, delta: int):
        """Aumenta ou diminui a janela garantindo mínimo de 120x120 em todos os formatos."""
        min_base = min_base_size_for_mode(self._effective_mode(), MIN_WIDGET_SIZE)
        new_size = max(min_base, min(MAX_WIDGET_SIZE, self.base_width + int(delta)))
        if new_size != self.base_width:
            self.base_width = new_size
            if self.use_avatar and self._using_avatar_custom_size:
                self.avatar_size = new_size
            self.update_ui_geometry()

    def _connect_screen_signals(self):
        """Observa adição/remoção de monitores e mudanças de área útil (resolução/barra de tarefas)."""
        app = QGuiApplication.instance()
        if not isinstance(app, QGuiApplication):
            return
        try:
            app.screenAdded.connect(self._on_screen_added)
            app.screenRemoved.connect(self._on_screen_removed)
        except Exception:  # noqa: BLE001, S110
            pass
        for screen in QGuiApplication.screens():
            self._watch_screen(screen)

    def _watch_screen(self, screen):
        if screen is None or screen in self._watched_screens:
            return
        try:
            screen.availableGeometryChanged.connect(self._on_screen_geometry_changed)
            self._watched_screens.append(screen)
        except Exception:  # noqa: BLE001, S110
            pass

    def _disconnect_screen_signals(self):
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            for sig, slot in (
                (app.screenAdded, self._on_screen_added),
                (app.screenRemoved, self._on_screen_removed),
            ):
                try:
                    sig.disconnect(slot)
                except Exception:  # noqa: BLE001, S110
                    pass
        for screen in list(self._watched_screens):
            try:
                screen.availableGeometryChanged.disconnect(
                    self._on_screen_geometry_changed
                )
            except Exception:  # noqa: BLE001, S110
                pass
        self._watched_screens.clear()

    def _on_screen_added(self, screen):
        self._watch_screen(screen)

    def _on_screen_removed(self, screen):
        if screen in self._watched_screens:
            try:
                screen.availableGeometryChanged.disconnect(
                    self._on_screen_geometry_changed
                )
            except Exception:  # noqa: BLE001, S110
                pass
            self._watched_screens.remove(screen)
        self._on_screen_geometry_changed()

    def _on_screen_geometry_changed(self, _geo=None):
        """Reajusta automaticamente o widget se um monitor for removido ou a área útil mudar."""
        if self._cleaned_up or self._initializing:
            return
        if self._pinned_corner is not None:
            margin = SNAP_MARGIN if self.snap_to_edges else 0
            nx, ny = get_screen_corner_pos(
                self.x(),
                self.y(),
                self.curr_w,
                self.curr_h,
                self._pinned_corner,
                margin=margin,
            )
            self._move_to(nx, ny, animate=True)
            self.store_current_state()
            return
        if not self.keep_within_screen:
            return
        self._enforce_screen_bounds(persist=True, animate=True)

    def _is_pos_animating(self) -> bool:
        return (
            self._pos_anim is not None
            and self._pos_anim.state() == QPropertyAnimation.State.Running
        )

    def _cancel_pos_animation(self):
        if self._pos_anim is not None:
            self._pos_anim.stop()
            self._pos_anim = None

    def _on_pos_anim_finished(self):
        self._pos_anim = None

    def _move_to(self, x: int, y: int, animate: bool = False):
        """Move o widget para (x, y), opcionalmente com deslize suave (~120ms)."""
        target = QPoint(int(x), int(y))
        self.target_pos = target
        self._cancel_pos_animation()
        if target == self.pos():
            return
        if animate and self.isVisible():
            anim = QPropertyAnimation(self, b"pos", self)
            anim.setDuration(120)
            anim.setStartValue(self.pos())
            anim.setEndValue(target)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.finished.connect(self._on_pos_anim_finished)
            self._pos_anim = anim
            anim.start()
        else:
            self.move(target)

    def _clamp_to_screen(self, x: int, y: int) -> tuple[int, int]:
        """Mantém o widget completamente dentro da área útil do monitor (respeitando barra de tarefas)."""
        if not self.keep_within_screen:
            return x, y
        return clamp_rect_to_screens(x, y, self.curr_w, self.curr_h)

    def _enforce_screen_bounds(self, persist: bool = False, animate: bool = False) -> bool:
        """Ajusta a posição atual do widget para dentro da área útil da tela se necessário."""
        if not self.keep_within_screen:
            return False
        cx, cy = self._clamp_to_screen(self.x(), self.y())
        if cx != self.x() or cy != self.y():
            self._move_to(cx, cy, animate=animate)
            if persist and not self._initializing:
                self.store_current_state()
            return True
        return False

    def _apply_magnetic_snap(self, x: int, y: int) -> tuple[int, int]:
        """Encaixa o widget suavemente nas bordas/cantos da tela onde ele está."""
        if not self.snap_to_edges:
            return x, y

        center = QPoint(x + self.curr_w // 2, y + self.curr_h // 2)
        target_screen = None
        for screen in QGuiApplication.screens():
            if screen.geometry().contains(center):
                target_screen = screen
                break
        if target_screen is None:
            target_screen = QGuiApplication.primaryScreen()
        if target_screen is None:
            return x, y

        geo = target_screen.availableGeometry()
        left_edge = geo.x() + SNAP_MARGIN
        right_edge = geo.x() + geo.width() - self.curr_w - SNAP_MARGIN
        top_edge = geo.y() + SNAP_MARGIN
        bottom_edge = geo.y() + geo.height() - self.curr_h - SNAP_MARGIN

        if abs(x - left_edge) <= SNAP_THRESHOLD or abs(x - geo.x()) <= SNAP_THRESHOLD:
            x = left_edge
        elif (
            abs(x - right_edge) <= SNAP_THRESHOLD
            or abs((x + self.curr_w) - (geo.x() + geo.width())) <= SNAP_THRESHOLD
        ):
            x = right_edge

        if abs(y - top_edge) <= SNAP_THRESHOLD or abs(y - geo.y()) <= SNAP_THRESHOLD:
            y = top_edge
        elif (
            abs(y - bottom_edge) <= SNAP_THRESHOLD
            or abs((y + self.curr_h) - (geo.y() + geo.height())) <= SNAP_THRESHOLD
        ):
            y = bottom_edge

        return x, y

    def store_current_state(self):
        """
        Persiste no ConfigManager o estado atual do widget em lote (1 debounce).
        Suporta coordenadas negativas em monitores secundários (esquerda/acima).
        """
        if self._initializing:
            return
        save_pos = self.target_pos if self._is_pos_animating() else self.pos()
        self.target_pos = save_pos
        global_updates = {
            "use_avatar": self.use_avatar,
            "avatar_zoom": self.avatar_zoom,
            "avatar_pan_x": self.avatar_pan_x,
            "avatar_pan_y": self.avatar_pan_y,
            "avatar_mirror": self.avatar_mirror,
            "avatar_mode": self.avatar_mode,
            "avatar_border_mode": self.avatar_border_mode,
            "avatar_border_color": self.avatar_border_color,
            "show_border": self.show_border,
            "border_width": int(self.border_width),
            "mirror_video": self.mirror_video,
            "camera_rotation": self.camera_rotation,
            "auto_framing": self.auto_framing,
            "exclude_from_capture": self.exclude_from_capture,
            "starts_muted": self.is_mic_muted,
        }
        if self.avatar_size is not None:
            global_updates["avatar_size"] = self.avatar_size
        if not self._using_avatar_custom_border:
            global_updates["border_mode"] = self.border_mode
            global_updates["border_color"] = self.border_color
        if not self._using_avatar_custom_mode:
            global_updates["last_mode"] = self.mode
        sel_id = self.avatar_id or self.config_manager.get("selected_avatar_id", "")
        if sel_id:
            av_updates = {
                "zoom": self.avatar_zoom,
                "pan_x": self.avatar_pan_x,
                "pan_y": self.avatar_pan_y,
                "mirror": self.avatar_mirror,
                "mode": self.avatar_mode,
                "border_mode": self.avatar_border_mode,
                "border_color": self.avatar_border_color,
            }
            if self.avatar_size is not None:
                av_updates["size"] = self.avatar_size
            AvatarManager.update_avatar(
                self.config_manager.configs,
                sel_id,
                **av_updates,
            )
        if self.cam_name:
            global_updates["last_camera_name"] = self.cam_name

        mode_updates = {
            "zoom": self.zoom,
            "pan_x": self.pan_x,
            "pan_y": self.pan_y,
            "x": save_pos.x(),
            "y": save_pos.y(),
            "mirror": self.mirror_video,
        }
        if not self._using_avatar_custom_size:
            mode_updates["size"] = self.base_width

        self.config_manager.update_many(
            global_updates=global_updates,
            mode_key=self.mode_key,
            mode_updates=mode_updates,
        )

    # ==========================================
    # Sessão de Controles de Mouse / Teclado / Menu
    # ==========================================

    def enterEvent(self, event):
        if not self.hide_toolbar_flag and not self.click_through:
            self.controls_container.fade_in()

    def leaveEvent(self, event):
        if not self.hide_toolbar_flag:
            self.controls_container.fade_out()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._cancel_pos_animation()
            self.old_pos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        """Arraste fluido sem congelar o vídeo (captura roda em thread separada)."""
        if self.old_pos is not None:
            delta = event.globalPosition().toPoint() - self.old_pos
            if delta.x() != 0 or delta.y() != 0:
                self._pinned_corner = None
            self.move(self.x() + delta.x(), self.y() + delta.y())
            self.old_pos = event.globalPosition().toPoint()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.old_pos is not None:
            self.old_pos = None
            x, y = self.x(), self.y()
            if self.keep_within_screen:
                x, y = self._clamp_to_screen(x, y)
            x, y = self._apply_magnetic_snap(x, y)
            if self.keep_within_screen:
                x, y = self._clamp_to_screen(x, y)
            if x != self.x() or y != self.y():
                self._move_to(x, y, animate=True)
            self.store_current_state()

    def mouseDoubleClickEvent(self, event):
        """Duplo clique restaura/foca a janela de configuração (Launcher)."""
        if event.button() == Qt.MouseButton.LeftButton and self.launcher is not None:
            if hasattr(self.launcher, "restore_from_tray"):
                self.launcher.restore_from_tray()
            else:
                self.launcher.show()

    def wheelEvent(self, event):
        """
        Scroll direto no widget:
        - Scroll normal: redimensiona (±20px)
        - Ctrl + Scroll: ajusta zoom (±10%)
        """
        delta_y = event.angleDelta().y()
        if delta_y == 0:
            return
        step = 1 if delta_y > 0 else -1
        mods = event.modifiers()

        if mods & Qt.KeyboardModifier.ControlModifier:
            if self.use_avatar:
                self.avatar_zoom = max(100, min(500, self.avatar_zoom + step * 10))
            else:
                self.zoom = max(100, min(500, self.zoom + step * 10))
                self._push_worker_params()
            self._refresh_display()
            self.store_current_state()
        else:
            self.resize_widget(step * 20)

    def contextMenuEvent(self, event):
        """Menu de contexto com clique direito, fade-in suave e ícones SVG."""
        menu = SmoothMenu(self)

        act_cam = menu.addAction(
            get_icon("video", COLORS["text_primary"], 15), "Trocar Câmera"
        )
        act_cam.triggered.connect(self.toggle_camera)

        format_menu = menu.addMenu(
            get_icon("frame", COLORS["text_primary"], 15), "Formato"
        )
        eff_mode = self._effective_mode()
        for fmt in SUPPORTED_MODES:
            act = QAction(fmt, format_menu)
            act.setCheckable(True)
            act.setChecked(fmt == eff_mode)
            act.triggered.connect(lambda _checked=False, m=fmt: self.set_format(m))
            format_menu.addAction(act)

        act_avatar = menu.addAction(
            get_icon("user", COLORS["text_primary"], 15), "Modo Avatar"
        )
        act_avatar.setCheckable(True)
        act_avatar.setChecked(self.use_avatar)
        act_avatar.setEnabled(bool(self.avatar_pixmap))
        act_avatar.triggered.connect(self.toggle_avatar)

        mirror_label = (
            "Espelhar Avatar" if (self.use_avatar and self.avatar_pixmap) else "Espelhar Vídeo"
        )
        act_mirror = menu.addAction(
            get_icon("flip", COLORS["text_primary"], 15), mirror_label
        )
        act_mirror.setCheckable(True)
        act_mirror.setChecked(
            self.avatar_mirror
            if (self.use_avatar and self.avatar_pixmap)
            else self.mirror_video
        )
        act_mirror.triggered.connect(self.toggle_mirror)

        rot_menu = menu.addMenu(
            get_icon("rotate-cw", COLORS["text_primary"], 15), "Rotação da Câmera"
        )
        for deg in SUPPORTED_ROTATIONS:
            act_r = QAction(f"{deg}°", rot_menu)
            act_r.setCheckable(True)
            act_r.setChecked(self.camera_rotation == deg)
            act_r.triggered.connect(
                lambda _checked=False, d=deg: self.set_camera_rotation(d)
            )
            rot_menu.addAction(act_r)

        act_af = menu.addAction(
            get_icon("user", COLORS["text_primary"], 15), "Auto-enquadramento (Rosto)"
        )
        act_af.setCheckable(True)
        act_af.setChecked(self.auto_framing)
        act_af.triggered.connect(self.toggle_auto_framing)

        act_freeze = menu.addAction(
            get_icon("pause", COLORS["text_primary"], 15),
            "Volto Já (BRB)" if self.freeze_brb_mode else "Congelar Câmera",
        )
        act_freeze.setCheckable(True)
        act_freeze.setChecked(self.is_frozen)
        act_freeze.setEnabled(not self.use_avatar)
        act_freeze.triggered.connect(self.toggle_freeze)

        corner_menu = menu.addMenu(
            get_icon("compass", COLORS["text_primary"], 15), "Mover para Canto"
        )
        for corner_key, corner_label in (
            ("top_left", "Superior Esquerdo"),
            ("top_right", "Superior Direito"),
            ("bottom_right", "Inferior Direito"),
            ("bottom_left", "Inferior Esquerdo"),
        ):
            act_c = QAction(corner_label, corner_menu)
            act_c.triggered.connect(
                lambda _checked=False, c=corner_key: self.move_to_corner(c)
            )
            corner_menu.addAction(act_c)

        saved_widgets = WidgetManager.get_widgets(self.config_manager.configs)
        if saved_widgets and self.launcher is not None and hasattr(
            self.launcher, "apply_widget_preset"
        ):
            widgets_menu = menu.addMenu(
                get_icon("layers", COLORS["text_primary"], 15), "Widgets Salvos"
            )
            sel_wid = self.config_manager.get("selected_widget_id", "")
            for w_entry in saved_widgets:
                wid = str(w_entry.get("id", "") or "")
                wname = str(w_entry.get("name", "Widget") or "Widget")
                act_w = QAction(wname, widgets_menu)
                act_w.setCheckable(True)
                act_w.setChecked(bool(sel_wid and wid == sel_wid))
                act_w.triggered.connect(
                    lambda _checked=False, target_id=wid: (
                        self.launcher.apply_widget_preset(target_id)
                    )
                )
                widgets_menu.addAction(act_w)

        menu.addSeparator()

        act_border_mode = menu.addAction(
            get_icon("headphones", COLORS["text_primary"], 15), "Modo Reativo ao Áudio"
        )
        act_border_mode.setCheckable(True)
        act_border_mode.setChecked(
            self._effective_border_mode() == AVATAR_BORDER_MODE_AUDIO
        )
        act_border_mode.triggered.connect(self.toggle_border_mode)

        act_mic = menu.addAction(
            get_icon(
                "mic-off" if self.is_mic_muted else "mic", COLORS["text_primary"], 15
            ),
            "Mutar Microfone",
        )
        act_mic.setCheckable(True)
        act_mic.setChecked(self.is_mic_muted)
        act_mic.triggered.connect(self.toggle_mic)

        act_border_vis = menu.addAction(
            get_icon("square", COLORS["text_primary"], 15), "Exibir Borda"
        )
        act_border_vis.setCheckable(True)
        act_border_vis.setChecked(self.show_border)
        act_border_vis.triggered.connect(self.toggle_border_visibility)

        hotkeys = self.config_manager.get("hotkeys", {})
        lock_hk = hotkeys.get("toggle_click_through", "alt+l") if isinstance(hotkeys, dict) else "alt+l"
        lock_hk_disp = format_hotkey_display(lock_hk) if lock_hk else ""
        lock_suffix = f" ({lock_hk_disp})" if lock_hk_disp else " (via Bandeja/Setup)"
        act_lock = menu.addAction(
            get_icon("lock", COLORS["text_primary"], 15),
            f"Travar Posição · Click-Through{lock_suffix}",
        )
        act_lock.setCheckable(True)
        act_lock.setChecked(self.click_through)
        act_lock.triggered.connect(self.toggle_click_through)

        if IS_WINDOWS:
            act_excl = menu.addAction(
                get_icon("eye-off", COLORS["text_primary"], 15),
                "Ocultar da Captura de Tela",
            )
            act_excl.setCheckable(True)
            act_excl.setChecked(self.exclude_from_capture)
            act_excl.triggered.connect(self.toggle_exclude_from_capture)

        menu.addSeparator()

        act_setup = menu.addAction(
            get_icon("settings", COLORS["text_primary"], 15), "Abrir Setup"
        )
        act_setup.triggered.connect(
            lambda: (
                self.launcher.restore_from_tray()
                if hasattr(self.launcher, "restore_from_tray")
                else self.launcher.show()
            )
        )

        act_close = menu.addAction(get_icon("x", COLORS["danger"], 15), "Fechar Widget")
        act_close.triggered.connect(self.close_and_return)

        menu.exec(event.globalPos())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close_and_return()

    # ==========================================
    # Sessão de Encerramento Seguro
    # ==========================================

    def _cleanup_resources(self):
        """Limpeza idempotente garantida tanto em closeEvent quanto em close_and_return."""
        if self._cleaned_up:
            return
        self._cleaned_up = True

        self._disconnect_shortcuts()
        self._disconnect_screen_signals()
        self._grad_timer.stop()
        self._stop_avatar_movies()
        if self._bounce_anim is not None:
            self._bounce_anim.stop()
            self._bounce_anim = None
        self._cancel_crossfade()
        if self._fade_anim is not None:
            self._fade_anim.stop()
        self.store_current_state()
        self._cancel_pos_animation()
        self.config_manager.save_now()
        self._detach_audio()
        if hasattr(self, "camera_worker") and self.camera_worker is not None:
            self.camera_worker.stop()

    def closeEvent(self, event):
        """Garante liberação de câmera, áudio e sinais em qualquer forma de fechamento."""
        self._cleanup_resources()
        super().closeEvent(event)

    def close_and_return(self):
        """Inicia fade-out suave (150ms) ao fechar e, em paralelo, já inicia a liberação da câmera."""
        if self._closing_with_fade:
            return
        self._closing_with_fade = True
        self._returning_to_launcher = True
        self.controls_container.hide()
        if hasattr(self, "camera_worker") and self.camera_worker is not None:
            self.camera_worker.request_stop()

        if self.isVisible() and self.windowOpacity() > 0.05:
            self._start_fade(
                self.windowOpacity(),
                0.0,
                150,
                QEasingCurve.Type.InCubic,
                on_finished=self._finalize_close_and_return,
            )
        else:
            self._finalize_close_and_return()

    def _finalize_close_and_return(self):
        """Executa a limpeza final de recursos, fecha o widget e restaura o Launcher."""
        try:
            self._cleanup_resources()
            self.close()
            if (
                not self.config_manager.get("multi_cam_mode", False)
                and self.launcher is not None
            ):
                self.launcher.refresh_launcher_ui(rescan_devices=False)
                if self.launcher.isVisible():
                    self.launcher.restart_preview()
                    self.launcher.activateWindow()
                elif hasattr(self.launcher, "restore_from_tray"):
                    self.launcher.restore_from_tray()
                else:
                    self.launcher.show()
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao fechar widget: %s", e)
            self.close()
