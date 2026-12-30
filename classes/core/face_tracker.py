import os

import cv2

from utils.logger import get_logger

logger = get_logger("face_tracker")


class FaceTracker:
    """
    Detector leve de rosto (Haar Cascade embarcado no OpenCV) com suavização
    temporal (EMA) e zona morta para auto-enquadramento (Auto-Framing) fluido.
    Executa detecção a cada `detect_every` frames em resolução reduzida (~240px)
    para manter baixo uso de CPU na thread do CameraWorker.
    """

    def __init__(
        self,
        *,
        detect_every: int = 4,
        smoothing: float = 0.18,
        deadzone: float = 1.5,
    ):
        self._detect_every = max(1, int(detect_every))
        self._smoothing = max(0.02, min(1.0, float(smoothing)))
        self._deadzone = max(0.0, float(deadzone))
        self._frame_counter = 0
        self._target_x: float = 50.0
        self._target_y: float = 50.0
        self._smooth_x: float = 50.0
        self._smooth_y: float = 50.0
        self._has_fix: bool = False
        self._cascade = None
        self._cascade_loaded = False

    def _ensure_cascade(self):
        if self._cascade_loaded:
            return self._cascade
        self._cascade_loaded = True
        try:
            haar_dir = getattr(cv2.data, "haarcascades", "")
            xml_path = os.path.join(haar_dir, "haarcascade_frontalface_default.xml")
            if xml_path and os.path.isfile(xml_path):
                clf = cv2.CascadeClassifier(xml_path)
                if not clf.empty():
                    self._cascade = clf
        except Exception as e:  # noqa: BLE001
            logger.debug("Haar cascade indisponível para Auto-Framing: %s", e)
            self._cascade = None
        return self._cascade

    def reset(self, pan_x: float = 50.0, pan_y: float = 50.0):
        """Reinicia o estado suavizado do rastreador."""
        self._frame_counter = 0
        self._target_x = float(pan_x)
        self._target_y = float(pan_y)
        self._smooth_x = float(pan_x)
        self._smooth_y = float(pan_y)
        self._has_fix = False

    def update(
        self,
        frame_bgr,
        fallback_pan_x: int = 50,
        fallback_pan_y: int = 50,
        *,
        zoom: int = 130,
    ) -> tuple[int, int]:
        """
        Atualiza o rastreamento com o frame atual em BGR e retorna (pan_x, pan_y)
        normalizados no intervalo [0, 100], compensando o fator de `zoom` para
        centralizar o rosto na janela recortada.
        """
        if frame_bgr is None or getattr(frame_bgr, "size", 0) == 0:
            return int(fallback_pan_x), int(fallback_pan_y)

        cascade = self._ensure_cascade()
        if cascade is None:
            return int(fallback_pan_x), int(fallback_pan_y)

        h, w = frame_bgr.shape[:2]
        if h <= 0 or w <= 0:
            return int(fallback_pan_x), int(fallback_pan_y)

        if self._frame_counter % self._detect_every == 0:
            scale = min(1.0, 240.0 / float(max(w, h)))
            small_w = max(32, int(w * scale))
            small_h = max(32, int(h * scale))
            small = (
                cv2.resize(frame_bgr, (small_w, small_h), interpolation=cv2.INTER_AREA)
                if scale < 1.0
                else frame_bgr
            )
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(
                gray,
                scaleFactor=1.15,
                minNeighbors=4,
                minSize=(28, 28),
            )
            if len(faces) > 0:
                fx, fy, fw, fh = max(faces, key=lambda r: int(r[2]) * int(r[3]))
                cx_norm = (fx + fw * 0.5) / float(small_w)
                # Leve viés superior para manter olhos no terço superior do enquadramento
                cy_norm = (fy + fh * 0.45) / float(small_h)

                zoom_f = max(1.05, float(zoom) / 100.0)
                win_frac = 1.0 / zoom_f
                half_win = win_frac * 0.5
                span = max(1e-6, 1.0 - win_frac)

                new_tx = max(0.0, min(100.0, ((cx_norm - half_win) / span) * 100.0))
                new_ty = max(0.0, min(100.0, ((cy_norm - half_win) / span) * 100.0))
                if not self._has_fix:
                    self._target_x = new_tx
                    self._target_y = new_ty
                    self._smooth_x = new_tx
                    self._smooth_y = new_ty
                    self._has_fix = True
                else:
                    if abs(new_tx - self._target_x) >= self._deadzone:
                        self._target_x = new_tx
                    if abs(new_ty - self._target_y) >= self._deadzone:
                        self._target_y = new_ty

        self._frame_counter += 1

        if not self._has_fix:
            return int(fallback_pan_x), int(fallback_pan_y)

        a = self._smoothing
        self._smooth_x += (self._target_x - self._smooth_x) * a
        self._smooth_y += (self._target_y - self._smooth_y) * a
        return (
            max(0, min(100, round(self._smooth_x))),
            max(0, min(100, round(self._smooth_y))),
        )
