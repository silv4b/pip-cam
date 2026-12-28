from unittest.mock import MagicMock, patch

import numpy as np
from PyQt6.QtGui import QImage

from classes.core.camera_worker import CameraWorker


class TestCameraWorker:
    def test_emits_processed_frame_and_releases_on_stop(self, qtbot):
        """CameraWorker captura frames em background, emite QImage nas dimensões alvo e libera a câmera ao parar."""
        frame = np.full((480, 640, 3), 120, dtype=np.uint8)
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_cap.read.return_value = (True, frame)

        with patch(
            "classes.core.camera_worker.DeviceManager.open_camera",
            return_value=mock_cap,
        ):
            worker = CameraWorker(
                cam_index=0,
                target_w=200,
                target_h=200,
                fps=60,
            )
            received = []
            worker.frame_ready.connect(
                lambda img: (received.append(img), worker.mark_frame_consumed())
            )
            worker.start()

            qtbot.waitUntil(lambda: len(received) >= 1, timeout=2000)
            worker.stop()

            assert isinstance(received[0], QImage)
            assert received[0].width() == 200
            assert received[0].height() == 200
            mock_cap.release.assert_called()

    def test_pause_with_release_releases_hardware(self, qtbot):
        """set_paused(True, release_device=True) libera o hardware de câmera enquanto está no modo Avatar."""
        frame = np.full((240, 320, 3), 80, dtype=np.uint8)
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_cap.read.return_value = (True, frame)

        with patch(
            "classes.core.camera_worker.DeviceManager.open_camera",
            return_value=mock_cap,
        ):
            worker = CameraWorker(cam_index=0, target_w=160, target_h=120, fps=60)
            received = []
            worker.frame_ready.connect(
                lambda img: (received.append(img), worker.mark_frame_consumed())
            )
            worker.start()
            qtbot.waitUntil(lambda: len(received) >= 1, timeout=2000)

            worker.set_paused(True, release_device=True)
            qtbot.waitUntil(lambda: mock_cap.release.called, timeout=2000)
            worker.stop()

    def test_pause_with_grace_delay_keeps_camera_warm_for_fast_resume(self, qtbot):
        """Com release_delay_s > 0, retomar rapidamente não fecha/reabre o dispositivo."""
        frame = np.full((240, 320, 3), 80, dtype=np.uint8)
        mock_cap = MagicMock()
        mock_cap.isOpened.return_value = True
        mock_cap.read.return_value = (True, frame)

        with patch(
            "classes.core.camera_worker.DeviceManager.open_camera",
            return_value=mock_cap,
        ) as mock_open:
            worker = CameraWorker(cam_index=0, target_w=160, target_h=120, fps=60)
            received = []
            worker.frame_ready.connect(
                lambda img: (received.append(img), worker.mark_frame_consumed())
            )
            worker.start()
            qtbot.waitUntil(lambda: len(received) >= 1, timeout=2000)

            worker.set_paused(True, release_device=True, release_delay_s=5.0)
            qtbot.wait(60)
            assert mock_cap.release.called is False
            assert worker.is_capture_open() is True

            # Retoma antes do prazo: continua usando a mesma captura sem reabrir
            count_before = len(received)
            worker.set_paused(False, release_device=False)
            qtbot.waitUntil(lambda: len(received) > count_before, timeout=1000)
            assert mock_open.call_count == 1
            worker.stop()

    def test_run_synchronously_covers_reconnect_failure_pause_and_switch(self):
        """Executa run() diretamente na thread atual para cobrir reconexão, perda de sinal, pausa e troca."""
        frame = np.full((240, 320, 3), 90, dtype=np.uint8)
        cap_fail = MagicMock()
        cap_fail.isOpened.return_value = True
        cap_fail.read.return_value = (False, None)

        cap_ok = MagicMock()
        cap_ok.isOpened.return_value = True
        reads = {"n": 0}

        def read_ok():
            reads["n"] += 1
            if reads["n"] == 2:
                worker.switch_camera(1)
            elif reads["n"] == 4:
                worker.set_paused(True, release_device=True, release_delay_s=0.0)
            elif reads["n"] >= 5:
                worker.request_stop()
            return True, frame

        cap_ok.read.side_effect = read_ok

        open_calls = {"n": 0}

        def fake_open(_idx):
            open_calls["n"] += 1
            if open_calls["n"] == 1:
                return None  # Simula falha inicial + backoff
            if open_calls["n"] == 2:
                return cap_fail  # Simula 10 falhas seguidas -> perda de sinal
            return cap_ok

        worker = CameraWorker(cam_index=0, target_w=120, target_h=120, fps=60)
        received = []
        statuses = []
        worker.frame_ready.connect(
            lambda img: (received.append(img), worker.mark_frame_consumed())
        )
        worker.status_changed.connect(lambda ok, msg: statuses.append((ok, msg)))

        # Substitui wait() do stop_event/wake_event para rodar sem atrasos reais
        pause_ticks = {"n": 0}

        def fast_stop_wait(_timeout=None):
            return worker._stop_event.is_set()

        def fast_wake_wait(_timeout=None):
            pause_ticks["n"] += 1
            if pause_ticks["n"] >= 1:
                worker.set_paused(False, release_device=False)
            return True

        worker._stop_event.wait = fast_stop_wait  # type: ignore[method-assign]
        worker._wake_event.wait = fast_wake_wait  # type: ignore[method-assign]

        with patch(
            "classes.core.camera_worker.DeviceManager.open_camera",
            side_effect=fake_open,
        ):
            worker.run()

        assert len(received) >= 2
        assert any(ok is False for ok, _ in statuses)
        assert any(ok is True for ok, _ in statuses)
        assert cap_fail.release.called
        assert cap_ok.release.called
        assert worker.is_capture_open() is False

    def test_invalid_camera_emits_disconnected_status(self, qtbot):
        """Com cam_index=-1, emite status_changed(False, ...) sem tentar abrir hardware."""
        with patch("classes.core.camera_worker.DeviceManager.open_camera") as mock_open:
            worker = CameraWorker(cam_index=-1, target_w=160, target_h=120)
            statuses = []
            worker.status_changed.connect(lambda ok, msg: statuses.append((ok, msg)))
            worker.start()

            qtbot.waitUntil(lambda: len(statuses) >= 1, timeout=2000)
            worker.stop()

            assert statuses[0][0] is False
            mock_open.assert_not_called()

    def test_switch_camera_opens_new_index(self, qtbot):
        """switch_camera() libera a câmera antiga e abre o novo índice na thread do worker."""
        frame = np.full((240, 320, 3), 50, dtype=np.uint8)
        cap0 = MagicMock()
        cap0.isOpened.return_value = True
        cap0.read.return_value = (True, frame)
        cap1 = MagicMock()
        cap1.isOpened.return_value = True
        cap1.read.return_value = (True, frame)

        def fake_open(idx):
            return cap0 if idx == 0 else cap1

        with patch(
            "classes.core.camera_worker.DeviceManager.open_camera",
            side_effect=fake_open,
        ):
            worker = CameraWorker(cam_index=0, target_w=120, target_h=120, fps=60)
            received = []
            worker.frame_ready.connect(
                lambda img: (received.append(img), worker.mark_frame_consumed())
            )
            worker.start()
            qtbot.waitUntil(lambda: len(received) >= 1, timeout=2000)

            worker.update_params(zoom=200, pan_x=25, pan_y=75, mirror=False)
            worker.switch_camera(1)
            qtbot.waitUntil(
                lambda: cap0.release.called and cap1.read.called, timeout=2500
            )
            worker.stop()

            cap0.release.assert_called()
            cap1.release.assert_called()
