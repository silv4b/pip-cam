import os

from PyQt6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    pyqtProperty,  # type: ignore[attr-defined]
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QFontMetrics, QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from classes.core.avatar_manager import AVATAR_BORDER_MODE_AUDIO
from classes.core.video_processor import (
    BORDER_STYLE_GRADIENT,
    BORDER_STYLE_SOLID,
    SUPPORTED_MODES,
    VideoProcessor,
    compute_preview_dimensions,
)
from classes.ui.icons import get_icon, get_svg_pixmap
from classes.ui.modern_widgets import HoverAnimatedButton, _lerp_color
from classes.ui.theme import COLORS, apply_windows_dark_titlebar, get_app_stylesheet


def _short_mode_label(mode: str) -> str:
    if not mode:
        return "Círculo"
    return mode.split(" ", 1)[0]


def _effective_widget_shape_and_size(settings: dict) -> tuple[str, int]:
    mode = str(settings.get("mode", "Círculo") or "Círculo")
    size = int(settings.get("size", 300) or 300)
    if settings.get("use_avatar"):
        av_mode = str(settings.get("avatar_mode", "") or "")
        if av_mode in SUPPORTED_MODES:
            mode = av_mode
        av_size = settings.get("avatar_size")
        if isinstance(av_size, int) and av_size > 0:
            size = av_size
    if mode not in SUPPORTED_MODES:
        mode = "Círculo"
    return mode, size


def _effective_widget_border(settings: dict) -> tuple[str, str, str, str, int, bool]:
    use_avatar = bool(settings.get("use_avatar", False))
    av_b_mode = str(settings.get("avatar_border_mode", "") or "")
    av_b_color = str(settings.get("avatar_border_color", "") or "")
    if use_avatar and av_b_mode in ("Cor Sólida", AVATAR_BORDER_MODE_AUDIO):
        b_mode = av_b_mode
    else:
        b_mode = str(settings.get("border_mode", "Cor Sólida") or "Cor Sólida")

    show_border = bool(settings.get("show_border", True))
    if b_mode == AVATAR_BORDER_MODE_AUDIO:
        color_1 = str(settings.get("audio_active_color", "#2ecc71") or "#2ecc71")
        return b_mode, color_1, color_1, BORDER_STYLE_SOLID, 45, show_border

    if use_avatar and av_b_mode == "Cor Sólida" and av_b_color:
        color_1 = av_b_color
    else:
        color_1 = str(settings.get("border_color", "#5b7cfa") or "#5b7cfa")
    color_2 = str(settings.get("border_color_2", "#a855f7") or "#a855f7")
    style = str(settings.get("border_style", BORDER_STYLE_SOLID) or BORDER_STYLE_SOLID)
    angle = int(settings.get("border_gradient_angle", 45) or 45)
    return b_mode, color_1, color_2, style, angle, show_border


class WidgetTileWidget(QFrame):
    """
    Cartão individual da Biblioteca de Widgets no estilo Studio Dark:
    - Miniatura real do preview (ou fallback vetorial fiel ao formato/borda)
    - Nome elidido + metadados compactos (formato e tamanho)
    - Indicador de alterações pendentes (dirty dot) quando modificado no preview
    - Animação de hover e botão discreto de remoção no canto superior direito
    """

    selected = pyqtSignal(str)
    remove_requested = pyqtSignal(str)

    TILE_W = 132
    TILE_H = 152
    THUMB_SIZE = 74

    def __init__(
        self,
        widget_data: dict,
        *,
        is_selected: bool = False,
        is_dirty: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.widget_id: str = widget_data["id"]
        self._widget_data: dict = dict(widget_data)
        self._is_selected = bool(is_selected)
        self._is_dirty = bool(is_dirty)
        self._hover_progress = 0.0
        self._hovered = False

        self._thumb_pixmap: QPixmap | None = None
        self._thumb_logical_w: int = self.THUMB_SIZE
        self._thumb_logical_h: int = self.THUMB_SIZE
        self._thumb_cache_key: tuple | None = None

        self.setFixedSize(self.TILE_W, self.TILE_H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

        self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.btn_remove = QPushButton(self)
        self.btn_remove.setFixedSize(20, 20)
        self.btn_remove.move(self.TILE_W - 25, 5)
        self.btn_remove.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_remove.setToolTip("Remover widget da biblioteca")
        self.btn_remove.setIcon(get_icon("x", color="#CBD5E1", size=11))
        self.btn_remove.setIconSize(QSize(11, 11))
        self.btn_remove.setStyleSheet(
            """
            QPushButton {
                background-color: rgba(15, 17, 23, 210);
                border: 1px solid rgba(255, 255, 255, 28);
                border-radius: 10px;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #EF4444;
                border: 1px solid #F87171;
            }
            """
        )
        self.btn_remove.clicked.connect(
            lambda: self.remove_requested.emit(self.widget_id)
        )
        self.btn_remove.hide()

        self.update_widget(widget_data, is_selected=is_selected, is_dirty=is_dirty)

    def _get_hover_progress(self) -> float:
        return self._hover_progress

    def _set_hover_progress(self, value: float):
        self._hover_progress = max(0.0, min(1.0, float(value)))
        self.update()

    hoverProgress = pyqtProperty(
        float, fget=_get_hover_progress, fset=_set_hover_progress
    )

    def _animate_hover(self, target: float, duration: int):
        self._hover_anim.stop()
        self._hover_anim.setDuration(duration)
        self._hover_anim.setStartValue(self._hover_progress)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def _rebuild_thumbnail(self):
        settings = self._widget_data.get("settings") or {}
        thumb_path = str(self._widget_data.get("thumbnail", "") or "").strip()
        thumb_mtime = 0
        if thumb_path and os.path.isfile(thumb_path):
            try:
                thumb_mtime = int(os.path.getmtime(thumb_path) * 1000)
            except OSError:
                thumb_mtime = 0

        shape_mode, _ = _effective_widget_shape_and_size(settings)
        b_mode, b_c1, b_c2, b_style, b_angle, show_border = _effective_widget_border(
            settings
        )
        use_avatar = bool(settings.get("use_avatar", False))
        corner_radius = int(settings.get("corner_radius", 25) or 25)

        key = (
            thumb_path,
            thumb_mtime,
            shape_mode,
            b_mode,
            b_c1,
            b_c2,
            b_style,
            b_angle,
            show_border,
            use_avatar,
            corner_radius,
        )
        if key == self._thumb_cache_key and self._thumb_pixmap is not None:
            return
        self._thumb_cache_key = key

        # 1. Usa a miniatura PNG real capturada do preview quando disponível
        if thumb_path and os.path.isfile(thumb_path):
            raw_pix = QPixmap(thumb_path)
            if not raw_pix.isNull():
                scaled = raw_pix.scaled(
                    self.THUMB_SIZE * 2,
                    self.THUMB_SIZE * 2,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                scaled.setDevicePixelRatio(2.0)
                self._thumb_logical_w = max(1, round(scaled.width() / 2.0))
                self._thumb_logical_h = max(1, round(scaled.height() / 2.0))
                self._thumb_pixmap = scaled
                return

        # 2. Fallback estilizado mantendo exatamente formato, borda e modo do widget
        thumb_w, thumb_h = compute_preview_dimensions(
            self.THUMB_SIZE, self.THUMB_SIZE, shape_mode
        )
        self._thumb_logical_w = thumb_w
        self._thumb_logical_h = thumb_h
        render_w, render_h = thumb_w * 2, thumb_h * 2

        base_img = QImage(render_w, render_h, QImage.Format.Format_ARGB32_Premultiplied)
        base_img.fill(QColor("#22283A"))
        p = QPainter(base_img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        icon_name = "user" if use_avatar else "camera"
        icon_size = max(18, min(render_w, render_h) // 2)
        icon_pix = get_svg_pixmap(icon_name, color="#94A3B8", size=icon_size)
        p.drawPixmap(
            (render_w - icon_size) // 2,
            (render_h - icon_size) // 2,
            icon_pix,
        )
        p.end()

        pix = VideoProcessor.create_masked_pixmap(
            base_img,
            render_w,
            render_h,
            shape_mode,
            b_c1,
            border_width=6.0,
            show_border=show_border,
            corner_radius=max(0, round(corner_radius * 0.6)),
            border_style=(
                BORDER_STYLE_GRADIENT
                if b_style == BORDER_STYLE_GRADIENT
                else BORDER_STYLE_SOLID
            ),
            border_color_2=b_c2,
            border_gradient_angle=b_angle,
        )
        pix.setDevicePixelRatio(2.0)
        self._thumb_pixmap = pix

    def update_widget(
        self,
        widget_data: dict,
        *,
        is_selected: bool | None = None,
        is_dirty: bool | None = None,
    ):
        self._widget_data = dict(widget_data)
        if is_selected is not None:
            self._is_selected = bool(is_selected)
        if is_dirty is not None:
            self._is_dirty = bool(is_dirty)

        settings = self._widget_data.get("settings") or {}
        mode, size = _effective_widget_shape_and_size(settings)
        name = self._widget_data.get("name", "Widget")
        mode_tag = "Avatar" if settings.get("use_avatar") else "Câmera"
        tip = f"{name}\n{mode_tag} · {mode} · {size}px"
        if self._is_dirty:
            tip += "\n(Modificado no preview)"
        self.setToolTip(tip)

        self._rebuild_thumbnail()
        self.btn_remove.setVisible(self._hovered or self._is_selected)
        self.update()

    def set_selected(self, selected: bool, is_dirty: bool | None = None):
        changed = False
        if self._is_selected != bool(selected):
            self._is_selected = bool(selected)
            changed = True
        if is_dirty is not None and self._is_dirty != bool(is_dirty):
            self._is_dirty = bool(is_dirty)
            changed = True
        if changed:
            self.btn_remove.setVisible(self._hovered or self._is_selected)
            self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.btn_remove.show()
        self._animate_hover(1.0, 130)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        if not self._is_selected:
            self.btn_remove.hide()
        self._animate_hover(0.0, 100)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.widget_id)
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        t = self._hover_progress

        if self._is_selected:
            bg = _lerp_color(QColor("#1E2845"), QColor("#243154"), t * 0.4)
            bd = QColor(COLORS["warning"] if self._is_dirty else COLORS["accent"])
            pen_w = 1.8
        else:
            bg = _lerp_color(QColor("#1B202E"), QColor("#232A3C"), t)
            bd = _lerp_color(QColor(255, 255, 255, 18), QColor("#435072"), t)
            pen_w = 1.1

        painter.setBrush(bg)
        pen = QPen(bd)
        pen.setWidthF(pen_w)
        painter.setPen(pen)
        painter.drawRoundedRect(rect, 11.0, 11.0)

        # Ponto âmbar discreto no canto superior esquerdo quando há alterações pendentes
        if self._is_selected and self._is_dirty:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(COLORS["warning"]))
            painter.drawEllipse(9, 9, 8, 8)

        # Miniatura centralizada na caixa THUMB_SIZE x THUMB_SIZE
        thumb_box_x = (self.width() - self.THUMB_SIZE) // 2
        thumb_box_y = 14
        if self._thumb_pixmap is not None and not self._thumb_pixmap.isNull():
            draw_x = thumb_box_x + (self.THUMB_SIZE - self._thumb_logical_w) // 2
            draw_y = thumb_box_y + (self.THUMB_SIZE - self._thumb_logical_h) // 2
            painter.drawPixmap(draw_x, draw_y, self._thumb_pixmap)

        settings = self._widget_data.get("settings") or {}
        b_mode, _, _, _, _, _ = _effective_widget_border(settings)

        # Badge de modo (Avatar em azul ou Áudio em verde) no canto inferior direito da miniatura
        if settings.get("use_avatar"):
            badge_x = thumb_box_x + self.THUMB_SIZE - 18
            badge_y = thumb_box_y + self.THUMB_SIZE - 18
            painter.setPen(QPen(QColor("#161A24"), 2.0))
            painter.setBrush(QColor(COLORS["accent"]))
            painter.drawEllipse(badge_x, badge_y, 18, 18)
            user_pix = get_svg_pixmap("user", color="#FFFFFF", size=10)
            painter.drawPixmap(badge_x + 4, badge_y + 4, user_pix)
        elif b_mode == AVATAR_BORDER_MODE_AUDIO:
            badge_x = thumb_box_x + self.THUMB_SIZE - 18
            badge_y = thumb_box_y + self.THUMB_SIZE - 18
            painter.setPen(QPen(QColor("#161A24"), 2.0))
            painter.setBrush(QColor(COLORS["success"]))
            painter.drawEllipse(badge_x, badge_y, 18, 18)
            mic_pix = get_svg_pixmap("mic", color="#FFFFFF", size=10)
            painter.drawPixmap(badge_x + 4, badge_y + 4, mic_pix)

        # Nome do widget (elidido)
        name = self._widget_data.get("name", "Widget")
        font = self.font()
        font.setPointSize(9)
        font.setWeight(600 if self._is_selected else 500)
        painter.setFont(font)
        fm = QFontMetrics(font)
        elided = fm.elidedText(name, Qt.TextElideMode.ElideRight, self.width() - 16)
        painter.setPen(
            QColor("#FFFFFF" if self._is_selected else COLORS["text_primary"])
        )
        name_rect = QRectF(
            8.0, thumb_box_y + self.THUMB_SIZE + 8.0, self.width() - 16.0, 20.0
        )
        painter.drawText(
            name_rect,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            elided,
        )

        # Subtítulo com formato e tamanho (ex.: "Círculo · 300px")
        shape_mode, size = _effective_widget_shape_and_size(settings)
        sub_text = f"{_short_mode_label(shape_mode)} · {size}px"
        sub_font = self.font()
        sub_font.setPointSize(8)
        sub_font.setWeight(500)
        painter.setFont(sub_font)
        sub_fm = QFontMetrics(sub_font)
        elided_sub = sub_fm.elidedText(
            sub_text, Qt.TextElideMode.ElideRight, self.width() - 16
        )
        painter.setPen(QColor(COLORS["text_muted"]))
        sub_rect = QRectF(
            8.0, thumb_box_y + self.THUMB_SIZE + 28.0, self.width() - 16.0, 18.0
        )
        painter.drawText(
            sub_rect,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            elided_sub,
        )
        painter.end()


class _EmptyWidgetLibraryState(QFrame):
    """Área clicável exibida quando ainda não há widgets salvos na biblioteca."""

    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(148)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 22, 20, 22)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(get_svg_pixmap("layers", color=COLORS["accent"], size=24))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("Nenhum widget salvo")
        title.setStyleSheet(
            f"font-size: 13px; font-weight: 600; color: {COLORS['text_primary']};"
        )
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        sub = QLabel(
            "Configure o preview ao lado e clique em 'Salvar Widget' (ou clique aqui) "
            "para guardar um preset completo."
        )
        sub.setObjectName("FieldHint")
        sub.setWordWrap(True)
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(icon_lbl)
        layout.addWidget(title)
        layout.addWidget(sub)

        self.setStyleSheet(
            "_EmptyWidgetLibraryState { "
            "background-color: rgba(255, 255, 255, 0.02); "
            "border: 1.5px dashed rgba(255, 255, 255, 0.14); border-radius: 10px; }"
            "_EmptyWidgetLibraryState:hover { "
            "background-color: rgba(91, 124, 250, 0.07); "
            f"border-color: {COLORS['accent']}; }}"
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class WidgetGalleryWidget(QWidget):
    """Galeria responsiva de widgets salvos com grade fluida e seleção instantânea."""

    widget_selected = pyqtSignal(str)
    widget_remove_requested = pyqtSignal(str)
    save_current_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self._widgets: list[dict] = []
        self._selected_id: str = ""
        self._dirty_id: str = ""
        self._tiles: dict[str, WidgetTileWidget] = {}
        self._ordered_tiles: list[WidgetTileWidget] = []
        self._current_cols: int = 3

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(0)

        self._empty_zone = _EmptyWidgetLibraryState(self)
        self._empty_zone.clicked.connect(self.save_current_clicked.emit)
        self._root.addWidget(self._empty_zone)

        self._grid_container = QFrame(self)
        self._grid_container.setObjectName("WidgetGridContainer")
        self._grid_layout = QGridLayout(self._grid_container)
        self._grid_layout.setContentsMargins(4, 4, 4, 6)
        self._grid_layout.setSpacing(10)
        self._grid_layout.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        self._root.addWidget(self._grid_container)
        self._grid_container.hide()
        self.setMinimumHeight(self._empty_zone.minimumHeight())

    def _compute_columns(self) -> int:
        avail = max(self.width(), 320)
        return max(2, min(5, (avail + 10) // (WidgetTileWidget.TILE_W + 10)))

    def _relayout_grid(self):
        while self._grid_layout.count():
            self._grid_layout.takeAt(0)
        cols = self._compute_columns()
        self._current_cols = cols
        for idx, tile in enumerate(self._ordered_tiles):
            row = idx // cols
            col = idx % cols
            self._grid_layout.addWidget(tile, row, col)
        rows = max(1, (len(self._ordered_tiles) + cols - 1) // cols)
        req_h = rows * WidgetTileWidget.TILE_H + max(0, rows - 1) * 10 + 12
        self._grid_container.setMinimumHeight(req_h)
        self.setMinimumHeight(req_h)
        self._grid_container.updateGeometry()
        self.updateGeometry()

    def set_widgets(
        self,
        widgets: list[dict],
        selected_id: str,
        *,
        dirty_id: str = "",
    ):
        self._widgets = [dict(w) for w in widgets]
        self._selected_id = selected_id or ""
        self._dirty_id = dirty_id or ""

        if not self._widgets:
            for tile in self._ordered_tiles:
                tile.deleteLater()
            self._tiles.clear()
            self._ordered_tiles.clear()
            self._grid_container.hide()
            self._empty_zone.show()
            self.setMinimumHeight(self._empty_zone.minimumHeight())
            self.updateGeometry()
            return

        self._empty_zone.hide()
        self._grid_container.show()

        new_ids = {w["id"] for w in self._widgets}
        for old_id in list(self._tiles.keys()):
            if old_id not in new_ids:
                tile = self._tiles.pop(old_id)
                tile.deleteLater()

        ordered: list[WidgetTileWidget] = []
        for widget_data in self._widgets:
            w_id = widget_data["id"]
            is_sel = w_id == self._selected_id
            is_dirty = is_sel and (w_id == self._dirty_id)
            tile = self._tiles.get(w_id)
            if tile is None:
                tile = WidgetTileWidget(
                    widget_data,
                    is_selected=is_sel,
                    is_dirty=is_dirty,
                    parent=self._grid_container,
                )
                tile.selected.connect(self.widget_selected.emit)
                tile.remove_requested.connect(self.widget_remove_requested.emit)
                self._tiles[w_id] = tile
            else:
                tile.update_widget(widget_data, is_selected=is_sel, is_dirty=is_dirty)
            ordered.append(tile)

        self._ordered_tiles = ordered
        self._relayout_grid()

    def update_tile(
        self,
        widget_data: dict,
        *,
        is_selected: bool | None = None,
        is_dirty: bool | None = None,
    ):
        w_id = widget_data.get("id", "")
        tile = self._tiles.get(w_id)
        if tile is not None:
            tile.update_widget(widget_data, is_selected=is_selected, is_dirty=is_dirty)

    def set_dirty_id(self, dirty_id: str):
        self._dirty_id = dirty_id or ""
        for w_id, tile in self._tiles.items():
            is_sel = w_id == self._selected_id
            tile.set_selected(is_sel, is_dirty=(is_sel and w_id == self._dirty_id))

    def tile_count(self) -> int:
        return len(self._ordered_tiles)

    def get_tile(self, widget_id: str) -> WidgetTileWidget | None:
        return self._tiles.get(widget_id)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._ordered_tiles:
            new_cols = self._compute_columns()
            if new_cols != self._current_cols:
                self._relayout_grid()


class WidgetNameDialog(QDialog):
    """Modal Studio Dark para nomear um novo widget ao salvar na biblioteca."""

    def __init__(
        self,
        suggested_name: str,
        *,
        title: str = "Salvar Widget na Biblioteca",
        subtitle: str = "Dê um nome para guardar todas as configurações atuais do preview.",
        confirm_text: str = "Salvar Widget",
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setStyleSheet(get_app_stylesheet())
        self.setModal(True)
        self.setMinimumWidth(400)
        self.setMaximumWidth(480)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(14)

        card = QFrame()
        card.setObjectName("SettingsCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(10)

        header_row = QHBoxLayout()
        header_row.setSpacing(10)
        icon_badge = QLabel()
        icon_badge.setFixedSize(36, 36)
        icon_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_badge.setPixmap(get_svg_pixmap("save", color=COLORS["accent"], size=18))
        icon_badge.setStyleSheet(
            "background-color: rgba(91, 124, 250, 0.16); border-radius: 18px; border: none;"
        )

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(2)
        title_lbl = QLabel(title)
        title_lbl.setStyleSheet(
            f"font-size: 14px; font-weight: 700; color: {COLORS['text_primary']};"
        )
        sub_lbl = QLabel(subtitle)
        sub_lbl.setObjectName("FieldHint")
        sub_lbl.setWordWrap(True)
        title_col.addWidget(title_lbl)
        title_col.addWidget(sub_lbl)

        header_row.addWidget(icon_badge, 0, Qt.AlignmentFlag.AlignTop)
        header_row.addLayout(title_col, 1)
        card_layout.addLayout(header_row)

        self.name_input = QLineEdit()
        self.name_input.setFixedHeight(36)
        self.name_input.setPlaceholderText("Ex.: Reunião Clean, Live Neon, Avatar 16:9")
        self.name_input.setText(suggested_name)
        self.name_input.selectAll()
        self.name_input.textChanged.connect(self._on_text_changed)
        self.name_input.returnPressed.connect(self._try_accept)
        card_layout.addWidget(self.name_input)

        root.addWidget(card)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(8)
        footer.addStretch()

        self.btn_cancel = HoverAnimatedButton(
            "Cancelar",
            bg=COLORS["bg_input"],
            hover_bg=COLORS["bg_input_hover"],
            pressed_bg="#1B202E",
            border="#2A3042",
            hover_border="#424D6B",
            text_color=COLORS["text_primary"],
            hover_text_color="#FFFFFF",
            radius=8,
        )
        self.btn_cancel.setFixedHeight(34)
        self.btn_cancel.setMinimumWidth(92)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_confirm = HoverAnimatedButton(
            confirm_text,
            bg=COLORS["accent"],
            hover_bg=COLORS["accent_hover"],
            pressed_bg=COLORS["accent_pressed"],
            border="#00000000",
            hover_border="#00000000",
            text_color="#FFFFFF",
            hover_text_color="#FFFFFF",
            radius=8,
        )
        self.btn_confirm.setStyleSheet("font-size: 13px; font-weight: 600;")
        self.btn_confirm.setFixedHeight(34)
        self.btn_confirm.setMinimumWidth(118)
        self.btn_confirm.clicked.connect(self._try_accept)
        self.btn_confirm.setDefault(True)

        footer.addWidget(self.btn_cancel)
        footer.addWidget(self.btn_confirm)
        root.addLayout(footer)

        self._on_text_changed(self.name_input.text())
        apply_windows_dark_titlebar(self)

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_dark_titlebar(self)
        self.name_input.setFocus()
        self.name_input.selectAll()

    def _on_text_changed(self, text: str):
        self.btn_confirm.setEnabled(bool(text.strip()))

    def _try_accept(self):
        if self.name_input.text().strip():
            self.accept()

    def get_name(self) -> str:
        return self.name_input.text().strip()
