import threading
import time

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QImage

from classes.core.background_processor import (
    VBG_ENGINE_AI,
    VBG_MODE_NONE,
    VirtualBackgroundProcessor,
)
from classes.core.device_manager import DeviceManager
from classes.core.face_tracker import FaceTracker
from classes.core.video_processor import (
    VIDEO_FILTER_NATURAL,
    process_frame,
    rotate_frame,
)
from utils.logger import get_logger

logger = get_logger("camera_worker")


class CameraWorker(QThread):
    """
    Thread dedicada de captura e pré-processamento de vídeo por câmera.
    Evita bloquear a thread principal do Qt com cv2.VideoCapture.read(),
    faz descarte de frames quando a UI está ocupada e reconecta automaticamente
    com backoff exponencial em caso de perda de sinal.
    """

    frame_ready = pyqtSignal(QImage)
    status_changed = pyqtSignal(bool, str)

    def __init__(
        self,
        cam_index: int,
        zoom: int = 100,
        pan_x: int = 50,
        pan_y: int = 50,
        target_w: int = 300,
        target_h: int = 300,
        mirror: bool = True,
        fps: int = 30,
        brightness: int = 0,
        contrast: int = 100,
        saturation: int = 100,
        video_filter: str = VIDEO_FILTER_NATURAL,
        vbg_mode: str = VBG_MODE_NONE,
        vbg_engine: str = VBG_ENGINE_AI,
        vbg_blur: int = 21,
        vbg_color: str = "#161A24",
        vbg_color_2: str = "#5B7CFA",
        vbg_image: str = "",
        vbg_chroma_color: str = "#00ff00",
        vbg_chroma_tolerance: int = 45,
        rotation: int = 0,
        auto_framing: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._cam_index = cam_index
        self._pending_cam_index: int | None = None
        self._zoom = zoom
        self._pan_x = pan_x
        self._pan_y = pan_y
        self._target_w = target_w
        self._target_h = target_h
        self._mirror = mirror
        self._brightness = int(brightness)
        self._contrast = int(contrast)
        self._saturation = int(saturation)
        self._video_filter = str(video_filter or VIDEO_FILTER_NATURAL)
        self._vbg_mode = str(vbg_mode or VBG_MODE_NONE)
        self._vbg_engine = str(vbg_engine or VBG_ENGINE_AI)
        self._vbg_blur = int(vbg_blur)
        self._vbg_color = str(vbg_color or "#161A24")
        self._vbg_color_2 = str(vbg_color_2 or "#5B7CFA")
        self._vbg_image = str(vbg_image or "")
        self._vbg_chroma_color = str(vbg_chroma_color or "#00ff00")
        self._vbg_chroma_tolerance = int(vbg_chroma_tolerance)
        self._rotation = int(rotation) if int(rotation) in (0, 90, 180, 270) else 0
        self._auto_framing = bool(auto_framing)
        self._bg_processor = VirtualBackgroundProcessor()
        self._face_tracker = FaceTracker()
        self._fps = max(5, min(60, int(fps)))
        self._paused = False
        self._release_on_pause = False
        self._release_deadline: float | None = None
        self._capture_open = False

        # Controle simples de backpressure para não enfileirar frames atrasados na UI
        self._ui_pending = False
        self._dropped_frames = 0

    def update_params(
        self,
        zoom: int | None = None,
        pan_x: int | None = None,
        pan_y: int | None = None,
        target_w: int | None = None,
        target_h: int | None = None,
        mirror: bool | None = None,
        brightness: int | None = None,
        contrast: int | None = None,
        saturation: int | None = None,
        video_filter: str | None = None,
        vbg_mode: str | None = None,
        vbg_engine: str | None = None,
        vbg_blur: int | None = None,
        vbg_color: str | None = None,
        vbg_color_2: str | None = None,
        vbg_image: str | None = None,
        vbg_chroma_color: str | None = None,
        vbg_chroma_tolerance: int | None = None,
        rotation: int | None = None,
        auto_framing: bool | None = None,
    ):
        """Atualiza parâmetros de recorte/renderização de forma thread-safe."""
        with self._lock:
            if zoom is not None:
                self._zoom = int(zoom)
            if pan_x is not None:
                self._pan_x = int(pan_x)
            if pan_y is not None:
                self._pan_y = int(pan_y)
            if target_w is not None:
                self._target_w = max(1, int(target_w))
            if target_h is not None:
                self._target_h = max(1, int(target_h))
            if mirror is not None:
                self._mirror = bool(mirror)
            if brightness is not None:
                self._brightness = int(brightness)
            if contrast is not None:
                self._contrast = int(contrast)
            if saturation is not None:
                self._saturation = int(saturation)
            if video_filter is not None:
                self._video_filter = str(video_filter)
            if vbg_mode is not None:
                self._vbg_mode = str(vbg_mode)
            if vbg_engine is not None:
                self._vbg_engine = str(vbg_engine)
            if vbg_blur is not None:
                self._vbg_blur = int(vbg_blur)
            if vbg_color is not None:
                self._vbg_color = str(vbg_color)
            if vbg_color_2 is not None:
                self._vbg_color_2 = str(vbg_color_2)
            if vbg_image is not None:
                self._vbg_image = str(vbg_image)
            if vbg_chroma_color is not None:
                self._vbg_chroma_color = str(vbg_chroma_color)
            if vbg_chroma_tolerance is not None:
                self._vbg_chroma_tolerance = int(vbg_chroma_tolerance)
            if rotation is not None:
                rot_int = int(rotation)
                self._rotation = rot_int if rot_int in (0, 90, 180, 270) else 0
            if auto_framing is not None:
                new_af = bool(auto_framing)
                if new_af != self._auto_framing:
                    self._auto_framing = new_af
                    self._face_tracker.reset(self._pan_x, self._pan_y)

    def switch_camera(self, new_cam_index: int):
        """Solicita troca segura de câmera dentro da thread do worker."""
        with self._lock:
            self._pending_cam_index = new_cam_index
            self._paused = False
            self._release_deadline = None
        self._wake_event.set()

    def set_paused(
        self,
        paused: bool,
        release_device: bool = False,
        release_delay_s: float = 0.0,
    ):
        """
        Pausa/retoma a captura (opcionalmente liberando o hardware no modo Avatar).
        Quando `release_delay_s > 0`, mantém o dispositivo aquecido durante esse
        intervalo para retorno instantâneo Avatar -> Câmera antes de liberar.
        """
        with self._lock:
            self._paused = paused
            self._release_on_pause = release_device
            if paused and release_device:
                self._release_deadline = (
                    time.monotonic() + max(0.0, float(release_delay_s))
                    if release_delay_s > 0
                    else 0.0
                )
            else:
                self._release_deadline = None
        self._wake_event.set()

    def is_capture_open(self) -> bool:
        """Indica se o dispositivo de captura está aberto/aquecido no momento."""
        return self._capture_open

    def mark_frame_consumed(self):
        """Chamado pela UI após pintar o frame, liberando o próximo envio."""
        self._ui_pending = False

    def request_stop(self):
        """Sinaliza encerramento imediato da thread sem bloquear a UI (para rodar em paralelo ao fade-out)."""
        self._stop_event.set()
        self._wake_event.set()

    def stop(self, timeout_ms: int = 2000):
        """Sinaliza o encerramento da thread e aguarda a liberação da câmera."""
        self.request_stop()
        if self.isRunning():
            self.wait(timeout_ms)

    def _open_capture(self, index: int):
        if index is None or index < 0:
            return None
        cap = DeviceManager.open_camera(index)
        if cap is not None and cap.isOpened():
            # Descarta 1 frame inicial stale do buffer do driver (rápido na reabertura)
            if not self._stop_event.is_set():
                cap.grab()
            self._capture_open = True
            return cap
        if cap is not None:
            try:
                cap.release()
            except Exception as e:  # noqa: BLE001
                logger.debug("Erro ao liberar câmera: %s", e)
        self._capture_open = False
        return None

    def run(self):
        """Loop principal de captura, reconexão e emissão de frames."""
        cap = None
        backoff = 0.5
        consecutive_failures = 0
        connected_state: bool | None = None
        frame_interval = 1.0 / self._fps

        try:
            was_paused = False
            while not self._stop_event.is_set():
                loop_start = time.monotonic()

                with self._lock:
                    pending_idx = self._pending_cam_index
                    self._pending_cam_index = None
                    paused = self._paused
                    release_on_pause = self._release_on_pause
                    release_deadline = self._release_deadline
                    zoom = self._zoom
                    pan_x = self._pan_x
                    pan_y = self._pan_y
                    target_w = self._target_w
                    target_h = self._target_h
                    mirror = self._mirror
                    brightness = self._brightness
                    contrast = self._contrast
                    saturation = self._saturation
                    video_filter = self._video_filter
                    vbg_mode = self._vbg_mode
                    vbg_engine = self._vbg_engine
                    vbg_blur = self._vbg_blur
                    vbg_color = self._vbg_color
                    vbg_color_2 = self._vbg_color_2
                    vbg_image = self._vbg_image
                    vbg_chroma_color = self._vbg_chroma_color
                    vbg_chroma_tolerance = self._vbg_chroma_tolerance
                    rotation = self._rotation
                    auto_framing = self._auto_framing

                # Troca de câmera solicitada
                if pending_idx is not None:
                    if cap is not None:
                        try:
                            cap.release()
                        except Exception as e:  # noqa: BLE001
                            logger.debug("Erro ao liberar câmera: %s", e)
                        cap = None
                        self._capture_open = False
                    self._cam_index = pending_idx
                    consecutive_failures = 0
                    backoff = 0.5
                    connected_state = None
                    if self._stop_event.wait(0.08):
                        break

                # Modo pausado (ex.: Avatar ativo)
                if paused:
                    was_paused = True
                    if (
                        release_on_pause
                        and cap is not None
                        and (
                            release_deadline is None
                            or release_deadline <= 0.0
                            or time.monotonic() >= release_deadline
                        )
                    ):
                        try:
                            cap.release()
                        except Exception as e:  # noqa: BLE001
                            logger.debug("Erro ao liberar câmera: %s", e)
                        cap = None
                        self._capture_open = False
                    self._wake_event.clear()
                    # Re-verifica antes de dormir para nunca perder um wake-up concorrente
                    with self._lock:
                        still_paused = self._paused and self._pending_cam_index is None
                    if still_paused and not self._stop_event.is_set():
                        self._wake_event.wait(0.1)
                    continue

                if was_paused:
                    was_paused = False
                    # Limpa frame antigo do buffer ao retomar captura aquecida
                    if cap is not None and cap.isOpened():
                        cap.grab()

                # Sem câmera válida
                if self._cam_index is None or self._cam_index < 0:
                    if connected_state is not False:
                        connected_state = False
                        self.status_changed.emit(False, "Nenhuma câmera\nselecionada")
                    self._stop_event.wait(0.25)
                    continue

                # Abre ou reconecta câmera com backoff exponencial
                if cap is None or not cap.isOpened():
                    cap = self._open_capture(self._cam_index)
                    if cap is None:
                        if connected_state is not False:
                            connected_state = False
                            self.status_changed.emit(
                                False, "Câmera sem sinal.\nReconectando..."
                            )
                        logger.debug(
                            "Falha ao abrir câmera %s. Tentando em %.1fs",
                            self._cam_index,
                            backoff,
                        )
                        if self._stop_event.wait(backoff):
                            break
                        backoff = min(4.0, backoff * 2.0)
                        continue
                    backoff = 0.5
                    consecutive_failures = 0

                ret, frame = cap.read()
                if not ret or frame is None:
                    consecutive_failures += 1
                    if consecutive_failures >= 10:
                        logger.warning(
                            "Perda de sinal na câmera %s. Reiniciando captura.",
                            self._cam_index,
                        )
                        try:
                            cap.release()
                        except Exception as e:  # noqa: BLE001
                            logger.debug("Erro ao liberar câmera: %s", e)
                        cap = None
                        self._capture_open = False
                        if connected_state is not False:
                            connected_state = False
                            self.status_changed.emit(
                                False, "Câmera desconectada.\nReconectando..."
                            )
                    else:
                        self._stop_event.wait(0.03)
                    continue

                consecutive_failures = 0
                if connected_state is not True:
                    connected_state = True
                    self.status_changed.emit(True, "")

                # Backpressure: pula processamento se UI ainda está ocupada com o frame anterior
                if self._ui_pending and self._dropped_frames < 3:
                    self._dropped_frames += 1
                else:
                    self._dropped_frames = 0
                    work_frame = (
                        rotate_frame(frame, rotation) if rotation else frame
                    )
                    eff_zoom = zoom
                    eff_pan_x = pan_x
                    eff_pan_y = pan_y
                    if auto_framing:
                        eff_zoom = max(zoom, 130)
                        eff_pan_x, eff_pan_y = self._face_tracker.update(
                            work_frame, pan_x, pan_y, zoom=eff_zoom
                        )
                    qimage = process_frame(
                        work_frame,
                        eff_zoom,
                        eff_pan_x,
                        eff_pan_y,
                        target_w,
                        target_h,
                        mirror=mirror,
                        brightness=brightness,
                        contrast=contrast,
                        saturation=saturation,
                        video_filter=video_filter,
                        bg_processor=self._bg_processor,
                        vbg_mode=vbg_mode,
                        vbg_engine=vbg_engine,
                        vbg_blur=vbg_blur,
                        vbg_color=vbg_color,
                        vbg_color_2=vbg_color_2,
                        vbg_image=vbg_image,
                        vbg_chroma_color=vbg_chroma_color,
                        vbg_chroma_tolerance=vbg_chroma_tolerance,
                    )
                    if qimage is not None and not self._stop_event.is_set():
                        self._ui_pending = True
                        self.frame_ready.emit(qimage)

                elapsed = time.monotonic() - loop_start
                remaining = frame_interval - elapsed
                if remaining > 0:
                    self._stop_event.wait(remaining)
        finally:
            self._capture_open = False
            if cap is not None:
                try:
                    cap.release()
                except Exception as e:  # noqa: BLE001
                    logger.debug("Erro ao liberar câmera no finally: %s", e)
