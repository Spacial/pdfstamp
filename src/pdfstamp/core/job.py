"""Execução de uma estampagem completa: variáveis embutidas e rastreabilidade.

`stamp_multi` sabe aplicar estampas; este módulo decide *o que* acompanha cada
cópia gerada — o `doc_id`, as variáveis `{doc_id}`/`{date}`/`{datetime}` e,
com `trace`, os metadados que permitem descobrir de qual cópia um documento
vazado saiu (ver docs/handoff/DECISIONS.md, D03 e D05).
"""

from __future__ import annotations

import hashlib
import logging
import random
import re
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from pdfstamp import __version__
from pdfstamp.core.metadata import GENERATED_KEY_PREFIX
from pdfstamp.core.models import ResolvedStamp
from pdfstamp.core.open_js import embed_open_js_in_file
from pdfstamp.core.passwords import PasswordAssignment
from pdfstamp.core.pdf_processor import StampOptions, stamp_multi
from pdfstamp.core.presets import Classification, classification_metadata, classification_stamp
from pdfstamp.core.templating import (
    DATE_VARIABLE,
    DATETIME_VARIABLE,
    DOC_ID_VARIABLE,
    RESERVED_VARIABLES,
    ROW_VARIABLE,
)
from pdfstamp.errors import ExecutionError, UsageError
from pdfstamp.security import refers_to_same_file

logger = logging.getLogger(__name__)

TRACE_DOC_ID_KEY = f"{GENERATED_KEY_PREFIX}DocID"
TRACE_CREATED_AT_KEY = f"{GENERATED_KEY_PREFIX}CreatedAt"
TRACE_SOURCE_SHA256_KEY = f"{GENERATED_KEY_PREFIX}SourceSHA256"
TRACE_VERSION_KEY = f"{GENERATED_KEY_PREFIX}Version"

_DOC_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_HASH_CHUNK_SIZE_BYTES = 1_048_576
_UTC_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def _local_now() -> datetime:
    return datetime.now().astimezone()


def _random_doc_id() -> str:
    return uuid.uuid4().hex


@dataclass(frozen=True)
class JobEnvironment:
    """Fontes de não determinismo de uma execução, injetáveis em testes."""

    clock: Callable[[], datetime] = _local_now
    new_doc_id: Callable[[], str] = _random_doc_id
    rng: random.Random | None = None


@dataclass(frozen=True)
class StampJob:
    """Tudo o que define a geração de *uma* cópia estampada."""

    input_path: Path
    output_path: Path
    stamps: tuple[ResolvedStamp, ...]
    metadata: Mapping[str, str] = field(default_factory=dict)
    variables: Mapping[str, str] = field(default_factory=dict)
    doc_id: str | None = None
    trace: bool = False
    classification: Classification | None = None
    row_number: int | None = None  # só no lote: exposto como {row}
    source_sha256: str | None = None  # pré-calculado pelo lote para não reler a entrada
    password: str | None = None  # senha do PDF de entrada resolvida na camada CLI (T12)
    protect: bool = False  # cifra a saída (T13)
    user_password: str | None = None  # senha de abertura resolvida na camada CLI (T13)
    owner_password: str | None = None  # senha de dono resolvida na camada CLI (T13)
    password_report: PasswordAssignment | None = None  # senhas sorteadas para esta cópia (T13)
    # Beacon de abertura (T14): domínio com o token {doc_id} já validado.
    open_js_domain: str | None = None
    open_js_abort_on_failure: bool = False

    def __post_init__(self) -> None:
        if refers_to_same_file(self.input_path, self.output_path):
            raise UsageError("O arquivo de saída não pode ser o próprio arquivo de entrada.")
        if self.doc_id is not None:
            validate_doc_id(self.doc_id)
        reserved_in_use = sorted(RESERVED_VARIABLES.intersection(self.variables))
        if reserved_in_use:
            raise UsageError(
                f"Variável(is) reservada(s) não podem ser definidas: {reserved_in_use}."
            )


@dataclass(frozen=True)
class JobResult:
    """Resultado de `run_job`, com o necessário para auditoria posterior."""

    output_path: Path
    doc_id: str
    stamped_count: int
    created_at: datetime
    source_sha256: str | None
    protected: bool = False  # a saída foi cifrada (T13; auditoria guarda só o booleano)
    password_report: PasswordAssignment | None = None  # valores entregues ao operador
    # T14: domínio expandido do beacon embutido; None = sem beacon nesta cópia
    open_js_domain: str | None = None


def run_job(job: StampJob, environment: JobEnvironment | None = None) -> JobResult:
    """Gera a cópia descrita por `job` e retorna seus dados de rastreio."""
    env = environment if environment is not None else JobEnvironment()
    doc_id = job.doc_id if job.doc_id is not None else validate_doc_id(env.new_doc_id())
    created_at = env.clock()
    source_sha256 = (job.source_sha256 or sha256_file(job.input_path)) if job.trace else None

    stamps = job.stamps
    metadata = dict(job.metadata)
    if job.classification is not None:
        # O rótulo vai por último para ficar por cima das demais estampas.
        stamps = (*stamps, classification_stamp(job.classification))
        _merge_without_collision(metadata, classification_metadata(job.classification))
    if source_sha256 is not None:
        _merge_without_collision(metadata, _trace_metadata(doc_id, created_at, source_sha256))

    # o job traz as senhas reais (resolvidas na camada CLI); o relatório é só
    # para o operador e pode omitir valores vindos de flags (D16)
    user_password = job.user_password or ""
    owner_password = job.owner_password or ""
    protect = job.protect or bool(user_password or owner_password)
    if protect and not user_password and owner_password:
        # só a senha de dono explícita: ela abre o documento também
        user_password = owner_password
    if protect and not user_password:
        raise UsageError("proteção de saída pedida sem senha de abertura")
    report = job.password_report
    options = StampOptions(
        rng=env.rng,
        metadata=metadata,
        variables={**job.variables, **_builtin_variables(job, doc_id, created_at)},
        password=job.password,
        protect=protect,
        user_password=user_password or None,
        owner_password=owner_password or None,
    )
    stamped_count = stamp_multi(job.input_path, job.output_path, stamps, options)
    open_js_domain = _embed_open_js(job, env, doc_id)
    return JobResult(
        output_path=job.output_path,
        doc_id=doc_id,
        stamped_count=stamped_count,
        created_at=created_at,
        source_sha256=source_sha256,
        protected=protect,
        password_report=report,
        open_js_domain=open_js_domain,
    )


def _embed_open_js(job: StampJob, env: JobEnvironment, doc_id: str) -> str | None:
    """Injeta o beacon de abertura (T14) no arquivo já escrito.

    ``open_js_abort_on_failure``: propagar falha (exit 1; no lote isso
    derruba o lote inteiro — o staging impede publicar o resto). Sem ela,
    a falha só desativa o beacon naquela cópia, que fica registrada no
    resultado como ``open_js_domain=None``.
    """
    if job.open_js_domain is None:
        return None
    try:
        return embed_open_js_in_file(job.output_path, job.open_js_domain, doc_id, env.rng)
    except ExecutionError:
        if job.open_js_abort_on_failure:
            raise
        logger.warning("Beacon de abertura desativado nesta cópia: falha ao embutir JavaScript.")
        return None


def validate_doc_id(raw: str) -> str:
    """Valida um `doc_id`: seguro para nomes de arquivo, metadados e texto."""
    if not _DOC_ID_PATTERN.fullmatch(raw):
        raise UsageError(
            f"doc_id inválido: '{raw}'. Use letras, dígitos, '.', '_' ou '-', "
            "começando com letra ou dígito (máx. 64 caracteres)."
        )
    return raw


def sha256_file(path: Path) -> str:
    """Calcula o SHA-256 de `path` em blocos, sem carregar o arquivo inteiro."""
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            while chunk := handle.read(_HASH_CHUNK_SIZE_BYTES):
                digest.update(chunk)
    except OSError as exc:
        raise ExecutionError(f"Não foi possível ler o arquivo: {path.name}") from exc
    return digest.hexdigest()


def format_utc_timestamp(moment: datetime) -> str:
    """Formata `moment` em UTC ISO 8601 com sufixo `Z` (ex.: 2026-01-31T12:00:00Z)."""
    return moment.astimezone(UTC).strftime(_UTC_TIMESTAMP_FORMAT)


def _builtin_variables(job: StampJob, doc_id: str, created_at: datetime) -> dict[str, str]:
    variables = {
        DOC_ID_VARIABLE: doc_id,
        DATE_VARIABLE: created_at.date().isoformat(),
        DATETIME_VARIABLE: created_at.isoformat(timespec="seconds"),
    }
    if job.row_number is not None:
        variables[ROW_VARIABLE] = str(job.row_number)
    return variables


def _trace_metadata(doc_id: str, created_at: datetime, source_sha256: str) -> dict[str, str]:
    return {
        TRACE_DOC_ID_KEY: doc_id,
        TRACE_CREATED_AT_KEY: format_utc_timestamp(created_at),
        TRACE_SOURCE_SHA256_KEY: source_sha256,
        TRACE_VERSION_KEY: __version__,
    }


def _merge_without_collision(target: dict[str, str], extra: Mapping[str, str]) -> None:
    collisions = sorted(target.keys() & extra.keys())
    if collisions:
        raise UsageError(
            f"Metadado(s) {collisions} são gerados automaticamente e não podem ser "
            "informados com --metadata."
        )
    target.update(extra)
