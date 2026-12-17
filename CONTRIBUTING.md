# Contributing guide

Welcome! We are glad you are interested in contributing to
`pdfstamp`. We welcome contributions from people of all backgrounds who are
interested in building good software.

If you have collaboration ideas, open an issue in the repository.

## Issues

### New features

If you have ideas or improvement suggestions, open an issue on GitHub. Include
details about the feature or change and describe the use cases it would enable.

Feature requests are labeled with the `enhancement` tag and their status is
updated in the issue comments.

### Bugs

When reporting a bug or unexpected behavior, describe in the issue the steps to
reproduce the behavior, including the platform used, the steps followed, and the
error messages.

**Security:** never report vulnerabilities publicly. See the "Security" section
of [`docs/agents.md`](docs/agents.md).

Reproducible bugs are labeled with the `bug` tag and their status is updated in
the issue comments.

### Wontfix

Issues are closed and labeled with the `wontfix` tag if we decide we do not want
to implement them, usually because they are misaligned with the project's vision
or out of scope. We will comment on the issue with the detailed reasoning.

## Contribution flow

### Open issues

If you are ready to contribute, start by looking at open issues labeled with
[`help wanted`](./issues?q=is%3Aopen+is%3Aissue+label%3A"help+wanted") or
[`good first issue`](./issues?q=is%3Aopen+is%3Aissue+label%3A"good+first+issue").

You can comment on the issue to say you intend to work on it, or to ask
questions.

### Making changes

1. Fork the repository.

2. Create a new feature branch.

3. Make your changes. Before any commit or PR, run the full suite (all the
   tools are in the development venv):

   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -e ".[dev]"

   pytest --cov=pdfstamp --cov-fail-under=85
   ruff check . && ruff format --check .
   mypy src
   bandit -r src -q
   pip-audit
   ```

4. Follow the repository's conventions: atomic commits in the imperative with
   the task identifier in brackets (e.g. `[T14] ...`); never use `--force`,
   `--no-verify` or `--no-gpg-sign`; never commit secrets or real passwords in
   tests.

5. Open a pull request describing what you did. CI runs Python 3.10–3.13 on
   Linux and macOS for every push and PR; the PR must pass on all versions.

6. A maintainer will review your pull request and may request changes.

## Code guidelines

This is a Python project. In addition to the suite above:

* Follow the PEP 8 conventions (`ruff format` takes care of formatting).
* Static types in all new code (`mypy src` must not report errors).
* `cli.py` contains no business logic: only parsing, orchestration and exit
  codes.
* Functions with at most ~3 parameters; beyond that, use a `dataclass`.
* Errors that reach the user never expose an absolute path, shell command, or
  traceback; local exceptions do not inherit from builtins.

The complete, mandatory guide is in [`docs/agents.md`](docs/agents.md) and the
task protocol in [`docs/handoff/README.md`](docs/handoff/README.md).

## Licensing

This project is licensed under the GNU General Public License v3.0 only
(GPL-3.0-only). See [LICENSE](LICENSE).

## Contributor terms

Thank you for your interest in this open source project. By providing a
contribution (new or modified code, other input, feedback or suggestions, etc.)
you agree to these Contributor Terms.

You confirm that each of your contributions was created by you and that you hold
its copyright. You also confirm that you have the right to provide the
contribution and that you do so under the GPL-3.0-only license.

If you want to contribute something that is not your own creation, submit it
separately, including details of its origin and of any license or other
restriction (such as patents, trademarks, or related agreements).

Note also that this project is published with a
[Contributor Code of Conduct](CODE_OF_CONDUCT.md) to make sure it is a welcoming
place for everyone to contribute. By participating in this project, you agree to
follow the Code of Conduct.
