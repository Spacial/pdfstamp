"""Funções de segurança compartilhadas: caminhos, permissões e segredos.

Este módulo exige cobertura de testes de 100% (ver CLAUDE.md). Mantenha-o
pequeno, puro e sem dependências de logging configurado (ele pode ser usado
antes de `logging_config.configure_logging` rodar).
"""

from __future__ import annotations

import logging
import os
import stat
import tempfile
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from pdfstamp.errors import PathTraversalError, UsageError

logger = logging.getLogger(__name__)

FILE_PERMISSIONS = 0o600
DIRECTORY_PERMISSIONS = 0o700

_SECRET_VISIBLE_CHARS = 2
# Máscara usada para ocultar um segredo; não é, ela própria, um segredo.
_SECRET_MASK = "***"  # noqa: S105 # nosec B105


def resolve_safe_path(user_path: str | os.PathLike[str], base_dir: str | os.PathLike[str]) -> Path:
    """Resolve `user_path` e garante que ele permanece dentro de `base_dir`.

    Resolve symlinks em ambos os caminhos antes de comparar, para impedir que
    um link simbólico seja usado para escapar do diretório base. Levanta
    `PathTraversalError` se o caminho resultante estiver fora de `base_dir`.
    """
    resolved_base = Path(base_dir).resolve(strict=False)
    candidate = Path(user_path)
    if not candidate.is_absolute():
        candidate = resolved_base / candidate
    resolved_candidate = candidate.resolve(strict=False)

    try:
        resolved_candidate.relative_to(resolved_base)
    except ValueError as exc:
        raise PathTraversalError(
            f"Caminho '{user_path}' está fora do diretório permitido."
        ) from exc

    return resolved_candidate


def path_identity_key(path: str | os.PathLike[str]) -> str:
    """Chave para comparar caminhos como o sistema de arquivos os enxerga.

    APFS (macOS) e NTFS (Windows) não diferenciam maiúsculas por padrão, então
    `Doc.pdf` e `doc.pdf` são o mesmo arquivo. A chave ignora maiúsculas em
    todas as plataformas: é preferível recusar um caso legítimo num sistema que
    as diferencia a sobrescrever um arquivo por engano.
    """
    resolved = os.path.normcase(str(Path(path).resolve(strict=False)))
    # Comparação sem caixa canônica do Unicode: APFS também iguala NFC e NFD ("Café").
    return unicodedata.normalize("NFD", unicodedata.normalize("NFD", resolved).casefold())


def refers_to_same_file(first: str | os.PathLike[str], second: str | os.PathLike[str]) -> bool:
    """Diz se os dois caminhos levam ao mesmo arquivo (nome, caixa, Unicode ou hardlink)."""
    if path_identity_key(first) == path_identity_key(second):
        return True
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def mask_secret(secret: str) -> str:
    """Mascara um segredo para uso seguro em logs ou mensagens.

    Mantém no máximo os dois primeiros caracteres visíveis; qualquer coisa
    menor ou igual a esse limite é totalmente mascarada.
    """
    if not secret:
        return _SECRET_MASK
    if len(secret) <= _SECRET_VISIBLE_CHARS:
        return _SECRET_MASK
    return f"{secret[:_SECRET_VISIBLE_CHARS]}{_SECRET_MASK}"


def set_owner_only_file_permissions(path: str | os.PathLike[str]) -> None:
    """Restringe as permissões de um arquivo já existente a 0o600."""
    os.chmod(path, FILE_PERMISSIONS)


def set_owner_only_directory_permissions(path: str | os.PathLike[str]) -> None:
    """Restringe as permissões de um diretório já existente a 0o700."""
    os.chmod(path, DIRECTORY_PERMISSIONS)


def ensure_private_directory(path: str | os.PathLike[str]) -> list[Path]:
    """Garante que o diretório existe; cada componente criado agora fica com 0o700.

    Devolve os diretórios criados, do mais externo ao mais interno, para que
    quem chamou possa desfazer a criação se a operação falhar. Diretórios
    pré-existentes não têm as permissões alteradas: pertencem ao usuário.
    """
    directory = Path(path)
    missing: list[Path] = []
    current = directory
    while not current.exists():
        missing.append(current)
        current = current.parent
    if not current.is_dir():
        # erro de uso (caminho do usuário aponta para um arquivo), não falha
        # de I/O: a builtin NotADirectoryError é OSError e seria tratada como
        # "operou falhou", além de cair no fallback "erro inesperado" do CLI
        # (princípio da hierarquia de errors.py: exceções locais ≠ builtins)
        raise UsageError(f"Não é um diretório: {current.name}")
    created = list(reversed(missing))
    for component in created:
        component.mkdir(mode=DIRECTORY_PERMISSIONS)
        set_owner_only_directory_permissions(component)
    return created


def write_private_file_atomically(
    path: str | os.PathLike[str], write_content: Callable[[BinaryIO], object]
) -> None:
    """Grava um arquivo 0o600 de forma atômica, via `write_content(handle)`.

    Escreve num temporário do mesmo diretório e o move com `os.replace`:
    leitores nunca veem um arquivo pela metade, uma falha deixa o conteúdo
    anterior intacto, e a entrada de diretório é substituída em vez de o
    arquivo ser truncado — um hardlink compartilhado (ex.: com a entrada) não é
    alterado, e um symlink em `path` é trocado por um arquivo comum. Observação:
    quem chama costuma resolver o caminho antes (`resolve_safe_path`), e aí o
    alvo do symlink é que é substituído.
    """
    target = Path(path)
    descriptor, temp_name = tempfile.mkstemp(
        dir=target.parent, prefix=f".{target.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            write_content(handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, target)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def write_private_text_atomically(path: str | os.PathLike[str], content: str) -> None:
    """Versão de texto (UTF-8) de `write_private_file_atomically`."""
    encoded = content.encode("utf-8")
    write_private_file_atomically(path, lambda handle: handle.write(encoded))


def has_owner_only_permissions(path: str | os.PathLike[str]) -> bool:
    """Verifica se um caminho tem permissões restritas ao dono (0o600/0o700)."""
    mode = stat.S_IMODE(os.stat(path).st_mode)
    if Path(path).is_dir():
        return mode == DIRECTORY_PERMISSIONS
    return mode == FILE_PERMISSIONS


def warn_if_running_as_root() -> None:
    """Emite um aviso se o processo estiver rodando como root sem necessidade."""
    geteuid = getattr(os, "geteuid", None)
    if geteuid is not None and geteuid() == 0:
        logger.warning(
            "pdfstamp está sendo executado como root; isso não é necessário e não é recomendado."
        )
