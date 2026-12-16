# Changelog

Todas as mudanças relevantes deste projeto são documentadas neste arquivo.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o
projeto adere ao [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Unreleased]

## [0.1.0] - 2026-12-16
### Added
- CLI `pdfstamp` para estampar PDFs com texto (`text`), imagem (`image`) e
  configurações YAML com múltiplas estampas (`combine`).
- Seleção de páginas (`--pages`), posição fixa, aleatória (`--random`,
  `--seed`, `--count`), âncoras de canto e fundo de texto.
- Motor de templates próprio (`{variável}`, `{page}`, `{page_count}`,
  `{doc_id}`, `{row}`) com `--var`.
- Rastreabilidade: metadados customizados (`--metadata`), ID único por cópia
  (`--doc-id`), metadados de rastreio (`--trace`) e rótulos de classificação
  TLP 2.0 (`--classification`).
- Geração em lote (`batch`) a partir de CSV, com manifesto CSV, nomes de
  arquivo seguros, escrita atômica "tudo ou nada" e permissões restritas.
- Suporte a PNG, JPG e SVG (com `defusedxml`) e validações de segurança para
  caminhos e entradas.
- Registro de logs com mascaramento de segredos (`--log-file`, `-v`).

### Security
- Dependências atualizadas para corrigir vulnerabilidades conhecidas:
  Pillow 13 e svglib 2.

[Unreleased]: https://github.com/Spacial/pdfstamp/compare/0.1.0...HEAD
[0.1.0]: https://github.com/Spacial/pdfstamp/releases/tag/0.1.0
