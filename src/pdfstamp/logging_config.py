"""Configuração única de logging para o pdfstamp.

`configure_logging` deve ser chamada exatamente uma vez, em `cli.main`.
Todo o resto do código apenas obtém `logging.getLogger(__name__)` e loga.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from pdfstamp.security import set_owner_only_file_permissions

LOG_LEVEL_NAMES = ("debug", "info", "warning", "critical")

_LEVEL_MAP: dict[str, int] = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "critical": logging.CRITICAL,
}

DEFAULT_LOG_LEVEL = "warning"
_ENV_VAR_NAME = "PDFSTAMP_LOG_LEVEL"
_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def resolve_log_level(cli_level: str | None) -> str:
    """Decide o nível de log efetivo: flag > variável de ambiente > padrão."""
    if cli_level is not None:
        return cli_level
    env_level = os.environ.get(_ENV_VAR_NAME)
    if env_level is not None and env_level.lower() in _LEVEL_MAP:
        return env_level.lower()
    return DEFAULT_LOG_LEVEL


def configure_logging(level: str | None = None, log_file: Path | None = None) -> None:
    """Configura o logging raiz do pdfstamp.

    Logs vão para stderr; stdout permanece reservado à saída do programa.
    Se `log_file` for informado, também grava nele com permissão 0o600.
    """
    effective_level_name = resolve_log_level(level)
    effective_level = _LEVEL_MAP[effective_level_name]

    root_logger = logging.getLogger("pdfstamp")
    root_logger.setLevel(effective_level)
    root_logger.handlers.clear()
    root_logger.propagate = False

    formatter = logging.Formatter(_LOG_FORMAT)

    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setFormatter(formatter)
    root_logger.addHandler(stream_handler)

    if log_file is not None:
        log_file.touch(mode=0o600, exist_ok=True)
        set_owner_only_file_permissions(log_file)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
