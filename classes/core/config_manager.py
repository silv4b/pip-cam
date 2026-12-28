from PyQt6.QtCore import QTimer

from utils.functions import load_all_configs, save_all_configs
from utils.logger import get_logger

logger = get_logger("config_manager")


class ConfigManager:
    """
    Encapsula o acesso às configurações do sistema utilizando o padrão Singleton.
    Mantém um cache em memória e gerencia o salvamento otimizado (debounce) em disco
    para evitar I/O excessivo.
    """

    _instance = None
    configs: dict
    _save_timer: QTimer

    def __new__(cls):
        """
        Garante a criação de apenas uma instância da classe (Singleton).
        Inicializa o timer de salvamento com debounce.
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance.configs = load_all_configs()

            cls._instance._save_timer = QTimer()
            cls._instance._save_timer.setSingleShot(True)
            cls._instance._save_timer.setInterval(200)
            cls._instance._save_timer.timeout.connect(cls._instance._do_save)
        return cls._instance

    # ==========================================
    # Sessão de Leitura de Dados
    # ==========================================

    def reload(self):
        """
        Recarrega as configurações do disco, atualizando o cache local
        sem perder a referência de memória do dicionário existente.

        Returns:
            dict: As configurações atualizadas.
        """
        try:
            new_data = load_all_configs()
            self.configs.clear()
            self.configs.update(new_data)
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao recarregar configs: %s", e)
        return self.configs

    def get(self, key, default=None):
        """
        Busca o valor de uma configuração no cache local.

        Args:
            key (str): A chave da configuração a ser buscada.
            default (any): Valor retornado caso a chave não exista.

        Returns:
            any: O valor da configuração.
        """
        return self.configs.get(key, default)

    def get_mode_config(self, mode_key, fallback_mode=None):
        """
        Recupera as configurações específicas de um modo (ex: "Camera 1_Círculo").
        Caso não exista, tenta buscar num modo de fallback.

        Args:
            mode_key (str): Chave específica do modo.
            fallback_mode (str): Chave genérica a ser usada como fallback.

        Returns:
            dict: O dicionário com as configurações do modo (tamanho, pan, zoom, etc).
        """
        return self.configs.get(mode_key, self.configs.get(fallback_mode, {}))

    # ==========================================
    # Sessão de Escrita e Salvamento
    # ==========================================

    def set_global(self, key, value):
        """
        Atualiza uma configuração de nível global no cache e agenda um salvamento.
        """
        self.configs[key] = value
        self.request_save()

    def set_mode(self, mode_key, size, zoom, pan_x, pan_y, x=0, y=0, mirror=None):
        """
        Atualiza um bloco de configurações específico para um modo/câmera
        no cache e agenda um salvamento.
        """
        if mode_key not in self.configs or not isinstance(self.configs[mode_key], dict):
            self.configs[mode_key] = {}

        payload = {
            "size": size,
            "zoom": zoom,
            "pan_x": pan_x,
            "pan_y": pan_y,
            "x": x,
            "y": y,
        }
        if mirror is not None:
            payload["mirror"] = bool(mirror)

        self.configs[mode_key].update(payload)
        self.request_save()

    def update_many(self, global_updates=None, mode_key=None, mode_updates=None):
        """
        Atualiza múltiplas chaves globais e/ou de modo em lote,
        disparando o timer de debounce apenas uma única vez.
        """
        if global_updates:
            self.configs.update(global_updates)
        if mode_key and mode_updates:
            if mode_key not in self.configs or not isinstance(
                self.configs[mode_key], dict
            ):
                self.configs[mode_key] = {}
            self.configs[mode_key].update(mode_updates)
        self.request_save()

    def request_save(self):
        """
        Agenda o salvamento em disco utilizando debounce para evitar I/O intensivo.
        """
        self._save_timer.start(200)

    def save_now(self):
        """
        Força a execução imediata do salvamento das configurações em disco,
        interrompendo qualquer timer de debounce agendado.
        """
        self._save_timer.stop()
        self._do_save()

    def _do_save(self):
        """
        Método interno que executa fisicamente a gravação do cache
        para o arquivo JSON no disco.
        """
        try:
            save_all_configs(self.configs)
            logger.debug("Configurações salvas no disco com sucesso.")
        except Exception as e:  # noqa: BLE001
            logger.error("Erro ao salvar configurações: %s", e)
