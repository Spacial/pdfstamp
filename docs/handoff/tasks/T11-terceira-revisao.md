# T11 — Correções da terceira rodada de revisão

- **Estado**: concluída
- **Depende de**: T10
- **Decisões**: D10, D13
- **Funcionalidade**: 1 (lote)

## Objetivo
A terceira rodada confirmou N1–N7, R01 e R13 como corrigidos (inclusive
visualmente, /Rotate 0/90/180/270/-90/450 com CropBox deslocado). Restaram:

## Achados
- [x] M1 (média, regressão T10) Destino que é um **diretório** com o nome do PDF
      (`saida/Ana.pdf/notes.txt`) é movido para o backup e apagado no sucesso.
      → rejeitar no plano (`UsageError`) e só fazer backup de arquivo comum.
- [x] M2 (baixa) Detecção de delimitador cai para `,` com uma linha inconsistente
      ou com amostra cortada no meio de uma linha → mensagens enganosas.
      → descartar linha parcial; escolher pela moda do nº de campos (maioria).
- [x] M3 (baixa, docs) Docstring de `write_private_file_atomically` promete não
      seguir symlink, mas o CLI resolve o link antes (comportamento igual ao
      anterior, 0o600 garantido). → corrigir o texto.

- [x] M4 (baixa, regressão de M2, achado na 4ª rodada) Vírgulas soltas nos valores
      venciam o cabeçalho de um CSV com `;`. → exigir que o cabeçalho concorde com a maioria.

## Log
- 2026-09-24 — Claude Opus 5.5 — M1: `_ensure_outputs_are_not_directories` no plano +
  backup só de `is_file()`. M2: `_complete_sample_lines` descarta a linha cortada;
  `_majority_field_count` usa a moda (exige maioria) em vez de consistência total.
  M3: docstring e complemento do D13 corrigidos. 650 testes; batch/security 100%.
- 2026-09-24 — Claude Opus 5.5 — 4ª rodada do revisor: M1–M3 confirmados e "nenhum
  achado de severidade média ou alta no ciclo inteiro"; M4 corrigido com teste. 651 testes.
