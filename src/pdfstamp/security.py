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
from collections.abc import Callable, Mapping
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


def resolve_document_password(value: str, password_env: Mapping[str, str] | None = None) -> str:
    """Resolve o valor de `--password` em T12/D15: literal, `file:` ou `env:`.

    Aceita três formas (precedente: `--audit-log env:`):
      - `env:<VAR>` — lê a senha da variável de ambiente `<VAR>`;
      - `file:<caminho>` — lê a primeira linha do arquivo (UTF-8, sem o
        quebra de linha final); o caminho passa pela mesma regra de
        containment do `--audit-log` (D10): resolvido a partir do CWD e só
        pode apontar para dentro dele;
      - qualquer outro valor — senha literal. Os prefixos `env:`/`file:` são
        reservados: uma senha literal que comece com eles deve vir de
        arquivo ou variável de ambiente (documentado em D15).

    A senha retornada nunca deve ser escrita em logs nem aparecer em
    mensagens; erros citam apenas a origem. `password_env` permite injetar o
    ambiente (testes); padrão: `os.environ`.

    Origem: docs/handoff/tasks/T12-pdfs-protegidos.md
    """
    if not value or not value.strip():
        raise UsageError("--password exige um valor não vazio (literal, env: ou file:).")
    if value.startswith("env:"):
        name = value.removeprefix("env:")
        if not name or not name.isidentifier():
            # a mensagem cita apenas o prefixo, jamais um valor (D15)
            raise UsageError("--password env: exige o nome de uma variável válida.")
        env = password_env if password_env is not None else os.environ
        resolved = env.get(name)
        if resolved is None:
            # a mensagem cita a variável, jamais o valor (D15)
            raise UsageError(f"A variável de ambiente {name} não está definida.")
        if not resolved.strip():
            raise UsageError(f"A variável de ambiente {name} está vazia.")
        return resolved
    if value.startswith("file:"):
        raw_path = value.removeprefix("file:")
        if not raw_path:
            raise UsageError("--password file: exige um caminho de arquivo.")
        # O arquivo de senha é material sensível: ele só pode estar dentro do
        # CWD, mesmo critério do --audit-log (D10). Sem isso, um `file:` mal
        # colocado expõe conteúdo de qualquer caminho legível.
        path = resolve_safe_path(raw_path, Path.cwd())
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as exc:
            # PermissionError aqui é ler a SENHA, não escrever saída: a ação
            # correta é de uso (chmod/caminho), não "rodar sem --out".
            raise UsageError(
                f"Não foi possível ler o arquivo de senha: {path.name} ({str(exc).capitalize()})"
            ) from exc
        first_line = content.splitlines()[0].strip() if content else ""
        if not first_line:
            raise UsageError(f"O arquivo de senha está vazio: {path.name}")
        return first_line
    return value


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
