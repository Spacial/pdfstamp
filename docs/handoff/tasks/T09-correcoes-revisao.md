# T09 — Correções da revisão crítica

- **Estado**: concluída
- **Depende de**: T08
- **Decisões**: D10, D12, D13 (nova)
- **Funcionalidade**: 1–5 (robustez)

## Objetivo
Corrigir os 16 achados da revisão crítica independente feita na T08 (todos
reproduzidos pelo revisor). Cada item corrigido ganha teste que falhava antes.

## Achados (do mais grave ao menos grave)
- [x] R01 (alta) Lote sobrescreve o PDF de entrada quando o nome só difere em
      maiúsculas (APFS/NTFS). Também `text --input Doc.pdf --output doc.pdf`.
- [x] R02 (alta) Nomes gerados que só diferem em maiúsculas passam na checagem de
      duplicidade; a 2ª cópia sobrescreve a 1ª e o manifesto fica errado.
- [x] R03 (alta) Texto fora do Latin-1/cp1252 (`Łukasz`, `张伟`) vira "■" em silêncio.
- [x] R04 (média-alta) "Validação total antes de gravar" não vale para erros que só
      surgem em `run_job` (âncora que não cabe, colisão de metadado, PDF inválido):
      PDFs parciais e manifesto antigo truncado. → gravar em diretório temporário e
      publicar tudo só no fim (D13).
- [x] R05 (média) Manifesto pode sobrescrever o CSV, o YAML, imagens ou o log.
- [x] R06 (média) Checagem de colunas duplicadas O(n²) (DoS); sem limite de colunas.
- [x] R07 (média) NaN/inf em números (margem, fonte, rotação…) → "Erro inesperado".
- [x] R08 (média) `--output-dir` apontando para arquivo → "Erro inesperado" com caminho absoluto.
- [x] R09 (média) Âncoras/TLP ignoram origem do MediaBox/CropBox e `/Rotate`.
- [x] R10 (baixa) Diretórios intermediários de `--output-dir` criados com 0o755.
- [x] R11 (baixa) `output_file` do manifesto não neutralizado; slug aceita `-` inicial.
- [x] R12 (baixa) Modo simples permite forjar `PdfStamp*`/`Classification` via `--metadata`.
- [x] R13 (baixa) Detecção de delimitador ignora aspas.
- [x] R14 (baixa) SHA-256 da entrada recalculado por cópia no lote.
- [x] R15 (baixa) Funções com > 3 parâmetros (`_plan_copy`, `_align`, `render_image_overlay`).
- [x] R16 (baixa) Testes faltantes para os itens acima.

## Log
- 2026-09-24 — Claude Opus 5.5 — Todos os 16 achados corrigidos, cada um com teste:
  R01/R02/R05 `security.path_identity_key` (casefold) em entrada/saídas/manifesto/
  arquivos protegidos (`BatchJob.protected_paths`: CSV, YAML, log; imagens vêm das
  estampas) e `StampJob` recusa saída == entrada. R03 `TextStampSpec` exige texto
  codificável em cp1252 (exceto Symbol/ZapfDingbats). R04 lote tudo-ou-nada (D13):
  staging `mkdtemp` em `--output-dir`, publicação com `os.replace`, rollback se o
  manifesto falhar, manifesto via `security.write_private_text_atomically`
  (substituiu `open_private_text_file`). R06 `Counter` + `MAX_RECIPIENT_COLUMNS=256`.
  R07 `math.isfinite` nos modelos. R08 `ExecutionError` só com o nome. R09
  `_prepare_page`: `transfer_rotation_to_content` + origem do CropBox via
  `merge_transformed_page`. R10 cada componente novo 0o700. R11 slug remove `-`/`_`
  das pontas e todas as células do manifesto são neutralizadas. R12 chaves
  `PdfStamp*`/`Classification` reservadas em `parse_metadata_pairs`. R13
  `csv.Sniffer` no cabeçalho. R14 `StampJob.source_sha256` pré-calculado 1x.
  R15 `OverlayTarget`, `ValidatedImage`, `_RowInput`, `_align(lengths)`.
  Mudança visível: no `batch`, stdout só lista os caminhos ao final. 620 testes,
  cobertura 99,56%; ruff/mypy/bandit/pip-audit limpos.
