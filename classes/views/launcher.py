import os
import shutil

from PyQt6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QProcess,
    QPropertyAnimation,
    QSize,
    Qt,
    QTimer,
    QUrl,
    QVariantAnimation,
)
from PyQt6.QtGui import (
    QColor,
    QDesktopServices,
    QGuiApplication,
    QIcon,
    QImage,
    QIntValidator,
    QMovie,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

import utils.functions as uf
from classes.core.audio_analyzer import AudioAnalyzer, SharedAudioManager
from classes.core.avatar_manager import (
    AVATAR_BG_GLOBAL_UI_OPTIONS,
    AVATAR_BG_ITEM_UI_OPTIONS,
    AVATAR_BG_MODE_DEFAULT,
    AVATAR_BG_MODE_GRADIENT,
    AVATAR_BG_MODE_IMAGE,
    AVATAR_BG_MODE_SOLID,
    AVATAR_BG_MODE_TRANSPARENT,
    AVATAR_BORDER_MODE_AUDIO,
    AVATAR_BORDER_MODE_DEFAULT,
    AVATAR_BORDER_MODE_SOLID,
    AVATAR_BORDER_MODE_UI_OPTIONS,
    AVATAR_MODE_DEFAULT,
    AVATAR_MODE_UI_OPTIONS,
    AvatarManager,
    avatar_mode_to_ui_label,
    bg_mode_to_ui_label,
    border_mode_to_ui_label,
    ui_label_to_avatar_mode,
    ui_label_to_bg_mode,
    ui_label_to_border_mode,
)
from classes.core.background_processor import (
    VBG_ENGINE_AI,
    VBG_ENGINE_CHROMA,
    VBG_MODE_BLUR,
    VBG_MODE_GRADIENT,
    VBG_MODE_IMAGE,
    VBG_MODE_NONE,
    VBG_MODE_SOLID,
    VIRTUAL_BG_ENGINES,
    VIRTUAL_BG_MODES,
)
from classes.core.camera_worker import CameraWorker
from classes.core.config_manager import ConfigManager
from classes.core.device_manager import DeviceManager
from classes.core.hotkey_manager import HotkeyManager, format_hotkey_display
from classes.core.update_checker import UpdateCheckerWorker
from classes.core.video_processor import (
    APPEARANCE_PRESETS,
    BORDER_STYLE_GRADIENT,
    BORDER_STYLE_SOLID,
    BORDER_STYLES,
    SUPPORTED_MODES,
    SUPPORTED_ROTATIONS,
    VIDEO_FILTER_NATURAL,
    VIDEO_FILTERS,
    VideoProcessor,
    compute_dimensions,
    compute_preview_dimensions,
    min_base_size_for_mode,
    process_avatar,
)
from classes.core.widget_manager import (
    WidgetManager,
    normalize_widget_settings,
)
from classes.ui.avatar_widgets import AvatarGalleryWidget
from classes.ui.filter_dialogs import FilterDialog
from classes.ui.hotkey_dialog import HotkeyDialog
from classes.ui.icons import get_icon, get_svg_pixmap
from classes.ui.modern_widgets import (
    AnimatedStackedWidget,
    ColorSwatchBar,
    FadeEnabledGroup,
    HoverAnimatedButton,
    LivePreviewWidget,
    ModernComboBox,
    ModernMessageDialog,
    SettingsCard,
    SidebarNavButton,
    SliderValueBadge,
    SmoothScrollArea,
    SmoothSlider,
    SmoothVUMeter,
    ToggleSwitch,
)
from classes.ui.system_tray import SystemTrayIcon
from classes.ui.theme import (
    COLORS,
    apply_windows_dark_titlebar,
    force_windows_normal_state,
    get_app_stylesheet,
)
from classes.ui.widget_library_widgets import (
    WidgetGalleryWidget,
    WidgetNameDialog,
)
from classes.views.pip_widget import (
    MAX_WIDGET_SIZE,
    MIN_WIDGET_SIZE,
    PipCameraWidget,
)
from utils.functions import (
    APP_VERSION,
    AVATAR_DIR,
    BASE_DIR,
    DEFAULT_HOTKEYS,
    IS_WINDOWS,
    WIDGET_THUMB_DIR,
    block_signals,
    clamp_rect_to_screens,
    get_valid_window_pos,
    resource_path,
)
from utils.logger import get_logger, shutdown_logging

logger = get_logger("launcher")
_INITIAL_AVATAR_DIR = AVATAR_DIR
_INITIAL_WIDGET_THUMB_DIR = WIDGET_THUMB_DIR


class Launcher(QWidget):
    """
    Janela Principal de Configuração (Setup) com design moderno Studio Dark:
    - Sidebar lateral de navegação com ícones SVG
    - Cards elevados com ToggleSwitches animados, sliders com badges e swatches
    - Preview ao vivo assíncrono em palco lateral dedicado (CameraWorker + Avatar cacheado)
    """

    PREVIEW_BOX_W = 290
    PREVIEW_BOX_H = 240
    SIDEBAR_EXPANDED_W = 216
    SIDEBAR_COLLAPSED_W = 68

    PAGE_CAMERA = 0
    PAGE_AVATARS = 1
    PAGE_WIDGETS = 2
    PAGE_APPEARANCE = 3
    PAGE_AUDIO_SYSTEM = 4

    def __init__(self):
        super().__init__()
        self.setObjectName("LauncherWindow")
        self.setStyleSheet(get_app_stylesheet())

        # ==========================================
        # Configuração da Janela (Responsiva + Dark Titlebar)
        # ==========================================
        icon_asset = (
            "assets/pipcam_icon.ico" if IS_WINDOWS else "assets/pipcam_icon.png"
        )
        logo_path = resource_path(icon_asset)
        self.setWindowIcon(QIcon(logo_path))
        self.setWindowTitle("PiP Cam")
        self.setMinimumSize(820, 520)
        self.resize(970, 590)

        # ==========================================
        # Estado e Gerenciadores
        # ==========================================
        self.config_manager = ConfigManager()
        self.all_configs = self.config_manager.configs
        self.active_pips: list[PipCameraWidget] = []

        self.preview_worker: CameraWorker | None = None
        self._last_preview_image: QImage | None = None

        self._selected_avatar_id: str = ""
        self._selected_widget_id: str = ""
        self._loaded_widget_ignore_keys: set[str] = set()
        self._widget_is_dirty: bool = False
        self._cached_avatar_path: str = ""
        self._cached_avatar_pixmap: QPixmap | None = None
        self._cached_avatar_movie: QMovie | None = None
        self._cached_avatar_render_key: tuple | None = None
        self._cached_avatar_rendered: QPixmap | None = None
        self._cached_bg_path: str = ""
        self._cached_bg_pixmap: QPixmap | None = None
        self._avatar_bg_image_path: str = ""
        self._avatar_item_bg_image_path: str = ""
        self._avatar_talking_path: str = ""
        self._virtual_bg_image_path: str = ""
        self._custom_mask_path: str = ""
        self._cached_mask_path: str = ""
        self._cached_mask_pixmap: QPixmap | None = None
        self._preview_grad_angle: float = 45.0
        self._preview_grad_timer = QTimer(self)
        self._preview_grad_timer.setInterval(33)
        self._preview_grad_timer.timeout.connect(self._on_preview_grad_tick)
        self._update_worker: UpdateCheckerWorker | None = None
        self._latest_release_url: str = ""

        self.mic_preview_analyzer: AudioAnalyzer | None = None
        self.mic_level_threshold: float = float(
            self.all_configs.get("audio_threshold", 0.01)
        )
        self._current_mic_level: float = 0.0
        self._last_circle_color: str = ""
        self._last_status_pill: tuple[str, str] | None = None
        self._framing_reset_anim: QVariantAnimation | None = None
        self._framing_reset_start: tuple[int, int, int] = (100, 50, 50)
        self._avatar_framing_reset_anim: QVariantAnimation | None = None
        self._avatar_framing_reset_start: tuple[int, int, int] = (100, 50, 50)

        # Estado de geometria normal da janela (nunca sobrescrito por estado maximizado/minimizado)
        self._normal_size = self.size()
        self._normal_pos = self.pos()
        self._was_maximized = False
        self._restoring_geometry = False
        self._is_resetting = False

        # Debounce para salvar posição/tamanho da janela ao mover ou redimensionar
        self._pos_save_timer = QTimer(self)
        self._pos_save_timer.setSingleShot(True)
        self._pos_save_timer.timeout.connect(self._save_launcher_position)

        # System Tray com ações rápidas
        self.tray_icon: SystemTrayIcon | None = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon = SystemTrayIcon(logo_path)
            self.tray_icon.restore_requested.connect(self.restore_from_tray)
            self.tray_icon.quit_requested.connect(self.quit_application)
            self.tray_icon.toggle_visibility_requested.connect(
                self._tray_toggle_visibility
            )
            self.tray_icon.toggle_avatar_requested.connect(self._tray_toggle_avatar)
            self.tray_icon.toggle_mic_requested.connect(self._tray_toggle_mic)
            self.tray_icon.toggle_click_through_requested.connect(
                self._tray_toggle_click_through
            )
            self.tray_icon.close_widgets_requested.connect(self.close_all_pips)
            self.tray_icon.widget_preset_requested.connect(
                self._tray_apply_widget_preset
            )

        # ==========================================
        # Layout Principal (TopDivider | Sidebar | Páginas + Preview)
        # ==========================================
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        top_divider = QFrame()
        top_divider.setObjectName("TopDivider")
        top_divider.setFixedHeight(1)
        outer_layout.addWidget(top_divider)

        root_layout = QHBoxLayout()
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        outer_layout.addLayout(root_layout, 1)

        root_layout.addWidget(self._build_sidebar())

        content_wrapper = QWidget()
        main_area_layout = QVBoxLayout(content_wrapper)
        main_area_layout.setContentsMargins(16, 16, 16, 16)
        main_area_layout.setSpacing(16)

        self._page_headers = [
            (
                "Câmera e Enquadramento",
                "Configure o dispositivo de vídeo, proporção e recorte da imagem.",
            ),
            (
                "Avatares",
                "Gerencie sua biblioteca de avatares e personalize cada foto individualmente.",
            ),
            (
                "Biblioteca de Widgets",
                "Salve configurações completas do preview e alterne entre seus widgets em um clique.",
            ),
            (
                "Aparência",
                "Personalize a borda padrão e o estilo visual do overlay.",
            ),
            (
                "Áudio e Sistema",
                "Calibre a detecção de voz e personalize o comportamento do aplicativo.",
            ),
        ]

        # Cabeçalho ocupando 100% da largura horizontal acima das colunas
        self._page_header_widget = QWidget()
        self._header_fade_anim: QPropertyAnimation | None = None
        header_layout = QVBoxLayout(self._page_header_widget)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(4)
        self.page_title_label = QLabel(self._page_headers[0][0])
        self.page_title_label.setObjectName("PageTitle")
        self.page_subtitle_label = QLabel(self._page_headers[0][1])
        self.page_subtitle_label.setObjectName("PageSubtitle")
        self.page_subtitle_label.setWordWrap(True)
        header_layout.addWidget(self.page_title_label)
        header_layout.addWidget(self.page_subtitle_label)
        main_area_layout.addWidget(self._page_header_widget)

        body_layout = QHBoxLayout()
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(16)

        self.pages = AnimatedStackedWidget()
        self.pages.addWidget(self._build_camera_page())
        self.pages.addWidget(self._build_avatars_page())
        self.pages.addWidget(self._build_widgets_page())
        self.pages.addWidget(self._build_appearance_page())
        self.pages.addWidget(self._build_audio_system_page())
        self.pages.currentChanged.connect(self._on_page_changed)

        body_layout.addWidget(self.pages, 6)
        body_layout.addWidget(self._build_preview_stage(), 4)
        main_area_layout.addLayout(body_layout, 1)
        root_layout.addWidget(content_wrapper, 1)

        # ==========================================
        # Conexões, Carga Inicial e Atalhos
        # ==========================================
        self.cam_combo.currentIndexChanged.connect(self._on_camera_changed)

        self.refresh_launcher_ui()
        self.init_global_hotkeys()

        # Restaura tamanho salvo da janela (evitando tamanho maximizado residual quando não maximizada)
        saved_maximized = bool(self.all_configs.get("launcher_maximized", False))
        saved_w = self.all_configs.get("launcher_w")
        saved_h = self.all_configs.get("launcher_h")
        if isinstance(saved_w, int) and isinstance(saved_h, int):
            primary = QGuiApplication.primaryScreen()
            avail = primary.availableGeometry() if primary is not None else None
            is_stale_fullscreen = (
                not saved_maximized
                and avail is not None
                and saved_w >= avail.width() - 8
                and saved_h >= avail.height() - 8
            )
            if not is_stale_fullscreen:
                target_w = max(self.minimumWidth(), saved_w)
                target_h = max(self.minimumHeight(), saved_h)
                if avail is not None:
                    target_w = min(target_w, avail.width())
                    target_h = min(target_h, avail.height())
                self.resize(target_w, target_h)

        # Restaura última página ativa da sidebar
        saved_page = self.all_configs.get("launcher_page", 0)
        if isinstance(saved_page, int) and 0 <= saved_page < self.pages.count():
            nav_btn = self.nav_group.button(saved_page)
            if nav_btn is not None:
                nav_btn.setChecked(True)
            self.pages.setCurrentIndex(saved_page)
            self._on_page_changed(saved_page)

        saved_x = self.all_configs.get("launcher_x")
        saved_y = self.all_configs.get("launcher_y")
        if saved_x is not None and saved_y is not None:
            vx, vy = get_valid_window_pos(
                saved_x, saved_y, self.width(), self.height()
            )
            self.move(vx, vy)

        self._normal_size = self.size()
        self._normal_pos = self.pos()
        self._was_maximized = saved_maximized
        if saved_maximized:
            self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

        # Aplica atributos DWM (barra escura + cor da caption) ANTES do primeiro show()
        # para que o Windows 10/11 componha as bordas nativas corretamente já no 1º frame
        apply_windows_dark_titlebar(self)

    # ==========================================
    # Helpers de Construção de UI
    # ==========================================

    def _make_icon_btn(
        self, icon_name: str, tooltip: str, size: int = 34, icon_size: int = 16
    ) -> QPushButton:
        btn = HoverAnimatedButton(
            "",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            radius=8,
        )
        btn.setFixedSize(size, size)
        btn.setIcon(get_icon(icon_name, color=COLORS["text_primary"], size=icon_size))
        btn.setIconSize(QSize(icon_size, icon_size))
        btn.setToolTip(tooltip)
        return btn

    def _make_slider_control(
        self,
        slider: QSlider,
        badge: QLabel | SliderValueBadge,
        *,
        scale: float = 1.0,
        allow_float: bool = False,
        formatter=None,
    ) -> QWidget:
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        badge.setObjectName("ValueBadge")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedWidth(56)
        if isinstance(badge, SliderValueBadge):
            badge.bind_slider(
                slider,
                scale=scale,
                allow_float=allow_float,
                formatter=formatter,
            )
        layout.addWidget(slider, 1)
        layout.addWidget(badge)
        return container

    def _make_compact_color_control(
        self,
        placeholder: str,
        dialog_title: str,
        on_change,
    ) -> tuple[QWidget, QLineEdit, QPushButton]:
        container = QWidget()
        row = QHBoxLayout(container)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        swatch = QLabel()
        swatch.setFixedSize(22, 22)

        line_edit = QLineEdit()
        line_edit.setFixedHeight(34)
        line_edit.setPlaceholderText(placeholder)

        def _update_swatch(hex_str: str):
            col = QColor(hex_str.strip())
            fill = col.name() if col.isValid() else placeholder
            swatch.setStyleSheet(
                f"background-color: {fill}; border: 1px solid rgba(255,255,255,0.22); "
                "border-radius: 6px;"
            )

        _update_swatch(placeholder)

        def _on_text(text: str):
            stripped = text.strip()
            if (
                len(stripped) in (4, 7)
                and stripped.startswith("#")
                and QColor(stripped).isValid()
            ):
                _update_swatch(stripped)
                on_change()

        def _on_edit_done():
            _update_swatch(line_edit.text())
            on_change()

        def _pick():
            cur = QColor(line_edit.text().strip() or placeholder)
            if not cur.isValid():
                cur = QColor(placeholder)
            picked = QColorDialog.getColor(cur, self, dialog_title)
            if picked.isValid():
                line_edit.setText(picked.name())
                _update_swatch(picked.name())
                on_change()

        line_edit.textChanged.connect(_on_text)
        line_edit.editingFinished.connect(_on_edit_done)
        line_edit._sync_swatch = _update_swatch  # type: ignore[attr-defined]

        btn = HoverAnimatedButton(
            "Seletor",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            radius=8,
        )
        btn.setFixedHeight(34)
        btn.setFixedWidth(74)
        btn.clicked.connect(_pick)

        row.addWidget(swatch)
        row.addWidget(line_edit, 1)
        row.addWidget(btn)
        return container, line_edit, btn

    def _make_bg_image_control(
        self, on_choose, on_clear
    ) -> tuple[QWidget, QLineEdit, QPushButton, QPushButton]:
        container = QWidget()
        row = QHBoxLayout(container)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        path_edit = QLineEdit()
        path_edit.setFixedHeight(34)
        path_edit.setReadOnly(True)
        path_edit.setPlaceholderText("Nenhuma imagem selecionada")

        btn_choose = HoverAnimatedButton(
            "Escolher",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            radius=8,
        )
        btn_choose.setFixedHeight(34)
        btn_choose.setFixedWidth(78)
        btn_choose.clicked.connect(on_choose)

        btn_clear = self._make_icon_btn("x", "Remover imagem de fundo", size=34, icon_size=14)
        btn_clear.clicked.connect(on_clear)

        row.addWidget(path_edit, 1)
        row.addWidget(btn_choose)
        row.addWidget(btn_clear)
        return container, path_edit, btn_choose, btn_clear

    def _wrap_page(self, cards: list[QWidget]) -> QScrollArea:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        for card in cards:
            layout.addWidget(card)
        layout.addStretch(1)

        scroll = SmoothScrollArea()
        scroll.setWidget(page)
        return scroll

    # ==========================================
    # Sidebar Lateral de Navegação
    # ==========================================

    def _build_sidebar(self) -> QFrame:
        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(self.SIDEBAR_EXPANDED_W)
        self._sidebar_collapsed = False
        self._sidebar_anim: QParallelAnimationGroup | None = None

        # Margens constantes (12px) nos dois estados -> largura do botão recolhido = 44px,
        # centro do ícone sempre fixo em x = 12 + 22 = 34px (0px de deslocamento!)
        self._sidebar_layout = QVBoxLayout(self.sidebar)
        self._sidebar_layout.setContentsMargins(12, 16, 12, 16)
        self._sidebar_layout.setSpacing(6)

        # Marca / Cabeçalho com altura fixa (evita que os ícones subam ao ocultar o texto)
        brand_container = QWidget()
        brand_container.setFixedHeight(46)
        brand_row = QHBoxLayout(brand_container)
        brand_row.setSpacing(10)
        brand_row.setContentsMargins(8, 0, 0, 10)

        logo_lbl = QLabel()
        logo_pix = QPixmap(resource_path("assets/pipcam_icon.png"))
        if not logo_pix.isNull():
            logo_lbl.setPixmap(
                logo_pix.scaled(
                    28,
                    28,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        else:
            logo_lbl.setPixmap(
                get_svg_pixmap("camera", color=COLORS["accent"], size=24)
            )
        logo_lbl.setFixedSize(28, 28)

        self._brand_text_widget = QWidget()
        self._brand_text_widget.setMinimumWidth(0)
        self._brand_text_widget.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self._brand_text_opacity = QGraphicsOpacityEffect(self._brand_text_widget)
        self._brand_text_opacity.setOpacity(1.0)
        self._brand_text_widget.setGraphicsEffect(self._brand_text_opacity)
        brand_text = QVBoxLayout(self._brand_text_widget)
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(0)
        name_lbl = QLabel("PiP Cam")
        name_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #F1F5F9;")
        sub_lbl = QLabel("STUDIO OVERLAY")
        sub_lbl.setStyleSheet(
            "font-size: 9px; font-weight: 700; color: #5B7CFA; letter-spacing: 1.1px;"
        )
        brand_text.addWidget(name_lbl)
        brand_text.addWidget(sub_lbl)

        self._brand_row = brand_row
        brand_row.addWidget(
            logo_lbl,
            alignment=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        )
        brand_row.addWidget(
            self._brand_text_widget, 1, alignment=Qt.AlignmentFlag.AlignVCenter
        )
        self._sidebar_layout.addWidget(brand_container)

        # Botões de navegação (ícone ancorado em center_x = 22px)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        self.nav_camera = SidebarNavButton("Câmera", "camera", fixed_icon_center_x=22)
        self.nav_avatars = SidebarNavButton("Avatares", "user", fixed_icon_center_x=22)
        self.nav_widgets = SidebarNavButton("Widgets", "layers", fixed_icon_center_x=22)
        self.nav_appearance = SidebarNavButton(
            "Aparência", "palette", fixed_icon_center_x=22
        )
        self.nav_audio_system = SidebarNavButton(
            "Áudio e Sistema", "sliders", fixed_icon_center_x=22
        )

        for idx, btn in enumerate(
            (
                self.nav_camera,
                self.nav_avatars,
                self.nav_widgets,
                self.nav_appearance,
                self.nav_audio_system,
            )
        ):
            self.nav_group.addButton(btn, idx)
            self._sidebar_layout.addWidget(btn)

        self.nav_camera.setChecked(True)
        self.nav_group.idClicked.connect(self._switch_page)

        self._sidebar_layout.addStretch(1)

        # Botão de Atalhos fixo no rodapé da sidebar (mesma âncora X = 22px)
        self.btn_hotkeys = HoverAnimatedButton(
            "Atalhos Globais",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            text_color=COLORS["text_secondary"],
            hover_text_color=COLORS["text_primary"],
            radius=9,
            align_left=True,
            fixed_icon_center_x=22,
        )
        self.btn_hotkeys.setIcon(
            get_icon("keyboard", color=COLORS["text_secondary"], size=16)
        )
        self.btn_hotkeys.setIconSize(QSize(16, 16))
        self.btn_hotkeys.setFixedHeight(36)
        self.btn_hotkeys.clicked.connect(self.open_hotkey_dialog)
        self._sidebar_layout.addWidget(self.btn_hotkeys)

        # Botão para recolher/expandir a sidebar (mesma âncora X = 22px)
        self.btn_toggle_sidebar = HoverAnimatedButton(
            "Recolher",
            bg="#0013161F",
            hover_bg="#1E2333",
            pressed_bg="#191D2B",
            border="#00000000",
            hover_border="#283047",
            text_color=COLORS["text_secondary"],
            hover_text_color=COLORS["text_primary"],
            radius=9,
            align_left=True,
            fixed_icon_center_x=22,
        )
        self.btn_toggle_sidebar.setIcon(
            get_icon("panel-left-close", color=COLORS["text_secondary"], size=16)
        )
        self.btn_toggle_sidebar.setIconSize(QSize(16, 16))
        self.btn_toggle_sidebar.setFixedHeight(36)
        self.btn_toggle_sidebar.clicked.connect(self.toggle_sidebar)
        self._sidebar_layout.addWidget(self.btn_toggle_sidebar)

        return self.sidebar

    def toggle_sidebar(self):
        """Alterna a sidebar entre expandida (216px) e recolhida apenas ícones (68px)."""
        self.set_sidebar_collapsed(not self._sidebar_collapsed, animate=True)
        self.config_manager.set_global("sidebar_collapsed", self._sidebar_collapsed)

    def set_sidebar_collapsed(self, collapsed: bool, animate: bool = True):
        """Aplica o estado recolhido/expandido mantendo todos os ícones 100% fixos em X."""
        collapsed = bool(collapsed)
        self._sidebar_collapsed = collapsed

        target_w = self.SIDEBAR_COLLAPSED_W if collapsed else self.SIDEBAR_EXPANDED_W
        do_anim = animate and self.isVisible()

        for btn in (
            self.nav_camera,
            self.nav_avatars,
            self.nav_widgets,
            self.nav_appearance,
            self.nav_audio_system,
        ):
            btn.set_collapsed(collapsed, animate=do_anim)

        self.btn_hotkeys.set_collapsed(
            collapsed,
            tooltip="Atalhos Globais" if collapsed else "",
            animate=do_anim,
        )
        self.btn_toggle_sidebar.set_collapsed(
            collapsed,
            tooltip="Expandir barra lateral" if collapsed else "Recolher barra lateral",
            animate=do_anim,
        )
        self.btn_toggle_sidebar.setIcon(
            get_icon(
                "panel-left-open" if collapsed else "panel-left-close",
                color=COLORS["text_secondary"],
                size=16,
            )
        )

        if self._sidebar_anim is not None:
            self._sidebar_anim.stop()

        if not do_anim:
            self._brand_text_opacity.setOpacity(0.0 if collapsed else 1.0)
            self._brand_text_widget.setVisible(not collapsed)
            self.sidebar.setMinimumWidth(target_w)
            self.sidebar.setMaximumWidth(target_w)
            return

        if not collapsed:
            self._brand_text_widget.setVisible(True)

        current_w = self.sidebar.width()
        group = QParallelAnimationGroup(self)
        for prop in (b"minimumWidth", b"maximumWidth"):
            anim = QPropertyAnimation(self.sidebar, prop, group)
            anim.setDuration(230)
            anim.setStartValue(current_w)
            anim.setEndValue(target_w)
            anim.setEasingCurve(QEasingCurve.Type.OutQuart)
            group.addAnimation(anim)

        brand_anim = QPropertyAnimation(self._brand_text_opacity, b"opacity", group)
        brand_anim.setDuration(120 if collapsed else 190)
        brand_anim.setStartValue(self._brand_text_opacity.opacity())
        brand_anim.setEndValue(0.0 if collapsed else 1.0)
        brand_anim.setEasingCurve(QEasingCurve.Type.OutQuart)
        group.addAnimation(brand_anim)

        if collapsed:
            group.finished.connect(lambda: self._brand_text_widget.setVisible(False))

        self._sidebar_anim = group
        group.start()

    def _switch_page(self, index: int):
        self.pages.setCurrentIndexAnimated(index)

    # ==========================================
    # Página 1: Câmera e Enquadramento
    # ==========================================

    def _build_camera_page(self) -> QScrollArea:
        # Card 1: Dispositivo e Formato
        card_dev = SettingsCard("Dispositivo e Formato", "video")

        cam_row = QWidget()
        cam_layout = QHBoxLayout(cam_row)
        cam_layout.setContentsMargins(0, 0, 0, 0)
        cam_layout.setSpacing(6)
        self.cam_combo = ModernComboBox()
        self.cam_combo.setFixedHeight(34)
        self.btn_refresh_cams = self._make_icon_btn(
            "refresh", "Atualizar lista de câmeras conectadas"
        )
        self.btn_refresh_cams.clicked.connect(self.refresh_devices)
        self.btn_filter = self._make_icon_btn("filter", "Filtrar câmeras (Ignorar)")
        self.btn_filter.clicked.connect(self.open_camera_filters)
        cam_layout.addWidget(self.cam_combo, 1)
        cam_layout.addWidget(self.btn_refresh_cams)
        cam_layout.addWidget(self.btn_filter)
        card_dev.add_widget_row("Câmera", cam_row)

        self.mode_combo = ModernComboBox()
        self.mode_combo.setFixedHeight(34)
        self.mode_combo.addItems(SUPPORTED_MODES)
        self.mode_combo.currentTextChanged.connect(self._on_mode_changed)
        self.mode_combo.textActivated.connect(self._on_mode_activated)
        card_dev.add_widget_row("Formato", self.mode_combo)

        self.size_input = QLineEdit()
        self.size_input.setFixedHeight(34)
        self.size_input.setValidator(QIntValidator(MIN_WIDGET_SIZE, MAX_WIDGET_SIZE, self))
        self.size_input.setPlaceholderText("300")
        self.size_input.textChanged.connect(self._on_size_text_changed)
        self.size_input.editingFinished.connect(self._on_size_editing_finished)
        self._row_size = card_dev.add_widget_row(
            "Tamanho Base",
            self.size_input,
            hint=f"Entre {MIN_WIDGET_SIZE} e {MAX_WIDGET_SIZE} px",
        )

        self.check_mirror = ToggleSwitch()
        self.check_mirror.setChecked(True)
        self.check_mirror.stateChanged.connect(self._on_setting_changed)
        card_dev.add_toggle_row(
            "Espelhar vídeo",
            self.check_mirror,
            "Inverte horizontalmente o feed da webcam",
        )

        self.check_use_avatar = ToggleSwitch()
        self.check_use_avatar.setChecked(False)
        self.check_use_avatar.toggled.connect(self._on_use_avatar_switch_toggled)
        self._row_use_avatar = card_dev.add_toggle_row(
            "Modo Avatar",
            self.check_use_avatar,
            "Usa o avatar selecionado no lugar da webcam (Alt+A)",
        )

        # Card 2: Zoom e Pan
        card_crop = SettingsCard("Enquadramento", "sliders")

        self.zoom_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(100, 500)
        self.zoom_slider.setSingleStep(10)
        self.zoom_slider.setValue(100)
        self.zoom_label = SliderValueBadge("1.0x")
        self.zoom_slider.valueChanged.connect(self.update_zoom_label)
        self.zoom_slider.valueChanged.connect(self._on_setting_changed)
        self.zoom_slider.sliderPressed.connect(self._cancel_framing_reset_anim)
        card_crop.add_widget_row(
            "Zoom / Corte",
            self._make_slider_control(
                self.zoom_slider,
                self.zoom_label,
                scale=100.0,
                allow_float=True,
                formatter=lambda v: f"{v / 100:.1f}x",
            ),
        )

        self.pan_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.pan_slider.setRange(0, 100)
        self.pan_slider.setValue(50)
        self.pan_slider.setSingleStep(5)
        self.pan_label = SliderValueBadge("Centro")
        self.pan_slider.valueChanged.connect(self.update_pan_label)
        self.pan_slider.valueChanged.connect(self._on_setting_changed)
        self.pan_slider.sliderPressed.connect(self._cancel_framing_reset_anim)
        card_crop.add_widget_row(
            "Alinhamento Y",
            self._make_slider_control(
                self.pan_slider,
                self.pan_label,
                formatter=lambda v: "Cima"
                if v < 45
                else ("Baixo" if v > 55 else "Centro"),
            ),
        )

        self.pan_x_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.pan_x_slider.setRange(0, 100)
        self.pan_x_slider.setValue(50)
        self.pan_x_slider.setSingleStep(5)
        self.pan_x_label = SliderValueBadge("Centro")
        self.pan_x_slider.valueChanged.connect(self.update_pan_x_label)
        self.pan_x_slider.valueChanged.connect(self._on_setting_changed)
        self.pan_x_slider.sliderPressed.connect(self._cancel_framing_reset_anim)
        card_crop.add_widget_row(
            "Alinhamento X",
            self._make_slider_control(
                self.pan_x_slider,
                self.pan_x_label,
                formatter=lambda v: "Esq."
                if v < 45
                else ("Dir." if v > 55 else "Centro"),
            ),
        )

        self.rotation_combo = ModernComboBox()
        self.rotation_combo.setFixedHeight(34)
        for deg in SUPPORTED_ROTATIONS:
            self.rotation_combo.addItem(f"{deg}°", deg)
        self.rotation_combo.currentIndexChanged.connect(self._on_setting_changed)
        card_crop.add_widget_row(
            "Rotação da Câmera",
            self.rotation_combo,
            hint="Útil para câmeras verticais ou celular como webcam",
        )

        self.check_auto_framing = ToggleSwitch()
        self.check_auto_framing.stateChanged.connect(self._on_setting_changed)
        card_crop.add_toggle_row(
            "Auto-enquadramento (Rosto)",
            self.check_auto_framing,
            "Mantém seu rosto centralizado automaticamente com zoom suave",
        )

        self.btn_reset_framing = HoverAnimatedButton(
            "Redefinir Enquadramento",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            text_color=COLORS["text_secondary"],
            hover_text_color=COLORS["text_primary"],
            radius=8,
        )
        self.btn_reset_framing.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.btn_reset_framing.setIcon(
            get_icon("rotate-ccw", color=COLORS["text_secondary"], size=14)
        )
        self.btn_reset_framing.setIconSize(QSize(14, 14))
        self.btn_reset_framing.setFixedHeight(34)
        self.btn_reset_framing.setToolTip(
            "Redefinir Zoom, Alinhamento Y e Alinhamento X para o padrão"
        )
        self.btn_reset_framing.clicked.connect(self._reset_framing)
        card_crop.add_custom_widget(self.btn_reset_framing)

        return self._wrap_page([card_dev, card_crop])

    # ==========================================
    # Página 2: Avatares
    # ==========================================

    def _build_avatars_page(self) -> QScrollArea:
        # Card 1: Biblioteca de Avatares
        self.card_avatar_library = SettingsCard("Biblioteca de Avatares", "image")

        self.btn_preview_avatar = HoverAnimatedButton(
            "Usar Avatar",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            checked_bg="#26376B",
            border="#2A3042",
            hover_border="#424D6B",
            checked_border=COLORS["accent"],
            radius=8,
        )
        self.btn_preview_avatar.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.btn_preview_avatar.setFixedHeight(30)
        self.btn_preview_avatar.setFixedWidth(104)
        self.btn_preview_avatar.setCheckable(True)
        self.btn_preview_avatar.setIcon(
            get_icon("user", color=COLORS["text_primary"], size=13)
        )
        self.btn_preview_avatar.setIconSize(QSize(13, 13))
        self.btn_preview_avatar.setToolTip("Alterna preview entre Câmera e Avatar")
        self.btn_preview_avatar.clicked.connect(self._on_avatar_preview_toggled)
        self.btn_preview_avatar.clicked.connect(self._on_setting_changed)

        self.btn_add_avatar = HoverAnimatedButton(
            "Adicionar",
            bg=COLORS["accent"],
            hover_bg=COLORS["accent_hover"],
            pressed_bg=COLORS["accent_pressed"],
            border="#00000000",
            hover_border="#00000000",
            text_color="#FFFFFF",
            hover_text_color="#FFFFFF",
            radius=8,
        )
        self.btn_add_avatar.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.btn_add_avatar.setFixedHeight(30)
        self.btn_add_avatar.setFixedWidth(96)
        self.btn_add_avatar.setIcon(get_icon("plus", color="#FFFFFF", size=13))
        self.btn_add_avatar.setIconSize(QSize(13, 13))
        self.btn_add_avatar.setToolTip(
            "Adicionar uma ou mais fotos à biblioteca de avatares"
        )
        self.btn_add_avatar.clicked.connect(self.choose_avatars)

        self.card_avatar_library.add_header_widget(self.btn_preview_avatar)
        self.card_avatar_library.add_header_widget(self.btn_add_avatar)

        self.avatar_gallery = AvatarGalleryWidget()
        self.avatar_gallery.avatar_selected.connect(self._on_avatar_selected)
        self.avatar_gallery.avatar_remove_requested.connect(
            self._on_avatar_remove_requested
        )
        self.avatar_gallery.files_dropped.connect(self._import_avatar_files)
        self.avatar_gallery.add_clicked.connect(self.choose_avatars)
        self.card_avatar_library.add_custom_widget(self.avatar_gallery)

        self.check_sync_avatar_live = ToggleSwitch()
        self.check_sync_avatar_live.setChecked(True)
        self.check_sync_avatar_live.stateChanged.connect(
            self._on_sync_avatar_live_toggled
        )
        self.card_avatar_library.add_toggle_row(
            "Aplicar ao vivo no widget ativo",
            self.check_sync_avatar_live,
            "Atualiza a câmera aberta ao selecionar ou editar avatares",
        )

        self.avatar_shortcut_hint = QLabel(
            "Atalho global para alternar Câmera ↔ Avatar: Alt+A"
        )
        self.avatar_shortcut_hint.setObjectName("FieldHint")
        self.avatar_shortcut_hint.setWordWrap(True)
        self.avatar_shortcut_hint.setMinimumHeight(20)
        self.card_avatar_library.add_custom_widget(self.avatar_shortcut_hint)

        # Card 2: Configurações do Avatar Selecionado
        self.card_avatar = SettingsCard("Configurações do Avatar", "sliders")

        self.btn_remove_avatar = HoverAnimatedButton(
            "",
            bg="#2A181D",
            hover_bg=COLORS["danger"],
            pressed_bg="#B91C1C",
            border="#52262E",
            hover_border=COLORS["danger"],
            radius=8,
        )
        self.btn_remove_avatar.setFixedSize(30, 30)
        self.btn_remove_avatar.setIcon(get_icon("trash", color="#FCA5A5", size=14))
        self.btn_remove_avatar.setIconSize(QSize(14, 14))
        self.btn_remove_avatar.setToolTip("Remover avatar selecionado")
        self.btn_remove_avatar.clicked.connect(self._remove_selected_avatar)
        self.card_avatar.add_header_widget(self.btn_remove_avatar)

        self._avatar_options_group = FadeEnabledGroup()

        self.avatar_name_input = QLineEdit()
        self.avatar_name_input.setFixedHeight(34)
        self.avatar_name_input.setPlaceholderText("Nome do avatar")
        self.avatar_name_input.textChanged.connect(self._on_avatar_detail_changed)
        self.avatar_name_input.editingFinished.connect(
            self._on_avatar_name_editing_finished
        )
        self._avatar_options_group.add_widget_row("Nome", self.avatar_name_input)

        self.avatar_mode_combo = ModernComboBox()
        self.avatar_mode_combo.setFixedHeight(34)
        self.avatar_mode_combo.addItems(AVATAR_MODE_UI_OPTIONS)
        self.avatar_mode_combo.currentTextChanged.connect(
            self._on_avatar_mode_changed
        )
        self._avatar_options_group.add_widget_row("Formato", self.avatar_mode_combo)

        self.avatar_size_input = QLineEdit()
        self.avatar_size_input.setFixedHeight(34)
        self.avatar_size_input.setValidator(
            QIntValidator(MIN_WIDGET_SIZE, MAX_WIDGET_SIZE, self)
        )
        self.avatar_size_input.setPlaceholderText("300")
        self.avatar_size_input.textChanged.connect(self._on_avatar_size_text_changed)
        self.avatar_size_input.editingFinished.connect(
            self._on_avatar_size_editing_finished
        )
        self._row_avatar_size = self._avatar_options_group.add_widget_row(
            "Tamanho Base",
            self.avatar_size_input,
            hint=f"Entre {MIN_WIDGET_SIZE} e {MAX_WIDGET_SIZE} px",
        )

        self.avatar_zoom_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.avatar_zoom_slider.setRange(100, 500)
        self.avatar_zoom_slider.setSingleStep(10)
        self.avatar_zoom_slider.setValue(100)
        self.avatar_zoom_label = SliderValueBadge("1.0x")
        self.avatar_zoom_slider.valueChanged.connect(
            lambda v: self.avatar_zoom_label.setText(f"{v / 100:.1f}x")
        )
        self.avatar_zoom_slider.valueChanged.connect(self._on_avatar_detail_changed)
        self.avatar_zoom_slider.sliderPressed.connect(
            self._cancel_avatar_framing_reset_anim
        )
        self.avatar_zoom_container = self._make_slider_control(
            self.avatar_zoom_slider,
            self.avatar_zoom_label,
            scale=100.0,
            allow_float=True,
            formatter=lambda v: f"{v / 100:.1f}x",
        )
        self._avatar_options_group.add_widget_row(
            "Zoom do Avatar", self.avatar_zoom_container
        )

        self.avatar_pan_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.avatar_pan_slider.setRange(0, 100)
        self.avatar_pan_slider.setValue(50)
        self.avatar_pan_slider.setSingleStep(5)
        self.avatar_pan_label = SliderValueBadge("Centro")
        self.avatar_pan_slider.valueChanged.connect(self.update_avatar_pan_label)
        self.avatar_pan_slider.valueChanged.connect(self._on_avatar_detail_changed)
        self.avatar_pan_slider.sliderPressed.connect(
            self._cancel_avatar_framing_reset_anim
        )
        self.avatar_pan_container = self._make_slider_control(
            self.avatar_pan_slider,
            self.avatar_pan_label,
            formatter=lambda v: "Cima"
            if v < 45
            else ("Baixo" if v > 55 else "Centro"),
        )
        self._avatar_options_group.add_widget_row(
            "Alinhamento Y", self.avatar_pan_container
        )

        self.avatar_pan_x_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.avatar_pan_x_slider.setRange(0, 100)
        self.avatar_pan_x_slider.setValue(50)
        self.avatar_pan_x_slider.setSingleStep(5)
        self.avatar_pan_x_label = SliderValueBadge("Centro")
        self.avatar_pan_x_slider.valueChanged.connect(self.update_avatar_pan_x_label)
        self.avatar_pan_x_slider.valueChanged.connect(self._on_avatar_detail_changed)
        self.avatar_pan_x_slider.sliderPressed.connect(
            self._cancel_avatar_framing_reset_anim
        )
        self.avatar_pan_x_container = self._make_slider_control(
            self.avatar_pan_x_slider,
            self.avatar_pan_x_label,
            formatter=lambda v: "Esq."
            if v < 45
            else ("Dir." if v > 55 else "Centro"),
        )
        self._avatar_options_group.add_widget_row(
            "Alinhamento X", self.avatar_pan_x_container
        )

        self.check_avatar_mirror = ToggleSwitch()
        self.check_avatar_mirror.setChecked(False)
        self.check_avatar_mirror.stateChanged.connect(self._on_avatar_detail_changed)
        self._avatar_options_group.add_toggle_row(
            "Espelhar horizontalmente",
            self.check_avatar_mirror,
            "Inverte horizontalmente a foto deste avatar",
        )

        self.btn_reset_avatar_framing = HoverAnimatedButton(
            "Redefinir Enquadramento",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            text_color=COLORS["text_secondary"],
            hover_text_color=COLORS["text_primary"],
            radius=8,
        )
        self.btn_reset_avatar_framing.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.btn_reset_avatar_framing.setIcon(
            get_icon("rotate-ccw", color=COLORS["text_secondary"], size=14)
        )
        self.btn_reset_avatar_framing.setIconSize(QSize(14, 14))
        self.btn_reset_avatar_framing.setFixedHeight(34)
        self.btn_reset_avatar_framing.setToolTip(
            "Redefinir Zoom, Alinhamento Y, Alinhamento X e Espelhamento deste avatar"
        )
        self.btn_reset_avatar_framing.clicked.connect(self._reset_avatar_framing)
        self._avatar_options_group.add_custom_widget(self.btn_reset_avatar_framing)

        self.card_avatar.add_custom_widget(self._avatar_options_group)

        # Card 3: Borda Individual do Avatar
        self.card_avatar_border = SettingsCard("Borda deste Avatar", "palette")
        self._avatar_border_group = FadeEnabledGroup()

        self.avatar_border_mode_combo = ModernComboBox()
        self.avatar_border_mode_combo.setFixedHeight(34)
        self.avatar_border_mode_combo.addItems(AVATAR_BORDER_MODE_UI_OPTIONS)
        self.avatar_border_mode_combo.currentTextChanged.connect(
            self._on_avatar_border_mode_changed
        )
        self._avatar_border_group.add_widget_row(
            "Modo da Borda", self.avatar_border_mode_combo
        )

        self.avatar_color_container = QWidget()
        av_color_outer = QVBoxLayout(self.avatar_color_container)
        av_color_outer.setContentsMargins(0, 0, 0, 0)
        av_color_outer.setSpacing(8)

        self.avatar_color_swatches = ColorSwatchBar()
        self.avatar_color_swatches.color_selected.connect(
            self._on_avatar_swatch_selected
        )

        av_color_row = QHBoxLayout()
        av_color_row.setSpacing(6)
        self.avatar_color_input = QLineEdit()
        self.avatar_color_input.setFixedHeight(34)
        self.avatar_color_input.setPlaceholderText("#5B7CFA")
        self.avatar_color_input.textChanged.connect(
            self._on_avatar_color_text_changed
        )
        self.avatar_color_input.editingFinished.connect(
            self._on_avatar_color_input_edited
        )
        self.btn_avatar_color = HoverAnimatedButton(
            "Seletor",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            radius=8,
        )
        self.btn_avatar_color.setFixedHeight(34)
        self.btn_avatar_color.setFixedWidth(74)
        self.btn_avatar_color.clicked.connect(self.choose_avatar_color)
        av_color_row.addWidget(self.avatar_color_input, 1)
        av_color_row.addWidget(self.btn_avatar_color)

        av_color_outer.addWidget(self.avatar_color_swatches)
        av_color_outer.addLayout(av_color_row)
        self._avatar_border_group.add_widget_row(
            "Cor da Borda", self.avatar_color_container
        )

        self.avatar_border_hint = QLabel(
            "Herda o modo e a cor configurados na aba Aparência."
        )
        self.avatar_border_hint.setObjectName("FieldHint")
        self.avatar_border_hint.setWordWrap(True)
        self._avatar_border_group.add_custom_widget(self.avatar_border_hint)

        self.card_avatar_border.add_custom_widget(self._avatar_border_group)

        # Card 4: Fundo Individual deste Avatar (para PNG/WebP transparentes)
        self.card_avatar_bg = SettingsCard("Fundo deste Avatar", "image")
        self._avatar_bg_group = FadeEnabledGroup()

        self.avatar_item_bg_mode_combo = ModernComboBox()
        self.avatar_item_bg_mode_combo.setFixedHeight(34)
        self.avatar_item_bg_mode_combo.addItems(AVATAR_BG_ITEM_UI_OPTIONS)
        self.avatar_item_bg_mode_combo.currentTextChanged.connect(
            self._on_avatar_bg_mode_changed
        )
        self._avatar_bg_group.add_widget_row(
            "Modo de Fundo", self.avatar_item_bg_mode_combo
        )

        (
            self.avatar_item_bg_color_container,
            self.avatar_item_bg_color_input,
            self.btn_avatar_item_bg_color,
        ) = self._make_compact_color_control(
            "#161A24",
            "Escolha a cor de fundo do avatar",
            self._on_avatar_detail_changed,
        )
        self._avatar_bg_group.add_widget_row(
            "Cor de Fundo", self.avatar_item_bg_color_container
        )

        (
            self.avatar_item_bg_color_2_container,
            self.avatar_item_bg_color_2_input,
            self.btn_avatar_item_bg_color_2,
        ) = self._make_compact_color_control(
            "#5B7CFA",
            "Escolha a segunda cor do gradiente",
            self._on_avatar_detail_changed,
        )
        self._avatar_bg_group.add_widget_row(
            "Segunda Cor", self.avatar_item_bg_color_2_container
        )

        (
            self.avatar_item_bg_image_container,
            self.avatar_item_bg_image_edit,
            self.btn_avatar_item_bg_image,
            self.btn_avatar_item_bg_clear,
        ) = self._make_bg_image_control(
            self.choose_avatar_item_bg_image, self.clear_avatar_item_bg_image
        )
        self._avatar_bg_group.add_widget_row(
            "Imagem de Fundo", self.avatar_item_bg_image_container
        )

        self.avatar_item_bg_hint = QLabel(
            "Herda o fundo padrão da aba Aparência (útil para PNG/WebP transparentes)."
        )
        self.avatar_item_bg_hint.setObjectName("FieldHint")
        self.avatar_item_bg_hint.setWordWrap(True)
        self._avatar_bg_group.add_custom_widget(self.avatar_item_bg_hint)

        self.card_avatar_bg.add_custom_widget(self._avatar_bg_group)

        # Card 5: Modo PNGTuber e Avatares Animados (GIF/WebP)
        self.card_avatar_pngtuber = SettingsCard("PNGTuber e Animação", "headphones")
        self._avatar_pngtuber_group = FadeEnabledGroup()

        (
            self.avatar_talking_image_container,
            self.avatar_talking_image_edit,
            self.btn_avatar_talking_image,
            self.btn_avatar_talking_clear,
        ) = self._make_bg_image_control(
            self.choose_avatar_talking_image, self.clear_avatar_talking_image
        )
        self._avatar_pngtuber_group.add_widget_row(
            "Imagem ao Falar",
            self.avatar_talking_image_container,
            hint="Alterna automaticamente para esta imagem (ou GIF/WebP) quando sua voz é detectada",
        )

        self.check_avatar_pngtuber_bounce = ToggleSwitch()
        self.check_avatar_pngtuber_bounce.setChecked(True)
        self.check_avatar_pngtuber_bounce.stateChanged.connect(
            self._on_avatar_detail_changed
        )
        self._avatar_pngtuber_group.add_toggle_row(
            "Pulo suave ao falar",
            self.check_avatar_pngtuber_bounce,
            "Anima um leve salto no avatar ao começar a falar (estilo PNGTuber)",
        )

        self.avatar_pngtuber_hint = QLabel(
            "Dica: avatares em GIF ou WebP animado reproduzem automaticamente no widget."
        )
        self.avatar_pngtuber_hint.setObjectName("FieldHint")
        self.avatar_pngtuber_hint.setWordWrap(True)
        self._avatar_pngtuber_group.add_custom_widget(self.avatar_pngtuber_hint)

        self.card_avatar_pngtuber.add_custom_widget(self._avatar_pngtuber_group)

        return self._wrap_page(
            [
                self.card_avatar_library,
                self.card_avatar,
                self.card_avatar_border,
                self.card_avatar_bg,
                self.card_avatar_pngtuber,
            ]
        )

    # ==========================================
    # Página 3: Biblioteca de Widgets
    # ==========================================

    def _build_widgets_page(self) -> QScrollArea:
        # Card 1: Biblioteca de Widgets Salvos
        self.card_widget_library = SettingsCard("Biblioteca de Widgets", "layers")

        self.btn_widgets_save_current = HoverAnimatedButton(
            "Salvar Atual",
            bg=COLORS["accent"],
            hover_bg=COLORS["accent_hover"],
            pressed_bg=COLORS["accent_pressed"],
            border="#00000000",
            hover_border="#00000000",
            text_color="#FFFFFF",
            hover_text_color="#FFFFFF",
            radius=8,
        )
        self.btn_widgets_save_current.setStyleSheet(
            "font-size: 12px; font-weight: 600;"
        )
        self.btn_widgets_save_current.setFixedHeight(30)
        self.btn_widgets_save_current.setFixedWidth(112)
        self.btn_widgets_save_current.setIcon(get_icon("plus", color="#FFFFFF", size=13))
        self.btn_widgets_save_current.setIconSize(QSize(13, 13))
        self.btn_widgets_save_current.setToolTip(
            "Salvar as configurações atuais do preview como um novo widget"
        )
        self.btn_widgets_save_current.clicked.connect(self.save_current_widget_as_new)
        self.card_widget_library.add_header_widget(self.btn_widgets_save_current)

        self.widget_gallery = WidgetGalleryWidget()
        self.widget_gallery.widget_selected.connect(self._on_widget_selected)
        self.widget_gallery.widget_remove_requested.connect(
            self._on_widget_remove_requested
        )
        self.widget_gallery.save_current_clicked.connect(
            self.save_current_widget_as_new
        )
        self.card_widget_library.add_custom_widget(self.widget_gallery)

        widget_lib_hint = QLabel(
            "Clique em um widget para aplicar todas as suas configurações no preview. "
            "Ao editá-lo, use 'Atualizar Widget' no painel de pré-visualização."
        )
        widget_lib_hint.setObjectName("FieldHint")
        widget_lib_hint.setWordWrap(True)
        self.card_widget_library.add_custom_widget(widget_lib_hint)

        # Card 2: Detalhes do Widget Selecionado
        self.card_widget_details = SettingsCard("Widget Selecionado", "sliders")

        self.btn_remove_widget = HoverAnimatedButton(
            "",
            bg="#2A181D",
            hover_bg=COLORS["danger"],
            pressed_bg="#B91C1C",
            border="#52262E",
            hover_border=COLORS["danger"],
            radius=8,
        )
        self.btn_remove_widget.setFixedSize(30, 30)
        self.btn_remove_widget.setIcon(get_icon("trash", color="#FCA5A5", size=14))
        self.btn_remove_widget.setIconSize(QSize(14, 14))
        self.btn_remove_widget.setToolTip("Remover widget selecionado da biblioteca")
        self.btn_remove_widget.clicked.connect(self._remove_selected_widget)
        self.card_widget_details.add_header_widget(self.btn_remove_widget)

        self._widget_details_group = FadeEnabledGroup()

        self.widget_name_input = QLineEdit()
        self.widget_name_input.setFixedHeight(34)
        self.widget_name_input.setPlaceholderText("Nome do widget")
        self.widget_name_input.textChanged.connect(self._on_widget_name_changed)
        self.widget_name_input.editingFinished.connect(
            self._on_widget_name_editing_finished
        )
        self._widget_details_group.add_widget_row("Nome", self.widget_name_input)

        self.widget_summary_label = QLabel(
            "Selecione um widget da biblioteca para visualizar ou editar."
        )
        self.widget_summary_label.setObjectName("FieldHint")
        self.widget_summary_label.setWordWrap(True)
        self._widget_details_group.add_custom_widget(self.widget_summary_label)

        widget_actions_row = QWidget()
        widget_actions_layout = QHBoxLayout(widget_actions_row)
        widget_actions_layout.setContentsMargins(0, 2, 0, 0)
        widget_actions_layout.setSpacing(8)

        self.btn_duplicate_widget = HoverAnimatedButton(
            "Duplicar",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            text_color=COLORS["text_secondary"],
            hover_text_color=COLORS["text_primary"],
            radius=8,
        )
        self.btn_duplicate_widget.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.btn_duplicate_widget.setIcon(
            get_icon("copy", color=COLORS["text_secondary"], size=14)
        )
        self.btn_duplicate_widget.setIconSize(QSize(14, 14))
        self.btn_duplicate_widget.setFixedHeight(34)
        self.btn_duplicate_widget.clicked.connect(self._duplicate_selected_widget)

        self.btn_revert_widget = HoverAnimatedButton(
            "Descartar alterações",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            text_color=COLORS["text_secondary"],
            hover_text_color=COLORS["text_primary"],
            radius=8,
        )
        self.btn_revert_widget.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.btn_revert_widget.setIcon(
            get_icon("rotate-ccw", color=COLORS["text_secondary"], size=14)
        )
        self.btn_revert_widget.setIconSize(QSize(14, 14))
        self.btn_revert_widget.setFixedHeight(34)
        self.btn_revert_widget.setToolTip(
            "Recarrega as configurações salvas originalmente neste widget"
        )
        self.btn_revert_widget.clicked.connect(self._revert_selected_widget)

        widget_actions_layout.addWidget(self.btn_duplicate_widget, 1)
        widget_actions_layout.addWidget(self.btn_revert_widget, 1)
        self._widget_details_group.add_custom_widget(widget_actions_row)

        self.card_widget_details.add_custom_widget(self._widget_details_group)

        return self._wrap_page(
            [
                self.card_widget_library,
                self.card_widget_details,
            ]
        )

    # ==========================================
    # Página 3: Aparência
    # ==========================================

    def _build_appearance_page(self) -> QScrollArea:
        # Card 0: Presets de Estilo (1 clique)
        self.card_presets = SettingsCard("Presets de Estilo", "settings")
        presets_row_widget = QWidget()
        presets_layout = QHBoxLayout(presets_row_widget)
        presets_layout.setContentsMargins(0, 0, 0, 0)
        presets_layout.setSpacing(8)
        self.preset_buttons: dict[str, QPushButton] = {}
        for preset_name in APPEARANCE_PRESETS:
            btn = HoverAnimatedButton(
                preset_name,
                bg=COLORS["bg_input"],
                hover_bg=COLORS["bg_input_hover"],
                pressed_bg="#1B202E",
                border="#2A3042",
                hover_border=COLORS["accent"],
                radius=8,
            )
            btn.setFixedHeight(34)
            btn.setStyleSheet("font-size: 12px; font-weight: 600;")
            btn.clicked.connect(
                lambda _checked=False, p=preset_name: self.apply_appearance_preset(p)
            )
            presets_layout.addWidget(btn, 1)
            self.preset_buttons[preset_name] = btn
        self.card_presets.add_custom_widget(presets_row_widget)
        preset_hint = QLabel(
            "Aplica um perfil completo de borda, cantos, sombra e opacidade em um clique."
        )
        preset_hint.setObjectName("FieldHint")
        preset_hint.setWordWrap(True)
        self.card_presets.add_custom_widget(preset_hint)

        # Card 1: Borda
        self.card_border = SettingsCard("Borda", "palette")

        self.border_mode_combo = ModernComboBox()
        self.border_mode_combo.setFixedHeight(34)
        self.border_mode_combo.addItems(["Cor Sólida", "Sinalizador de Áudio"])
        self.border_mode_combo.currentTextChanged.connect(self.toggle_border_config)
        self.border_mode_combo.currentTextChanged.connect(self._on_setting_changed)
        self.card_border.add_widget_row("Modo da Borda", self.border_mode_combo)

        self.check_show_border = ToggleSwitch()
        self.check_show_border.setChecked(True)
        self.check_show_border.stateChanged.connect(self._on_setting_changed)
        self._row_show_border = self.card_border.add_toggle_row(
            "Exibir borda",
            self.check_show_border,
            "Pode ser alternada a qualquer momento com Alt+B",
        )

        self.border_style_combo = ModernComboBox()
        self.border_style_combo.setFixedHeight(34)
        self.border_style_combo.addItems(BORDER_STYLES)
        self.border_style_combo.currentTextChanged.connect(
            self._update_border_style_visibility
        )
        self.border_style_combo.currentTextChanged.connect(self._on_setting_changed)
        self.card_border.add_widget_row("Estilo da Borda", self.border_style_combo)

        # Container de cor (swatches + hex + picker)
        self.color_container = QWidget()
        color_outer = QVBoxLayout(self.color_container)
        color_outer.setContentsMargins(0, 0, 0, 0)
        color_outer.setSpacing(8)

        self.color_swatches = ColorSwatchBar()
        self.color_swatches.color_selected.connect(self._on_swatch_selected)

        color_input_row = QHBoxLayout()
        color_input_row.setSpacing(6)
        self.color_input = QLineEdit()
        self.color_input.setFixedHeight(34)
        self.color_input.setPlaceholderText("#5B7CFA")
        self.color_input.textChanged.connect(self._on_color_text_changed)
        self.color_input.editingFinished.connect(self._on_color_input_edited)
        self.btn_color = HoverAnimatedButton(
            "Seletor",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            radius=8,
        )
        self.btn_color.setFixedHeight(34)
        self.btn_color.setFixedWidth(74)
        self.btn_color.clicked.connect(self.choose_color)
        color_input_row.addWidget(self.color_input, 1)
        color_input_row.addWidget(self.btn_color)

        color_outer.addWidget(self.color_swatches)
        color_outer.addLayout(color_input_row)
        self.card_border.add_widget_row("Cor da Borda", self.color_container)

        (
            self.color_2_container,
            self.color_2_input,
            self.btn_color_2,
        ) = self._make_compact_color_control(
            "#A855F7",
            "Escolha a segunda cor do gradiente",
            self._on_setting_changed,
        )
        self.card_border.add_widget_row("Segunda Cor", self.color_2_container)

        self.gradient_angle_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.gradient_angle_slider.setRange(0, 360)
        self.gradient_angle_slider.setSingleStep(15)
        self.gradient_angle_slider.setValue(45)
        self.gradient_angle_label = SliderValueBadge("45°")
        self.gradient_angle_slider.valueChanged.connect(
            lambda v: self.gradient_angle_label.setText(f"{v}°")
        )
        self.gradient_angle_slider.valueChanged.connect(self._on_setting_changed)
        self.gradient_angle_container = self._make_slider_control(
            self.gradient_angle_slider,
            self.gradient_angle_label,
            formatter=lambda v: f"{v}°",
        )
        self.card_border.add_widget_row(
            "Ângulo do Gradiente", self.gradient_angle_container
        )

        self.check_border_grad_animate = ToggleSwitch()
        self.check_border_grad_animate.setChecked(False)
        self.check_border_grad_animate.stateChanged.connect(self._on_setting_changed)
        self.card_border.add_toggle_row(
            "Animar gradiente",
            self.check_border_grad_animate,
            "Rotaciona continuamente o gradiente da borda (efeito neon/RGB)",
        )

        self.grad_speed_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.grad_speed_slider.setRange(1, 10)
        self.grad_speed_slider.setValue(2)
        self.grad_speed_label = SliderValueBadge("2x")
        self.grad_speed_slider.valueChanged.connect(
            lambda v: self.grad_speed_label.setText(f"{v}x")
        )
        self.grad_speed_slider.valueChanged.connect(self._on_setting_changed)
        self.grad_speed_container = self._make_slider_control(
            self.grad_speed_slider,
            self.grad_speed_label,
            formatter=lambda v: f"{v}x",
        )
        self.card_border.add_widget_row("Velocidade do Giro", self.grad_speed_container)

        # Controles de cor do modo Sinalizador de Áudio
        (
            self.audio_idle_color_container,
            self.audio_idle_color_input,
            self.btn_audio_idle_color,
        ) = self._make_compact_color_control(
            "#2d2d2d",
            "Cor da borda em silêncio",
            self._on_setting_changed,
        )
        self.card_border.add_widget_row(
            "Cor em Silêncio", self.audio_idle_color_container
        )

        (
            self.audio_active_color_container,
            self.audio_active_color_input,
            self.btn_audio_active_color,
        ) = self._make_compact_color_control(
            "#2ecc71",
            "Cor da borda ao falar",
            self._on_setting_changed,
        )
        self.card_border.add_widget_row(
            "Cor ao Falar", self.audio_active_color_container
        )

        self.check_audio_glow = ToggleSwitch()
        self.check_audio_glow.setChecked(True)
        self.check_audio_glow.stateChanged.connect(self._on_setting_changed)
        self.card_border.add_toggle_row(
            "Brilho ao falar (Glow)",
            self.check_audio_glow,
            "Adiciona um halo luminoso suave ao detectar voz",
        )

        self.check_audio_reactive_pulse = ToggleSwitch()
        self.check_audio_reactive_pulse.setChecked(False)
        self.check_audio_reactive_pulse.stateChanged.connect(self._on_setting_changed)
        self.card_border.add_toggle_row(
            "Pulso proporcional ao volume",
            self.check_audio_reactive_pulse,
            "Expande suavemente a borda e o brilho conforme a intensidade da voz",
        )

        self.border_width_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.border_width_slider.setRange(2, 14)
        self.border_width_slider.setValue(6)
        self.border_width_label = SliderValueBadge("6px")
        self.border_width_slider.valueChanged.connect(
            lambda v: self.border_width_label.setText(f"{v}px")
        )
        self.border_width_slider.valueChanged.connect(self._on_setting_changed)
        self.card_border.add_widget_row(
            "Espessura",
            self._make_slider_control(
                self.border_width_slider,
                self.border_width_label,
                formatter=lambda v: f"{v}px",
            ),
        )

        # Card 2: Overlay e Efeitos
        self.card_overlay_fx = SettingsCard("Overlay e Efeitos", "frame")

        self.corner_radius_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.corner_radius_slider.setRange(0, 60)
        self.corner_radius_slider.setValue(25)
        self.corner_radius_label = SliderValueBadge("25px")
        self.corner_radius_slider.valueChanged.connect(
            lambda v: self.corner_radius_label.setText(f"{v}px")
        )
        self.corner_radius_slider.valueChanged.connect(self._on_setting_changed)
        self.card_overlay_fx.add_widget_row(
            "Cantos Arredondados",
            self._make_slider_control(
                self.corner_radius_slider,
                self.corner_radius_label,
                formatter=lambda v: f"{v}px",
            ),
            hint="Aplicado nos formatos 1:1, 4:3, 16:9 e 9:16 (0px = cantos retos)",
        )

        self.check_drop_shadow = ToggleSwitch()
        self.check_drop_shadow.setChecked(False)
        self.check_drop_shadow.stateChanged.connect(self._on_setting_changed)
        self.card_overlay_fx.add_toggle_row(
            "Sombra projetada",
            self.check_drop_shadow,
            "Destaca o widget sobre janelas claras ou escuras",
        )

        self.widget_opacity_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.widget_opacity_slider.setRange(30, 100)
        self.widget_opacity_slider.setValue(100)
        self.widget_opacity_label = SliderValueBadge("100%")
        self.widget_opacity_slider.valueChanged.connect(
            lambda v: self.widget_opacity_label.setText(f"{v}%")
        )
        self.widget_opacity_slider.valueChanged.connect(self._on_setting_changed)
        self.card_overlay_fx.add_widget_row(
            "Opacidade do Widget",
            self._make_slider_control(
                self.widget_opacity_slider,
                self.widget_opacity_label,
                formatter=lambda v: f"{v}%",
            ),
        )

        self.ct_opacity_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.ct_opacity_slider.setRange(20, 100)
        self.ct_opacity_slider.setValue(65)
        self.ct_opacity_label = SliderValueBadge("65%")
        self.ct_opacity_slider.valueChanged.connect(
            lambda v: self.ct_opacity_label.setText(f"{v}%")
        )
        self.ct_opacity_slider.valueChanged.connect(self._on_setting_changed)
        self.card_overlay_fx.add_widget_row(
            "Opacidade no Click-Through",
            self._make_slider_control(
                self.ct_opacity_slider,
                self.ct_opacity_label,
                formatter=lambda v: f"{v}%",
            ),
            hint="Transparência aplicada enquanto a posição estiver travada",
        )

        self.check_show_mute_badge = ToggleSwitch()
        self.check_show_mute_badge.setChecked(True)
        self.check_show_mute_badge.stateChanged.connect(self._on_setting_changed)
        self.card_overlay_fx.add_toggle_row(
            "Badge de microfone mudo",
            self.check_show_mute_badge,
            "Mostra ícone discreto no canto quando o microfone estiver mutado",
        )

        (
            self.custom_mask_container,
            self.custom_mask_edit,
            self.btn_custom_mask,
            self.btn_custom_mask_clear,
        ) = self._make_bg_image_control(
            self.choose_custom_mask_image, self.clear_custom_mask_image
        )
        self.card_overlay_fx.add_widget_row(
            "Máscara PNG Personalizada",
            self.custom_mask_container,
            hint="Usada quando o formato estiver em 'Máscara Personalizada' (use PNG/WebP com transparência)",
        )

        # Card 2.5: Rótulo / Lower-Third
        self.card_lower_third = SettingsCard("Rótulo / Lower-Third", "type")

        self.check_lower_third = ToggleSwitch()
        self.check_lower_third.setChecked(False)
        self.check_lower_third.stateChanged.connect(self._on_setting_changed)
        self.card_lower_third.add_toggle_row(
            "Exibir rótulo inferior",
            self.check_lower_third,
            "Mostra uma faixa discreta com nome e cargo/@handle na base do widget",
        )

        self.lower_third_title_input = QLineEdit()
        self.lower_third_title_input.setPlaceholderText("Ex.: Bruno Silva")
        self.lower_third_title_input.setMaxLength(48)
        self.lower_third_title_input.setFixedHeight(34)
        self.lower_third_title_input.textChanged.connect(self._on_setting_changed)
        self.card_lower_third.add_widget_row("Nome / Título", self.lower_third_title_input)

        self.lower_third_subtitle_input = QLineEdit()
        self.lower_third_subtitle_input.setPlaceholderText("Ex.: @pipcam · Live")
        self.lower_third_subtitle_input.setMaxLength(60)
        self.lower_third_subtitle_input.setFixedHeight(34)
        self.lower_third_subtitle_input.textChanged.connect(self._on_setting_changed)
        self.card_lower_third.add_widget_row(
            "Subtítulo / @handle", self.lower_third_subtitle_input
        )

        (
            self.lower_third_color_container,
            self.lower_third_color_input,
            self.btn_lower_third_color,
        ) = self._make_compact_color_control(
            "#0F1117",
            "Cor de fundo da faixa do Lower-Third",
            self._on_setting_changed,
        )
        self.card_lower_third.add_widget_row(
            "Cor da Faixa", self.lower_third_color_container
        )

        # Card 3: Fundo Padrão de Avatares Transparentes
        self.card_avatar_bg_global = SettingsCard("Fundo de Avatares", "image")

        self.avatar_bg_mode_combo = ModernComboBox()
        self.avatar_bg_mode_combo.setFixedHeight(34)
        self.avatar_bg_mode_combo.addItems(AVATAR_BG_GLOBAL_UI_OPTIONS)
        self.avatar_bg_mode_combo.currentTextChanged.connect(
            self._on_global_avatar_bg_changed
        )
        self.card_avatar_bg_global.add_widget_row(
            "Fundo Padrão", self.avatar_bg_mode_combo
        )

        (
            self.avatar_bg_color_container,
            self.avatar_bg_color_input,
            self.btn_avatar_bg_color,
        ) = self._make_compact_color_control(
            "#161A24",
            "Cor padrão de fundo dos avatares",
            self._on_global_avatar_bg_changed,
        )
        self.card_avatar_bg_global.add_widget_row(
            "Cor de Fundo", self.avatar_bg_color_container
        )

        (
            self.avatar_bg_color_2_container,
            self.avatar_bg_color_2_input,
            self.btn_avatar_bg_color_2,
        ) = self._make_compact_color_control(
            "#5B7CFA",
            "Segunda cor do gradiente de fundo",
            self._on_global_avatar_bg_changed,
        )
        self.card_avatar_bg_global.add_widget_row(
            "Segunda Cor", self.avatar_bg_color_2_container
        )

        (
            self.avatar_bg_image_container,
            self.avatar_bg_image_edit,
            self.btn_avatar_bg_image,
            self.btn_avatar_bg_clear,
        ) = self._make_bg_image_control(
            self.choose_global_avatar_bg_image, self.clear_global_avatar_bg_image
        )
        self.card_avatar_bg_global.add_widget_row(
            "Imagem de Fundo", self.avatar_bg_image_container
        )

        bg_global_hint = QLabel(
            "Preenche áreas transparentes de avatares PNG/WebP. Pode ser personalizado por avatar na aba Avatares."
        )
        bg_global_hint.setObjectName("FieldHint")
        bg_global_hint.setWordWrap(True)
        self.card_avatar_bg_global.add_custom_widget(bg_global_hint)

        # Card 4: Ajustes Rápidos de Imagem (OpenCV)
        self.card_image_adjustments = SettingsCard("Ajustes de Imagem", "sliders")

        self.video_filter_combo = ModernComboBox()
        self.video_filter_combo.setFixedHeight(34)
        self.video_filter_combo.addItems(VIDEO_FILTERS)
        self.video_filter_combo.currentTextChanged.connect(self._on_setting_changed)
        self.card_image_adjustments.add_widget_row("Filtro", self.video_filter_combo)

        self.brightness_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.brightness_slider.setRange(-50, 50)
        self.brightness_slider.setValue(0)
        self.brightness_label = SliderValueBadge("0")
        self.brightness_slider.valueChanged.connect(
            lambda v: self.brightness_label.setText(f"{v:+d}" if v != 0 else "0")
        )
        self.brightness_slider.valueChanged.connect(self._on_setting_changed)
        self.card_image_adjustments.add_widget_row(
            "Brilho",
            self._make_slider_control(
                self.brightness_slider,
                self.brightness_label,
                formatter=lambda v: f"{v:+d}" if v != 0 else "0",
            ),
        )

        self.contrast_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.contrast_slider.setRange(50, 150)
        self.contrast_slider.setValue(100)
        self.contrast_label = SliderValueBadge("100%")
        self.contrast_slider.valueChanged.connect(
            lambda v: self.contrast_label.setText(f"{v}%")
        )
        self.contrast_slider.valueChanged.connect(self._on_setting_changed)
        self.card_image_adjustments.add_widget_row(
            "Contraste",
            self._make_slider_control(
                self.contrast_slider,
                self.contrast_label,
                formatter=lambda v: f"{v}%",
            ),
        )

        self.saturation_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.saturation_slider.setRange(0, 200)
        self.saturation_slider.setValue(100)
        self.saturation_label = SliderValueBadge("100%")
        self.saturation_slider.valueChanged.connect(
            lambda v: self.saturation_label.setText(f"{v}%")
        )
        self.saturation_slider.valueChanged.connect(self._on_setting_changed)
        self.card_image_adjustments.add_widget_row(
            "Saturação",
            self._make_slider_control(
                self.saturation_slider,
                self.saturation_label,
                formatter=lambda v: f"{v}%",
            ),
        )

        self.btn_reset_image_adjustments = HoverAnimatedButton(
            "Redefinir Ajustes de Imagem",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            text_color=COLORS["text_secondary"],
            hover_text_color=COLORS["text_primary"],
            radius=8,
        )
        self.btn_reset_image_adjustments.setStyleSheet(
            "font-size: 12px; font-weight: 600;"
        )
        self.btn_reset_image_adjustments.setIcon(
            get_icon("rotate-ccw", color=COLORS["text_secondary"], size=14)
        )
        self.btn_reset_image_adjustments.setIconSize(QSize(14, 14))
        self.btn_reset_image_adjustments.setFixedHeight(34)
        self.btn_reset_image_adjustments.clicked.connect(
            self._reset_image_adjustments
        )
        self.card_image_adjustments.add_custom_widget(self.btn_reset_image_adjustments)

        # Card 5: Fundo Virtual da Webcam (IA offline + Chroma Key)
        self.card_virtual_bg = SettingsCard("Fundo Virtual da Webcam", "video")

        self.vbg_mode_combo = ModernComboBox()
        self.vbg_mode_combo.setFixedHeight(34)
        self.vbg_mode_combo.addItems(VIRTUAL_BG_MODES)
        self.vbg_mode_combo.currentTextChanged.connect(self._on_virtual_bg_changed)
        self.card_virtual_bg.add_widget_row("Modo de Fundo", self.vbg_mode_combo)

        self.vbg_engine_combo = ModernComboBox()
        self.vbg_engine_combo.setFixedHeight(34)
        self.vbg_engine_combo.addItems(VIRTUAL_BG_ENGINES)
        self.vbg_engine_combo.currentTextChanged.connect(self._on_virtual_bg_changed)
        self.card_virtual_bg.add_widget_row("Segmentação", self.vbg_engine_combo)

        self.vbg_blur_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.vbg_blur_slider.setRange(5, 55)
        self.vbg_blur_slider.setSingleStep(2)
        self.vbg_blur_slider.setValue(21)
        self.vbg_blur_label = SliderValueBadge("21")
        self.vbg_blur_slider.valueChanged.connect(
            lambda v: self.vbg_blur_label.setText(str(v))
        )
        self.vbg_blur_slider.valueChanged.connect(self._on_setting_changed)
        self.vbg_blur_container = self._make_slider_control(
            self.vbg_blur_slider, self.vbg_blur_label, formatter=str
        )
        self.card_virtual_bg.add_widget_row(
            "Intensidade do Blur", self.vbg_blur_container
        )

        (
            self.vbg_color_container,
            self.vbg_color_input,
            self.btn_vbg_color,
        ) = self._make_compact_color_control(
            "#161A24",
            "Cor do fundo virtual da webcam",
            self._on_setting_changed,
        )
        self.card_virtual_bg.add_widget_row("Cor de Fundo", self.vbg_color_container)

        (
            self.vbg_color_2_container,
            self.vbg_color_2_input,
            self.btn_vbg_color_2,
        ) = self._make_compact_color_control(
            "#5B7CFA",
            "Segunda cor do gradiente da webcam",
            self._on_setting_changed,
        )
        self.card_virtual_bg.add_widget_row("Segunda Cor", self.vbg_color_2_container)

        (
            self.vbg_image_container,
            self.vbg_image_edit,
            self.btn_vbg_image,
            self.btn_vbg_image_clear,
        ) = self._make_bg_image_control(
            self.choose_virtual_bg_image, self.clear_virtual_bg_image
        )
        self.card_virtual_bg.add_widget_row("Imagem de Fundo", self.vbg_image_container)

        (
            self.vbg_chroma_color_container,
            self.vbg_chroma_color_input,
            self.btn_vbg_chroma_color,
        ) = self._make_compact_color_control(
            "#00ff00",
            "Cor do Chroma Key (verde/azul)",
            self._on_setting_changed,
        )
        self.card_virtual_bg.add_widget_row(
            "Cor do Chroma Key", self.vbg_chroma_color_container
        )

        self.vbg_chroma_tol_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.vbg_chroma_tol_slider.setRange(5, 100)
        self.vbg_chroma_tol_slider.setValue(45)
        self.vbg_chroma_tol_label = SliderValueBadge("45%")
        self.vbg_chroma_tol_slider.valueChanged.connect(
            lambda v: self.vbg_chroma_tol_label.setText(f"{v}%")
        )
        self.vbg_chroma_tol_slider.valueChanged.connect(self._on_setting_changed)
        self.vbg_chroma_tol_container = self._make_slider_control(
            self.vbg_chroma_tol_slider,
            self.vbg_chroma_tol_label,
            formatter=lambda v: f"{v}%",
        )
        self.card_virtual_bg.add_widget_row(
            "Tolerância Chroma", self.vbg_chroma_tol_container
        )

        self.vbg_hint = QLabel(
            "Substitui ou desfoca o fundo real da webcam usando IA offline (sem tela verde) ou Chroma Key."
        )
        self.vbg_hint.setObjectName("FieldHint")
        self.vbg_hint.setWordWrap(True)
        self.card_virtual_bg.add_custom_widget(self.vbg_hint)

        return self._wrap_page(
            [
                self.card_presets,
                self.card_border,
                self.card_overlay_fx,
                self.card_lower_third,
                self.card_image_adjustments,
                self.card_virtual_bg,
                self.card_avatar_bg_global,
            ]
        )

    # ==========================================
    # Página 3: Áudio e Sistema
    # ==========================================

    def _build_audio_system_page(self) -> QScrollArea:
        # Card 1: Microfone e Calibração
        card_audio = SettingsCard("Microfone e Sinalizador", "mic")

        mic_row = QWidget()
        mic_layout = QHBoxLayout(mic_row)
        mic_layout.setContentsMargins(0, 0, 0, 0)
        mic_layout.setSpacing(6)

        self.mic_combo = ModernComboBox()
        self.mic_combo.setFixedHeight(34)
        self.mic_combo.currentIndexChanged.connect(self._on_mic_combo_changed)
        self.mic_combo.currentIndexChanged.connect(self._on_setting_changed)

        self.mic_level_circle = QLabel()
        self.mic_level_circle.setFixedSize(12, 12)
        self.mic_level_circle.setToolTip("Indicador de captação de voz")
        self._set_circle_color("#2d2d2d")

        self.btn_refresh_mics = self._make_icon_btn(
            "refresh", "Atualizar lista de microfones"
        )
        self.btn_refresh_mics.clicked.connect(self.refresh_devices)
        self.btn_filter_mic = self._make_icon_btn(
            "filter", "Filtrar microfones (Ignorar)"
        )
        self.btn_filter_mic.clicked.connect(self.open_mic_filters)

        mic_layout.addWidget(self.mic_combo, 1)
        mic_layout.addWidget(
            self.mic_level_circle, alignment=Qt.AlignmentFlag.AlignCenter
        )
        mic_layout.addWidget(self.btn_refresh_mics)
        mic_layout.addWidget(self.btn_filter_mic)
        card_audio.add_widget_row("Microfone", mic_row)

        self.vu_meter = SmoothVUMeter()
        card_audio.add_widget_row(
            "Nível de Voz",
            self.vu_meter,
            hint="Linha branca indica o limiar do Noise Gate",
        )

        self.audio_sensitivity_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.audio_sensitivity_slider.setRange(5, 100)
        self.audio_sensitivity_slider.setSingleStep(5)
        self.audio_sensitivity_slider.setValue(20)
        self.audio_sensitivity_label = SliderValueBadge("2.0x")
        self.audio_sensitivity_slider.valueChanged.connect(
            self.update_audio_sensitivity_label
        )
        self.audio_sensitivity_slider.valueChanged.connect(self._on_sensitivity_changed)
        self.audio_sensitivity_slider.valueChanged.connect(self._on_setting_changed)
        card_audio.add_widget_row(
            "Sensibilidade",
            self._make_slider_control(
                self.audio_sensitivity_slider,
                self.audio_sensitivity_label,
                scale=10.0,
                allow_float=True,
                formatter=lambda v: f"{v / 10.0:.1f}x",
            ),
        )

        self.audio_threshold_slider = SmoothSlider(Qt.Orientation.Horizontal)
        self.audio_threshold_slider.setRange(1, 100)
        self.audio_threshold_slider.setValue(10)
        self.audio_threshold_label = SliderValueBadge("10%")
        self.audio_threshold_slider.valueChanged.connect(self._on_threshold_changed)
        self.audio_threshold_slider.valueChanged.connect(self._on_setting_changed)
        card_audio.add_widget_row(
            "Noise Gate",
            self._make_slider_control(
                self.audio_threshold_slider,
                self.audio_threshold_label,
                formatter=lambda v: f"{v}%",
            ),
        )

        self.check_mic_muted = ToggleSwitch()
        self.check_mic_muted.stateChanged.connect(self._on_setting_changed)
        self._row_mic_muted = card_audio.add_toggle_row(
            "Iniciar mutado",
            self.check_mic_muted,
            "Abre o widget com indicador vermelho (Alt+M)",
        )

        # Card 2: Comportamento e Sistema
        card_sys = SettingsCard("Comportamento do Widget", "settings")

        self.check_multi_cam = ToggleSwitch()
        self.check_multi_cam.stateChanged.connect(self._on_multi_cam_toggled)
        card_sys.add_toggle_row(
            "Modo Multi-Câmeras",
            self.check_multi_cam,
            "Permite abrir múltiplos overlays simultaneamente",
        )

        self.check_hide_toolbar = ToggleSwitch()
        self.check_hide_toolbar.stateChanged.connect(self._on_setting_changed)
        card_sys.add_toggle_row(
            "Modo Slim",
            self.check_hide_toolbar,
            "Oculta a barra flutuante; use atalhos ou clique direito",
        )

        self.check_hide_on_start = ToggleSwitch()
        self.check_hide_on_start.setChecked(True)
        self.check_hide_on_start.stateChanged.connect(self._on_setting_changed)
        card_sys.add_toggle_row(
            "Ocultar janela ao iniciar câmera",
            self.check_hide_on_start,
            "No modo câmera única, esconde o Setup ao abrir o widget",
        )

        self.check_minimize_to_tray = ToggleSwitch()
        self.check_minimize_to_tray.stateChanged.connect(self._on_setting_changed)
        card_sys.add_toggle_row(
            "Minimizar para a bandeja",
            self.check_minimize_to_tray,
            "Mantém acesso rápido no System Tray com câmeras ativas",
        )

        self.check_snap_edges = ToggleSwitch()
        self.check_snap_edges.setChecked(True)
        self.check_snap_edges.stateChanged.connect(self._on_setting_changed)
        card_sys.add_toggle_row(
            "Encaixe magnético",
            self.check_snap_edges,
            "Alinha automaticamente o widget às bordas do monitor",
        )

        self.check_keep_within_screen = ToggleSwitch()
        self.check_keep_within_screen.setChecked(True)
        self.check_keep_within_screen.stateChanged.connect(self._on_setting_changed)
        card_sys.add_toggle_row(
            "Manter dentro da tela",
            self.check_keep_within_screen,
            "Impede que o widget saia das bordas do monitor ao mover ou redimensionar",
        )

        self.check_keep_cam_avatar = ToggleSwitch()
        self.check_keep_cam_avatar.stateChanged.connect(self._on_setting_changed)
        card_sys.add_toggle_row(
            "Manter câmera ligada no Avatar",
            self.check_keep_cam_avatar,
            "Troca instantânea com Alt+A (consome mais bateria/USB)",
        )

        self.check_hotkey_focus_only = ToggleSwitch()
        self.check_hotkey_focus_only.stateChanged.connect(self._on_setting_changed)
        card_sys.add_toggle_row(
            "Atalhos apenas no widget focado",
            self.check_hotkey_focus_only,
            "No modo Multi-Câmera, evita afetar todos os widgets juntos",
        )

        self.check_auto_start = ToggleSwitch()
        self.check_auto_start.stateChanged.connect(self._on_setting_changed)
        card_sys.add_toggle_row(
            "Auto-iniciar câmera ao abrir",
            self.check_auto_start,
            "Abre o widget automaticamente ao iniciar o aplicativo",
        )

        self.check_freeze_brb_mode = ToggleSwitch()
        self.check_freeze_brb_mode.stateChanged.connect(self._on_setting_changed)
        card_sys.add_toggle_row(
            "Modo 'Volto já' ao congelar (Alt+P)",
            self.check_freeze_brb_mode,
            "Desfoca o último frame com aviso 'Volto já' em vez de apenas congelar",
        )

        self.freeze_brb_text_input = QLineEdit("Volto já")
        self.freeze_brb_text_input.setPlaceholderText("Volto já")
        self.freeze_brb_text_input.setMaxLength(32)
        self.freeze_brb_text_input.setFixedHeight(34)
        self.freeze_brb_text_input.textChanged.connect(self._on_setting_changed)
        card_sys.add_widget_row("Texto do 'Volto já'", self.freeze_brb_text_input)

        self.check_exclude_capture = ToggleSwitch()
        self.check_exclude_capture.stateChanged.connect(self._on_setting_changed)
        card_sys.add_toggle_row(
            "Ocultar da captura de tela",
            self.check_exclude_capture,
            "Impede que o widget apareça em gravações e compartilhamentos (Windows 10/11)",
        )

        # Card 3: Atualizações (GitHub Releases)
        card_updates = SettingsCard("Atualizações", "download")

        self.check_updates_on_start = ToggleSwitch()
        self.check_updates_on_start.setChecked(True)
        self.check_updates_on_start.stateChanged.connect(self._on_setting_changed)
        card_updates.add_toggle_row(
            "Verificar atualizações ao abrir",
            self.check_updates_on_start,
            "Consulta silenciosamente novas releases no GitHub ao iniciar o app",
        )

        upd_row = QWidget()
        upd_lay = QHBoxLayout(upd_row)
        upd_lay.setContentsMargins(0, 0, 0, 0)
        upd_lay.setSpacing(8)

        self.btn_check_updates = HoverAnimatedButton(
            "Verificar agora",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            text_color=COLORS["text_primary"],
            radius=8,
        )
        self.btn_check_updates.setFixedHeight(34)
        self.btn_check_updates.setIcon(
            get_icon("download", color=COLORS["text_primary"], size=14)
        )
        self.btn_check_updates.setIconSize(QSize(14, 14))
        self.btn_check_updates.clicked.connect(
            lambda: self.check_for_updates(silent=False)
        )

        self.btn_open_release = HoverAnimatedButton(
            "Baixar atualização",
            bg=COLORS["accent"],
            hover_bg=COLORS["accent_hover"],
            pressed_bg=COLORS["accent_pressed"],
            border="#00000000",
            text_color="#FFFFFF",
            radius=8,
        )
        self.btn_open_release.setFixedHeight(34)
        self.btn_open_release.clicked.connect(self._open_release_page)
        self.btn_open_release.hide()

        upd_lay.addWidget(self.btn_check_updates)
        upd_lay.addWidget(self.btn_open_release)
        upd_lay.addStretch()
        card_updates.add_custom_widget(upd_row)

        self.lbl_update_status = QLabel(f"Versão atual: v{APP_VERSION}")
        self.lbl_update_status.setObjectName("FieldHint")
        self.lbl_update_status.setWordWrap(True)
        card_updates.add_custom_widget(self.lbl_update_status)

        return self._wrap_page([card_audio, card_sys, card_updates])

    # ==========================================
    # Palco Lateral de Pré-visualização e CTAs
    # ==========================================

    def _build_preview_stage(self) -> QWidget:
        wrapper = QWidget()
        wrapper.setMinimumWidth(316)
        layout = QVBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        stage_card = QFrame()
        stage_card.setObjectName("PreviewStageCard")
        stage_layout = QVBoxLayout(stage_card)
        stage_layout.setContentsMargins(16, 12, 16, 12)
        stage_layout.setSpacing(8)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        preview_icon = QLabel()
        preview_icon.setPixmap(
            get_svg_pixmap("eye", color=COLORS["accent"], size=16)
        )
        preview_icon.setFixedSize(18, 18)
        title = QLabel("Pré-visualização")
        title.setObjectName("CardTitle")
        self.status_pill = QLabel("● AGUARDANDO")
        self.status_pill.setObjectName("StatusPill")
        top_bar.addWidget(preview_icon)
        top_bar.addWidget(title)
        top_bar.addStretch()
        top_bar.addWidget(self.status_pill)
        stage_layout.addLayout(top_bar)

        self.preview_label = LivePreviewWidget(
            self.PREVIEW_BOX_W, self.PREVIEW_BOX_H
        )
        # Interações diretas no preview vivo (espelham exatamente o widget ativo)
        self.preview_label.wheel_resize.connect(self._preview_adjust_size)
        self.preview_label.wheel_zoom.connect(self._preview_adjust_zoom)
        self.preview_label.stage_resized.connect(self._on_preview_stage_resized)
        self.preview_label.toolbar.resize_requested.connect(self._preview_adjust_size)
        self.preview_label.toolbar.format_toggled.connect(self._preview_cycle_format)
        self.preview_label.toolbar.border_visibility_toggled.connect(
            lambda: self.check_show_border.setChecked(
                not self.check_show_border.isChecked()
            )
        )
        self.preview_label.toolbar.mic_toggled.connect(
            lambda: self.check_mic_muted.setChecked(
                not self.check_mic_muted.isChecked()
            )
        )
        self.preview_label.toolbar.avatar_toggled.connect(self._preview_toggle_avatar)
        self.preview_label.toolbar.border_mode_toggled.connect(
            self._preview_toggle_border_mode
        )
        self.preview_label.toolbar.camera_toggled.connect(self._preview_cycle_camera)

        stage_layout.addWidget(self.preview_label, 1)

        self.preview_specs_label = QLabel("300 × 300 px · 1.0x")
        self.preview_specs_label.setObjectName("ValueBadge")
        self.preview_specs_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        stage_layout.addWidget(
            self.preview_specs_label, alignment=Qt.AlignmentFlag.AlignCenter
        )

        # Seletor rápido de Widget salvo diretamente no painel de pré-visualização
        preview_widget_row = QHBoxLayout()
        preview_widget_row.setContentsMargins(0, 2, 0, 0)
        preview_widget_row.setSpacing(8)
        preview_w_icon = QLabel()
        preview_w_icon.setPixmap(
            get_svg_pixmap("layers", color=COLORS["text_secondary"], size=15)
        )
        preview_w_icon.setFixedSize(16, 16)
        preview_w_icon.setToolTip("Biblioteca de Widgets")
        self.preview_widget_combo = ModernComboBox()
        self.preview_widget_combo.setFixedHeight(32)
        self.preview_widget_combo.setToolTip(
            "Escolher um widget salvo da biblioteca no preview"
        )
        self.preview_widget_combo.activated.connect(
            self._on_preview_widget_combo_activated
        )
        preview_widget_row.addWidget(preview_w_icon)
        preview_widget_row.addWidget(self.preview_widget_combo, 1)
        stage_layout.addLayout(preview_widget_row)

        # Seletor rápido de template de avatar diretamente no painel de pré-visualização
        preview_avatar_row = QHBoxLayout()
        preview_avatar_row.setContentsMargins(0, 0, 0, 0)
        preview_avatar_row.setSpacing(8)
        preview_av_icon = QLabel()
        preview_av_icon.setPixmap(
            get_svg_pixmap("user", color=COLORS["text_secondary"], size=15)
        )
        preview_av_icon.setFixedSize(16, 16)
        preview_av_icon.setToolTip("Template de Avatar")
        self.preview_avatar_combo = ModernComboBox()
        self.preview_avatar_combo.setFixedHeight(32)
        self.preview_avatar_combo.setToolTip("Escolher template de avatar no preview")
        self.preview_avatar_combo.activated.connect(
            self._on_preview_avatar_combo_activated
        )
        preview_avatar_row.addWidget(preview_av_icon)
        preview_avatar_row.addWidget(self.preview_avatar_combo, 1)
        stage_layout.addLayout(preview_avatar_row)

        # Botão Salvar / Atualizar Widget (+ botão discreto Salvar Novo quando modificado)
        widget_save_row = QHBoxLayout()
        widget_save_row.setContentsMargins(0, 0, 0, 0)
        widget_save_row.setSpacing(6)

        self.btn_save_widget = HoverAnimatedButton(
            "Salvar Widget",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border=COLORS["accent"],
            text_color=COLORS["text_primary"],
            hover_text_color="#FFFFFF",
            radius=9,
        )
        self.btn_save_widget.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.btn_save_widget.setIcon(
            get_icon("save", color=COLORS["text_primary"], size=14)
        )
        self.btn_save_widget.setIconSize(QSize(14, 14))
        self.btn_save_widget.setFixedHeight(32)
        self.btn_save_widget.setToolTip(
            "Salvar todas as configurações atuais do preview na Biblioteca de Widgets"
        )
        self.btn_save_widget.clicked.connect(
            self._on_preview_save_or_update_widget_clicked
        )

        self.btn_save_widget_as_new = HoverAnimatedButton(
            "Salvar Novo",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            text_color=COLORS["text_secondary"],
            hover_text_color=COLORS["text_primary"],
            radius=9,
        )
        self.btn_save_widget_as_new.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.btn_save_widget_as_new.setIcon(
            get_icon("plus", color=COLORS["text_secondary"], size=13)
        )
        self.btn_save_widget_as_new.setIconSize(QSize(13, 13))
        self.btn_save_widget_as_new.setFixedHeight(32)
        self.btn_save_widget_as_new.setFixedWidth(108)
        self.btn_save_widget_as_new.setToolTip(
            "Salvar estas alterações como um novo widget sem sobrescrever o atual"
        )
        self.btn_save_widget_as_new.clicked.connect(self.save_current_widget_as_new)
        self.btn_save_widget_as_new.hide()

        widget_save_row.addWidget(self.btn_save_widget, 1)
        widget_save_row.addWidget(self.btn_save_widget_as_new)
        stage_layout.addLayout(widget_save_row)

        hint_label = QLabel(
            "Passe o mouse para testar os controles · Scroll tamanho · Ctrl+Scroll zoom"
        )
        hint_label.setObjectName("FieldHint")
        hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint_label.setWordWrap(True)
        stage_layout.addWidget(hint_label)

        # Barra contextual exibida quando há widgets ativos (permite destravar Click-Through ou fechar)
        self.btn_unlock_click_through = HoverAnimatedButton(
            "Destravar Click-Through (Alt+L)",
            bg="#3B2B12",
            hover_bg="#543D18",
            pressed_bg="#2B1F0D",
            border="#B45309",
            hover_border="#F59E0B",
            text_color="#FDE68A",
            hover_text_color="#FFFFFF",
            radius=9,
        )
        self.btn_unlock_click_through.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.btn_unlock_click_through.setIcon(get_icon("lock", color="#FBBF24", size=14))
        self.btn_unlock_click_through.setIconSize(QSize(14, 14))
        self.btn_unlock_click_through.setFixedHeight(36)
        self.btn_unlock_click_through.clicked.connect(self.unlock_all_click_through)
        self.btn_unlock_click_through.hide()
        stage_layout.addWidget(self.btn_unlock_click_through)

        self.btn_close_pips = HoverAnimatedButton(
            "Fechar Câmera Ativa",
            bg="#2A181D",
            hover_bg=COLORS["danger"],
            pressed_bg="#B91C1C",
            border="#52262E",
            hover_border=COLORS["danger"],
            text_color="#FCA5A5",
            hover_text_color="#FFFFFF",
            radius=9,
        )
        self.btn_close_pips.setStyleSheet("font-size: 12px; font-weight: 600;")
        self.btn_close_pips.setIcon(get_icon("x", color="#FCA5A5", size=14))
        self.btn_close_pips.setIconSize(QSize(14, 14))
        self.btn_close_pips.setFixedHeight(36)
        self.btn_close_pips.clicked.connect(self.close_all_pips)
        self.btn_close_pips.hide()
        stage_layout.addWidget(self.btn_close_pips)

        layout.addWidget(stage_card, 1)

        # Barra de Ações Principais
        actions = QHBoxLayout()
        actions.setSpacing(10)

        self.btn_start = HoverAnimatedButton(
            "Iniciar Câmera",
            bg=COLORS["accent"],
            hover_bg=COLORS["accent_hover"],
            pressed_bg=COLORS["accent_pressed"],
            border="#00000000",
            hover_border="#00000000",
            text_color="#FFFFFF",
            hover_text_color="#FFFFFF",
            radius=10,
        )
        self.btn_start.setStyleSheet("font-size: 14px; font-weight: 600;")
        self.btn_start.setIcon(get_icon("play", color="#FFFFFF", size=16))
        self.btn_start.setIconSize(QSize(16, 16))
        self.btn_start.setFixedHeight(46)
        self.btn_start.clicked.connect(self.start_pip)

        self.btn_reset = HoverAnimatedButton(
            "",
            bg="#2A181D",
            hover_bg=COLORS["danger"],
            pressed_bg="#B91C1C",
            border="#52262E",
            hover_border=COLORS["danger"],
            radius=10,
        )
        self.btn_reset.setIcon(get_icon("trash", color="#FCA5A5", size=18))
        self.btn_reset.setIconSize(QSize(18, 18))
        self.btn_reset.setFixedSize(46, 46)
        self.btn_reset.setToolTip("Resetar todas as configurações")
        self.btn_reset.clicked.connect(self.confirm_reset_settings)

        actions.addWidget(self.btn_start, 1)
        actions.addWidget(self.btn_reset)
        layout.addLayout(actions)

        return wrapper

    def _set_status_pill(self, text: str, color: str):
        key = (text, color)
        if key == self._last_status_pill:
            return
        self._last_status_pill = key
        self.status_pill.setText(text)
        self.status_pill.setStyleSheet(
            f"QLabel#StatusPill {{ background-color: rgba(255, 255, 255, 0.05); "
            f"color: {color}; border: 1px solid rgba(255, 255, 255, 0.08); "
            f"border-radius: 10px; padding: 3px 10px; font-size: 10px; font-weight: 700; }}"
        )

    # ==========================================
    # Atalhos Globais
    # ==========================================

    def init_global_hotkeys(self):
        self.hotkey_manager = HotkeyManager()
        custom_hotkeys = self.all_configs.get("hotkeys", DEFAULT_HOTKEYS)
        self.hotkey_manager.setup_global_hotkeys(custom_hotkeys)
        self.shortcut_manager = self.hotkey_manager.signals
        self._update_hotkey_hints(self.hotkey_manager.get_active_hotkeys())

    def _update_hotkey_hints(self, hotkeys: dict[str, str]):
        """Atualiza visualmente os rótulos de atalhos exibidos no Launcher."""
        def _lbl(action: str, fallback: str) -> str:
            val = hotkeys.get(action, fallback)
            return format_hotkey_display(val) if val else "Desativado"

        border_hk = _lbl("toggle_border_visibility", "alt+b")
        avatar_hk = _lbl("toggle_avatar", "alt+a")
        mic_hk = _lbl("toggle_mic", "alt+m")

        for child in self._row_show_border.findChildren(QLabel):
            if child.objectName() == "FieldHint":
                child.setText(
                    f"Atalho global: {border_hk}"
                    if border_hk != "Desativado"
                    else "Atalho global desativado"
                )
        if hasattr(self, "avatar_shortcut_hint"):
            self.avatar_shortcut_hint.setText(
                f"Atalho global para alternar Câmera ↔ Avatar: {avatar_hk}"
                if avatar_hk != "Desativado"
                else "Atalho global para alternar Câmera ↔ Avatar desativado"
            )
        if hasattr(self, "_row_use_avatar"):
            for child in self._row_use_avatar.findChildren(QLabel):
                if child.objectName() == "FieldHint":
                    child.setText(
                        f"Usa o avatar selecionado no lugar da webcam ({avatar_hk})"
                        if avatar_hk != "Desativado"
                        else "Usa o avatar selecionado no lugar da webcam"
                    )
        for child in self._row_mic_muted.findChildren(QLabel):
            if child.objectName() == "FieldHint":
                child.setText(
                    f"Abre o widget com indicador vermelho ({mic_hk})"
                    if mic_hk != "Desativado"
                    else "Abre o widget com indicador vermelho"
                )
        self._sync_active_pips_ui()

    def open_hotkey_dialog(self):
        current = dict(self.all_configs.get("hotkeys", DEFAULT_HOTKEYS))
        # Desregistra temporariamente os atalhos globais para que o Windows não
        # intercepte as combinações enquanto o usuário grava novos atalhos
        self.hotkey_manager.cleanup()
        dialog = HotkeyDialog(current, self)
        try:
            if dialog.exec():
                new_hotkeys = dialog.get_hotkeys()
                self.config_manager.set_global("hotkeys", new_hotkeys)
                self.config_manager.save_now()
                self.all_configs = self.config_manager.configs
                failed = self.hotkey_manager.setup_global_hotkeys(new_hotkeys)
                self._update_hotkey_hints(new_hotkeys)
                self._sync_live_preview_chrome()
                self._sync_open_pips()
                if failed:
                    failed_text = "\n".join(
                        f"• {format_hotkey_display(hk)} ({act})"
                        for act, hk in failed
                    )
                    ModernMessageDialog.warning(
                        self,
                        "Alguns atalhos não puderam ser registrados",
                        "Os atalhos abaixo podem estar em uso por outro aplicativo:\n\n"
                        f"{failed_text}",
                    )
            else:
                self.hotkey_manager.setup_global_hotkeys(current)
        except Exception:
            self.hotkey_manager.setup_global_hotkeys(current)
            raise

    # ==========================================
    # Carga de Configurações na UI (Sem Duplicação)
    # ==========================================

    def _resolve_avatar_dir(self) -> str:
        """Retorna AVATAR_DIR respeitando tanto monkeypatch em utils.functions quanto patch local."""
        if AVATAR_DIR != _INITIAL_AVATAR_DIR:
            return AVATAR_DIR
        return uf.AVATAR_DIR

    def _resolve_widget_thumb_dir(self) -> str:
        """Retorna WIDGET_THUMB_DIR respeitando monkeypatch em utils.functions ou patch local."""
        if WIDGET_THUMB_DIR != _INITIAL_WIDGET_THUMB_DIR:
            return WIDGET_THUMB_DIR
        return uf.WIDGET_THUMB_DIR

    def _current_avatar_path(self) -> str:
        selected = AvatarManager.get_avatar(self.all_configs, self._selected_avatar_id)
        if selected is not None:
            return selected.get("path", "")
        return str(self.all_configs.get("avatar_path", "") or "").strip()

    def _current_avatar_mode(self) -> str:
        return ui_label_to_avatar_mode(self.avatar_mode_combo.currentText())

    def _current_avatar_effective_mode(self) -> str:
        av_mode = self._current_avatar_mode()
        return av_mode if av_mode in SUPPORTED_MODES else self.mode_combo.currentText()

    def _current_avatar_min_size(self) -> int:
        return min_base_size_for_mode(
            self._current_avatar_effective_mode(), MIN_WIDGET_SIZE
        )

    def _current_avatar_size(self) -> int:
        min_s = self._current_avatar_min_size()
        try:
            return max(
                min_s, min(MAX_WIDGET_SIZE, int(self.avatar_size_input.text()))
            )
        except (ValueError, TypeError):
            return max(min_s, 300)

    def _update_avatar_size_bounds_hint(self):
        min_s = self._current_avatar_min_size()
        self.avatar_size_input.setValidator(QIntValidator(min_s, MAX_WIDGET_SIZE, self))
        if hasattr(self, "_row_avatar_size"):
            for child in self._row_avatar_size.findChildren(QLabel):
                if child.objectName() == "FieldHint":
                    child.setText(f"Entre {min_s} e {MAX_WIDGET_SIZE} px")

    def _current_avatar_border_mode(self) -> str:
        return ui_label_to_border_mode(self.avatar_border_mode_combo.currentText())

    def _current_avatar_bg_mode(self) -> str:
        return ui_label_to_bg_mode(self.avatar_item_bg_mode_combo.currentText())

    def _set_compact_color_value(self, line_edit: QLineEdit, hex_val: str):
        line_edit.setText(hex_val)
        sync_fn = getattr(line_edit, "_sync_swatch", None)
        if callable(sync_fn):
            sync_fn(hex_val)

    def refresh_launcher_ui(self, rescan_devices: bool = True):
        """Atualiza todos os controles do Launcher a partir do ConfigManager."""
        self.all_configs = self.config_manager.configs
        if AvatarManager.sync_configs(
            self.all_configs, avatar_dir=self._resolve_avatar_dir()
        ):
            self.config_manager.request_save()
        if WidgetManager.sync_configs(self.all_configs):
            self.config_manager.request_save()

        with block_signals(
            self.cam_combo,
            self.mode_combo,
            self.size_input,
            self.color_input,
            self.color_2_input,
            self.border_style_combo,
            self.gradient_angle_slider,
            self.check_border_grad_animate,
            self.grad_speed_slider,
            self.border_mode_combo,
            self.audio_idle_color_input,
            self.audio_active_color_input,
            self.check_audio_glow,
            self.check_audio_reactive_pulse,
            self.corner_radius_slider,
            self.check_drop_shadow,
            self.widget_opacity_slider,
            self.ct_opacity_slider,
            self.check_show_mute_badge,
            self.custom_mask_edit,
            self.check_lower_third,
            self.lower_third_title_input,
            self.lower_third_subtitle_input,
            self.lower_third_color_input,
            self.avatar_bg_mode_combo,
            self.avatar_bg_color_input,
            self.avatar_bg_color_2_input,
            self.avatar_bg_image_edit,
            self.video_filter_combo,
            self.brightness_slider,
            self.contrast_slider,
            self.saturation_slider,
            self.vbg_mode_combo,
            self.vbg_engine_combo,
            self.vbg_blur_slider,
            self.vbg_color_input,
            self.vbg_color_2_input,
            self.vbg_image_edit,
            self.vbg_chroma_color_input,
            self.vbg_chroma_tol_slider,
            self.mic_combo,
            self.zoom_slider,
            self.pan_slider,
            self.pan_x_slider,
            self.check_mirror,
            self.rotation_combo,
            self.check_auto_framing,
            self.check_show_border,
            self.border_width_slider,
            self.audio_sensitivity_slider,
            self.audio_threshold_slider,
            self.check_mic_muted,
            self.btn_preview_avatar,
            self.check_use_avatar,
            self.check_sync_avatar_live,
            self.check_multi_cam,
            self.check_hide_toolbar,
            self.check_hide_on_start,
            self.check_minimize_to_tray,
            self.check_snap_edges,
            self.check_keep_within_screen,
            self.check_keep_cam_avatar,
            self.check_hotkey_focus_only,
            self.check_auto_start,
            self.check_freeze_brb_mode,
            self.freeze_brb_text_input,
            self.check_exclude_capture,
            self.check_updates_on_start,
            self.avatar_name_input,
            self.avatar_mode_combo,
            self.avatar_size_input,
            self.avatar_zoom_slider,
            self.avatar_pan_slider,
            self.avatar_pan_x_slider,
            self.check_avatar_mirror,
            self.avatar_border_mode_combo,
            self.avatar_color_input,
            self.avatar_item_bg_mode_combo,
            self.avatar_item_bg_color_input,
            self.avatar_item_bg_color_2_input,
            self.avatar_item_bg_image_edit,
            self.avatar_talking_image_edit,
            self.check_avatar_pngtuber_bounce,
        ):
            if rescan_devices or self.cam_combo.count() == 0:
                self.populate_cameras()

            last_cam = self.all_configs.get("last_camera_name", "")
            if last_cam:
                idx = self.cam_combo.findText(last_cam)
                if idx != -1:
                    self.cam_combo.setCurrentIndex(idx)

            last_mode = self.all_configs.get("last_mode", "Círculo")
            if last_mode in SUPPORTED_MODES:
                self.mode_combo.setCurrentText(last_mode)

            if rescan_devices or self.mic_combo.count() == 0:
                self.populate_mics()

            border_color = self.all_configs.get("border_color", "#5B7CFA")
            self.color_input.setText(border_color)
            self.color_swatches.set_active_color(border_color)

            b_style = str(self.all_configs.get("border_style", BORDER_STYLE_SOLID))
            self.border_style_combo.setCurrentText(
                b_style if b_style in BORDER_STYLES else BORDER_STYLE_SOLID
            )
            self._set_compact_color_value(
                self.color_2_input,
                str(self.all_configs.get("border_color_2", "#A855F7") or "#A855F7"),
            )
            g_angle = max(
                0, min(360, int(self.all_configs.get("border_gradient_angle", 45)))
            )
            self.gradient_angle_slider.setValue(g_angle)
            self.gradient_angle_label.setText(f"{g_angle}°")
            self._preview_grad_angle = float(g_angle)
            self.check_border_grad_animate.setChecked(
                bool(self.all_configs.get("border_gradient_animate", False))
            )
            g_speed = max(
                1, min(10, int(self.all_configs.get("border_gradient_speed", 2)))
            )
            self.grad_speed_slider.setValue(g_speed)
            self.grad_speed_label.setText(f"{g_speed}x")

            self._set_compact_color_value(
                self.audio_idle_color_input,
                str(self.all_configs.get("audio_idle_color", "#2d2d2d") or "#2d2d2d"),
            )
            self._set_compact_color_value(
                self.audio_active_color_input,
                str(
                    self.all_configs.get("audio_active_color", "#2ecc71") or "#2ecc71"
                ),
            )
            self.check_audio_glow.setChecked(
                bool(self.all_configs.get("audio_glow", True))
            )
            self.check_audio_reactive_pulse.setChecked(
                bool(self.all_configs.get("audio_reactive_pulse", False))
            )

            self.check_show_border.setChecked(
                bool(self.all_configs.get("show_border", True))
            )
            bw = int(self.all_configs.get("border_width", 6))
            self.border_width_slider.setValue(bw)
            self.border_width_label.setText(f"{bw}px")

            c_rad = max(0, min(60, int(self.all_configs.get("corner_radius", 25))))
            self.corner_radius_slider.setValue(c_rad)
            self.corner_radius_label.setText(f"{c_rad}px")
            self.check_drop_shadow.setChecked(
                bool(self.all_configs.get("drop_shadow", False))
            )
            w_op = max(30, min(100, int(self.all_configs.get("widget_opacity", 100))))
            self.widget_opacity_slider.setValue(w_op)
            self.widget_opacity_label.setText(f"{w_op}%")
            ct_op = max(
                20, min(100, int(self.all_configs.get("click_through_opacity", 65)))
            )
            self.ct_opacity_slider.setValue(ct_op)
            self.ct_opacity_label.setText(f"{ct_op}%")
            self.check_show_mute_badge.setChecked(
                bool(self.all_configs.get("show_mute_badge", True))
            )
            self._custom_mask_path = str(
                self.all_configs.get("custom_mask_path", "") or ""
            )
            self.custom_mask_edit.setText(
                os.path.basename(self._custom_mask_path)
                if self._custom_mask_path
                else ""
            )
            self.check_lower_third.setChecked(
                bool(self.all_configs.get("lower_third_enabled", False))
            )
            self.lower_third_title_input.setText(
                str(self.all_configs.get("lower_third_title", "") or "")
            )
            self.lower_third_subtitle_input.setText(
                str(self.all_configs.get("lower_third_subtitle", "") or "")
            )
            self._set_compact_color_value(
                self.lower_third_color_input,
                str(self.all_configs.get("lower_third_color", "#0F1117") or "#0F1117"),
            )

            g_bg_mode = str(
                self.all_configs.get("avatar_bg_mode", AVATAR_BG_MODE_TRANSPARENT)
                or AVATAR_BG_MODE_TRANSPARENT
            )
            if g_bg_mode in AVATAR_BG_GLOBAL_UI_OPTIONS:
                self.avatar_bg_mode_combo.setCurrentText(g_bg_mode)
            self._set_compact_color_value(
                self.avatar_bg_color_input,
                str(self.all_configs.get("avatar_bg_color", "#161A24") or "#161A24"),
            )
            self._set_compact_color_value(
                self.avatar_bg_color_2_input,
                str(self.all_configs.get("avatar_bg_color_2", "#5B7CFA") or "#5B7CFA"),
            )
            self._avatar_bg_image_path = str(
                self.all_configs.get("avatar_bg_image", "") or ""
            )
            self.avatar_bg_image_edit.setText(
                os.path.basename(self._avatar_bg_image_path)
                if self._avatar_bg_image_path
                else ""
            )

            v_filter = str(
                self.all_configs.get("video_filter", VIDEO_FILTER_NATURAL)
                or VIDEO_FILTER_NATURAL
            )
            if v_filter in VIDEO_FILTERS:
                self.video_filter_combo.setCurrentText(v_filter)
            v_bright = max(
                -50, min(50, int(self.all_configs.get("video_brightness", 0)))
            )
            self.brightness_slider.setValue(v_bright)
            self.brightness_label.setText(f"{v_bright:+d}" if v_bright != 0 else "0")
            v_cont = max(
                50, min(150, int(self.all_configs.get("video_contrast", 100)))
            )
            self.contrast_slider.setValue(v_cont)
            self.contrast_label.setText(f"{v_cont}%")
            v_sat = max(
                0, min(200, int(self.all_configs.get("video_saturation", 100)))
            )
            self.saturation_slider.setValue(v_sat)
            self.saturation_label.setText(f"{v_sat}%")

            vbg_mode = str(
                self.all_configs.get("virtual_bg_mode", VBG_MODE_NONE) or VBG_MODE_NONE
            )
            if vbg_mode in VIRTUAL_BG_MODES:
                self.vbg_mode_combo.setCurrentText(vbg_mode)
            vbg_eng = str(
                self.all_configs.get("virtual_bg_engine", VBG_ENGINE_AI)
                or VBG_ENGINE_AI
            )
            if vbg_eng in VIRTUAL_BG_ENGINES:
                self.vbg_engine_combo.setCurrentText(vbg_eng)
            vbg_blur = max(5, min(55, int(self.all_configs.get("virtual_bg_blur", 21))))
            self.vbg_blur_slider.setValue(vbg_blur)
            self.vbg_blur_label.setText(str(vbg_blur))
            self._set_compact_color_value(
                self.vbg_color_input,
                str(self.all_configs.get("virtual_bg_color", "#161A24") or "#161A24"),
            )
            self._set_compact_color_value(
                self.vbg_color_2_input,
                str(
                    self.all_configs.get("virtual_bg_color_2", "#5B7CFA") or "#5B7CFA"
                ),
            )
            self._virtual_bg_image_path = str(
                self.all_configs.get("virtual_bg_image", "") or ""
            )
            self.vbg_image_edit.setText(
                os.path.basename(self._virtual_bg_image_path)
                if self._virtual_bg_image_path
                else ""
            )
            self._set_compact_color_value(
                self.vbg_chroma_color_input,
                str(
                    self.all_configs.get("virtual_bg_chroma_color", "#00ff00")
                    or "#00ff00"
                ),
            )
            vbg_tol = max(
                5, min(100, int(self.all_configs.get("virtual_bg_chroma_tolerance", 45)))
            )
            self.vbg_chroma_tol_slider.setValue(vbg_tol)
            self.vbg_chroma_tol_label.setText(f"{vbg_tol}%")

            selected_avatar = AvatarManager.get_selected_avatar(self.all_configs)
            self._selected_avatar_id = (
                selected_avatar["id"] if selected_avatar is not None else ""
            )
            selected_widget = WidgetManager.get_selected_widget(self.all_configs)
            self._selected_widget_id = (
                selected_widget["id"] if selected_widget is not None else ""
            )
            self._loaded_widget_ignore_keys = (
                self._compute_widget_ignore_keys(selected_widget["settings"])
                if selected_widget is not None
                else set()
            )
            avatar_path = (
                selected_avatar["path"]
                if selected_avatar is not None
                else str(self.all_configs.get("avatar_path", "") or "")
            )
            self._load_cached_avatar(avatar_path)

            use_avatar_default = bool(self.all_configs.get("use_avatar", False))
            use_avatar_active = use_avatar_default and bool(
                selected_avatar is not None or avatar_path
            )
            self.btn_preview_avatar.setChecked(use_avatar_active)
            self.check_use_avatar.setChecked(use_avatar_active)
            self.check_sync_avatar_live.setChecked(
                bool(self.all_configs.get("sync_avatar_to_active_widget", True))
            )

            border_mode = self.all_configs.get("border_mode", "Cor Sólida")
            self.border_mode_combo.setCurrentText(border_mode)

            saved_mic_name = self.all_configs.get("mic_device_name", "")
            saved_mic_idx = self.all_configs.get("mic_device", -1)
            mic_combo_idx = (
                self.mic_combo.findText(saved_mic_name) if saved_mic_name else -1
            )
            if mic_combo_idx == -1 and saved_mic_idx != -1:
                mic_combo_idx = self.mic_combo.findData(saved_mic_idx)
            if mic_combo_idx != -1:
                self.mic_combo.setCurrentIndex(mic_combo_idx)

            self.check_mic_muted.setChecked(
                bool(self.all_configs.get("starts_muted", False))
            )
            self.check_multi_cam.setChecked(
                bool(self.all_configs.get("multi_cam_mode", False))
            )
            self.check_hide_toolbar.setChecked(
                bool(self.all_configs.get("hide_toolbar", False))
            )
            self.check_hide_on_start.setChecked(
                bool(self.all_configs.get("hide_launcher_on_start", True))
            )
            self.check_minimize_to_tray.setChecked(
                bool(self.all_configs.get("minimize_to_tray", True))
            )
            self.check_snap_edges.setChecked(
                bool(self.all_configs.get("snap_to_edges", True))
            )
            self.check_keep_within_screen.setChecked(
                bool(self.all_configs.get("keep_within_screen", True))
            )
            self.check_keep_cam_avatar.setChecked(
                bool(self.all_configs.get("keep_camera_on_avatar", False))
            )
            self.check_hotkey_focus_only.setChecked(
                bool(self.all_configs.get("hotkey_focus_only", False))
            )
            self.check_auto_start.setChecked(
                bool(self.all_configs.get("auto_start_camera", False))
            )
            saved_rot = int(self.all_configs.get("camera_rotation", 0))
            rot_idx = self.rotation_combo.findData(
                saved_rot if saved_rot in SUPPORTED_ROTATIONS else 0
            )
            if rot_idx != -1:
                self.rotation_combo.setCurrentIndex(rot_idx)
            self.check_auto_framing.setChecked(
                bool(self.all_configs.get("auto_framing", False))
            )
            self.check_freeze_brb_mode.setChecked(
                bool(self.all_configs.get("freeze_brb_mode", False))
            )
            self.freeze_brb_text_input.setText(
                str(self.all_configs.get("freeze_brb_text", "Volto já") or "Volto já")
            )
            self.check_exclude_capture.setChecked(
                bool(self.all_configs.get("exclude_from_capture", False))
            )
            self.check_updates_on_start.setChecked(
                bool(self.all_configs.get("check_updates_on_start", True))
            )

            audio_sensitivity = float(self.all_configs.get("audio_sensitivity", 2.0))
            sens_slider_val = max(5, min(100, round(audio_sensitivity * 10)))
            self.audio_sensitivity_slider.setValue(sens_slider_val)
            self.audio_sensitivity_label.setText(f"{sens_slider_val / 10:.1f}x")

            threshold = float(self.all_configs.get("audio_threshold", 0.01))
            self.mic_level_threshold = threshold
            thresh_slider_val = max(1, min(100, round(threshold * 1000)))
            self.audio_threshold_slider.setValue(thresh_slider_val)
            self.audio_threshold_label.setText(f"{thresh_slider_val}%")
            self.vu_meter.set_threshold(threshold * 10.0)

            self._populate_avatar_editor_fields(selected_avatar)

        self._refresh_avatar_gallery()
        self._update_avatar_border_controls()
        self._update_avatar_bg_controls()
        self._update_global_avatar_bg_controls()
        self._update_virtual_bg_controls()
        self._update_avatar_size_bounds_hint()
        self.toggle_border_config(border_mode)
        self.apply_mode_preview()
        self.set_sidebar_collapsed(
            bool(self.all_configs.get("sidebar_collapsed", False)), animate=False
        )
        self._refresh_widget_library_ui()
        self._sync_live_preview_chrome()

    # ==========================================
    # População O(N) e Refresh de Hardware
    # ==========================================

    def refresh_devices(self):
        """Re-escaneia câmeras e microfones plugados (hot-plug) sem reiniciar o app."""
        prev_cam = self.cam_combo.currentText()
        prev_mic = self.mic_combo.currentText()

        with block_signals(self.cam_combo, self.mic_combo):
            self.populate_cameras()
            if prev_cam:
                idx = self.cam_combo.findText(prev_cam)
                if idx != -1:
                    self.cam_combo.setCurrentIndex(idx)

            self.populate_mics()
            if prev_mic:
                idx = self.mic_combo.findText(prev_mic)
                if idx != -1:
                    self.mic_combo.setCurrentIndex(idx)

        self.save_current_launcher_settings()
        self.restart_preview()
        self._sync_mic_preview_state()
        self._sync_preview_grad_timer()
        self._sync_preview_avatar_movie()
        if (
            self.check_updates_on_start.isChecked()
            and self._update_worker is None
            and not os.environ.get("PYTEST_CURRENT_TEST")
        ):
            QTimer.singleShot(2500, lambda: self.check_for_updates(silent=True))

    def open_camera_filters(self):
        try:
            cameras = DeviceManager.get_cameras()
            ignored = self.all_configs.get("ignored_cameras", [])
            dialog = FilterDialog("Filtrar Câmeras", cameras, ignored, self)
            if dialog.exec():
                new_ignored = dialog.get_selected_items()
                self.config_manager.set_global("ignored_cameras", new_ignored)
                self.all_configs = self.config_manager.configs
                self.populate_cameras()
                self.save_current_launcher_settings()
                self.config_manager.save_now()
                self.restart_preview()
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao abrir filtros de câmera: %s", e)

    def open_mic_filters(self):
        try:
            mics = DeviceManager.get_microphones()
            ignored = self.all_configs.get("ignored_mics", [])
            dialog = FilterDialog("Filtrar Microfones", mics, ignored, self)
            if dialog.exec():
                new_ignored = dialog.get_selected_items()
                self.config_manager.set_global("ignored_mics", new_ignored)
                self.all_configs = self.config_manager.configs
                self.populate_mics()
                self.save_current_launcher_settings()
                self.config_manager.save_now()
                self._sync_mic_preview_state()
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao abrir filtros de mic: %s", e)

    def populate_cameras(self):
        self.cam_combo.clear()
        try:
            ignored = set(self.all_configs.get("ignored_cameras", []))
            for idx, name in DeviceManager.get_cameras_with_indices():
                if name not in ignored:
                    self.cam_combo.addItem(name, idx)
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao carregar câmeras: %s", e)

    def populate_mics(self):
        self.mic_combo.clear()
        try:
            ignored = set(self.all_configs.get("ignored_mics", []))
            for idx, name in DeviceManager.get_microphones_with_indices():
                if name not in ignored:
                    self.mic_combo.addItem(name, idx)
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao listar microfones: %s", e)
            self.mic_combo.addItem("Erro ao detectar", -1)

    # ==========================================
    # Labels e Atualizações Reativas
    # ==========================================

    def update_zoom_label(self, value):
        self.zoom_label.setText(f"{value / 100:.1f}x")

    def update_pan_label(self, value):
        self.pan_label.setText(
            "Cima" if value < 45 else ("Baixo" if value > 55 else "Centro")
        )

    def update_pan_x_label(self, value):
        self.pan_x_label.setText(
            "Esq." if value < 45 else ("Dir." if value > 55 else "Centro")
        )

    def update_avatar_pan_label(self, value):
        self.avatar_pan_label.setText(
            "Cima" if value < 45 else ("Baixo" if value > 55 else "Centro")
        )

    def update_avatar_pan_x_label(self, value):
        self.avatar_pan_x_label.setText(
            "Esq." if value < 45 else ("Dir." if value > 55 else "Centro")
        )

    def update_audio_sensitivity_label(self, value):
        self.audio_sensitivity_label.setText(f"{value / 10.0:.1f}x")

    def _on_sensitivity_changed(self, value):
        sens = value / 10.0
        if self.mic_preview_analyzer:
            self.mic_preview_analyzer.set_sensitivity(sens)
        SharedAudioManager.set_sensitivity(sens)

    def _on_threshold_changed(self, value):
        self.audio_threshold_label.setText(f"{value}%")
        self.mic_level_threshold = value / 1000.0
        self.vu_meter.set_threshold(self.mic_level_threshold * 10.0)

    def _on_camera_changed(self, _index):
        self.apply_mode_preview()
        self.save_current_launcher_settings()
        self._sync_live_preview_chrome()
        self.restart_preview()

    def _sync_avatar_mode_from_camera_selector(self, mode_text: str) -> bool:
        """
        Quando Modo Avatar está ativo e o avatar possui shape próprio, sincroniza
        o formato escolhido em Dispositivo e Formato para atualizar preview e widget.
        """
        if (
            self.btn_preview_avatar.isChecked()
            and self._selected_avatar_id
            and self._current_avatar_mode() in SUPPORTED_MODES
            and mode_text in SUPPORTED_MODES
            and self._current_avatar_mode() != mode_text
        ):
            min_av = min_base_size_for_mode(mode_text, MIN_WIDGET_SIZE)
            clamped_av_size = max(min_av, self._current_avatar_size())
            with block_signals(self.avatar_mode_combo, self.avatar_size_input):
                self.avatar_mode_combo.setCurrentText(mode_text)
                self.avatar_size_input.setText(str(clamped_av_size))
            self._update_avatar_size_bounds_hint()
            updated = AvatarManager.update_avatar(
                self.all_configs,
                self._selected_avatar_id,
                mode=mode_text,
                size=clamped_av_size,
            )
            if updated is not None and hasattr(self, "avatar_gallery"):
                self.avatar_gallery.update_tile(
                    updated,
                    global_border_color=self.color_input.text().strip() or "#5B7CFA",
                    global_border_mode=self.border_mode_combo.currentText(),
                    global_mode=mode_text,
                )
            return True
        return False

    def _on_mode_activated(self, text: str):
        if self._sync_avatar_mode_from_camera_selector(text):
            self.save_current_launcher_settings()
            self._sync_live_preview_chrome()
            self._push_preview_params()
            self._redraw_preview_now()
            self._sync_open_pips()

    def _on_mode_changed(self, text):
        self._sync_avatar_mode_from_camera_selector(text)
        self.apply_mode_preview()
        self._update_avatar_size_bounds_hint()
        if hasattr(self, "avatar_gallery"):
            self.avatar_gallery.refresh_global_border(
                self.color_input.text().strip() or "#5B7CFA",
                self.border_mode_combo.currentText(),
                global_mode=self.mode_combo.currentText(),
            )
        self.save_current_launcher_settings()
        self._sync_live_preview_chrome()
        self._push_preview_params()
        self._redraw_preview_now()
        self._sync_open_pips()

    def _on_setting_changed(self, *_args):
        self._update_border_style_visibility()
        self.save_current_launcher_settings()
        self._sync_live_preview_chrome()
        self._push_preview_params()
        self._redraw_preview_now()
        self._sync_open_pips()

    def _current_min_size(self) -> int:
        return min_base_size_for_mode(self.mode_combo.currentText(), MIN_WIDGET_SIZE)

    def _update_size_bounds_hint(self):
        min_s = self._current_min_size()
        self.size_input.setValidator(QIntValidator(min_s, MAX_WIDGET_SIZE, self))
        if hasattr(self, "_row_size"):
            for child in self._row_size.findChildren(QLabel):
                if child.objectName() == "FieldHint":
                    child.setText(f"Entre {min_s} e {MAX_WIDGET_SIZE} px")

    def _sync_live_preview_chrome(self):
        """Mantém toolbar de hover e badge de dimensões sincronizados no preview."""
        eff_border_mode = self._get_effective_preview_border_mode()
        self.preview_label.set_hide_toolbar(self.check_hide_toolbar.isChecked())
        self.preview_label.sync_toolbar_states(
            is_mic_muted=self.check_mic_muted.isChecked(),
            use_avatar=self.btn_preview_avatar.isChecked(),
            is_audio_mode=(eff_border_mode == AVATAR_BORDER_MODE_AUDIO),
            show_border=self.check_show_border.isChecked(),
            hotkeys=self.all_configs.get("hotkeys", DEFAULT_HOTKEYS),
        )

        mode = self._get_effective_preview_mode()
        base_size = self._get_effective_preview_size()
        self.preview_label.set_mode(mode)
        w, h = compute_dimensions(base_size, mode)
        zoom_val = (
            self.avatar_zoom_slider.value()
            if self.btn_preview_avatar.isChecked()
            else self.zoom_slider.value()
        )
        _, _, is_clamped = self._get_preview_render_size()
        tags = [f"{w} × {h} px", f"{zoom_val / 100:.1f}x"]
        if is_clamped:
            tags.append("máx. preview")
        if self.check_hide_toolbar.isChecked():
            tags.append("Slim")
        if eff_border_mode == AVATAR_BORDER_MODE_AUDIO:
            tags.append("Mutado" if self.check_mic_muted.isChecked() else "Áudio")
        self.preview_specs_label.setText(" · ".join(tags))

    def _preview_adjust_size(self, delta: int):
        if (
            self.btn_preview_avatar.isChecked()
            and self._cached_avatar_pixmap is not None
            and self._selected_avatar_id
        ):
            min_s = self._current_avatar_min_size()
            curr = self._current_avatar_size()
            new_val = max(min_s, min(MAX_WIDGET_SIZE, curr + delta))
            if new_val != curr:
                self.avatar_size_input.setText(str(new_val))
            return
        min_s = self._current_min_size()
        try:
            curr = int(self.size_input.text())
        except (ValueError, TypeError):
            curr = max(min_s, 300)
        new_val = max(min_s, min(MAX_WIDGET_SIZE, curr + delta))
        if new_val != curr:
            self.size_input.setText(str(new_val))

    def _on_preview_stage_resized(self):
        if not self.isVisible():
            return
        self._sync_live_preview_chrome()
        self._push_preview_params()
        self._redraw_preview_now()

    def _preview_adjust_zoom(self, delta: int):
        slider = (
            self.avatar_zoom_slider
            if self.btn_preview_avatar.isChecked()
            else self.zoom_slider
        )
        slider.setValue(max(100, min(500, slider.value() + delta)))

    def _preview_cycle_format(self):
        if (
            self.btn_preview_avatar.isChecked()
            and self._cached_avatar_pixmap is not None
            and self._current_avatar_mode() in SUPPORTED_MODES
        ):
            curr = self._current_avatar_mode()
            nxt = (SUPPORTED_MODES.index(curr) + 1) % len(SUPPORTED_MODES)
            self.avatar_mode_combo.setCurrentText(SUPPORTED_MODES[nxt])
            return
        curr = self.mode_combo.currentText()
        try:
            nxt = (SUPPORTED_MODES.index(curr) + 1) % len(SUPPORTED_MODES)
        except ValueError:
            nxt = 0
        self.mode_combo.setCurrentText(SUPPORTED_MODES[nxt])

    def _preview_toggle_avatar(self):
        if self._cached_avatar_pixmap is not None:
            self.btn_preview_avatar.setChecked(not self.btn_preview_avatar.isChecked())
            self._on_avatar_preview_toggled(self.btn_preview_avatar.isChecked())
            self._on_setting_changed()

    def _preview_toggle_border_mode(self):
        if (
            self.btn_preview_avatar.isChecked()
            and self._cached_avatar_pixmap is not None
            and self._current_avatar_border_mode()
            in (AVATAR_BORDER_MODE_SOLID, AVATAR_BORDER_MODE_AUDIO)
        ):
            nxt = (
                AVATAR_BORDER_MODE_AUDIO
                if self._current_avatar_border_mode() == AVATAR_BORDER_MODE_SOLID
                else AVATAR_BORDER_MODE_SOLID
            )
            self.avatar_border_mode_combo.setCurrentText(nxt)
            return
        nxt = (
            "Sinalizador de Áudio"
            if self.border_mode_combo.currentText() == "Cor Sólida"
            else "Cor Sólida"
        )
        self.border_mode_combo.setCurrentText(nxt)

    def _preview_cycle_camera(self):
        count = self.cam_combo.count()
        if count > 1:
            self.cam_combo.setCurrentIndex((self.cam_combo.currentIndex() + 1) % count)

    def _sync_avatar_size_from_camera_input(self, val: int):
        if self.btn_preview_avatar.isChecked() and self._selected_avatar_id:
            min_av = self._current_avatar_min_size()
            clamped = max(min_av, min(MAX_WIDGET_SIZE, int(val)))
            with block_signals(self.avatar_size_input):
                self.avatar_size_input.setText(str(clamped))
            AvatarManager.update_avatar(
                self.all_configs, self._selected_avatar_id, size=clamped
            )

    def _on_size_text_changed(self, text: str):
        try:
            val = int(text)
        except ValueError:
            return
        if self._current_min_size() <= val <= MAX_WIDGET_SIZE:
            self._sync_avatar_size_from_camera_input(val)
            self._on_setting_changed()

    def _on_size_editing_finished(self):
        min_s = self._current_min_size()
        try:
            val = int(self.size_input.text())
        except (ValueError, TypeError):
            val = max(min_s, 300)
        clamped = max(min_s, min(MAX_WIDGET_SIZE, val))
        if self.size_input.text() != str(clamped):
            with block_signals(self.size_input):
                self.size_input.setText(str(clamped))
        self._sync_avatar_size_from_camera_input(clamped)
        self._on_setting_changed()

    def _on_avatar_size_text_changed(self, text: str):
        try:
            val = int(text)
        except ValueError:
            return
        if self._current_avatar_min_size() <= val <= MAX_WIDGET_SIZE:
            self._on_avatar_detail_changed()

    def _on_avatar_size_editing_finished(self):
        min_s = self._current_avatar_min_size()
        try:
            val = int(self.avatar_size_input.text())
        except (ValueError, TypeError):
            val = max(min_s, 300)
        clamped = max(min_s, min(MAX_WIDGET_SIZE, val))
        if self.avatar_size_input.text() != str(clamped):
            with block_signals(self.avatar_size_input):
                self.avatar_size_input.setText(str(clamped))
        self._on_avatar_detail_changed()

    def _on_avatar_mode_changed(self, _label: str):
        self._update_avatar_size_bounds_hint()
        min_s = self._current_avatar_min_size()
        curr = self._current_avatar_size()
        if self.avatar_size_input.text() != str(max(min_s, curr)):
            with block_signals(self.avatar_size_input):
                self.avatar_size_input.setText(str(max(min_s, curr)))
        self._on_avatar_detail_changed()

    def _on_color_text_changed(self, text: str):
        stripped = text.strip()
        if len(stripped) in (4, 7) and stripped.startswith("#") and QColor(stripped).isValid():
            self.color_swatches.set_active_color(stripped)
            if hasattr(self, "avatar_gallery"):
                self.avatar_gallery.refresh_global_border(
                    stripped, self.border_mode_combo.currentText()
                )
            self._on_setting_changed()

    def _animate_page_header_fade(self):
        if self._header_fade_anim is not None:
            self._header_fade_anim.stop()
            self._header_fade_anim = None
        self._page_header_widget.setGraphicsEffect(None)

        if not self.isVisible():
            return

        effect = QGraphicsOpacityEffect(self._page_header_widget)
        effect.setOpacity(0.0)
        self._page_header_widget.setGraphicsEffect(effect)

        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(260)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutQuart)
        anim.finished.connect(self._on_header_fade_finished)
        self._header_fade_anim = anim
        anim.start()

    def _on_header_fade_finished(self):
        self._header_fade_anim = None
        self._page_header_widget.setGraphicsEffect(None)

    def _on_page_changed(self, index):
        if hasattr(self, "_avatar_options_group"):
            self._avatar_options_group.finish_immediately()
        if hasattr(self, "_avatar_border_group"):
            self._avatar_border_group.finish_immediately()
        if hasattr(self, "_avatar_bg_group"):
            self._avatar_bg_group.finish_immediately()
        if hasattr(self, "_avatar_pngtuber_group"):
            self._avatar_pngtuber_group.finish_immediately()
        if hasattr(self, "_widget_details_group"):
            self._widget_details_group.finish_immediately()
        if 0 <= index < len(self._page_headers):
            title, subtitle = self._page_headers[index]
            self.page_title_label.setText(title)
            self.page_subtitle_label.setText(subtitle)
            self._animate_page_header_fade()
            self.config_manager.set_global("launcher_page", index)
        self._sync_mic_preview_state()

    def _on_swatch_selected(self, hex_color: str):
        self.color_input.setText(hex_color)
        self.color_swatches.set_active_color(hex_color)
        self.avatar_gallery.refresh_global_border(
            hex_color, self.border_mode_combo.currentText()
        )
        self._on_setting_changed()

    def _on_color_input_edited(self):
        color_txt = self.color_input.text().strip()
        self.color_swatches.set_active_color(color_txt)
        self.avatar_gallery.refresh_global_border(
            color_txt or "#5B7CFA", self.border_mode_combo.currentText()
        )
        self._on_setting_changed()

    # ==========================================
    # Preview de Áudio (Somente Quando Necessário)
    # ==========================================

    def _should_run_mic_preview(self) -> bool:
        if not self.isVisible():
            return False
        on_audio_page = self.pages.currentIndex() == self.PAGE_AUDIO_SYSTEM
        is_audio_mode = (
            self._get_effective_preview_border_mode() == AVATAR_BORDER_MODE_AUDIO
        )
        return on_audio_page or is_audio_mode

    def _sync_mic_preview_state(self):
        if self._should_run_mic_preview():
            self._start_mic_preview()
        else:
            self._stop_mic_preview()

    def _on_mic_combo_changed(self, _index):
        self._stop_mic_preview()
        self._sync_mic_preview_state()

    def _start_mic_preview(self):
        if self.mic_preview_analyzer is not None:
            return
        mic_device = self.mic_combo.currentData()
        if mic_device is None or mic_device == -1:
            return
        try:
            analyzer = AudioAnalyzer(mic_device, blocksize=1024)
            analyzer.set_sensitivity(self.audio_sensitivity_slider.value() / 10.0)
            analyzer.level_changed.connect(self._on_mic_level_changed)
            analyzer.start()
            if analyzer.stream is not None:
                self.mic_preview_analyzer = analyzer
        except Exception as e:  # noqa: BLE001
            logger.debug("Falha no preview de áudio: %s", e)
            self.mic_preview_analyzer = None

    def _stop_mic_preview(self):
        if self.mic_preview_analyzer:
            try:
                self.mic_preview_analyzer.level_changed.disconnect(
                    self._on_mic_level_changed
                )
            except Exception:  # noqa: BLE001, S110
                pass
            self.mic_preview_analyzer.stop()
            self.mic_preview_analyzer = None
        self._current_mic_level = 0.0
        self.vu_meter.set_level(0.0)
        self._set_circle_color("#2d2d2d")

    def _on_mic_level_changed(self, level: float):
        prev_speaking = self._current_mic_level > self.mic_level_threshold
        self._current_mic_level = level
        now_speaking = level > self.mic_level_threshold

        # Escala visual sensível (0..0.10 mapeia para 0..100% no medidor)
        self.vu_meter.set_level(min(1.0, level * 10.0))

        color = "#2ecc71" if now_speaking else "#2d2d2d"
        self._set_circle_color(color)

        if (
            prev_speaking != now_speaking
            and self._get_effective_preview_border_mode() == AVATAR_BORDER_MODE_AUDIO
        ):
            self._redraw_preview_now()

    def _set_circle_color(self, color: str):
        if color == self._last_circle_color:
            return
        self._last_circle_color = color
        self.mic_level_circle.setStyleSheet(
            f"QLabel {{ background-color: {color}; border: none; "
            f"padding: 0px; margin: 0px; border-radius: 6px; }}"
        )

    # ==========================================
    # Controles Visuais (Cor, Avatar, Multi-Cam)
    # ==========================================

    def toggle_border_config(self, mode_text):
        is_solid = mode_text == "Cor Sólida"
        is_audio = mode_text == AVATAR_BORDER_MODE_AUDIO
        self.card_border.set_row_visible(self.border_style_combo, is_solid)
        self.card_border.set_row_visible(self.color_container, is_solid)
        self.card_border.set_row_visible(self.audio_idle_color_container, is_audio)
        self.card_border.set_row_visible(self.audio_active_color_container, is_audio)
        self.card_border.set_row_visible(self.check_audio_glow, is_audio)
        self.card_border.set_row_visible(self.check_audio_reactive_pulse, is_audio)
        self._update_border_style_visibility()
        if hasattr(self, "avatar_gallery"):
            self.avatar_gallery.refresh_global_border(
                self.color_input.text().strip() or "#5B7CFA", mode_text
            )
        self._update_avatar_controls_visibility()
        self._sync_mic_preview_state()

    def _update_border_style_visibility(self, *_args):
        is_solid_mode = self.border_mode_combo.currentText() == "Cor Sólida"
        is_grad = (
            is_solid_mode
            and self.border_style_combo.currentText() == BORDER_STYLE_GRADIENT
        )
        self.card_border.set_row_visible(self.color_2_container, is_grad)
        self.card_border.set_row_visible(self.gradient_angle_container, is_grad)
        self.card_border.set_row_visible(self.check_border_grad_animate, is_grad)
        self.card_border.set_row_visible(
            self.grad_speed_container,
            is_grad and self.check_border_grad_animate.isChecked(),
        )
        self._sync_preview_grad_timer()

    def _update_global_avatar_bg_controls(self):
        mode = self.avatar_bg_mode_combo.currentText()
        show_c1 = mode in (AVATAR_BG_MODE_SOLID, AVATAR_BG_MODE_GRADIENT)
        show_c2 = mode == AVATAR_BG_MODE_GRADIENT
        show_img = mode == AVATAR_BG_MODE_IMAGE
        self.card_avatar_bg_global.set_row_visible(
            self.avatar_bg_color_container, show_c1
        )
        self.card_avatar_bg_global.set_row_visible(
            self.avatar_bg_color_2_container, show_c2
        )
        self.card_avatar_bg_global.set_row_visible(
            self.avatar_bg_image_container, show_img
        )

    def _on_global_avatar_bg_changed(self, *_args):
        self._update_global_avatar_bg_controls()
        if hasattr(self, "avatar_gallery"):
            self.avatar_gallery.refresh_global_border(
                self.color_input.text().strip() or "#5B7CFA",
                self.border_mode_combo.currentText(),
                global_bg_mode=self.avatar_bg_mode_combo.currentText(),
                global_bg_color=self.avatar_bg_color_input.text().strip() or "#161A24",
                global_bg_color_2=self.avatar_bg_color_2_input.text().strip()
                or "#5B7CFA",
                global_bg_image=self._avatar_bg_image_path,
            )
        self._on_setting_changed()

    def choose_global_avatar_bg_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher Imagem de Fundo dos Avatares",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if not file_path:
            return
        copied = AvatarManager.import_background_image(file_path)
        if not copied:
            return
        self._avatar_bg_image_path = copied
        self.avatar_bg_image_edit.setText(os.path.basename(copied))
        self._cached_bg_path = ""
        self._on_global_avatar_bg_changed()

    def clear_global_avatar_bg_image(self):
        if not self._avatar_bg_image_path:
            return
        self._avatar_bg_image_path = ""
        self.avatar_bg_image_edit.setText("")
        self._cached_bg_path = ""
        self._on_global_avatar_bg_changed()

    def apply_appearance_preset(self, preset_name: str):
        """Aplica um preset de estilo completo (1 clique) na aba Aparência."""
        preset = APPEARANCE_PRESETS.get(preset_name)
        if not preset:
            return
        with block_signals(
            self.border_mode_combo,
            self.check_show_border,
            self.border_style_combo,
            self.color_input,
            self.color_2_input,
            self.gradient_angle_slider,
            self.audio_idle_color_input,
            self.audio_active_color_input,
            self.check_audio_glow,
            self.border_width_slider,
            self.corner_radius_slider,
            self.check_drop_shadow,
            self.widget_opacity_slider,
            self.check_show_mute_badge,
        ):
            if "border_mode" in preset:
                self.border_mode_combo.setCurrentText(preset["border_mode"])
            if "show_border" in preset:
                self.check_show_border.setChecked(bool(preset["show_border"]))
            if "border_style" in preset:
                self.border_style_combo.setCurrentText(preset["border_style"])
            if "border_color" in preset:
                self.color_input.setText(preset["border_color"])
                self.color_swatches.set_active_color(preset["border_color"])
            if "border_color_2" in preset:
                self._set_compact_color_value(
                    self.color_2_input, preset["border_color_2"]
                )
            if "border_gradient_angle" in preset:
                ang = int(preset["border_gradient_angle"])
                self.gradient_angle_slider.setValue(ang)
                self.gradient_angle_label.setText(f"{ang}°")
            if "audio_idle_color" in preset:
                self._set_compact_color_value(
                    self.audio_idle_color_input, preset["audio_idle_color"]
                )
            if "audio_active_color" in preset:
                self._set_compact_color_value(
                    self.audio_active_color_input, preset["audio_active_color"]
                )
            if "audio_glow" in preset:
                self.check_audio_glow.setChecked(bool(preset["audio_glow"]))
            if "border_width" in preset:
                bw = int(preset["border_width"])
                self.border_width_slider.setValue(bw)
                self.border_width_label.setText(f"{bw}px")
            if "corner_radius" in preset:
                cr = int(preset["corner_radius"])
                self.corner_radius_slider.setValue(cr)
                self.corner_radius_label.setText(f"{cr}px")
            if "drop_shadow" in preset:
                self.check_drop_shadow.setChecked(bool(preset["drop_shadow"]))
            if "widget_opacity" in preset:
                op = int(preset["widget_opacity"])
                self.widget_opacity_slider.setValue(op)
                self.widget_opacity_label.setText(f"{op}%")
            if "show_mute_badge" in preset:
                self.check_show_mute_badge.setChecked(bool(preset["show_mute_badge"]))

        self.toggle_border_config(self.border_mode_combo.currentText())
        self._on_setting_changed()

    def _reset_image_adjustments(self):
        """Restaura filtro, brilho, contraste e saturação para o padrão."""
        with block_signals(
            self.video_filter_combo,
            self.brightness_slider,
            self.contrast_slider,
            self.saturation_slider,
        ):
            self.video_filter_combo.setCurrentText(VIDEO_FILTER_NATURAL)
            self.brightness_slider.setValue(0)
            self.contrast_slider.setValue(100)
            self.saturation_slider.setValue(100)
        self.brightness_label.setText("0")
        self.contrast_label.setText("100%")
        self.saturation_label.setText("100%")
        self._on_setting_changed()

    def _update_virtual_bg_controls(self):
        mode = self.vbg_mode_combo.currentText()
        active = mode != VBG_MODE_NONE
        is_chroma = active and self.vbg_engine_combo.currentText() == VBG_ENGINE_CHROMA
        self.card_virtual_bg.set_row_visible(self.vbg_engine_combo, active)
        self.card_virtual_bg.set_row_visible(
            self.vbg_blur_container, mode == VBG_MODE_BLUR
        )
        self.card_virtual_bg.set_row_visible(
            self.vbg_color_container, mode in (VBG_MODE_SOLID, VBG_MODE_GRADIENT)
        )
        self.card_virtual_bg.set_row_visible(
            self.vbg_color_2_container, mode == VBG_MODE_GRADIENT
        )
        self.card_virtual_bg.set_row_visible(
            self.vbg_image_container, mode == VBG_MODE_IMAGE
        )
        self.card_virtual_bg.set_row_visible(self.vbg_chroma_color_container, is_chroma)
        self.card_virtual_bg.set_row_visible(self.vbg_chroma_tol_container, is_chroma)

    def _on_virtual_bg_changed(self, *_args):
        self._update_virtual_bg_controls()
        self._on_setting_changed()

    def choose_virtual_bg_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher Imagem de Fundo Virtual",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if not file_path:
            return
        copied = AvatarManager.import_background_image(file_path)
        if not copied:
            return
        self._virtual_bg_image_path = copied
        self.vbg_image_edit.setText(os.path.basename(copied))
        self._on_setting_changed()

    def clear_virtual_bg_image(self):
        if not self._virtual_bg_image_path:
            return
        self._virtual_bg_image_path = ""
        self.vbg_image_edit.setText("")
        self._on_setting_changed()

    def choose_custom_mask_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher Máscara PNG Personalizada",
            "",
            "Masks (*.png *.webp)",
        )
        if not file_path:
            return
        copied = AvatarManager.import_custom_mask(file_path)
        if not copied:
            return
        self._custom_mask_path = copied
        self.custom_mask_edit.setText(os.path.basename(copied))
        self._on_setting_changed()

    def clear_custom_mask_image(self):
        if not self._custom_mask_path:
            return
        self._custom_mask_path = ""
        self._cached_mask_path = ""
        self._cached_mask_pixmap = None
        self.custom_mask_edit.setText("")
        self._on_setting_changed()

    def choose_avatar_talking_image(self):
        if not self._selected_avatar_id:
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher Imagem ao Falar (PNGTuber)",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.gif)",
        )
        if not file_path:
            return
        copied = AvatarManager.import_talking_image(
            self.all_configs,
            self._selected_avatar_id,
            file_path,
            avatar_dir=self._resolve_avatar_dir(),
        )
        if not copied:
            return
        self._avatar_talking_path = copied
        self.avatar_talking_image_edit.setText(os.path.basename(copied))
        self._on_avatar_detail_changed()

    def clear_avatar_talking_image(self):
        if not self._avatar_talking_path:
            return
        self._avatar_talking_path = ""
        self.avatar_talking_image_edit.setText("")
        self._on_avatar_detail_changed()

    def _effective_preview_custom_mask(self) -> QPixmap | None:
        if not self._custom_mask_path:
            return None
        if self._custom_mask_path != self._cached_mask_path:
            self._cached_mask_path = self._custom_mask_path
            if os.path.isfile(self._custom_mask_path):
                loaded = QPixmap(self._custom_mask_path)
                self._cached_mask_pixmap = loaded if not loaded.isNull() else None
            else:
                self._cached_mask_pixmap = None
        return self._cached_mask_pixmap

    def _effective_preview_grad_angle(self) -> int:
        if (
            self.check_border_grad_animate.isChecked()
            and self._get_effective_preview_border_style() == BORDER_STYLE_GRADIENT
        ):
            return int(self._preview_grad_angle) % 360
        return int(self.gradient_angle_slider.value()) % 360

    def _sync_preview_grad_timer(self):
        should_run = (
            self.isVisible()
            and self.check_show_border.isChecked()
            and self._get_effective_preview_border_style() == BORDER_STYLE_GRADIENT
            and self.check_border_grad_animate.isChecked()
        )
        if should_run:
            if not self._preview_grad_timer.isActive():
                self._preview_grad_timer.start()
        elif self._preview_grad_timer.isActive():
            self._preview_grad_timer.stop()

    def _on_preview_grad_tick(self):
        if not self.isVisible():
            self._preview_grad_timer.stop()
            return
        self._preview_grad_angle = (
            self._preview_grad_angle + self.grad_speed_slider.value() * 2.0
        ) % 360.0
        self._redraw_preview_now()

    def check_for_updates(self, silent: bool = False):
        """Inicia verificação assíncrona de novas releases no GitHub."""
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        if not silent:
            self.lbl_update_status.setText("Verificando atualizações...")
            self.btn_check_updates.setEnabled(False)
        worker = UpdateCheckerWorker(current_version=APP_VERSION, parent=self)
        worker.update_available.connect(self._on_update_available)
        worker.check_finished.connect(
            lambda has_upd, msg, s=silent: self._on_update_check_finished(
                has_upd, msg, s
            )
        )
        self._update_worker = worker
        worker.start()

    def _on_update_available(self, latest_version: str, release_url: str, _notes: str):
        self._latest_release_url = release_url
        self.lbl_update_status.setText(
            f"Nova versão disponível: {latest_version} (atual: v{APP_VERSION})"
        )
        self.btn_open_release.show()

    def _on_update_check_finished(self, has_update: bool, message: str, silent: bool):
        self.btn_check_updates.setEnabled(True)
        if not has_update and not silent:
            self.lbl_update_status.setText(message)

    def _open_release_page(self):
        if self._latest_release_url:
            QDesktopServices.openUrl(QUrl(self._latest_release_url))

    def _cancel_framing_reset_anim(self):
        if self._framing_reset_anim is not None:
            self._framing_reset_anim.stop()
            self._framing_reset_anim = None
        self.zoom_slider.set_visual_value(None)
        self.pan_slider.set_visual_value(None)
        self.pan_x_slider.set_visual_value(None)

    def _on_framing_reset_tick(self, progress: float):
        z0, y0, x0 = self._framing_reset_start
        t = float(progress)
        zf = z0 + (100.0 - z0) * t
        yf = y0 + (50.0 - y0) * t
        xf = x0 + (50.0 - x0) * t

        zi, yi, xi = round(zf), round(yf), round(xf)
        with block_signals(self.zoom_slider, self.pan_slider, self.pan_x_slider):
            self.zoom_slider.setValue(zi)
            self.pan_slider.setValue(yi)
            self.pan_x_slider.setValue(xi)

        # Renderização sub-pixel nos sliders (60 FPS contínuo sem degraus inteiros)
        self.zoom_slider.set_visual_value(zf)
        self.pan_slider.set_visual_value(yf)
        self.pan_x_slider.set_visual_value(xf)

        self.update_zoom_label(zi)
        self.update_pan_label(yi)
        self.update_pan_x_label(xi)
        self._push_preview_params()
        self._sync_live_preview_chrome()

        if self.active_pips:
            cam_idx = self.cam_combo.currentData()
            payload = {
                "target_cam_index": cam_idx,
                "zoom": zi,
                "pan_y": yi,
                "pan_x": xi,
            }
            for pip in list(self.active_pips):
                try:
                    pip.apply_live_settings(payload)
                except RuntimeError:
                    pass

    def _on_framing_reset_finished(self):
        self._framing_reset_anim = None
        self.zoom_slider.set_visual_value(None)
        self.pan_slider.set_visual_value(None)
        self.pan_x_slider.set_visual_value(None)
        with block_signals(self.zoom_slider, self.pan_slider, self.pan_x_slider):
            self.zoom_slider.setValue(100)
            self.pan_slider.setValue(50)
            self.pan_x_slider.setValue(50)
        self.update_zoom_label(100)
        self.update_pan_label(50)
        self.update_pan_x_label(50)
        self._on_setting_changed()

    def _reset_framing(self):
        """
        Reverte suavemente Zoom (1.0x), Alinhamento Y (Centro) e Alinhamento X (Centro)
        com interpolação sub-pixel única (420ms OutQuart), sem re-parsing de QSS por tick.
        """
        self._cancel_framing_reset_anim()

        start = (
            self.zoom_slider.value(),
            self.pan_slider.value(),
            self.pan_x_slider.value(),
        )
        if start == (100, 50, 50):
            return

        if not self.isVisible():
            with block_signals(self.zoom_slider, self.pan_slider, self.pan_x_slider):
                self.zoom_slider.setValue(100)
                self.pan_slider.setValue(50)
                self.pan_x_slider.setValue(50)
            self.update_zoom_label(100)
            self.update_pan_label(50)
            self.update_pan_x_label(50)
            self._on_setting_changed()
            return

        self._framing_reset_start = start
        anim = QVariantAnimation(self)
        anim.setDuration(420)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutQuart)
        anim.valueChanged.connect(self._on_framing_reset_tick)
        anim.finished.connect(self._on_framing_reset_finished)
        self._framing_reset_anim = anim
        anim.start()

    def _cancel_avatar_framing_reset_anim(self):
        if self._avatar_framing_reset_anim is not None:
            self._avatar_framing_reset_anim.stop()
            self._avatar_framing_reset_anim = None
        self.avatar_zoom_slider.set_visual_value(None)
        self.avatar_pan_slider.set_visual_value(None)
        self.avatar_pan_x_slider.set_visual_value(None)

    def _on_avatar_framing_reset_tick(self, progress: float):
        z0, y0, x0 = self._avatar_framing_reset_start
        t = float(progress)
        zf = z0 + (100.0 - z0) * t
        yf = y0 + (50.0 - y0) * t
        xf = x0 + (50.0 - x0) * t

        zi, yi, xi = round(zf), round(yf), round(xf)
        with block_signals(
            self.avatar_zoom_slider, self.avatar_pan_slider, self.avatar_pan_x_slider
        ):
            self.avatar_zoom_slider.setValue(zi)
            self.avatar_pan_slider.setValue(yi)
            self.avatar_pan_x_slider.setValue(xi)

        self.avatar_zoom_slider.set_visual_value(zf)
        self.avatar_pan_slider.set_visual_value(yf)
        self.avatar_pan_x_slider.set_visual_value(xf)

        self.avatar_zoom_label.setText(f"{zi / 100:.1f}x")
        self.update_avatar_pan_label(yi)
        self.update_avatar_pan_x_label(xi)
        self._sync_live_preview_chrome()
        self._redraw_preview_now()

        if self.active_pips and self.check_sync_avatar_live.isChecked():
            payload = {
                "avatar_zoom": zi,
                "avatar_pan_y": yi,
                "avatar_pan_x": xi,
            }
            for pip in list(self.active_pips):
                try:
                    pip.apply_live_settings(payload)
                except RuntimeError:
                    pass

    def _on_avatar_framing_reset_finished(self):
        self._avatar_framing_reset_anim = None
        self.avatar_zoom_slider.set_visual_value(None)
        self.avatar_pan_slider.set_visual_value(None)
        self.avatar_pan_x_slider.set_visual_value(None)
        with block_signals(
            self.avatar_zoom_slider,
            self.avatar_pan_slider,
            self.avatar_pan_x_slider,
            self.check_avatar_mirror,
        ):
            self.avatar_zoom_slider.setValue(100)
            self.avatar_pan_slider.setValue(50)
            self.avatar_pan_x_slider.setValue(50)
            self.check_avatar_mirror.setChecked(False)
        self.avatar_zoom_label.setText("1.0x")
        self.update_avatar_pan_label(50)
        self.update_avatar_pan_x_label(50)
        self._on_avatar_detail_changed()

    def _reset_avatar_framing(self):
        """
        Reverte suavemente Zoom (1.0x), Alinhamento Y (Centro), Alinhamento X (Centro)
        e Espelhamento do Avatar com interpolação sub-pixel única (420ms OutQuart).
        """
        self._cancel_avatar_framing_reset_anim()

        start = (
            self.avatar_zoom_slider.value(),
            self.avatar_pan_slider.value(),
            self.avatar_pan_x_slider.value(),
        )
        mirror_on = self.check_avatar_mirror.isChecked()
        if start == (100, 50, 50) and not mirror_on:
            return

        if not self.isVisible() or start == (100, 50, 50):
            with block_signals(
                self.avatar_zoom_slider,
                self.avatar_pan_slider,
                self.avatar_pan_x_slider,
                self.check_avatar_mirror,
            ):
                self.avatar_zoom_slider.setValue(100)
                self.avatar_pan_slider.setValue(50)
                self.avatar_pan_x_slider.setValue(50)
                self.check_avatar_mirror.setChecked(False)
            self.avatar_zoom_label.setText("1.0x")
            self.update_avatar_pan_label(50)
            self.update_avatar_pan_x_label(50)
            self._on_avatar_detail_changed()
            return

        if mirror_on:
            with block_signals(self.check_avatar_mirror):
                self.check_avatar_mirror.setChecked(False)

        self._avatar_framing_reset_start = start
        anim = QVariantAnimation(self)
        anim.setDuration(420)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutQuart)
        anim.valueChanged.connect(self._on_avatar_framing_reset_tick)
        anim.finished.connect(self._on_avatar_framing_reset_finished)
        self._avatar_framing_reset_anim = anim
        anim.start()

    # ==========================================
    # Biblioteca e Editor Individual de Avatares
    # ==========================================

    def _populate_avatar_editor_fields(self, avatar: dict | None):
        """Preenche os campos do editor individual (caller deve bloquear sinais)."""
        if avatar is not None:
            name = avatar.get("name", "")
            av_mode = avatar.get("mode", AVATAR_MODE_DEFAULT)
            av_size = int(avatar.get("size", 300))
            av_zoom = int(avatar.get("zoom", 100))
            av_pan_y = int(avatar.get("pan_y", 50))
            av_pan_x = int(avatar.get("pan_x", 50))
            av_mirror = bool(avatar.get("mirror", False))
            av_b_mode = avatar.get("border_mode", AVATAR_BORDER_MODE_DEFAULT)
            av_b_color = (
                avatar.get("border_color", "")
                or self.color_input.text().strip()
                or "#5B7CFA"
            )
            av_bg_mode = avatar.get("bg_mode", AVATAR_BG_MODE_DEFAULT)
            av_bg_c1 = (
                avatar.get("bg_color", "")
                or self.avatar_bg_color_input.text().strip()
                or "#161A24"
            )
            av_bg_c2 = (
                avatar.get("bg_color_2", "")
                or self.avatar_bg_color_2_input.text().strip()
                or "#5B7CFA"
            )
            av_bg_img = avatar.get("bg_image", "")
            av_talking = avatar.get("talking_path", "")
            av_bounce = bool(avatar.get("pngtuber_bounce", True))
        else:
            name = ""
            av_mode = str(self.all_configs.get("avatar_mode", "") or "")
            av_size = int(self.all_configs.get("avatar_size", 300))
            av_zoom = int(self.all_configs.get("avatar_zoom", 100))
            av_pan_y = int(self.all_configs.get("avatar_pan_y", 50))
            av_pan_x = int(self.all_configs.get("avatar_pan_x", 50))
            av_mirror = bool(self.all_configs.get("avatar_mirror", False))
            av_b_mode = str(self.all_configs.get("avatar_border_mode", "") or "")
            av_b_color = (
                str(self.all_configs.get("avatar_border_color", "") or "")
                or self.color_input.text().strip()
                or "#5B7CFA"
            )
            av_bg_mode = str(self.all_configs.get("avatar_item_bg_mode", "") or "")
            av_bg_c1 = (
                str(self.all_configs.get("avatar_item_bg_color", "") or "")
                or self.avatar_bg_color_input.text().strip()
                or "#161A24"
            )
            av_bg_c2 = (
                str(self.all_configs.get("avatar_item_bg_color_2", "") or "")
                or self.avatar_bg_color_2_input.text().strip()
                or "#5B7CFA"
            )
            av_bg_img = str(self.all_configs.get("avatar_item_bg_image", "") or "")
            av_talking = str(self.all_configs.get("avatar_talking_path", "") or "")
            av_bounce = bool(self.all_configs.get("avatar_pngtuber_bounce", True))

        self.avatar_name_input.setText(name)
        self.avatar_mode_combo.setCurrentText(avatar_mode_to_ui_label(av_mode))
        eff_mode = av_mode if av_mode in SUPPORTED_MODES else self.mode_combo.currentText()
        min_av = min_base_size_for_mode(eff_mode, MIN_WIDGET_SIZE)
        clamped_av_size = max(min_av, min(MAX_WIDGET_SIZE, av_size))
        self.avatar_size_input.setText(str(clamped_av_size))
        self.avatar_zoom_slider.setValue(av_zoom)
        self.avatar_pan_slider.setValue(av_pan_y)
        self.avatar_pan_x_slider.setValue(av_pan_x)
        self.check_avatar_mirror.setChecked(av_mirror)
        self.avatar_zoom_label.setText(f"{av_zoom / 100:.1f}x")
        self.update_avatar_pan_label(av_pan_y)
        self.update_avatar_pan_x_label(av_pan_x)
        self.avatar_border_mode_combo.setCurrentText(
            border_mode_to_ui_label(av_b_mode)
        )
        self.avatar_color_input.setText(av_b_color)
        self.avatar_color_swatches.set_active_color(av_b_color)
        self.avatar_item_bg_mode_combo.setCurrentText(bg_mode_to_ui_label(av_bg_mode))
        self._set_compact_color_value(self.avatar_item_bg_color_input, av_bg_c1)
        self._set_compact_color_value(self.avatar_item_bg_color_2_input, av_bg_c2)
        self._avatar_item_bg_image_path = av_bg_img
        self.avatar_item_bg_image_edit.setText(
            os.path.basename(av_bg_img) if av_bg_img else ""
        )
        self._avatar_talking_path = av_talking
        self.avatar_talking_image_edit.setText(
            os.path.basename(av_talking) if av_talking else ""
        )
        self.check_avatar_pngtuber_bounce.setChecked(av_bounce)

    def _sync_preview_avatar_combo(self):
        if not hasattr(self, "preview_avatar_combo"):
            return
        avatars = AvatarManager.get_avatars(self.all_configs)
        combo = self.preview_avatar_combo
        with block_signals(combo):
            if not avatars:
                if combo.count() != 1 or combo.itemData(0) != "":
                    combo.clear()
                    combo.addItem("Nenhum avatar salvo", "")
                combo.setCurrentIndex(0)
                combo.setEnabled(False)
                return

            combo.setEnabled(True)
            desired_ids = [av["id"] for av in avatars]
            current_ids = [combo.itemData(i) for i in range(combo.count())]
            if current_ids == desired_ids:
                # Atualiza apenas rótulos alterados sem limpar o modelo (evita bugar o popup aberto)
                for idx, av in enumerate(avatars):
                    name = av.get("name", "Avatar")
                    if combo.itemText(idx) != name:
                        combo.setItemText(idx, name)
            else:
                combo.clear()
                for av in avatars:
                    combo.addItem(av.get("name", "Avatar"), av["id"])

            selected_idx = 0
            for idx, av_id in enumerate(desired_ids):
                if av_id == self._selected_avatar_id:
                    selected_idx = idx
                    break
            if combo.currentIndex() != selected_idx:
                combo.setCurrentIndex(selected_idx)

    def _on_preview_avatar_combo_activated(self, index: int):
        avatar_id = self.preview_avatar_combo.itemData(index)
        if avatar_id:
            self._on_avatar_selected(str(avatar_id))

    def _refresh_avatar_gallery(self):
        avatars = AvatarManager.get_avatars(self.all_configs)
        self.avatar_gallery.set_avatars(
            avatars,
            self._selected_avatar_id,
            global_border_color=self.color_input.text().strip() or "#5B7CFA",
            global_border_mode=self.border_mode_combo.currentText(),
            global_mode=self.mode_combo.currentText(),
            global_bg_mode=self.avatar_bg_mode_combo.currentText(),
            global_bg_color=self.avatar_bg_color_input.text().strip() or "#161A24",
            global_bg_color_2=self.avatar_bg_color_2_input.text().strip() or "#5B7CFA",
            global_bg_image=self._avatar_bg_image_path,
        )
        self._sync_preview_avatar_combo()

    def _update_avatar_bg_controls(self):
        bg_mode = self._current_avatar_bg_mode()
        show_c1 = bg_mode in (AVATAR_BG_MODE_SOLID, AVATAR_BG_MODE_GRADIENT)
        show_c2 = bg_mode == AVATAR_BG_MODE_GRADIENT
        show_img = bg_mode == AVATAR_BG_MODE_IMAGE
        self._avatar_bg_group.set_row_visible(
            self.avatar_item_bg_color_container, show_c1
        )
        self._avatar_bg_group.set_row_visible(
            self.avatar_item_bg_color_2_container, show_c2
        )
        self._avatar_bg_group.set_row_visible(
            self.avatar_item_bg_image_container, show_img
        )
        if bg_mode == AVATAR_BG_MODE_DEFAULT:
            self.avatar_item_bg_hint.setText(
                "Herda o fundo padrão da aba Aparência (útil para PNG/WebP transparentes)."
            )
        elif bg_mode == AVATAR_BG_MODE_TRANSPARENT:
            self.avatar_item_bg_hint.setText(
                "Mantém áreas transparentes deste avatar vazadas sobre a tela."
            )
        elif bg_mode == AVATAR_BG_MODE_SOLID:
            self.avatar_item_bg_hint.setText(
                "Preenche áreas transparentes deste avatar com uma cor sólida exclusiva."
            )
        elif bg_mode == AVATAR_BG_MODE_GRADIENT:
            self.avatar_item_bg_hint.setText(
                "Preenche áreas transparentes deste avatar com gradiente exclusivo."
            )
        else:
            self.avatar_item_bg_hint.setText(
                "Usa uma imagem exclusiva atrás das áreas transparentes deste avatar."
            )

    def _on_avatar_bg_mode_changed(self, _label: str):
        self._update_avatar_bg_controls()
        self._on_avatar_detail_changed()

    def choose_avatar_item_bg_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher Imagem de Fundo deste Avatar",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if not file_path:
            return
        copied = AvatarManager.import_background_image(file_path)
        if not copied:
            return
        self._avatar_item_bg_image_path = copied
        self.avatar_item_bg_image_edit.setText(os.path.basename(copied))
        self._cached_bg_path = ""
        self._on_avatar_detail_changed()

    def clear_avatar_item_bg_image(self):
        if not self._avatar_item_bg_image_path:
            return
        self._avatar_item_bg_image_path = ""
        self.avatar_item_bg_image_edit.setText("")
        self._cached_bg_path = ""
        self._on_avatar_detail_changed()

    def _update_avatar_border_controls(self):
        av_mode = self._current_avatar_border_mode()
        is_solid = av_mode == AVATAR_BORDER_MODE_SOLID
        self._avatar_border_group.set_row_visible(
            self.avatar_color_container, is_solid
        )
        if av_mode == AVATAR_BORDER_MODE_AUDIO:
            self.avatar_border_hint.setText(
                "Acende em verde ao falar e vermelho quando mutado neste avatar."
            )
        elif is_solid:
            self.avatar_border_hint.setText(
                "Usa uma cor fixa exclusiva quando este avatar estiver ativo."
            )
        else:
            self.avatar_border_hint.setText(
                "Herda o modo e a cor configurados na aba Aparência."
            )

    def _on_sync_avatar_live_toggled(self, *_args):
        self.save_current_launcher_settings()

    def _on_use_avatar_switch_toggled(self, checked: bool):
        with block_signals(self.btn_preview_avatar):
            self.btn_preview_avatar.setChecked(bool(checked))
        self._on_avatar_preview_toggled(checked)
        self._on_setting_changed()

    def _on_avatar_preview_toggled(self, checked):
        with block_signals(self.check_use_avatar):
            self.check_use_avatar.setChecked(bool(checked))
        self._update_avatar_controls_visibility(animate=True)
        if self._cached_avatar_pixmap is not None:
            self.preview_label.start_crossfade()
        if self.preview_worker is not None:
            use_av = self.btn_preview_avatar.isChecked() and bool(
                self._cached_avatar_pixmap
            )
            self.preview_worker.set_paused(use_av, release_device=False)
        self._sync_mic_preview_state()
        self._redraw_preview_now()

    def _update_avatar_controls_visibility(self, animate: bool = False):
        has_avatar = bool(
            self._selected_avatar_id
            and AvatarManager.get_avatar(self.all_configs, self._selected_avatar_id)
        )
        do_anim = animate and self.card_avatar.isVisible()
        self._avatar_options_group.set_enabled_animated(has_avatar, animate=do_anim)
        self._avatar_border_group.set_enabled_animated(has_avatar, animate=do_anim)
        self._avatar_bg_group.set_enabled_animated(has_avatar, animate=do_anim)
        self._avatar_pngtuber_group.set_enabled_animated(has_avatar, animate=do_anim)
        self.btn_remove_avatar.setEnabled(has_avatar)
        self.btn_preview_avatar.setEnabled(has_avatar)
        self.check_use_avatar.setEnabled(has_avatar)
        self.check_use_avatar.setToolTip(
            ""
            if has_avatar
            else "Adicione pelo menos um avatar na aba Avatares para ativar"
        )

    def _stop_preview_avatar_movie(self):
        if self._cached_avatar_movie is not None:
            try:
                self._cached_avatar_movie.stop()
            except Exception:  # noqa: BLE001, S110
                pass

    def _sync_preview_avatar_movie(self):
        movie = self._cached_avatar_movie
        if movie is None:
            return
        should_play = self.isVisible() and self.btn_preview_avatar.isChecked()
        if should_play:
            if movie.state() != QMovie.MovieState.Running:
                movie.start()
        elif movie.state() == QMovie.MovieState.Running:
            movie.stop()

    def _on_preview_avatar_movie_frame(self, _frame_number: int = 0):
        movie = self._cached_avatar_movie
        if movie is None or not self.isVisible() or not self.btn_preview_avatar.isChecked():
            return
        pix = movie.currentPixmap()
        if not pix.isNull():
            self._cached_avatar_pixmap = pix
            self._cached_avatar_render_key = None
            self._redraw_preview_now()

    def _load_cached_avatar(self, path: str):
        path = (path or "").strip()
        if path == self._cached_avatar_path and self._cached_avatar_pixmap is not None:
            self._sync_preview_avatar_movie()
            return
        if self._cached_avatar_movie is not None:
            try:
                self._cached_avatar_movie.stop()
                self._cached_avatar_movie.frameChanged.disconnect(
                    self._on_preview_avatar_movie_frame
                )
            except Exception:  # noqa: BLE001, S110
                pass
            self._cached_avatar_movie = None
        self._cached_avatar_path = path
        self._cached_avatar_render_key = None
        self._cached_avatar_rendered = None
        if path and os.path.exists(path):
            ext = os.path.splitext(path)[1].lower()
            if ext in (".gif", ".webp"):
                movie = QMovie(path, parent=self)
                if movie.isValid() and (movie.frameCount() > 1 or ext == ".gif"):
                    movie.setCacheMode(QMovie.CacheMode.CacheAll)
                    movie.jumpToFrame(0)
                    first_pix = movie.currentPixmap()
                    if not first_pix.isNull():
                        movie.frameChanged.connect(self._on_preview_avatar_movie_frame)
                        self._cached_avatar_movie = movie
                        self._cached_avatar_pixmap = first_pix
                        self._sync_preview_avatar_movie()
                        return
            pix = QPixmap(path)
            self._cached_avatar_pixmap = pix if not pix.isNull() else None
        else:
            self._cached_avatar_pixmap = None

    def choose_avatars(self):
        """Abre seletor para adicionar uma ou mais fotos à biblioteca de avatares."""
        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Adicionar Avatares",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.gif)",
        )
        if file_paths:
            self._import_avatar_files(file_paths)

    def choose_avatar(self):
        """Compatibilidade: abre o seletor de avatares."""
        self.choose_avatars()

    def _import_avatar_files(self, file_paths: list[str]):
        added = AvatarManager.add_avatars(
            self.all_configs,
            file_paths,
            avatar_dir=self._resolve_avatar_dir(),
        )
        if not added:
            return

        selected = AvatarManager.get_selected_avatar(self.all_configs)
        self._selected_avatar_id = selected["id"] if selected is not None else ""
        self._cached_avatar_path = ""
        self._load_cached_avatar(selected["path"] if selected is not None else "")

        with block_signals(
            self.btn_preview_avatar,
            self.check_use_avatar,
            self.avatar_name_input,
            self.avatar_mode_combo,
            self.avatar_size_input,
            self.avatar_zoom_slider,
            self.avatar_pan_slider,
            self.avatar_pan_x_slider,
            self.check_avatar_mirror,
            self.avatar_border_mode_combo,
            self.avatar_color_input,
            self.avatar_item_bg_mode_combo,
            self.avatar_item_bg_color_input,
            self.avatar_item_bg_color_2_input,
            self.avatar_item_bg_image_edit,
            self.avatar_talking_image_edit,
            self.check_avatar_pngtuber_bounce,
        ):
            self._populate_avatar_editor_fields(selected)
            if self._cached_avatar_pixmap is not None:
                self.btn_preview_avatar.setChecked(True)
                self.check_use_avatar.setChecked(True)

        if self.btn_preview_avatar.isChecked() and self._cached_avatar_pixmap:
            if self.preview_worker is not None:
                self.preview_worker.set_paused(True, release_device=False)
            self.preview_label.start_crossfade()

        self._refresh_avatar_gallery()
        self._update_avatar_border_controls()
        self._update_avatar_bg_controls()
        self._update_avatar_size_bounds_hint()
        self._update_avatar_controls_visibility(animate=True)
        self._sync_mic_preview_state()
        self._on_setting_changed()

    def _on_avatar_selected(self, avatar_id: str):
        if not avatar_id:
            return
        already_selected = avatar_id == self._selected_avatar_id
        if already_selected and self.btn_preview_avatar.isChecked():
            self._redraw_preview_now()
            return

        self._cancel_avatar_framing_reset_anim()
        selected = AvatarManager.select_avatar(self.all_configs, avatar_id)
        if selected is None:
            return

        self._selected_avatar_id = selected["id"]
        self._load_cached_avatar(selected["path"])

        with block_signals(
            self.btn_preview_avatar,
            self.check_use_avatar,
            self.avatar_name_input,
            self.avatar_mode_combo,
            self.avatar_size_input,
            self.avatar_zoom_slider,
            self.avatar_pan_slider,
            self.avatar_pan_x_slider,
            self.check_avatar_mirror,
            self.avatar_border_mode_combo,
            self.avatar_color_input,
            self.avatar_item_bg_mode_combo,
            self.avatar_item_bg_color_input,
            self.avatar_item_bg_color_2_input,
            self.avatar_item_bg_image_edit,
            self.avatar_talking_image_edit,
            self.check_avatar_pngtuber_bounce,
        ):
            self._populate_avatar_editor_fields(selected)
            if self._cached_avatar_pixmap is not None:
                self.btn_preview_avatar.setChecked(True)
                self.check_use_avatar.setChecked(True)

        if self.btn_preview_avatar.isChecked() and self._cached_avatar_pixmap:
            if self.preview_worker is not None:
                self.preview_worker.set_paused(True, release_device=False)
            self.preview_label.start_crossfade()

        self._refresh_avatar_gallery()
        self._update_avatar_border_controls()
        self._update_avatar_bg_controls()
        self._update_avatar_size_bounds_hint()
        self._update_avatar_controls_visibility(animate=True)
        self._sync_mic_preview_state()
        self._on_setting_changed()

    def _on_avatar_remove_requested(self, avatar_id: str):
        if not avatar_id:
            return
        self._cancel_avatar_framing_reset_anim()
        removed = AvatarManager.remove_avatar(
            self.all_configs,
            avatar_id,
            avatar_dir=self._resolve_avatar_dir(),
        )
        if not removed:
            return

        selected = AvatarManager.get_selected_avatar(self.all_configs)
        self._selected_avatar_id = selected["id"] if selected is not None else ""
        self._cached_avatar_path = ""
        self._load_cached_avatar(selected["path"] if selected is not None else "")

        with block_signals(
            self.btn_preview_avatar,
            self.check_use_avatar,
            self.avatar_name_input,
            self.avatar_mode_combo,
            self.avatar_size_input,
            self.avatar_zoom_slider,
            self.avatar_pan_slider,
            self.avatar_pan_x_slider,
            self.check_avatar_mirror,
            self.avatar_border_mode_combo,
            self.avatar_color_input,
            self.avatar_item_bg_mode_combo,
            self.avatar_item_bg_color_input,
            self.avatar_item_bg_color_2_input,
            self.avatar_item_bg_image_edit,
            self.avatar_talking_image_edit,
            self.check_avatar_pngtuber_bounce,
        ):
            if selected is None:
                self.btn_preview_avatar.setChecked(False)
                self.check_use_avatar.setChecked(False)
            self._populate_avatar_editor_fields(selected)

        if selected is None and self.preview_worker is not None:
            self.preview_worker.set_paused(False, release_device=False)

        self._refresh_avatar_gallery()
        self._update_avatar_border_controls()
        self._update_avatar_bg_controls()
        self._update_avatar_size_bounds_hint()
        self._update_avatar_controls_visibility(animate=True)
        if self.btn_preview_avatar.isChecked() and self._cached_avatar_pixmap:
            self.preview_label.start_crossfade()
        self._sync_mic_preview_state()
        self._on_setting_changed()

    def _remove_selected_avatar(self):
        if self._selected_avatar_id:
            self._on_avatar_remove_requested(self._selected_avatar_id)

    def _on_avatar_detail_changed(self, *_args):
        """Persiste ajustes individuais no avatar selecionado e atualiza miniatura + preview."""
        if self._selected_avatar_id:
            av_mode = self._current_avatar_border_mode()
            av_color = (
                self.avatar_color_input.text().strip()
                if av_mode == AVATAR_BORDER_MODE_SOLID
                else ""
            )
            av_bg_mode = self._current_avatar_bg_mode()
            av_bg_c1 = (
                self.avatar_item_bg_color_input.text().strip()
                if av_bg_mode in (AVATAR_BG_MODE_SOLID, AVATAR_BG_MODE_GRADIENT)
                else ""
            )
            av_bg_c2 = (
                self.avatar_item_bg_color_2_input.text().strip()
                if av_bg_mode == AVATAR_BG_MODE_GRADIENT
                else ""
            )
            av_bg_img = (
                self._avatar_item_bg_image_path
                if av_bg_mode == AVATAR_BG_MODE_IMAGE
                else ""
            )
            updated = AvatarManager.update_avatar(
                self.all_configs,
                self._selected_avatar_id,
                name=self.avatar_name_input.text().strip(),
                mode=self._current_avatar_mode(),
                size=self._current_avatar_size(),
                zoom=self.avatar_zoom_slider.value(),
                pan_x=self.avatar_pan_x_slider.value(),
                pan_y=self.avatar_pan_slider.value(),
                mirror=self.check_avatar_mirror.isChecked(),
                border_mode=av_mode,
                border_color=av_color,
                bg_mode=av_bg_mode,
                bg_color=av_bg_c1,
                bg_color_2=av_bg_c2,
                bg_image=av_bg_img,
                talking_path=self._avatar_talking_path,
                pngtuber_bounce=self.check_avatar_pngtuber_bounce.isChecked(),
            )
            if updated is not None:
                self.avatar_gallery.update_tile(
                    updated,
                    global_border_color=self.color_input.text().strip() or "#5B7CFA",
                    global_border_mode=self.border_mode_combo.currentText(),
                    global_mode=self.mode_combo.currentText(),
                    global_bg_mode=self.avatar_bg_mode_combo.currentText(),
                    global_bg_color=self.avatar_bg_color_input.text().strip()
                    or "#161A24",
                    global_bg_color_2=self.avatar_bg_color_2_input.text().strip()
                    or "#5B7CFA",
                    global_bg_image=self._avatar_bg_image_path,
                )
                if hasattr(self, "preview_avatar_combo"):
                    idx = self.preview_avatar_combo.findData(updated["id"])
                    if idx != -1:
                        self.preview_avatar_combo.setItemText(
                            idx, updated.get("name", "Avatar")
                        )
        self._on_setting_changed()

    def _on_avatar_name_editing_finished(self):
        if not self._selected_avatar_id:
            return
        av = AvatarManager.get_avatar(self.all_configs, self._selected_avatar_id)
        if av is not None and not self.avatar_name_input.text().strip():
            with block_signals(self.avatar_name_input):
                self.avatar_name_input.setText(av.get("name", "Avatar"))

    def _on_avatar_border_mode_changed(self, _label: str):
        self._update_avatar_border_controls()
        self._sync_mic_preview_state()
        self._on_avatar_detail_changed()

    # ==========================================
    # Biblioteca de Widgets Completos
    # ==========================================

    def _collect_widget_snapshot(self) -> dict:
        """Captura um snapshot normalizado de todas as configurações do widget no preview."""
        mode = self.mode_combo.currentText()
        min_s = min_base_size_for_mode(mode, MIN_WIDGET_SIZE)
        try:
            size = max(min_s, min(MAX_WIDGET_SIZE, int(self.size_input.text())))
        except (ValueError, TypeError):
            size = max(min_s, 300)

        av_border_mode = self._current_avatar_border_mode()
        av_border_color = (
            self.avatar_color_input.text().strip()
            if av_border_mode == AVATAR_BORDER_MODE_SOLID
            else ""
        )
        av_bg_mode = self._current_avatar_bg_mode()
        av_bg_c1 = (
            self.avatar_item_bg_color_input.text().strip()
            if av_bg_mode in (AVATAR_BG_MODE_SOLID, AVATAR_BG_MODE_GRADIENT)
            else ""
        )
        av_bg_c2 = (
            self.avatar_item_bg_color_2_input.text().strip()
            if av_bg_mode == AVATAR_BG_MODE_GRADIENT
            else ""
        )
        av_bg_img = (
            self._avatar_item_bg_image_path
            if av_bg_mode == AVATAR_BG_MODE_IMAGE
            else ""
        )

        cam_data = self.cam_combo.currentData()
        cam_name = (
            self.cam_combo.currentText()
            if cam_data not in (None, -1)
            else ""
        )

        return normalize_widget_settings(
            {
                "camera_name": cam_name,
                "mode": mode,
                "size": size,
                "zoom": self.zoom_slider.value(),
                "pan_x": self.pan_x_slider.value(),
                "pan_y": self.pan_slider.value(),
                "mirror_video": self.check_mirror.isChecked(),
                "camera_rotation": int(self.rotation_combo.currentData() or 0),
                "auto_framing": self.check_auto_framing.isChecked(),
                "use_avatar": self.btn_preview_avatar.isChecked(),
                "selected_avatar_id": self._selected_avatar_id,
                "avatar_talking_path": self._avatar_talking_path,
                "avatar_pngtuber_bounce": self.check_avatar_pngtuber_bounce.isChecked(),
                "avatar_mode": self._current_avatar_mode(),
                "avatar_size": self._current_avatar_size(),
                "avatar_zoom": self.avatar_zoom_slider.value(),
                "avatar_pan_x": self.avatar_pan_x_slider.value(),
                "avatar_pan_y": self.avatar_pan_slider.value(),
                "avatar_mirror": self.check_avatar_mirror.isChecked(),
                "avatar_border_mode": av_border_mode,
                "avatar_border_color": av_border_color,
                "avatar_item_bg_mode": av_bg_mode,
                "avatar_item_bg_color": av_bg_c1,
                "avatar_item_bg_color_2": av_bg_c2,
                "avatar_item_bg_image": av_bg_img,
                "border_mode": self.border_mode_combo.currentText(),
                "show_border": self.check_show_border.isChecked(),
                "border_style": self.border_style_combo.currentText(),
                "border_color": self.color_input.text().strip() or "#5B7CFA",
                "border_color_2": self.color_2_input.text().strip() or "#A855F7",
                "border_gradient_angle": self.gradient_angle_slider.value(),
                "border_gradient_animate": self.check_border_grad_animate.isChecked(),
                "border_gradient_speed": self.grad_speed_slider.value(),
                "border_width": self.border_width_slider.value(),
                "audio_idle_color": self.audio_idle_color_input.text().strip()
                or "#2d2d2d",
                "audio_active_color": self.audio_active_color_input.text().strip()
                or "#2ecc71",
                "audio_glow": self.check_audio_glow.isChecked(),
                "audio_reactive_pulse": self.check_audio_reactive_pulse.isChecked(),
                "corner_radius": self.corner_radius_slider.value(),
                "drop_shadow": self.check_drop_shadow.isChecked(),
                "widget_opacity": self.widget_opacity_slider.value(),
                "click_through_opacity": self.ct_opacity_slider.value(),
                "show_mute_badge": self.check_show_mute_badge.isChecked(),
                "lower_third_enabled": self.check_lower_third.isChecked(),
                "lower_third_title": self.lower_third_title_input.text().strip(),
                "lower_third_subtitle": self.lower_third_subtitle_input.text().strip(),
                "lower_third_color": self.lower_third_color_input.text().strip()
                or "#0F1117",
                "custom_mask_path": self._custom_mask_path,
                "avatar_bg_mode": self.avatar_bg_mode_combo.currentText(),
                "avatar_bg_color": self.avatar_bg_color_input.text().strip()
                or "#161A24",
                "avatar_bg_color_2": self.avatar_bg_color_2_input.text().strip()
                or "#5B7CFA",
                "avatar_bg_image": self._avatar_bg_image_path,
                "video_filter": self.video_filter_combo.currentText(),
                "video_brightness": self.brightness_slider.value(),
                "video_contrast": self.contrast_slider.value(),
                "video_saturation": self.saturation_slider.value(),
                "virtual_bg_mode": self.vbg_mode_combo.currentText(),
                "virtual_bg_engine": self.vbg_engine_combo.currentText(),
                "virtual_bg_blur": self.vbg_blur_slider.value(),
                "virtual_bg_color": self.vbg_color_input.text().strip() or "#161A24",
                "virtual_bg_color_2": self.vbg_color_2_input.text().strip()
                or "#5B7CFA",
                "virtual_bg_image": self._virtual_bg_image_path,
                "virtual_bg_chroma_color": self.vbg_chroma_color_input.text().strip()
                or "#00ff00",
                "virtual_bg_chroma_tolerance": self.vbg_chroma_tol_slider.value(),
                "hide_toolbar": self.check_hide_toolbar.isChecked(),
                "starts_muted": self.check_mic_muted.isChecked(),
                "snap_to_edges": self.check_snap_edges.isChecked(),
                "keep_within_screen": self.check_keep_within_screen.isChecked(),
                "keep_camera_on_avatar": self.check_keep_cam_avatar.isChecked(),
                "freeze_brb_mode": self.check_freeze_brb_mode.isChecked(),
                "freeze_brb_text": self.freeze_brb_text_input.text().strip()
                or "Volto já",
                "exclude_from_capture": self.check_exclude_capture.isChecked(),
            }
        )

    def _compute_widget_ignore_keys(self, saved_settings: dict) -> set[str]:
        """
        Determina chaves que devem ser ignoradas no dirty-check quando recursos
        externos (câmera ou avatar específico) do widget salvo não existem mais.
        """
        ignore: set[str] = set()
        saved_cam = str(saved_settings.get("camera_name", "") or "").strip()
        if not saved_cam or self.cam_combo.findText(saved_cam) == -1:
            ignore.add("camera_name")

        saved_av_id = str(saved_settings.get("selected_avatar_id", "") or "").strip()
        if saved_settings.get("use_avatar") and (
            not saved_av_id
            or AvatarManager.get_avatar(self.all_configs, saved_av_id) is None
        ):
            ignore.update({"use_avatar", "selected_avatar_id"})
        return ignore

    def _capture_preview_thumbnail(self) -> QPixmap | None:
        """Captura a miniatura atual do preview (webcam ao vivo ou avatar renderizado)."""
        if hasattr(self, "preview_label"):
            pix = self.preview_label.pixmap()
            if pix is not None and not pix.isNull():
                return pix.copy()
        if (
            self.btn_preview_avatar.isChecked()
            and self._cached_avatar_rendered is not None
            and not self._cached_avatar_rendered.isNull()
        ):
            return self._cached_avatar_rendered.copy()
        return None

    def _is_selected_widget_dirty(self) -> bool:
        if not self._selected_widget_id:
            return False
        widget = WidgetManager.get_widget(self.all_configs, self._selected_widget_id)
        if widget is None:
            return False
        current = self._collect_widget_snapshot()
        return not WidgetManager.settings_equal(
            widget["settings"],
            current,
            ignore_keys=self._loaded_widget_ignore_keys,
        )

    def _format_widget_summary(self, widget: dict | None) -> str:
        if widget is None:
            return "Selecione um widget da biblioteca para visualizar ou editar."
        s = widget.get("settings") or {}
        use_av = bool(s.get("use_avatar", False))
        mode = s.get("avatar_mode") if (use_av and s.get("avatar_mode")) else s.get("mode", "Círculo")
        size = s.get("avatar_size") if (use_av and s.get("avatar_size")) else s.get("size", 300)
        b_mode = (
            s.get("avatar_border_mode")
            if (use_av and s.get("avatar_border_mode"))
            else s.get("border_mode", "Cor Sólida")
        )
        parts = [
            "Avatar" if use_av else "Câmera",
            f"{mode} ({size}px)",
            b_mode if s.get("show_border", True) else "Sem borda",
        ]
        if s.get("video_filter") and s.get("video_filter") != VIDEO_FILTER_NATURAL and not use_av:
            parts.append(f"Filtro: {s['video_filter']}")
        if s.get("virtual_bg_mode") and s.get("virtual_bg_mode") != VBG_MODE_NONE and not use_av:
            parts.append(f"Fundo: {s['virtual_bg_mode']}")
        if s.get("hide_toolbar"):
            parts.append("Slim")
        status = (
            "Modificado no preview — clique em 'Atualizar Widget' para salvar"
            if self._widget_is_dirty
            else "Sincronizado com o preview"
        )
        return f"{' · '.join(parts)}\n{status}"

    def _sync_preview_widget_combo(self):
        if not hasattr(self, "preview_widget_combo"):
            return
        widgets = WidgetManager.get_widgets(self.all_configs)
        combo = self.preview_widget_combo
        with block_signals(combo):
            desired_ids = ["", *(w["id"] for w in widgets)]
            current_ids = [combo.itemData(i) for i in range(combo.count())]
            placeholder = (
                "Personalizado (sem widget)"
                if widgets
                else "Nenhum widget salvo"
            )
            if current_ids == desired_ids:
                if combo.itemText(0) != placeholder:
                    combo.setItemText(0, placeholder)
                for idx, w in enumerate(widgets, start=1):
                    label = w.get("name", "Widget")
                    if combo.itemText(idx) != label:
                        combo.setItemText(idx, label)
            else:
                combo.clear()
                combo.addItem(placeholder, "")
                for w in widgets:
                    combo.addItem(w.get("name", "Widget"), w["id"])

            combo.setEnabled(bool(widgets))
            selected_idx = 0
            if self._selected_widget_id:
                found = combo.findData(self._selected_widget_id)
                if found != -1:
                    selected_idx = found
            if combo.currentIndex() != selected_idx:
                combo.setCurrentIndex(selected_idx)

    def _update_widget_save_button_state(self):
        """Alterna o botão do preview entre 'Salvar Widget' e 'Atualizar Widget' (+ 'Salvar Novo')."""
        if not hasattr(self, "btn_save_widget"):
            return

        selected = (
            WidgetManager.get_widget(self.all_configs, self._selected_widget_id)
            if self._selected_widget_id
            else None
        )
        if selected is None:
            self._selected_widget_id = ""
            self._widget_is_dirty = False
        else:
            self._widget_is_dirty = self._is_selected_widget_dirty()

        if selected is not None and self._widget_is_dirty:
            self.btn_save_widget.setText("Atualizar Widget")
            self.btn_save_widget.setIcon(get_icon("save", color="#FFFFFF", size=14))
            self.btn_save_widget.set_colors(
                bg="#26376B",
                hover_bg="#314788",
                pressed_bg="#1F2D57",
                border=COLORS["accent"],
                hover_border=COLORS["accent_hover"],
                text_color="#FFFFFF",
                hover_text_color="#FFFFFF",
            )
            self.btn_save_widget.setToolTip(
                f"Atualizar '{selected['name']}' na Biblioteca de Widgets com as alterações atuais"
            )
            self.btn_save_widget_as_new.show()
        else:
            self.btn_save_widget.setText("Salvar Widget")
            self.btn_save_widget.setIcon(
                get_icon("save", color=COLORS["text_primary"], size=14)
            )
            self.btn_save_widget.set_colors(
                bg=COLORS["bg_input"],
                hover_bg=COLORS["bg_input_hover"],
                pressed_bg="#1B202E",
                border="#2A3042",
                hover_border=COLORS["accent"],
                text_color=COLORS["text_primary"],
                hover_text_color="#FFFFFF",
            )
            self.btn_save_widget.setToolTip(
                "Salvar todas as configurações atuais do preview na Biblioteca de Widgets"
            )
            self.btn_save_widget_as_new.hide()

        dirty_id = self._selected_widget_id if self._widget_is_dirty else ""
        if hasattr(self, "widget_gallery"):
            self.widget_gallery.set_dirty_id(dirty_id)
        if hasattr(self, "widget_summary_label"):
            self.widget_summary_label.setText(self._format_widget_summary(selected))
        if hasattr(self, "btn_revert_widget"):
            self.btn_revert_widget.setEnabled(
                selected is not None and self._widget_is_dirty
            )

    def _update_widget_dirty_state(self):
        self._update_widget_save_button_state()

    def _refresh_widget_library_ui(self, *, animate: bool = False):
        widgets = WidgetManager.get_widgets(self.all_configs)
        selected = (
            WidgetManager.get_widget(self.all_configs, self._selected_widget_id)
            if self._selected_widget_id
            else None
        )
        if selected is None:
            self._selected_widget_id = ""
            self._widget_is_dirty = False
        else:
            self._widget_is_dirty = self._is_selected_widget_dirty()

        dirty_id = self._selected_widget_id if self._widget_is_dirty else ""
        if hasattr(self, "widget_gallery"):
            self.widget_gallery.set_widgets(
                widgets, self._selected_widget_id, dirty_id=dirty_id
            )
        self._sync_preview_widget_combo()
        if self.tray_icon is not None:
            self.tray_icon.update_widget_presets(widgets, self._selected_widget_id)

        if hasattr(self, "widget_name_input"):
            with block_signals(self.widget_name_input):
                self.widget_name_input.setText(
                    selected["name"] if selected is not None else ""
                )
        if hasattr(self, "_widget_details_group"):
            has_selected = selected is not None
            do_anim = animate and self.card_widget_details.isVisible()
            self._widget_details_group.set_enabled_animated(
                has_selected, animate=do_anim
            )
            self.btn_remove_widget.setEnabled(has_selected)
            self.btn_duplicate_widget.setEnabled(has_selected)

        self._update_widget_save_button_state()

    def _on_preview_save_or_update_widget_clicked(self):
        if self._selected_widget_id and self._widget_is_dirty:
            self.update_selected_widget()
        else:
            self.save_current_widget_as_new()

    def save_current_widget_as_new(self, *, name: str | None = None) -> dict | None:
        """Salva o estado completo atual do preview como um novo widget na biblioteca."""
        snapshot = self._collect_widget_snapshot()
        if name is None:
            suggested = WidgetManager.suggest_name(self.all_configs, snapshot)
            dialog = WidgetNameDialog(suggested, parent=self)
            if not dialog.exec():
                return None
            final_name = dialog.get_name()
        else:
            final_name = name.strip() or WidgetManager.suggest_name(
                self.all_configs, snapshot
            )

        thumb_pix = self._capture_preview_thumbnail()
        entry = WidgetManager.add_widget(
            self.all_configs,
            final_name,
            snapshot,
            thumbnail_pixmap=thumb_pix,
            thumb_dir=self._resolve_widget_thumb_dir(),
            select=True,
        )
        self._selected_widget_id = entry["id"]
        self._loaded_widget_ignore_keys = set()
        self._widget_is_dirty = False
        self.save_current_launcher_settings()
        self.config_manager.save_now()
        self._refresh_widget_library_ui(animate=True)
        return entry

    def update_selected_widget(self) -> dict | None:
        """Atualiza o widget atualmente selecionado na biblioteca com as alterações do preview."""
        if not self._selected_widget_id:
            return None
        snapshot = self._collect_widget_snapshot()
        thumb_pix = self._capture_preview_thumbnail()
        updated = WidgetManager.update_widget(
            self.all_configs,
            self._selected_widget_id,
            settings=snapshot,
            thumbnail_pixmap=thumb_pix,
            thumb_dir=self._resolve_widget_thumb_dir(),
        )
        if updated is None:
            return None
        self._loaded_widget_ignore_keys = set()
        self._widget_is_dirty = False
        self.save_current_launcher_settings()
        self.config_manager.save_now()
        self._refresh_widget_library_ui()
        return updated

    def _on_preview_widget_combo_activated(self, index: int):
        widget_id = str(self.preview_widget_combo.itemData(index) or "")
        if not widget_id:
            WidgetManager.select_widget(self.all_configs, "")
            self._selected_widget_id = ""
            self._loaded_widget_ignore_keys = set()
            self._widget_is_dirty = False
            self.save_current_launcher_settings()
            self._refresh_widget_library_ui(animate=True)
            return
        self._on_widget_selected(widget_id)

    def _on_widget_selected(self, widget_id: str):
        if not widget_id:
            return
        self.apply_widget_preset(widget_id)

    def apply_widget_preset(self, widget_id: str) -> bool:
        """Aplica todas as configurações de um widget salvo no preview e nos controles do Launcher."""
        entry = WidgetManager.select_widget(self.all_configs, widget_id)
        if entry is None:
            return False

        s = normalize_widget_settings(entry.get("settings"))
        self._cancel_framing_reset_anim()
        self._cancel_avatar_framing_reset_anim()

        prev_cam_idx = self.cam_combo.currentData()
        ignore_keys: set[str] = set()

        with block_signals(
            self.cam_combo,
            self.mode_combo,
            self.size_input,
            self.zoom_slider,
            self.pan_slider,
            self.pan_x_slider,
            self.check_mirror,
            self.check_use_avatar,
            self.btn_preview_avatar,
            self.avatar_name_input,
            self.avatar_mode_combo,
            self.avatar_size_input,
            self.avatar_zoom_slider,
            self.avatar_pan_slider,
            self.avatar_pan_x_slider,
            self.check_avatar_mirror,
            self.avatar_border_mode_combo,
            self.avatar_color_input,
            self.avatar_item_bg_mode_combo,
            self.avatar_item_bg_color_input,
            self.avatar_item_bg_color_2_input,
            self.avatar_item_bg_image_edit,
            self.border_mode_combo,
            self.check_show_border,
            self.border_style_combo,
            self.color_input,
            self.color_2_input,
            self.gradient_angle_slider,
            self.border_width_slider,
            self.audio_idle_color_input,
            self.audio_active_color_input,
            self.check_audio_glow,
            self.corner_radius_slider,
            self.check_drop_shadow,
            self.widget_opacity_slider,
            self.ct_opacity_slider,
            self.check_show_mute_badge,
            self.avatar_bg_mode_combo,
            self.avatar_bg_color_input,
            self.avatar_bg_color_2_input,
            self.avatar_bg_image_edit,
            self.video_filter_combo,
            self.brightness_slider,
            self.contrast_slider,
            self.saturation_slider,
            self.vbg_mode_combo,
            self.vbg_engine_combo,
            self.vbg_blur_slider,
            self.vbg_color_input,
            self.vbg_color_2_input,
            self.vbg_image_edit,
            self.vbg_chroma_color_input,
            self.vbg_chroma_tol_slider,
            self.check_hide_toolbar,
            self.check_mic_muted,
            self.check_snap_edges,
            self.check_keep_within_screen,
            self.check_keep_cam_avatar,
            self.rotation_combo,
            self.check_auto_framing,
            self.check_border_grad_animate,
            self.grad_speed_slider,
            self.check_audio_reactive_pulse,
            self.custom_mask_edit,
            self.check_lower_third,
            self.lower_third_title_input,
            self.lower_third_subtitle_input,
            self.lower_third_color_input,
            self.check_freeze_brb_mode,
            self.freeze_brb_text_input,
            self.check_exclude_capture,
        ):
            saved_cam = s["camera_name"]
            if saved_cam:
                cam_idx = self.cam_combo.findText(saved_cam)
                if cam_idx != -1:
                    self.cam_combo.setCurrentIndex(cam_idx)
                else:
                    ignore_keys.add("camera_name")
            else:
                ignore_keys.add("camera_name")

            self.mode_combo.setCurrentText(s["mode"])
            min_s = min_base_size_for_mode(s["mode"], MIN_WIDGET_SIZE)
            clamped_size = max(min_s, min(MAX_WIDGET_SIZE, int(s["size"])))
            self.size_input.setText(str(clamped_size))
            self.zoom_slider.setValue(s["zoom"])
            self.pan_x_slider.setValue(s["pan_x"])
            self.pan_slider.setValue(s["pan_y"])
            self.update_zoom_label(s["zoom"])
            self.update_pan_x_label(s["pan_x"])
            self.update_pan_label(s["pan_y"])
            self.check_mirror.setChecked(s["mirror_video"])
            rot_idx = self.rotation_combo.findData(s["camera_rotation"])
            if rot_idx != -1:
                self.rotation_combo.setCurrentIndex(rot_idx)
            self.check_auto_framing.setChecked(s["auto_framing"])

            # Aparência global
            self.border_mode_combo.setCurrentText(s["border_mode"])
            self.check_show_border.setChecked(s["show_border"])
            self.border_style_combo.setCurrentText(s["border_style"])
            self.color_input.setText(s["border_color"])
            self.color_swatches.set_active_color(s["border_color"])
            self._set_compact_color_value(self.color_2_input, s["border_color_2"])
            self.gradient_angle_slider.setValue(s["border_gradient_angle"])
            self.gradient_angle_label.setText(f"{s['border_gradient_angle']}°")
            self._preview_grad_angle = float(s["border_gradient_angle"])
            self.check_border_grad_animate.setChecked(s["border_gradient_animate"])
            self.grad_speed_slider.setValue(s["border_gradient_speed"])
            self.grad_speed_label.setText(f"{s['border_gradient_speed']}x")
            self.border_width_slider.setValue(s["border_width"])
            self.border_width_label.setText(f"{s['border_width']}px")

            self._set_compact_color_value(
                self.audio_idle_color_input, s["audio_idle_color"]
            )
            self._set_compact_color_value(
                self.audio_active_color_input, s["audio_active_color"]
            )
            self.check_audio_glow.setChecked(s["audio_glow"])
            self.check_audio_reactive_pulse.setChecked(s["audio_reactive_pulse"])

            self.corner_radius_slider.setValue(s["corner_radius"])
            self.corner_radius_label.setText(f"{s['corner_radius']}px")
            self.check_drop_shadow.setChecked(s["drop_shadow"])
            self.widget_opacity_slider.setValue(s["widget_opacity"])
            self.widget_opacity_label.setText(f"{s['widget_opacity']}%")
            self.ct_opacity_slider.setValue(s["click_through_opacity"])
            self.ct_opacity_label.setText(f"{s['click_through_opacity']}%")
            self.check_show_mute_badge.setChecked(s["show_mute_badge"])
            self._custom_mask_path = s["custom_mask_path"]
            self.custom_mask_edit.setText(
                os.path.basename(self._custom_mask_path)
                if self._custom_mask_path
                else ""
            )
            self.check_lower_third.setChecked(s["lower_third_enabled"])
            self.lower_third_title_input.setText(s["lower_third_title"])
            self.lower_third_subtitle_input.setText(s["lower_third_subtitle"])
            self._set_compact_color_value(
                self.lower_third_color_input, s["lower_third_color"]
            )

            self.avatar_bg_mode_combo.setCurrentText(s["avatar_bg_mode"])
            self._set_compact_color_value(
                self.avatar_bg_color_input, s["avatar_bg_color"]
            )
            self._set_compact_color_value(
                self.avatar_bg_color_2_input, s["avatar_bg_color_2"]
            )
            self._avatar_bg_image_path = s["avatar_bg_image"]
            self.avatar_bg_image_edit.setText(
                os.path.basename(self._avatar_bg_image_path)
                if self._avatar_bg_image_path
                else ""
            )

            self.video_filter_combo.setCurrentText(s["video_filter"])
            self.brightness_slider.setValue(s["video_brightness"])
            self.brightness_label.setText(
                f"{s['video_brightness']:+d}" if s["video_brightness"] != 0 else "0"
            )
            self.contrast_slider.setValue(s["video_contrast"])
            self.contrast_label.setText(f"{s['video_contrast']}%")
            self.saturation_slider.setValue(s["video_saturation"])
            self.saturation_label.setText(f"{s['video_saturation']}%")

            self.vbg_mode_combo.setCurrentText(s["virtual_bg_mode"])
            self.vbg_engine_combo.setCurrentText(s["virtual_bg_engine"])
            self.vbg_blur_slider.setValue(s["virtual_bg_blur"])
            self.vbg_blur_label.setText(str(s["virtual_bg_blur"]))
            self._set_compact_color_value(
                self.vbg_color_input, s["virtual_bg_color"]
            )
            self._set_compact_color_value(
                self.vbg_color_2_input, s["virtual_bg_color_2"]
            )
            self._virtual_bg_image_path = s["virtual_bg_image"]
            self.vbg_image_edit.setText(
                os.path.basename(self._virtual_bg_image_path)
                if self._virtual_bg_image_path
                else ""
            )
            self._set_compact_color_value(
                self.vbg_chroma_color_input, s["virtual_bg_chroma_color"]
            )
            self.vbg_chroma_tol_slider.setValue(s["virtual_bg_chroma_tolerance"])
            self.vbg_chroma_tol_label.setText(
                f"{s['virtual_bg_chroma_tolerance']}%"
            )

            # Comportamento do widget
            self.check_hide_toolbar.setChecked(s["hide_toolbar"])
            self.check_mic_muted.setChecked(s["starts_muted"])
            self.check_snap_edges.setChecked(s["snap_to_edges"])
            self.check_keep_within_screen.setChecked(s["keep_within_screen"])
            self.check_keep_cam_avatar.setChecked(s["keep_camera_on_avatar"])
            self.check_freeze_brb_mode.setChecked(s["freeze_brb_mode"])
            self.freeze_brb_text_input.setText(s["freeze_brb_text"])
            self.check_exclude_capture.setChecked(s["exclude_from_capture"])

            # Avatar (aplica avatar específico e overrides quando o widget usa avatar)
            if s["use_avatar"]:
                target_av = AvatarManager.select_avatar(
                    self.all_configs, s["selected_avatar_id"]
                )
                if target_av is not None:
                    updated_av = AvatarManager.update_avatar(
                        self.all_configs,
                        target_av["id"],
                        mode=s["avatar_mode"],
                        size=s["avatar_size"],
                        zoom=s["avatar_zoom"],
                        pan_x=s["avatar_pan_x"],
                        pan_y=s["avatar_pan_y"],
                        mirror=s["avatar_mirror"],
                        border_mode=s["avatar_border_mode"],
                        border_color=s["avatar_border_color"],
                        bg_mode=s["avatar_item_bg_mode"],
                        bg_color=s["avatar_item_bg_color"],
                        bg_color_2=s["avatar_item_bg_color_2"],
                        bg_image=s["avatar_item_bg_image"],
                        talking_path=s["avatar_talking_path"],
                        pngtuber_bounce=s["avatar_pngtuber_bounce"],
                    )
                    self._selected_avatar_id = target_av["id"]
                    self._load_cached_avatar(target_av["path"])
                    self._populate_avatar_editor_fields(updated_av or target_av)
                    can_use_av = self._cached_avatar_pixmap is not None
                    self.btn_preview_avatar.setChecked(can_use_av)
                    self.check_use_avatar.setChecked(can_use_av)
                    if not can_use_av:
                        ignore_keys.update({"use_avatar", "selected_avatar_id"})
                else:
                    self.btn_preview_avatar.setChecked(False)
                    self.check_use_avatar.setChecked(False)
                    ignore_keys.update({"use_avatar", "selected_avatar_id"})
            else:
                self.btn_preview_avatar.setChecked(False)
                self.check_use_avatar.setChecked(False)

        self._selected_widget_id = entry["id"]
        self._loaded_widget_ignore_keys = ignore_keys
        self._widget_is_dirty = False
        self._cached_bg_path = ""

        self._update_size_bounds_hint()
        self._update_avatar_size_bounds_hint()
        self._refresh_avatar_gallery()
        self._update_avatar_border_controls()
        self._update_avatar_bg_controls()
        self._update_global_avatar_bg_controls()
        self._update_virtual_bg_controls()
        self.toggle_border_config(self.border_mode_combo.currentText())
        self._update_avatar_controls_visibility(animate=False)

        self.save_current_launcher_settings()
        self._refresh_widget_library_ui(animate=True)
        self._sync_live_preview_chrome()

        if self.isVisible():
            self.preview_label.start_crossfade()

        new_cam_idx = self.cam_combo.currentData()
        if new_cam_idx != prev_cam_idx:
            self.restart_preview()
        else:
            if self.preview_worker is not None:
                use_av = self.btn_preview_avatar.isChecked() and bool(
                    self._cached_avatar_pixmap
                )
                self.preview_worker.set_paused(use_av, release_device=False)
            self._push_preview_params()
            self._redraw_preview_now()

        self._sync_open_pips()
        return True

    def _on_widget_name_changed(self, text: str):
        if not self._selected_widget_id:
            return
        clean = text.strip()
        if not clean:
            return
        updated = WidgetManager.update_widget(
            self.all_configs, self._selected_widget_id, name=clean
        )
        if updated is not None:
            self.widget_gallery.update_tile(
                updated, is_selected=True, is_dirty=self._widget_is_dirty
            )
            self._sync_preview_widget_combo()
            if self.tray_icon is not None:
                self.tray_icon.update_widget_presets(
                    WidgetManager.get_widgets(self.all_configs),
                    self._selected_widget_id,
                )
            self._update_widget_save_button_state()
            self.config_manager.request_save()

    def _on_widget_name_editing_finished(self):
        if not self._selected_widget_id:
            return
        widget = WidgetManager.get_widget(self.all_configs, self._selected_widget_id)
        if widget is not None and not self.widget_name_input.text().strip():
            with block_signals(self.widget_name_input):
                self.widget_name_input.setText(widget.get("name", "Widget"))

    def _duplicate_selected_widget(self):
        if not self._selected_widget_id:
            return
        copy_entry = WidgetManager.duplicate_widget(
            self.all_configs,
            self._selected_widget_id,
            thumb_dir=self._resolve_widget_thumb_dir(),
            select=True,
        )
        if copy_entry is not None:
            self._selected_widget_id = copy_entry["id"]
            self.save_current_launcher_settings()
            self.config_manager.save_now()
            self._refresh_widget_library_ui(animate=True)

    def _revert_selected_widget(self):
        if self._selected_widget_id:
            self.apply_widget_preset(self._selected_widget_id)

    def _on_widget_remove_requested(self, widget_id: str):
        if not widget_id:
            return
        removed = WidgetManager.remove_widget(
            self.all_configs,
            widget_id,
            thumb_dir=self._resolve_widget_thumb_dir(),
        )
        if not removed:
            return
        if self._selected_widget_id == widget_id:
            self._selected_widget_id = ""
            self._loaded_widget_ignore_keys = set()
            self._widget_is_dirty = False
        self.save_current_launcher_settings()
        self.config_manager.save_now()
        self._refresh_widget_library_ui(animate=True)

    def _remove_selected_widget(self):
        if self._selected_widget_id:
            self._on_widget_remove_requested(self._selected_widget_id)

    def _on_avatar_swatch_selected(self, hex_color: str):
        self.avatar_color_input.setText(hex_color)
        self.avatar_color_swatches.set_active_color(hex_color)
        self._on_avatar_detail_changed()

    def _on_avatar_color_text_changed(self, text: str):
        stripped = text.strip()
        if (
            len(stripped) in (4, 7)
            and stripped.startswith("#")
            and QColor(stripped).isValid()
        ):
            self.avatar_color_swatches.set_active_color(stripped)
            self._on_avatar_detail_changed()

    def _on_avatar_color_input_edited(self):
        self.avatar_color_swatches.set_active_color(
            self.avatar_color_input.text().strip()
        )
        self._on_avatar_detail_changed()

    def choose_avatar_color(self):
        current_color_str = self.avatar_color_input.text().strip() or "#5B7CFA"
        current_color = QColor(current_color_str)
        if not current_color.isValid():
            current_color = QColor("#5B7CFA")
        color = QColorDialog.getColor(
            current_color, self, "Escolha a cor da borda do avatar"
        )
        if color.isValid():
            self.avatar_color_input.setText(color.name())
            self.avatar_color_swatches.set_active_color(color.name())
            self._on_avatar_detail_changed()

    def choose_color(self):
        current_color_str = self.color_input.text().strip() or "#5B7CFA"
        current_color = QColor(current_color_str)
        if not current_color.isValid():
            current_color = QColor("#5B7CFA")
        color = QColorDialog.getColor(current_color, self, "Escolha a cor da borda")
        if color.isValid():
            self.color_input.setText(color.name())
            self.color_swatches.set_active_color(color.name())
            self.avatar_gallery.refresh_global_border(
                color.name(), self.border_mode_combo.currentText()
            )
            self._on_setting_changed()

    def _on_multi_cam_toggled(self, state):
        if state:
            ModernMessageDialog.information(
                self,
                "Modo Multi-Câmeras",
                "O modo multi-câmeras consome mais memória e CPU conforme a quantidade "
                "de câmeras abertas simultaneamente.",
            )
        self._on_setting_changed()

    # ==========================================
    # Persistência em Lote e Live Sync
    # ==========================================

    def _collect_live_settings(self) -> dict:
        border_color = self.color_input.text().strip() or "#5B7CFA"
        mic_data = self.mic_combo.currentData()
        av_border_mode = self._current_avatar_border_mode()
        av_border_color = (
            self.avatar_color_input.text().strip()
            if av_border_mode == AVATAR_BORDER_MODE_SOLID
            else ""
        )
        av_bg_mode = self._current_avatar_bg_mode()
        av_bg_c1 = (
            self.avatar_item_bg_color_input.text().strip()
            if av_bg_mode in (AVATAR_BG_MODE_SOLID, AVATAR_BG_MODE_GRADIENT)
            else ""
        )
        av_bg_c2 = (
            self.avatar_item_bg_color_2_input.text().strip()
            if av_bg_mode == AVATAR_BG_MODE_GRADIENT
            else ""
        )
        av_bg_img = (
            self._avatar_item_bg_image_path
            if av_bg_mode == AVATAR_BG_MODE_IMAGE
            else ""
        )
        return {
            "border_color": border_color,
            "border_color_2": self.color_2_input.text().strip() or "#A855F7",
            "border_style": self.border_style_combo.currentText(),
            "border_gradient_angle": self.gradient_angle_slider.value(),
            "border_gradient_animate": self.check_border_grad_animate.isChecked(),
            "border_gradient_speed": self.grad_speed_slider.value(),
            "border_mode": self.border_mode_combo.currentText(),
            "border_width": self.border_width_slider.value(),
            "show_border": self.check_show_border.isChecked(),
            "audio_idle_color": self.audio_idle_color_input.text().strip()
            or "#2d2d2d",
            "audio_active_color": self.audio_active_color_input.text().strip()
            or "#2ecc71",
            "audio_glow": self.check_audio_glow.isChecked(),
            "audio_reactive_pulse": self.check_audio_reactive_pulse.isChecked(),
            "corner_radius": self.corner_radius_slider.value(),
            "drop_shadow": self.check_drop_shadow.isChecked(),
            "widget_opacity": self.widget_opacity_slider.value(),
            "click_through_opacity": self.ct_opacity_slider.value(),
            "show_mute_badge": self.check_show_mute_badge.isChecked(),
            "lower_third_enabled": self.check_lower_third.isChecked(),
            "lower_third_title": self.lower_third_title_input.text().strip(),
            "lower_third_subtitle": self.lower_third_subtitle_input.text().strip(),
            "lower_third_color": self.lower_third_color_input.text().strip()
            or "#0F1117",
            "custom_mask_path": self._custom_mask_path,
            "avatar_bg_mode": self.avatar_bg_mode_combo.currentText(),
            "avatar_bg_color": self.avatar_bg_color_input.text().strip() or "#161A24",
            "avatar_bg_color_2": self.avatar_bg_color_2_input.text().strip()
            or "#5B7CFA",
            "avatar_bg_image": self._avatar_bg_image_path,
            "video_brightness": self.brightness_slider.value(),
            "video_contrast": self.contrast_slider.value(),
            "video_saturation": self.saturation_slider.value(),
            "video_filter": self.video_filter_combo.currentText(),
            "virtual_bg_mode": self.vbg_mode_combo.currentText(),
            "virtual_bg_engine": self.vbg_engine_combo.currentText(),
            "virtual_bg_blur": self.vbg_blur_slider.value(),
            "virtual_bg_color": self.vbg_color_input.text().strip() or "#161A24",
            "virtual_bg_color_2": self.vbg_color_2_input.text().strip() or "#5B7CFA",
            "virtual_bg_image": self._virtual_bg_image_path,
            "virtual_bg_chroma_color": self.vbg_chroma_color_input.text().strip()
            or "#00ff00",
            "virtual_bg_chroma_tolerance": self.vbg_chroma_tol_slider.value(),
            "mirror_video": self.check_mirror.isChecked(),
            "camera_rotation": int(self.rotation_combo.currentData() or 0),
            "auto_framing": self.check_auto_framing.isChecked(),
            "avatar_path": self._current_avatar_path(),
            "avatar_talking_path": self._avatar_talking_path,
            "avatar_pngtuber_bounce": self.check_avatar_pngtuber_bounce.isChecked(),
            "selected_avatar_id": self._selected_avatar_id,
            "avatars": AvatarManager.get_avatars(self.all_configs),
            "sync_avatar_to_active_widget": self.check_sync_avatar_live.isChecked(),
            "widget_presets": WidgetManager.get_widgets(self.all_configs),
            "selected_widget_id": self._selected_widget_id,
            "use_avatar": self.btn_preview_avatar.isChecked(),
            "avatar_zoom": self.avatar_zoom_slider.value(),
            "avatar_pan_x": self.avatar_pan_x_slider.value(),
            "avatar_pan_y": self.avatar_pan_slider.value(),
            "avatar_mirror": self.check_avatar_mirror.isChecked(),
            "avatar_mode": self._current_avatar_mode(),
            "avatar_size": self._current_avatar_size(),
            "avatar_border_mode": av_border_mode,
            "avatar_border_color": av_border_color,
            "avatar_item_bg_mode": av_bg_mode,
            "avatar_item_bg_color": av_bg_c1,
            "avatar_item_bg_color_2": av_bg_c2,
            "avatar_item_bg_image": av_bg_img,
            "last_camera_name": self.cam_combo.currentText(),
            "last_mode": self.mode_combo.currentText(),
            "mic_device": mic_data if mic_data is not None else -1,
            "mic_device_name": self.mic_combo.currentText()
            if mic_data not in (None, -1)
            else "",
            "starts_muted": self.check_mic_muted.isChecked(),
            "multi_cam_mode": self.check_multi_cam.isChecked(),
            "hide_toolbar": self.check_hide_toolbar.isChecked(),
            "hide_launcher_on_start": self.check_hide_on_start.isChecked(),
            "minimize_to_tray": self.check_minimize_to_tray.isChecked(),
            "sidebar_collapsed": self._sidebar_collapsed,
            "snap_to_edges": self.check_snap_edges.isChecked(),
            "keep_within_screen": self.check_keep_within_screen.isChecked(),
            "keep_camera_on_avatar": self.check_keep_cam_avatar.isChecked(),
            "hotkey_focus_only": self.check_hotkey_focus_only.isChecked(),
            "auto_start_camera": self.check_auto_start.isChecked(),
            "freeze_brb_mode": self.check_freeze_brb_mode.isChecked(),
            "freeze_brb_text": self.freeze_brb_text_input.text().strip() or "Volto já",
            "exclude_from_capture": self.check_exclude_capture.isChecked(),
            "check_updates_on_start": self.check_updates_on_start.isChecked(),
            "audio_sensitivity": self.audio_sensitivity_slider.value() / 10.0,
            "audio_threshold": self.mic_level_threshold,
            "hotkeys": self.all_configs.get("hotkeys", DEFAULT_HOTKEYS),
        }

    def save_current_launcher_settings(self):
        global_updates = self._collect_live_settings()

        cam_idx = self.cam_combo.currentData()
        mode_key = None
        mode_updates = None
        if cam_idx is not None and cam_idx != -1:
            cam_name = self.cam_combo.currentText()
            mode = self.mode_combo.currentText()
            mode_key = f"{cam_name}_{mode}"
            min_s = min_base_size_for_mode(mode, MIN_WIDGET_SIZE)
            try:
                size = max(
                    min_s, min(MAX_WIDGET_SIZE, int(self.size_input.text()))
                )
            except (ValueError, TypeError):
                size = max(min_s, 300)

            prev_mode = self.all_configs.get(mode_key, {})
            mode_updates = {
                "size": size,
                "zoom": self.zoom_slider.value(),
                "pan_x": self.pan_x_slider.value(),
                "pan_y": self.pan_slider.value(),
                "mirror": self.check_mirror.isChecked(),
            }
            # Preserva x/y apenas se o usuário já posicionou este widget antes
            if isinstance(prev_mode, dict) and "x" in prev_mode and "y" in prev_mode:
                mode_updates["x"] = prev_mode["x"]
                mode_updates["y"] = prev_mode["y"]

        self.config_manager.update_many(
            global_updates=global_updates,
            mode_key=mode_key,
            mode_updates=mode_updates,
        )
        self.all_configs = self.config_manager.configs
        self._update_widget_dirty_state()

    def _sync_open_pips(self):
        if not self.active_pips:
            return
        payload = self._collect_live_settings()
        if not self.check_sync_avatar_live.isChecked():
            for key in (
                "avatar_path",
                "avatar_talking_path",
                "avatar_pngtuber_bounce",
                "selected_avatar_id",
                "avatars",
                "use_avatar",
                "avatar_zoom",
                "avatar_pan_x",
                "avatar_pan_y",
                "avatar_mirror",
                "avatar_mode",
                "avatar_size",
                "avatar_border_mode",
                "avatar_border_color",
                "avatar_item_bg_mode",
                "avatar_item_bg_color",
                "avatar_item_bg_color_2",
                "avatar_item_bg_image",
            ):
                payload.pop(key, None)
        payload["target_cam_index"] = self.cam_combo.currentData()
        payload["zoom"] = self.zoom_slider.value()
        payload["pan_x"] = self.pan_x_slider.value()
        payload["pan_y"] = self.pan_slider.value()
        min_s = self._current_min_size()
        try:
            payload["size"] = max(
                min_s, min(MAX_WIDGET_SIZE, int(self.size_input.text()))
            )
        except (ValueError, TypeError):
            pass
        for pip in list(self.active_pips):
            try:
                pip.apply_live_settings(payload)
            except RuntimeError:
                pass

    def apply_mode_preview(self, *_args):
        mode = self.mode_combo.currentText()
        cam_name = self.cam_combo.currentText()
        mode_key = f"{cam_name}_{mode}"
        self._update_size_bounds_hint()
        min_s = min_base_size_for_mode(mode, MIN_WIDGET_SIZE)

        mode_cfg = self.config_manager.get_mode_config(mode_key, mode)
        with block_signals(
            self.size_input,
            self.zoom_slider,
            self.pan_slider,
            self.pan_x_slider,
            self.check_mirror,
        ):
            saved_size = max(
                min_s,
                min(MAX_WIDGET_SIZE, int(mode_cfg.get("size", 300))),
            )
            self.size_input.setText(str(saved_size))
            zoom_v = int(mode_cfg.get("zoom", 100))
            pan_y_v = int(mode_cfg.get("pan_y", 50))
            pan_x_v = int(mode_cfg.get("pan_x", 50))
            self.zoom_slider.setValue(zoom_v)
            self.pan_slider.setValue(pan_y_v)
            self.pan_x_slider.setValue(pan_x_v)
            self.check_mirror.setChecked(
                bool(mode_cfg.get("mirror", self.all_configs.get("mirror_video", True)))
            )
            self.update_zoom_label(zoom_v)
            self.update_pan_label(pan_y_v)
            self.update_pan_x_label(pan_x_v)

    # ==========================================
    # Preview Assíncrono (CameraWorker + Avatar Cache)
    # ==========================================

    def _get_effective_preview_mode(self) -> str:
        if (
            self.btn_preview_avatar.isChecked()
            and self._cached_avatar_pixmap is not None
        ):
            av_mode = self._current_avatar_mode()
            if av_mode in SUPPORTED_MODES:
                return av_mode
        return self.mode_combo.currentText()

    def _get_effective_preview_border_mode(self) -> str:
        if (
            self.btn_preview_avatar.isChecked()
            and self._cached_avatar_pixmap is not None
        ):
            av_mode = self._current_avatar_border_mode()
            if av_mode in (AVATAR_BORDER_MODE_SOLID, AVATAR_BORDER_MODE_AUDIO):
                return av_mode
        return self.border_mode_combo.currentText()

    def _get_effective_preview_border_color(self) -> str:
        if self._get_effective_preview_border_mode() == AVATAR_BORDER_MODE_AUDIO:
            if self.check_mic_muted.isChecked():
                return "#e74c3c"
            active_col = self.audio_active_color_input.text().strip() or "#2ecc71"
            idle_col = self.audio_idle_color_input.text().strip() or "#2d2d2d"
            return (
                active_col
                if self._current_mic_level > self.mic_level_threshold
                else idle_col
            )
        if (
            self.btn_preview_avatar.isChecked()
            and self._cached_avatar_pixmap is not None
            and self._current_avatar_border_mode() == AVATAR_BORDER_MODE_SOLID
        ):
            av_color = self.avatar_color_input.text().strip()
            if av_color:
                return av_color
        return self.color_input.text().strip() or "#5B7CFA"

    def _get_effective_preview_border_style(self) -> str:
        if self._get_effective_preview_border_mode() == AVATAR_BORDER_MODE_AUDIO:
            return BORDER_STYLE_SOLID
        return self.border_style_combo.currentText()

    def _get_effective_preview_glow_color(self) -> str:
        if (
            self.check_audio_glow.isChecked()
            and self._get_effective_preview_border_mode() == AVATAR_BORDER_MODE_AUDIO
            and not self.check_mic_muted.isChecked()
            and self._current_mic_level > self.mic_level_threshold
        ):
            return self.audio_active_color_input.text().strip() or "#2ecc71"
        return ""

    def _reserve_preview_effect_pad(self) -> bool:
        # Reserva padding externo constante na pré-visualização para evitar que o widget
        # mude de tamanho ao marcar/desmarcar 'Brilho ao falar (Glow)' ou 'Sombra projetada'
        return True

    def _get_effective_preview_avatar_bg(self) -> tuple[str, str, str, QPixmap | None, str]:
        item_mode = self._current_avatar_bg_mode()
        if item_mode in AVATAR_BG_GLOBAL_UI_OPTIONS:
            bg_mode = item_mode
            bg_c1 = (
                self.avatar_item_bg_color_input.text().strip()
                or self.avatar_bg_color_input.text().strip()
                or "#161A24"
            )
            bg_c2 = (
                self.avatar_item_bg_color_2_input.text().strip()
                or self.avatar_bg_color_2_input.text().strip()
                or "#5B7CFA"
            )
            bg_img = self._avatar_item_bg_image_path or self._avatar_bg_image_path
        else:
            bg_mode = self.avatar_bg_mode_combo.currentText()
            bg_c1 = self.avatar_bg_color_input.text().strip() or "#161A24"
            bg_c2 = self.avatar_bg_color_2_input.text().strip() or "#5B7CFA"
            bg_img = self._avatar_bg_image_path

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
        return bg_mode, bg_c1, bg_c2, bg_pix, (bg_img if bg_mode == AVATAR_BG_MODE_IMAGE else "")

    def _apply_preview_opacity(self, pixmap: QPixmap) -> QPixmap:
        pct = self.widget_opacity_slider.value()
        if pct >= 100 or pixmap.isNull():
            return pixmap
        from PyQt6.QtGui import QPainter

        out = QPixmap(pixmap.size())
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        p.setOpacity(max(0.15, min(1.0, pct / 100.0)))
        p.drawPixmap(0, 0, pixmap)
        p.end()
        return out

    def _get_effective_preview_size(self) -> int:
        mode = self._get_effective_preview_mode()
        min_s = min_base_size_for_mode(mode, MIN_WIDGET_SIZE)
        if (
            self.btn_preview_avatar.isChecked()
            and self._cached_avatar_pixmap is not None
            and self._selected_avatar_id
        ):
            return max(min_s, self._current_avatar_size())
        try:
            return max(min_s, min(MAX_WIDGET_SIZE, int(self.size_input.text())))
        except (ValueError, TypeError):
            return max(min_s, 300)

    def _get_preview_render_size(self) -> tuple[int, int, bool]:
        """
        Retorna (w, h, is_clamped) da pré-visualização refletindo o Tamanho Base real,
        limitado ao espaço disponível no palco para nunca estourar a interface.
        """
        mode = self._get_effective_preview_mode()
        base_size = self._get_effective_preview_size()

        avail_w = max(120, self.preview_label.width() - 8)
        avail_h = max(120, self.preview_label.height() - 8)
        real_w, real_h = compute_dimensions(base_size, mode)
        p_w, p_h = compute_preview_dimensions(
            avail_w, avail_h, mode, base_size=base_size
        )
        return p_w, p_h, (p_w < real_w or p_h < real_h)

    def _get_camera_preview_render_size(self) -> tuple[int, int]:
        """Retorna as dimensões (w, h) da câmera no palco, independente do avatar ativo."""
        mode = self.mode_combo.currentText()
        min_s = min_base_size_for_mode(mode, MIN_WIDGET_SIZE)
        try:
            base_size = max(min_s, min(MAX_WIDGET_SIZE, int(self.size_input.text())))
        except (ValueError, TypeError):
            base_size = max(min_s, 300)
        avail_w = max(120, self.preview_label.width() - 8)
        avail_h = max(120, self.preview_label.height() - 8)
        return compute_preview_dimensions(avail_w, avail_h, mode, base_size=base_size)

    def _push_preview_params(self):
        if self.preview_worker is None:
            return
        p_w, p_h = self._get_camera_preview_render_size()
        self.preview_worker.update_params(
            zoom=self.zoom_slider.value(),
            pan_x=self.pan_x_slider.value(),
            pan_y=self.pan_slider.value(),
            target_w=p_w,
            target_h=p_h,
            mirror=self.check_mirror.isChecked(),
            brightness=self.brightness_slider.value(),
            contrast=self.contrast_slider.value(),
            saturation=self.saturation_slider.value(),
            video_filter=self.video_filter_combo.currentText(),
            vbg_mode=self.vbg_mode_combo.currentText(),
            vbg_engine=self.vbg_engine_combo.currentText(),
            vbg_blur=self.vbg_blur_slider.value(),
            vbg_color=self.vbg_color_input.text().strip() or "#161A24",
            vbg_color_2=self.vbg_color_2_input.text().strip() or "#5B7CFA",
            vbg_image=self._virtual_bg_image_path,
            vbg_chroma_color=self.vbg_chroma_color_input.text().strip() or "#00ff00",
            vbg_chroma_tolerance=self.vbg_chroma_tol_slider.value(),
            rotation=int(self.rotation_combo.currentData() or 0),
            auto_framing=self.check_auto_framing.isChecked(),
        )

    def stop_preview(self):
        if self.preview_worker is not None:
            self.preview_worker.stop()
            self.preview_worker = None
        self._last_preview_image = None

    def restart_preview(self, *_args):
        if not self.isVisible():
            return
        self.stop_preview()

        cam_idx = self.cam_combo.currentData()

        use_avatar = self.btn_preview_avatar.isChecked() and bool(
            self._cached_avatar_pixmap
        )
        if use_avatar:
            self._redraw_preview_now()

        if cam_idx is not None and cam_idx != -1:
            cam_w, cam_h = self._get_camera_preview_render_size()
            self.preview_worker = CameraWorker(
                cam_index=cam_idx,
                zoom=self.zoom_slider.value(),
                pan_x=self.pan_x_slider.value(),
                pan_y=self.pan_slider.value(),
                target_w=cam_w,
                target_h=cam_h,
                mirror=self.check_mirror.isChecked(),
                fps=30,
                brightness=self.brightness_slider.value(),
                contrast=self.contrast_slider.value(),
                saturation=self.saturation_slider.value(),
                video_filter=self.video_filter_combo.currentText(),
                vbg_mode=self.vbg_mode_combo.currentText(),
                vbg_engine=self.vbg_engine_combo.currentText(),
                vbg_blur=self.vbg_blur_slider.value(),
                vbg_color=self.vbg_color_input.text().strip() or "#161A24",
                vbg_color_2=self.vbg_color_2_input.text().strip() or "#5B7CFA",
                vbg_image=self._virtual_bg_image_path,
                vbg_chroma_color=self.vbg_chroma_color_input.text().strip()
                or "#00ff00",
                vbg_chroma_tolerance=self.vbg_chroma_tol_slider.value(),
                rotation=int(self.rotation_combo.currentData() or 0),
                auto_framing=self.check_auto_framing.isChecked(),
            )
            self.preview_worker.frame_ready.connect(self._on_preview_frame_ready)
            self.preview_worker.status_changed.connect(self._on_preview_status_changed)
            if use_avatar:
                self.preview_worker.set_paused(True, release_device=False)
            self.preview_worker.start()
        elif not use_avatar:
            self._set_status_pill("● SEM CÂMERA", COLORS["text_muted"])
            self.preview_label.setPixmap(QPixmap())
            self.preview_label.setText("Nenhuma câmera disponível")

    def _on_preview_frame_ready(self, qimage: QImage):
        try:
            self._last_preview_image = qimage
            if not (self.btn_preview_avatar.isChecked() and self._cached_avatar_pixmap):
                self._set_status_pill("● AO VIVO", COLORS["success"])
                self._paint_preview_image(qimage)
        finally:
            if self.preview_worker is not None:
                self.preview_worker.mark_frame_consumed()

    def _on_preview_status_changed(self, connected: bool, message: str):
        if not connected and not (
            self.btn_preview_avatar.isChecked() and self._cached_avatar_pixmap
        ):
            self._set_status_pill("● SEM SINAL", COLORS["warning"])
            self.preview_label.setPixmap(QPixmap())
            self.preview_label.setText(message or "Câmera sem sinal de vídeo")

    def _paint_preview_image(self, qimage: QImage):
        mode = self.mode_combo.currentText()
        p_w, p_h = self._get_camera_preview_render_size()
        border_color = self._get_effective_preview_border_color()
        border_width = max(2.0, self.border_width_slider.value() * 0.75)
        show_border = self.check_show_border.isChecked()

        pixmap = VideoProcessor.create_masked_pixmap(
            qimage,
            p_w,
            p_h,
            mode,
            border_color,
            border_width=border_width,
            show_border=show_border,
            corner_radius=self.corner_radius_slider.value(),
            border_style=self._get_effective_preview_border_style(),
            border_color_2=self.color_2_input.text().strip() or "#A855F7",
            border_gradient_angle=self._effective_preview_grad_angle(),
            drop_shadow=self.check_drop_shadow.isChecked(),
            glow_color=self._get_effective_preview_glow_color(),
            reserve_effect_pad=self._reserve_preview_effect_pad(),
            show_mute_badge=(
                self.check_show_mute_badge.isChecked()
                and self.check_mic_muted.isChecked()
            ),
            lower_third_enabled=self.check_lower_third.isChecked(),
            lower_third_title=self.lower_third_title_input.text().strip(),
            lower_third_subtitle=self.lower_third_subtitle_input.text().strip(),
            lower_third_color=self.lower_third_color_input.text().strip() or "#0F1117",
            custom_mask_pixmap=self._effective_preview_custom_mask(),
        )
        self.preview_label.setText("")
        self.preview_label.setPixmap(self._apply_preview_opacity(pixmap))

    def _redraw_preview_now(self):
        mode = self._get_effective_preview_mode()
        p_w, p_h, _ = self._get_preview_render_size()
        use_avatar = self.btn_preview_avatar.isChecked()
        avatar_path = self._current_avatar_path()
        if avatar_path != self._cached_avatar_path:
            self._load_cached_avatar(avatar_path)
        self._sync_preview_avatar_movie()

        if use_avatar and self._cached_avatar_pixmap is not None:
            self._set_status_pill("● AVATAR", COLORS["accent"])
            border_color = self._get_effective_preview_border_color()
            border_style = self._get_effective_preview_border_style()
            border_color_2 = self.color_2_input.text().strip() or "#A855F7"
            grad_angle = self._effective_preview_grad_angle()
            border_width = max(2.0, self.border_width_slider.value() * 0.75)
            show_border = self.check_show_border.isChecked()
            corner_radius = self.corner_radius_slider.value()
            drop_shadow = self.check_drop_shadow.isChecked()
            glow_color = self._get_effective_preview_glow_color()
            reserve_pad = self._reserve_preview_effect_pad()
            mute_badge = (
                self.check_show_mute_badge.isChecked()
                and self.check_mic_muted.isChecked()
            )
            lt_on = self.check_lower_third.isChecked()
            lt_title = self.lower_third_title_input.text().strip()
            lt_sub = self.lower_third_subtitle_input.text().strip()
            lt_col = self.lower_third_color_input.text().strip() or "#0F1117"
            mask_pix = self._effective_preview_custom_mask()
            widget_op = self.widget_opacity_slider.value()
            bg_mode, bg_c1, bg_c2, bg_pix, bg_img_key = (
                self._get_effective_preview_avatar_bg()
            )
            av_zoom = self.avatar_zoom_slider.value()
            av_pan_x = self.avatar_pan_x_slider.value()
            av_pan_y = self.avatar_pan_slider.value()
            av_mirror = self.check_avatar_mirror.isChecked()

            render_key = (
                self._cached_avatar_path,
                av_zoom,
                av_pan_x,
                av_pan_y,
                av_mirror,
                p_w,
                p_h,
                mode,
                border_color,
                border_style,
                border_color_2,
                grad_angle,
                border_width,
                show_border,
                corner_radius,
                drop_shadow,
                glow_color,
                reserve_pad,
                mute_badge,
                lt_on,
                lt_title,
                lt_sub,
                lt_col,
                self._custom_mask_path,
                widget_op,
                bg_mode,
                bg_c1,
                bg_c2,
                bg_img_key,
            )
            if (
                render_key != self._cached_avatar_render_key
                or self._cached_avatar_rendered is None
            ):
                qimage = process_avatar(
                    self._cached_avatar_pixmap,
                    av_zoom,
                    av_pan_x,
                    av_pan_y,
                    p_w,
                    p_h,
                    mirror=av_mirror,
                )
                rendered = VideoProcessor.create_masked_pixmap(
                    qimage,
                    p_w,
                    p_h,
                    mode,
                    border_color,
                    border_width=border_width,
                    show_border=show_border,
                    corner_radius=corner_radius,
                    border_style=border_style,
                    border_color_2=border_color_2,
                    border_gradient_angle=grad_angle,
                    drop_shadow=drop_shadow,
                    glow_color=glow_color,
                    reserve_effect_pad=reserve_pad,
                    bg_mode=bg_mode,
                    bg_color=bg_c1,
                    bg_color_2=bg_c2,
                    bg_pixmap=bg_pix,
                    show_mute_badge=mute_badge,
                    lower_third_enabled=lt_on,
                    lower_third_title=lt_title,
                    lower_third_subtitle=lt_sub,
                    lower_third_color=lt_col,
                    custom_mask_pixmap=mask_pix,
                )
                self._cached_avatar_rendered = self._apply_preview_opacity(rendered)
                self._cached_avatar_render_key = render_key

            self.preview_label.setText("")
            self.preview_label.setPixmap(self._cached_avatar_rendered)
        elif self._last_preview_image is not None:
            self._set_status_pill("● AO VIVO", COLORS["success"])
            self._paint_preview_image(self._last_preview_image)
        elif self.cam_combo.currentData() in (None, -1):
            self._set_status_pill("● SEM CÂMERA", COLORS["text_muted"])
            self.preview_label.setPixmap(QPixmap())
            self.preview_label.setText("Nenhuma câmera disponível")

    # ==========================================
    # Eventos de Tela e System Tray
    # ==========================================

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_dark_titlebar(self)
        if self.tray_icon is not None and not self._has_locked_pip():
            self.tray_icon.hide()
        self._sync_active_pips_ui()
        # Contorna bug do qwindows (SW_SHOWDEFAULT herdando SW_SHOWMAXIMIZED ao exibir/reexibir)
        # no próximo ciclo do event loop, sem interferir na composição inicial do DWM
        QTimer.singleShot(0, self._apply_saved_window_geometry)
        self.restart_preview()
        self._sync_mic_preview_state()
        self._sync_preview_grad_timer()
        self._sync_preview_avatar_movie()
        if (
            self.check_updates_on_start.isChecked()
            and self._update_worker is None
            and not os.environ.get("PYTEST_CURRENT_TEST")
        ):
            QTimer.singleShot(2500, lambda: self.check_for_updates(silent=True))

    def _apply_saved_window_geometry(self):
        """Reaplica estado (normal/maximizado), tamanho e posição exatos após o Qt exibir a janela."""
        if not self.isVisible():
            return
        self._restoring_geometry = True
        try:
            if self._was_maximized:
                if not self.isMaximized():
                    self.showMaximized()
            else:
                force_windows_normal_state(self)
                if self.isMaximized() or self.isMinimized():
                    self.showNormal()
                if self.size() != self._normal_size:
                    self.resize(self._normal_size)
                vx, vy = get_valid_window_pos(
                    self._normal_pos.x(),
                    self._normal_pos.y(),
                    self._normal_size.width(),
                    self._normal_size.height(),
                )
                if self.pos().x() != vx or self.pos().y() != vy:
                    self.move(vx, vy)
            apply_windows_dark_titlebar(self)
        finally:
            self._restoring_geometry = False

    def hideEvent(self, event):
        super().hideEvent(event)
        self._preview_grad_timer.stop()
        self._stop_preview_avatar_movie()
        self._save_launcher_position()
        self.stop_preview()
        self._stop_mic_preview()

    def _capture_normal_geometry(self):
        """Registra posição e tamanho normais somente quando a janela não está maximizada/minimizada."""
        if (
            not self._restoring_geometry
            and self.isVisible()
            and not self.isMaximized()
            and not self.isMinimized()
        ):
            self._normal_pos = self.pos()
            self._normal_size = self.size()

    def moveEvent(self, event):
        super().moveEvent(event)
        if self._restoring_geometry:
            return
        self._capture_normal_geometry()
        if self.isVisible():
            self._pos_save_timer.start(300)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._restoring_geometry:
            return
        self._capture_normal_geometry()
        if self.isVisible():
            self._pos_save_timer.start(300)

    def _save_launcher_position(self):
        if (
            not self._restoring_geometry
            and self.isVisible()
            and not self.isMinimized()
        ):
            self._was_maximized = self.isMaximized()
            self._capture_normal_geometry()
        self.config_manager.update_many(
            global_updates={
                "launcher_x": self._normal_pos.x(),
                "launcher_y": self._normal_pos.y(),
                "launcher_w": self._normal_size.width(),
                "launcher_h": self._normal_size.height(),
                "launcher_maximized": self._was_maximized,
            }
        )

    def closeEvent(self, event):
        self._stop_mic_preview()
        self.stop_preview()
        if not self._is_resetting:
            self.save_current_launcher_settings()
            self._save_launcher_position()
            self.config_manager.save_now()
        minimize_to_tray = (
            self.check_minimize_to_tray.isChecked()
            if (self.tray_icon is not None and not self._is_resetting)
            else False
        )
        if minimize_to_tray and self.active_pips:
            event.ignore()
            self._was_maximized = self.isMaximized()
            self.hide()
            if self.tray_icon is not None:
                self.tray_icon.show()
        else:
            for pip in list(self.active_pips):
                try:
                    pip.close()
                except Exception:  # noqa: BLE001, S110
                    pass
            self.active_pips.clear()
            SharedAudioManager.stop_all()
            if hasattr(self, "hotkey_manager"):
                self.hotkey_manager.cleanup()
            if self.tray_icon is not None:
                self.tray_icon.hide()
            super().closeEvent(event)

    def restore_from_tray(self):
        """Restaura o Launcher exatamente na posição, tamanho e estado (normal/maximizado) anteriores."""
        if self.tray_icon is not None:
            self.tray_icon.hide()

        self._restoring_geometry = True
        try:
            if self._was_maximized:
                self.showMaximized()
            else:
                self.show()
                force_windows_normal_state(self)
                self.showNormal()
                self.resize(self._normal_size)
                vx, vy = get_valid_window_pos(
                    self._normal_pos.x(),
                    self._normal_pos.y(),
                    self._normal_size.width(),
                    self._normal_size.height(),
                )
                self.move(vx, vy)
        finally:
            self._restoring_geometry = False

        QTimer.singleShot(0, self._apply_saved_window_geometry)
        self.activateWindow()
        self.raise_()

    def _tray_toggle_visibility(self):
        for pip in list(self.active_pips):
            try:
                pip.toggle_visibility()
            except RuntimeError:
                pass

    def _tray_toggle_avatar(self):
        for pip in list(self.active_pips):
            try:
                pip.toggle_avatar()
            except RuntimeError:
                pass

    def _tray_toggle_mic(self):
        for pip in list(self.active_pips):
            try:
                pip.toggle_mic()
            except RuntimeError:
                pass

    def _get_click_through_hotkey_display(self) -> str:
        hotkeys = self.all_configs.get("hotkeys", DEFAULT_HOTKEYS)
        raw = hotkeys.get("toggle_click_through", "alt+l") if isinstance(hotkeys, dict) else "alt+l"
        return format_hotkey_display(raw) if raw else ""

    def _has_locked_pip(self) -> bool:
        for pip in list(self.active_pips):
            try:
                if getattr(pip, "click_through", False):
                    return True
            except RuntimeError:
                pass
        return False

    def _sync_active_pips_ui(self):
        has_pips = bool(self.active_pips)
        has_locked = self._has_locked_pip()
        hk_disp = self._get_click_through_hotkey_display()
        if hasattr(self, "btn_unlock_click_through"):
            label = (
                f"Destravar Click-Through ({hk_disp})"
                if hk_disp
                else "Destravar Click-Through"
            )
            self.btn_unlock_click_through.setText(label)
            self.btn_unlock_click_through.setVisible(has_locked)
        if hasattr(self, "btn_close_pips"):
            self.btn_close_pips.setText(
                "Fechar Câmeras Ativas"
                if len(self.active_pips) > 1
                else "Fechar Câmera Ativa"
            )
            self.btn_close_pips.setVisible(has_pips)
        if self.tray_icon is not None:
            self.tray_icon.set_click_through_state(has_locked, hk_disp)

    def on_pip_click_through_changed(self, pip_obj):
        """Sincroniza bandeja, notificação e botão de destravar quando Click-Through muda."""
        self._sync_active_pips_ui()
        if getattr(pip_obj, "click_through", False) and self.tray_icon is not None:
            self.tray_icon.show()
            self.tray_icon.notify_click_through(
                True, self._get_click_through_hotkey_display()
            )

    def unlock_all_click_through(self):
        """Desativa o modo Click-Through em todos os widgets ativos travados."""
        for pip in list(self.active_pips):
            try:
                if getattr(pip, "click_through", False):
                    pip.toggle_click_through()
            except RuntimeError:
                pass
        self._sync_active_pips_ui()

    def close_all_pips(self):
        """Fecha todos os widgets flutuantes ativos e restaura a pré-visualização."""
        for pip in list(self.active_pips):
            try:
                pip.close()
            except Exception:  # noqa: BLE001, S110
                pass
        self.active_pips.clear()
        self._sync_active_pips_ui()
        if self.isVisible():
            self.restart_preview()
        else:
            self.restore_from_tray()

    def _tray_toggle_click_through(self):
        for pip in list(self.active_pips):
            try:
                pip.toggle_click_through()
            except RuntimeError:
                pass
        self._sync_active_pips_ui()

    def _tray_apply_widget_preset(self, widget_id: str):
        """Aplica um preset da Biblioteca de Widgets diretamente a partir do System Tray."""
        if widget_id:
            self.apply_widget_preset(widget_id)

    def cycle_next_widget_preset(self) -> str:
        """Alterna ciclicamente para o próximo preset salvo na Biblioteca de Widgets."""
        widgets = WidgetManager.get_widgets(self.all_configs)
        if not widgets:
            return ""
        ids = [str(w.get("id", "")) for w in widgets if w.get("id")]
        if not ids:
            return ""
        if self._selected_widget_id in ids:
            next_idx = (ids.index(self._selected_widget_id) + 1) % len(ids)
        else:
            next_idx = 0
        next_id = ids[next_idx]
        self.apply_widget_preset(next_id)
        return next_id

    def quit_application(self):
        self._preview_grad_timer.stop()
        self._stop_preview_avatar_movie()
        if self._update_worker is not None and self._update_worker.isRunning():
            self._update_worker.wait(500)
        for pip in list(self.active_pips):
            try:
                pip.close()
            except Exception:  # noqa: BLE001, S110
                pass
        self.active_pips.clear()
        self.stop_preview()
        self._stop_mic_preview()
        self.save_current_launcher_settings()
        self._save_launcher_position()
        self.config_manager.save_now()
        SharedAudioManager.stop_all()
        if hasattr(self, "hotkey_manager"):
            self.hotkey_manager.cleanup()
        if self.tray_icon is not None:
            self.tray_icon.hide()
        QGuiApplication.quit()

    # ==========================================
    # Instanciação e Ciclo de Vida de PiPs
    # ==========================================

    def _get_available_cameras(self):
        active_indices = {
            pip.cam_index for pip in self.active_pips if pip.cam_index >= 0
        }
        available = []
        for i in range(self.cam_combo.count()):
            name = self.cam_combo.itemText(i)
            idx = self.cam_combo.itemData(i)
            if idx is not None and idx >= 0 and idx not in active_indices:
                available.append((name, idx))
        return available

    def remove_pip_from_list(self, pip_obj):
        if pip_obj in self.active_pips:
            logger.info("Removendo câmera %s da lista ativa.", pip_obj.cam_index)
            self.active_pips.remove(pip_obj)
        self._sync_active_pips_ui()
        self.preview_label.clear()
        if self.isVisible():
            available = self._get_available_cameras()
            if available:
                next_name, _ = available[0]
                combo_idx = self.cam_combo.findText(next_name)
                if combo_idx != -1:
                    self._apply_widget_settings_to_preview(pip_obj, combo_idx)
                    return
        if not self.active_pips and self.isVisible():
            self.restart_preview()

    def _apply_widget_settings_to_preview(self, pip_obj, combo_idx):
        with block_signals(
            self.cam_combo,
            self.mode_combo,
            self.size_input,
            self.color_input,
            self.border_mode_combo,
            self.mic_combo,
            self.check_mic_muted,
            self.zoom_slider,
            self.pan_slider,
            self.pan_x_slider,
            self.check_mirror,
            self.rotation_combo,
            self.check_auto_framing,
            self.check_show_border,
            self.border_width_slider,
            self.btn_preview_avatar,
            self.check_use_avatar,
            self.avatar_mode_combo,
            self.avatar_size_input,
            self.avatar_zoom_slider,
            self.avatar_pan_slider,
            self.avatar_pan_x_slider,
            self.check_avatar_mirror,
            self.avatar_border_mode_combo,
            self.avatar_color_input,
        ):
            self.cam_combo.setCurrentIndex(combo_idx)
            try:
                self.mode_combo.setCurrentText(pip_obj.mode)
            except RuntimeError:
                pass
            self.size_input.setText(str(pip_obj.base_width))
            self.zoom_slider.setValue(pip_obj.zoom)
            self.pan_slider.setValue(pip_obj.pan_y)
            self.pan_x_slider.setValue(pip_obj.pan_x)
            self.check_mirror.setChecked(pip_obj.mirror_video)
            self.color_input.setText(pip_obj.border_color)
            self.color_swatches.set_active_color(pip_obj.border_color)
            bw = int(pip_obj.border_width)
            self.border_width_slider.setValue(bw)
            self.border_width_label.setText(f"{bw}px")
            self._load_cached_avatar(pip_obj.avatar_path)
            pip_av_id = str(getattr(pip_obj, "avatar_id", "") or "").strip()
            if pip_av_id:
                self._selected_avatar_id = pip_av_id
            self.btn_preview_avatar.setChecked(pip_obj.use_avatar)
            self.check_use_avatar.setChecked(pip_obj.use_avatar)
            self.avatar_mode_combo.setCurrentText(
                avatar_mode_to_ui_label(str(getattr(pip_obj, "avatar_mode", "") or ""))
            )
            av_sz = getattr(pip_obj, "avatar_size", None)
            if isinstance(av_sz, int):
                self.avatar_size_input.setText(str(av_sz))
            self.avatar_zoom_slider.setValue(pip_obj.avatar_zoom)
            self.avatar_zoom_label.setText(f"{pip_obj.avatar_zoom / 100:.1f}x")
            self.avatar_pan_slider.setValue(pip_obj.avatar_pan_y)
            self.avatar_pan_x_slider.setValue(pip_obj.avatar_pan_x)
            self.check_avatar_mirror.setChecked(
                bool(getattr(pip_obj, "avatar_mirror", False))
            )
            av_b_mode = str(getattr(pip_obj, "avatar_border_mode", "") or "")
            av_b_color = str(getattr(pip_obj, "avatar_border_color", "") or "")
            self.avatar_border_mode_combo.setCurrentText(
                border_mode_to_ui_label(av_b_mode)
            )
            if av_b_color:
                self.avatar_color_input.setText(av_b_color)
                self.avatar_color_swatches.set_active_color(av_b_color)
            self.update_avatar_pan_label(pip_obj.avatar_pan_y)
            self.update_avatar_pan_x_label(pip_obj.avatar_pan_x)
            try:
                self.border_mode_combo.setCurrentText(pip_obj.border_mode)
            except RuntimeError:
                pass
            self.check_show_border.setChecked(pip_obj.show_border)
            self.check_mic_muted.setChecked(pip_obj.is_mic_muted)
            self.update_zoom_label(pip_obj.zoom)
            self.update_pan_label(pip_obj.pan_y)
            self.update_pan_x_label(pip_obj.pan_x)

        self._update_avatar_border_controls()
        self._refresh_avatar_gallery()
        self._update_widget_dirty_state()
        self._sync_live_preview_chrome()
        self.restart_preview()

    def start_pip(self):
        is_multi = self.check_multi_cam.isChecked()
        cam_idx = self.cam_combo.currentData()
        if cam_idx is None or cam_idx == -1:
            return

        if not is_multi:
            for pip in list(self.active_pips):
                try:
                    pip.close()
                except Exception:  # noqa: BLE001, S110
                    pass
            self.active_pips.clear()
        else:
            for pip in list(self.active_pips):
                try:
                    if pip.cam_index == cam_idx:
                        pip.activateWindow()
                        pip.show()
                        return
                except RuntimeError:
                    self.active_pips.remove(pip)

        self.stop_preview()
        cam_name = self.cam_combo.currentText()
        mode = self.mode_combo.currentText()
        mode_key = f"{cam_name}_{mode}"

        min_s = min_base_size_for_mode(mode, MIN_WIDGET_SIZE)
        try:
            size = max(
                min_s, min(MAX_WIDGET_SIZE, int(self.size_input.text()))
            )
        except (ValueError, TypeError):
            size = max(min_s, 300)

        self.save_current_launcher_settings()

        use_avatar_default = self.btn_preview_avatar.isChecked()
        av_mode = self._current_avatar_mode()
        av_size = (
            self._current_avatar_size() if self._selected_avatar_id else None
        )
        eff_mode = (
            av_mode
            if (use_avatar_default and av_mode in SUPPORTED_MODES)
            else mode
        )
        eff_mode_key = f"{cam_name}_{eff_mode}"
        initial_base = (
            av_size if (use_avatar_default and av_size is not None) else size
        )
        eff_size = max(min_base_size_for_mode(eff_mode, MIN_WIDGET_SIZE), initial_base)
        w, h = compute_dimensions(eff_size, eff_mode)
        own_cfg = self.config_manager.configs.get(
            eff_mode_key, self.config_manager.configs.get(mode_key, {})
        )
        pos_x, pos_y = get_valid_window_pos(
            own_cfg.get("x"), own_cfg.get("y"), w, h
        )
        if self.check_keep_within_screen.isChecked():
            pos_x, pos_y = clamp_rect_to_screens(pos_x, pos_y, w, h)

        mic_data = self.mic_combo.currentData()
        av_border_mode = self._current_avatar_border_mode()
        av_border_color = (
            self.avatar_color_input.text().strip()
            if av_border_mode == AVATAR_BORDER_MODE_SOLID
            else ""
        )
        av_bg_mode = self._current_avatar_bg_mode()
        av_bg_c1 = (
            self.avatar_item_bg_color_input.text().strip()
            if av_bg_mode in (AVATAR_BG_MODE_SOLID, AVATAR_BG_MODE_GRADIENT)
            else ""
        )
        av_bg_c2 = (
            self.avatar_item_bg_color_2_input.text().strip()
            if av_bg_mode == AVATAR_BG_MODE_GRADIENT
            else ""
        )
        av_bg_img = (
            self._avatar_item_bg_image_path
            if av_bg_mode == AVATAR_BG_MODE_IMAGE
            else ""
        )
        self.pip = PipCameraWidget(
            size_val=size,
            cam_index=cam_idx,
            launcher=self,
            mode=mode,
            mode_key=mode_key,
            pos_x=pos_x,
            pos_y=pos_y,
            zoom=self.zoom_slider.value(),
            pan_x=self.pan_x_slider.value(),
            pan_y=self.pan_slider.value(),
            border_color=self.color_input.text().strip() or "#5B7CFA",
            avatar_path=self._current_avatar_path(),
            avatar_talking_path=self._avatar_talking_path,
            avatar_pngtuber_bounce=self.check_avatar_pngtuber_bounce.isChecked(),
            avatar_id=self._selected_avatar_id,
            use_avatar_default=use_avatar_default,
            border_mode=self.border_mode_combo.currentText(),
            mic_device=mic_data if mic_data is not None else -1,
            starts_muted=self.check_mic_muted.isChecked(),
            hide_toolbar=self.check_hide_toolbar.isChecked(),
            show_border=self.check_show_border.isChecked(),
            avatar_zoom=self.avatar_zoom_slider.value(),
            avatar_pan_x=self.avatar_pan_x_slider.value(),
            avatar_pan_y=self.avatar_pan_slider.value(),
            avatar_mirror=self.check_avatar_mirror.isChecked(),
            avatar_mode=av_mode,
            avatar_size=av_size,
            avatar_border_mode=av_border_mode,
            avatar_border_color=av_border_color,
            cam_name=cam_name,
            border_width=self.border_width_slider.value(),
            border_style=self.border_style_combo.currentText(),
            border_color_2=self.color_2_input.text().strip() or "#A855F7",
            border_gradient_angle=self.gradient_angle_slider.value(),
            border_gradient_animate=self.check_border_grad_animate.isChecked(),
            border_gradient_speed=self.grad_speed_slider.value(),
            audio_idle_color=self.audio_idle_color_input.text().strip() or "#2d2d2d",
            audio_active_color=self.audio_active_color_input.text().strip()
            or "#2ecc71",
            audio_glow=self.check_audio_glow.isChecked(),
            audio_reactive_pulse=self.check_audio_reactive_pulse.isChecked(),
            corner_radius=self.corner_radius_slider.value(),
            drop_shadow=self.check_drop_shadow.isChecked(),
            widget_opacity=self.widget_opacity_slider.value(),
            click_through_opacity=self.ct_opacity_slider.value(),
            show_mute_badge=self.check_show_mute_badge.isChecked(),
            lower_third_enabled=self.check_lower_third.isChecked(),
            lower_third_title=self.lower_third_title_input.text().strip(),
            lower_third_subtitle=self.lower_third_subtitle_input.text().strip(),
            lower_third_color=self.lower_third_color_input.text().strip() or "#0F1117",
            custom_mask_path=self._custom_mask_path,
            avatar_bg_mode=self.avatar_bg_mode_combo.currentText(),
            avatar_bg_color=self.avatar_bg_color_input.text().strip() or "#161A24",
            avatar_bg_color_2=self.avatar_bg_color_2_input.text().strip() or "#5B7CFA",
            avatar_bg_image=self._avatar_bg_image_path,
            avatar_item_bg_mode=av_bg_mode,
            avatar_item_bg_color=av_bg_c1,
            avatar_item_bg_color_2=av_bg_c2,
            avatar_item_bg_image=av_bg_img,
            video_brightness=self.brightness_slider.value(),
            video_contrast=self.contrast_slider.value(),
            video_saturation=self.saturation_slider.value(),
            video_filter=self.video_filter_combo.currentText(),
            virtual_bg_mode=self.vbg_mode_combo.currentText(),
            virtual_bg_engine=self.vbg_engine_combo.currentText(),
            virtual_bg_blur=self.vbg_blur_slider.value(),
            virtual_bg_color=self.vbg_color_input.text().strip() or "#161A24",
            virtual_bg_color_2=self.vbg_color_2_input.text().strip() or "#5B7CFA",
            virtual_bg_image=self._virtual_bg_image_path,
            virtual_bg_chroma_color=self.vbg_chroma_color_input.text().strip()
            or "#00ff00",
            virtual_bg_chroma_tolerance=self.vbg_chroma_tol_slider.value(),
            mirror_video=self.check_mirror.isChecked(),
            camera_rotation=int(self.rotation_combo.currentData() or 0),
            auto_framing=self.check_auto_framing.isChecked(),
            freeze_brb_mode=self.check_freeze_brb_mode.isChecked(),
            freeze_brb_text=self.freeze_brb_text_input.text().strip() or "Volto já",
            exclude_from_capture=self.check_exclude_capture.isChecked(),
            snap_to_edges=self.check_snap_edges.isChecked(),
            keep_within_screen=self.check_keep_within_screen.isChecked(),
            click_through=False,
            keep_camera_on_avatar=self.check_keep_cam_avatar.isChecked(),
            hotkey_focus_only=self.check_hotkey_focus_only.isChecked(),
        )

        current_pip = self.pip
        self.pip.destroyed.connect(lambda: self.remove_pip_from_list(current_pip))

        self.active_pips.append(self.pip)
        self.pip.show()
        self._sync_active_pips_ui()

        if is_multi:
            available = self._get_available_cameras()
            if available:
                next_name, _ = available[0]
                self.preview_label.clear()
                combo_idx = self.cam_combo.findText(next_name)
                if combo_idx != -1:
                    self.cam_combo.setCurrentIndex(combo_idx)
            else:
                self._set_status_pill("● EM USO", COLORS["warning"])
                self.preview_label.setPixmap(QPixmap())
                self.preview_label.setText(
                    "Todas as câmeras estão em uso.\nFeche um widget para liberar."
                )
        elif self.check_hide_on_start.isChecked():
            self._was_maximized = self.isMaximized()
            self._capture_normal_geometry()
            self._save_launcher_position()
            self.hide()
            if self.tray_icon is not None and self.check_minimize_to_tray.isChecked():
                self.tray_icon.show()
        else:
            # Mantém o Launcher aberto permitindo ajustes ao vivo no widget ativo
            self._set_status_pill("● WIDGET ATIVO", COLORS["accent"])
            self.preview_label.setPixmap(QPixmap())
            self.preview_label.setText(
                "Câmera ativa no widget flutuante.\n"
                "Ajustes feitos aqui aplicam ao vivo."
            )

    # ==========================================
    # Factory Reset
    # ==========================================

    @staticmethod
    def _restart_application() -> bool:
        """Inicia uma nova instância desacoplada do aplicativo (dev ou executável PyInstaller)."""
        import sys

        if getattr(sys, "frozen", False):
            program = sys.executable
            args = list(sys.argv[1:])
        else:
            program = sys.executable
            script = os.path.abspath(sys.argv[0]) if sys.argv else ""
            args = [script, *sys.argv[1:]] if script else list(sys.argv[1:])
        return bool(QProcess.startDetached(program, args, os.getcwd()))

    def confirm_reset_settings(self):
        reply = ModernMessageDialog.question(
            self,
            "Confirmar Reset",
            "Deseja realmente apagar todas as configurações e avatares?\n"
            "Isso não pode ser desfeito.\n"
            "O aplicativo será reiniciado após a operação.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
            confirm_text="Apagar e Reiniciar",
            cancel_text="Cancelar",
            destructive=True,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.perform_reset()

    def perform_reset(self):
        self._is_resetting = True
        try:
            self._pos_save_timer.stop()
            self.stop_preview()
            self._stop_mic_preview()

            if hasattr(self.config_manager, "_save_timer"):
                self.config_manager._save_timer.stop()

            for pip in list(self.active_pips):
                try:
                    pip.close()
                except Exception:  # noqa: BLE001, S110
                    pass
            self.active_pips.clear()
            SharedAudioManager.stop_all()
            if hasattr(self, "hotkey_manager"):
                self.hotkey_manager.cleanup()

            # Fecha handlers de log antes de apagar BASE_DIR (evita WinError 32 em pipcam.log)
            shutdown_logging()

            if os.path.exists(BASE_DIR):
                shutil.rmtree(BASE_DIR)

            ModernMessageDialog.information(
                self,
                "Reset concluído",
                "As configurações foram apagadas.\nO aplicativo será reiniciado.",
                confirm_text="Reiniciar",
            )
            self._restart_application()
            self.close()
            QGuiApplication.quit()
        except Exception as e:  # noqa: BLE001
            self._is_resetting = False
            ModernMessageDialog.critical(self, "Erro", f"Erro ao resetar: {e}")
