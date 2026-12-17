"""Estampagem em lote: uma cópia personalizada e rastreável por destinatário.

Substitui o fluxo legado `pdf_meta_stamp.py` → `cria_marca.sh` → `inkscape`
→ `pdftk` (ver `old/`) por Python puro, sem subprocessos. Regras em
docs/handoff/DECISIONS.md, D10. Pontos centrais:

- **tudo ou nada** (D13): CSV, templates, textos renderizados e nomes de
  arquivo de *todas* as linhas são conferidos antes de estampar; as cópias são
  geradas num diretório temporário e só publicadas, com o manifesto, se todas
  derem certo;
- valores do CSV nunca viram caminho sem passar por `slugify` e por
  `resolve_safe_path`;
- o manifesto liga cada `doc_id` ao destinatário e é protegido contra CSV
  injection (células iniciadas por `=`, `+`, `-`, `@`…).
"""

from __future__ import annotations

import csv
import io
import logging
import os
import re
import shutil
import tempfile
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from pdfstamp.core.job import (
    JobEnvironment,
    JobResult,
    StampJob,
    format_utc_timestamp,
    run_job,
    sha256_file,
    validate_doc_id,
)
from pdfstamp.core.models import ResolvedImageStamp, ResolvedStamp, ResolvedTextStamp
from pdfstamp.core.passwords import (
    PasswordAssignment,
    PasswordGenerator,
    PasswordListRow,
    render_password_list,
)
from pdfstamp.core.pdf_processor import StampOptions, validate_templates
from pdfstamp.core.presets import Classification
from pdfstamp.core.templating import (
    DATE_VARIABLE,
    DATETIME_VARIABLE,
    DOC_ID_VARIABLE,
    PAGE_VARIABLES,
    ROW_VARIABLE,
    ensure_known_placeholders,
    render_template,
    validate_variable_name,
    validate_variable_value,
)
from pdfstamp.errors import ExecutionError, UsageError
from pdfstamp.security import (
    ensure_private_directory,
    path_identity_key,
    resolve_safe_path,
    write_private_text_atomically,
)

logger = logging.getLogger(__name__)

MAX_RECIPIENTS_FILE_SIZE_BYTES = 10 * 1024 * 1024
MAX_RECIPIENT_ROWS = 10_000
MAX_RECIPIENT_COLUMNS = 256
DEFAULT_FILENAME_TEMPLATE = "{row}_{doc_id}.pdf"
DEFAULT_MANIFEST_NAME = "manifest.csv"

Delimiter = Literal["auto", "comma", "semicolon", "tab"]
DELIMITER_CHOICES: tuple[str, ...] = ("auto", "comma", "semicolon", "tab")
_DELIMITER_CHARACTERS = {"comma": ",", "semicolon": ";", "tab": "\t"}
_DEFAULT_DELIMITER = ","
_UTF8_BOM = "﻿"
# Menor que o limite de campo do módulo csv (128 KiB): a detecção nunca levanta csv.Error.
_DELIMITER_SNIFF_CHARACTERS = 65_536
_DELIMITER_SNIFF_LINES = 20
_STAGING_PREFIX = ".pdfstamp-lote-"
_BACKUP_DIR_NAME = "anteriores"  # sem extensão: nunca colide com um nome de cópia (*.pdf)

_COLUMN_UNSAFE_PATTERN = re.compile(r"[^a-z0-9_]+")
# Sem '.': um valor do CSV nunca deve formar '..' nem uma extensão falsa.
_FILENAME_UNSAFE_PATTERN = re.compile(r"[^A-Za-z0-9_-]+")
_SLUG_REPLACEMENT = "_"
# '-' inicial viraria opção de linha de comando em ferramentas que processem os arquivos.
_SLUG_EDGE_CHARACTERS = "_-"
_PATH_SEPARATORS = ("/", "\\")
_PDF_SUFFIX = ".pdf"
_MAX_FILENAME_LENGTH = 255
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_FORMULA_ESCAPE = "'"

_MANIFEST_OUTPUT_FILE = "output_file"
_MANIFEST_OUTPUT_SHA256 = "output_sha256"
_MANIFEST_SOURCE_SHA256 = "source_sha256"
_MANIFEST_CREATED_AT = "created_at"
_MANIFEST_FIXED_COLUMNS = (
    ROW_VARIABLE,
    DOC_ID_VARIABLE,
    _MANIFEST_OUTPUT_FILE,
    _MANIFEST_OUTPUT_SHA256,
    _MANIFEST_SOURCE_SHA256,
    _MANIFEST_CREATED_AT,
    # booleano (nunca o valor da senha) de que a copia foi criptografada (D16)
    "protected",
    # true/false: beacon de abertura embutido nesta cópia (D14: pós-geração)
    "open_js",
)
# Valor fictício para validar templates de texto antes de haver doc_id/data reais.
_PLACEHOLDER_VALUE = "0"


@dataclass(frozen=True)
class RecipientTable:
    """Destinatários lidos do CSV, com colunas já normalizadas para variáveis."""

    columns: tuple[str, ...]
    rows: tuple[Mapping[str, str], ...]


@dataclass(frozen=True)
class BatchJob:
    """Tudo o que define um lote: um PDF de entrada, N destinatários."""

    input_path: Path
    recipients: RecipientTable
    stamps: tuple[ResolvedStamp, ...]
    output_dir: Path
    filename_template: str = DEFAULT_FILENAME_TEMPLATE
    manifest_path: Path | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)
    variables: Mapping[str, str] = field(default_factory=dict)
    classification: Classification | None = None
    password: str | None = None  # senha do PDF de entrada (T12): lote é uma entrada só
    # Saída protegida (T13): senhas de abertura/dono geradas por linha.
    protect: bool = False
    password_settings: Mapping[str, Any] | None = None
    password_columns: Mapping[str, str] = field(default_factory=dict)
    password_list_path: Path | None = None
    include_owner: bool = True  # False com --no-owner-password
    # Beacon de abertura (T14): domínio validado, aplicado a todas as cópias.
    open_js_domain: str | None = None
    open_js_abort_on_failure: bool = False
    # Arquivos que nenhuma saída pode sobrescrever (CSV, YAML, log…).
    protected_paths: frozenset[Path] = frozenset()

    @property
    def effective_manifest_path(self) -> Path:
        if self.manifest_path is not None:
            return self.manifest_path
        return self.output_dir / DEFAULT_MANIFEST_NAME


@dataclass(frozen=True)
class PlannedCopy:
    """Uma cópia validada e pronta para ser gerada."""

    row_number: int
    doc_id: str
    job: StampJob
    recipient: Mapping[str, str]
    passwords: PasswordAssignment = field(default=PasswordAssignment(user=""))


@dataclass(frozen=True)
class _RowInput:
    number: int
    recipient: Mapping[str, str]
    doc_id: str


@dataclass(frozen=True)
class _StagedCopy:
    planned: PlannedCopy
    result: JobResult


def normalize_column_name(raw: str) -> str:
    """Converte um cabeçalho de CSV num nome de variável (`E-mail` → `e_mail`).

    Levanta `UsageError` se o resultado for vazio, inválido ou reservado.
    """
    ascii_name = _to_ascii(raw.strip()).lower()
    name = _COLUMN_UNSAFE_PATTERN.sub(_SLUG_REPLACEMENT, ascii_name).strip(_SLUG_REPLACEMENT)
    if not name:
        raise UsageError(f"Cabeçalho de CSV inválido: '{raw}'.")
    try:
        return validate_variable_name(name)
    except UsageError as exc:
        raise UsageError(f"Cabeçalho de CSV '{raw}' → '{name}': {exc}") from exc


def detect_delimiter(sample: str) -> str:
    """Escolhe entre `,`, `;` e tab o delimitador que melhor tabula `sample`.

    Vence o candidato cujo número de campos mais comum (seguido pela maioria
    das linhas de amostra, inclusive o cabeçalho, respeitando aspas) é o maior. Olhar só o cabeçalho
    não basta: no CSV do Excel pt-BR (`;`), vírgulas soltas em nomes como
    "Souza, Ana" enganariam uma heurística de linha única; exigir consistência
    total faria uma única linha defeituosa esconder o delimitador real (e o
    erro útil, "linha N tem X campos"). Sem candidato com mais de um campo,
    usa vírgula.
    """
    lines = _complete_sample_lines(sample)
    best, best_width = _DEFAULT_DELIMITER, 1
    for candidate in _DELIMITER_CHARACTERS.values():
        width = _majority_field_count(lines, candidate)
        if width > best_width:
            best, best_width = candidate, width
    return best


def _complete_sample_lines(sample: str) -> list[str]:
    lines = sample[:_DELIMITER_SNIFF_CHARACTERS].splitlines()
    if len(sample) > _DELIMITER_SNIFF_CHARACTERS and lines:
        lines.pop()  # cortada no meio pelo limite da amostra
    return lines[:_DELIMITER_SNIFF_LINES]


def _majority_field_count(lines: Sequence[str], delimiter: str) -> int:
    """Número de campos da maioria das linhas, se o cabeçalho concordar; senão 0.

    Exigir o cabeçalho impede que vírgulas soltas nos *valores* (ex.:
    "Souza, Ana" num CSV com `;`) façam a vírgula vencer.
    """
    field_counts = [len(record) for record in csv.reader(lines, delimiter=delimiter) if record]
    if not field_counts:
        return 0
    width, frequency = Counter(field_counts).most_common(1)[0]
    header_agrees = field_counts[0] == width
    return width if header_agrees and frequency * 2 > len(field_counts) else 0


def parse_recipients(text: str, delimiter: Delimiter = "auto") -> RecipientTable:
    """Valida e converte o conteúdo de um CSV de destinatários."""
    content = text.removeprefix(_UTF8_BOM)
    separator = _resolve_delimiter(content, delimiter)
    reader = csv.reader(io.StringIO(content, newline=""), delimiter=separator, strict=True)
    try:
        records = [record for record in reader if record]
    except csv.Error as exc:
        raise UsageError(
            f"CSV de destinatários malformado (linha {reader.line_num}): {exc}"
        ) from exc

    if not records:
        raise UsageError("O CSV de destinatários está vazio.")
    columns = _parse_header(records[0])
    data_records = records[1:]
    if not data_records:
        raise UsageError("O CSV de destinatários não tem nenhuma linha de dados.")
    if len(data_records) > MAX_RECIPIENT_ROWS:
        raise UsageError(f"O CSV excede o máximo de {MAX_RECIPIENT_ROWS} destinatários.")

    rows = tuple(
        _parse_row(record, columns, row_number)
        for row_number, record in enumerate(data_records, start=1)
    )
    return RecipientTable(columns=columns, rows=rows)


def load_recipients(path: Path, delimiter: Delimiter = "auto") -> RecipientTable:
    """Lê `path` (UTF-8, até 10 MiB) e o converte com `parse_recipients`."""
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ExecutionError(f"Não foi possível ler o CSV: {path.name}") from exc
    if size > MAX_RECIPIENTS_FILE_SIZE_BYTES:
        raise UsageError(
            f"CSV {path.name} excede o tamanho máximo de {MAX_RECIPIENTS_FILE_SIZE_BYTES} bytes."
        )
    # UnicodeDecodeError é subclasse de ValueError, não de OSError: a ordem
    # dos blocos é o que diferencia "CSV não é UTF-8" (uso) de "falhou a
    # leitura" (execução)
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise UsageError(f"O CSV {path.name} não está em UTF-8.") from exc
    except OSError as exc:
        raise ExecutionError(f"Não foi possível ler o CSV: {path.name}") from exc
    return parse_recipients(text, delimiter)


def slugify(value: str) -> str:
    """Reduz `value` a caracteres seguros para nome de arquivo (`[A-Za-z0-9_-]`).

    Cada sequência de caracteres inseguros vira um único `_`; `_` e `-` nas
    pontas são removidos (`"../../etc/passwd"` → `"etc_passwd"`, `"-rf"` → `"rf"`).
    """
    slug = _FILENAME_UNSAFE_PATTERN.sub(_SLUG_REPLACEMENT, _to_ascii(value))
    return slug.strip(_SLUG_EDGE_CHARACTERS)


def validate_filename_template(template: str, known_variables: Sequence[str]) -> None:
    """Rejeita templates de nome de arquivo que não geram um `.pdf` simples."""
    if any(separator in template for separator in _PATH_SEPARATORS):
        raise UsageError(
            f"O template de nome de arquivo não pode conter '/' ou '\\\\': '{template}'."
        )
    if not template.lower().endswith(_PDF_SUFFIX):
        raise UsageError(f"O template de nome de arquivo deve terminar em '.pdf': '{template}'.")
    ensure_known_placeholders(template, known_variables, "template de nome de arquivo")


def render_filename(template: str, variables: Mapping[str, str]) -> str:
    """Gera o nome de arquivo de uma cópia, com cada valor "slugificado"."""
    safe_variables = {name: slugify(value) for name, value in variables.items()}
    filename = render_template(template, safe_variables)
    if filename.startswith(".") or len(filename) > _MAX_FILENAME_LENGTH:
        raise UsageError(
            f"Nome de arquivo gerado inválido: '{filename}' (não pode começar com '.' nem "
            f"exceder {_MAX_FILENAME_LENGTH} caracteres; verifique valores vazios no CSV)."
        )
    return filename


def neutralize_formula(value: str) -> str:
    """Impede que planilhas interpretem a célula como fórmula (CSV injection)."""
    if value.startswith(_FORMULA_PREFIXES):
        return f"{_FORMULA_ESCAPE}{value}"
    return value


def plan_batch(job: BatchJob, environment: JobEnvironment | None = None) -> list[PlannedCopy]:
    """Valida o lote inteiro e devolve as cópias a gerar, sem gravar nada."""
    env = environment if environment is not None else JobEnvironment()
    _validate_names(job)
    _validate_templates(job)
    _validate_manifest_location(job)
    source_sha256 = sha256_file(job.input_path)

    planned: list[PlannedCopy] = []
    seen_outputs: set[str] = set()
    seen_doc_ids: set[str] = set()
    for row_number, recipient in enumerate(job.recipients.rows, start=1):
        row = _RowInput(number=row_number, recipient=recipient, doc_id=env.new_doc_id())
        copy = _plan_copy(job, row, source_sha256)
        _ensure_unique(copy, seen_outputs, seen_doc_ids)
        planned.append(copy)
    outputs = [copy.job.output_path for copy in planned]
    _ensure_outputs_do_not_clobber_inputs(job, outputs)
    _ensure_outputs_are_not_directories(outputs)
    if job.protect:
        _assign_batch_passwords(job, planned)
    return planned


def _assign_batch_passwords(job: BatchJob, planned: list[PlannedCopy]) -> None:
    """Atribui as senhas de saída de cada linha (T13), em ordem de linha.

    As colunas de ``--password-from-csv``/``columns:`` fornecem valores
    literais; sem coluna, o valor vem dos pools/padrões do YAML ou é
    aleatório. Os pools consomem-se uma vez por linha, mesmo quando a
    linha usa valor de coluna.
    """

    settings = dict(job.password_settings or {})
    defaults = dict(settings.get("defaults") or {})
    # ``owner: false`` no dicionário efetivo só vem de --no-owner-password (a CLI
    # nunca escreve a chave a partir do YAML), então aqui ela significa "sem dono"
    if not job.include_owner:
        defaults["owner"] = False
    if not defaults.get("user"):
        # proteger sem configuração explícita continua significando "gerar senha de abertura"
        defaults["user"] = True
    if job.protect and "owner" not in defaults:
        # sem YAML, o padrão é gerar também a senha de administradora
        defaults["owner"] = True
    settings["defaults"] = defaults
    # colunas do YAML (se houver) já estão em settings; as flags da CLI vencem.
    # Sem nenhuma coluna configurada o valor vem dos pools/padrões/aleatório —
    # nomes literais de coluna só valem quando pedidos (--password-from-csv ou
    # columns: no YAML), senão todo lote protegido exigiria colunas de senha.
    if job.password_columns:
        settings["columns"] = dict(job.password_columns)
    generator = PasswordGenerator(settings)
    for index, copy in enumerate(planned):
        assignment = generator.assign_csv_row(copy.recipient, seq=copy.row_number)
        stamped_job = replace(
            copy.job,
            protect=True,
            user_password=assignment.user,
            owner_password=assignment.owner,
            password_report=assignment,
        )
        planned[index] = replace(copy, job=stamped_job, passwords=assignment)


def run_batch(
    job: BatchJob,
    environment: JobEnvironment | None = None,
    on_copy: Callable[[JobResult], None] | None = None,
) -> list[JobResult]:
    """Gera todas as cópias do lote e o manifesto, no modelo tudo-ou-nada (D13).

    `on_copy` é chamado para cada cópia depois que o lote inteiro foi
    publicado (a CLI o usa para imprimir os caminhos).
    """
    planned = plan_batch(job, environment)
    created_dirs = _prepare_output_dir(job.output_dir)
    logger.info("Lote: gerando %d cópia(s) em %s", len(planned), job.output_dir)

    try:
        with _staging_directory(job.output_dir) as staging_dir:
            staged = [_generate_in_staging(copy, staging_dir, environment) for copy in planned]
            results = _publish(job, staged, staging_dir)
    except BaseException:
        for directory in reversed(created_dirs):
            _remove_if_empty(directory)
        raise

    if on_copy is not None:
        for result in results:
            on_copy(result)
    return results


def _to_ascii(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    return normalized.encode("ascii", "ignore").decode("ascii")


def _resolve_delimiter(content: str, delimiter: Delimiter) -> str:
    if delimiter != "auto":
        return _DELIMITER_CHARACTERS[delimiter]
    return detect_delimiter(content)


def _parse_header(record: Sequence[str]) -> tuple[str, ...]:
    if len(record) > MAX_RECIPIENT_COLUMNS:
        raise UsageError(f"O CSV excede o máximo de {MAX_RECIPIENT_COLUMNS} colunas.")
    columns = tuple(normalize_column_name(raw) for raw in record)
    duplicates = sorted(name for name, count in Counter(columns).items() if count > 1)
    if duplicates:
        raise UsageError(f"Colunas repetidas no CSV após normalização: {duplicates}.")
    return columns


def _parse_row(record: Sequence[str], columns: tuple[str, ...], row_number: int) -> dict[str, str]:
    if len(record) != len(columns):
        raise UsageError(
            f"Linha de dados {row_number} do CSV tem {len(record)} campo(s); "
            f"o cabeçalho tem {len(columns)}."
        )
    row: dict[str, str] = {}
    for column, raw_value in zip(columns, record, strict=True):
        value = raw_value.strip()
        try:
            row[column] = validate_variable_value(column, value)
        except UsageError as exc:
            raise UsageError(f"Linha de dados {row_number} do CSV: {exc}") from exc
    return row


def _document_variable_names(job: BatchJob) -> set[str]:
    return {
        *job.recipients.columns,
        *job.variables,
        ROW_VARIABLE,
        DOC_ID_VARIABLE,
        DATE_VARIABLE,
        DATETIME_VARIABLE,
    }


def _filename_variable_names(job: BatchJob) -> list[str]:
    return [*job.recipients.columns, *job.variables, ROW_VARIABLE, DOC_ID_VARIABLE]


def _validate_names(job: BatchJob) -> None:
    clashing_variables = sorted(set(job.variables) & set(job.recipients.columns))
    if clashing_variables:
        raise UsageError(
            f"--var redefine coluna(s) do CSV: {clashing_variables}. Remova uma das duas."
        )
    clashing_manifest = sorted(set(_MANIFEST_FIXED_COLUMNS) & set(job.recipients.columns))
    if clashing_manifest:
        raise UsageError(
            f"Coluna(s) do CSV conflitam com colunas do manifesto: {clashing_manifest}."
        )


def _validate_templates(job: BatchJob) -> None:
    placeholder_variables = dict.fromkeys(_document_variable_names(job), _PLACEHOLDER_VALUE)
    validate_templates(
        job.stamps, StampOptions(metadata=job.metadata, variables=placeholder_variables)
    )
    validate_filename_template(job.filename_template, _filename_variable_names(job))


def _validate_manifest_location(job: BatchJob) -> None:
    """Falha antes de gerar qualquer cópia se o manifesto não puder ser gravado."""
    manifest_dir = job.effective_manifest_path.parent
    if path_identity_key(manifest_dir) == path_identity_key(job.output_dir):
        _ensure_writable_if_exists(job.output_dir, "de saída")
        return
    if not manifest_dir.is_dir():
        raise UsageError(f"O diretório do manifesto não existe: {manifest_dir.name}")
    _ensure_writable_if_exists(manifest_dir, "do manifesto")
    _ensure_writable_if_exists(job.output_dir, "de saída")


def _ensure_writable_if_exists(directory: Path, description: str) -> None:
    if directory.is_dir() and not os.access(directory, os.W_OK | os.X_OK):
        raise ExecutionError(
            f"Sem permissão de escrita no diretório {description}: {directory.name}"
        )


def _plan_copy(job: BatchJob, row: _RowInput, source_sha256: str) -> PlannedCopy:
    doc_id = validate_doc_id(row.doc_id)
    variables = {**job.variables, **row.recipient}
    _ensure_texts_render_non_empty(job.stamps, variables, row.number)
    filename = render_filename(
        job.filename_template,
        {**variables, ROW_VARIABLE: str(row.number), DOC_ID_VARIABLE: doc_id},
    )
    stamp_job = StampJob(
        input_path=job.input_path,
        output_path=resolve_safe_path(filename, job.output_dir),
        stamps=job.stamps,
        metadata=job.metadata,
        variables=variables,
        doc_id=doc_id,
        trace=True,
        classification=job.classification,
        row_number=row.number,
        source_sha256=source_sha256,
        password=job.password,
        open_js_domain=job.open_js_domain,
        open_js_abort_on_failure=job.open_js_abort_on_failure,
    )
    return PlannedCopy(row_number=row.number, doc_id=doc_id, job=stamp_job, recipient=row.recipient)


def _ensure_texts_render_non_empty(
    stamps: Sequence[ResolvedStamp], variables: Mapping[str, str], row_number: int
) -> None:
    builtin_placeholders = dict.fromkeys(
        {*PAGE_VARIABLES, ROW_VARIABLE, DOC_ID_VARIABLE, DATE_VARIABLE, DATETIME_VARIABLE},
        _PLACEHOLDER_VALUE,
    )
    all_variables = {**builtin_placeholders, **variables}
    for stamp in stamps:
        if isinstance(stamp, ResolvedTextStamp):
            try:
                replace(stamp.spec, text=render_template(stamp.spec.text, all_variables))
            except UsageError as exc:
                raise UsageError(f"Linha de dados {row_number} do CSV: {exc}") from exc


def _ensure_unique(copy: PlannedCopy, seen_outputs: set[str], seen_doc_ids: set[str]) -> None:
    output_key = path_identity_key(copy.job.output_path)
    if output_key in seen_outputs:
        raise UsageError(
            f"Linha de dados {copy.row_number} do CSV gera um nome de arquivo repetido "
            f"(maiúsculas/minúsculas não diferenciam): '{copy.job.output_path.name}'. "
            "Inclua {row} ou {doc_id} no --filename."
        )
    if copy.doc_id in seen_doc_ids:
        raise ExecutionError(f"doc_id repetido gerado para a linha {copy.row_number}.")
    seen_outputs.add(output_key)
    seen_doc_ids.add(copy.doc_id)


def _protected_paths(job: BatchJob) -> set[str]:
    image_paths = [
        stamp.image_path for stamp in job.stamps if isinstance(stamp, ResolvedImageStamp)
    ]
    return {
        path_identity_key(path) for path in (job.input_path, *job.protected_paths, *image_paths)
    }


def _ensure_outputs_do_not_clobber_inputs(job: BatchJob, outputs: Sequence[Path]) -> None:
    protected = _protected_paths(job)
    manifest_key = path_identity_key(job.effective_manifest_path)
    if manifest_key in protected:
        raise UsageError("O manifesto não pode sobrescrever um arquivo de entrada.")
    protected.add(manifest_key)
    clobbered = sorted(path.name for path in outputs if path_identity_key(path) in protected)
    if clobbered:
        raise UsageError(
            f"Nome(s) de arquivo gerado(s) sobrescreveriam a entrada ou o manifesto: {clobbered}."
        )


def _ensure_outputs_are_not_directories(outputs: Sequence[Path]) -> None:
    """Um PDF nunca substitui uma pasta (nem seu conteúdo) que tenha o mesmo nome."""
    blocked = sorted(path.name for path in outputs if path.exists() and not path.is_file())
    if blocked:
        raise UsageError(
            f"Já existe algo que não é um arquivo com o nome de cópia(s) do lote: {blocked}."
        )


def _prepare_output_dir(output_dir: Path) -> list[Path]:
    # ensure_private_directory levanta UsageError (caminho que não é diretório)
    # e PathTraversalError: deixe-os passar, só OSError é falha de execução aqui
    try:
        return ensure_private_directory(output_dir)
    except OSError as exc:
        raise ExecutionError(
            f"Não foi possível preparar o diretório de saída: {output_dir.name}"
        ) from exc


@contextmanager
def _staging_directory(output_dir: Path) -> Iterator[Path]:
    """Diretório temporário privado (0o700) dentro de `output_dir`, sempre apagado.

    Fica no mesmo sistema de arquivos do destino para que `os.replace` seja
    atômico na publicação.
    """
    try:
        staging_dir = Path(tempfile.mkdtemp(prefix=_STAGING_PREFIX, dir=output_dir))
    except OSError as exc:
        raise ExecutionError(
            f"Não foi possível criar arquivos temporários em: {output_dir.name}"
        ) from exc
    try:
        yield staging_dir
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)


def _remove_if_empty(directory: Path) -> None:
    try:
        directory.rmdir()
    except OSError:
        logger.debug("Diretório não removido após falha: %s", directory.name)


def _generate_in_staging(
    copy: PlannedCopy, staging_dir: Path, environment: JobEnvironment | None
) -> _StagedCopy:
    staged_job = replace(copy.job, output_path=staging_dir / copy.job.output_path.name)
    return _StagedCopy(planned=copy, result=run_job(staged_job, environment))


@dataclass
class _Publication:
    """O que já foi publicado, para que a publicação possa ser desfeita."""

    published: list[Path] = field(default_factory=list)
    backups: list[tuple[Path, Path]] = field(default_factory=list)  # (destino, cópia antiga)


def _publish(job: BatchJob, staged: Sequence[_StagedCopy], staging_dir: Path) -> list[JobResult]:
    """Move as cópias para o destino e grava o manifesto; desfaz tudo se algo falhar.

    Arquivos pré-existentes no destino são guardados no staging antes de serem
    substituídos e restaurados no rollback. Qualquer interrupção (inclusive
    Ctrl+C) aciona o rollback.
    """
    manifest_text = _render_manifest(staged, job.recipients.columns)
    password_list_text: str | None = None
    if job.password_list_path is not None:
        password_list_text = render_password_list(
            [
                PasswordListRow(
                    doc_id=copy.result.doc_id,
                    output_name=copy.planned.job.output_path.name,
                    user_password=copy.planned.passwords.user,
                    owner_password=copy.planned.passwords.owner,
                )
                for copy in staged
            ]
        )
    backup_dir = staging_dir / _BACKUP_DIR_NAME
    backup_dir.mkdir()
    publication = _Publication()
    try:
        for index, copy in enumerate(staged):
            _publish_copy(copy, backup_dir / str(index), publication)
        write_private_text_atomically(job.effective_manifest_path, manifest_text)
        if password_list_text is not None and job.password_list_path is not None:
            write_private_text_atomically(job.password_list_path, password_list_text)
    except BaseException as exc:
        _roll_back(publication)
        if job.password_list_path is not None:
            job.password_list_path.unlink(missing_ok=True)
        if isinstance(exc, OSError):
            raise ExecutionError("Não foi possível publicar as cópias do lote.") from exc
        raise
    return [replace(copy.result, output_path=copy.planned.job.output_path) for copy in staged]


def _publish_copy(copy: _StagedCopy, backup_path: Path, publication: _Publication) -> None:
    final_path = copy.planned.job.output_path
    if final_path.is_file():
        os.replace(final_path, backup_path)
        publication.backups.append((final_path, backup_path))
    os.replace(copy.result.output_path, final_path)
    publication.published.append(final_path)


def _roll_back(publication: _Publication) -> None:
    for path in publication.published:
        path.unlink(missing_ok=True)
    for final_path, backup_path in publication.backups:
        try:
            os.replace(backup_path, final_path)
        except OSError:
            logger.warning("Não foi possível restaurar um arquivo anterior do lote.")


def _render_manifest(staged: Sequence[_StagedCopy], recipient_columns: Sequence[str]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=[*_MANIFEST_FIXED_COLUMNS, *recipient_columns])
    writer.writeheader()
    for copy in staged:
        writer.writerow(_manifest_row(copy, recipient_columns))
    return buffer.getvalue()


def _manifest_row(copy: _StagedCopy, recipient_columns: Sequence[str]) -> dict[str, str]:
    result = copy.result
    row = {
        ROW_VARIABLE: str(copy.planned.row_number),
        DOC_ID_VARIABLE: result.doc_id,
        _MANIFEST_OUTPUT_FILE: copy.planned.job.output_path.name,
        _MANIFEST_OUTPUT_SHA256: sha256_file(result.output_path),
        _MANIFEST_SOURCE_SHA256: result.source_sha256 or "",
        _MANIFEST_CREATED_AT: format_utc_timestamp(result.created_at),
        "protected": "true" if result.protected else "false",
        "open_js": "true" if result.open_js_domain else "false",
    }
    row.update({column: copy.planned.recipient[column] for column in recipient_columns})
    return {name: neutralize_formula(value) for name, value in row.items()}
