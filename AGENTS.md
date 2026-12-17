# AGENTS.md

Entry point for **any** AI agent (Claude, Codex, Gemini, Copilot,
OpenCode, etc.) or person working in this repository.

1. Read [docs/agents.md](docs/agents.md) — mandatory rules for architecture,
   security, logging, testing, and exit codes. They apply to every agent,
   not just Claude.
2. Read [docs/handoff/README.md](docs/handoff/README.md) — handoff protocol,
   task status board, and Definition of Done.
3. Read [docs/handoff/DECISIONS.md](docs/handoff/DECISIONS.md) before changing
   any public interface or architecture.
4. Pick the first `pending` task whose dependencies are `completed` in the
   status board and follow its task sheet in `docs/handoff/tasks/`.

Environment:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

Full verification (everything must pass before marking a task as completed):

```bash
pytest --cov=pdfstamp --cov-fail-under=85
ruff check . && ruff format --check .
mypy src
bandit -r src -q
pip-audit
```
