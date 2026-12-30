import math
from functools import lru_cache

import cv2
import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)

from classes.ui.icons import get_svg_pixmap

MODE_CIRCLE = "Círculo"
MODE_SQUARE = "1:1 (Quadrado)"
MODE_SQUIRCLE = "Squircle"
MODE_HEXAGON = "Hexágono"
MODE_4_3 = "4:3 (Retângulo)"
MODE_16_9 = "16:9 (Widescreen)"
MODE_9_16 = "9:16 (Vertical)"
MODE_CUSTOM_MASK = "Máscara Personalizada"

SUPPORTED_MODES = [
    MODE_CIRCLE,
    MODE_SQUARE,
    MODE_SQUIRCLE,
    MODE_HEXAGON,
    MODE_4_3,
    MODE_16_9,
    MODE_9_16,
    MODE_CUSTOM_MASK,
]

SUPPORTED_ROTATIONS = (0, 90, 180, 270)

BORDER_STYLE_SOLID = "Sólida"
BORDER_STYLE_GRADIENT = "Gradiente"
BORDER_STYLES = [
    BORDER_STYLE_SOLID,
    BORDER_STYLE_GRADIENT,
]

VIDEO_FILTER_NATURAL = "Natural"
VIDEO_FILTER_BW = "Preto e Branco"
VIDEO_FILTER_WARM = "Quente"
VIDEO_FILTER_COOL = "Frio"
VIDEO_FILTER_VIGNETTE = "Vinheta"
VIDEO_FILTERS = [
    VIDEO_FILTER_NATURAL,
    VIDEO_FILTER_BW,
    VIDEO_FILTER_WARM,
    VIDEO_FILTER_COOL,
    VIDEO_FILTER_VIGNETTE,
]

APPEARANCE_PRESETS: dict[str, dict] = {
    "Reunião": {
        "border_mode": "Cor Sólida",
        "show_border": False,
        "border_style": BORDER_STYLE_SOLID,
        "corner_radius": 16,
        "drop_shadow": True,
        "widget_opacity": 100,
        "show_mute_badge": True,
    },
    "Streamer": {
        "border_mode": "Cor Sólida",
        "show_border": True,
        "border_style": BORDER_STYLE_GRADIENT,
        "border_color": "#5B7CFA",
        "border_color_2": "#EC4899",
        "border_gradient_angle": 45,
        "border_width": 6,
        "corner_radius": 22,
        "drop_shadow": True,
        "widget_opacity": 100,
        "show_mute_badge": True,
    },
    "Discord": {
        "border_mode": "Sinalizador de Áudio",
        "show_border": True,
        "border_style": BORDER_STYLE_SOLID,
        "audio_idle_color": "#2d2d2d",
        "audio_active_color": "#2ecc71",
        "audio_glow": True,
        "border_width": 6,
        "corner_radius": 25,
        "drop_shadow": True,
        "widget_opacity": 100,
        "show_mute_badge": True,
    },
    "Minimalista": {
        "border_mode": "Cor Sólida",
        "show_border": True,
        "border_style": BORDER_STYLE_SOLID,
        "border_color": "#F8FAFC",
        "border_width": 3,
        "corner_radius": 14,
        "drop_shadow": False,
        "widget_opacity": 95,
        "show_mute_badge": False,
    },
}


def compute_dimensions(base_width: int, mode: str) -> tuple[int, int]:
    """
    Calcula (largura, altura) em pixels para o formato selecionado a partir de um tamanho base.

    - Círculo / 1:1 -> base_width x base_width
    - 4:3           -> base_width x (base_width * 3/4)
    - 16:9          -> base_width x (base_width * 9/16)
    - 9:16          -> (base_width * 9/16) x base_width
    """
    base_width = max(1, int(base_width))
    if "4:3" in mode:
        return base_width, max(1, int(base_width * 0.75))
    if "16:9" in mode:
        return base_width, max(1, int(base_width * 9 / 16))
    if "9:16" in mode:
        return max(1, int(base_width * 9 / 16)), base_width
    return base_width, base_width


def min_base_size_for_mode(mode: str, min_dim: int = 120) -> int:
    """
    Retorna o menor `base_width` que garante largura >= min_dim E altura >= min_dim
    para o formato selecionado (ex.: 120 em 1:1/Círculo, 160 em 4:3, 214 em 16:9 e 9:16).
    """
    min_dim = max(1, int(min_dim))
    if "4:3" in mode:
        return math.ceil(min_dim * 4 / 3)
    if "16:9" in mode or "9:16" in mode:
        return math.ceil(min_dim * 16 / 9)
    return min_dim


def compute_preview_dimensions(
    max_w: int, max_h: int, mode: str, base_size: int | None = None
) -> tuple[int, int]:
    """
    Calcula as dimensões (w, h) da pré-visualização mantendo exatamente a proporção
    do formato escolhido e respeitando o limite (max_w, max_h) da interface.

    Quando `base_size` é informado, reflete o tamanho real (1:1) até atingir
    os limites disponíveis do palco sem nunca estourar (max_w, max_h).
    """
    max_w = max(1, int(max_w))
    max_h = max(1, int(max_h))

    if base_size is not None:
        real_w, real_h = compute_dimensions(base_size, mode)
        scale = min(1.0, max_w / real_w, max_h / real_h)
        return max(1, int(real_w * scale)), max(1, int(real_h * scale))

    if "4:3" in mode:
        ratio = 4.0 / 3.0
    elif "16:9" in mode:
        ratio = 16.0 / 9.0
    elif "9:16" in mode:
        ratio = 9.0 / 16.0
    else:
        ratio = 1.0

    if (max_w / max_h) > ratio:
        h = max_h
        w = max(1, int(h * ratio))
    else:
        w = max_w
        h = max(1, int(w / ratio))
    return w, h


@lru_cache(maxsize=128)
def _get_mask_path(
    target_w: int,
    target_h: int,
    mode: str,
    clip_margin: float,
    corner_radius: int | None = None,
) -> QPainterPath:
    """
    Retorna um QPainterPath cacheado para a máscara geométrica,
    evitando reconstrução a cada frame.
    """
    path = QPainterPath()
    draw_w = max(1.0, target_w - 2 * clip_margin)
    draw_h = max(1.0, target_h - 2 * clip_margin)

    if mode == MODE_CIRCLE:
        path.addEllipse(clip_margin, clip_margin, draw_w, draw_h)
    elif mode == MODE_SQUIRCLE:
        # Superelipse suave (estilo macOS/iOS squircle) com curvas de Bézier cúbicas
        x0 = clip_margin
        y0 = clip_margin
        x1 = clip_margin + draw_w
        y1 = clip_margin + draw_h
        mx = x0 + draw_w / 2.0
        my = y0 + draw_h / 2.0
        kx = draw_w * 0.44
        ky = draw_h * 0.44
        path.moveTo(mx, y0)
        path.cubicTo(mx + kx, y0, x1, my - ky, x1, my)
        path.cubicTo(x1, my + ky, mx + kx, y1, mx, y1)
        path.cubicTo(mx - kx, y1, x0, my + ky, x0, my)
        path.cubicTo(x0, my - ky, mx - kx, y0, mx, y0)
        path.closeSubpath()
    elif mode == MODE_HEXAGON:
        # Hexágono regular com vértices levemente arredondados
        cx = clip_margin + draw_w / 2.0
        cy = clip_margin + draw_h / 2.0
        rx = draw_w / 2.0
        ry = draw_h / 2.0
        pts = [
            QPointF(
                cx + rx * math.cos(math.radians(60 * i - 90)),
                cy + ry * math.sin(math.radians(60 * i - 90)),
            )
            for i in range(6)
        ]
        round_frac = 0.08
        for i in range(6):
            p_prev = pts[(i - 1) % 6]
            p_curr = pts[i]
            p_next = pts[(i + 1) % 6]
            start = QPointF(
                p_curr.x() + (p_prev.x() - p_curr.x()) * round_frac,
                p_curr.y() + (p_prev.y() - p_curr.y()) * round_frac,
            )
            end = QPointF(
                p_curr.x() + (p_next.x() - p_curr.x()) * round_frac,
                p_curr.y() + (p_next.y() - p_curr.y()) * round_frac,
            )
            if i == 0:
                path.moveTo(start)
            else:
                path.lineTo(start)
            path.quadTo(p_curr, end)
        path.closeSubpath()
    else:
        max_r = min(draw_w, draw_h) / 2.0
        if corner_radius is None:
            radius = min(25.0, min(draw_w, draw_h) / 6.0)
        else:
            radius = max(0.0, min(float(corner_radius), max_r))
        if radius <= 0.0:
            path.addRect(clip_margin, clip_margin, draw_w, draw_h)
        else:
            path.addRoundedRect(clip_margin, clip_margin, draw_w, draw_h, radius, radius)
    return path


def _build_linear_gradient(
    width: float,
    height: float,
    color1: str,
    color2: str,
    angle_deg: float = 45.0,
) -> QLinearGradient:
    """Cria um QLinearGradient orientado por ângulo (em graus) cobrindo (width x height)."""
    c1 = QColor(color1)
    if not c1.isValid():
        c1 = QColor("#5B7CFA")
    c2 = QColor(color2)
    if not c2.isValid():
        c2 = QColor("#A855F7")

    rad = math.radians(float(angle_deg) % 360.0)
    cx, cy = width / 2.0, height / 2.0
    dx = math.cos(rad) * cx
    dy = math.sin(rad) * cy
    grad = QLinearGradient(QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy))
    grad.setColorAt(0.0, c1)
    grad.setColorAt(1.0, c2)
    return grad


def rotate_frame(frame_bgr: np.ndarray, rotation: int) -> np.ndarray:
    """Rotaciona um frame BGR em múltiplos de 90° no sentido horário (0, 90, 180, 270)."""
    rot = int(rotation) % 360
    if rot == 90:
        return cv2.rotate(frame_bgr, cv2.ROTATE_90_CLOCKWISE)
    if rot == 180:
        return cv2.rotate(frame_bgr, cv2.ROTATE_180)
    if rot == 270:
        return cv2.rotate(frame_bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return frame_bgr


def create_brb_image(
    base_image: QImage | QPixmap | None,
    target_w: int,
    target_h: int,
    text: str = "Volto já",
) -> QImage:
    """
    Gera um QImage estilizado de 'Volto já' (BRB) desfocando/escurecendo o último frame
    capturado (ou um fundo escuro elegante) com uma pílula centralizada.
    """
    w = max(1, int(target_w))
    h = max(1, int(target_h))
    canvas = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(QColor("#11141D"))

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    if base_image is not None and not base_image.isNull():
        # Mantém proporção (center-crop) antes de desfocar para nunca deformar ao trocar formato
        small_w = max(8, w // 14)
        small_h = max(8, h // 14)
        if isinstance(base_image, QImage):
            fitted = base_image.scaled(
                w,
                h,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            cx = max(0, (fitted.width() - w) // 2)
            cy = max(0, (fitted.height() - h) // 2)
            cropped = fitted.copy(cx, cy, w, h)
            blurred = cropped.scaled(
                small_w,
                small_h,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ).scaled(
                w,
                h,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawImage(0, 0, blurred)
        else:
            fitted_pix = base_image.scaled(
                w,
                h,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            cx = max(0, (fitted_pix.width() - w) // 2)
            cy = max(0, (fitted_pix.height() - h) // 2)
            cropped_pix = fitted_pix.copy(cx, cy, w, h)
            blurred_pix = cropped_pix.scaled(
                small_w,
                small_h,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ).scaled(
                w,
                h,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(0, 0, blurred_pix)
        painter.fillRect(0, 0, w, h, QColor(12, 15, 22, 150))
    else:
        grad = _build_linear_gradient(w, h, "#11141D", "#1E2538", 135.0)
        painter.fillRect(0, 0, w, h, QBrush(grad))

    label = (text or "Volto já").strip() or "Volto já"
    min_dim = min(w, h)
    font_px = max(11, min(22, round(min_dim * 0.08)))
    font = QFont("Segoe UI")
    font.setPixelSize(font_px)
    font.setBold(True)
    painter.setFont(font)
    fm = QFontMetrics(font)

    icon_sz = max(12, min(20, round(font_px * 0.95)))
    max_text_w = max(30, int(w * 0.72) - icon_sz - 24)
    elided = fm.elidedText(label, Qt.TextElideMode.ElideRight, max_text_w)
    text_w = fm.horizontalAdvance(elided)
    pill_w = min(w - 20, text_w + icon_sz + 28)
    pill_h = max(28, fm.height() + 14)
    pill_rect = QRectF((w - pill_w) / 2.0, (h - pill_h) / 2.0, pill_w, pill_h)

    painter.setPen(QPen(QColor(255, 255, 255, 48), 1.2))
    painter.setBrush(QColor(15, 17, 23, 210))
    painter.drawRoundedRect(pill_rect, pill_h / 2.0, pill_h / 2.0)

    pause_pix = get_svg_pixmap("pause", color="#F8FAFC", size=icon_sz)
    icon_x = round(pill_rect.x() + 12)
    icon_y = round(pill_rect.y() + (pill_h - icon_sz) / 2.0)
    painter.drawPixmap(icon_x, icon_y, pause_pix)

    painter.setPen(QColor("#F8FAFC"))
    text_rect = QRectF(
        pill_rect.x() + icon_sz + 18,
        pill_rect.y(),
        max(1.0, pill_w - icon_sz - 26),
        pill_h,
    )
    painter.drawText(
        text_rect,
        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
        elided,
    )
    painter.end()
    return canvas


def _draw_lower_third(
    painter: QPainter,
    target_w: int,
    target_h: int,
    mode: str,
    margin: float,
    title: str,
    subtitle: str = "",
    bg_color: str = "#0F1117",
) -> None:
    """Desenha uma faixa/etiqueta discreta (Lower-Third) na parte inferior do widget."""
    t = (title or "").strip()
    s = (subtitle or "").strip()
    if not t and not s:
        return

    draw_w = max(1.0, target_w - 2 * margin)
    draw_h = max(1.0, target_h - 2 * margin)
    min_dim = min(draw_w, draw_h)

    title_px = max(10, min(18, round(min_dim * 0.062)))
    sub_px = max(8, min(13, round(min_dim * 0.044)))

    title_font = QFont("Segoe UI")
    title_font.setPixelSize(title_px)
    title_font.setBold(True)
    sub_font = QFont("Segoe UI")
    sub_font.setPixelSize(sub_px)

    fm_t = QFontMetrics(title_font)
    fm_s = QFontMetrics(sub_font)

    # Largura útil menor em Círculo/Hexágono para não cortar nas bordas curvas
    width_ratio = 0.68 if mode in (MODE_CIRCLE, MODE_HEXAGON) else 0.84
    max_pill_w = max(48.0, draw_w * width_ratio)
    pad_x = max(8.0, min(14.0, min_dim * 0.04))
    pad_y = max(4.0, min(8.0, min_dim * 0.025))
    inner_max_w = max(24, int(max_pill_w - 2 * pad_x))

    elided_t = fm_t.elidedText(t, Qt.TextElideMode.ElideRight, inner_max_w) if t else ""
    elided_s = fm_s.elidedText(s, Qt.TextElideMode.ElideRight, inner_max_w) if s else ""

    content_w = max(
        fm_t.horizontalAdvance(elided_t) if elided_t else 0,
        fm_s.horizontalAdvance(elided_s) if elided_s else 0,
    )
    pill_w = min(max_pill_w, content_w + 2 * pad_x)
    line_gap = 2.0 if (elided_t and elided_s) else 0.0
    pill_h = (
        (fm_t.height() if elided_t else 0)
        + (fm_s.height() if elided_s else 0)
        + line_gap
        + 2 * pad_y
    )

    bottom_inset = (
        max(14.0, draw_h * 0.11)
        if mode in (MODE_CIRCLE, MODE_HEXAGON)
        else max(8.0, draw_h * 0.05)
    )
    px = margin + (draw_w - pill_w) / 2.0
    py = max(margin + 4.0, margin + draw_h - bottom_inset - pill_h)
    pill_rect = QRectF(px, py, pill_w, pill_h)

    base_col = QColor(bg_color)
    if not base_col.isValid():
        base_col = QColor("#0F1117")
    base_col.setAlpha(212)

    painter.save()
    painter.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
    painter.setBrush(base_col)
    radius = min(10.0, pill_h / 2.0)
    painter.drawRoundedRect(pill_rect, radius, radius)

    curr_y = py + pad_y
    if elided_t:
        painter.setFont(title_font)
        painter.setPen(QColor("#F8FAFC"))
        painter.drawText(
            QRectF(px + pad_x, curr_y, pill_w - 2 * pad_x, fm_t.height()),
            Qt.AlignmentFlag.AlignCenter,
            elided_t,
        )
        curr_y += fm_t.height() + line_gap

    if elided_s:
        painter.setFont(sub_font)
        painter.setPen(QColor("#CBD5E1"))
        painter.drawText(
            QRectF(px + pad_x, curr_y, pill_w - 2 * pad_x, fm_s.height()),
            Qt.AlignmentFlag.AlignCenter,
            elided_s,
        )
    painter.restore()


def _draw_mute_badge(
    painter: QPainter,
    target_w: int,
    target_h: int,
    mode: str,
    margin: float,
) -> None:
    """Desenha um badge circular discreto de microfone mudo no canto inferior direito."""
    draw_w = max(1.0, target_w - 2 * margin)
    draw_h = max(1.0, target_h - 2 * margin)
    min_dim = min(draw_w, draw_h)
    badge_d = max(20, min(34, round(min_dim * 0.14)))
    radius = badge_d / 2.0

    if mode in (MODE_CIRCLE, MODE_HEXAGON):
        cx = margin + draw_w / 2.0 + (draw_w / 2.0 - radius * 0.75) * 0.7071
        cy = margin + draw_h / 2.0 + (draw_h / 2.0 - radius * 0.75) * 0.7071
    else:
        inset = max(6.0, min(14.0, min_dim * 0.05))
        cx = margin + draw_w - inset - radius
        cy = margin + draw_h - inset - radius

    cx = max(radius + 2.0, min(target_w - radius - 2.0, cx))
    cy = max(radius + 2.0, min(target_h - radius - 2.0, cy))

    painter.save()
    painter.setPen(QPen(QColor(15, 17, 23, 225), 2.0))
    painter.setBrush(QColor("#EF4444"))
    painter.drawEllipse(QPointF(cx, cy), radius, radius)

    icon_sz = max(10, round(badge_d * 0.56))
    mic_pix = get_svg_pixmap("mic-off", color="#FFFFFF", size=icon_sz)
    painter.drawPixmap(
        round(cx - icon_sz / 2.0),
        round(cy - icon_sz / 2.0),
        mic_pix,
    )
    painter.restore()


@lru_cache(maxsize=32)
def _get_vignette_mask(w: int, h: int) -> np.ndarray:
    """Retorna máscara radial float32 cacheada (h, w, 1) para efeito de vinheta suave."""
    x = np.linspace(-1.0, 1.0, max(1, int(w)), dtype=np.float32)
    y = np.linspace(-1.0, 1.0, max(1, int(h)), dtype=np.float32)
    xv, yv = np.meshgrid(x, y)
    r2 = xv * xv + yv * yv
    mask = np.clip(1.0 - 0.36 * r2, 0.35, 1.0)
    return mask[:, :, np.newaxis]


def apply_video_adjustments(
    frame_bgr: np.ndarray,
    brightness: int = 0,
    contrast: int = 100,
    saturation: int = 100,
    video_filter: str = VIDEO_FILTER_NATURAL,
) -> np.ndarray:
    """
    Aplica ajustes leves de brilho, contraste, saturação e filtro rápido sobre um
    frame BGR já redimensionado (custo mínimo de CPU; no-op quando tudo está no padrão).
    """
    brightness = max(-50, min(50, int(brightness)))
    contrast = max(50, min(150, int(contrast)))
    saturation = max(0, min(200, int(saturation)))
    vfilter = video_filter if video_filter in VIDEO_FILTERS else VIDEO_FILTER_NATURAL

    if (
        brightness == 0
        and contrast == 100
        and saturation == 100
        and vfilter == VIDEO_FILTER_NATURAL
    ):
        return frame_bgr

    out = frame_bgr
    if brightness != 0 or contrast != 100:
        alpha = contrast / 100.0
        beta = brightness * 1.6 + 128.0 * (1.0 - alpha)
        out = cv2.convertScaleAbs(out, alpha=alpha, beta=beta)

    if vfilter == VIDEO_FILTER_BW:
        gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
        out = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    else:
        if saturation != 100:
            hsv = cv2.cvtColor(out, cv2.COLOR_BGR2HSV).astype(np.float32)
            hsv[:, :, 1] = np.clip(hsv[:, :, 1] * (saturation / 100.0), 0.0, 255.0)
            out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

        if vfilter == VIDEO_FILTER_WARM:
            f = out.astype(np.float32)
            f[:, :, 0] *= 0.90  # B
            f[:, :, 1] *= 1.03  # G
            f[:, :, 2] *= 1.14  # R
            out = np.clip(f, 0.0, 255.0).astype(np.uint8)
        elif vfilter == VIDEO_FILTER_COOL:
            f = out.astype(np.float32)
            f[:, :, 0] *= 1.14  # B
            f[:, :, 1] *= 1.02  # G
            f[:, :, 2] *= 0.90  # R
            out = np.clip(f, 0.0, 255.0).astype(np.uint8)
        elif vfilter == VIDEO_FILTER_VIGNETTE:
            h, w = out.shape[:2]
            mask = _get_vignette_mask(w, h)
            out = np.clip(out.astype(np.float32) * mask, 0.0, 255.0).astype(np.uint8)

    return out


def process_frame(
    frame,
    zoom,
    pan_x,
    pan_y,
    target_w,
    target_h,
    mirror=True,
    *,
    brightness: int = 0,
    contrast: int = 100,
    saturation: int = 100,
    video_filter: str = VIDEO_FILTER_NATURAL,
    bg_processor=None,
    vbg_mode: str = "Nenhum",
    vbg_engine: str = "IA (Automático)",
    vbg_blur: int = 21,
    vbg_color: str = "#161A24",
    vbg_color_2: str = "#5B7CFA",
    vbg_image: str = "",
    vbg_chroma_color: str = "#00ff00",
    vbg_chroma_tolerance: int = 45,
    rotation: int = 0,
):
    """
    Recebe um frame bruto do OpenCV (numpy array) e aplica zoom, pan, crop de
    aspect ratio, redimensionamento antecipado (CV2), espelhamento opcional e
    conversão BGR->RGB. Retorna uma cópia segura em QImage (sem risco de use-after-free).

    Args:
        frame (numpy.ndarray): Frame capturado da câmera em BGR.
        zoom (int): Valor do zoom (100 a 500), onde 100 é 1x e 500 é 5x.
        pan_x (int): Alinhamento horizontal (0 a 100).
        pan_y (int): Alinhamento vertical (0 a 100).
        target_w (int): Largura desejada da imagem final.
        target_h (int): Altura desejada da imagem final.
        mirror (bool, optional): Se True, espelha horizontalmente. Padrão é True.

    Returns:
        QImage | None: Frame processado nas dimensões alvo (target_w x target_h).
    """
    if frame is None or getattr(frame, "size", 0) == 0:
        return None
    if target_w <= 0 or target_h <= 0:
        return None

    if rotation:
        frame = rotate_frame(frame, rotation)

    h_orig, w_orig = frame.shape[:2]
    if h_orig <= 0 or w_orig <= 0:
        return None

    # Passo 1: Recorte de zoom com pan
    if zoom > 100:
        zoom_f = zoom / 100.0
        new_h = max(1, int(h_orig / zoom_f))
        new_w = max(1, int(w_orig / zoom_f))

        pan_x_val = max(0.0, min(1.0, pan_x / 100.0))
        pan_y_val = max(0.0, min(1.0, pan_y / 100.0))

        y_o = int((h_orig - new_h) * pan_y_val)
        x_o = int((w_orig - new_w) * pan_x_val)

        frame = frame[y_o : y_o + new_h, x_o : x_o + new_w]

    # Passo 2: Recorte para o aspect ratio desejado
    h_f, w_f = frame.shape[:2]
    target_ratio = target_w / target_h

    if (w_f / h_f) > target_ratio:
        crop_w = max(1, int(h_f * target_ratio))
        offset = max(0, (w_f - crop_w) // 2)
        frame = frame[:, offset : offset + crop_w]
    else:
        crop_h = max(1, int(w_f / target_ratio))
        offset = max(0, (h_f - crop_h) // 2)
        frame = frame[offset : offset + crop_h, :]

    # Passo 3: Redimensionar ANTES de flip/cvtColor para processar menos pixels
    h_c, w_c = frame.shape[:2]
    if w_c != target_w or h_c != target_h:
        interp = (
            cv2.INTER_AREA if (w_c > target_w or h_c > target_h) else cv2.INTER_LINEAR
        )
        frame = cv2.resize(frame, (target_w, target_h), interpolation=interp)

    # Passo 4: Espelhamento opcional da webcam, fundo virtual, ajustes de imagem e BGR->RGB
    if mirror:
        frame = cv2.flip(frame, 1)

    if bg_processor is not None and vbg_mode and vbg_mode != "Nenhum":
        frame = bg_processor.apply(
            frame,
            mode=vbg_mode,
            engine=vbg_engine,
            blur_strength=vbg_blur,
            color1=vbg_color,
            color2=vbg_color_2,
            image_path=vbg_image,
            chroma_color=vbg_chroma_color,
            chroma_tolerance=vbg_chroma_tolerance,
        )

    frame = apply_video_adjustments(
        frame,
        brightness=brightness,
        contrast=contrast,
        saturation=saturation,
        video_filter=video_filter,
    )

    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    if not frame.flags["C_CONTIGUOUS"]:
        frame = np.ascontiguousarray(frame)

    # .copy() garante posse da memória pelo QImage após o GC do array NumPy
    return QImage(
        frame.data,
        frame.shape[1],
        frame.shape[0],
        frame.shape[1] * 3,
        QImage.Format.Format_RGB888,
    ).copy()


def create_masked_pixmap(
    image_or_pixmap,
    target_w,
    target_h,
    mode,
    border_color,
    border_width=6.0,
    show_border=True,
    *,
    corner_radius: int | None = None,
    border_style: str = BORDER_STYLE_SOLID,
    border_color_2: str = "",
    border_gradient_angle: int = 45,
    drop_shadow: bool = False,
    glow_color: str = "",
    reserve_effect_pad: bool = False,
    bg_mode: str = "Transparente",
    bg_color: str = "#161A24",
    bg_color_2: str = "#5B7CFA",
    bg_pixmap: QPixmap | None = None,
    show_mute_badge: bool = False,
    audio_pulse: float = 0.0,
    lower_third_enabled: bool = False,
    lower_third_title: str = "",
    lower_third_subtitle: str = "",
    lower_third_color: str = "#0F1117",
    custom_mask_pixmap: QPixmap | None = None,
    content_offset_y: float = 0.0,
):
    """
    Gera um QPixmap final com o formato especificado (Círculo, Quadrado, Squircle,
    Hexágono, 4:3, 16:9, 9:16 ou Máscara Personalizada PNG), fundo opcional,
    efeitos (sombra projetada / glow reativo proporcional ao áudio),
    borda (sólida ou gradiente), lower-third opcional e badge de microfone mudo.
    """
    if target_w <= 0 or target_h <= 0:
        return QPixmap()

    out_pixmap = QPixmap(target_w, target_h)
    out_pixmap.fill(Qt.GlobalColor.transparent)
    if image_or_pixmap is None:
        return out_pixmap

    pulse = max(0.0, min(1.0, float(audio_pulse)))
    use_custom_mask = (
        mode == MODE_CUSTOM_MASK
        and custom_mask_pixmap is not None
        and not custom_mask_pixmap.isNull()
    )

    painter = QPainter(out_pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    has_glow = bool(glow_color and QColor(glow_color).isValid())
    effect_pad = (
        max(6.0, min(12.0, min(target_w, target_h) * 0.04))
        if (not use_custom_mask and (drop_shadow or has_glow or reserve_effect_pad))
        else 0.0
    )
    eff_border_w = (
        float(border_width) + pulse * 4.5 if (show_border and border_width > 0) else 0.0
    )
    base_margin = max(3.0, eff_border_w / 2.0) if (show_border and not use_custom_mask) else 1.0
    clip_margin = min(
        base_margin + effect_pad, max(1.0, min(target_w, target_h) / 2.0 - 4.0)
    )
    path = _get_mask_path(target_w, target_h, mode, clip_margin, corner_radius)

    # Recorte estritamente externo para sombra e glow (nunca vazam para dentro da borda/transparência)
    if not use_custom_mask and (drop_shadow or has_glow):
        outer_clip = QPainterPath()
        outer_clip.addRect(0.0, 0.0, float(target_w), float(target_h))
        outer_clip = outer_clip.subtracted(path)

        painter.save()
        painter.setClipPath(outer_clip)

        # 1. Sombra projetada suave (apenas exterior)
        if drop_shadow:
            for spread, alpha in ((10.0, 14), (6.0, 24), (3.0, 38)):
                painter.save()
                painter.translate(0.0, 2.5)
                shadow_pen = QPen(QColor(0, 0, 0, alpha))
                shadow_pen.setWidthF(spread)
                painter.setPen(shadow_pen)
                painter.setBrush(QColor(0, 0, 0, alpha))
                painter.drawPath(path)
                painter.restore()

        # 2. Glow externo suave reativo ao áudio (proporcional a pulse quando ativo)
        if has_glow:
            glow_base = QColor(glow_color)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            base_w = float(eff_border_w if show_border else 4.0)
            pulse_boost = 1.0 + pulse * 0.65
            for extra_w, alpha in (
                (14.0, 14),
                (10.0, 24),
                (7.0, 38),
                (4.0, 56),
            ):
                gc = QColor(glow_base)
                gc.setAlpha(min(220, round(alpha * pulse_boost)))
                gpen = QPen(gc)
                gpen.setWidthF(base_w + extra_w * (1.0 + pulse * 0.35))
                painter.setPen(gpen)
                painter.drawPath(path)

        painter.restore()

    if not use_custom_mask:
        painter.setClipPath(path)

    # 3. Fundo dentro da máscara (útil para avatares PNG/WebP transparentes)
    dest_rect = (
        QRectF(
            math.floor(clip_margin) - 1.0,
            math.floor(clip_margin) - 1.0,
            max(1.0, math.ceil(target_w - 2 * clip_margin) + 2.0),
            max(1.0, math.ceil(target_h - 2 * clip_margin) + 2.0),
        )
        if effect_pad > 0.0
        else QRectF(0.0, 0.0, float(target_w), float(target_h))
    )
    if bg_mode == "Cor Sólida":
        bc = QColor(bg_color)
        if not bc.isValid():
            bc = QColor("#161A24")
        if use_custom_mask:
            painter.fillRect(0, 0, target_w, target_h, bc)
        else:
            painter.fillPath(path, bc)
    elif bg_mode == "Gradiente":
        bg_grad = _build_linear_gradient(
            target_w, target_h, bg_color or "#161A24", bg_color_2 or "#5B7CFA", 45.0
        )
        if use_custom_mask:
            painter.fillRect(0, 0, target_w, target_h, QBrush(bg_grad))
        else:
            painter.fillPath(path, QBrush(bg_grad))
    elif bg_mode == "Imagem" and bg_pixmap is not None and not bg_pixmap.isNull():
        scaled_bg = bg_pixmap.scaled(
            target_w,
            target_h,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        bg_x = (scaled_bg.width() - target_w) // 2
        bg_y = (scaled_bg.height() - target_h) // 2
        painter.drawPixmap(0, 0, scaled_bg, bg_x, bg_y, target_w, target_h)

    # 4. Imagem / Frame principal (com deslocamento vertical opcional para PNGTuber bounce)
    draw_x = round(dest_rect.x())
    draw_y = round(dest_rect.y() + float(content_offset_y))
    draw_w = max(1, round(dest_rect.width()))
    draw_h = max(1, round(dest_rect.height()))

    if isinstance(image_or_pixmap, QImage):
        if (
            effect_pad == 0.0
            and content_offset_y == 0.0
            and image_or_pixmap.width() == target_w
            and image_or_pixmap.height() == target_h
        ):
            painter.drawImage(0, 0, image_or_pixmap)
        else:
            scaled = image_or_pixmap.scaled(
                draw_w,
                draw_h,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            crop_x = max(0, (scaled.width() - draw_w) // 2)
            crop_y = max(0, (scaled.height() - draw_h) // 2)
            painter.drawImage(draw_x, draw_y, scaled, crop_x, crop_y, draw_w, draw_h)
    else:
        if (
            effect_pad == 0.0
            and content_offset_y == 0.0
            and image_or_pixmap.width() == target_w
            and image_or_pixmap.height() == target_h
        ):
            painter.drawPixmap(0, 0, image_or_pixmap)
        else:
            pixmap = image_or_pixmap.scaled(
                draw_w,
                draw_h,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            crop_x = (pixmap.width() - draw_w) // 2
            crop_y = (pixmap.height() - draw_h) // 2
            painter.drawPixmap(draw_x, draw_y, pixmap, crop_x, crop_y, draw_w, draw_h)

    if use_custom_mask and custom_mask_pixmap is not None:
        scaled_mask = custom_mask_pixmap.scaled(
            target_w,
            target_h,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        painter.drawPixmap(0, 0, scaled_mask)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

    painter.setClipping(False)

    # 5. Borda (Sólida ou Gradiente; proporcional ao áudio quando audio_pulse > 0)
    if show_border and eff_border_w > 0 and not use_custom_mask:
        color = QColor(border_color)
        if not color.isValid():
            color = QColor("#4d6fc4")

        if border_style == BORDER_STYLE_GRADIENT:
            grad = _build_linear_gradient(
                target_w,
                target_h,
                color.name(),
                border_color_2 or "#A855F7",
                border_gradient_angle,
            )
            pen = QPen(QBrush(grad), float(eff_border_w))
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        else:
            pen = QPen(color)
            pen.setWidthF(float(eff_border_w))
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)

    # 6. Rótulo / Lower-Third opcional
    if lower_third_enabled and (lower_third_title or lower_third_subtitle):
        _draw_lower_third(
            painter,
            target_w,
            target_h,
            mode,
            clip_margin,
            lower_third_title,
            lower_third_subtitle,
            lower_third_color,
        )

    # 7. Badge de microfone mudo
    if show_mute_badge:
        _draw_mute_badge(painter, target_w, target_h, mode, clip_margin)

    painter.end()
    return out_pixmap


def process_avatar(pixmap, zoom, pan_x, pan_y, target_w, target_h, mirror=False):
    """
    Aplica zoom, alinhamento (pan) e espelhamento horizontal opcional em um QPixmap
    de avatar, retornando um QImage nas dimensões exatas (target_w x target_h).
    """
    if pixmap is None or pixmap.isNull():
        return None
    if target_w <= 0 or target_h <= 0:
        return None

    w_orig = pixmap.width()
    h_orig = pixmap.height()
    if w_orig <= 0 or h_orig <= 0:
        return None

    # Passo 1: Aplica zoom recortando da imagem original
    if zoom > 100:
        zoom_f = zoom / 100.0
        new_w = max(1, int(w_orig / zoom_f))
        new_h = max(1, int(h_orig / zoom_f))

        pan_x_val = max(0.0, min(1.0, pan_x / 100.0))
        pan_y_val = max(0.0, min(1.0, pan_y / 100.0))

        x_o = max(0, min(int((w_orig - new_w) * pan_x_val), w_orig - new_w))
        y_o = max(0, min(int((h_orig - new_h) * pan_y_val), h_orig - new_h))

        region = pixmap.copy(x_o, y_o, new_w, new_h)
    else:
        region = pixmap

    # Passo 2: Ajusta para o aspect ratio do target usando pan para posicionar
    w_f = region.width()
    h_f = region.height()
    target_ratio = target_w / target_h
    source_ratio = w_f / h_f

    if source_ratio > target_ratio:
        crop_w = max(1, int(h_f * target_ratio))
        max_offset = max(0, w_f - crop_w)
        offset = int(max_offset * max(0.0, min(1.0, pan_x / 100.0)))
        region = region.copy(offset, 0, crop_w, h_f)
    else:
        crop_h = max(1, int(w_f / target_ratio))
        max_offset = max(0, h_f - crop_h)
        offset = int(max_offset * max(0.0, min(1.0, pan_y / 100.0)))
        region = region.copy(0, offset, w_f, crop_h)

    # Passo 3: Redimensiona para o tamanho final e espelha se solicitado
    result = region.scaled(
        target_w,
        target_h,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    if mirror:
        result = result.transformed(
            QTransform().scale(-1, 1),
            Qt.TransformationMode.SmoothTransformation,
        )
    return result.toImage()


def blend_pixmaps(from_pix: QPixmap, to_pix: QPixmap, t: float) -> QPixmap:
    """
    Faz cross-fade suave entre dois QPixmaps de mesma máscara mantendo 100% de
    opacidade sólida em todo o percurso (sem translucidez intermediária).
    """
    t = max(0.0, min(1.0, float(t)))
    if t <= 0.0 or to_pix.isNull():
        return from_pix
    if t >= 1.0 or from_pix.isNull():
        return to_pix

    w, h = to_pix.width(), to_pix.height()
    out = QPixmap(w, h)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setOpacity(1.0)
    if from_pix.width() == w and from_pix.height() == h:
        painter.drawPixmap(0, 0, from_pix)
    else:
        painter.drawPixmap(0, 0, w, h, from_pix)
    painter.setOpacity(t)
    painter.drawPixmap(0, 0, to_pix)
    painter.end()
    return out


class VideoProcessor:
    process_frame = staticmethod(process_frame)
    apply_video_adjustments = staticmethod(apply_video_adjustments)
    process_avatar = staticmethod(process_avatar)
    create_masked_pixmap = staticmethod(create_masked_pixmap)
    compute_dimensions = staticmethod(compute_dimensions)
    min_base_size_for_mode = staticmethod(min_base_size_for_mode)
    compute_preview_dimensions = staticmethod(compute_preview_dimensions)
    blend_pixmaps = staticmethod(blend_pixmaps)
