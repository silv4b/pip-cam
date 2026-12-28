import cv2
import sounddevice as sd

from utils.functions import IS_WINDOWS
from utils.logger import get_logger

logger = get_logger("device_manager")


class DeviceManager:
    """
    Classe utilitária para gerenciar dispositivos de hardware (Câmeras e Microfones).
    Abstrai as diferenças entre sistemas operacionais (Windows vs Linux/MacOS),
    realizando enumeração em passada única (O(N)) e desambiguando nomes duplicados.
    """

    # ==========================================
    # Sessão de Controle de Câmeras
    # ==========================================

    @staticmethod
    def _disambiguate_names(raw_names: list[str]) -> list[tuple[int, str]]:
        """
        Gera pares (indice, nome_unico) preservando nomes originais quando únicos
        e adicionando sufixo '(#2)', '(#3)' quando há múltiplas câmeras idênticas.
        """
        counts: dict[str, int] = {}
        result: list[tuple[int, str]] = []
        for idx, name in enumerate(raw_names):
            count = counts.get(name, 0) + 1
            counts[name] = count
            display_name = name if count == 1 else f"{name} (#{count})"
            result.append((idx, display_name))
        return result

    @staticmethod
    def get_cameras_with_indices() -> list[tuple[int, str]]:
        """
        Retorna lista de tuplas (indice, nome) em uma única consulta de hardware.
        Evita chamadas repetidas de COM/DirectShow (FilterGraph).
        """
        if IS_WINDOWS:
            try:
                from pygrabber.dshow_graph import FilterGraph

                raw_devices = FilterGraph().get_input_devices()
                return DeviceManager._disambiguate_names(raw_devices)
            except Exception as e:  # noqa: BLE001
                logger.warning("Erro ao listar câmeras no Windows: %s", e)
                return []
        return DeviceManager._get_linux_cameras_with_indices()

    @staticmethod
    def get_cameras() -> list[str]:
        """
        Retorna uma lista de nomes de câmeras disponíveis no sistema.
        """
        return [name for _, name in DeviceManager.get_cameras_with_indices()]

    @staticmethod
    def _get_linux_cameras_with_indices() -> list[tuple[int, str]]:
        """
        Lista câmeras no Linux/MacOS testando índices do OpenCV em uma passada.
        """
        devices: list[tuple[int, str]] = []
        for i in range(10):
            cap = cv2.VideoCapture(i)
            if cap.isOpened():
                devices.append((i, f"Camera {i}"))
                cap.release()
        return devices

    @staticmethod
    def _get_linux_cameras() -> list[str]:
        return [name for _, name in DeviceManager._get_linux_cameras_with_indices()]

    @staticmethod
    def get_camera_index(name: str) -> int:
        """
        Busca o índice do sistema operacional correspondente ao nome de uma câmera.

        Returns:
            int: O índice da câmera ou -1 se não for encontrada.
        """
        if IS_WINDOWS:
            try:
                for idx, cam_name in DeviceManager.get_cameras_with_indices():
                    if cam_name == name:
                        return idx
                return -1
            except Exception:  # noqa: BLE001
                return -1
        if name.startswith("Camera "):
            try:
                return int(name.split()[-1])
            except (ValueError, IndexError):
                pass
        return -1

    @staticmethod
    def open_camera(index, width=None, height=None, fps=None):
        """
        Inicializa e retorna o objeto cv2.VideoCapture de forma segura para o SO atual.
        Aplica DSHOW no Windows e configura buffer reduzido e resolução sensata para
        evitar gargalo de USB/CPU com câmeras 4K.
        """
        if IS_WINDOWS:
            cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        else:
            cap = cv2.VideoCapture(index)

        try:
            if cap is not None and cap.isOpened():
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                if width and height:
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(width))
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(height))
                else:
                    # Evita overhead desnecessário se o driver abrir em 4K por padrão
                    curr_w = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
                    if curr_w and curr_w > 1920:
                        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                if fps:
                    cap.set(cv2.CAP_PROP_FPS, int(fps))
        except Exception as e:  # noqa: BLE001
            logger.debug("Não foi possível configurar propriedades da câmera: %s", e)

        return cap

    @staticmethod
    def get_next_available_camera(current_index, ignored_names):
        """
        Retorna o índice e o nome da próxima câmera disponível em uma única leitura,
        ignorando as câmeras presentes na lista de ignoradas.
        """
        all_devices = DeviceManager.get_cameras()
        devices = [d for d in all_devices if d not in ignored_names]

        if not devices:
            return -1, None

        current_cam_name = (
            all_devices[current_index] if 0 <= current_index < len(all_devices) else ""
        )

        if len(devices) > 1 or (len(devices) == 1 and current_cam_name not in devices):
            try:
                current_idx_in_filtered = devices.index(current_cam_name)
                next_idx_in_filtered = (current_idx_in_filtered + 1) % len(devices)
            except ValueError:
                next_idx_in_filtered = 0

            new_cam_name = devices[next_idx_in_filtered]
            # Evita nova chamada cara ao FilterGraph quando o índice já está em all_devices
            if IS_WINDOWS and new_cam_name in all_devices:
                new_index = all_devices.index(new_cam_name)
            else:
                new_index = DeviceManager.get_camera_index(new_cam_name)
            return new_index, new_cam_name

        return current_index, current_cam_name

    # ==========================================
    # Sessão de Controle de Microfones
    # ==========================================

    @staticmethod
    def get_microphones_with_indices() -> list[tuple[int, str]]:
        """
        Obtém lista de tuplas (indice, nome) de microfones em uma única chamada
        a sd.query_devices().
        """
        try:
            devices = sd.query_devices()
            all_mics: list[tuple[int, str]] = []
            seen: set[str] = set()
            for idx, dev in enumerate(devices):
                if dev["max_input_channels"] > 0:
                    name = dev["name"]
                    if name not in seen:
                        seen.add(name)
                        all_mics.append((idx, name))
            return all_mics
        except Exception as e:  # noqa: BLE001
            logger.warning("Erro ao listar microfones: %s", e)
            return []

    @staticmethod
    def get_microphones() -> list[str]:
        """
        Obtém a lista de nomes de dispositivos de entrada de áudio (Microfones) do sistema.
        """
        return [name for _, name in DeviceManager.get_microphones_with_indices()]

    @staticmethod
    def get_mic_info(name: str) -> int:
        """
        Obtém o índice numérico (ID) do dispositivo de microfone com base no nome.
        """
        try:
            devices = sd.query_devices()
            for i, dev in enumerate(devices):
                if dev["name"] == name and dev["max_input_channels"] > 0:
                    return i
            return -1
        except Exception:  # noqa: BLE001
            return -1
