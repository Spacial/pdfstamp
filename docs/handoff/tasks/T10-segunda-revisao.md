# T10 — Correções da segunda rodada de revisão

- **Estado**: concluída
- **Depende de**: T09
- **Decisões**: D13, D14 (nova)
- **Funcionalidade**: 1–5 (robustez)

## Objetivo
A segunda rodada do revisor confirmou 14/16 correções da T09 e achou 2 parciais
(R01, R13) e regressões introduzidas pela própria T09. Corrigir todas, com teste.

## Achados
- [x] N1 (média-alta, regressão R09) `transfer_rotation_to_content` não move `/Annots`:
      links/formulários ficam fora do lugar em páginas com `/Rotate`. → não alterar a
      página; aplicar a rotação ao overlay (D14).
- [x] N2 (média-alta, regressão R13) `csv.Sniffer` só no cabeçalho prefere `,`:
      `E-mail;Nome, Sobrenome;Cargo` (Excel pt-BR) é lido com o delimitador errado.
      → escolher o delimitador que dá o maior número consistente de campos nas
      primeiras linhas.
- [x] N3 (média, regressão D13) Rollback apaga PDF pré-existente sobrescrito por
      `os.replace`; diretório do manifesto sem permissão de escrita só falha no fim.
      → fazer backup dos destinos em staging e restaurar; checar escrita no plano.
- [x] N4 (baixa-média, resto de R01) Hardlink entrada/saída no modo simples trunca a
      entrada. → `os.path.samefile` + gravação via temporário e `os.replace`.
- [x] N5 (baixa-média, resto de R01) NFC vs NFD (APFS) passam na comparação.
      → normalizar Unicode em `path_identity_key`.
- [x] N6 (baixa) Lote que falha deixa diretórios intermediários criados.
- [x] N7 (baixa) Ctrl+C durante a publicação deixa publicação parcial.
      → rollback com `except BaseException`.

## Log
- 2026-09-24 — Claude Opus 5.5 — N1: `_page_frame` gira/translada o overlay
  (`merge_transformed_page`) sem tocar na página; testado para 90/180/270 com link
  preservado e conferido visualmente no Quick Look (`sips` ignora /Rotate — não use
  para checar rotação). N2: `detect_delimiter` escolhe o candidato com maior
  número consistente de campos nas 20 primeiras linhas (sem Sniffer). N3/N6/N7:
  `_publish` com backup em `staging/anteriores`, rollback em BaseException,
  `_staging_directory` (contextmanager), `ensure_private_directory` devolve os
  diretórios criados, checagem de escrita no plano. N4/N5: `refers_to_same_file`
  (identidade NFD+casefold ou `samefile`) e `_write_pdf` via
  `write_private_file_atomically`. 645 testes, cobertura 99%, batch/security 100%.
