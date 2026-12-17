# pdfstamp

CLI para carimbar/estampar arquivos PDF com marcas de texto e imagem.

## Status

Funcionalidades implementadas:

- estampagem de texto e de imagem (PNG, JPG ou SVG) em uma página, numa lista
  de páginas ou em todas;
- posição fixa, aleatória (com várias cópias por página, `--count`) ou
  ancorada num canto da página;
- combinação de várias estampas numa mesma execução (`combine` + YAML);
- variáveis no texto e nos metadados (`{nome}`, `{page}`, `{doc_id}`…);
- rastreabilidade: metadados customizados (`--metadata`), ID único por cópia
  (`--doc-id`) e metadados de rastreio (`--trace`);
- rótulos de classificação TLP 2.0 (`--classification`);
- geração em lote: uma cópia personalizada e rastreável por destinatário de
  um CSV, com manifesto (`batch`).

## Instalação (desenvolvimento)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Uso

```bash
pdfstamp text --input entrada.pdf --output saida.pdf --text "CONFIDENCIAL" --pages all
pdfstamp text --input entrada.pdf --output saida.pdf --text "RASCUNHO" --pages 1,3-5 --random --seed 42

pdfstamp image --input entrada.pdf --output saida.pdf --image logo.png --x 400 --y 700
pdfstamp image --input entrada.pdf --output saida.pdf --image marca.svg --pages all --random --opacity 0.6

pdfstamp combine --input entrada.pdf --output saida.pdf --config estampas.yaml

pdfstamp text --input entrada.pdf --output saida.pdf --text "X" \
  --metadata AuditID=abc123 --metadata StampedBy=spacial

pdfstamp text --input entrada.pdf --output saida.pdf \
  --text "Cópia de {nome} · pág. {page}/{page_count}" --var nome="Ana Souza" \
  --random --count 5 --classification tlp-amber --trace

pdfstamp batch --input aula.pdf --recipients alunos.csv --config estampas.yaml \
  --output-dir copias --classification tlp-red
```

Por padrão, uma imagem sem `--width`/`--height` explícitos usa seu tamanho
natural, limitado a 150 pontos no maior lado (preservando proporção), para
que uma foto de alta resolução não domine a página.

Posições são medidas a partir do canto inferior esquerdo da área visível da
página (CropBox), considerando o `/Rotate`: "canto superior direito" é o que o
leitor vê. A página em si não é alterada (rotação, links e formulários ficam
intactos); só a estampa é girada para acompanhá-la. O arquivo de saída
nunca pode ser o próprio arquivo de entrada.

Os caminhos de `--input`/`--output`/`--image`/`--config` são resolvidos
relativos ao diretório atual e não podem apontar para fora dele (proteção
contra path traversal) — rode o comando a partir da pasta onde estão os
arquivos.

Veja `pdfstamp text --help`, `pdfstamp image --help`, `pdfstamp combine
--help` e `pdfstamp batch --help` para todas as opções.

### Combinando várias estampas (`combine`)

Para aplicar várias estampas de texto e/ou imagem — cada uma com sua própria
seleção de páginas e seu próprio tipo de posição (fixa ou aleatória) — numa
única execução, descreva-as em um arquivo YAML:

```yaml
stamps:
  - type: text
    text: "CONFIDENCIAL"
    pages: all
    position: { mode: fixed, x: 300, y: 750 }
    opacity: 0.6
  - type: image
    image: logo.png # resolvido relativo ao diretório atual, como --image
    pages: "1,3"
    position: { mode: random, seed: 5 }
    width: 80
```

e rode `pdfstamp combine --input entrada.pdf --output saida.pdf --config
estampas.yaml`. O arquivo é sempre lido com `yaml.safe_load` (nunca
`yaml.load`) e limitado a 1 MiB.

Chaves aceitas em cada estampa:

| Chave | Tipo | Estampas | Padrão |
|---|---|---|---|
| `type` | `text` ou `image` | todas | obrigatória |
| `text` | string (aceita `{variaveis}`) | texto | obrigatória |
| `image` | caminho | imagem | obrigatória |
| `pages` | `"all"`, `"1,3"`, `"2-5"` | todas | `all` |
| `position` | ver abaixo | todas | `{mode: fixed, x: 36, y: 36}` |
| `count` | inteiro 1–100 (acima de 1 exige `mode: random`) | todas | `1` |
| `opacity` | 0.0–1.0 | todas | 0.5 (texto), 1.0 (imagem) |
| `rotation` | graus | todas | `0` |
| `font_name`, `font_size` | uma das 14 fontes padrão do PDF, pontos | texto | `Helvetica`, `24` |
| `color`, `background` | `[r, g, b]` entre 0.0 e 1.0 | texto | cinza, sem fundo |
| `width`, `height` | pontos | imagem | tamanho natural (máx. 150) |

Posições:

```yaml
position: { mode: fixed, x: 300, y: 750 }            # ponto fixo, em pontos
position: { mode: random, margin: 36, seed: 7 }      # sorteada; seed é opcional
position: { mode: anchor, anchor: top-right, margin: 18 }
```

Na posição aleatória, a estampa inteira (já rotacionada) fica dentro da
margem; se ela não couber, o comando falha com código 2 em vez de cortá-la.

Âncoras: `top-left`, `top-center`, `top-right`, `center-left`, `center`,
`center-right`, `bottom-left`, `bottom-center`, `bottom-right`. A caixa da
estampa (sem rotação) fica encostada na âncora, respeitando a margem, qualquer
que seja o tamanho da página.

### Variáveis (`--var`)

Textos de estampa e valores de `--metadata` são templates: `{nome}` é
substituído pelo valor da variável `nome`. Disponível em `text`, `image`,
`combine` e `batch`.

```bash
pdfstamp text --input entrada.pdf --output saida.pdf \
  --text "Licenciado para {nome} <{email}>" \
  --var nome="Ana Souza" --var email=ana@example.com \
  --metadata Destinatario={email}
```

Variáveis embutidas (os nomes são reservados):

| Variável | Valor |
|---|---|
| `{page}`, `{page_count}` | página atual e total (só no texto das estampas) |
| `{doc_id}` | ID único desta cópia |
| `{date}`, `{datetime}` | data (`AAAA-MM-DD`) e data/hora local da execução |
| `{row}` | número da linha do CSV (só no `batch`) |

Use `{{` e `}}` para chaves literais.

As 14 fontes padrão do PDF cobrem o conjunto Windows-1252 (acentos do
português, `ç`, `ñ`, `€`…). Um texto com caracteres fora dele (`Ł`, `张`,
emojis) é rejeitado com código 2, em vez de sair como "■" — importante quando o
texto identifica o destinatário. Variável desconhecida, chave solta ou
sintaxe como `{a.b}`/`{a:>10}` é erro (código 2), detectado **antes** de
gravar qualquer arquivo.

### Várias cópias por página (`--count`)

`--count N` (ou `count: N` no YAML) estampa N cópias em posições sorteadas
independentes em cada página, o que dificulta apagar a marca. Exige
`--random`; o limite é 100.

```bash
pdfstamp text --input entrada.pdf --output saida.pdf --text "{nome}" --var nome=Ana \
  --random --count 6 --font-size 9 --opacity 0.2
```

### Fundo no texto (`--background`)

`--background r,g,b` (ou `background: [r, g, b]` no YAML) desenha um
retângulo atrás do texto, útil para rótulos legíveis sobre qualquer conteúdo.

### ID da cópia e rastreio (`--doc-id`, `--trace`)

Toda execução tem um `doc_id` (aleatório, ou o valor de `--doc-id`, com letras,
dígitos, `.`, `_` e `-`), disponível como `{doc_id}`. Com `--trace`, o PDF
recebe os metadados:

| Metadado | Conteúdo |
|---|---|
| `PdfStampDocID` | o `doc_id` |
| `PdfStampCreatedAt` | data/hora UTC (`2026-01-31T12:00:00Z`) |
| `PdfStampSourceSHA256` | SHA-256 do PDF de entrada |
| `PdfStampVersion` | versão do pdfstamp |

Colocar o `{doc_id}` também no texto visível permite identificar a cópia
mesmo se alguém apagar os metadados.

### Classificação TLP (`--classification`)

`--classification {tlp-red,tlp-amber-strict,tlp-amber,tlp-green,tlp-clear}`
aplica o rótulo TLP 2.0 oficial (texto colorido sobre fundo preto, cores do
FIRST) no canto superior direito de todas as páginas, por cima das demais
estampas, e grava o metadado `Classification` (ex.: `TLP:RED`). Disponível em
`text`, `image`, `combine` e `batch`.

### Lote por CSV (`batch`)

Gera uma cópia personalizada e rastreável por destinatário. Exemplo: o CSV
`alunos.csv` (UTF-8, com cabeçalho; delimitador `,`, `;` ou tab detectado
automaticamente ou definido com `--delimiter`)

```csv
AREA;GERENTE;E-mail
Seguranca;Ana Souza;ana@example.com
TI;José Ñandú;jose@example.com
```

com o `estampas.yaml`

```yaml
stamps:
  - type: text
    text: "{gerente} <{e_mail}> · {doc_id}"
    font_size: 9
    opacity: 0.25
    count: 6
    position: { mode: random }
  - type: text
    text: "Página {page}/{page_count} · cópia {row}"
    font_size: 8
    position: { mode: anchor, anchor: bottom-center, margin: 18 }
```

e o comando

```bash
pdfstamp batch --input aula.pdf --recipients alunos.csv --config estampas.yaml \
  --output-dir copias --filename "{row}_{gerente}.pdf" \
  --classification tlp-red --metadata Destinatario={e_mail}
```

produz `copias/1_Ana_Souza.pdf`, `copias/2_Jose_Nandu.pdf` e
`copias/manifest.csv`, e imprime em stdout o caminho de cada PDF gerado (ao
final do lote).

- **Colunas viram variáveis**: cabeçalhos são normalizados (sem acentos,
  minúsculos, outros caracteres viram `_`): `GERENTE` → `{gerente}`,
  `E-mail` → `{e_mail}`.
- **Nome dos arquivos**: `--filename` (padrão `{row}_{doc_id}.pdf`) aceita
  colunas, `--var`, `{row}` e `{doc_id}`; cada valor é reduzido a
  `[A-Za-z0-9_-]` (`../../etc` → `etc`), e o resultado não pode sair de
  `--output-dir` nem se repetir.
- **Rastreio sempre ligado**: cada cópia tem um `doc_id` próprio e os
  metadados de `--trace`.
- **Manifesto** (`--manifest`, padrão `<output-dir>/manifest.csv`): uma linha
  por cópia com `row`, `doc_id`, `output_file`, `output_sha256`,
  `source_sha256`, `created_at` e as colunas do destinatário. Células que
  começam com `=`, `+`, `-` ou `@` recebem `'` na frente, para não virarem
  fórmulas numa planilha. Guarde-o em local seguro: é ele que liga um
  `doc_id` vazado ao destinatário.
- **Tudo ou nada**: CSV, templates, textos que ficariam vazios em alguma linha e
  nomes de arquivo são validados antes de estampar; as cópias são geradas num
  diretório temporário e só publicadas (junto com o manifesto) se todas
  derem certo. Em qualquer falha (inclusive Ctrl+C), nenhum PDF novo aparece,
  PDFs com o mesmo nome que já existiam são restaurados e um manifesto anterior
  fica intacto. Destino sem permissão de escrita é detectado antes de começar.
- **Nada é sobrescrito por engano**: nenhuma cópia ou manifesto pode cair sobre
  o PDF de entrada, o CSV, o YAML, as imagens ou o `--log-file` — nem com
  diferença só de maiúsculas/minúsculas (macOS e Windows não as diferenciam).
- **Limites**: CSV de até 10 MiB, 10 000 linhas, 256 colunas e 1000 caracteres
  por campo, sem caracteres de controle.
- **Permissões**: `--output-dir` é criado com `0o700` se não existir; PDFs e
  manifesto são gravados com `0o600`.

### Metadados de rastreabilidade (`--metadata`)

Disponível em `text`, `image` e `combine`. `--metadata CHAVE=VALOR`
(repetível) mescla campos customizados aos metadados do PDF de saída, sem
apagar os já existentes — útil para registrar quem/quando/por que um
documento foi carimbado:

```bash
pdfstamp text --input entrada.pdf --output saida.pdf --text "APROVADO" \
  --metadata AuditID=REQ-2024-001 --metadata StampedBy=spacial
```

Chaves aceitam letras, dígitos, `_` e `-` (começando com uma letra, até 100
caracteres); valores vão até 1000 caracteres e não podem conter caracteres
de controle. Chaves repetidas são rejeitadas, assim como as que o próprio
pdfstamp grava (`PdfStamp*` e `Classification`), para que um rastro de
auditoria não possa ser forjado.

### PDFs protegidos por senha (`--password`)

Disponível em `text`, `image`, `combine` e `batch`. O PDF de entrada é
descriptografado em memória (a senha não é escrita em lugar nenhum: nem em
log, nem em stderr, nem no arquivo de auditoria).

```bash
# literal (visível no histórico do shell: evite em ambientes compartilhados)
pdfstamp text --input protegido.pdf --output saida.pdf --text "X" --password "senha123"

# variável de ambiente (recomendado)
export PDF_PASSWORD='senha123'
pdfstamp text --input protegido.pdf --output saida.pdf --text "X" --password env:PDF_PASSWORD

# arquivo (somente a 1ª linha; caminho relativo ao CWD, sem sair dele)
pdfstamp text --input protegido.pdf --output saida.pdf --text "X" --password file:.se/senha.txt
```

- Prefixos reservados `env:` e `file:`: para uma senha literal que comece com
  um deles, use `file:` ou `env:` de qualquer forma (o prefixo não tem escape).
- Se o PDF exigir senha e nenhuma for informada, a mensagem diz para usar
  `--password` e o código de saída é `2` (erro de uso); senha incorreta
  também é `2`. Uma senha por execução (no `batch`, vale para todos os
  documentos do lote).
- Se o PDF exigir apenas senha de dono ("permissões"), o pdfstamp abre com a
  senha de usuário vazia e remove a proteção.

### Saída protegida por senha (`--protect`)

O PDF **de saída** pode ser criptografado com AES-256 (`pypdf` +
`cryptography`): senha de abertura (usuário) e/ou senha de admin (dono).
Combina com `--password` para abrir o documento, trocar a senha e regravar
protegido.

```bash
# senha de abertura aleatória sorteada pelo pdfstamp (padrão)
pdfstamp text --input doc.pdf --output saida.pdf --text "X" --protect

# abertura com senha própria + admin aleatória; sem senha de admin
pdfstamp text --input doc.pdf --output saida.pdf --text "X" \
  --protect --protect-password env:MINHA_SENHA --no-owner-password

# abrir PDF protegido e trocar as senhas (T12 + T13)
pdfstamp text --input protegido.pdf --output novo.pdf --text "X" \
  --password env:ANTIGA --protect
```

- Senhas fornecidas aceitam os mesmos prefixos `env:`/`file:` de `--password`.
  Uma senha de admin própria também pode vir em `--owner-password`.
- Toda execução com `--protect` imprime no stdout uma tabela
  `documento | senha de abertura | senha de admin` **apenas com as senhas
  sorteadas pelo pdfstamp** — as fornecidas por você não são repetidas.
  Auditoria e manifesto registram somente o booleano `protected`.
- Sem senha de admin explícita, o pdfstamp gera uma (o documento continua
  administrável); use `--no-owner-password` para abrir mão disso.

### Listas e padrões de senhas (`--password-config`)

Um YAML em `--password-config` define listas literais e/ou padrões por
documento, com `defaults` (tamanho, alfabetos, `separate_by`):

```yaml
defaults:
  user: true
  owner: true
  length: 12
passwords:            # lista literal: cada PDF recebe a próxima senha
  user: [abc12345, def67890]
patterns:             # placeholders {seq}, {doc}, {password}
  owner: "ADM-{seq}-{password}"
```

- Padrões vazios viram lista literal; lista literal e padrão para o mesmo
  tipo são mesclados na mesma ordem (senhas válidas consomem posição,
  inválidas falham com exit 2 ao serem consumidas).
- No `batch`, `columns:` no YAML ou `--password-from-csv <col>` usa uma
  coluna do CSV como lista de senhas de abertura por linha.

```bash
pdfstamp batch --csv lista.csv --template tpl.pdf --output-dir saida/ \
  --protect --password-config senhas.yaml \
  --password-list saida/senhas.csv
```

- `--password-list <arquivo>` grava um CSV completo (`file,doc_id,
  user_password,owner_password`) com **todas** as senhas reais — é o canal de
  entrega para outro processo consumir (nunca é registrado em log).
- Em `batch`, `--protect` criptografa todos os PDFs do lote; a tabela de
  senhas sai no stdout e o manifesto ganha a coluna `protected`.
- Senha com menos de 8 caracteres, YAML inválido ou lista esgotada são erros
  de uso (exit 2).

### JavaScript na abertura (`--open-js`)

`--open-js=DOMINIO` grava no PDF finalizado (depois da estampagem e da
criptografia) uma ação de abertura que roda JavaScript no visualizador e tenta
abrir uma conexão com o domínio — o efeito observável é a **resolução DNS**
(o DOM de JS dos visualizadores PDF não tem HTTP/fetch; abrir a conexão já
resolve o nome). Útil como telemetria de abertura em redes fechadas.

```bash
# domínio fixo
pdfstamp text --input doc.pdf --output out.pdf --text "CONFIDENCIAL" \
  --open-js=coletor.example.com

# um subdomínio por cópia ({doc_id} vira o ID único da cópia)
pdfstamp batch --csv lista.csv --template tpl.pdf --output-dir saida/ \
  --open-js=doc-{doc_id}.coletor.example.com
```

- O domínio é validado com rigor (rótulos DNS, sem espaços/pontuação de URL/
  escapes); qualquer tentativa de injetar código é rejeitada com exit 2 **sem
  gravar arquivo**. O `{doc_id}` expandido é revalidado antes de montar o JS.
- `{doc_id}` aparece exatamente uma vez, como rótulo inteiro ou sufixo
  (`doc-{doc_id}.exemplo.com`); no `batch` cada cópia resolve um subdomínio
  próprio.
- O `--open-js` roda depois do `--protect`: o PDF continua protegido e a ação
  sobrevive à recriptografia.
- Em `batch`, falha de injeção em uma cópia não derruba o lote (manifesto
  registra `open_js=false`); `--open-js-strict` aborta com exit 1 nesses casos.
- O domínio **nunca** aparece no stdout nem no manifesto (só em log INFO).
- Rodar JS na abertura depende do visualizador (o Adobe Reader pergunta;
  muitos bloqueiam JS silenciosamente). É uma funcionalidade de coleta
  subjetiva a esse comportamento — e por isso também é um vetor a considerar:
  só use onde a política do documento permitir.

## Desenvolvimento

```bash
pytest --cov=pdfstamp --cov-fail-under=85
ruff check . && ruff format --check .
mypy src
bandit -r src -q
pip-audit
```

Consulte [docs/agents.md](docs/agents.md) para as convenções completas do repositório e
[AGENTS.md](AGENTS.md) / [docs/handoff/](docs/handoff/README.md) para o
protocolo de handoff entre agentes (tarefas, decisões de design e status).

## Licença

Este projeto é distribuído sob a licença [GPL-3.0-only](LICENSE).
