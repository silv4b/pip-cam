import logging
import os
import sys
from logging.handlers import RotatingFileHandler

_LOGGER_NAME = "pipcam"
_configured = False


def setup_logging(
    log_dir: str | None = None, level: int = logging.INFO
) -> logging.Logger:
    """
    Configura o sistema de logging da aplicação com RotatingFileHandler
    (para builds windowed sem console) e StreamHandler quando stderr está disponível.

    Args:
        log_dir (str | None): Diretório onde o arquivo pipcam.log será gravado.
        level (int): Nível mínimo de log.

    Returns:
        logging.Logger: Logger raiz da aplicação ("pipcam").
    """
    global _configured
    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(level)

    if _configured:
        return logger

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    if log_dir:
        try:
            os.makedirs(log_dir, exist_ok=True)
            log_file = os.path.join(log_dir, "pipcam.log")
            file_handler = RotatingFileHandler(
                log_file,
                maxBytes=1_048_576,
                backupCount=3,
                encoding="utf-8",
            )
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except OSError:
            pass

    if sys.stderr is not None:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

    if not logger.handlers:
        logger.addHandler(logging.NullHandler())

    _configured = True
    return logger


def get_logger(name: str = "") -> logging.Logger:
    """
    Retorna um logger filho sob o namespace 'pipcam'.

    Args:
        name (str): Nome do módulo/componente.

    Returns:
        logging.Logger: Instância configurada de logger.
    """
    if not name:
        return logging.getLogger(_LOGGER_NAME)
    return logging.getLogger(f"{_LOGGER_NAME}.{name}")


def shutdown_logging() -> None:
    """
    Fecha e remove handlers de arquivo do logger raiz para liberar locks no Windows
    (ex.: antes de remover BASE_DIR em um factory reset).
    """
    global _configured
    logger = logging.getLogger(_LOGGER_NAME)
    for handler in list(logger.handlers):
        try:
            handler.flush()
            handler.close()
        except Exception:  # noqa: BLE001, S110
            pass
        logger.removeHandler(handler)
    _configured = False
