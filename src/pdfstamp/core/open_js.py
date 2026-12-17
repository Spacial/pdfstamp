"""JavaScript embutido no PDF para executar na abertura do documento (T14).

A estampa de comportamento (D17) adiciona ao catálogo uma ação de abertura
``/OpenAction`` do tipo JavaScript (``/S /JavaScript``, ``/JS`` = cadeia
literal). O script tenta abrir uma conexão com um domínio informado — o
navegador PDF converte isso em consultas DNS A/AAAA antes de qualquer
tráfego HTTP, que nunca acontece: o PDF não tem primitiva de requisição
de rede, então a resolução DNS é exatamente o efeito máximo alcançável.
Um operador com o resolver do domínio confirma quais documentos foram
abertos e quando.

Regras da decisão D17:

- o domínio chega por ``--open-js=<domínio>`` e é validado estritamente no
  plano (exit 2 antes de processar): só rótulos DNS reais e o marcador
  ``{doc_id}`` exatamente uma vez, como rótulo completo de subdomínio
  (ex.: ``doc-{doc_id}.coletor.example.com``);
- qualquer caractere que pudesse escapar da cadeia literal do PDF ou
  injetar JavaScript é ``UsageError`` (exit 2); o valor nunca vai para log;
- falha de injeção é erro de execução: por padrão a saída é gravada sem o
  JS e o fato é registrado (aviso no log, ``open_js=false`` no manifesto);
  com ``--open-js-strict`` a falha aborta (exit 1, saída não escrita).

O domínio é dado de coleta e não é impresso no stdout; aparece só no log
em INFO quando a funcionalidade está ativa.
"""

from __future__ import annotations

import ipaddress
import logging
import random
import re
from pathlib import Path
from typing import BinaryIO

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DictionaryObject,
    NameObject,
    TextStringObject,
)

from ..errors import ExecutionError
from ..security import write_private_file_atomically

logger = logging.getLogger("pdfstamp")

#: Marcador substituído pelo doc_id do documento (o mesmo do manifesto/rastreio).
DOC_ID_TOKEN = "{doc_id}"  # noqa: S105 # nosec B105 - placeholder de template, não senha

_TOKEN_RE = re.compile(r"\{doc_id\}")
#: rótulo de DNS (RFC 1123 simplificado) ou o marcador exatamente
_PLAIN_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_LABEL_RE = re.compile(rf"^(?:{_PLAIN_LABEL}|(?:{_PLAIN_LABEL}-)?\{{doc_id\}})$")
_TLD_RE = re.compile(r"^[A-Za-z]{2,63}$")
_MAX_DOMAIN_LENGTH = 253

#: O DOM de visualizadores PDF comuns não tem fetch/XHR; abrir a conexão com
#: o host já força a resolução DNS. O try/catch garante que visualizadores
#: sem suporte a JS abram o documento normalmente.
_JS_TEMPLATE = 'try{{app.openDataObject("https://{domain}/");}}catch(e){{}}'

#: teto defensivo do tamanho da cadeia JS (limite de objeto do formato).
_MAX_JS_LENGTH = 65_535


def _validate_labels(domain: str) -> None:
    """Valida os rótulos de DNS um a um (RFC 1123 simplificado + marcador)."""
    labels = domain.split(".")
    if len(labels) < 2:
        raise ValueError("o domínio precisa de pelo menos dois rótulos (ex.: exemplo.com)")
    for label in labels:
        if not label:
            raise ValueError("o domínio tem rótulo vazio")
        if len(label) > 63:
            raise ValueError("um rótulo do domínio excede 63 caracteres")
        if not _LABEL_RE.match(label):
            raise ValueError("o domínio só aceita letras, dígitos e hífen em cada rótulo")
    if not _TLD_RE.match(labels[-1]):
        raise ValueError("o último rótulo do domínio deve ser um TLD de letras")


def normalize_beacon_domain(domain: str) -> str:
    """Valida o domínio do baliza, com o marcador ``{doc_id}`` opcional.

    Aceita nomes de host DNS reais (IP literal também, por tolerância) e o
    marcador ``{doc_id}`` exatamente uma vez, como rótulo inteiro ou sufixado
    a um prefixo (``doc-{doc_id}.exemplo.com``). Rejeita qualquer caractere
    que pudesse escapar da cadeia literal do PDF ou injetar JavaScript. O
    ``ValueError`` não ecoa o valor recebido (não vai para log nem para
    mensagem de usuário).
    """
    if not domain.strip():
        raise ValueError("o domínio está vazio")
    if domain != domain.strip():
        raise ValueError("o domínio não pode começar ou terminar com espaços ou quebras")
    if len(domain) > _MAX_DOMAIN_LENGTH:
        raise ValueError("o domínio excede 253 caracteres")
    if any(ord(char) < 0x21 or ord(char) > 0x7E for char in domain):
        raise ValueError("o domínio contém espaços ou caracteres não imprimíveis")
    if domain.endswith("."):
        raise ValueError("o domínio não pode terminar com '.'")
    if _is_ip_literal(domain):
        if DOC_ID_TOKEN in domain:
            raise ValueError("o marcador {doc_id} exige um nome de domínio")
        return domain
    if "{" in domain or "}" in domain:
        if _TOKEN_RE.findall(domain) != [DOC_ID_TOKEN]:
            raise ValueError("o único texto entre chaves aceito é {doc_id}")
    _validate_labels(domain)
    return domain.lower()


def _is_ip_literal(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def render_beacon_domain(domain: str, doc_id: str | None) -> str:
    """Expande ``{doc_id}`` pelo id do documento; sem marcador, domínio fixo."""
    if DOC_ID_TOKEN not in domain:
        return domain
    if not doc_id:
        raise ExecutionError(
            "O domínio do JavaScript usa {doc_id}, mas o documento não tem id de rastreio."
        )
    rendered = domain.replace(DOC_ID_TOKEN, doc_id.lower())
    # revalida pós-expansão: o id entra numa consulta DNS
    if not all(re.fullmatch(_PLAIN_LABEL, label) for label in rendered.split(".")):
        raise ExecutionError("O domínio ficou inválido após expandir {doc_id}.")
    return rendered


def build_beacon_js(rendered_domain: str) -> str:
    """Monta o JavaScript do baliza para um domínio já expandido."""
    script = _JS_TEMPLATE.format(domain=rendered_domain)
    if len(script) > _MAX_JS_LENGTH:
        raise ExecutionError("O JavaScript do baliza excedeu o tamanho máximo aceito no PDF.")
    return script


def attach_open_js(reader: PdfReader, script: str) -> int:
    """Injeta o script como ação de abertura no catálogo do reader.

    ``/OpenAction`` é escrito como dicionário de ação (``/S /JavaScript`` +
    ``/JS``): apontar ``/OpenAction`` direto para ``/JavaScript`` é ignorado
    pelos visualizadores comuns. Documento que já tenha ``/OpenAction`` de
    visualização (par view/page) mantém o comportamento original e o baliza
    entra anexado depois dele. Retorna o número de itens resultantes.
    """
    root = reader.trailer["/Root"]
    if not isinstance(root, DictionaryObject):
        raise ValueError("o catálogo do PDF não é um dicionário")
    action = DictionaryObject(
        {
            NameObject("/S"): NameObject("/JavaScript"),
            NameObject("/JS"): TextStringObject(script),
        }
    )
    existing = root.get("/OpenAction")
    if isinstance(existing, ArrayObject):
        existing.append(action)
    elif isinstance(existing, DictionaryObject) and existing.get("/S") == "/JavaScript":
        # reimpressão do próprio pdfstamp: substitui o baliza anterior
        root[NameObject("/OpenAction")] = action
    else:
        root[NameObject("/OpenAction")] = action
    open_action = root["/OpenAction"]
    return len(open_action) if isinstance(open_action, ArrayObject) else 1


def embed_open_js_in_file(
    path: Path, domain: str, doc_id: str | None, rng: random.Random | None = None
) -> str:
    """Reabre o PDF salvo, injeta o baliza e regrava no mesmo caminho.

    Retorna o domínio expandido (sem segredos) para o log/manifesto. Falhas
    de leitura/serialização viram ``ExecutionError`` (exit 1) — o arquivo
    anterior permanece intacto porque a regravação é atômica.
    """
    # o domínio pode ter vindo do plano (já validado, possivelmente com
    # espaços ao redor) ou da CLI; a forma expandida passa pela mesma regra
    domain = normalize_beacon_domain(domain)
    rendered = normalize_beacon_domain(render_beacon_domain(domain, doc_id))
    script = build_beacon_js(rendered)
    buffer = _read_pdf_buffer(path)
    try:
        reader = PdfReader(buffer)
        items = attach_open_js(reader, script)
        writer = PdfWriter(clone_from=reader)
        payload = _serialize(writer)
    except ExecutionError:
        raise
    except Exception as exc:
        raise ExecutionError(f"Falha ao embutir o JavaScript de abertura: {exc}") from exc
    try:
        write_private_file_atomically(path, lambda handle: handle.write(payload))
    except OSError as exc:
        raise ExecutionError(f"Falha ao regravar o PDF com o JavaScript: {exc}") from exc
    logger.info(
        "open_js=embutido destino=%s itens=%d",
        _log_label(path),
        items,
    )
    return rendered


def _read_pdf_buffer(path: Path) -> BinaryIO:
    import io

    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ExecutionError(f"Falha ao ler o PDF para embutir o JavaScript: {exc}") from exc
    return io.BytesIO(data)


def _serialize(writer: PdfWriter) -> bytes:
    import io

    buffer = io.BytesIO()
    try:
        writer.write(buffer)
    except Exception as exc:
        raise ExecutionError(f"Falha ao serializar o PDF com o JavaScript: {exc}") from exc
    payload = buffer.getvalue()
    if not payload.startswith(b"%PDF-"):
        raise ExecutionError("O PDF com JavaScript gerado ficou inválido.")
    return payload


def _log_label(path: Path) -> str:
    """Rótulo do destino para log: só o nome, sem conteúdo nem segredo."""
    return re.sub(r"\s+", "_", path.name)
