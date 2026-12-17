# T13 — Saída protegida por senha (abertura e dono) com senhas aleatórias

- **Estado**: em andamento
- **Depende de**: T12 (concluída)
- **Decisões**: D05, D10, D12, D14, D15; nova decisão necessária (D16, ver "Decisões desta tarefa")
- **Funcionalidade**: saída com senha de abertura (usuário) e/ou dono (admin), lista e
  padrões de senhas em YAML, e relatório das senhas geradas

## Objetivo

Fechando o ciclo iniciado na T12: além de *abrir* PDFs protegidos, o pdfstamp passa a
*produzir* PDFs protegidos. Cada PDF gerado recebe senha de abertura (usuário), senha
de dono (admin) ou ambas, com criptografia **AES-256**. A senha de abertura é sempre
**nova e aleatória por documento** (gerada com `secrets`, impressa no terminal e em
CSV opcional) — nunca pedida ao usuário nem gravada dentro do PDF. Combina com a T12:
abre a entrada com `--password`, estampa e regrava a saída com senha nova.

Caso de uso: documentos pessoais (histórico, holerite, extrato) enviados por canal não
seguro — cada destinatário recebe o próprio PDF com a própria senha.

## Decisões desta tarefa

1. **Proteção exige pikepdf** (AES-256): com `--protect` ativo e pikepdf ausente, erro
   claro com dica de instalação (`pip install 'pdfstamp[security]'`). Sem pikepdf não
   há escrita AES no pypdf.
2. **Senha de abertura aleatória por padrão**: `--protect` gera uma senha por
   documento. `--protect-password` fixa a mesma senha para todos (útil em testes e em
   "regravar trocando a senha" em lote). `--password-from-csv <col>` usa a coluna do
   CSV do batch como senha de abertura por destinatário.
3. **Senha de dono (admin) sempre aleatória por documento** (`--owner-password` a
   fixa). O pdfstamp **sempre gera dono quando o usuário não fornece um** e o imprime
   no relatório: sem dono conhecida, o dono do arquivo perde a capacidade de
   reabrir/reimpor permissões, e senhas aleatórias não comunicadas são perda de
   acesso. Para suprimir (não recomendado), `--no-owner-password`.
4. **Relatório de senhas é o canal de entrega**: após o processamento, uma tabela é
   impressa no stdout (`arquivo → senha de abertura`, `→ senha de dono`) e gravada no
   CSV `--password-list <arquivo.csv>` (colunas `arquivo`, `senha_abertura`,
   `senha_dono`; UTF-8 com BOM e escape contra CSV injection como no manifesto T10).
   Senhas não vão para o log de auditoria JSONL nem para o log da aplicação (D15
   vale para entrada e agora também para saída: o log registra apenas
   `protected=true`).
5. **Padrões de senha via YAML**: arquivo de configuração `--password-config <arquivo>`
   (PyYAML, já dependência do projeto) com lista de senhas e/ou padrões:

   ```yaml
   passwords:            # lista: sorteadas por documento, uma por uso
     - "Holerite{year}!{seq}"
   patterns:             # o mesmo; ambos os campos aceitam templates
     - "Exp{seq,number,000}-{year}"
   defaults:
     length: 16          # comprimento de senhas totalmente aleatórias
     alphabet: alnum     # alnum | digits
     owner: false        # gerar dono por padrão? (recomendado true)
   ```

   - Templates aceitam os placeholders `{seq}` (1-based por execução), `{year}`,
     `{month}`, `{day}`, `{doc}` (stem do arquivo de saída) e `{random}` (n chars do
     alfabeto; `length` é ignorado nesse modo).
   - Cada senha gerada passa pela regra de contenção do D10: só caracteres imprimíveis
     ASCII e comprimento `--password-length`; templates que violem a regra são erro de
     config (exit 2), nunca silêncio.
   - Senhas da lista são consumidas uma a uma por documento; esgotada a lista, os
     próximos documentos usam o primeiro `pattern`; sem pattern, senha aleatória.

## Escopo

### 1. CLI (flags globais: `text`, `image`, `combine`, `batch`)
- `--protect`: habilita proteger a saída (senhas aleatórias por padrão).
- `--protect-password <valor>`: senha de abertura fixa; aceita prefixos `env:`/`file:`
  da T12.
- `--owner-password <valor>`: senha de dono; aceita `env:`/`file:`. Implica
  `--protect`.
- `--no-owner-password`: não gerar senha de dono (não recomendado).
- `--password-length <n>` (padrão 16, 8–128) e `--password-alphabet {alnum,digits}`.
- `--password-config <arquivo.yaml>`: lista/padrões (respeita contenção D10).
- `--password-from-csv <col>` (só `batch`): senha de abertura por linha do CSV.
- `--password-list <arquivo.csv>`: grava a relação de senhas geradas; implica a
  tabela no stdout. A tabela também é impressa sempre que senhas forem geradas
  aleatoriamente (são o único canal de entrega).

### 2. Núcleo
- `core/passwords.py` (novo): geração com `secrets`, templates (mini-motor próprio,
  sem dependência nova), leitura/validação do YAML, e a estrutura
  `PasswordPlan`/`PasswordAssignment(document, user, owner)`.
- `core/pdf_processor.py`: `StampOptions` ganha `protect`, `user_password`,
  `owner_password`; após montar o documento final, se `protect`, a escrita usa
  `writer.encrypt(user_password=..., owner_password=..., algorithm="AES-256")` com
  `allow` permissões padrão (print/copy/annotate/modform/fill, como hoje) e depois
  `pikepdf.save` com `encryption=pikepdf.Encryption(...)`. Retorna
  `ProcessedDocument` + `PasswordAssignment` (novo campo `passwords` em
  `ProcessingReport`).
- `core/batch.py`: `BatchJob` ganha `protect`, `password_column`, `password_plan`;
  publica a relação de senhas junto do manifesto (mesmo diretório, só na fase de
  publicação — tudo ou nada preservado). `password` (entrada) e `protect`/
  `protect_password` (saída) convivem.
- `security.py`: nenhuma mudança além de reaproveitar `resolve_document_password`
  para `--protect-password`/`--owner-password` (mesmos prefixos e validações).

### 3. CLI — saída para o usuário
- Tabela no stdout após o resumo, por exemplo:

  ```text
  Senhas dos arquivos gerados (guarde-as: não são gravadas em lugar algum):
    out/joao.pdf  abertura: 7kPq2mXw9ZrT4bNs  dono: Qm8x3VtLp6Wy1Hda
  ```

- `--quiet` suprime a tabela **apenas se** `--password-list` estiver ativo (sem CSV a
  tabela obrigatória não some — senhas geradas e não mostradas seriam perda de
  acesso; nesse caso `--quiet` é ignorado para a tabela e o manual diz isso).

## Fora de escopo
- Criptografia por destinatário com certificados PGP (T11).
- Senhas dentro do CSV de batch sem `--password-from-csv` (a coluna só é lida se a
  flag apontar para ela).
- Algoritmos fracos (RC4/AES-128) como opção.
- Recriptografar em lote sem reestampar (fora do domínio do pdfstamp).

## Arquivos
- Criar: `src/pdfstamp/core/passwords.py` + `tests/unit/test_core_passwords.py`;
  `tests/integration/test_protected_output.py`
- Modificar: `cli.py`; `core/pdf_processor.py`; `core/batch.py`; `core/job.py`;
  `errors.py`; `core/audit.py` (campo booleano `protected`); `security.py` (doc);
  `README.md`; `CLAUDE.md`; `docs/handoff/DECISIONS.md`
- Não tocar: `core/renderers/*`; `core/stamp.py`; `core/document.py`; `oss.py`

## passos (TDD)
- [ ] 1. Testes vermelhos em `test_core_passwords.py`: geração aleatória (comprimento,
  alfabeto, unicidade por chamada), templates com placeholders (incl. `{random}`),
  erros de template inválido, lista YAML (validação + esgotamento + fallback de
  pattern), `alphabet` inválido.
- [ ] 2. Implementar `core/passwords.py`. Vermde.
- [ ] 3. Testes vermelhos de criptografia: `stamp_text(..., protect=True)` abre com a
  senha de abertura reportada, **não** abre sem senha (`PasswordRequiredError`), abre
  com dono e permite recriptografar/regravar; com dono ausente (`--no-owner-password`)
  o dono gerado não existe; relatório com `passwords`.
- [ ] 4. Implementar no `pdf_processor` (escrever → AES-256 pypdf → recodificar com
  pikepdf). Vermde.
- [ ] 5. Batch: senha por destinatário via `--password-from-csv`, plan de YAML
  roteando por linha, CSV de senhas publicado com as cópias (e **não** publicado em
  falha — tudo ou nada), senhas do manifesto nunca no log.
- [ ] 6. CLI: flags, tabela no stdout, validações (`--protect` sem pikepdf → exit 2
  com dica; `--password-from-csv` fora de batch → exit 2; CSV de senha fora da cwd →
  exit 2), `--quiet`. Vermde.
- [ ] 7. Auditoria: campo booleano `protected`; nunca o valor.
- [ ] 8. Documentação: README (seção nova + tabela de flags), CLAUDE.md (regra de
  senhas de saída), D16 no DECISIONS.md, quadro de status.

## Critérios de aceite
- [ ] `pytest --cov=pdfstamp --cov-fail-under=85`; `ruff check .`; `ruff format --check .`;
  `mypy src`; `bandit -r src -q`; `pip-audit`
- [ ] PDF gerado com `--protect` abre apenas com a senha reportada; sem senha, falha
  com `PasswordRequiredError`; a senha de dono reabre e permite recriptografar.
- [ ] Combinação T12+T13: `--password` na entrada + `--protect` na saída trocam a
  senha de um PDF protegido sem expor a antiga em lugar algum.
- [ ] Batch: N destinatários → N senhas de abertura distintas (coluna do CSV, YAML
  pattern ou aleatórias) + senhas de dono; CSV de senhas publicado junto das cópias.
- [ ] Nada além de um booleano `protected` sai para auditoria/logs; teste que grava
  auditoria e asserta ausência das senhas (incl. as geradas pelo próprio código).
- [ ] Sem `pikepdf`, `--protect` falha com exit 2 e dica de instalação; o resto do
  fluxo permanece verde (marca registrada em `test_optional_dependencies`).
