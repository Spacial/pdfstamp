"""Hierarquia de exceções do pdfstamp.

Cada exceção carrega o código de saída que lhe corresponde, para que
``cli.main`` não precise conhecer regras de negócio ao converter falhas
em códigos de processo.
"""

from __future__ import annotations

EXIT_SUCCESS = 0
EXIT_EXECUTION_ERROR = 1
EXIT_USAGE_ERROR = 2
EXIT_INTERRUPTED = 130


class PdfStampError(Exception):
    """Base para todas as exceções conhecidas do pdfstamp."""

    exit_code: int = EXIT_EXECUTION_ERROR


class UsageError(PdfStampError):
    """Argumento inválido ou combinação de opções incorreta."""

    exit_code = EXIT_USAGE_ERROR


class ExecutionError(PdfStampError):
    """Falha esperada durante a execução (arquivo inválido, I/O, etc.)."""

    exit_code = EXIT_EXECUTION_ERROR


class SecurityError(ExecutionError):
    """Violação de uma regra de segurança (ex.: path traversal)."""


class PathTraversalError(SecurityError):
    """Um caminho fornecido tentou escapar do diretório base permitido."""


class InvalidPdfError(ExecutionError):
    """O arquivo de entrada não é um PDF válido ou está corrompido."""


class PageSelectionError(UsageError):
    """A seleção de páginas é inválida para o documento informado."""


class InvalidImageError(ExecutionError):
    """O arquivo de imagem não é válido, está corrompido ou não é suportado."""


class PasswordRequiredError(UsageError):
    """O PDF exige senha que não foi fornecida ou está incorreta (T12, D15).

    A mensagem nunca deve conter a senha, apenas a origem dela
    (``--password``, ``--password file:...`` ou ``--password env:...``).
    """


class PasswordConfigError(UsageError):
    """A configuração de senhas de saída está malformada (T13, D16).

    Abrange YAML inválido, listas vazias/exauridas e padrões rejeitados
    pelo validador. A mensagem nunca contém senhas.
    """


class RequiresPikepdfError(UsageError):
    """A opção pedida exige o pikepdf, ausente neste ambiente (T13, D16)."""


class RequiresDependencyError(UsageError):
    """Uma funcionalidade exige um pacote ausente no ambiente (T13, D16)."""


class UnsafeSvgError(SecurityError):
    """O arquivo SVG contém construções perigosas (DTD, entidades, referências externas)."""
