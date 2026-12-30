import json
import re
import urllib.error
import urllib.request

from PyQt6.QtCore import QThread, pyqtSignal

from utils.functions import APP_VERSION
from utils.logger import get_logger

logger = get_logger("update_checker")

GITHUB_REPO = "silv4b/pip-cam"


def parse_version(version_str: str) -> tuple[int, ...]:
    """Extrai tupla numérica comparável de uma string semver (ex.: 'v2.1.3-beta' -> (2, 1, 3))."""
    if not version_str or not isinstance(version_str, str):
        return (0,)
    cleaned = version_str.strip().lstrip("vV")
    nums = [int(n) for n in re.findall(r"\d+", cleaned.split("-")[0])]
    return tuple(nums) if nums else (0,)


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    """Retorna True se `latest` for estritamente mais recente que `current`."""
    lv = parse_version(latest)
    cv = parse_version(current)
    max_len = max(len(lv), len(cv))
    lv_pad = lv + (0,) * (max_len - len(lv))
    cv_pad = cv + (0,) * (max_len - len(cv))
    return lv_pad > cv_pad


def fetch_latest_release(
    repo: str = GITHUB_REPO, timeout: float = 5.0
) -> dict[str, str] | None:
    """
    Consulta a API pública de GitHub Releases e retorna metadados da última release.
    Retorna None em caso de ausência de rede, timeout ou resposta inválida.
    """
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"PiP-Cam/{APP_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        if not isinstance(payload, dict):
            return None
        tag = str(payload.get("tag_name") or payload.get("name") or "").strip()
        html_url = str(
            payload.get("html_url")
            or f"https://github.com/{repo}/releases/latest"
        ).strip()
        notes = str(payload.get("body") or "").strip()
        if not tag:
            return None
        return {
            "version": tag,
            "url": html_url,
            "notes": notes,
        }
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        logger.debug("Falha ao verificar atualizações no GitHub: %s", e)
        return None


class UpdateCheckerWorker(QThread):
    """Thread assíncrona para verificar novas versões sem travar a interface."""

    update_available = pyqtSignal(str, str, str)
    check_finished = pyqtSignal(bool, str)

    def __init__(
        self,
        current_version: str = APP_VERSION,
        repo: str = GITHUB_REPO,
        timeout: float = 5.0,
        parent=None,
    ):
        super().__init__(parent)
        self.current_version = current_version
        self.repo = repo
        self.timeout = timeout

    def run(self):
        info = fetch_latest_release(repo=self.repo, timeout=self.timeout)
        if info is None:
            self.check_finished.emit(
                False, "Não foi possível consultar atualizações no momento."
            )
            return
        latest = info["version"]
        if is_newer_version(latest, self.current_version):
            self.update_available.emit(latest, info["url"], info["notes"])
            self.check_finished.emit(True, f"Nova versão disponível: {latest}")
        else:
            self.check_finished.emit(
                False, f"Você já está na versão mais recente (v{self.current_version})."
            )
