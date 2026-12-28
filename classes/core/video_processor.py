import math
from functools import lru_cache

import cv2
import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import (
    QColor,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)

SUPPORTED_MODES = [
    "Círculo",
    "1:1 (Quadrado)",
    "4:3 (Retângulo)",
    "16:9 (Widescreen)",
    "9:16 (Vertical)",
]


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


@lru_cache(maxsize=64)
def _get_mask_path(
    target_w: int, target_h: int, mode: str, clip_margin: float
) -> QPainterPath:
    """
    Retorna um QPainterPath cacheado para a máscara geométrica,
    evitando reconstrução a cada frame.
    """
    path = QPainterPath()
    draw_w = max(1.0, target_w - 2 * clip_margin)
    draw_h = max(1.0, target_h - 2 * clip_margin)

    if mode == "Círculo":
        path.addEllipse(clip_margin, clip_margin, draw_w, draw_h)
    else:
        radius = min(25.0, min(draw_w, draw_h) / 6.0)
        path.addRoundedRect(clip_margin, clip_margin, draw_w, draw_h, radius, radius)
    return path


def process_frame(frame, zoom, pan_x, pan_y, target_w, target_h, mirror=True):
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

    # Passo 4: Espelhamento opcional e conversão de espaço de cor
    if mirror:
        frame = cv2.flip(frame, 1)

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
):
    """
    Gera um QPixmap final com o formato especificado (Círculo ou Retângulo Arredondado)
    e aplica a borda colorida sobre a imagem. Pinta QImage diretamente sem conversões
    ou redimensionamentos duplicados quando já está no tamanho alvo.
    """
    if target_w <= 0 or target_h <= 0:
        return QPixmap()

    out_pixmap = QPixmap(target_w, target_h)
    out_pixmap.fill(Qt.GlobalColor.transparent)
    if image_or_pixmap is None:
        return out_pixmap

    painter = QPainter(out_pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    clip_margin = max(3.0, border_width / 2.0) if show_border else 1.0
    path = _get_mask_path(target_w, target_h, mode, clip_margin)
    painter.setClipPath(path)

    if isinstance(image_or_pixmap, QImage):
        if image_or_pixmap.width() == target_w and image_or_pixmap.height() == target_h:
            painter.drawImage(0, 0, image_or_pixmap)
        else:
            scaled = image_or_pixmap.scaled(
                target_w,
                target_h,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawImage(0, 0, scaled)
    else:
        if image_or_pixmap.width() == target_w and image_or_pixmap.height() == target_h:
            painter.drawPixmap(0, 0, image_or_pixmap)
        else:
            pixmap = image_or_pixmap.scaled(
                target_w,
                target_h,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            crop_x = (pixmap.width() - target_w) // 2
            crop_y = (pixmap.height() - target_h) // 2
            painter.drawPixmap(0, 0, pixmap, crop_x, crop_y, target_w, target_h)

    painter.setClipping(False)

    if show_border and border_width > 0:
        color = QColor(border_color)
        if not color.isValid():
            color = QColor("#4d6fc4")
        pen = QPen(color)
        pen.setWidthF(float(border_width))
        painter.setPen(pen)
        painter.drawPath(path)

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
    process_avatar = staticmethod(process_avatar)
    create_masked_pixmap = staticmethod(create_masked_pixmap)
    compute_dimensions = staticmethod(compute_dimensions)
    min_base_size_for_mode = staticmethod(min_base_size_for_mode)
    compute_preview_dimensions = staticmethod(compute_preview_dimensions)
    blend_pixmaps = staticmethod(blend_pixmaps)
