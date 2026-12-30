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
from PyQt6.QtGui import QColor, QFontMetrics, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from classes.core.avatar_manager import (
    AVATAR_BG_GLOBAL_UI_OPTIONS,
    AVATAR_BG_MODE_IMAGE,
    AVATAR_BG_MODE_TRANSPARENT,
    AVATAR_BORDER_MODE_AUDIO,
    AVATAR_BORDER_MODE_SOLID,
    VALID_AVATAR_EXTENSIONS,
)
from classes.core.video_processor import (
    SUPPORTED_MODES,
    VideoProcessor,
    compute_preview_dimensions,
    process_avatar,
)
from classes.ui.icons import get_icon, get_svg_pixmap
from classes.ui.modern_widgets import _lerp_color
from classes.ui.theme import COLORS


class AvatarTileWidget(QFrame):
    """
    Cartão individual de avatar para a galeria Studio Dark:
    - Miniatura circular renderizada com zoom, pan, espelhamento e indicador de borda
    - Nome elidido abaixo da foto
    - Animação suave de hover e borda destacada quando selecionado
    - Botão discreto de remoção no canto superior direito
    """

    selected = pyqtSignal(str)
    remove_requested = pyqtSignal(str)

    TILE_W = 108
    TILE_H = 132
    THUMB_SIZE = 66

    def __init__(
        self,
        avatar_data: dict,
        *,
        is_selected: bool = False,
        global_border_color: str = "#5B7CFA",
        global_border_mode: str = "Cor Sólida",
        global_mode: str = "Círculo",
        global_bg_mode: str = AVATAR_BG_MODE_TRANSPARENT,
        global_bg_color: str = "#161A24",
        global_bg_color_2: str = "#5B7CFA",
        global_bg_image: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.avatar_id: str = avatar_data["id"]
        self._avatar_data: dict = dict(avatar_data)
        self._is_selected = bool(is_selected)
        self._global_border_color = global_border_color
        self._global_border_mode = global_border_mode
        self._global_mode = global_mode
        self._global_bg_mode = global_bg_mode
        self._global_bg_color = global_bg_color
        self._global_bg_color_2 = global_bg_color_2
        self._global_bg_image = global_bg_image
        self._hover_progress = 0.0
        self._hovered = False

        self._source_path = ""
        self._source_pixmap: QPixmap | None = None
        self._bg_image_path = ""
        self._bg_pixmap: QPixmap | None = None
        self._thumb_pixmap: QPixmap | None = None
        self._thumb_logical_w: int = self.THUMB_SIZE
        self._thumb_logical_h: int = self.THUMB_SIZE
        self._thumb_cache_key: tuple | None = None

        self.setFixedSize(self.TILE_W, self.TILE_H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

        self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        # Botão de remover flutuante no canto superior direito
        self.btn_remove = QPushButton(self)
        self.btn_remove.setFixedSize(20, 20)
        self.btn_remove.move(self.TILE_W - 25, 5)
        self.btn_remove.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_remove.setToolTip("Remover avatar")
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
            lambda: self.remove_requested.emit(self.avatar_id)
        )
        self.btn_remove.hide()

        self.update_avatar(
            avatar_data,
            is_selected=is_selected,
            global_border_color=global_border_color,
            global_border_mode=global_border_mode,
            global_mode=global_mode,
        )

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

    def _ensure_source_pixmap(self):
        path = self._avatar_data.get("path", "")
        if path == self._source_path and self._source_pixmap is not None:
            return
        self._source_path = path
        if path and os.path.isfile(path):
            pix = QPixmap(path)
            self._source_pixmap = pix if not pix.isNull() else None
        else:
            self._source_pixmap = None

    def _effective_ring_color(self) -> tuple[str, bool]:
        av_mode = self._avatar_data.get("border_mode", "")
        av_color = self._avatar_data.get("border_color", "")
        if av_mode == AVATAR_BORDER_MODE_AUDIO:
            return COLORS["success"], True
        if av_mode == AVATAR_BORDER_MODE_SOLID and av_color:
            return av_color, False
        if self._global_border_mode == AVATAR_BORDER_MODE_AUDIO:
            return COLORS["success"], True
        return self._global_border_color or COLORS["accent"], False

    def _effective_shape_mode(self) -> str:
        av_mode = self._avatar_data.get("mode", "")
        if av_mode in SUPPORTED_MODES:
            return av_mode
        if self._global_mode in SUPPORTED_MODES:
            return self._global_mode
        return "Círculo"

    def _effective_bg(self) -> tuple[str, str, str, str]:
        item_mode = str(self._avatar_data.get("bg_mode", "") or "").strip()
        if item_mode in AVATAR_BG_GLOBAL_UI_OPTIONS:
            return (
                item_mode,
                str(self._avatar_data.get("bg_color", "") or self._global_bg_color),
                str(self._avatar_data.get("bg_color_2", "") or self._global_bg_color_2),
                str(self._avatar_data.get("bg_image", "") or self._global_bg_image),
            )
        return (
            self._global_bg_mode,
            self._global_bg_color,
            self._global_bg_color_2,
            self._global_bg_image,
        )

    def _ensure_bg_pixmap(self, bg_image: str) -> QPixmap | None:
        if not bg_image:
            self._bg_image_path = ""
            self._bg_pixmap = None
            return None
        if bg_image == self._bg_image_path and self._bg_pixmap is not None:
            return self._bg_pixmap
        self._bg_image_path = bg_image
        if os.path.isfile(bg_image):
            pix = QPixmap(bg_image)
            self._bg_pixmap = pix if not pix.isNull() else None
        else:
            self._bg_pixmap = None
        return self._bg_pixmap

    def _rebuild_thumbnail(self):
        self._ensure_source_pixmap()
        ring_color, _ = self._effective_ring_color()
        shape_mode = self._effective_shape_mode()
        bg_mode, bg_color, bg_color_2, bg_image = self._effective_bg()
        key = (
            self._source_path,
            self._avatar_data.get("zoom", 100),
            self._avatar_data.get("pan_x", 50),
            self._avatar_data.get("pan_y", 50),
            bool(self._avatar_data.get("mirror", False)),
            shape_mode,
            ring_color,
            bg_mode,
            bg_color,
            bg_color_2,
            bg_image,
        )
        if key == self._thumb_cache_key and self._thumb_pixmap is not None:
            return
        self._thumb_cache_key = key

        if self._source_pixmap is None:
            self._thumb_pixmap = None
            return

        # Renderiza em 2x para máxima nitidez HiDPI mantendo a proporção do shape
        thumb_w, thumb_h = compute_preview_dimensions(
            self.THUMB_SIZE, self.THUMB_SIZE, shape_mode
        )
        self._thumb_logical_w = thumb_w
        self._thumb_logical_h = thumb_h
        render_w, render_h = thumb_w * 2, thumb_h * 2
        qimg = process_avatar(
            self._source_pixmap,
            int(self._avatar_data.get("zoom", 100)),
            int(self._avatar_data.get("pan_x", 50)),
            int(self._avatar_data.get("pan_y", 50)),
            render_w,
            render_h,
            mirror=bool(self._avatar_data.get("mirror", False)),
        )
        bg_pix = (
            self._ensure_bg_pixmap(bg_image) if bg_mode == AVATAR_BG_MODE_IMAGE else None
        )
        pix = VideoProcessor.create_masked_pixmap(
            qimg,
            render_w,
            render_h,
            shape_mode,
            ring_color,
            border_width=5.0,
            show_border=True,
            bg_mode=bg_mode,
            bg_color=bg_color,
            bg_color_2=bg_color_2,
            bg_pixmap=bg_pix,
        )
        pix.setDevicePixelRatio(2.0)
        self._thumb_pixmap = pix

    def update_avatar(
        self,
        avatar_data: dict,
        *,
        is_selected: bool | None = None,
        global_border_color: str | None = None,
        global_border_mode: str | None = None,
        global_mode: str | None = None,
        global_bg_mode: str | None = None,
        global_bg_color: str | None = None,
        global_bg_color_2: str | None = None,
        global_bg_image: str | None = None,
    ):
        self._avatar_data = dict(avatar_data)
        if is_selected is not None:
            self._is_selected = bool(is_selected)
        if global_border_color is not None:
            self._global_border_color = global_border_color
        if global_border_mode is not None:
            self._global_border_mode = global_border_mode
        if global_mode is not None:
            self._global_mode = global_mode
        if global_bg_mode is not None:
            self._global_bg_mode = global_bg_mode
        if global_bg_color is not None:
            self._global_bg_color = global_bg_color
        if global_bg_color_2 is not None:
            self._global_bg_color_2 = global_bg_color_2
        if global_bg_image is not None:
            self._global_bg_image = global_bg_image

        name = self._avatar_data.get("name", "Avatar")
        self.setToolTip(name)
        self._rebuild_thumbnail()
        self.btn_remove.setVisible(self._hovered or self._is_selected)
        self.update()

    def set_selected(self, selected: bool):
        if self._is_selected != bool(selected):
            self._is_selected = bool(selected)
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
            self.selected.emit(self.avatar_id)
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
            bd = QColor(COLORS["accent"])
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

        # Miniatura centralizada na caixa 66x66 respeitando a proporção do shape
        thumb_box_x = (self.width() - self.THUMB_SIZE) // 2
        thumb_box_y = 14
        if self._thumb_pixmap is not None and not self._thumb_pixmap.isNull():
            draw_x = thumb_box_x + (self.THUMB_SIZE - self._thumb_logical_w) // 2
            draw_y = thumb_box_y + (self.THUMB_SIZE - self._thumb_logical_h) // 2
            painter.drawPixmap(draw_x, draw_y, self._thumb_pixmap)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#262D40"))
            painter.drawEllipse(
                thumb_box_x, thumb_box_y, self.THUMB_SIZE, self.THUMB_SIZE
            )
            ph = get_svg_pixmap("user", color=COLORS["text_muted"], size=24)
            painter.drawPixmap(
                thumb_box_x + (self.THUMB_SIZE - 24) // 2,
                thumb_box_y + (self.THUMB_SIZE - 24) // 2,
                ph,
            )

        # Badge de áudio (pequeno ícone verde) se o avatar usa Sinalizador de Áudio próprio
        if self._avatar_data.get("border_mode") == AVATAR_BORDER_MODE_AUDIO:
            badge_x = thumb_box_x + self.THUMB_SIZE - 18
            badge_y = thumb_box_y + self.THUMB_SIZE - 18
            painter.setPen(QPen(QColor("#161A24"), 2.0))
            painter.setBrush(QColor(COLORS["success"]))
            painter.drawEllipse(badge_x, badge_y, 18, 18)
            mic_pix = get_svg_pixmap("mic", color="#FFFFFF", size=10)
            painter.drawPixmap(badge_x + 4, badge_y + 4, mic_pix)

        # Nome do avatar (elidido)
        name = self._avatar_data.get("name", "Avatar")
        font = self.font()
        font.setPointSize(9)
        font.setWeight(600 if self._is_selected else 500)
        painter.setFont(font)
        fm = QFontMetrics(font)
        elided = fm.elidedText(name, Qt.TextElideMode.ElideRight, self.width() - 16)
        painter.setPen(
            QColor("#FFFFFF" if self._is_selected else COLORS["text_secondary"])
        )
        text_rect = QRectF(
            8.0, thumb_box_y + self.THUMB_SIZE + 10.0, self.width() - 16.0, 26.0
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            elided,
        )
        painter.end()


class _EmptyAvatarDropZone(QFrame):
    """Área clicável exibida quando ainda não há avatares salvos na biblioteca."""

    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(144)
        self._drag_active = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 22, 20, 22)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(get_svg_pixmap("upload", color=COLORS["accent"], size=24))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("Nenhum avatar salvo")
        title.setStyleSheet(
            f"font-size: 13px; font-weight: 600; color: {COLORS['text_primary']};"
        )
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        sub = QLabel(
            "Clique aqui para adicionar fotos ou arraste imagens (PNG, JPG, WebP, GIF)"
        )
        sub.setObjectName("FieldHint")
        sub.setWordWrap(True)
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(icon_lbl)
        layout.addWidget(title)
        layout.addWidget(sub)
        self._apply_style()

    def set_drag_active(self, active: bool):
        if self._drag_active != active:
            self._drag_active = active
            self._apply_style()

    def _apply_style(self):
        border_col = (
            COLORS["accent"] if self._drag_active else "rgba(255, 255, 255, 0.14)"
        )
        bg = (
            "rgba(91, 124, 250, 0.10)"
            if self._drag_active
            else "rgba(255, 255, 255, 0.02)"
        )
        self.setStyleSheet(
            f"_EmptyAvatarDropZone {{ background-color: {bg}; "
            f"border: 1.5px dashed {border_col}; border-radius: 10px; }}"
            f"_EmptyAvatarDropZone:hover {{ background-color: rgba(91, 124, 250, 0.07); "
            f"border-color: {COLORS['accent']}; }}"
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class AvatarGalleryWidget(QWidget):
    """
    Galeria responsiva de avatares com grade fluida, seleção instantânea,
    remoção por item e suporte a arrastar-e-soltar (drag-and-drop) de fotos.
    """

    avatar_selected = pyqtSignal(str)
    avatar_remove_requested = pyqtSignal(str)
    files_dropped = pyqtSignal(list)
    add_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        self._avatars: list[dict] = []
        self._selected_id: str = ""
        self._global_border_color: str = "#5B7CFA"
        self._global_border_mode: str = "Cor Sólida"
        self._global_mode: str = "Círculo"
        self._global_bg_mode: str = AVATAR_BG_MODE_TRANSPARENT
        self._global_bg_color: str = "#161A24"
        self._global_bg_color_2: str = "#5B7CFA"
        self._global_bg_image: str = ""
        self._tiles: dict[str, AvatarTileWidget] = {}
        self._ordered_tiles: list[AvatarTileWidget] = []
        self._current_cols: int = 3
        self._drag_over: bool = False

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(0)

        self._empty_zone = _EmptyAvatarDropZone(self)
        self._empty_zone.clicked.connect(self.add_clicked.emit)
        self._root.addWidget(self._empty_zone)

        self._grid_container = QFrame(self)
        self._grid_container.setObjectName("AvatarGridContainer")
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
        return max(2, min(6, (avail + 10) // (AvatarTileWidget.TILE_W + 10)))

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
        req_h = rows * AvatarTileWidget.TILE_H + max(0, rows - 1) * 10 + 12
        self._grid_container.setMinimumHeight(req_h)
        self.setMinimumHeight(req_h)
        self._grid_container.updateGeometry()
        self.updateGeometry()

    def set_avatars(
        self,
        avatars: list[dict],
        selected_id: str,
        *,
        global_border_color: str = "#5B7CFA",
        global_border_mode: str = "Cor Sólida",
        global_mode: str = "Círculo",
        global_bg_mode: str = AVATAR_BG_MODE_TRANSPARENT,
        global_bg_color: str = "#161A24",
        global_bg_color_2: str = "#5B7CFA",
        global_bg_image: str = "",
    ):
        self._avatars = [dict(a) for a in avatars]
        self._selected_id = selected_id or ""
        self._global_border_color = global_border_color
        self._global_border_mode = global_border_mode
        self._global_mode = global_mode
        self._global_bg_mode = global_bg_mode
        self._global_bg_color = global_bg_color
        self._global_bg_color_2 = global_bg_color_2
        self._global_bg_image = global_bg_image

        if not self._avatars:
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

        new_ids = {a["id"] for a in self._avatars}
        # Remove tiles obsoletos
        for old_id in list(self._tiles.keys()):
            if old_id not in new_ids:
                tile = self._tiles.pop(old_id)
                tile.deleteLater()

        ordered: list[AvatarTileWidget] = []
        for av in self._avatars:
            av_id = av["id"]
            is_sel = av_id == self._selected_id
            tile = self._tiles.get(av_id)
            if tile is None:
                tile = AvatarTileWidget(
                    av,
                    is_selected=is_sel,
                    global_border_color=global_border_color,
                    global_border_mode=global_border_mode,
                    global_mode=global_mode,
                    global_bg_mode=global_bg_mode,
                    global_bg_color=global_bg_color,
                    global_bg_color_2=global_bg_color_2,
                    global_bg_image=global_bg_image,
                    parent=self._grid_container,
                )
                tile.selected.connect(self.avatar_selected.emit)
                tile.remove_requested.connect(self.avatar_remove_requested.emit)
                self._tiles[av_id] = tile
            else:
                tile.update_avatar(
                    av,
                    is_selected=is_sel,
                    global_border_color=global_border_color,
                    global_border_mode=global_border_mode,
                    global_mode=global_mode,
                    global_bg_mode=global_bg_mode,
                    global_bg_color=global_bg_color,
                    global_bg_color_2=global_bg_color_2,
                    global_bg_image=global_bg_image,
                )
            ordered.append(tile)

        self._ordered_tiles = ordered
        self._relayout_grid()

    def update_tile(
        self,
        avatar: dict,
        *,
        global_border_color: str | None = None,
        global_border_mode: str | None = None,
        global_mode: str | None = None,
        global_bg_mode: str | None = None,
        global_bg_color: str | None = None,
        global_bg_color_2: str | None = None,
        global_bg_image: str | None = None,
    ):
        """Atualiza apenas o tile modificado sem reconstruir a grade inteira."""
        av_id = avatar.get("id", "")
        tile = self._tiles.get(av_id)
        if tile is not None:
            tile.update_avatar(
                avatar,
                global_border_color=global_border_color,
                global_border_mode=global_border_mode,
                global_mode=global_mode,
                global_bg_mode=global_bg_mode,
                global_bg_color=global_bg_color,
                global_bg_color_2=global_bg_color_2,
                global_bg_image=global_bg_image,
            )

    def refresh_global_border(
        self,
        global_border_color: str,
        global_border_mode: str,
        global_mode: str | None = None,
        *,
        global_bg_mode: str | None = None,
        global_bg_color: str | None = None,
        global_bg_color_2: str | None = None,
        global_bg_image: str | None = None,
    ):
        """Atualiza o anel visual, fundo e shape dos tiles que herdam aparência/formato globais."""
        self._global_border_color = global_border_color
        self._global_border_mode = global_border_mode
        if global_mode is not None:
            self._global_mode = global_mode
        if global_bg_mode is not None:
            self._global_bg_mode = global_bg_mode
        if global_bg_color is not None:
            self._global_bg_color = global_bg_color
        if global_bg_color_2 is not None:
            self._global_bg_color_2 = global_bg_color_2
        if global_bg_image is not None:
            self._global_bg_image = global_bg_image
        for tile in self._ordered_tiles:
            tile.update_avatar(
                tile._avatar_data,
                global_border_color=global_border_color,
                global_border_mode=global_border_mode,
                global_mode=self._global_mode,
                global_bg_mode=self._global_bg_mode,
                global_bg_color=self._global_bg_color,
                global_bg_color_2=self._global_bg_color_2,
                global_bg_image=self._global_bg_image,
            )

    def tile_count(self) -> int:
        return len(self._ordered_tiles)

    def get_tile(self, avatar_id: str) -> AvatarTileWidget | None:
        return self._tiles.get(avatar_id)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._ordered_tiles:
            new_cols = self._compute_columns()
            if new_cols != self._current_cols:
                self._relayout_grid()

    @staticmethod
    def _extract_image_paths(mime_data) -> list[str]:
        if mime_data is None or not mime_data.hasUrls():
            return []
        paths: list[str] = []
        for url in mime_data.urls():
            if url.isLocalFile():
                local_path = url.toLocalFile()
                ext = os.path.splitext(local_path)[1].lower()
                if ext in VALID_AVATAR_EXTENSIONS and os.path.isfile(local_path):
                    paths.append(local_path)
        return paths

    def _set_drag_visual(self, active: bool):
        self._drag_over = active
        self._empty_zone.set_drag_active(active)
        if active:
            self._grid_container.setStyleSheet(
                "QFrame#AvatarGridContainer { "
                f"border: 1.5px dashed {COLORS['accent']}; "
                "border-radius: 10px; background-color: rgba(91, 124, 250, 0.06); }"
            )
        else:
            self._grid_container.setStyleSheet(
                "QFrame#AvatarGridContainer { border: none; background: transparent; }"
            )

    def dragEnterEvent(self, event):
        if self._extract_image_paths(event.mimeData()):
            self._set_drag_visual(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_drag_visual(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._set_drag_visual(False)
        paths = self._extract_image_paths(event.mimeData())
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()
        else:
            event.ignore()
