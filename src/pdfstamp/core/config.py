"""Parsing e validação de arquivos de configuração de estampas combinadas.

O arquivo (YAML) já deve ter sido carregado com `yaml.safe_load` pela camada
de CLI — este módulo só valida a estrutura resultante (dicts/listas/valores
primitivos) e a converte em specs do núcleo. Nenhuma leitura de arquivo ou
parsing de YAML acontece aqui.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pdfstamp.core.models import (
    RGB,
    AnchoredPosition,
    FixedPosition,
    ImageStampSpec,
    PageSelection,
    Position,
    RandomPosition,
    TextStampSpec,
    parse_anchor,
)
from pdfstamp.core.page_selection import parse_page_selection
from pdfstamp.errors import UsageError

_DEFAULT_MARGIN_POINTS = 36.0
_DEFAULT_FIXED_X = 36.0
_DEFAULT_FIXED_Y = 36.0
_COLOR_CHANNEL_COUNT = 3
_DEFAULT_TEXT_OPACITY = 0.5
_DEFAULT_IMAGE_OPACITY = 1.0
_DEFAULT_FONT_SIZE = 24.0
_DEFAULT_COLOR = (0.5, 0.5, 0.5)


@dataclass(frozen=True)
class TextStampConfig:
    """Uma estampa de texto lida do config, já validada."""

    spec: TextStampSpec


@dataclass(frozen=True)
class ImageStampConfig:
    """Uma estampa de imagem lida do config, já validada.

    `image_path` ainda é o caminho bruto (relativo) do config: a resolução
    segura (`security.resolve_safe_path`) acontece na camada de CLI, assim
    como para `--input`/`--output`/`--image`.
    """

    image_path: str
    spec: ImageStampSpec


StampConfig = TextStampConfig | ImageStampConfig


def parse_stamp_config(raw: Any) -> list[StampConfig]:
    """Converte o objeto já carregado (via `yaml.safe_load`) em estampas.

    Levanta `UsageError` com uma mensagem clara para qualquer problema
    estrutural: chave ausente, tipo errado, valor fora do domínio esperado.
    """
    config_dict = _require_dict(raw, "config")
    stamps_raw = _require_list(config_dict.get("stamps"), "stamps")
    if not stamps_raw:
        raise UsageError("O config não define nenhuma estampa em 'stamps'.")

    return [_parse_stamp_item(item, index) for index, item in enumerate(stamps_raw)]


def _parse_stamp_item(item: Any, index: int) -> StampConfig:
    item_dict = _require_dict(item, f"stamps[{index}]")
    stamp_type = item_dict.get("type")
    if stamp_type == "text":
        return _build_text_config(item_dict, index)
    if stamp_type == "image":
        return _build_image_config(item_dict, index)
    raise UsageError(f"stamps[{index}].type inválido: {stamp_type!r} (use 'text' ou 'image').")


def _build_text_config(item: dict[str, Any], index: int) -> TextStampConfig:
    text = item.get("text")
    if not isinstance(text, str) or not text:
        raise UsageError(f"stamps[{index}].text é obrigatório e deve ser uma string não vazia.")

    try:
        spec = TextStampSpec(
            text=text,
            pages=_parse_pages(item.get("pages", "all"), index),
            position=_parse_position(item.get("position"), index),
            font_name=_require_str(
                item.get("font_name", "Helvetica"), f"stamps[{index}].font_name"
            ),
            font_size=_require_number(
                item.get("font_size", _DEFAULT_FONT_SIZE), f"stamps[{index}].font_size"
            ),
            color=_parse_optional_rgb(item.get("color"), f"stamps[{index}].color")
            or _DEFAULT_COLOR,
            background_color=_parse_optional_rgb(
                item.get("background"), f"stamps[{index}].background"
            ),
            opacity=_require_number(
                item.get("opacity", _DEFAULT_TEXT_OPACITY), f"stamps[{index}].opacity"
            ),
            rotation_degrees=_require_number(
                item.get("rotation", 0.0), f"stamps[{index}].rotation"
            ),
            repetitions=_require_int(item.get("count", 1), f"stamps[{index}].count"),
        )
    except UsageError as exc:
        raise UsageError(f"stamps[{index}]: {exc}") from exc
    return TextStampConfig(spec=spec)


def _build_image_config(item: dict[str, Any], index: int) -> ImageStampConfig:
    image_path = item.get("image")
    if not isinstance(image_path, str) or not image_path:
        raise UsageError(f"stamps[{index}].image é obrigatório e deve ser uma string não vazia.")

    try:
        spec = ImageStampSpec(
            pages=_parse_pages(item.get("pages", "all"), index),
            position=_parse_position(item.get("position"), index),
            width=_optional_number(item.get("width"), f"stamps[{index}].width"),
            height=_optional_number(item.get("height"), f"stamps[{index}].height"),
            opacity=_require_number(
                item.get("opacity", _DEFAULT_IMAGE_OPACITY), f"stamps[{index}].opacity"
            ),
            rotation_degrees=_require_number(
                item.get("rotation", 0.0), f"stamps[{index}].rotation"
            ),
            repetitions=_require_int(item.get("count", 1), f"stamps[{index}].count"),
        )
    except UsageError as exc:
        raise UsageError(f"stamps[{index}]: {exc}") from exc
    return ImageStampConfig(image_path=image_path, spec=spec)


def _parse_pages(raw_pages: Any, index: int) -> PageSelection:
    if not isinstance(raw_pages, str):
        raise UsageError(f"stamps[{index}].pages deve ser uma string ('all', '1,3' ou '1-3').")
    return parse_page_selection(raw_pages)


def _parse_position(raw_position: Any, index: int) -> Position:
    if raw_position is None:
        return FixedPosition(x=_DEFAULT_FIXED_X, y=_DEFAULT_FIXED_Y)

    position_dict = _require_dict(raw_position, f"stamps[{index}].position")
    mode = position_dict.get("mode", "fixed")
    if mode == "fixed":
        return FixedPosition(
            x=_require_number(
                position_dict.get("x", _DEFAULT_FIXED_X), f"stamps[{index}].position.x"
            ),
            y=_require_number(
                position_dict.get("y", _DEFAULT_FIXED_Y), f"stamps[{index}].position.y"
            ),
        )
    if mode == "random":
        return RandomPosition(
            margin=_require_number(
                position_dict.get("margin", _DEFAULT_MARGIN_POINTS),
                f"stamps[{index}].position.margin",
            ),
            seed=_optional_int(position_dict.get("seed"), f"stamps[{index}].position.seed"),
        )
    if mode == "anchor":
        return AnchoredPosition(
            anchor=parse_anchor(
                _require_str(position_dict.get("anchor"), f"stamps[{index}].position.anchor")
            ),
            margin=_require_number(
                position_dict.get("margin", _DEFAULT_MARGIN_POINTS),
                f"stamps[{index}].position.margin",
            ),
        )
    raise UsageError(
        f"stamps[{index}].position.mode inválido: {mode!r} (use 'fixed', 'random' ou 'anchor')."
    )


def _parse_rgb(raw_color: Any, field_name: str) -> RGB:
    if not isinstance(raw_color, list) or len(raw_color) != _COLOR_CHANNEL_COUNT:
        raise UsageError(f"{field_name} deve ser uma lista [r, g, b].")
    if any(
        isinstance(channel, bool) or not isinstance(channel, (int, float)) for channel in raw_color
    ):
        raise UsageError(f"{field_name} deve conter apenas números.")
    red, green, blue = (float(channel) for channel in raw_color)
    return (red, green, blue)


def _parse_optional_rgb(raw_color: Any, field_name: str) -> RGB | None:
    if raw_color is None:
        return None
    return _parse_rgb(raw_color, field_name)


def _require_dict(value: Any, field_name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise UsageError(f"{field_name} deve ser um mapeamento (dict).")
    return value


def _require_list(value: Any, field_name: str) -> list[Any]:
    if not isinstance(value, list):
        raise UsageError(f"{field_name} deve ser uma lista.")
    return value


def _require_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str):
        raise UsageError(f"{field_name} deve ser uma string.")
    return value


def _require_number(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise UsageError(f"{field_name} deve ser um número.")
    return float(value)


def _optional_number(value: Any, field_name: str) -> float | None:
    if value is None:
        return None
    return _require_number(value, field_name)


def _optional_int(value: Any, field_name: str) -> int | None:
    if value is None:
        return None
    return _require_int(value, field_name)


def _require_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise UsageError(f"{field_name} deve ser um número inteiro.")
    return int(value)
