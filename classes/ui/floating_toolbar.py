from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from classes.core.hotkey_manager import format_hotkey_display
from classes.ui.icons import get_icon

_BASE_BTN_STYLE = """
    QPushButton {{
        background-color: {bg};
        color: white;
        border-radius: {radius}px;
        border: 1px solid {border};
        padding: 0px;
    }}
    QPushButton:hover {{
        background-color: {hover_bg};
        border: 1px solid rgba(255, 255, 255, 110);
    }}
"""


class FloatingToolbar(QWidget):
    """
    Barra de controles flutuante com visual glassmorphic escuro,
    ícones vetoriais SVG (sem emojis), tooltips com atalhos e destaque de estado ativo.
    """

    close_requested = pyqtSignal()
    resize_requested = pyqtSignal(int)
    camera_toggled = pyqtSignal()
    mic_toggled = pyqtSignal()
    avatar_toggled = pyqtSignal()
    format_toggled = pyqtSignal()
    border_mode_toggled = pyqtSignal()
    border_visibility_toggled = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._btn_size = 32
        self._icon_size = 15

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        # Container glassmorphic arredondado
        self._backdrop = QFrame()
        self._backdrop.setStyleSheet(
            "QFrame { background-color: rgba(15, 17, 23, 212); "
            "border: 1px solid rgba(255, 255, 255, 36); border-radius: 14px; }"
        )
        outer.addWidget(self._backdrop)

        self._layout = QVBoxLayout(self._backdrop)
        self._layout.setContentsMargins(6, 6, 6, 6)
        self._layout.setSpacing(5)

        # Linha superior: ajustes visuais e fechar
        self.row1 = QHBoxLayout()
        self.row1.setContentsMargins(0, 0, 0, 0)
        self.row1.setSpacing(4)
        self.row1.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.btn_minus = self._create_btn("minus")
        self.btn_plus = self._create_btn("plus")
        self.btn_format = self._create_btn("frame")
        self.btn_border_vis = self._create_btn("square")
        self.btn_close = self._create_btn(
            "x", bg="rgba(239, 68, 68, 225)", hover_bg="rgba(248, 113, 113, 255)"
        )

        self.row1.addWidget(self.btn_minus)
        self.row1.addWidget(self.btn_plus)
        self.row1.addWidget(self.btn_format)
        self.row1.addWidget(self.btn_border_vis)
        self.row1.addWidget(self.btn_close)

        # Linha inferior: hardware e modos
        self.row2 = QHBoxLayout()
        self.row2.setContentsMargins(0, 0, 0, 0)
        self.row2.setSpacing(4)
        self.row2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.btn_mic = self._create_btn("mic")
        self.btn_avatar = self._create_btn("user")
        self.btn_border_mode = self._create_btn("headphones")
        self.btn_cam = self._create_btn("video")

        self.row2.addWidget(self.btn_mic)
        self.row2.addWidget(self.btn_avatar)
        self.row2.addWidget(self.btn_border_mode)
        self.row2.addWidget(self.btn_cam)

        # Linha extra usada apenas no modo compacto 3 linhas (widgets <= 149px, ex.: 120x120)
        self._row3_widget = QWidget(self._backdrop)
        self._row3_widget.setStyleSheet("background: transparent; border: none;")
        self.row3 = QHBoxLayout(self._row3_widget)
        self.row3.setContentsMargins(0, 0, 0, 0)
        self.row3.setSpacing(4)
        self.row3.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._row3_widget.hide()

        self._layout.addLayout(self.row1)
        self._layout.addLayout(self.row2)
        self._layout.addWidget(self._row3_widget)
        self._layout_key: tuple[bool, bool] = (False, False)

        self._all_buttons = [
            (self.btn_minus, "minus"),
            (self.btn_plus, "plus"),
            (self.btn_format, "frame"),
            (self.btn_border_vis, "square"),
            (self.btn_close, "x"),
            (self.btn_mic, "mic"),
            (self.btn_avatar, "user"),
            (self.btn_border_mode, "headphones"),
            (self.btn_cam, "video"),
        ]
        self._is_mic_muted = False
        self._use_avatar = False
        self._is_audio_mode = False
        self._show_border = True
        self._opacity_effect: QGraphicsOpacityEffect | None = None
        self._fade_anim: QPropertyAnimation | None = None

        self.update_tooltips()

        # Conexões
        self.btn_close.clicked.connect(self.close_requested.emit)
        self.btn_minus.clicked.connect(lambda: self.resize_requested.emit(-20))
        self.btn_plus.clicked.connect(lambda: self.resize_requested.emit(20))
        self.btn_cam.clicked.connect(self.camera_toggled.emit)
        self.btn_mic.clicked.connect(self.mic_toggled.emit)
        self.btn_avatar.clicked.connect(self.avatar_toggled.emit)
        self.btn_format.clicked.connect(self.format_toggled.emit)
        self.btn_border_mode.clicked.connect(self.border_mode_toggled.emit)
        self.btn_border_vis.clicked.connect(self.border_visibility_toggled.emit)

        self.hide()

    def _build_style(
        self,
        bg="rgba(34, 39, 54, 215)",
        hover_bg="rgba(54, 62, 84, 245)",
        border="rgba(255, 255, 255, 28)",
    ) -> str:
        radius = self._btn_size // 2
        return _BASE_BTN_STYLE.format(
            bg=bg,
            hover_bg=hover_bg,
            border=border,
            radius=radius,
        )

    def _create_btn(
        self,
        icon_name: str,
        bg="rgba(34, 39, 54, 215)",
        hover_bg="rgba(54, 62, 84, 245)",
    ):
        btn = QPushButton()
        btn.setFixedSize(self._btn_size, self._btn_size)
        btn.setIcon(get_icon(icon_name, color="#F8FAFC", size=self._icon_size))
        btn.setIconSize(QSize(self._icon_size, self._icon_size))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(self._build_style(bg=bg, hover_bg=hover_bg))
        return btn

    def update_tooltips(self, hotkeys: dict[str, str] | None = None):
        """Atualiza os tooltips de todos os botões refletindo os atalhos configurados."""
        hk = hotkeys or {}

        def _fmt(action: str, default: str) -> str:
            raw = hk.get(action, default)
            disp = format_hotkey_display(raw) if raw else ""
            return f" ({disp})" if disp else ""

        self.btn_minus.setToolTip(f"Diminuir Tamanho{_fmt('resize_down', 'alt+-')}")
        self.btn_plus.setToolTip(f"Aumentar Tamanho{_fmt('resize_up', 'alt+=')}")
        self.btn_format.setToolTip(f"Alternar Formato{_fmt('toggle_format', 'alt+f')}")
        self.btn_border_vis.setToolTip(
            f"Exibir / Ocultar Borda{_fmt('toggle_border_visibility', 'alt+b')}"
        )
        self.btn_close.setToolTip("Fechar Widget (Esc)")
        self.btn_mic.setToolTip(
            f"Mutar / Desmutar Microfone{_fmt('toggle_mic', 'alt+m')}"
        )
        self.btn_avatar.setToolTip(
            f"Alternar Modo Avatar{_fmt('toggle_avatar', 'alt+a')}"
        )
        self.btn_border_mode.setToolTip(
            f"Modo Discord / Áudio{_fmt('toggle_border_mode', 'alt+d')}"
        )
        self.btn_cam.setToolTip(f"Trocar Câmera{_fmt('toggle_camera', 'alt+c')}")

    def update_states(
        self,
        is_mic_muted: bool = False,
        use_avatar: bool = False,
        is_audio_mode: bool = False,
        show_border: bool = True,
    ):
        """Atualiza ícones e cores dos botões para refletir estados ativos."""
        self._is_mic_muted = is_mic_muted
        self._use_avatar = use_avatar
        self._is_audio_mode = is_audio_mode
        self._show_border = show_border
        self.btn_mic.setIcon(
            get_icon(
                "mic-off" if is_mic_muted else "mic",
                color="#FFFFFF",
                size=self._icon_size,
            )
        )
        if is_mic_muted:
            self.btn_mic.setStyleSheet(
                self._build_style(
                    bg="rgba(239, 68, 68, 235)",
                    hover_bg="rgba(248, 113, 113, 255)",
                    border="rgba(255, 255, 255, 110)",
                )
            )
        else:
            self.btn_mic.setStyleSheet(self._build_style())

        if use_avatar:
            self.btn_avatar.setStyleSheet(
                self._build_style(
                    bg="rgba(91, 124, 250, 240)",
                    hover_bg="rgba(112, 142, 255, 255)",
                    border="rgba(255, 255, 255, 120)",
                )
            )
        else:
            self.btn_avatar.setStyleSheet(self._build_style())

        if is_audio_mode:
            self.btn_border_mode.setStyleSheet(
                self._build_style(
                    bg="rgba(46, 204, 113, 225)",
                    hover_bg="rgba(60, 220, 128, 255)",
                    border="rgba(255, 255, 255, 120)",
                )
            )
        else:
            self.btn_border_mode.setStyleSheet(self._build_style())

        if not show_border:
            self.btn_border_vis.setStyleSheet(
                self._build_style(
                    bg="rgba(20, 23, 32, 175)",
                    hover_bg="rgba(48, 54, 72, 220)",
                    border="rgba(255, 255, 255, 18)",
                )
            )
            self.btn_border_vis.setIcon(
                get_icon("square", color="#64748B", size=self._icon_size)
            )
        else:
            self.btn_border_vis.setStyleSheet(self._build_style())
            self.btn_border_vis.setIcon(
                get_icon("square", color="#F8FAFC", size=self._icon_size)
            )

    def _apply_row_layout(self, compact_3rows: bool):
        """Reorganiza os botões em 2 linhas (padrão) ou 3 linhas (3/3/3 ou 3/3/2) para widgets compactos."""
        close_hidden = self.btn_close.isHidden()
        key = (compact_3rows, close_hidden)
        if key == self._layout_key:
            return
        self._layout_key = key

        for lay in (self.row1, self.row2, self.row3):
            while lay.count():
                lay.takeAt(0)

        if compact_3rows:
            if close_hidden:
                r1 = (self.btn_minus, self.btn_plus, self.btn_format, self.btn_close)
                r2 = (self.btn_border_vis, self.btn_border_mode, self.btn_mic)
                r3 = (self.btn_avatar, self.btn_cam)
            else:
                r1 = (self.btn_minus, self.btn_plus, self.btn_close)
                r2 = (self.btn_format, self.btn_border_vis, self.btn_border_mode)
                r3 = (self.btn_mic, self.btn_avatar, self.btn_cam)
            for b in r1:
                self.row1.addWidget(b)
            for b in r2:
                self.row2.addWidget(b)
            for b in r3:
                self.row3.addWidget(b)
            self._row3_widget.show()
        else:
            for b in (
                self.btn_minus,
                self.btn_plus,
                self.btn_format,
                self.btn_border_vis,
                self.btn_close,
            ):
                self.row1.addWidget(b)
            for b in (
                self.btn_mic,
                self.btn_avatar,
                self.btn_border_mode,
                self.btn_cam,
            ):
                self.row2.addWidget(b)
            self._row3_widget.hide()

    def adapt_to_size(
        self, widget_w: int, widget_h: int, mode: str = "Círculo"
    ) -> tuple[int, int]:
        """
        Ajusta botões, ícones e quantidade de linhas para caber confortavelmente:
        - Círculo: modo compacto 3 linhas quando min(w, h) < 200
        - Formatos retangulares (1:1, 4:3, 16:9, 9:16): modo compacto 3 linhas apenas quando w < 170
        """
        min_dim = min(widget_w, widget_h)
        is_circle = mode in ("Círculo", "Hexágono")
        if is_circle:
            compact_3rows = min_dim < 200
            if compact_3rows:
                new_size, new_icon = 20, 10
            elif min_dim < 210:
                new_size, new_icon = 26, 13
            else:
                new_size, new_icon = 32, 15
        else:
            compact_3rows = widget_w < 170
            if compact_3rows:
                new_size, new_icon = 20, 10
            elif widget_w < 210 or widget_h < 110:
                new_size, new_icon = 26, 13
            else:
                new_size, new_icon = 32, 15

        self._apply_row_layout(compact_3rows)

        if new_size != self._btn_size:
            self._btn_size = new_size
            self._icon_size = new_icon
            for btn, icon_name in self._all_buttons:
                btn.setFixedSize(new_size, new_size)
                effective_icon = (
                    "mic-off"
                    if (btn is self.btn_mic and self._is_mic_muted)
                    else icon_name
                )
                btn.setIcon(get_icon(effective_icon, color="#F8FAFC", size=new_icon))
                btn.setIconSize(QSize(new_icon, new_icon))
            self.btn_close.setStyleSheet(
                self._build_style(
                    bg="rgba(239, 68, 68, 225)",
                    hover_bg="rgba(248, 113, 113, 255)",
                )
            )
            for btn in (self.btn_minus, self.btn_plus, self.btn_format, self.btn_cam):
                btn.setStyleSheet(self._build_style())
            # Atualiza border-radius e cores dos 4 botões com estado (evita ficarem quadrados em 26px/20px)
            self.update_states(
                is_mic_muted=self._is_mic_muted,
                use_avatar=self._use_avatar,
                is_audio_mode=self._is_audio_mode,
                show_border=self._show_border,
            )

        def _count_visible(lay: QHBoxLayout) -> int:
            count = 0
            for i in range(lay.count()):
                item = lay.itemAt(i)
                w = item.widget() if item is not None else None
                if w is not None and not w.isHidden():
                    count += 1
            return count

        r1_vis = _count_visible(self.row1)
        r2_vis = _count_visible(self.row2)
        r3_vis = _count_visible(self.row3) if compact_3rows else 0
        cols = max(r1_vis, r2_vis, r3_vis, 1)
        rows = 3 if compact_3rows else 2
        container_w = new_size * cols + 4 * (cols - 1) + 14
        container_h = new_size * rows + 5 * (rows - 1) + 14
        return container_w, container_h

    def _ensure_opacity_effect(self, initial: float) -> QGraphicsOpacityEffect:
        if self._opacity_effect is None:
            self._opacity_effect = QGraphicsOpacityEffect(self)
            self._opacity_effect.setOpacity(initial)
            self.setGraphicsEffect(self._opacity_effect)
        return self._opacity_effect

    def _clear_opacity_effect(self):
        self.setGraphicsEffect(None)
        self._opacity_effect = None

    def fade_in(self):
        """Exibe a toolbar com fade-in suave (135ms) e remove o effect ao concluir."""
        if self._fade_anim is not None:
            self._fade_anim.stop()
        start_val = (
            0.0
            if not self.isVisible()
            else (
                self._opacity_effect.opacity()
                if self._opacity_effect is not None
                else 1.0
            )
        )
        effect = self._ensure_opacity_effect(start_val)
        if not self.isVisible():
            effect.setOpacity(0.0)
            self.show()
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(135)
        anim.setStartValue(effect.opacity())
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(self._clear_opacity_effect)
        self._fade_anim = anim
        anim.start()

    def fade_out(self):
        """Oculta a toolbar com fade-out suave (105ms) e remove o effect ao concluir."""
        if not self.isVisible():
            return
        if self._fade_anim is not None:
            self._fade_anim.stop()
        effect = self._ensure_opacity_effect(1.0)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(105)
        anim.setStartValue(effect.opacity())
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)
        anim.finished.connect(self._on_fade_out_done)
        self._fade_anim = anim
        anim.start()

    def _on_fade_out_done(self):
        self.hide()
        self._clear_opacity_effect()
