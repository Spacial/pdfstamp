# T08 — README e revisão crítica final

- **Estado**: concluída
- **Depende de**: T07
- **Decisões**: todas
- **Funcionalidade**: 1–5

## Objetivo
Documentação de usuário completa das funcionalidades novas e uma revisão
independente e rigorosa (idealmente feita por outro agente) contra o `docs/agents.md`.

## Critérios de aceite
- [x] README com seções: variáveis, `--count`, `--trace`/`--doc-id`,
      `--classification`, `batch` (com exemplo de CSV e de YAML), `background`/`anchor`.
- [x] Exemplo completo reproduzindo o caso de uso do `old/` (nome + email
      repetidos, rótulo TLP:RED, manifesto).
- [x] Revisão crítica registrada no Log abaixo; todo achado corrigido ou
      justificado.
- [x] Verificação completa verde.

## Log
- 2026-09-24 — Claude Opus 5.5 — README completo (variáveis, --count, --background,
  âncoras, --doc-id/--trace, --classification, batch com CSV/YAML de exemplo do caso
  de old/). Revisão visual do lote achou texto aleatório cortado nas bordas → D12.
  Revisão crítica independente (subagente, somente leitura) em 4 rodadas:
  1ª → 16 achados (T09); 2ª → 14 confirmados + 7 novos (T10); 3ª → N1–N7 confirmados
  + 3 novos (T11); 4ª → M1–M3 confirmados, nenhum achado médio/alto restante; o único
  achado baixo (M4) foi corrigido. Estado final: 651 testes, cobertura 99%,
  ruff/mypy/bandit/pip-audit limpos.

## Pendências conhecidas (fora de escopo, baixa prioridade)
- Fontes TTF para texto fora do Windows-1252 (hoje rejeitado com erro claro).
- `pdfstamp/__main__.py` sem cobertura e 3 linhas de `cli.py` (pré-existentes).
- Lote reprocessa o PDF de entrada por cópia (parse); o SHA-256 já é calculado 1x.
