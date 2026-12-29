import os
import threading

import cv2
import numpy as np

from utils.functions import resource_path
from utils.logger import get_logger

logger = get_logger("background_processor")

VBG_MODE_NONE = "Nenhum"
VBG_MODE_BLUR = "Desfoque (Blur)"
VBG_MODE_SOLID = "Cor Sólida"
VBG_MODE_GRADIENT = "Gradiente"
VBG_MODE_IMAGE = "Imagem"

VIRTUAL_BG_MODES = [
    VBG_MODE_NONE,
    VBG_MODE_BLUR,
    VBG_MODE_SOLID,
    VBG_MODE_GRADIENT,
    VBG_MODE_IMAGE,
]

VBG_ENGINE_AI = "IA (Automático)"
VBG_ENGINE_CHROMA = "Chroma Key"

VIRTUAL_BG_ENGINES = [
    VBG_ENGINE_AI,
    VBG_ENGINE_CHROMA,
]

MODEL_REL_PATH = os.path.join("assets", "models", "selfie_segmentation.onnx")


def _hex_to_bgr(hex_color: str, fallback: tuple[int, int, int] = (22, 26, 36)) -> tuple[int, int, int]:
    """Converte '#RRGGBB' ou '#RGB' para tupla (B, G, R)."""
    s = (hex_color or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return fallback
    try:
        r = int(s[0:2], 16)
        g = int(s[2:4], 16)
        b = int(s[4:6], 16)
        return (b, g, r)
    except ValueError:
        return fallback


def _build_gradient_bgr(
    w: int, h: int, color1: str, color2: str
) -> np.ndarray:
    """Gera imagem BGR (h, w, 3) com gradiente diagonal suave entre color1 e color2."""
    c1 = np.array(_hex_to_bgr(color1, (22, 26, 36)), dtype=np.float32)
    c2 = np.array(_hex_to_bgr(color2, (250, 124, 91)), dtype=np.float32)
    xs = np.linspace(0.0, 0.5, max(1, w), dtype=np.float32)
    ys = np.linspace(0.0, 0.5, max(1, h), dtype=np.float32)
    t = np.clip(ys[:, None] + xs[None, :], 0.0, 1.0)[:, :, None]
    grad = c1 * (1.0 - t) + c2 * t
    return np.clip(grad, 0.0, 255.0).astype(np.uint8)


def _compute_chroma_mask(
    frame_bgr: np.ndarray,
    key_color: str = "#00ff00",
    tolerance: int = 45,
) -> np.ndarray:
    """
    Calcula máscara de primeiro plano (float32 0.0..1.0) usando Chroma Key em HSV.
    Retorna 1.0 para a pessoa/objeto e 0.0 para pixels próximos de `key_color`.
    """
    tol = max(5, min(100, int(tolerance)))
    bgr_sample = np.uint8([[list(_hex_to_bgr(key_color, (0, 255, 0)))]])
    target_hsv = cv2.cvtColor(bgr_sample, cv2.COLOR_BGR2HSV)[0, 0]
    th, ts, tv = int(target_hsv[0]), int(target_hsv[1]), int(target_hsv[2])

    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    h_ch = hsv[:, :, 0].astype(np.int16)
    s_ch = hsv[:, :, 1].astype(np.int16)
    v_ch = hsv[:, :, 2].astype(np.int16)

    # Distância circular de matiz (Hue em OpenCV varia de 0..179)
    dh = np.abs(h_ch - th)
    dh = np.minimum(dh, 180 - dh)

    hue_thresh = max(8, round(tol * 0.48))
    sat_min = max(25, 130 - tol)
    val_min = max(20, 90 - round(tol * 0.6))

    is_bg = (dh <= hue_thresh) & (s_ch >= sat_min) & (v_ch >= val_min)
    # Se a cor alvo for pouco saturada (ex.: branco/cinza), compara também V/S
    if ts < 30:
        is_bg = (np.abs(v_ch - tv) <= tol * 2) & (s_ch <= max(40, tol))

    fg = (~is_bg).astype(np.float32)
    fg = cv2.GaussianBlur(fg, (5, 5), 0)
    return np.clip(fg, 0.0, 1.0)


class _AISegmentationBackend:
    """
    Backend singleton lazy para segmentação de pessoa via ONNX Runtime
    (com fallback automático para cv2.dnn.readNetFromONNX).
    """

    _lock = threading.Lock()
    _session = None
    _backend_type: str = "uninitialized"  # "ort" | "cv2" | "unavailable"
    _input_name: str = ""
    _input_hw: tuple[int, int] = (192, 192)
    _is_nchw: bool = True
    _warned: bool = False

    @classmethod
    def reset(cls):
        """Reseta o backend (útil em testes unitários)."""
        with cls._lock:
            cls._session = None
            cls._backend_type = "uninitialized"
            cls._input_name = ""
            cls._input_hw = (192, 192)
            cls._is_nchw = True
            cls._warned = False

    @classmethod
    def is_available(cls, model_path: str | None = None) -> bool:
        path = model_path or resource_path(MODEL_REL_PATH)
        return os.path.isfile(path)

    @classmethod
    def _ensure_loaded(cls, model_path: str | None = None) -> bool:
        if cls._backend_type in ("ort", "cv2"):
            return True
        if cls._backend_type == "unavailable":
            return False

        with cls._lock:
            if cls._backend_type in ("ort", "cv2"):
                return True
            if cls._backend_type == "unavailable":
                return False

            path = model_path or resource_path(MODEL_REL_PATH)
            if not os.path.isfile(path):
                cls._backend_type = "unavailable"
                if not cls._warned:
                    cls._warned = True
                    logger.warning("Modelo ONNX de segmentação não encontrado: %s", path)
                return False

            # 1. Tenta ONNX Runtime (mais rápido em CPU Windows/macOS/Linux)
            try:
                import onnxruntime as ort

                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 2
                opts.inter_op_num_threads = 1
                opts.graph_optimization_level = (
                    ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                )
                session = ort.InferenceSession(
                    path, sess_options=opts, providers=["CPUExecutionProvider"]
                )
                inp = session.get_inputs()[0]
                cls._input_name = inp.name
                shape = inp.shape
                # Detecta NCHW vs NHWC e dimensões (H, W)
                if len(shape) == 4:
                    if shape[1] == 3:
                        cls._is_nchw = True
                        h = int(shape[2]) if isinstance(shape[2], int) and shape[2] > 0 else 192
                        w = int(shape[3]) if isinstance(shape[3], int) and shape[3] > 0 else 192
                    elif shape[3] == 3:
                        cls._is_nchw = False
                        h = int(shape[1]) if isinstance(shape[1], int) and shape[1] > 0 else 192
                        w = int(shape[2]) if isinstance(shape[2], int) and shape[2] > 0 else 192
                    else:
                        cls._is_nchw = True
                        h, w = 192, 192
                    cls._input_hw = (h, w)
                cls._session = session
                cls._backend_type = "ort"
                logger.info(
                    "Segmentação por IA carregada via ONNX Runtime (%dx%d, NCHW=%s).",
                    cls._input_hw[1],
                    cls._input_hw[0],
                    cls._is_nchw,
                )
                return True
            except Exception as ort_err:  # noqa: BLE001
                logger.debug("ONNX Runtime indisponível (%s), tentando cv2.dnn.", ort_err)

            # 2. Fallback via OpenCV DNN
            try:
                net = cv2.dnn.readNetFromONNX(path)
                cls._session = net
                cls._is_nchw = True
                cls._input_hw = (192, 192)
                cls._backend_type = "cv2"
                logger.info("Segmentação por IA carregada via OpenCV DNN.")
                return True
            except Exception as cv_err:  # noqa: BLE001
                cls._backend_type = "unavailable"
                if not cls._warned:
                    cls._warned = True
                    logger.warning(
                        "Falha ao carregar segmentação por IA: %s", cv_err
                    )
                return False

    @classmethod
    def predict_mask(
        cls, frame_bgr: np.ndarray, model_path: str | None = None
    ) -> np.ndarray | None:
        """Retorna máscara float32 (H_frame, W_frame) em [0.0, 1.0] ou None se indisponível."""
        if not cls._ensure_loaded(model_path):
            return None

        orig_h, orig_w = frame_bgr.shape[:2]
        in_h, in_w = cls._input_hw

        resized = cv2.resize(frame_bgr, (in_w, in_h), interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32)
        # Normalização [-1, 1] (padrão PP-HumanSeg / PaddleSeg)
        norm = (rgb / 127.5) - 1.0

        try:
            if cls._backend_type == "ort":
                if cls._is_nchw:
                    tensor = np.transpose(norm, (2, 0, 1))[np.newaxis, :, :, :]
                else:
                    tensor = norm[np.newaxis, :, :, :]
                raw = cls._session.run(None, {cls._input_name: tensor})[0]
            else:
                tensor = np.transpose(norm, (2, 0, 1))[np.newaxis, :, :, :]
                with cls._lock:
                    cls._session.setInput(tensor)
                    raw = cls._session.forward()
        except Exception as e:  # noqa: BLE001
            logger.debug("Erro na inferência de segmentação: %s", e)
            return None

        mask = cls._extract_foreground_prob(raw)
        if mask is None:
            return None

        if mask.shape[0] != orig_h or mask.shape[1] != orig_w:
            mask = cv2.resize(mask, (orig_w, orig_h), interpolation=cv2.INTER_LINEAR)
        mask = cv2.GaussianBlur(mask, (5, 5), 0)
        return np.clip(mask, 0.0, 1.0)

    @staticmethod
    def _extract_foreground_prob(raw: np.ndarray) -> np.ndarray | None:
        arr = np.asarray(raw, dtype=np.float32)
        if arr.ndim == 4:
            # (1, 2, H, W) -> softmax sobre eixo 1, pega canal 1 (pessoa)
            if arr.shape[1] == 2:
                logits = arr[0]
                shifted = logits - np.max(logits, axis=0, keepdims=True)
                exp = np.exp(shifted)
                probs = exp / np.sum(exp, axis=0, keepdims=True)
                return probs[1]
            # (1, H, W, 2) -> softmax sobre eixo 3
            if arr.shape[3] == 2:
                logits = arr[0]
                shifted = logits - np.max(logits, axis=-1, keepdims=True)
                exp = np.exp(shifted)
                probs = exp / np.sum(exp, axis=-1, keepdims=True)
                return probs[:, :, 1]
            # (1, 1, H, W) ou (1, H, W, 1)
            squeezed = np.squeeze(arr)
            if squeezed.ndim == 2:
                if squeezed.min() < 0.0 or squeezed.max() > 1.0:
                    return 1.0 / (1.0 + np.exp(-np.clip(squeezed, -20.0, 20.0)))
                return squeezed
        elif arr.ndim == 3:
            squeezed = arr[0]
            if squeezed.min() < 0.0 or squeezed.max() > 1.0:
                return 1.0 / (1.0 + np.exp(-np.clip(squeezed, -20.0, 20.0)))
            return squeezed
        return None


class VirtualBackgroundProcessor:
    """
    Processador stateful por worker para substituição/desfoque de fundo da webcam:
    - Suporta IA offline (ONNX Runtime + PP-HumanSeg/SelfieSeg) e Chroma Key (HSV)
    - Faz suavização temporal da máscara (reduz tremulação)
    - Cacheia imagem/gradiente de fundo já redimensionado para o tamanho do PiP
    """

    def __init__(self):
        self._prev_mask: np.ndarray | None = None
        self._bg_cache_key: tuple | None = None
        self._bg_cache_img: np.ndarray | None = None
        self._loaded_img_path: str = ""
        self._loaded_img_bgr: np.ndarray | None = None

    def reset_temporal(self):
        self._prev_mask = None

    def _get_background_frame(
        self,
        frame_bgr: np.ndarray,
        mode: str,
        blur_strength: int,
        color1: str,
        color2: str,
        image_path: str,
    ) -> np.ndarray:
        h, w = frame_bgr.shape[:2]

        if mode == VBG_MODE_BLUR:
            k = max(5, min(55, int(blur_strength)))
            if k % 2 == 0:
                k += 1
            return cv2.GaussianBlur(frame_bgr, (k, k), 0)

        if mode == VBG_MODE_SOLID:
            key = (mode, w, h, color1)
            if key != self._bg_cache_key or self._bg_cache_img is None:
                bgr = _hex_to_bgr(color1, (22, 26, 36))
                self._bg_cache_img = np.full((h, w, 3), bgr, dtype=np.uint8)
                self._bg_cache_key = key
            return self._bg_cache_img

        if mode == VBG_MODE_GRADIENT:
            key = (mode, w, h, color1, color2)
            if key != self._bg_cache_key or self._bg_cache_img is None:
                self._bg_cache_img = _build_gradient_bgr(w, h, color1, color2)
                self._bg_cache_key = key
            return self._bg_cache_img

        if mode == VBG_MODE_IMAGE and image_path:
            if image_path != self._loaded_img_path:
                self._loaded_img_path = image_path
                self._loaded_img_bgr = (
                    cv2.imread(image_path, cv2.IMREAD_COLOR)
                    if os.path.isfile(image_path)
                    else None
                )
            if self._loaded_img_bgr is not None:
                key = (mode, w, h, image_path)
                if key != self._bg_cache_key or self._bg_cache_img is None:
                    ih, iw = self._loaded_img_bgr.shape[:2]
                    target_ratio = w / max(1, h)
                    src_ratio = iw / max(1, ih)
                    if src_ratio > target_ratio:
                        crop_w = max(1, round(ih * target_ratio))
                        off = max(0, (iw - crop_w) // 2)
                        cropped = self._loaded_img_bgr[:, off : off + crop_w]
                    else:
                        crop_h = max(1, round(iw / target_ratio))
                        off = max(0, (ih - crop_h) // 2)
                        cropped = self._loaded_img_bgr[off : off + crop_h, :]
                    self._bg_cache_img = cv2.resize(
                        cropped, (w, h), interpolation=cv2.INTER_AREA
                    )
                    self._bg_cache_key = key
                return self._bg_cache_img

        # Fallback: desfoque suave se imagem não estiver definida
        return cv2.GaussianBlur(frame_bgr, (21, 21), 0)

    def apply(
        self,
        frame_bgr: np.ndarray,
        *,
        mode: str = VBG_MODE_NONE,
        engine: str = VBG_ENGINE_AI,
        blur_strength: int = 21,
        color1: str = "#161A24",
        color2: str = "#5B7CFA",
        image_path: str = "",
        chroma_color: str = "#00ff00",
        chroma_tolerance: int = 45,
    ) -> np.ndarray:
        """Aplica substituição/desfoque de fundo sobre um frame BGR já redimensionado."""
        if mode == VBG_MODE_NONE or mode not in VIRTUAL_BG_MODES:
            self._prev_mask = None
            return frame_bgr

        if engine == VBG_ENGINE_CHROMA:
            mask = _compute_chroma_mask(
                frame_bgr, key_color=chroma_color, tolerance=chroma_tolerance
            )
        else:
            mask = _AISegmentationBackend.predict_mask(frame_bgr)
            if mask is None:
                return frame_bgr

        # Suavização temporal para evitar cintilação nas bordas
        if self._prev_mask is not None and self._prev_mask.shape == mask.shape:
            mask = 0.72 * mask + 0.28 * self._prev_mask
        self._prev_mask = mask

        bg = self._get_background_frame(
            frame_bgr, mode, blur_strength, color1, color2, image_path
        )
        alpha = mask[:, :, np.newaxis]
        blended = frame_bgr.astype(np.float32) * alpha + bg.astype(np.float32) * (
            1.0 - alpha
        )
        return np.clip(blended, 0.0, 255.0).astype(np.uint8)
