# AGENTS.md

Ponto de entrada para **qualquer** agente de IA (Claude, Codex, Gemini, Copilot,
OpenCode etc.) ou pessoa que vá trabalhar neste repositório.

1. Leia [docs/agents.md](docs/agents.md) — regras obrigatórias de arquitetura,
   segurança, logging, testes e códigos de saída. Elas valem para todos os
   agentes, não só para o Claude.
2. Leia [docs/handoff/README.md](docs/handoff/README.md) — protocolo de handoff,
   quadro de status das tarefas e definição de pronto.
3. Leia [docs/handoff/DECISIONS.md](docs/handoff/DECISIONS.md) antes de alterar
   qualquer interface pública ou arquitetura.
4. Escolha a primeira tarefa `pendente` cujas dependências estejam `concluída`
   no quadro de status e siga a ficha dela em `docs/handoff/tasks/`.

Ambiente:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

Verificação completa (tudo deve passar antes de marcar uma tarefa como concluída):

```bash
pytest --cov=pdfstamp --cov-fail-under=85
ruff check . && ruff format --check .
mypy src
bandit -r src -q
pip-audit
```
