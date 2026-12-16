import logging
import os
import stat

import pytest

from pdfstamp.logging_config import (
    DEFAULT_LOG_LEVEL,
    configure_logging,
    resolve_log_level,
)


def test_resolve_log_level_prefers_cli_flag_over_env(monkeypatch):
    monkeypatch.setenv("PDFSTAMP_LOG_LEVEL", "debug")

    assert resolve_log_level("critical") == "critical"


def test_resolve_log_level_falls_back_to_env_when_no_flag(monkeypatch):
    monkeypatch.setenv("PDFSTAMP_LOG_LEVEL", "info")

    assert resolve_log_level(None) == "info"


def test_resolve_log_level_ignores_invalid_env_value(monkeypatch):
    monkeypatch.setenv("PDFSTAMP_LOG_LEVEL", "not-a-level")

    assert resolve_log_level(None) == DEFAULT_LOG_LEVEL


def test_resolve_log_level_defaults_to_warning_when_nothing_set(monkeypatch):
    monkeypatch.delenv("PDFSTAMP_LOG_LEVEL", raising=False)

    assert resolve_log_level(None) == "warning"


@pytest.mark.parametrize(
    ("level_name", "level_value"),
    [
        ("debug", logging.DEBUG),
        ("info", logging.INFO),
        ("warning", logging.WARNING),
        ("critical", logging.CRITICAL),
    ],
)
def test_configure_logging_sets_each_exposed_level(level_name, level_value):
    configure_logging(level=level_name)

    assert logging.getLogger("pdfstamp").level == level_value


def test_configure_logging_logs_go_to_stderr(capsys):
    configure_logging(level="debug")
    logger = logging.getLogger("pdfstamp.test_module")

    logger.debug("mensagem de teste stderr")

    captured = capsys.readouterr()
    assert "mensagem de teste stderr" in captured.err
    assert "mensagem de teste stderr" not in captured.out


def test_configure_logging_does_not_duplicate_handlers_on_reconfigure():
    configure_logging(level="debug")
    configure_logging(level="debug")

    assert len(logging.getLogger("pdfstamp").handlers) == 1


def test_configure_logging_writes_to_log_file_with_0600_permissions(tmp_path):
    log_file = tmp_path / "pdfstamp.log"

    configure_logging(level="info", log_file=log_file)
    logging.getLogger("pdfstamp.test_module").info("mensagem para arquivo")

    assert log_file.exists()
    assert "mensagem para arquivo" in log_file.read_text(encoding="utf-8")
    assert stat.S_IMODE(os.stat(log_file).st_mode) == 0o600


def test_configure_logging_env_precedence_when_flag_not_given(monkeypatch):
    monkeypatch.setenv("PDFSTAMP_LOG_LEVEL", "critical")

    configure_logging(level=None)

    assert logging.getLogger("pdfstamp").level == logging.CRITICAL
