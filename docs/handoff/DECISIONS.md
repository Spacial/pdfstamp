# Decisões de design (ADR resumido)

Cada decisão tem um identificador estável (`D01`, `D02`…). Fichas de tarefa
referenciam estes IDs. Para mudar uma decisão, adicione uma nova entrada que a
substitua ("Substitui D0X") — não edite o texto antigo.

## D01 — Opções de estampagem agrupadas em `StampOptions`

`stamp_multi` já tinha 5 parâmetros e ganharia mais (variáveis). Pela regra de
"no máximo ~3 parâmetros", as opções opcionais viram um dataclass imutável:

```python
@dataclass(frozen=True)
class StampOptions:
    rng: random.Random | None = None
    metadata: Mapping[str, str] = {}  # valores podem conter {variaveis}
    variables: Mapping[str, str] = {}  # variáveis de documento
```

`stamp_multi(input_path, output_path, stamps, options=None)`. Os atalhos
`stamp_text`/`stamp_image` mantêm a assinatura existente (compatibilidade).

## D02 — Sintaxe de template própria, nunca `str.format`

`str.format`/`format_map` permitem acesso a atributos (`{0.__class__}`) e
especificadores de formato — superfície de ataque desnecessária com dados vindos
de CSV. O motor (`core/templating.py`) aceita apenas:

- `{nome}` onde `nome` casa `[A-Za-z_][A-Za-z0-9_]{0,63}`;
- `{{` e `}}` como chaves literais;
- qualquer outra ocorrência de `{`/`}` é erro (`UsageError`).

Variável desconhecida é **erro** (rejeitar em vez de consertar), detectado
**antes** de qualquer arquivo ser gravado.

Consequência (quebra de compatibilidade assumida): um texto de estampa com `{`
literal agora precisa ser escrito `{{`.

## D03 — Variáveis embutidas e reservadas

| Variável | Escopo | Valor |
|---|---|---|
| `page` | página | número da página (1-indexado) |
| `page_count` | página | total de páginas do documento |
| `doc_id` | documento | ID único da cópia (D05) |
| `date` | documento | data local `AAAA-MM-DD` da execução |
| `datetime` | documento | data/hora local ISO 8601, precisão de segundos |
| `row` | documento (só `batch`) | número da linha de dados do CSV (1-indexado) |

Variáveis de página só existem no **texto** das estampas; metadados só enxergam
variáveis de documento. Nomes embutidos são reservados: `--var` ou coluna de CSV
com esses nomes → `UsageError`.

## D04 — Texto é renderizado por página

O texto da estampa é um template resolvido página a página (por causa de
`{page}`), com `dataclasses.replace(spec, text=renderizado)`. Um texto que fique
vazio após a substituição é erro.

## D05 — `doc_id` e metadados de rastreio

- `doc_id` padrão: `uuid.uuid4().hex` (32 caracteres hex). Pode ser informado com
  `--doc-id`, validado por `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`.
- `--trace` grava no PDF:
  - `/PdfStampDocID` — o `doc_id`;
  - `/PdfStampCreatedAt` — UTC ISO 8601 com sufixo `Z`;
  - `/PdfStampSourceSHA256` — SHA-256 do PDF de entrada;
  - `/PdfStampVersion` — versão do pdfstamp.
- No `batch` o rastreio é **sempre** ligado (é o propósito do lote).
- Colisão entre uma chave de `--metadata` e uma chave gerada → `UsageError`.
- Relógio e gerador de ID são injetáveis (`JobEnvironment`) para testes
  determinísticos.

## D06 — Repetições exigem posição aleatória

`count > 1` com posição fixa ou ancorada empilharia cópias idênticas no mesmo
ponto — é erro de uso. Limite: `1 ≤ count ≤ 100`. Todas as repetições de uma
página são desenhadas em **um único overlay** (um `merge_page` por página por
estampa), para não multiplicar o custo de merge.

## D07 — Posição ancorada

Novo tipo `AnchoredPosition(anchor, margin)` com 9 âncoras (`top-left`,
`top-center`, `top-right`, `center-left`, `center`, `center-right`,
`bottom-left`, `bottom-center`, `bottom-right`). A âncora posiciona a **caixa
não rotacionada** da estampa dentro da margem. Exposta no YAML
(`position: {mode: anchor, anchor: top-right, margin: 18}`); não há flag de CLI
para isso nesta iteração (evita inchar a interface).

## D08 — Fundo opcional em estampas de texto

`TextStampSpec.background_color: RGB | None`. Retângulo atrás do texto com
preenchimento proporcional à fonte e a mesma opacidade do texto. CLI:
`--background r,g,b`; YAML: `background: [r, g, b]`.

## D09 — Classificação TLP 2.0

`--classification {tlp-red,tlp-amber-strict,tlp-amber,tlp-green,tlp-clear}`
disponível em `text`, `image`, `combine` e `batch`. Efeitos:

1. Acrescenta um rótulo `TLP:<NÍVEL>` em **todas** as páginas, ancorado em
   `top-right`, Helvetica-Bold 12 pt, opacidade 1.0, texto colorido sobre fundo
   preto (cores do padrão FIRST TLP 2.0: RED `#FF2B2B`, AMBER `#FFC000`,
   GREEN `#33FF00`, CLEAR `#FFFFFF`).
2. Grava o metadado `/Classification` = `TLP:<NÍVEL>`.

## D10 — Comando `batch`

```
pdfstamp batch --input doc.pdf --recipients lista.csv --config estampas.yaml \
  --output-dir saida [--filename "{row}_{doc_id}.pdf"] [--manifest caminho.csv] \
  [--delimiter auto|comma|semicolon|tab] [--metadata K=V] [--var K=V] [--classification ...]
```

- CSV UTF-8 (BOM tolerado), com cabeçalho obrigatório; delimitador detectado pela
  contagem no cabeçalho entre `,` `;` `\t` quando `auto`.
- Cabeçalhos são normalizados para nomes de variável: NFKD → ASCII, minúsculas,
  caracteres fora de `[a-z0-9_]` viram `_`, sem `_` nas pontas
  (`E-mail` → `e_mail`, `GERENTE` → `gerente`). Colisão após normalizar ou nome
  reservado → erro.
- Limites: arquivo ≤ 10 MiB, ≤ 10 000 linhas, campo ≤ 1000 caracteres, sem
  caracteres de controle; linha com número de campos diferente do cabeçalho → erro.
- **Validação total antes de gravar**: todas as linhas, templates e nomes de
  arquivo são validados antes do primeiro PDF ser escrito.
- Nome de arquivo: template sem `/` nem `\`, deve terminar em `.pdf`; cada valor
  substituído é "slugificado" (`[A-Za-z0-9_-]`; cada sequência de outros
  caracteres, inclusive `.`, vira um `_`; `_` nas pontas é removido); resultado
  resolvido com `resolve_safe_path` dentro de `--output-dir`; nomes duplicados → erro.
- `--output-dir` criado com `0o700` se não existir; PDFs e manifesto `0o600`.
- Manifesto CSV (padrão `<output-dir>/manifest.csv`), escrito incrementalmente:
  `row, doc_id, output_file, output_sha256, source_sha256, created_at` + colunas
  do destinatário. Células que começam com `= + - @ \t \r` recebem prefixo `'`
  (proteção contra CSV/formula injection).
- stdout: um caminho de PDF gerado por linha (para pipes).

## D11 — Diretório `old/`

`old/` contém protótipos legados e dados possivelmente sensíveis. Fica fora do
git (`.gitignore`) e fora do ruff (`extend-exclude`). Não é fonte de verdade.

## D12 — Posição aleatória mantém a estampa inteira dentro da margem

Descoberto na revisão visual da T08: `mode: random` sorteava apenas o ponto de
referência, então textos longos (comuns no lote, ex.: nome + email + `doc_id`)
saíam cortados nas bordas. Agora o sorteio é feito para o **centro da caixa**
da estampa, já considerando a rotação (`geometry.rotated_bounds`), dentro de
`[margem + meia caixa, página − margem − meia caixa]`. Para texto, o centro é
convertido de volta para a linha de base com `text_stamp.baseline_origin`
(que também considera a rotação).

Consequências: a mesma `seed` gera posições diferentes das versões anteriores;
uma estampa maior que a página menos as margens passa a ser `UsageError`
(antes era desenhada cortada). Posição fixa não muda: continua sendo o ponto de
referência informado pelo usuário.

## D13 — Lote transacional: nada é publicado se qualquer cópia falhar

Substitui a parte "manifesto escrito incrementalmente" do D10. Alguns erros só
aparecem ao estampar (âncora que não cabe numa página específica, PDF de
entrada ilegível). Por isso `run_batch` gera todas as cópias num diretório
temporário privado (`mkdtemp` dentro de `--output-dir`) e só no fim move os
PDFs para o destino e grava o manifesto de forma atômica (arquivo temporário +
`os.replace`). Em qualquer falha, o temporário é apagado, nenhum PDF novo
aparece e um manifesto pré-existente fica intacto. Consequência: os caminhos
são impressos em stdout só após o sucesso do lote inteiro.

Comparações de caminho para evitar sobrescrita (entrada, CSV, YAML, imagens,
log, manifesto, duplicatas) ignoram maiúsculas/minúsculas (`casefold`), porque
APFS e NTFS não diferenciam por padrão — é preferível rejeitar um caso legítimo
em sistemas que diferenciam do que destruir um arquivo.

## D15 — Senha de PDF: resolução na borda, descriptografia na leitura, zero eco
**Data:** 2026-12-17.
**Estado:** aceita.
**Contexto:** T12. O PDF de entrada pode estar criptografado (AES-256). A senha é
segredo: não pode aparecer em logs, mensagens de erro, auditoria nem `--dry-run`.
A folha previa `core/document.py`/`open_pdf`, que não existem; o ponto único de
abertura é `core/pdf_processor.py` (`_read_pdf`/`_open_pdf_bytes`, usados por
`stamp_text`/`stamp_image` e, via `open`, por `core/job.py` e `core/batch.py`).
**Decisões:**
1. Resolvido na borda (CLI/SDK), nunca lido de arquivo de configuração.
2. `resolve_document_password(valor, environ)` em `security.py`: `env:<NOME>`
   (nome deve ser identificador válido; valor vazio/ausente é erro),
   `file:<caminho>` (primeira linha; caminho contido no CWD com `resolve_safe_path`,
   critério D10; symlink que escapa é bloqueado) e literal (prefixos reservados;
   sem escape intencional — senha que comece com eles deve ir por `file:`).
   Nenhum erro ecoa o valor.
3. `--password` nos sub-comandos de aplicação (`text`, `image`, `combine`, `batch`);
   em batch vale para todos os PDFs.
4. Descriptografia em `core/pdf_processor.py`: `StampOptions.password`
   (parâmetro `options=`) → `pypdf.decrypt` na leitura; pikepdf cai no caminho
   `PdfReadError`/`pdferrors` preservando a distinção: sem senha e o arquivo pede
   senha → `PasswordRequiredError`; senha incorreta → mesma classe com mensagem
   própria. Erro de senha é `UsageError` (exit 2); arquivo inexistente continua
   `ExecutionError` (exit 4).
5. A saída é sempre salva sem criptografia (o writer não recriptografa); senhas por
   documento em batch ficam fora de escopo (folha T12).
**Consequência:** `PasswordRequiredError(UsageError)`; teste obrigatório verifica
que a senha-sentinel nunca aparece em stderr/auditoria/`--dry-run`.

## D14 — Páginas com `/Rotate`: girar o overlay, não a página

Substitui a abordagem inicial da T09 (`transfer_rotation_to_content`), que
reescrevia o conteúdo e as caixas da página mas deixava `/Annots` (links,
campos de formulário, comentários) nas coordenadas antigas. Agora a página não
é modificada: o overlay é desenhado no tamanho **visível** (largura/altura
trocadas em 90°/270°) e mesclado com a transformação que leva o espaço visível
ao espaço do usuário da página (rotação de `/Rotate` graus + translação pela
origem do CropBox). O `/Rotate` original é preservado.

### Complemento ao D13 (T10)

A publicação guarda em `staging/anteriores/` qualquer arquivo pré-existente no
destino antes de substituí-lo e o restaura no rollback; o rollback roda para
qualquer exceção (inclusive `KeyboardInterrupt`); diretórios criados pelo lote
são removidos (se vazios) em caso de falha; permissão de escrita no diretório
de saída e no do manifesto é verificada no plano. PDFs de saída (também nos
comandos simples) são gravados via temporário + `os.replace`, o que impede
truncar uma entrada que seja hardlink da saída. Symlinks em `--output` são
resolvidos antes (por `resolve_safe_path`), então o **alvo** do link é
substituído — mesmo comportamento de antes da T10, com 0o600 garantido. Um
destino de cópia que exista e não seja arquivo comum (ex.: uma pasta com o
nome do PDF) é recusado no plano (T11).

## D16 — Saída protegida: criptografia AES-256 na gravação, senhas só no canal de entrega

Implementa a T13 (saída criptografada com senha de abertura e/ou admin,
lista/padrões YAML, lote, troca de senha combinada com `--password`).

1. **Criptografia na gravação**: `_write_pdf` aplica
   `writer.encrypt(..., algorithm="AES-256")` quando `protect=True`; a senha de
   admin gerada garante que o documento continua administrável
   (`--no-owner-password` abre mão disso). `cryptography>=44,<47` passa a ser
   dependência declarada (AES-256 do pypdf exige-a; já estava instalada como
   dependência de `pdfly`/`keyring`).
2. **Módulo `core/passwords.py`**: sorteio (`secrets`), pools literais com
   placeholder `{password}` extraídos do YAML (`--password-config`), padrões
   por documento com `{seq}`/`{doc}`, `defaults` (tamanho, alfabetos,
   `separate_by`) e `columns:` para lote. Um item de lista literal inválido
   **consome a posição** antes de falhar (validar só depois de extrair é o
   contrato da lista).
3. **Entrega de senhas (regra de não-vazamento)**: o valor nunca aparece em
   logs, stderr nem auditoria (só o booleano `protected`). O relatório do
   stdout lista **apenas as senhas sorteadas pelo gerador** — as fornecidas
   pelo usuário em flag/env não são repetidas. O CSV de `--password-list` é o
   **canal único de entrega completa** (todas as senhas reais, inclusive as
   dadas em flag), gravado com 0o600, BOM e o mesmo escape anti CSV-injection
   do manifesto (D10). É a única persistência deliberada de senha e por isso
   nunca é ecoado nem registrado.
4. **Valores via flags** aceitam os prefixos reservados `env:`/`file:` da D15
   (`--protect-password`, `--owner-password`); `PasswordConfigError` → exit 2.
5. **Batch**: `--protect` vale para todas as cópias; senhas por linha vêm de
   pool/padrão/coluna do CSV (`--password-from-csv <col>` ou `columns:` no
   YAML); a lista é publicada atomicamente junto do manifesto; o manifesto
   ganha a coluna fixa `protected`.

**Consequência:** `StampOptions` ganha `protect`/`user_password`/`owner_password`;
`JobResult` ganha `protected` e `password_report`; erros de configuração de
senha (`PasswordConfigError`) são `UsageError` → exit 2. Testes obrigatórios:
senha-sentinel ausente de stderr/auditoria/manifesto; PDF reabre com cada
senha; senha errada não abre.

## D17 — JavaScript na abertura (`/OpenAction`) com resolução DNS

Implementa a T14. O PDF finalizado (após estampagem e criptografia) ganha uma
ação de abertura que roda JS no visualizador e tenta resolver um domínio
fornecido em flag — telemetria de abertura onde HTTP não está disponível.

1. **Veículo**: `/OpenAction` como dicionário de ação `/S /JavaScript` com a
   cadeia literal montada a partir de modelo fixo
   (`try{app.openDataObject("https://<dom>/");}catch(e){}`). O DOM de JS de
   visualizadores PDF não tem fetch/XHR; abrir a conexão já força a resolução
   DNS. `try/catch` garante que visualizadores sem JS abrem o documento
   normalmente. Nomear `/OpenAction` diretamente com `/JavaScript` (dicionário
   de doc JS) é ignorado por visualizadores reais — por isso a ação.
2. **Validação do domínio** (`normalize_beacon_domain`): rótulos RFC 1123 +
   TLD alfabético, ≤253/63 chars, sem espaços, pontuação de URL, colchetes,
   chaves estranhas ou escapes de cadeia; IP literal tolerado; violação →
   `UsageError` exit 2 **antes** de gravar qualquer arquivo. O erro nunca ecoa
   o valor recebido.
3. **Marcador `{doc_id}`**: exatamente uma vez, como rótulo inteiro ou sufixo
   (`doc-{doc_id}.exemplo.com`); expandido por cópia no batch; o domínio
   expandido é revalidado antes de montar o JS (doc_id malicioso não injeta).
4. **Convivência com `/OpenAction` existente**: Array é preservado e a ação é
   anexada; `/S /JavaScript` preexistente **nosso** é substituído (reexecução
   idempotente); de outro remetente o arquivo é recusado (exit 1) — nunca
   sobrescrever JS de terceiros.
5. **Ordem de gravação**: a injeção roda depois de `stamp_multi` (que pode
   criptografar), reabrindo o output 0o600 e regrava atomicamente. Em batch,
   falha de injeção em uma cópia não derruba o lote (manifesto
   `open_js=false`); `--open-js-strict` troca tolerância por abort (exit 1).
6. **Sigilo**: o domínio é dado de coleta — nunca vai ao stdout; aparece só em
   log INFO (padrão WARNING). Manifesto ganha a coluna fixa `open_js`
   (booleano, nunca o domínio).

**Consequência:** `StampJob`/`BatchJob` ganham `open_js_domain`/`open_js_strict`;
`JobResult` e o manifesto ganham `open_js`; nova flag `--open-js` nas quatro
operações e `--open-js-strict`. Testes obrigatórios: JS presente no output
lendo bytes do disco; tentativa de injeção rejeitada sem gravar; subdomínio por
doc_id no lote; PDF com `--protect`+`--open-js` reabre com senha e mantém a ação.
