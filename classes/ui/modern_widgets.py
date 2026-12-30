from collections.abc import Callable
from typing import ClassVar

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QRegularExpression,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    pyqtProperty,  # type: ignore[attr-defined]
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QRegularExpressionValidator,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from classes.core.video_processor import blend_pixmaps
from classes.ui.floating_toolbar import FloatingToolbar
from classes.ui.icons import get_icon, get_svg_pixmap
from classes.ui.theme import (
    COLORS,
    PRESET_BORDER_COLORS,
    apply_windows_dark_titlebar,
    get_app_stylesheet,
)


def _lerp_color(c1: QColor, c2: QColor, t: float) -> QColor:
    """Interpola linearmente entre duas QColor (incluindo canal alpha)."""
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        round(c1.red() + (c2.red() - c1.red()) * t),
        round(c1.green() + (c2.green() - c1.green()) * t),
        round(c1.blue() + (c2.blue() - c1.blue()) * t),
        round(c1.alpha() + (c2.alpha() - c1.alpha()) * t),
    )


class HoverAnimatedButton(QPushButton):
    """
    QPushButton com transição suave de cor de fundo e borda no hover/press
    (130ms entrada OutCubic, 100ms saída InOutCubic) sem layout shift.
    """

    def __init__(
        self,
        text: str = "",
        *,
        bg: str = COLORS["bg_input"],
        hover_bg: str = COLORS["bg_input_hover"],
        pressed_bg: str = "#1B202E",
        checked_bg: str = "#26335A",
        border: str = "#2A3042",
        hover_border: str = "#3E4761",
        checked_border: str = COLORS["accent"],
        text_color: str = COLORS["text_primary"],
        hover_text_color: str = "#FFFFFF",
        radius: int = 8,
        align_left: bool = False,
        fixed_icon_center_x: int | None = None,
        parent=None,
    ):
        super().__init__(text, parent)
        self._bg = QColor(bg)
        self._hover_bg = QColor(hover_bg)
        self._pressed_bg = QColor(pressed_bg)
        self._checked_bg = QColor(checked_bg)
        self._border = QColor(border)
        self._hover_border = QColor(hover_border)
        self._checked_border = QColor(checked_border)
        self._text_color = QColor(text_color)
        self._hover_text_color = QColor(hover_text_color)
        self._radius = radius
        self._align_left = align_left
        self._fixed_icon_center_x = fixed_icon_center_x
        self._full_text = text
        self._text_opacity = 1.0
        self._collapsed = False

        self._hover_progress = 0.0
        self._pressed = False
        self._active_fade: float | None = None

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._anim = QPropertyAnimation(self, b"hoverProgress", self)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._text_anim = QPropertyAnimation(self, b"textOpacity", self)
        self._text_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(lambda _c: self.update())

    def _get_text_opacity(self) -> float:
        return self._text_opacity

    def _set_text_opacity(self, value: float):
        self._text_opacity = max(0.0, min(1.0, float(value)))
        self.update()

    textOpacity = pyqtProperty(float, fget=_get_text_opacity, fset=_set_text_opacity)

    def set_colors(
        self,
        *,
        bg: str | None = None,
        hover_bg: str | None = None,
        pressed_bg: str | None = None,
        border: str | None = None,
        hover_border: str | None = None,
        text_color: str | None = None,
        hover_text_color: str | None = None,
    ):
        """Atualiza dinamicamente a paleta do botão preservando a animação de hover."""
        if bg is not None:
            self._bg = QColor(bg)
        if hover_bg is not None:
            self._hover_bg = QColor(hover_bg)
        if pressed_bg is not None:
            self._pressed_bg = QColor(pressed_bg)
        if border is not None:
            self._border = QColor(border)
        if hover_border is not None:
            self._hover_border = QColor(hover_border)
        if text_color is not None:
            self._text_color = QColor(text_color)
        if hover_text_color is not None:
            self._hover_text_color = QColor(hover_text_color)
        self.update()

    def set_collapsed(self, collapsed: bool, tooltip: str = "", animate: bool = True):
        """
        Alterna entre modo completo (ícone + texto) e compacto (apenas ícone),
        mantendo o ícone fixo na mesma coordenada X e aplicando fade suave no texto.
        """
        self._collapsed = bool(collapsed)
        self._text_anim.stop()

        if self._fixed_icon_center_x is None:
            self._align_left = not collapsed

        if collapsed:
            self.setToolTip(tooltip or self._full_text)
            if animate and self.isVisible():
                self._text_anim.setDuration(100)
                self._text_anim.setStartValue(self._text_opacity)
                self._text_anim.setEndValue(0.0)
                self._text_anim.start()
            else:
                self._text_opacity = 0.0
                self.setText("")
        else:
            self.setText(self._full_text)
            self.setToolTip(tooltip)
            if animate and self.isVisible():
                self._text_anim.setDuration(160)
                self._text_anim.setStartValue(self._text_opacity)
                self._text_anim.setEndValue(1.0)
                self._text_anim.start()
            else:
                self._text_opacity = 1.0
        self.update()

    def _get_hover_progress(self) -> float:
        return self._hover_progress

    def _set_hover_progress(self, value: float):
        self._hover_progress = float(value)
        self.update()

    hoverProgress = pyqtProperty(
        float, fget=_get_hover_progress, fset=_set_hover_progress
    )

    def _animate_hover(self, target: float, duration: int):
        self._anim.stop()
        self._anim.setDuration(duration)
        self._anim.setStartValue(self._hover_progress)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event):
        self._animate_hover(1.0, 130)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_hover(0.0, 100)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        self._pressed = True
        self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def set_active_fade(self, value: float | None):
        """Controla o fator [0.0=desabilitado, 1.0=habilitado] para fade direto sem piscada."""
        self._active_fade = (
            max(0.0, min(1.0, float(value))) if value is not None else None
        )
        self.update()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            if not self.isEnabled():
                self._anim.stop()
                self._hover_progress = 0.0
                self._pressed = False
                self.setCursor(Qt.CursorShape.ArrowCursor)
            else:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        active_t = (
            self._active_fade
            if self._active_fade is not None
            else (1.0 if self.isEnabled() else 0.0)
        )
        t = self._hover_progress * active_t

        if self._pressed and active_t > 0.5:
            bg_col = self._pressed_bg
            bd_col = self._hover_border
        elif self.isCheckable() and self.isChecked():
            bg_col = _lerp_color(self._checked_bg, self._hover_bg, t * 0.35)
            bd_col = self._checked_border
        else:
            bg_col = _lerp_color(self._bg, self._hover_bg, t)
            bd_col = _lerp_color(self._border, self._hover_border, t)

        if active_t < 1.0:
            bg_col = _lerp_color(QColor("#1A1E2B"), bg_col, active_t)
            bd_col = _lerp_color(QColor(255, 255, 255, 10), bd_col, active_t)

        painter.setBrush(bg_col)
        if bd_col.alpha() > 0:
            pen = QPen(bd_col)
            pen.setWidthF(1.0)
            painter.setPen(pen)
        else:
            painter.setPen(Qt.PenStyle.NoPen)

        painter.drawRoundedRect(rect, self._radius, self._radius)

        # Conteúdo (ícone + texto)
        icon = self.icon()
        text = self.text().strip()
        has_icon = not icon.isNull()
        icon_sz = self.iconSize() if has_icon else QSize(0, 0)
        gap = 8 if (has_icon and text) else 0

        if self._fixed_icon_center_x is not None:
            # Modo âncora fixa: ícone nunca muda de posição X durante colapso/expansão
            icon_x = self._fixed_icon_center_x - (icon_sz.width() // 2)
            text_x = self._fixed_icon_center_x + 19
        else:
            fm = self.fontMetrics()
            text_w = fm.horizontalAdvance(text) if text else 0
            total_w = icon_sz.width() + gap + text_w
            icon_x = 12 if self._align_left else max(6, (self.width() - total_w) // 2)
            text_x = icon_x + icon_sz.width() + gap

        if has_icon:
            icon_y = (self.height() - icon_sz.height()) // 2
            pix = icon.pixmap(icon_sz)
            painter.save()
            painter.setOpacity(0.42 + 0.58 * active_t)
            painter.drawPixmap(icon_x, icon_y, pix)
            painter.restore()

        if text and self._text_opacity > 0.01 and (self.width() - text_x) > 8:
            txt_col = _lerp_color(self._text_color, self._hover_text_color, t)
            if self.isCheckable() and self.isChecked():
                txt_col = QColor("#FFFFFF")
            if active_t < 1.0:
                txt_col = _lerp_color(QColor(COLORS["text_muted"]), txt_col, active_t)
            txt_col.setAlpha(round(txt_col.alpha() * self._text_opacity))
            painter.setPen(txt_col)
            painter.save()
            painter.setClipRect(
                QRectF(text_x, 0, self.width() - text_x - 8, self.height())
            )
            text_rect = QRectF(
                text_x, 0, max(120, self.width() - text_x - 8), self.height()
            )
            painter.drawText(
                text_rect,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                text,
            )
            painter.restore()

        painter.end()


class SmoothSlider(QSlider):
    """
    Slider horizontal pintado com QPainter + Antialiasing:
    - Crescimento suave do knob no hover (150ms OutCubic) com halo translúcido
    - Deslize fluido sub-pixel do knob e da barra ativa ao clicar, arrastar,
      editar/scrollar o indicador ou alterar via presets (OutCubic)
    - Padding interno de 11px nas bordas para nunca cortar o círculo em nenhum lado
      (topo, base, mínimo ou máximo)
    - Clique direto em qualquer ponto da trilha para ajuste imediato
    """

    _PAD = 11.0

    def __init__(
        self,
        orientation: Qt.Orientation = Qt.Orientation.Horizontal,
        parent=None,
    ):
        super().__init__(orientation, parent)
        self.setFixedHeight(24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover_progress = 0.0
        self._dragging = False
        self._visual_value: float | None = None
        self._visual_pos: float | None = None
        self._active_fade: float | None = None
        self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._value_anim = QPropertyAnimation(self, b"visualPos", self)
        self._value_anim.setDuration(145)
        self._value_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._value_anim.finished.connect(self._on_value_anim_finished)

    def _current_visual_value(self) -> float:
        if self._visual_value is not None:
            return self._visual_value
        if self._visual_pos is not None:
            return self._visual_pos
        return float(self.value())

    def _get_visual_pos(self) -> float:
        return self._current_visual_value()

    def _set_visual_pos(self, value: float):
        self._visual_pos = float(value)
        self.update()

    visualPos = pyqtProperty(float, fget=_get_visual_pos, fset=_set_visual_pos)

    def _on_value_anim_finished(self):
        if (
            not self._dragging
            and self._visual_pos is not None
            and abs(self._visual_pos - float(self.value())) < 0.05
        ):
            self._visual_pos = None
            self.update()

    def _animate_visual_pos(
        self,
        start_val: float,
        end_val: float,
        duration_ms: int = 145,
    ):
        self._value_anim.stop()
        if abs(end_val - start_val) < 1e-3 or not self.isVisible():
            self._visual_pos = None if not self._dragging else float(end_val)
            self.update()
            return
        self._visual_pos = float(start_val)
        self._value_anim.setDuration(duration_ms)
        self._value_anim.setStartValue(float(start_val))
        self._value_anim.setEndValue(float(end_val))
        self._value_anim.start()

    def set_visual_value(self, value: float | None):
        """Permite renderização sub-pixel (float) durante animações de retorno suave."""
        self._value_anim.stop()
        self._visual_pos = None
        self._visual_value = float(value) if value is not None else None
        self.update()

    def setValue(self, a0: int):
        prev_vis = self._current_visual_value()
        super().setValue(a0)
        if self._visual_value is not None:
            return
        if self._dragging:
            return
        if not self.isVisible() or self.signalsBlocked():
            self._value_anim.stop()
            self._visual_pos = None
            return
        self._animate_visual_pos(prev_vis, float(self.value()), duration_ms=145)

    def set_active_fade(self, value: float | None):
        """Controla o fator [0.0=desabilitado, 1.0=habilitado] para transição sem piscada."""
        self._active_fade = (
            max(0.0, min(1.0, float(value))) if value is not None else None
        )
        self.update()

    def _get_hover_progress(self) -> float:
        return self._hover_progress

    def _set_hover_progress(self, value: float):
        self._hover_progress = max(0.0, min(1.0, float(value)))
        self.update()

    hoverProgress = pyqtProperty(
        float, fget=_get_hover_progress, fset=_set_hover_progress
    )

    def _animate_hover(self, target: float):
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_progress)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def enterEvent(self, event):
        if self.isEnabled():
            self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self._dragging:
            self._animate_hover(0.0)
        super().leaveEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            if not self.isEnabled():
                self._hover_anim.stop()
                self._value_anim.stop()
                self._hover_progress = 0.0
                self._visual_pos = None
                self._dragging = False
                self.setCursor(Qt.CursorShape.ArrowCursor)
            else:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.update()

    def hideEvent(self, event):
        self._value_anim.stop()
        self._visual_pos = None
        super().hideEvent(event)

    def _float_value_from_x(self, x: float) -> float:
        span = max(1.0, float(self.width()) - 2.0 * self._PAD)
        pos = max(0.0, min(span, float(x) - self._PAD))
        return float(self.minimum()) + (pos / span) * float(
            self.maximum() - self.minimum()
        )

    def _value_from_x(self, x: float) -> int:
        span = max(1, round(self.width() - 2 * self._PAD))
        pos = max(0, min(span, round(x - self._PAD)))
        return QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), pos, span)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            prev_vis = self._current_visual_value()
            self._visual_value = None
            self._dragging = True
            self.setSliderDown(True)
            target_float = self._float_value_from_x(event.position().x())
            target_int = self._value_from_x(event.position().x())
            super().setValue(target_int)
            self._animate_visual_pos(prev_vis, target_float, duration_ms=135)
            self._animate_hover(1.0)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and self.isEnabled():
            prev_vis = self._current_visual_value()
            target_float = self._float_value_from_x(event.position().x())
            target_int = self._value_from_x(event.position().x())
            super().setValue(target_int)
            self._animate_visual_pos(prev_vis, target_float, duration_ms=55)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def wheelEvent(self, event):
        """Ignora scroll no slider para evitar alterações acidentais ao rolar a página."""
        event.ignore()

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            prev_vis = self._current_visual_value()
            self._dragging = False
            self.setSliderDown(False)
            self._animate_visual_pos(prev_vis, float(self.value()), duration_ms=110)
            if not self.rect().contains(event.position().toPoint()):
                self._animate_hover(0.0)
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        cy = h / 2.0
        track_x0 = self._PAD
        track_x1 = max(track_x0 + 1.0, w - self._PAD)
        track_w = track_x1 - track_x0
        groove_h = 4.0

        val_span = max(1, self.maximum() - self.minimum())
        current_val = self._current_visual_value()
        ratio = max(0.0, min(1.0, (current_val - self.minimum()) / val_span))
        kx = track_x0 + ratio * track_w

        active_t = (
            self._active_fade
            if self._active_fade is not None
            else (1.0 if self.isEnabled() else 0.0)
        )
        groove_col = _lerp_color(QColor("#202534"), QColor("#2C3347"), active_t)
        accent = _lerp_color(QColor("#3E4961"), QColor(COLORS["accent"]), active_t)
        accent_hover = _lerp_color(
            QColor("#3E4961"), QColor(COLORS["accent_hover"]), active_t
        )
        stroke_col = _lerp_color(accent, accent_hover, self._hover_progress * active_t)
        knob_fill = _lerp_color(QColor("#7B889E"), QColor("#FFFFFF"), active_t)

        # Trilha de fundo
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(groove_col)
        painter.drawRoundedRect(
            QRectF(track_x0, cy - groove_h / 2.0, track_w, groove_h),
            groove_h / 2.0,
            groove_h / 2.0,
        )

        # Preenchimento ativo
        active_w = max(0.0, kx - track_x0)
        if active_w > 0.5:
            painter.setBrush(accent)
            painter.drawRoundedRect(
                QRectF(track_x0, cy - groove_h / 2.0, active_w, groove_h),
                groove_h / 2.0,
                groove_h / 2.0,
            )

        # Halo suave no hover/arraste (totalmente dentro de 24px de altura e padding lateral)
        if active_t > 0.5 and self._hover_progress > 0.01:
            halo = QColor(accent_hover)
            halo.setAlpha(round(52 * self._hover_progress * active_t))
            painter.setBrush(halo)
            halo_r = 7.5 + 3.5 * self._hover_progress
            painter.drawEllipse(QPointF(kx, cy), halo_r, halo_r)

        # Knob circular perfeito que cresce suavemente sem corte
        knob_r = 6.2 + 1.1 * self._hover_progress * active_t
        pen = QPen(stroke_col)
        pen.setWidthF(2.0)
        painter.setPen(pen)
        painter.setBrush(knob_fill)
        painter.drawEllipse(QPointF(kx, cy), knob_r, knob_r)
        painter.end()


class SliderValueBadge(QLineEdit):
    """
    Indicador numérico editável e com suporte a scroll ao lado de um SmoothSlider:
    - Scroll do mouse sobre o badge ajusta o slider passo a passo sem rolar a página
    - Clique/edição manual valida a entrada, aplica clamp ao intervalo do slider e reformata
    - Mantém interface .text() / .setText() compatível com QLabel
    """

    def __init__(
        self,
        initial_text: str = "",
        *,
        slider: QSlider | None = None,
        scale: float = 1.0,
        allow_float: bool = False,
        formatter: Callable[[int], str] | None = None,
        parent=None,
    ):
        super().__init__(initial_text, parent)
        self.setObjectName("ValueBadge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedWidth(56)
        self.setFixedHeight(24)
        self.setToolTip("Clique para editar ou use o scroll para ajustar")

        self._slider: QSlider | None = None
        self._scale: float = max(1e-6, float(scale))
        self._allow_float: bool = bool(allow_float)
        self._formatter: Callable[[int], str] | None = formatter
        self._editing: bool = False
        self._last_display_text: str = initial_text
        self._escaping: bool = False

        self.returnPressed.connect(self._on_return_pressed)

        if slider is not None:
            self.bind_slider(
                slider,
                scale=scale,
                allow_float=allow_float,
                formatter=formatter,
            )

    def bind_slider(
        self,
        slider: QSlider,
        *,
        scale: float = 1.0,
        allow_float: bool = False,
        formatter: Callable[[int], str] | None = None,
    ):
        """Associa o indicador ao slider e configura o validador de entrada."""
        self._slider = slider
        self._scale = max(1e-6, float(scale))
        self._allow_float = bool(allow_float)
        if formatter is not None:
            self._formatter = formatter

        allow_neg = slider.minimum() < 0
        if self._allow_float:
            pattern = (
                r"^[+-]?\d*([.,]\d{0,2})?$" if allow_neg else r"^\d*([.,]\d{0,2})?$"
            )
        else:
            pattern = r"^[+-]?\d*$" if allow_neg else r"^\d*$"
        self.setValidator(
            QRegularExpressionValidator(QRegularExpression(pattern), self)
        )

    def _raw_edit_text(self) -> str:
        if self._slider is None:
            return self.text()
        val = self._slider.value()
        if self._allow_float and self._scale != 1.0:
            return f"{val / self._scale:.1f}"
        return str(val)

    def _formatted_text_for(self, value: int) -> str:
        if self._formatter is not None:
            return self._formatter(int(value))
        return self._last_display_text or str(int(value))

    def setText(self, a0: str | None):
        text = "" if a0 is None else str(a0)
        self._last_display_text = text
        if not self._editing:
            super().setText(text)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if self._slider is not None and self.isEnabled():
            self._editing = True
            self._escaping = False
            super().setText(self._raw_edit_text())
            QTimer.singleShot(0, self.selectAll)

    def focusOutEvent(self, event):
        if self._editing:
            if self._escaping:
                self._escaping = False
                self._editing = False
                super().setText(
                    self._formatted_text_for(self._slider.value())
                    if self._slider is not None
                    else self._last_display_text
                )
            else:
                self._commit_edit()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self._editing:
            self._escaping = True
            self.clearFocus()
            event.accept()
            return
        super().keyPressEvent(event)

    def _on_return_pressed(self):
        if self._editing:
            self._commit_edit()
            self.clearFocus()

    def _commit_edit(self):
        self._editing = False
        if self._slider is None:
            return
        raw = super().text().strip().replace(",", ".")
        for suffix in ("px", "°", "%", "x", "X"):
            if raw.endswith(suffix):
                raw = raw[: -len(suffix)].strip()
        try:
            parsed_num = float(raw)
            target_val = round(parsed_num * self._scale)
            clamped = max(
                self._slider.minimum(),
                min(self._slider.maximum(), int(target_val)),
            )
        except (ValueError, TypeError):
            clamped = self._slider.value()

        if clamped != self._slider.value():
            self._slider.setValue(clamped)
        super().setText(self._formatted_text_for(self._slider.value()))

    def wheelEvent(self, event):
        """Ajusta o slider passo a passo ao rolar o mouse sobre o indicador."""
        if (
            self._slider is None
            or not self.isEnabled()
            or not self._slider.isEnabled()
        ):
            event.ignore()
            return
        delta_y = event.angleDelta().y()
        if delta_y == 0:
            event.ignore()
            return
        step = max(1, int(self._slider.singleStep()))
        direction = 1 if delta_y > 0 else -1
        new_val = max(
            self._slider.minimum(),
            min(self._slider.maximum(), self._slider.value() + direction * step),
        )
        if new_val != self._slider.value():
            self._slider.setValue(new_val)
        if self._editing:
            super().setText(self._raw_edit_text())
            self.selectAll()
        else:
            super().setText(self._formatted_text_for(self._slider.value()))
        event.accept()


class ToggleSwitch(QCheckBox):
    """
    Interruptor (pill switch) animado com QPropertyAnimation no deslocamento do knob
    e fade suave no hover. Herda de QCheckBox para 100% de compatibilidade Qt.
    """

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._full_text = text
        self._align_left = True
        self._knob_pos = 1.0 if self.isChecked() else 0.0
        self._hover_progress = 0.0
        self._track_w = 40
        self._track_h = 22

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(max(24, self._track_h + 2))
        if not text:
            self.setFixedWidth(self._track_w + 4)

        self._anim = QPropertyAnimation(self, b"knobPos", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate_to)

        self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _get_knob_pos(self) -> float:
        return self._knob_pos

    def _set_knob_pos(self, pos: float):
        self._knob_pos = float(pos)
        self.update()

    knobPos = pyqtProperty(float, fget=_get_knob_pos, fset=_set_knob_pos)

    def set_collapsed(self, collapsed: bool, tooltip: str = ""):
        """Alterna entre modo completo (ícone + texto) e compacto (apenas ícone centralizado)."""
        if collapsed:
            self.setText("")
            self._align_left = False
            self.setToolTip(tooltip or self._full_text)
        else:
            self.setText(self._full_text)
            self._align_left = True
            self.setToolTip(tooltip)
        self.update()

    def _get_hover_progress(self) -> float:
        return self._hover_progress

    def _set_hover_progress(self, val: float):
        self._hover_progress = float(val)
        self.update()

    hoverProgress = pyqtProperty(
        float, fget=_get_hover_progress, fset=_set_hover_progress
    )

    def _animate_to(self, checked: bool):
        self._anim.stop()
        self._anim.setStartValue(self._knob_pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def setChecked(self, checked: bool):
        super().setChecked(checked)
        if not self.isVisible() or self.signalsBlocked():
            self._anim.stop()
            self._knob_pos = 1.0 if checked else 0.0
            self.update()

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def enterEvent(self, event):
        if self.isEnabled():
            self._hover_anim.stop()
            self._hover_anim.setDuration(120)
            self._hover_anim.setStartValue(self._hover_progress)
            self._hover_anim.setEndValue(1.0)
            self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover_anim.stop()
        self._hover_anim.setDuration(100)
        self._hover_anim.setStartValue(self._hover_progress)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def sizeHint(self) -> QSize:
        if not self.text():
            return QSize(self._track_w + 4, self._track_h + 4)
        fm = self.fontMetrics()
        return QSize(self._track_w + 12 + fm.horizontalAdvance(self.text()), 26)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(0.42)

        y_off = (self.height() - self._track_h) / 2.0
        track_rect = QRectF(1.0, y_off, self._track_w, self._track_h)

        off_c = _lerp_color(QColor("#2C3346"), QColor("#39425B"), self._hover_progress)
        on_c = _lerp_color(
            QColor(COLORS["accent"]),
            QColor(COLORS["accent_hover"]),
            self._hover_progress,
        )
        bg = _lerp_color(off_c, on_c, self._knob_pos)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(track_rect, self._track_h / 2.0, self._track_h / 2.0)

        margin = 3.0
        diameter = self._track_h - 2 * margin
        knob_x = (
            track_rect.x()
            + margin
            + self._knob_pos * (self._track_w - diameter - 2 * margin)
        )
        knob_y = track_rect.y() + margin

        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QRectF(knob_x, knob_y, diameter, diameter))

        if self.text():
            painter.setPen(QColor(COLORS["text_primary"]))
            text_rect = QRectF(
                self._track_w + 10,
                0,
                self.width() - self._track_w - 10,
                self.height(),
            )
            painter.drawText(
                text_rect,
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self.text(),
            )
        painter.end()


class SettingsCard(QFrame):
    """Card escuro elevado com título, ícone SVG e linhas de configuração limpas."""

    def __init__(self, title: str, icon_name: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("SettingsCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(16, 14, 16, 14)
        self._root.setSpacing(12)

        self._header = QHBoxLayout()
        self._header.setSpacing(8)
        if icon_name:
            icon_lbl = QLabel()
            icon_lbl.setPixmap(
                get_svg_pixmap(icon_name, color=COLORS["accent"], size=16)
            )
            icon_lbl.setFixedSize(18, 18)
            self._header.addWidget(icon_lbl)

        title_lbl = QLabel(title)
        title_lbl.setObjectName("CardTitle")
        self._header.addWidget(title_lbl)
        self._header.addStretch()
        self._root.addLayout(self._header)

        self._rows: dict[QWidget, QWidget] = {}

    def add_widget_row(
        self,
        label_text: str,
        control: QWidget,
        hint: str = "",
        vertical: bool = False,
    ) -> QWidget:
        row = QWidget()
        if vertical:
            layout = QVBoxLayout(row)
            layout.setContentsMargins(0, 1, 0, 1)
            layout.setSpacing(6)
            lbl = QLabel(label_text)
            lbl.setObjectName("FieldLabel")
            layout.addWidget(lbl)
            layout.addWidget(control)
            if hint:
                h_lbl = QLabel(hint)
                h_lbl.setObjectName("FieldHint")
                layout.addWidget(h_lbl)
        else:
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 1, 0, 1)
            layout.setSpacing(12)

            left = QVBoxLayout()
            left.setContentsMargins(0, 0, 0, 0)
            left.setSpacing(1)
            lbl = QLabel(label_text)
            lbl.setObjectName("FieldLabel")
            left.addWidget(lbl)
            if hint:
                h_lbl = QLabel(hint)
                h_lbl.setObjectName("FieldHint")
                left.addWidget(h_lbl)

            layout.addLayout(left, 4)
            layout.addWidget(control, 6)

        self._root.addWidget(row)
        self._rows[control] = row
        return row

    def add_toggle_row(
        self, title: str, switch: ToggleSwitch, subtitle: str = ""
    ) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(12)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(1)
        lbl = QLabel(title)
        lbl.setObjectName("FieldLabel")
        left.addWidget(lbl)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("FieldHint")
            sub.setWordWrap(True)
            left.addWidget(sub)

        layout.addLayout(left, 1)
        layout.addWidget(switch, alignment=Qt.AlignmentFlag.AlignVCenter)
        self._root.addWidget(row)
        self._rows[switch] = row
        return row

    def add_header_widget(self, widget: QWidget):
        """Adiciona um controle compacto alinhado à direita do cabeçalho do card."""
        self._header.addWidget(widget)

    def add_custom_widget(self, widget: QWidget):
        self._root.addWidget(widget)

    def set_row_visible(self, control: QWidget, visible: bool):
        row = self._rows.get(control)
        if row is not None:
            row.setVisible(visible)

    def set_row_enabled(self, control: QWidget, enabled: bool):
        row = self._rows.get(control)
        if row is not None:
            row.setEnabled(bool(enabled))


class FadeEnabledGroup(QWidget):
    """
    Agrupa linhas de configuração sempre visíveis dentro de um SettingsCard,
    com transição suave de cores (0.0 ↔ 1.0) ao habilitar/desabilitar
    diretamente nos controles (zero QGraphicsOpacityEffect e zero piscada ao concluir).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._target_enabled = True
        self._progress = 1.0
        self._fade_anim: QVariantAnimation | None = None
        self._field_labels: list[QLabel] = []
        self._value_badges: list[QLabel] = []
        self._sliders: list[SmoothSlider] = []
        self._buttons: list[HoverAnimatedButton] = []
        self._rows: dict[QWidget, QWidget] = {}

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(12)

    def add_widget_row(
        self,
        label_text: str,
        control: QWidget,
        hint: str = "",
        vertical: bool = False,
    ) -> QWidget:
        row = QWidget()
        if vertical:
            layout = QVBoxLayout(row)
            layout.setContentsMargins(0, 1, 0, 1)
            layout.setSpacing(6)
            lbl = QLabel(label_text)
            lbl.setObjectName("FieldLabel")
            layout.addWidget(lbl)
            layout.addWidget(control)
            if hint:
                h_lbl = QLabel(hint)
                h_lbl.setObjectName("FieldHint")
                layout.addWidget(h_lbl)
        else:
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 1, 0, 1)
            layout.setSpacing(12)

            left = QVBoxLayout()
            left.setContentsMargins(0, 0, 0, 0)
            left.setSpacing(1)
            lbl = QLabel(label_text)
            lbl.setObjectName("FieldLabel")
            left.addWidget(lbl)
            if hint:
                h_lbl = QLabel(hint)
                h_lbl.setObjectName("FieldHint")
                left.addWidget(h_lbl)

            layout.addLayout(left, 4)
            layout.addWidget(control, 6)

        self._field_labels.append(lbl)
        for badge in control.findChildren(QLabel):
            if badge.objectName() == "ValueBadge":
                self._value_badges.append(badge)
        for slider in control.findChildren(SmoothSlider):
            self._sliders.append(slider)
        if isinstance(control, SmoothSlider):
            self._sliders.append(control)

        for btn in control.findChildren(HoverAnimatedButton):
            self._buttons.append(btn)
        if isinstance(control, HoverAnimatedButton):
            self._buttons.append(control)

        self._layout.addWidget(row)
        self._rows[control] = row
        return row

    def add_toggle_row(
        self, title: str, switch: ToggleSwitch, subtitle: str = ""
    ) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(12)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(1)
        lbl = QLabel(title)
        lbl.setObjectName("FieldLabel")
        left.addWidget(lbl)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("FieldHint")
            sub.setWordWrap(True)
            left.addWidget(sub)

        layout.addLayout(left, 1)
        layout.addWidget(switch, alignment=Qt.AlignmentFlag.AlignVCenter)
        self._field_labels.append(lbl)
        self._layout.addWidget(row)
        self._rows[switch] = row
        return row

    def set_row_visible(self, control: QWidget, visible: bool):
        row = self._rows.get(control)
        if row is not None:
            row.setVisible(visible)

    def add_custom_widget(self, widget: QWidget):
        if isinstance(widget, HoverAnimatedButton):
            self._buttons.append(widget)
        for btn in widget.findChildren(HoverAnimatedButton):
            self._buttons.append(btn)
        self._layout.addWidget(widget)

    def _apply_progress(self, t: float):
        self._progress = max(0.0, min(1.0, float(t)))
        text_col = _lerp_color(
            QColor(COLORS["text_muted"]), QColor(COLORS["text_primary"]), self._progress
        )
        badge_bg = _lerp_color(
            QColor("#1A1E2B"), QColor(COLORS["bg_input"]), self._progress
        )
        border_a = round(10 + 10 * self._progress)

        lbl_qss = f"color: {text_col.name()};"
        badge_qss = (
            f"background-color: {badge_bg.name()}; "
            f"color: {text_col.name()}; "
            f"border-color: rgba(255, 255, 255, {border_a});"
        )
        for lbl in self._field_labels:
            lbl.setStyleSheet(lbl_qss)
        for badge in self._value_badges:
            badge.setStyleSheet(badge_qss)
        for slider in self._sliders:
            slider.set_active_fade(self._progress)
        for btn in self._buttons:
            btn.set_active_fade(self._progress)

    def _clear_inline_styles(self):
        for lbl in self._field_labels:
            lbl.setStyleSheet("")
        for badge in self._value_badges:
            badge.setStyleSheet("")
        for slider in self._sliders:
            slider.set_active_fade(None)
        for btn in self._buttons:
            btn.set_active_fade(None)

    def finish_immediately(self):
        """Finaliza qualquer transição pendente sem animação."""
        if self._fade_anim is not None:
            self._fade_anim.stop()
            self._fade_anim = None
        self._progress = 1.0 if self._target_enabled else 0.0
        self.setEnabled(self._target_enabled)
        self._clear_inline_styles()

    def set_enabled_animated(self, enabled: bool, animate: bool = True):
        enabled = bool(enabled)
        running = self._fade_anim is not None

        if enabled == self._target_enabled and not running:
            self._progress = 1.0 if enabled else 0.0
            self.setEnabled(enabled)
            self._clear_inline_styles()
            return

        if self._fade_anim is not None:
            self._fade_anim.stop()
            self._fade_anim = None

        self._target_enabled = enabled
        target_p = 1.0 if enabled else 0.0

        # Atualiza interatividade imediatamente; as cores partem exatamente do estado atual
        self.setEnabled(enabled)

        if not animate or not self.isVisible():
            self._progress = target_p
            self._clear_inline_styles()
            return

        start_p = self._progress
        self._apply_progress(start_p)

        anim = QVariantAnimation(self)
        anim.setDuration(200 if enabled else 180)
        anim.setStartValue(start_p)
        anim.setEndValue(target_p)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(self._apply_progress)
        anim.finished.connect(self._on_fade_finished)
        self._fade_anim = anim
        anim.start()

    def _on_fade_finished(self):
        self._fade_anim = None
        self._progress = 1.0 if self._target_enabled else 0.0
        self._clear_inline_styles()


class SidebarNavButton(HoverAnimatedButton):
    """Item de navegação lateral com ícone ancorado em X fixo e hover animado."""

    def __init__(
        self, label: str, icon_name: str, fixed_icon_center_x: int = 22, parent=None
    ):
        super().__init__(
            label,
            bg="#0013161F",
            hover_bg="#1E2333",
            pressed_bg="#191D2B",
            checked_bg="#1F2945",
            border="#00000000",
            hover_border="#283047",
            checked_border="#4B66D1",
            text_color=COLORS["text_secondary"],
            hover_text_color=COLORS["text_primary"],
            radius=9,
            align_left=True,
            fixed_icon_center_x=fixed_icon_center_x,
            parent=parent,
        )
        self._icon_name = icon_name
        self.setCheckable(True)
        self.setFixedHeight(40)
        self.setIconSize(QSize(18, 18))
        self.toggled.connect(self._sync_icon)
        self._sync_icon(False)

    def _sync_icon(self, checked: bool):
        icon_color = COLORS["accent"] if checked else COLORS["text_secondary"]
        self.setIcon(get_icon(self._icon_name, color=icon_color, size=18))


class SmoothVUMeter(QWidget):
    """
    Medidor de nível de áudio (VU Meter) com interpolação a 60 FPS (ataque rápido,
    queda suave, indicador de pico com hold/decay e marcador do Noise Gate).
    O timer é interrompido automaticamente quando o nível estabiliza (0% CPU em silêncio).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._target_value = 0.0
        self._display_value = 0.0
        self._peak_value = 0.0
        self._peak_hold_ticks = 0
        self._threshold = 0.01
        self.setFixedHeight(14)
        self.setMinimumWidth(120)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)  # ~60 FPS
        self._anim_timer.timeout.connect(self._tick)

    def setValue(self, value: int):
        self.set_level(max(0.0, min(1.0, value / 100.0)))

    def value(self) -> int:
        return round(self._target_value * 100)

    def set_level(self, level: float):
        clamped = max(0.0, min(1.0, float(level)))
        self._target_value = clamped
        if clamped >= self._peak_value:
            self._peak_value = clamped
            self._peak_hold_ticks = 14  # ~220ms de hold no pico

        if not self.isVisible():
            self._display_value = clamped
            self._peak_value = clamped
            return

        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def set_threshold(self, threshold: float):
        self._threshold = max(0.0, min(1.0, float(threshold)))
        self.update()

    def hideEvent(self, event):
        self._anim_timer.stop()
        super().hideEvent(event)

    def _tick(self):
        diff = self._target_value - self._display_value
        # Balística de estúdio: ataque rápido (0.42), queda suave (0.15)
        factor = 0.42 if diff > 0 else 0.15
        self._display_value += diff * factor
        if abs(diff) < 0.002:
            self._display_value = self._target_value

        # Decaimento suave do indicador de pico
        if self._peak_value > self._display_value:
            if self._peak_hold_ticks > 0:
                self._peak_hold_ticks -= 1
            else:
                self._peak_value = max(self._display_value, self._peak_value - 0.012)
        else:
            self._peak_value = self._display_value

        self.update()

        if (
            abs(self._target_value - self._display_value) < 0.002
            and self._peak_value <= self._display_value + 0.002
        ):
            self._display_value = self._target_value
            self._peak_value = self._display_value
            self._anim_timer.stop()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        bar_h = 8.0
        bar_y = (h - bar_h) / 2.0
        radius = bar_h / 2.0

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#23293A"))
        painter.drawRoundedRect(QRectF(0.0, bar_y, w, bar_h), radius, radius)

        if self._display_value > 0.004:
            fill_w = max(bar_h, w * self._display_value)
            grad = QLinearGradient(QPointF(0, 0), QPointF(w, 0))
            grad.setColorAt(0.0, QColor("#2ECC71"))
            grad.setColorAt(0.65, QColor("#2ECC71"))
            grad.setColorAt(0.85, QColor("#F59E0B"))
            grad.setColorAt(1.0, QColor("#EF4444"))
            painter.setBrush(grad)
            painter.drawRoundedRect(QRectF(0.0, bar_y, fill_w, bar_h), radius, radius)

        # Indicador sutil de pico (peak-hold)
        if self._peak_value > 0.02 and self._peak_value > self._display_value + 0.015:
            peak_x = max(2.0, min(w - 3.0, w * self._peak_value))
            peak_col = (
                QColor("#EF4444")
                if self._peak_value > 0.85
                else (
                    QColor("#F59E0B") if self._peak_value > 0.65 else QColor("#2ECC71")
                )
            )
            peak_col.setAlpha(200)
            painter.setBrush(peak_col)
            painter.drawRoundedRect(QRectF(peak_x - 1.5, bar_y, 3.0, bar_h), 1.5, 1.5)

        # Marcador vertical do Noise Gate
        gate_x = max(2.0, min(w - 2.0, w * min(1.0, self._threshold)))
        pen = QPen(QColor("#F8FAFC"))
        pen.setWidthF(2.0)
        painter.setPen(pen)
        painter.drawLine(QPointF(gate_x, 1.0), QPointF(gate_x, h - 1.0))
        painter.end()


class ColorSwatchBar(QWidget):
    """Linha de swatches predefinidos para seleção rápida da cor da borda."""

    color_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons: dict[str, QPushButton] = {}
        self._active_color = ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(8)

        for hex_color, name in PRESET_BORDER_COLORS:
            btn = QPushButton()
            btn.setFixedSize(22, 22)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(f"{name} ({hex_color})")
            btn.clicked.connect(
                lambda _checked=False, col=hex_color: self.color_selected.emit(col)
            )
            self._buttons[hex_color.lower()] = btn
            layout.addWidget(btn)
        layout.addStretch()
        self.set_active_color("#5B7CFA")

    def set_active_color(self, hex_color: str):
        self._active_color = (hex_color or "").lower()
        for col, btn in self._buttons.items():
            is_selected = col == self._active_color
            border = (
                "2px solid #FFFFFF"
                if is_selected
                else "1px solid rgba(255,255,255,0.22)"
            )
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {col}; border: {border}; "
                f"border-radius: 11px; padding: 0px; }}"
                f"QPushButton:hover {{ border: 2px solid #FFFFFF; }}"
            )


class AnimatedStackedWidget(QStackedWidget):
    """QStackedWidget com transição suave de fade-in (260ms OutQuart, 0 → 1) ao alternar páginas."""

    def __init__(self, duration_ms: int = 260, parent=None):
        super().__init__(parent)
        self._duration_ms = duration_ms
        self._fade_anim: QPropertyAnimation | None = None
        self._active_target: QWidget | None = None

    def _clear_active_effect(self):
        if self._active_target is not None:
            self._active_target.setGraphicsEffect(None)
            self._active_target = None

    def setCurrentIndexAnimated(self, index: int):
        if index == self.currentIndex():
            return

        if self._fade_anim is not None:
            self._fade_anim.stop()
            self._fade_anim = None
        self._clear_active_effect()

        self.setCurrentIndex(index)
        widget = self.currentWidget()
        if widget is None or not self.isVisible():
            return

        inner = widget.widget() if isinstance(widget, QScrollArea) else None
        target = inner if inner is not None else widget

        effect = QGraphicsOpacityEffect(target)
        effect.setOpacity(0.0)
        target.setGraphicsEffect(effect)
        self._active_target = target

        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(self._duration_ms)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutQuart)
        anim.finished.connect(self._on_fade_finished)
        self._fade_anim = anim
        anim.start()

    def _on_fade_finished(self):
        self._fade_anim = None
        self._clear_active_effect()


class ModernComboBox(QComboBox):
    """
    QComboBox moderno com:
    - Popup flutuante arredondado sem caixa cinza externa (WA_TranslucentBackground)
    - Animação suave de fade-in (130ms) ao abrir e fade-out (95ms) ao fechar
    - Chevron vetorial SVG nítido com destaque suave no hover
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        # Desativa o efeito legado de rolagem de combobox do Windows para que
        # nosso fade-in/fade-out de opacidade seja exibido sem conflito
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setEffectEnabled(Qt.UIEffect.UI_AnimateCombo, False)

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setItemDelegate(QStyledItemDelegate(self))
        # Evita que nomes longos de microfone/câmera estourem a largura dos cards
        self.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.setMinimumContentsLength(10)
        self._chevron_idle = get_svg_pixmap(
            "chevron-down", color=COLORS["text_secondary"], size=14
        )
        self._chevron_hover = get_svg_pixmap(
            "chevron-down", color=COLORS["text_primary"], size=14
        )
        self._hovered = False
        self._popup_anim: QPropertyAnimation | None = None
        self._hiding_popup = False
        self._allow_instant_hide = False
        self._configured_popup = None
        self._configure_popup()

    def _get_popup_container(self):
        view = self.view()
        return view.parentWidget() if view is not None else None

    def _configure_popup(self):
        view = self.view()
        if view is None:
            return
        container = view.parentWidget()
        if container is not None and container is self._configured_popup:
            return

        view.setObjectName("ComboPopupView")
        view.setFrameShape(QFrame.Shape.NoFrame)
        view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setCursor(Qt.CursorShape.PointingHandCursor)

        c = COLORS
        view.setStyleSheet(
            f"""
            QAbstractItemView#ComboPopupView {{
                background-color: {c["bg_card"]};
                color: {c["text_primary"]};
                border: 1px solid {c["border_strong"]};
                border-radius: 10px;
                padding: 5px;
                outline: 0;
            }}
            QAbstractItemView#ComboPopupView::item {{
                min-height: 28px;
                padding: 4px 10px;
                border-radius: 6px;
                color: {c["text_primary"]};
                background-color: transparent;
            }}
            QAbstractItemView#ComboPopupView::item:hover {{
                background-color: {c["bg_input_hover"]};
                color: #FFFFFF;
            }}
            QAbstractItemView#ComboPopupView::item:selected {{
                background-color: {c["accent_soft"]};
                color: #FFFFFF;
            }}
            """
        )
        viewport = view.viewport()
        if viewport is not None:
            viewport.setStyleSheet("background-color: transparent;")

        if container is not None:
            container.setObjectName("ComboPopupContainer")
            if isinstance(container, QFrame):
                container.setFrameShape(QFrame.Shape.NoFrame)
            container.setWindowFlags(
                Qt.WindowType.Popup
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.NoDropShadowWindowHint
            )
            container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            container.setStyleSheet(
                "QFrame#ComboPopupContainer { background-color: transparent; border: none; }"
            )
            container.installEventFilter(self)
            self._configured_popup = container

    def clear(self):
        popup = self._get_popup_container()
        if popup is not None and popup.isVisible():
            if self._popup_anim is not None:
                self._popup_anim.stop()
                self._popup_anim = None
            self._finish_hide_popup()
        super().clear()

    def showPopup(self):
        if self._hiding_popup:
            if self._popup_anim is not None:
                self._popup_anim.stop()
                self._popup_anim = None
            self._finish_hide_popup()

        self._hiding_popup = False
        self._allow_instant_hide = False
        if self._popup_anim is not None:
            self._popup_anim.stop()
            self._popup_anim = None

        self._configure_popup()
        popup = self._get_popup_container()
        start_op = 0.0
        if popup is not None:
            popup.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            if popup.isVisible():
                start_op = float(popup.windowOpacity())
            popup.setWindowOpacity(start_op)

        super().showPopup()

        if popup is not None:
            combo_top_y = self.mapToGlobal(QPoint(0, 0)).y()
            offset_y = 4 if popup.y() >= combo_top_y else -4
            popup.move(popup.x(), popup.y() + offset_y)
            anim = QPropertyAnimation(popup, b"windowOpacity", self)
            anim.setDuration(140)
            anim.setStartValue(start_op)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._popup_anim = anim
            anim.start()

    def _start_fade_out(self):
        popup = self._get_popup_container()
        if popup is None or not popup.isVisible():
            self._allow_instant_hide = True
            try:
                super().hidePopup()
            finally:
                self._allow_instant_hide = False
            return

        if self._hiding_popup:
            return

        self._hiding_popup = True
        if self._popup_anim is not None:
            self._popup_anim.stop()
            self._popup_anim = None

        popup.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        anim = QPropertyAnimation(popup, b"windowOpacity", self)
        anim.setDuration(110)
        anim.setStartValue(float(popup.windowOpacity()))
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)
        anim.finished.connect(self._finish_hide_popup)
        self._popup_anim = anim
        anim.start()

    def hidePopup(self):
        if self._allow_instant_hide:
            super().hidePopup()
            return
        self._start_fade_out()

    def _finish_hide_popup(self):
        self._hiding_popup = False
        self._popup_anim = None
        self._allow_instant_hide = True
        popup = self._get_popup_container()
        try:
            super().hidePopup()
            if popup is not None and popup.isVisible():
                popup.hide()
        finally:
            self._allow_instant_hide = False
        if popup is not None:
            popup.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            popup.setWindowOpacity(1.0)

    def eventFilter(self, obj, event):
        if (
            obj is self._configured_popup
            and event.type() == QEvent.Type.Close
            and not self._allow_instant_hide
            and obj.isVisible()
        ):
            event.ignore()
            self._start_fade_out()
            return True
        return super().eventFilter(obj, event)

    def hideEvent(self, event):
        popup = self._get_popup_container()
        if popup is not None and popup.isVisible():
            if self._popup_anim is not None:
                self._popup_anim.stop()
                self._popup_anim = None
            self._hiding_popup = False
            self._allow_instant_hide = True
            try:
                super().hidePopup()
                popup.hide()
            finally:
                self._allow_instant_hide = False
            popup.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            popup.setWindowOpacity(1.0)
        super().hideEvent(event)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        icon_w = 14
        x = self.width() - icon_w - 10
        y = (self.height() - icon_w) // 2
        painter.drawPixmap(
            x, y, self._chevron_hover if self._hovered else self._chevron_idle
        )
        painter.end()


class SmoothMenu(QMenu):
    """QMenu arredondado translúcido com fade-in suave (110ms) ao abrir."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(get_app_stylesheet())
        self._fade_anim: QPropertyAnimation | None = None

    def showEvent(self, event):
        self.setWindowOpacity(0.0)
        super().showEvent(event)
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(110)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim = anim
        anim.start()


class SmoothScrollArea(QScrollArea):
    """
    QScrollArea com rolagem inercial suave (OutCubic, 220ms) para mouse wheel
    e suporte direto a trackpads de precisão (pixelDelta), sem barra visual ocupando largura.
    """

    def __init__(self, step_px: int = 76, duration_ms: int = 220, parent=None):
        super().__init__(parent)
        self._step_px = step_px
        self._duration_ms = duration_ms
        self._target_y: int | None = None
        self._scroll_anim: QPropertyAnimation | None = None

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def wheelEvent(self, event):
        vbar = self.verticalScrollBar()
        if vbar is None or vbar.maximum() <= vbar.minimum():
            event.ignore()
            return

        # Trackpad de precisão fornece pixelDelta diretamente (rolagem 1:1 fluida)
        pixel_dy = event.pixelDelta().y()
        if pixel_dy != 0:
            if self._scroll_anim is not None:
                self._scroll_anim.stop()
            new_val = max(vbar.minimum(), min(vbar.maximum(), vbar.value() - pixel_dy))
            vbar.setValue(new_val)
            self._target_y = new_val
            event.accept()
            return

        angle_dy = event.angleDelta().y()
        if angle_dy == 0:
            super().wheelEvent(event)
            return

        # Acumula o alvo se já houver uma animação em curso (efeito de momentum contínuo)
        running = (
            self._scroll_anim is not None
            and self._scroll_anim.state() == QPropertyAnimation.State.Running
        )
        base_y = (
            self._target_y if (running and self._target_y is not None) else vbar.value()
        )
        delta_px = round((angle_dy / 120.0) * self._step_px)
        new_target = max(vbar.minimum(), min(vbar.maximum(), base_y - delta_px))

        if new_target == vbar.value() and not running:
            event.accept()
            return

        self._target_y = new_target
        if self._scroll_anim is not None:
            self._scroll_anim.stop()

        anim = QPropertyAnimation(vbar, b"value", self)
        anim.setDuration(self._duration_ms)
        anim.setStartValue(vbar.value())
        anim.setEndValue(new_target)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._scroll_anim = anim
        anim.start()
        event.accept()


class LivePreviewWidget(QWidget):
    """
    Pré-visualização "viva" do widget PiP dentro do Launcher:
    - Exibe a FloatingToolbar real ao passar o mouse (respeitando o Modo Slim)
    - Responde a Scroll (tamanho) e Ctrl+Scroll (zoom)
    - Mantém API compatível com QLabel (setPixmap, setText, clear)
    """

    wheel_resize = pyqtSignal(int)
    wheel_zoom = pyqtSignal(int)
    stage_resized = pyqtSignal()

    def __init__(self, width: int = 290, height: int = 240, parent=None):
        super().__init__(parent)
        self.setMinimumSize(min(width, 260), min(height, 160))
        self.resize(width, height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)

        self._hide_toolbar = False
        self._has_pixmap = False
        self._pointer_over_content = False
        self._content_w = width
        self._content_h = height
        self._mode = "Círculo"
        self._last_toolbar_state: tuple | None = None
        self._last_toolbar_hotkeys: tuple | None = None
        self._current_pixmap = None
        self._crossfade_from = None
        self._crossfade_progress: float = 1.0
        self._crossfade_anim: QVariantAnimation | None = None

        self.video_label = QLabel(self)
        self.video_label.setGeometry(0, 0, width, height)
        self.video_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self.video_label.setStyleSheet(
            "background: transparent; border: none; color: #94A3B8; font-size: 12px;"
        )

        self.toolbar = FloatingToolbar(self)
        self._reposition_toolbar()
        self.toolbar.hide()

    def set_mode(self, mode: str):
        if mode != self._mode:
            self._mode = mode
            self._reposition_toolbar()

    def pixmap(self) -> QPixmap:
        """Retorna o pixmap atualmente exibido no preview."""
        if self._current_pixmap is not None and not self._current_pixmap.isNull():
            return self._current_pixmap
        return self.video_label.pixmap()

    def _reposition_toolbar(self):
        cw, ch = self.toolbar.adapt_to_size(
            self._content_w, self._content_h, mode=self._mode
        )
        self.toolbar.setGeometry(
            int((self.width() - cw) / 2),
            int((self.height() - ch) / 2),
            cw,
            ch,
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.video_label.setGeometry(0, 0, self.width(), self.height())
        self._reposition_toolbar()
        self.stage_resized.emit()

    def start_crossfade(self, duration_ms: int = 240):
        """Inicia cross-fade suave a partir do frame atualmente exibido no preview."""
        if self._crossfade_anim is not None:
            self._crossfade_anim.stop()
            self._crossfade_anim = None
        prev_pix = self.video_label.pixmap()
        if prev_pix.isNull() or not self.isVisible():
            self._crossfade_from = None
            self._crossfade_progress = 1.0
            return
        self._crossfade_from = prev_pix.copy()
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
        if self._current_pixmap is not None and not self._current_pixmap.isNull():
            self._apply_pixmap(self._current_pixmap)

    def _on_crossfade_finished(self):
        self._crossfade_anim = None
        self._crossfade_from = None
        self._crossfade_progress = 1.0
        if self._current_pixmap is not None and not self._current_pixmap.isNull():
            self.video_label.setPixmap(self._current_pixmap)

    def _apply_pixmap(self, pixmap: QPixmap | None):
        if pixmap is None:
            self.video_label.clear()
            return
        if (
            self._crossfade_from is not None
            and not self._crossfade_from.isNull()
            and self._crossfade_progress < 1.0
            and not pixmap.isNull()
            and self._crossfade_from.size() == pixmap.size()
        ):
            display = blend_pixmaps(
                self._crossfade_from, pixmap, self._crossfade_progress
            )
        else:
            display = pixmap
        self.video_label.setPixmap(display)

    def setPixmap(self, pixmap: QPixmap | None):
        self._current_pixmap = pixmap
        self._apply_pixmap(pixmap)
        if pixmap is not None and not pixmap.isNull():
            self._has_pixmap = True
            new_w, new_h = pixmap.width(), pixmap.height()
            if new_w != self._content_w or new_h != self._content_h:
                self._content_w, self._content_h = new_w, new_h
                self._reposition_toolbar()
        else:
            self._has_pixmap = False

    def setText(self, text: str):
        self.video_label.setText(text)
        if text:
            self._has_pixmap = False
            self._pointer_over_content = False
            self.toolbar.hide()

    def clear(self):
        self.video_label.clear()
        self._has_pixmap = False
        self._pointer_over_content = False
        self.toolbar.hide()

    def set_hide_toolbar(self, hidden: bool):
        self._hide_toolbar = bool(hidden)
        if self._hide_toolbar:
            self._pointer_over_content = False
            self.toolbar.hide()

    def sync_toolbar_states(
        self,
        *,
        is_mic_muted: bool,
        use_avatar: bool,
        is_audio_mode: bool,
        show_border: bool,
        hotkeys: dict[str, str] | None = None,
    ):
        state = (is_mic_muted, use_avatar, is_audio_mode, show_border)
        if state != self._last_toolbar_state:
            self._last_toolbar_state = state
            self.toolbar.update_states(
                is_mic_muted=is_mic_muted,
                use_avatar=use_avatar,
                is_audio_mode=is_audio_mode,
                show_border=show_border,
            )
        if hotkeys is not None:
            hk_key = tuple(sorted(hotkeys.items()))
            if hk_key != self._last_toolbar_hotkeys:
                self._last_toolbar_hotkeys = hk_key
                self.toolbar.update_tooltips(hotkeys)

    def _is_point_over_live_widget(self, pos: QPointF) -> bool:
        """Retorna True somente quando o cursor está sobre o widget renderizado (e não na área vazia do palco)."""
        if not self._has_pixmap or self._content_w <= 0 or self._content_h <= 0:
            return False
        if self.toolbar.isVisible() and self.toolbar.geometry().contains(pos.toPoint()):
            return True
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        rx = self._content_w / 2.0
        ry = self._content_h / 2.0
        dx = pos.x() - cx
        dy = pos.y() - cy
        if self._mode == "Círculo":
            return (dx * dx) / (rx * rx) + (dy * dy) / (ry * ry) <= 1.0
        return abs(dx) <= rx and abs(dy) <= ry

    def _update_toolbar_hover(self, over_content: bool):
        should_show = bool(over_content and not self._hide_toolbar and self._has_pixmap)
        if should_show:
            if not self._pointer_over_content or not self.toolbar.isVisible():
                self._pointer_over_content = True
                self.toolbar.fade_in()
        else:
            if self._pointer_over_content or self.toolbar.isVisible():
                self._pointer_over_content = False
                self.toolbar.fade_out()

    def enterEvent(self, event):
        if event is not None and hasattr(event, "position"):
            self._update_toolbar_hover(
                self._is_point_over_live_widget(event.position())
            )
        super().enterEvent(event)

    def mouseMoveEvent(self, event):
        self._update_toolbar_hover(self._is_point_over_live_widget(event.position()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._pointer_over_content = False
        self.toolbar.fade_out()
        super().leaveEvent(event)

    def wheelEvent(self, event):
        delta_y = event.angleDelta().y()
        if delta_y == 0:
            return
        step = 1 if delta_y > 0 else -1
        mods = event.modifiers()
        if mods & Qt.KeyboardModifier.ControlModifier:
            self.wheel_zoom.emit(step * 10)
        else:
            self.wheel_resize.emit(step * 20)
        event.accept()


class ModernMessageDialog(QDialog):
    """
    Diálogo de aviso/confirmação alinhado ao design Studio Dark do PiP Cam:
    - Barra de título escura nativa no Windows 10/11
    - Card elevado com badge circular de ícone vetorial SVG (info, warning, error, question)
    - Botões HoverAnimatedButton com destaque semântico (accent ou danger em ações destrutivas)
    - API estática compatível com QMessageBox (information, warning, critical, question)
    """

    _VARIANTS: ClassVar[dict[str, tuple[str, str, str]]] = {
        "info": ("info", COLORS["accent"], "rgba(91, 124, 250, 0.16)"),
        "warning": ("alert-triangle", COLORS["warning"], "rgba(245, 158, 11, 0.16)"),
        "error": ("alert-triangle", COLORS["danger"], "rgba(239, 68, 68, 0.16)"),
        "question": ("help-circle", COLORS["accent"], "rgba(91, 124, 250, 0.16)"),
        "danger_question": ("trash", COLORS["danger"], "rgba(239, 68, 68, 0.16)"),
    }

    def __init__(
        self,
        title: str,
        text: str,
        *,
        variant: str = "info",
        confirm_text: str = "Entendi",
        cancel_text: str | None = None,
        destructive: bool = False,
        default_cancel: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setStyleSheet(get_app_stylesheet())
        self.setModal(True)
        self.setMinimumWidth(390)
        self.setMaximumWidth(480)
        self._fade_anim: QPropertyAnimation | None = None

        effective_variant = (
            "danger_question" if (variant == "question" and destructive) else variant
        )
        icon_name, icon_color, badge_bg = self._VARIANTS.get(
            effective_variant, self._VARIANTS["info"]
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(14)

        card = QFrame()
        card.setObjectName("SettingsCard")
        card_layout = QHBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(14)

        icon_badge = QLabel()
        icon_badge.setFixedSize(40, 40)
        icon_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_badge.setPixmap(get_svg_pixmap(icon_name, color=icon_color, size=20))
        icon_badge.setStyleSheet(
            f"background-color: {badge_bg}; border-radius: 20px; border: none;"
        )
        card_layout.addWidget(icon_badge, 0, Qt.AlignmentFlag.AlignTop)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(6)

        title_lbl = QLabel(title)
        title_lbl.setStyleSheet(
            f"font-size: 15px; font-weight: 700; color: {COLORS['text_primary']};"
        )
        title_lbl.setWordWrap(True)

        body_lbl = QLabel(text)
        body_lbl.setStyleSheet(f"font-size: 13px; color: {COLORS['text_secondary']};")
        body_lbl.setWordWrap(True)
        body_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        text_col.addWidget(title_lbl)
        text_col.addWidget(body_lbl)
        card_layout.addLayout(text_col, 1)
        root.addWidget(card)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(8)
        footer.addStretch()

        self.btn_cancel: HoverAnimatedButton | None = None
        if cancel_text is not None:
            self.btn_cancel = HoverAnimatedButton(
                cancel_text,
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
            footer.addWidget(self.btn_cancel)

        is_danger_btn = destructive or variant == "error"
        self.btn_confirm = HoverAnimatedButton(
            confirm_text,
            bg=COLORS["danger"] if is_danger_btn else COLORS["accent"],
            hover_bg=COLORS["danger_hover"]
            if is_danger_btn
            else COLORS["accent_hover"],
            pressed_bg="#B91C1C" if is_danger_btn else COLORS["accent_pressed"],
            border="#00000000",
            hover_border="#00000000",
            text_color="#FFFFFF",
            hover_text_color="#FFFFFF",
            radius=8,
        )
        self.btn_confirm.setStyleSheet("font-size: 13px; font-weight: 600;")
        self.btn_confirm.setFixedHeight(34)
        self.btn_confirm.setMinimumWidth(98)
        self.btn_confirm.clicked.connect(self.accept)
        footer.addWidget(self.btn_confirm)

        if default_cancel and self.btn_cancel is not None:
            self.btn_cancel.setDefault(True)
            self.btn_cancel.setFocus()
        else:
            self.btn_confirm.setDefault(True)

        root.addLayout(footer)
        apply_windows_dark_titlebar(self)

    def showEvent(self, event):
        self.setWindowOpacity(0.0)
        super().showEvent(event)
        apply_windows_dark_titlebar(self)
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(120)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim = anim
        anim.start()

    @classmethod
    def information(
        cls, parent, title: str, text: str, *, confirm_text: str = "Entendi"
    ) -> QMessageBox.StandardButton:
        dlg = cls(title, text, variant="info", confirm_text=confirm_text, parent=parent)
        dlg.exec()
        return QMessageBox.StandardButton.Ok

    @classmethod
    def warning(
        cls, parent, title: str, text: str, *, confirm_text: str = "Entendi"
    ) -> QMessageBox.StandardButton:
        dlg = cls(
            title, text, variant="warning", confirm_text=confirm_text, parent=parent
        )
        dlg.exec()
        return QMessageBox.StandardButton.Ok

    @classmethod
    def critical(
        cls, parent, title: str, text: str, *, confirm_text: str = "Fechar"
    ) -> QMessageBox.StandardButton:
        dlg = cls(
            title, text, variant="error", confirm_text=confirm_text, parent=parent
        )
        dlg.exec()
        return QMessageBox.StandardButton.Ok

    @classmethod
    def question(
        cls,
        parent,
        title: str,
        text: str,
        buttons=QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        default_button=QMessageBox.StandardButton.No,
        *,
        confirm_text: str = "Confirmar",
        cancel_text: str = "Cancelar",
        destructive: bool = False,
    ) -> QMessageBox.StandardButton:
        del buttons
        dlg = cls(
            title,
            text,
            variant="question",
            confirm_text=confirm_text,
            cancel_text=cancel_text,
            destructive=destructive,
            default_cancel=(default_button == QMessageBox.StandardButton.No),
            parent=parent,
        )
        return (
            QMessageBox.StandardButton.Yes
            if dlg.exec() == QDialog.DialogCode.Accepted
            else QMessageBox.StandardButton.No
        )
