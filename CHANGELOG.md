# Changelog

All relevant changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-16
### Added
- `pdfstamp` CLI for stamping PDFs with text (`text`), images (`image`) and
  YAML configurations with multiple stamps (`combine`).
- Page selection (`--pages`), fixed and random positions (`--random`,
  `--seed`, `--count`), corner anchors and text background.
- Own templating engine (`{variável}`, `{page}`, `{page_count}`,
  `{doc_id}`, `{row}`) with `--var`.
- Traceability: custom metadata (`--metadata`), a unique ID per copy
  (`--doc-id`), tracking metadata (`--trace`) and TLP 2.0 classification
  labels (`--classification`).
- Batch generation (`batch`) from a CSV, with a CSV manifest, safe file names,
  "all or nothing" atomic writing and restricted permissions.
- Support for PNG, JPG and SVG (with `defusedxml`) and security validations for
  paths and inputs.
- Logging with secret masking (`--log-file`, `-v`).

### Security
- Dependencies updated to fix known vulnerabilities:
  Pillow 13 and svglib 2.

[Unreleased]: https://github.com/Spacial/pdfstamp/compare/0.1.0...HEAD
[0.1.0]: https://github.com/Spacial/pdfstamp/releases/tag/0.1.0
