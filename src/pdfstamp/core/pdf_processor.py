"""Orquestração pura da estampagem de PDFs: lê, estampa páginas, escreve."""

from __future__ import annotations

import io
import logging
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

import pikepdf
from pypdf import PageObject, PdfReader, PdfWriter, Transformation
from pypdf.errors import DependencyError, PdfReadError

from pdfstamp.core.geometry import OverlayTarget, Placement, resolve_positions, rotated_bounds
from pdfstamp.core.image_stamp import (
    ValidatedImage,
    detect_and_validate_image,
    measure_image,
    render_image_overlay,
)
from pdfstamp.core.metadata import (
    apply_metadata,
    ensure_metadata_templates_are_known,
    render_metadata,
)
from pdfstamp.core.models import (
    FixedPosition,
    ImageStampSpec,
    ResolvedImageStamp,
    ResolvedStamp,
    ResolvedTextStamp,
    TextStampSpec,
)
from pdfstamp.core.page_selection import resolve_pages
from pdfstamp.core.templating import (
    PAGE_COUNT_VARIABLE,
    PAGE_NUMBER_VARIABLE,
    PAGE_VARIABLES,
    ensure_known_placeholders,
    render_template,
)
from pdfstamp.core.text_stamp import baseline_origin, measure_text_box, render_text_overlay
from pdfstamp.errors import (
    ExecutionError,
    InvalidPdfError,
    PasswordRequiredError,
    RequiresDependencyError,
    UsageError,
)
from pdfstamp.security import write_private_file_atomically

logger = logging.getLogger(__name__)

_FULL_TURN_DEGREES = 360
_QUARTER_TURN = 90


@dataclass(frozen=True)
class StampOptions:
    """Opções de uma execução de `stamp_multi` que não são estampas.

    Agrupadas num objeto para que novas opções não inflem a assinatura das
    funções de estampagem (ver docs/handoff/DECISIONS.md, D01).
    """

    rng: random.Random | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)
    variables: Mapping[str, str] = field(default_factory=dict)
    password: str | None = None
    """Senha do PDF de entrada (T12). None = sem senha: um PDF protegido é
    rejeitado com PasswordRequiredError."""

    protect: bool = False
    """Protege o PDF de SAÍDA (T13) com as senhas abaixo via pypdf."""

    user_password: str | None = None
    """Senha de abertura do documento gerado (T13). Obrigatória quando
    `protect` é True; vem do gerador de senhas, nunca de log."""

    owner_password: str | None = None
    """Senha de dono do documento gerado (T13). None faz o pypdf derivar uma
    do user_password — o pipeline T13 sempre preenche as duas."""


# T13: única suportada hoje — AES-256 (PDF 2.0, R=6)
_ENCRYPTION_ALGORITHM = "AES-256"
_AES_DEPENDENCY_MESSAGE = (
    "A criptografia AES-256 exige o pacote 'cryptography'. "
    "Instale-o (pip install cryptography) ou rode sem --protect."
)


def stamp_text(
    input_path: Path,
    output_path: Path,
    spec: TextStampSpec,
    rng: random.Random | None = None,
    metadata: dict[str, str] | None = None,
    options: StampOptions | None = None,
) -> int:
    """Aplica `spec` às páginas selecionadas de `input_path`, gerando `output_path`.

    Retorna o número de páginas efetivamente estampadas. `rng` pode ser
    injetado para posicionamento aleatório determinístico em testes.
    `metadata`, se informado, é mesclado aos metadados do PDF de saída.
    `options`, se informado (T12), traz a senha de descriptografia entre
    outras opções; `rng`/`metadata` explícitos têm precedência.
    """
    base = options or StampOptions()
    effective = replace(
        base,
        rng=rng if rng is not None else base.rng,
        metadata=dict(metadata) if metadata is not None else dict(base.metadata),
    )
    return stamp_multi(input_path, output_path, [ResolvedTextStamp(spec=spec)], effective)


def stamp_image(
    input_path: Path,
    output_path: Path,
    image_path: Path,
    spec: ImageStampSpec,
    rng: random.Random | None = None,
    metadata: dict[str, str] | None = None,
    options: StampOptions | None = None,
) -> int:
    """Aplica uma estampa de imagem (`image_path`) às páginas selecionadas.

    Retorna o número de páginas efetivamente estampadas. `rng` pode ser
    injetado para posicionamento aleatório determinístico em testes.
    `metadata`, se informado, é mesclado aos metadados do PDF de saída.
    `options`, se informado (T12), traz a senha de descriptografia entre
    outras opções; `rng`/`metadata` explícitos têm precedência.
    """
    stamp = ResolvedImageStamp(spec=spec, image_path=image_path)
    base = options or StampOptions()
    effective = replace(
        base,
        rng=rng if rng is not None else base.rng,
        metadata=dict(metadata) if metadata is not None else dict(base.metadata),
    )
    return stamp_multi(input_path, output_path, [stamp], effective)


def stamp_multi(
    input_path: Path,
    output_path: Path,
    stamps: Sequence[ResolvedStamp],
    options: StampOptions | None = None,
) -> int:
    """Aplica uma ou mais estampas (texto e/ou imagem) em uma única passada.

    Cada estampa tem sua própria seleção de páginas e seu próprio tipo de
    posição (fixa ou aleatória); todas são mescladas no mesmo documento de
    saída. Retorna o total de aplicações (soma de páginas estampadas por
    estampa). `options.rng` pode ser injetado para posicionamento aleatório
    determinístico em testes; `options.metadata` é mesclado aos metadados
    existentes do PDF (rastreabilidade).

    Textos e valores de metadados são templates (`{variavel}`); todos são
    validados contra `options.variables` antes de qualquer leitura ou escrita.
    """
    if not stamps:
        raise UsageError("Nenhuma estampa foi informada.")
    effective_options = options if options is not None else StampOptions()
    validate_templates(stamps, effective_options)

    reader = _read_pdf(input_path, effective_options.password)
    writer = PdfWriter(clone_from=reader)
    total_page_applications = 0

    for stamp in stamps:
        target_indices = resolve_pages(stamp.spec.pages, len(reader.pages))
        logger.info(
            "Aplicando estampa de %s a %d de %d página(s) de %s",
            "imagem" if isinstance(stamp, ResolvedImageStamp) else "texto",
            len(target_indices),
            len(reader.pages),
            input_path,
        )
        if isinstance(stamp, ResolvedTextStamp):
            _apply_text_stamp(writer, stamp, target_indices, effective_options)
        else:
            _apply_image_stamp(writer, stamp, target_indices, effective_options.rng)
        total_page_applications += len(target_indices)

    if effective_options.metadata:
        apply_metadata(
            writer, render_metadata(effective_options.metadata, effective_options.variables)
        )

    _write_pdf(writer, output_path, effective_options)
    return total_page_applications


def validate_templates(stamps: Sequence[ResolvedStamp], options: StampOptions) -> None:
    """Falha com `UsageError` se algum texto ou metadado usa variável indisponível.

    Pública para que o processamento em lote valide tudo antes da primeira
    gravação; os *valores* de `options.variables` são irrelevantes aqui.
    """
    text_variables = options.variables.keys() | PAGE_VARIABLES
    for position, stamp in enumerate(stamps, start=1):
        if isinstance(stamp, ResolvedTextStamp):
            ensure_known_placeholders(
                stamp.spec.text, text_variables, f"texto da estampa #{position}"
            )
    ensure_metadata_templates_are_known(options.metadata, options.variables)


def _page_variables(
    variables: Mapping[str, str], page_index: int, page_count: int
) -> dict[str, str]:
    return {
        **variables,
        PAGE_NUMBER_VARIABLE: str(page_index + 1),
        PAGE_COUNT_VARIABLE: str(page_count),
    }


@dataclass(frozen=True)
class _PageFrame:
    """Área visível de uma página e como levá-la ao espaço do PDF (D14).

    Estampas são posicionadas no espaço **visível**: origem no canto inferior
    esquerdo do que o leitor vê, já considerando `/Rotate`. `to_page` converte
    esse espaço para o espaço do usuário da página (CropBox + rotação), sem
    modificar a página — assim links, formulários e comentários (`/Annots`)
    continuam onde estavam.
    """

    size: tuple[float, float]
    to_page: Transformation


def _page_frame(page: PageObject) -> _PageFrame:
    visible = page.cropbox
    left, bottom = float(visible.left), float(visible.bottom)
    width, height = float(visible.width), float(visible.height)
    rotation = page.rotation % _FULL_TURN_DEGREES
    # Para cada /Rotate (sentido horário), a rotação anti-horária que desfaz o giro
    # do leitor e o canto do CropBox onde a origem visível cai.
    if rotation == _QUARTER_TURN:
        return _PageFrame((height, width), _rotated(_QUARTER_TURN, (left + width, bottom)))
    if rotation == 2 * _QUARTER_TURN:
        return _PageFrame(
            (width, height), _rotated(2 * _QUARTER_TURN, (left + width, bottom + height))
        )
    if rotation == 3 * _QUARTER_TURN:
        return _PageFrame((height, width), _rotated(3 * _QUARTER_TURN, (left, bottom + height)))
    return _PageFrame((width, height), Transformation().translate(left, bottom))


def _rotated(degrees: int, origin: tuple[float, float]) -> Transformation:
    tx, ty = origin
    return Transformation().rotate(degrees).translate(tx, ty)


def _merge_overlay(page: PageObject, overlay_bytes: bytes, frame: _PageFrame) -> None:
    overlay_page = PdfReader(io.BytesIO(overlay_bytes)).pages[0]
    page.merge_transformed_page(overlay_page, frame.to_page)


def _apply_text_stamp(
    writer: PdfWriter,
    stamp: ResolvedTextStamp,
    target_indices: Sequence[int],
    options: StampOptions,
) -> None:
    page_count = len(writer.pages)
    for index in target_indices:
        page = writer.pages[index]
        frame = _page_frame(page)
        page_variables = _page_variables(options.variables, index, page_count)
        spec = replace(stamp.spec, text=render_template(stamp.spec.text, page_variables))
        positions = _text_positions(spec, frame.size, options.rng)
        overlay_bytes = render_text_overlay(spec, OverlayTarget(frame.size, positions))
        _merge_overlay(page, overlay_bytes, frame)


def _apply_image_stamp(
    writer: PdfWriter,
    stamp: ResolvedImageStamp,
    target_indices: Sequence[int],
    rng: random.Random | None,
) -> None:
    image = ValidatedImage(stamp.image_path, detect_and_validate_image(stamp.image_path))
    box_size = rotated_bounds(measure_image(image, stamp.spec), stamp.spec.rotation_degrees)
    for index in target_indices:
        page = writer.pages[index]
        frame = _page_frame(page)
        placement = Placement(
            position=stamp.spec.position,
            page_size=frame.size,
            box_size=box_size,
            repetitions=stamp.spec.repetitions,
        )
        positions = resolve_positions(placement, rng)
        overlay_bytes = render_image_overlay(
            image, stamp.spec, OverlayTarget(frame.size, positions)
        )
        _merge_overlay(page, overlay_bytes, frame)


def _text_positions(
    spec: TextStampSpec, page_size: tuple[float, float], rng: random.Random | None
) -> list[tuple[float, float]]:
    placement = Placement(
        position=spec.position,
        page_size=page_size,
        box_size=rotated_bounds(measure_text_box(spec), spec.rotation_degrees),
        repetitions=spec.repetitions,
    )
    positions = resolve_positions(placement, rng)
    if isinstance(spec.position, FixedPosition):
        return positions
    return [baseline_origin(spec, center) for center in positions]


def _read_pdf(input_path: Path, password: str | None = None) -> PdfReader:
    try:
        data = input_path.read_bytes()
    except OSError as exc:
        raise InvalidPdfError(f"Não foi possível ler o PDF de entrada: {input_path.name}") from exc
    return _open_pdf_bytes(data, input_path, password)


def _open_pdf_bytes(data: bytes, input_path: Path, password: str | None = None) -> PdfReader:
    """Abre bytes de PDF (decifrando se preciso) e devolve um PdfReader em claro.

    Compartilhado entre o PDF de entrada principal e PDFs usados como imagem
    (T12): mesmo tratamento de senha e mesmas mensagens.
    """
    if b"/Encrypt" in data:
        # T12: a pipeline pypdf não decifra sem provedor criptográfico extra,
        # então o pikepdf devolve os bytes em claro antes do clone. A saída
        # estampada sai sem criptografia (mesma decisão do protótipo old/).
        data = _decrypt_pdf_bytes(data, input_path.name, password)
    return _open_plain_pdf(data, input_path)


def _open_plain_pdf(data: bytes, input_path: Path) -> PdfReader:
    """Valida bytes já em claro: abre, rejeita cifrados restantes e sem páginas."""
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
    except (PdfReadError, ValueError, OSError) as exc:
        raise InvalidPdfError(f"Não foi possível ler o PDF de entrada: {input_path.name}") from exc
    if reader.is_encrypted:
        # criptografias que o detector de marcador não pega (ex.: alguns R=5):
        # mesma classe de erro de senha, mensagem só com o nome do arquivo
        raise PasswordRequiredError(
            f"O PDF de entrada está protegido por senha: {input_path.name}. "
            "Forneça --password para estampá-lo."
        )
    if len(reader.pages) == 0:
        raise InvalidPdfError(f"O PDF de entrada não possui páginas: {input_path.name}")
    return reader


def _decrypt_pdf_bytes(data: bytes, name: str, password: str | None) -> bytes:
    """Decifra um PDF protegido e devolve os bytes em claro (sem criptografia).

    O pikepdf não distingue senha ausente de senha errada: quem decide a
    mensagem é a presença ou não da senha resolvida na camada de segurança.
    Nem a senha nem o caminho completo jamais aparecem na mensagem ou no log.
    """
    try:
        pdf = pikepdf.open(io.BytesIO(data), password=password or "")
    except pikepdf.PasswordError as exc:
        if password is None:
            raise PasswordRequiredError(
                f"O PDF de entrada está protegido por senha: {name}. "
                "Use --password para informá-la."
            ) from exc
        raise PasswordRequiredError(f"A senha informada não abre o PDF de entrada: {name}") from exc
    except pikepdf.PikepdfError as exc:
        raise InvalidPdfError(f"Não foi possível ler o PDF de entrada: {name}") from exc
    with pdf:
        buffer = io.BytesIO()
        try:
            pdf.save(buffer)
        except pikepdf.PikepdfError as exc:
            raise InvalidPdfError(f"Não foi possível ler o PDF de entrada: {name}") from exc
        return buffer.getvalue()


def _write_pdf(writer: PdfWriter, output_path: Path, options: StampOptions) -> None:
    """Grava `writer` em `output_path`, aplicando a proteção T13 quando pedida.

    Com `options.protect`, o documento é serializado, reaberto por um writer
    novo e cifrado (AES-256) com as senhas geradas antes da gravação
    atômica. O pypdf não relê o AES que ele mesmo escreve, então a
    verificação de que as senhas abrem o documento fica a cargo do pikepdf,
    quando instalado. Senhas jamais aparecem em logs.
    """
    if options.protect:
        if options.user_password is None:
            raise ExecutionError("proteção de saída pedida sem senha de usuário (bug interno)")
        buffer = io.BytesIO()
        writer.write(buffer)
        buffer.seek(0)
        protected = PdfWriter()
        protected.append(buffer)
        try:
            protected.encrypt(
                user_password=options.user_password,
                owner_password=options.owner_password or options.user_password,
                algorithm=_ENCRYPTION_ALGORITHM,
            )
        except DependencyError as exc:
            raise RequiresDependencyError(_AES_DEPENDENCY_MESSAGE) from exc
        writer = protected
    try:
        write_private_file_atomically(output_path, writer.write)
    except OSError as exc:
        raise ExecutionError(f"Não foi possível gravar o PDF de saída: {output_path.name}") from exc
