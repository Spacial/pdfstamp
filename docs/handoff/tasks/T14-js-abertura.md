# T14 — JavaScript na abertura do PDF com resolução DNS (`--open-js`)

**Status:** concluída
**Depende de:** T13
**Decisões:** D17

## Objetivo

Gravar no PDF finalizado um JavaScript que roda quando o documento é aberto e
tenta resolver um domínio fornecido em flag (baliza de abertura). Serve para
telemetria de abertura em ambientes onde o visualizador executa JS.

## Escopo

- `--open-js=DOMINIO` nas quatro operações (text/image/combine/batch).
- Sub-opção `{doc_id}` como rótulo/sufixo de rótulo do subdomínio
  (`doc-{doc_id}.coletor.example.com`), expandido por cópia no batch.
- `--open-js-strict`: aborta (exit 1) se a injeção falhar; sem ela, o lote
  tolera falha por cópia (manifesto `open_js=false`).
- Validação estrita do domínio (nenhum caractere capaz de injetar JS); inválido
  → exit 2 sem gravar nada.
- Domínio é dado de coleta: nunca vai para stdout; só para log INFO.

## Fora de escopo

- HTTP/URL fetch (o DOM de JS de visualizador PDF não tem outro acesso de rede
  além de abrir conexão — a resolução DNS é o efeito observável).
- Outros eventos além da abertura (`/OnLoad` de annot, form actions etc.).

## Implementação

- `core/open_js.py`: validador `normalize_beacon_domain`, template JS
  (try/catch defensivo), injetor `attach_open_js`/`embed_open_js_in_file`.
- `/OpenAction` como dicionário de ação `/S /JavaScript`; Array existente é
  preservado com a ação anexada; JS preexistente nosso é substituído, de outro
  remetente o arquivo é recusado.
- Injeção pós-estampagem/recriptografia: reabre o output 0o600 e regrava
  atomicamente no mesmo caminho.
- `BatchJob`: coluna fixa `open_js` no manifesto.

## Verificação

- Unitários (`tests/unit/test_open_js.py`): validador (inclusive tentativas de
  injeção), template, `/OpenAction` novo/array/preexistente, idempotência com
  `--protect`, arquivo corrompido, domínio expandido revalidado.
- Integração: embed com verificação lendo bytes do disco; subdomínio por
  `doc_id`; exit 2 sem gravar; batch por cópia + coluna do manifesto.
