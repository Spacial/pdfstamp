"""Interface de linha de comando: parsing de argumentos e orquestração.

Este módulo não contém regra de negócio. Ele traduz argumentos em chamadas
para `pdfstamp.core` e converte exceções conhecidas em códigos de saída.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, TypedDict

import yaml

from pdfstamp.core.batch import (
    DEFAULT_FILENAME_TEMPLATE,
    DEFAULT_MANIFEST_NAME,
    DELIMITER_CHOICES,
    BatchJob,
    Delimiter,
    load_recipients,
    run_batch,
)
from pdfstamp.core.config import StampConfig, TextStampConfig, parse_stamp_config
from pdfstamp.core.job import JobResult, StampJob, run_job
from pdfstamp.core.metadata import parse_metadata_pairs
from pdfstamp.core.models import (
    MAX_REPETITIONS,
    FixedPosition,
    ImageStampSpec,
    Position,
    RandomPosition,
    ResolvedImageStamp,
    ResolvedStamp,
    ResolvedTextStamp,
    TextStampSpec,
)
from pdfstamp.core.open_js import normalize_beacon_domain
from pdfstamp.core.page_selection import parse_page_selection
from pdfstamp.core.passwords import (
    PasswordAssignment,
    PasswordContext,
    PasswordGenerator,
    PasswordListRow,
    load_password_settings,
    render_password_list,
    render_password_report,
)
from pdfstamp.core.presets import CLASSIFICATION_CHOICES, Classification
from pdfstamp.core.templating import parse_variable_pairs
from pdfstamp.errors import (
    EXIT_EXECUTION_ERROR,
    EXIT_INTERRUPTED,
    EXIT_SUCCESS,
    ExecutionError,
    PasswordConfigError,
    PdfStampError,
    UsageError,
)
from pdfstamp.logging_config import LOG_LEVEL_NAMES, configure_logging
from pdfstamp.security import (
    resolve_document_password,
    resolve_safe_path,
    warn_if_running_as_root,
    write_private_text_atomically,
)

logger = logging.getLogger(__name__)

_DEFAULT_MARGIN_POINTS = 36.0
_DEFAULT_FIXED_X = 36.0
_DEFAULT_FIXED_Y = 36.0
_DEFAULT_FONT_SIZE = 24.0
_DEFAULT_OPACITY = 0.5
_DEFAULT_IMAGE_OPACITY = 1.0
_DEFAULT_COLOR = "0.5,0.5,0.5"
_COLOR_CHANNEL_COUNT = 3
_MAX_CONFIG_FILE_SIZE_BYTES = 1_048_576  # 1 MiB; limita o custo de parsing/expansão de YAML


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pdfstamp", description="Aplica carimbos de texto ou imagem em arquivos PDF."
    )
    parser.add_argument(
        "--log-level",
        choices=LOG_LEVEL_NAMES,
        default=None,
        help="Nível de log (padrão: warning, ou PDFSTAMP_LOG_LEVEL).",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=None,
        help="Também grava logs neste arquivo (permissão 0o600).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)
    _add_text_subcommand(subparsers)
    _add_image_subcommand(subparsers)
    _add_combine_subcommand(subparsers)
    _add_batch_subcommand(subparsers)
    return parser


def _add_page_selection_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--pages",
        default="all",
        help="'all', lista ('1,3,5') ou intervalos ('1-3,7') de páginas (padrão: all).",
    )


def _add_position_arguments(parser: argparse.ArgumentParser) -> None:
    position_group = parser.add_mutually_exclusive_group()
    position_group.add_argument(
        "--random", action="store_true", help="Sorteia a posição a cada página estampada."
    )
    parser.add_argument(
        "--x", type=float, default=_DEFAULT_FIXED_X, help="Posição X fixa (pontos)."
    )
    parser.add_argument(
        "--y", type=float, default=_DEFAULT_FIXED_Y, help="Posição Y fixa (pontos)."
    )
    parser.add_argument(
        "--margin",
        type=float,
        default=_DEFAULT_MARGIN_POINTS,
        help="Margem em pontos para posição aleatória (padrão: 36).",
    )
    parser.add_argument("--seed", type=int, default=None, help="Semente para posição aleatória.")
    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help=(
            f"Estampas por página, cada uma numa posição sorteada (1-{MAX_REPETITIONS}; "
            "acima de 1 exige --random). Padrão: 1."
        ),
    )


def _add_password_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--password",
        default=None,
        help=(
            "Senha do PDF de entrada: literal, file:<caminho> ou env:<VAR>. Nunca aparece em logs."
        ),
    )


def _add_protect_arguments(parser: argparse.ArgumentParser) -> None:
    """Flags de saída protegida (T13): cifragem AES-256 com senhas próprias."""
    group = parser.add_argument_group("saída protegida")
    group.add_argument(
        "--protect",
        action="store_true",
        help=(
            "cifrar o PDF de saída em AES-256 com senha de abertura e, por padrão, também "
            "de administrador; as senhas geradas são listadas no final"
        ),
    )
    group.add_argument(
        "--protect-password",
        default=None,
        metavar="SENHA",
        help=(
            "senha de abertura da saída (implica --protect): literal, file:<caminho> ou "
            "env:<VAR>; ausente, aleatória por documento"
        ),
    )
    group.add_argument(
        "--owner-password",
        default=None,
        metavar="SENHA",
        help=(
            "senha de administrador da saída (implica --protect): literal, file:<caminho> ou "
            "env:<VAR>; ausente, aleatória"
        ),
    )
    group.add_argument(
        "--no-owner-password",
        action="store_true",
        help="não gerar senha de administrador (só a de abertura protege o arquivo)",
    )
    group.add_argument(
        "--password-config",
        default=None,
        metavar="YAML",
        help=(
            "listagens/padrões de senhas por posição (chaves `passwords`, `patterns`, "
            "`defaults`, `columns`); combine com --protect ou --set-variable {password}"
        ),
    )
    group.add_argument(
        "--password-list",
        default=None,
        metavar="CSV",
        help=(
            "publicar o relatório de senhas (destinatário, senhas, doc_id) como CSV; sem ele "
            "as senhas aparecem só no terminal"
        ),
    )
    group.add_argument(
        "--password-from-csv",
        default=None,
        metavar="COLUNAS",
        help=(
            "colunas do CSV de destinatários com senhas por posição, ex.: "
            "'{doc_id} {password}'; combina com --password-config"
        ),
    )


def _build_protect_options(args: argparse.Namespace) -> tuple[bool, str | None, str | None]:
    """Converte as flags de proteção em (protect, senha de abertura, senha de dono)."""
    user = getattr(args, "protect_password", None)
    owner = getattr(args, "owner_password", None)
    protect = bool(getattr(args, "protect", False) or user is not None or owner is not None)
    user_value = resolve_document_password(user) if user is not None else None
    owner_value = resolve_document_password(owner) if owner is not None else None
    if getattr(args, "no_owner_password", False):
        if owner is not None:
            raise PasswordConfigError("--no-owner-password e --owner-password se excluem")
        # string vazia = "sem dono", distinguível de None ("gerar uma")
        owner_value = ""
    return protect, user_value, owner_value


def _load_password_settings(args: argparse.Namespace) -> Mapping[str, Any] | None:
    raw = getattr(args, "password_config", None)
    if raw is None:
        return None
    path = resolve_safe_path(raw, Path.cwd())
    return load_password_settings(path)


def _add_metadata_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--metadata",
        action="append",
        default=[],
        metavar="CHAVE=VALOR",
        help=(
            "Metadado customizado de rastreabilidade (repetível). "
            "Ex.: --metadata AuditID=123 --metadata StampedBy=spacial. "
            "O valor aceita {variaveis}."
        ),
    )


def _add_variables_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--var",
        action="append",
        default=[],
        metavar="NOME=VALOR",
        help=(
            "Define uma variável usada como {NOME} no texto e nos metadados (repetível). "
            "Embutidas: {page}, {page_count}, {doc_id}, {date}, {datetime}. "
            "Use {{ e }} para chaves literais."
        ),
    )


def _add_traceability_arguments(parser: argparse.ArgumentParser) -> None:
    _add_metadata_argument(parser)
    _add_variables_argument(parser)
    parser.add_argument(
        "--doc-id",
        default=None,
        help="ID desta cópia (padrão: gerado aleatoriamente). Disponível como {doc_id}.",
    )
    parser.add_argument(
        "--trace",
        action="store_true",
        help=(
            "Grava metadados de rastreio: PdfStampDocID, PdfStampCreatedAt, "
            "PdfStampSourceSHA256 e PdfStampVersion."
        ),
    )
    _add_classification_argument(parser)


def _print_to_console(text: str) -> None:
    """Escreve no stdout, tolerando consoles sem suporte aos caracteres do texto.

    O código de saída continua 0: o trabalho foi feito. Um console Windows em
    cp1252, por exemplo, não representa todos os nomes e avisos com emojis;
    perder o resumo é aceitável, derrubar o processo com UnicodeEncodeError é
    pior (o arquivo já foi escrito).
    """
    try:
        print(text, flush=True)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "desconhecida"
        logger.warning("Console não suportou caracteres de saída (encoding=%s)", encoding)


def _add_open_js_arguments(parser: argparse.ArgumentParser) -> None:
    """Flags do baliza de abertura (T14): domínio do DNS na abertura + tolerância."""
    parser.add_argument(
        "--open-js",
        default=None,
        metavar="DOMINIO",
        help=(
            "injeta JavaScript que resolve o domínio via DNS quando o PDF é aberto; "
            "aceita o marcador {doc_id} como subdomínio, ex.: doc-{doc_id}.coletor.example.com"
        ),
    )
    parser.add_argument(
        "--open-js-strict",
        action="store_true",
        default=False,
        help=(
            "interromper (exit 1, sem gravar a saída) se a injeção do JavaScript falhar; "
            "sem esta flag a falha é apenas um aviso (padrão em lote: cópia segue sem o JS)"
        ),
    )


def _parse_open_js_domain(raw: str | None) -> str | None:
    """Valida o domínio do baliza de abertura cedo; domínio inválido é exit 2."""
    if raw is None:
        return None
    try:
        return normalize_beacon_domain(raw)
    except ValueError as exc:
        raise UsageError(f"domínio inválido para --open-js: {exc}") from exc


def _add_classification_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--classification",
        choices=CLASSIFICATION_CHOICES,
        default=None,
        help=(
            "Classificação TLP 2.0: aplica o rótulo (ex.: TLP:RED) no canto superior direito "
            "de todas as páginas e grava o metadado Classification."
        ),
    )


def _add_text_subcommand(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    text_parser = subparsers.add_parser("text", help="Aplica uma estampa de texto ao PDF.")
    text_parser.add_argument("--input", required=True, help="Caminho do PDF de entrada.")
    text_parser.add_argument("--output", required=True, help="Caminho do PDF de saída.")
    text_parser.add_argument(
        "--text", required=True, help="Texto a ser estampado (aceita {variaveis})."
    )
    _add_page_selection_argument(text_parser)
    _add_position_arguments(text_parser)

    text_parser.add_argument("--font-name", default="Helvetica", help="Fonte (padrão: Helvetica).")
    text_parser.add_argument(
        "--font-size", type=float, default=_DEFAULT_FONT_SIZE, help="Tamanho da fonte (padrão: 24)."
    )
    text_parser.add_argument(
        "--color", default=_DEFAULT_COLOR, help="Cor RGB 'r,g,b' entre 0.0 e 1.0 (padrão: cinza)."
    )
    text_parser.add_argument(
        "--background",
        default=None,
        help="Cor de fundo RGB 'r,g,b' (0.0-1.0) desenhada atrás do texto (padrão: sem fundo).",
    )
    text_parser.add_argument(
        "--opacity", type=float, default=_DEFAULT_OPACITY, help="Opacidade 0.0-1.0 (padrão: 0.5)."
    )
    text_parser.add_argument(
        "--rotation", type=float, default=0.0, help="Rotação em graus (padrão: 0)."
    )
    _add_traceability_arguments(text_parser)
    _add_password_argument(text_parser)
    _add_protect_arguments(text_parser)
    _add_open_js_arguments(text_parser)


def _add_image_subcommand(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    image_parser = subparsers.add_parser("image", help="Aplica uma estampa de imagem ao PDF.")
    image_parser.add_argument("--input", required=True, help="Caminho do PDF de entrada.")
    image_parser.add_argument("--output", required=True, help="Caminho do PDF de saída.")
    image_parser.add_argument("--image", required=True, help="Caminho da imagem (PNG, JPG ou SVG).")
    _add_page_selection_argument(image_parser)
    _add_position_arguments(image_parser)

    image_parser.add_argument(
        "--width", type=float, default=None, help="Largura em pontos (padrão: tamanho natural)."
    )
    image_parser.add_argument(
        "--height", type=float, default=None, help="Altura em pontos (padrão: tamanho natural)."
    )
    image_parser.add_argument(
        "--opacity",
        type=float,
        default=_DEFAULT_IMAGE_OPACITY,
        help="Opacidade 0.0-1.0 (padrão: 1.0).",
    )
    image_parser.add_argument(
        "--rotation", type=float, default=0.0, help="Rotação em graus (padrão: 0)."
    )
    _add_traceability_arguments(image_parser)
    _add_password_argument(image_parser)
    _add_protect_arguments(image_parser)
    _add_open_js_arguments(image_parser)


def _add_combine_subcommand(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    combine_parser = subparsers.add_parser(
        "combine", help="Aplica várias estampas de texto e/ou imagem, descritas em um arquivo YAML."
    )
    combine_parser.add_argument("--input", required=True, help="Caminho do PDF de entrada.")
    combine_parser.add_argument("--output", required=True, help="Caminho do PDF de saída.")
    combine_parser.add_argument(
        "--config", required=True, help="Caminho do arquivo YAML com a lista de estampas."
    )
    _add_traceability_arguments(combine_parser)
    _add_password_argument(combine_parser)
    _add_protect_arguments(combine_parser)
    _add_open_js_arguments(combine_parser)


def _add_batch_subcommand(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    batch_parser = subparsers.add_parser(
        "batch",
        help="Gera uma cópia estampada e rastreável por destinatário de um CSV.",
        description=(
            "Cada coluna do CSV vira uma variável ({nome}, {e_mail}…) para os textos do "
            "config, os metadados e o nome do arquivo. Cada cópia recebe um doc_id único, "
            "metadados de rastreio e uma linha no manifesto."
        ),
    )
    batch_parser.add_argument("--input", required=True, help="Caminho do PDF de entrada.")
    batch_parser.add_argument(
        "--recipients", required=True, help="CSV UTF-8 com cabeçalho, um destinatário por linha."
    )
    batch_parser.add_argument(
        "--config", required=True, help="YAML com as estampas (textos aceitam {variaveis})."
    )
    batch_parser.add_argument(
        "--output-dir", required=True, help="Diretório das cópias (criado com 0o700 se preciso)."
    )
    batch_parser.add_argument(
        "--filename",
        default=DEFAULT_FILENAME_TEMPLATE,
        help=(
            f"Template do nome de cada PDF (padrão: '{DEFAULT_FILENAME_TEMPLATE}'). "
            "Aceita colunas do CSV, --var, {row} e {doc_id}."
        ),
    )
    batch_parser.add_argument(
        "--manifest",
        default=None,
        help=f"Caminho do manifesto CSV (padrão: <output-dir>/{DEFAULT_MANIFEST_NAME}).",
    )
    batch_parser.add_argument(
        "--delimiter",
        choices=DELIMITER_CHOICES,
        default="auto",
        help="Delimitador do CSV (padrão: auto — detecta vírgula, ponto e vírgula ou tab).",
    )
    _add_metadata_argument(batch_parser)
    _add_variables_argument(batch_parser)
    _add_classification_argument(batch_parser)
    _add_password_argument(batch_parser)
    _add_protect_arguments(batch_parser)
    _add_open_js_arguments(batch_parser)


def _parse_color(raw: str) -> tuple[float, float, float]:
    parts = raw.split(",")
    if len(parts) != _COLOR_CHANNEL_COUNT:
        raise UsageError(f"Cor inválida: '{raw}'. Use o formato 'r,g,b'.")
    try:
        red, green, blue = (float(part) for part in parts)
    except ValueError as exc:
        raise UsageError(f"Cor inválida: '{raw}'. Use o formato 'r,g,b'.") from exc
    return (red, green, blue)


def _build_position(args: argparse.Namespace) -> Position:
    if args.random:
        return RandomPosition(margin=args.margin, seed=args.seed)
    return FixedPosition(x=args.x, y=args.y)


def _build_text_spec(args: argparse.Namespace) -> TextStampSpec:
    return TextStampSpec(
        text=args.text,
        pages=parse_page_selection(args.pages),
        position=_build_position(args),
        font_name=args.font_name,
        font_size=args.font_size,
        color=_parse_color(args.color),
        opacity=args.opacity,
        rotation_degrees=args.rotation,
        repetitions=args.count,
        background_color=_parse_color(args.background) if args.background else None,
    )


def _build_image_spec(args: argparse.Namespace) -> ImageStampSpec:
    return ImageStampSpec(
        pages=parse_page_selection(args.pages),
        position=_build_position(args),
        width=args.width,
        height=args.height,
        opacity=args.opacity,
        rotation_degrees=args.rotation,
        repetitions=args.count,
    )


def _resolve_io_paths(args: argparse.Namespace) -> tuple[Path, Path]:
    base_dir = Path.cwd()
    input_path = resolve_safe_path(args.input, base_dir)
    output_path = resolve_safe_path(args.output, base_dir)
    if not input_path.is_file():
        raise ExecutionError(f"Arquivo de entrada não encontrado: {args.input}")
    return input_path, output_path


def _resolve_named_path(raw_path: str, base_dir: Path, description: str) -> Path:
    resolved = resolve_safe_path(raw_path, base_dir)
    if not resolved.is_file():
        raise ExecutionError(f"{description} não encontrado: {raw_path}")
    return resolved


def _resolve_image_path(args: argparse.Namespace) -> Path:
    return _resolve_named_path(args.image, Path.cwd(), "Arquivo de imagem")


def _load_yaml_config(config_path: Path) -> Any:
    try:
        file_size = config_path.stat().st_size
    except OSError as exc:
        raise ExecutionError(f"Não foi possível ler o config: {config_path.name}") from exc
    if file_size > _MAX_CONFIG_FILE_SIZE_BYTES:
        raise UsageError(
            f"Config {config_path.name} excede o tamanho máximo permitido "
            f"({_MAX_CONFIG_FILE_SIZE_BYTES} bytes)."
        )

    try:
        raw_text = config_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ExecutionError(f"Não foi possível ler o config: {config_path.name}") from exc
    try:
        return yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        raise UsageError(f"Config YAML inválido em {config_path.name}: {exc}") from exc


def _resolve_stamp(stamp_config: StampConfig, base_dir: Path) -> ResolvedStamp:
    if isinstance(stamp_config, TextStampConfig):
        return ResolvedTextStamp(spec=stamp_config.spec)
    image_path = _resolve_named_path(stamp_config.image_path, base_dir, "Arquivo de imagem")
    return ResolvedImageStamp(spec=stamp_config.spec, image_path=image_path)


def _build_password(args: argparse.Namespace) -> str | None:
    raw = getattr(args, "password", None)
    if raw is None:
        return None
    return resolve_document_password(raw)


def _build_job(args: argparse.Namespace, stamps: Sequence[ResolvedStamp]) -> StampJob:
    input_path, output_path = _resolve_io_paths(args)
    return StampJob(
        input_path=input_path,
        output_path=output_path,
        stamps=tuple(stamps),
        metadata=parse_metadata_pairs(args.metadata),
        variables=parse_variable_pairs(args.var),
        doc_id=args.doc_id,
        trace=args.trace,
        classification=_parse_classification(args.classification),
        password=_build_password(args),
        **_job_protect_fields(args),
        open_js_domain=_parse_open_js_domain(args.open_js),
        open_js_abort_on_failure=args.open_js_strict,
    )


def _job_protect_fields(args: argparse.Namespace) -> ProtectFields:
    """Campos de proteção (T13) para StampJob; valores nunca vão para o log."""
    protect, user_value, owner_value = _build_protect_options(args)
    settings = _load_password_settings(args)
    # construir o gerador valida o YAML mesmo sem --protect (erro cedo, exit 2)
    generator = PasswordGenerator(settings)
    report: PasswordAssignment | None = None
    assignment: PasswordAssignment | None = None
    if protect:
        context = PasswordContext(seq=1, doc=Path(args.output).name)
        include_owner = not args.no_owner_password
        assignment = generator.assign(
            context,
            user=user_value,
            # None = o gerador decide; "" (--no-owner-password) vence o gerador
            owner=owner_value,
            include_owner=include_owner,
        )
        if not include_owner:
            # "--no-owner-password" vale também para a senha de dono do pool YAML
            assignment = PasswordAssignment(user=assignment.user, owner="")
        # o job sempre cifra com as senhas reais; o relatório no stdout omite
        # as vindas de flags — só o que o gerador sorteou é mostrado (D15/D16)
        report = assignment
        if user_value is not None or owner_value:
            report = PasswordAssignment(
                user="" if user_value is not None else report.user,
                owner="" if owner_value else report.owner,
            )
    return {
        "protect": protect,
        "user_password": assignment.user if assignment else "",
        "owner_password": assignment.owner if assignment else "",
        "password_report": report,
    }


def _parse_classification(raw: str | None) -> Classification | None:
    return Classification(raw) if raw is not None else None


def _execute_job(args: argparse.Namespace, job: StampJob) -> None:
    result = run_job(job)
    logger.info(
        "Concluído: %d aplicação(ões) de %d estampa(s) em %s (doc_id=%s)",
        result.stamped_count,
        len(job.stamps),
        result.output_path,
        result.doc_id,
    )
    _report_protected_output(args, result)
    _print_to_console(str(result.output_path))


class ProtectFields(TypedDict):
    """Campos de proteção passados por ``**`` para ``StampJob``."""

    protect: bool
    user_password: str
    owner_password: str
    password_report: PasswordAssignment | None


class BatchProtectFields(TypedDict):
    """Campos de proteção passados por ``**`` para ``BatchJob``."""

    protect: bool
    password_settings: Mapping[str, Any] | None
    password_columns: Mapping[str, str]
    include_owner: bool


def _password_rows(results: Sequence[JobResult]) -> list[PasswordListRow]:
    """Linhas de entrega (tabela/CSV) a partir de resultados protegidos."""
    return [
        PasswordListRow(
            doc_id=result.doc_id or "",
            output_name=result.output_path.name,
            user_password=result.password_report.user,
            owner_password=result.password_report.owner,
        )
        for result in results
        if result.protected and result.password_report
    ]


def _single_password_rows(args: argparse.Namespace, result: JobResult) -> list[PasswordListRow]:
    """Linhas de entrega de um job único, incluindo senhas dadas em flags.

    A tabela no stdout só mostra o que o gerador sorteou (``password_report``
    já vem mascarado); o CSV é o canal completo e usa as senhas reais do job,
    inclusive as fornecidas por ``--protect-password``/``--owner-password``.
    """
    rows = _password_rows([result])
    if rows and args.password_list:
        _, user_value, owner_value = _build_protect_options(args)
        rows = [
            PasswordListRow(
                doc_id=result.doc_id or "",
                output_name=result.output_path.name,
                user_password=user_value if user_value is not None else rows[0].user_password,
                owner_password=owner_value if owner_value else rows[0].owner_password,
            )
        ]
    return rows


def _report_protected_output(args: argparse.Namespace, result: JobResult) -> None:
    """Entrega as senhas novas: tabela no terminal e, se pedida, lista CSV.

    O log fica só com o booleano `protegido` (D16): os valores nunca vão para
    log, auditoria nem manifesto.
    """
    if not (result.protected and result.password_report):
        return
    _print_to_console(render_password_report(_password_rows([result])))
    if args.password_list:
        rows = _single_password_rows(args, result)
        path = resolve_safe_path(args.password_list, Path.cwd())
        write_private_text_atomically(path, render_password_list(rows))
        # o caminho do arquivo pode aparecer no log; os valores, só no conteúdo
        logger.info("Lista de senhas gravada em %s", path)
        _print_to_console(f"Lista de senhas gravada em {path}")


def _load_config_stamps(raw_config_path: str, base_dir: Path) -> list[ResolvedStamp]:
    config_path = _resolve_named_path(raw_config_path, base_dir, "Arquivo de config")
    stamp_configs = parse_stamp_config(_load_yaml_config(config_path))
    return [_resolve_stamp(stamp_config, base_dir) for stamp_config in stamp_configs]


def _build_batch_job(args: argparse.Namespace) -> BatchJob:
    base_dir = Path.cwd()
    delimiter: Delimiter = args.delimiter
    recipients_path = _resolve_named_path(args.recipients, base_dir, "CSV de destinatários")
    config_path = resolve_safe_path(args.config, base_dir)
    log_paths = [args.log_file] if args.log_file is not None else []
    output_dir = resolve_safe_path(args.output_dir, base_dir)
    manifest_path = resolve_safe_path(args.manifest, base_dir) if args.manifest else None
    protected = {recipients_path, config_path, *log_paths}
    password_list_path = None
    if args.password_list:
        password_list_path = resolve_safe_path(args.password_list, base_dir)
        protected.add(password_list_path)
    return BatchJob(
        input_path=_resolve_named_path(args.input, base_dir, "Arquivo de entrada"),
        recipients=load_recipients(recipients_path, delimiter),
        stamps=tuple(_load_config_stamps(args.config, base_dir)),
        output_dir=output_dir,
        filename_template=args.filename,
        manifest_path=manifest_path,
        metadata=parse_metadata_pairs(args.metadata),
        variables=parse_variable_pairs(args.var),
        classification=_parse_classification(args.classification),
        password=_build_password(args),
        **_batch_protect_fields(args),
        password_list_path=password_list_path,
        protected_paths=frozenset(protected),
        open_js_domain=_parse_open_js_domain(args.open_js),
        open_js_abort_on_failure=args.open_js_strict,
    )


def _batch_protect_fields(args: argparse.Namespace) -> BatchProtectFields:
    """Campos de proteção (T13) para BatchJob."""
    protect, _, _ = _build_protect_options(args)
    columns: Mapping[str, str] = {}
    if args.password_from_csv:
        columns = {
            key.strip(): value.strip()
            for key, value in (
                pair.split("=", 1) if "=" in pair else (pair, pair)
                for pair in args.password_from_csv
            )
        }
    return {
        "protect": protect,
        "password_settings": _load_password_settings(args),
        "password_columns": columns,
        "include_owner": not getattr(args, "no_owner_password", False),
    }


def _print_output_path(result: JobResult) -> None:
    _print_to_console(str(result.output_path))


def _run_batch_command(args: argparse.Namespace) -> None:
    job = _build_batch_job(args)
    results = run_batch(job, on_copy=_print_output_path)
    _report_batch_passwords(job, results)
    logger.info(
        "Lote concluído: %d cópia(s); manifesto em %s", len(results), job.effective_manifest_path
    )


def _report_batch_passwords(job: BatchJob, results: Sequence[JobResult]) -> None:
    """Imprime a tabela de senhas do lote; o CSV já foi gravado na publicação."""
    rows = [
        PasswordListRow(
            doc_id=result.doc_id or "",
            output_name=result.output_path.name,
            user_password=result.password_report.user,
            owner_password=result.password_report.owner,
        )
        for result in results
        if result.protected and result.password_report
    ]
    if rows:
        _print_to_console(render_password_report(rows))
    if job.password_list_path is not None and rows:
        # vai para o stdout (nao para o log): e o canal de entrega das senhas
        _print_to_console(f"Lista de senhas gravada em {job.password_list_path}")


def _run_text_command(args: argparse.Namespace) -> None:
    stamp = ResolvedTextStamp(spec=_build_text_spec(args))
    _execute_job(args, _build_job(args, [stamp]))


def _run_image_command(args: argparse.Namespace) -> None:
    stamp = ResolvedImageStamp(spec=_build_image_spec(args), image_path=_resolve_image_path(args))
    _execute_job(args, _build_job(args, [stamp]))


def _run_combine_command(args: argparse.Namespace) -> None:
    _execute_job(args, _build_job(args, _load_config_stamps(args.config, Path.cwd())))


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    # configure_logging abre o --log-file: uma falha aqui aconteceria antes do
    # try abaixo e mostraria um traceback cru em vez de "Erro: ..." (regra de
    # CLAUDE.md: nenhum traceback em operação normal)
    try:
        configure_logging(args.log_level, args.log_file)
    except OSError as exc:
        print(
            f"Erro: não foi possível usar o arquivo de log {args.log_file}: {exc}",
            file=sys.stderr,
        )
        return EXIT_EXECUTION_ERROR
    warn_if_running_as_root()

    try:
        if args.command == "text":
            _run_text_command(args)
        elif args.command == "image":
            _run_image_command(args)
        elif args.command == "combine":
            _run_combine_command(args)
        elif args.command == "batch":
            _run_batch_command(args)
        return EXIT_SUCCESS
    except PdfStampError as exc:
        logger.debug("Falha tratada ao executar comando '%s'", args.command, exc_info=True)
        print(f"Erro: {exc}", file=sys.stderr)
        return exc.exit_code
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
    except UnicodeEncodeError as exc:
        # caminho de saída excepcional: a impressão interna já trata o caso,
        # isto é a última linha de defesa para UTF-16-surrogates etc.
        encoding = getattr(sys.stdout, "encoding", None) or "desconhecida"
        logger.warning("Console não suportou caracteres de saída (encoding=%s): %s", encoding, exc)
        return EXIT_SUCCESS
    except Exception as exc:  # conversão final: qualquer falha vira código de saída 1
        logger.debug("Erro inesperado ao executar comando '%s'", args.command, exc_info=True)
        print(f"Erro inesperado: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
