import os
import sys

import pytest
import yaml
from pypdf import PdfReader

import pdfstamp.cli as cli_module
from pdfstamp.cli import main
from pdfstamp.errors import EXIT_EXECUTION_ERROR, EXIT_SUCCESS, EXIT_USAGE_ERROR


def _write_config(path, data):
    path.write_text(yaml.safe_dump(data), encoding="utf-8")


def test_cli_combine_applies_text_and_image_stamps(make_pdf, make_png, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=2)
    png_path = make_png()
    config_path = tmp_path / "stamps.yaml"
    _write_config(
        config_path,
        {
            "stamps": [
                {
                    "type": "text",
                    "text": "MARCA",
                    "position": {"mode": "fixed", "x": 100, "y": 100},
                },
                {
                    "type": "image",
                    "image": png_path.name,
                    "pages": "1",
                    "position": {"mode": "fixed", "x": 300, "y": 300},
                },
            ]
        },
    )

    exit_code = main(
        [
            "combine",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--config",
            str(config_path.name),
        ]
    )

    assert exit_code == EXIT_SUCCESS
    output_path = tmp_path / "output.pdf"
    reader = PdfReader(str(output_path))
    assert "MARCA" in reader.pages[0].extract_text()
    assert "MARCA" in reader.pages[1].extract_text()
    assert "/XObject" in reader.pages[0]["/Resources"]
    assert "/XObject" not in reader.pages[1].get("/Resources", {})


def test_cli_combine_returns_usage_error_for_invalid_yaml_syntax(
    make_pdf, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    config_path = tmp_path / "stamps.yaml"
    config_path.write_text("stamps: [this is not: valid: yaml: at all", encoding="utf-8")

    exit_code = main(
        [
            "combine",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--config",
            str(config_path.name),
        ]
    )

    assert exit_code == EXIT_USAGE_ERROR
    assert "Erro" in capsys.readouterr().err


def test_cli_combine_returns_usage_error_for_invalid_structure(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    config_path = tmp_path / "stamps.yaml"
    _write_config(config_path, {"stamps": [{"type": "text"}]})

    exit_code = main(
        [
            "combine",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--config",
            str(config_path.name),
        ]
    )

    assert exit_code == EXIT_USAGE_ERROR


def test_cli_combine_rejects_config_file_exceeding_size_limit(
    make_pdf, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli_module, "_MAX_CONFIG_FILE_SIZE_BYTES", 10)
    input_pdf = make_pdf(page_count=1)
    config_path = tmp_path / "stamps.yaml"
    _write_config(config_path, {"stamps": [{"type": "text", "text": "A"}]})

    exit_code = main(
        [
            "combine",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--config",
            str(config_path.name),
        ]
    )

    assert exit_code == EXIT_USAGE_ERROR
    assert "tamanho máximo" in capsys.readouterr().err


def test_cli_combine_returns_execution_error_for_missing_config_file(
    make_pdf, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    exit_code = main(
        [
            "combine",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--config",
            "missing.yaml",
        ]
    )

    assert exit_code == EXIT_EXECUTION_ERROR


def test_cli_combine_returns_execution_error_for_missing_referenced_image(
    make_pdf, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    config_path = tmp_path / "stamps.yaml"
    _write_config(config_path, {"stamps": [{"type": "image", "image": "missing.png"}]})

    exit_code = main(
        [
            "combine",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--config",
            str(config_path.name),
        ]
    )

    assert exit_code == EXIT_EXECUTION_ERROR


def test_cli_combine_rejects_config_path_escaping_current_directory(
    make_pdf, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    exit_code = main(
        [
            "combine",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--config",
            "../outside.yaml",
        ]
    )

    assert exit_code == EXIT_EXECUTION_ERROR


@pytest.mark.skipif(
    sys.platform not in ("linux", "darwin") or os.geteuid() == 0,
    reason="teste de permissão de arquivo é específico de POSIX e não funciona como root",
)
def test_cli_combine_returns_execution_error_for_unreadable_config(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    config_path = tmp_path / "stamps.yaml"
    _write_config(config_path, {"stamps": [{"type": "text", "text": "A"}]})
    os.chmod(config_path, 0o000)

    try:
        exit_code = main(
            [
                "combine",
                "--input",
                str(input_pdf.name),
                "--output",
                "output.pdf",
                "--config",
                str(config_path.name),
            ]
        )
    finally:
        os.chmod(config_path, 0o600)

    assert exit_code == EXIT_EXECUTION_ERROR


@pytest.mark.skipif(
    sys.platform not in ("linux", "darwin") or os.geteuid() == 0,
    reason="teste de permissão de diretório é específico de POSIX e não funciona como root",
)
def test_cli_combine_returns_execution_error_for_config_in_inaccessible_directory(
    make_pdf, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    restricted_dir = tmp_path / "restricted"
    restricted_dir.mkdir()
    config_path = restricted_dir / "stamps.yaml"
    _write_config(config_path, {"stamps": [{"type": "text", "text": "A"}]})
    os.chmod(restricted_dir, 0o000)

    try:
        exit_code = main(
            [
                "combine",
                "--input",
                str(input_pdf.name),
                "--output",
                "output.pdf",
                "--config",
                "restricted/stamps.yaml",
            ]
        )
    finally:
        os.chmod(restricted_dir, 0o700)

    assert exit_code == EXIT_EXECUTION_ERROR


def test_cli_combine_rejects_malicious_svg_referenced_in_config(
    make_pdf, make_malicious_svg, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    evil_svg = make_malicious_svg()
    config_path = tmp_path / "stamps.yaml"
    _write_config(config_path, {"stamps": [{"type": "image", "image": evil_svg.name}]})

    exit_code = main(
        [
            "combine",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--config",
            str(config_path.name),
        ]
    )

    assert exit_code == EXIT_EXECUTION_ERROR
    assert not (tmp_path / "output.pdf").exists()
