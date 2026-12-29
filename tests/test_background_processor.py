from unittest.mock import patch

import cv2
import numpy as np

from classes.core.background_processor import (
    VBG_ENGINE_AI,
    VBG_ENGINE_CHROMA,
    VBG_MODE_BLUR,
    VBG_MODE_GRADIENT,
    VBG_MODE_IMAGE,
    VBG_MODE_NONE,
    VBG_MODE_SOLID,
    VirtualBackgroundProcessor,
    _AISegmentationBackend,
    _compute_chroma_mask,
    _hex_to_bgr,
)
from classes.core.video_processor import VideoProcessor


class TestVirtualBackgroundHelpers:
    def test_hex_to_bgr_parsing(self):
        assert _hex_to_bgr("#ff0000") == (0, 0, 255)
        assert _hex_to_bgr("#0f0") == (0, 255, 0)
        assert _hex_to_bgr("invalido", (1, 2, 3)) == (1, 2, 3)

    def test_chroma_key_separates_green_background_from_subject(self):
        # Fundo verde puro com quadrado vermelho (pessoa) no centro
        frame = np.full((100, 100, 3), (0, 255, 0), dtype=np.uint8)
        frame[30:70, 30:70] = (40, 40, 220)  # BGR vermelho

        mask = _compute_chroma_mask(frame, key_color="#00ff00", tolerance=45)
        assert mask.shape == (100, 100)
        assert mask[50, 50] > 0.9  # centro é primeiro plano
        assert mask[5, 5] < 0.1  # canto verde é fundo


class TestVirtualBackgroundProcessor:
    def test_none_mode_is_noop(self):
        proc = VirtualBackgroundProcessor()
        frame = np.full((80, 80, 3), 120, dtype=np.uint8)
        out = proc.apply(frame, mode=VBG_MODE_NONE)
        assert out is frame

    def test_chroma_modes_solid_gradient_blur_and_image(self, tmp_path):
        proc = VirtualBackgroundProcessor()
        frame = np.full((100, 100, 3), (0, 255, 0), dtype=np.uint8)
        frame[30:70, 30:70] = (40, 40, 220)

        # Cor Sólida: canto verde vira azul (#0000ff -> BGR 255, 0, 0)
        solid = proc.apply(
            frame,
            mode=VBG_MODE_SOLID,
            engine=VBG_ENGINE_CHROMA,
            color1="#0000ff",
            chroma_color="#00ff00",
            chroma_tolerance=45,
        )
        assert solid[5, 5, 0] > 220  # azul
        assert solid[50, 50, 2] > 180  # centro preservado

        # Gradiente
        proc.reset_temporal()
        grad = proc.apply(
            frame,
            mode=VBG_MODE_GRADIENT,
            engine=VBG_ENGINE_CHROMA,
            color1="#ff0000",
            color2="#0000ff",
        )
        assert grad.shape == frame.shape
        assert grad[5, 5, 2] > 150

        # Desfoque
        proc.reset_temporal()
        blurred = proc.apply(
            frame,
            mode=VBG_MODE_BLUR,
            engine=VBG_ENGINE_CHROMA,
            blur_strength=15,
        )
        assert blurred.shape == frame.shape

        # Imagem personalizada
        bg_path = tmp_path / "bg.png"
        bg_img = np.full((120, 200, 3), (200, 100, 50), dtype=np.uint8)
        cv2.imwrite(str(bg_path), bg_img)

        proc.reset_temporal()
        with_img = proc.apply(
            frame,
            mode=VBG_MODE_IMAGE,
            engine=VBG_ENGINE_CHROMA,
            image_path=str(bg_path),
        )
        assert with_img[5, 5, 0] > 170 and with_img[50, 50, 2] > 180

    def test_ai_backend_runs_real_onnx_model(self):
        """Valida inferência real no modelo embarcado assets/models/selfie_segmentation.onnx."""
        _AISegmentationBackend.reset()
        assert _AISegmentationBackend.is_available() is True

        frame = np.full((160, 160, 3), (180, 180, 180), dtype=np.uint8)
        mask = _AISegmentationBackend.predict_mask(frame)
        assert mask is not None
        assert mask.shape == (160, 160)
        assert 0.0 <= float(mask.min()) <= float(mask.max()) <= 1.0

        proc = VirtualBackgroundProcessor()
        out = proc.apply(frame, mode=VBG_MODE_BLUR, engine=VBG_ENGINE_AI, blur_strength=15)
        assert out.shape == frame.shape

        # Integrado no process_frame
        qimg = VideoProcessor.process_frame(
            frame,
            100,
            50,
            50,
            120,
            120,
            bg_processor=proc,
            vbg_mode=VBG_MODE_SOLID,
            vbg_engine=VBG_ENGINE_AI,
            vbg_color="#161A24",
        )
        assert qimg is not None
        assert qimg.width() == 120 and qimg.height() == 120

    def test_ai_backend_graceful_when_model_missing(self, tmp_path):
        _AISegmentationBackend.reset()
        frame = np.full((80, 80, 3), 100, dtype=np.uint8)
        with patch(
            "classes.core.background_processor.resource_path",
            return_value=str(tmp_path / "missing.onnx"),
        ):
            assert _AISegmentationBackend.predict_mask(frame) is None
        _AISegmentationBackend.reset()
