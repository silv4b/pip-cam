import threading
from collections import deque
from typing import ClassVar

import numpy as np
import sounddevice as sd
from PyQt6.QtCore import QObject, pyqtSignal

from utils.logger import get_logger

logger = get_logger("audio_analyzer")


class AudioAnalyzer(QObject):
    """
    Classe responsável por capturar o áudio do microfone e calcular os níveis de volume (RMS)
    para o modo "Sinalizador de Áudio" (Discord Mode).
    """

    level_changed = pyqtSignal(float)

    def __init__(self, device_index, blocksize=2048):
        """
        Inicializa o analisador de áudio.

        Args:
            device_index (int): Índice do dispositivo de gravação (microfone).
            blocksize (int): Tamanho do bloco em frames para reduzir frequência de callbacks.
        """
        super().__init__()
        self.device_index = device_index
        self.blocksize = blocksize
        self.stream = None
        self.current_level = 0.0
        self._last_emitted_level = -1.0
        self.sensitivity = 1.0

        # Buffer circular O(1) para suavizar a leitura de áudio
        self.history_size = 5
        self.rms_history: deque[float] = deque(maxlen=self.history_size)

    # ==========================================
    # Sessão de Configuração
    # ==========================================

    def set_sensitivity(self, value):
        """
        Ajusta o multiplicador de ganho do áudio.

        Args:
            value (float): Valor da sensibilidade (ex: 2.0 para amplificar em 2x).
        """
        self.sensitivity = float(value)

    # ==========================================
    # Sessão de Controle de Fluxo (Stream)
    # ==========================================

    def start(self):
        """
        Inicia a captura de áudio não-bloqueante via sounddevice.
        A cada leitura (callback), calcula o RMS de forma eficiente e emite sinal
        apenas quando houver mudança relevante no nível.
        """
        if self.device_index is None or self.device_index == -1:
            return
        if self.stream is not None:
            return

        def audio_callback(indata, frames, time_info, status):
            if status:
                logger.debug("Status do stream de áudio: %s", status)

            if indata.size == 0:
                return

            # Cálculo rápido do RMS sem alocar array temporário (indata**2)
            rms = float(np.linalg.norm(indata) / np.sqrt(indata.size))

            self.rms_history.append(rms)
            smoothed_rms = sum(self.rms_history) / len(self.rms_history)

            amplified = smoothed_rms * self.sensitivity
            new_level = min(amplified, 1.0)
            self.current_level = new_level

            # Evita encher a fila de eventos do Qt com emissões repetidas idênticas
            if abs(new_level - self._last_emitted_level) >= 0.002 or (
                new_level == 0.0 and self._last_emitted_level != 0.0
            ):
                self._last_emitted_level = new_level
                self.level_changed.emit(new_level)

        try:
            self.stream = sd.InputStream(
                device=self.device_index,
                channels=1,
                dtype="float32",
                blocksize=self.blocksize,
                callback=audio_callback,
            )
            self.stream.start()
        except Exception as first_err:  # noqa: BLE001
            # Fallback para drivers que não aceitam channels=1 ou blocksize customizado
            try:
                self.stream = sd.InputStream(
                    device=self.device_index,
                    dtype="float32",
                    callback=audio_callback,
                )
                self.stream.start()
            except Exception as e:  # noqa: BLE001
                logger.warning(
                    "Erro ao iniciar AudioAnalyzer (device=%s): %s / %s",
                    self.device_index,
                    first_err,
                    e,
                )
                self.stream = None

    def stop(self):
        """
        Interrompe a escuta do microfone e libera os recursos do dispositivo.
        """
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:  # noqa: BLE001, S110
                pass
            self.stream = None
        self.rms_history.clear()
        self.current_level = 0.0
        self._last_emitted_level = -1.0


class SharedAudioManager:
    """
    Gerencia instâncias compartilhadas de AudioAnalyzer por device_index
    com contagem de referências, evitando múltiplos streams simultâneos
    do mesmo microfone no modo Multi-Câmera.
    """

    _lock: ClassVar[threading.Lock] = threading.Lock()
    _analyzers: ClassVar[dict[int, AudioAnalyzer]] = {}
    _refcounts: ClassVar[dict[int, int]] = {}

    @classmethod
    def acquire(
        cls, device_index: int, sensitivity: float = 2.0
    ) -> AudioAnalyzer | None:
        """Obtém ou cria um AudioAnalyzer compartilhado para device_index."""
        if device_index is None or device_index == -1:
            return None
        with cls._lock:
            analyzer = cls._analyzers.get(device_index)
            if analyzer is None:
                analyzer = AudioAnalyzer(device_index)
                analyzer.set_sensitivity(sensitivity)
                analyzer.start()
                cls._analyzers[device_index] = analyzer
                cls._refcounts[device_index] = 1
            else:
                analyzer.set_sensitivity(sensitivity)
                if analyzer.stream is None:
                    analyzer.start()
                cls._refcounts[device_index] = cls._refcounts.get(device_index, 0) + 1
            return analyzer

    @classmethod
    def release(cls, device_index: int):
        """Decrementa o uso e encerra o stream quando não há mais consumidores."""
        if device_index is None or device_index == -1:
            return
        with cls._lock:
            count = cls._refcounts.get(device_index, 0) - 1
            if count <= 0:
                analyzer = cls._analyzers.pop(device_index, None)
                cls._refcounts.pop(device_index, None)
                if analyzer is not None:
                    analyzer.stop()
            else:
                cls._refcounts[device_index] = count

    @classmethod
    def set_sensitivity(cls, sensitivity: float):
        """Atualiza a sensibilidade em todos os analisadores compartilhados ativos."""
        with cls._lock:
            for analyzer in cls._analyzers.values():
                analyzer.set_sensitivity(sensitivity)

    @classmethod
    def stop_all(cls):
        """Encerra todos os streams compartilhados (ex.: ao fechar o aplicativo)."""
        with cls._lock:
            for analyzer in cls._analyzers.values():
                analyzer.stop()
            cls._analyzers.clear()
            cls._refcounts.clear()
