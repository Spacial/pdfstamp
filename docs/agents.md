# Guia obrigatório para agentes

Guia para **qualquer** agente de IA (Claude, Codex, Gemini, Copilot, OpenCode etc.)
ou pessoa que vá trabalhar neste repositório. Leia antes de qualquer alteração.
Este arquivo era o `CLAUDE.md` da raiz; foi movido para `docs/` para centralizar
a documentação. O ponto de entrada genérico é [`AGENTS.md`](../AGENTS.md) na raiz.

## Visão geral

CLI em Python para Linux e macOS. Nome do pacote: `pdfstamp`.

- Python **>= 3.11**
- Plataformas suportadas: **Linux e macOS**. Windows **pode** ser suportado — mas não é prioritário.
- Ponto de entrada: `pdfstamp` → `pdfstamp.cli:main`

## Objetivo

Quero que você construa um software para salvar carimbar PDFS. Ele deve ser perfeito, cada funcionalidade com qualidade AAA, em todos os aspectos da aplicação. A aplicação deve receber um arquivo PDF, e com isso ela vai gerar marcas textuais nas páginas. Deve haver a opção de marcar uma ou todas as páginas. Deve ter a opção de passar um arquivo de imagem (png, jpg ou svg) e estampar conforme uma ou mais páginas. Deve ter a opção de local x,y fixo na página ou aleatório (para cada vez que for estampar/carimbar). Deve ter a opção de combinar arquivos de imagens e textos, fixos e aleatórios conforme a página. Deve ter uma opção de incluir metadados específicos, para rastreabilidade.

Crie sub-agentes e tenha sub-agentes cuidado de cada parte individualmente, assim a aplicação seja totalmente perfeita. Você deve repetir (/loop) em cada item e ter um sub-agente verificando para garantir que a qualidade fique AAA. Cada sub-agente separado deve ser um crítico muito feroz, caso não apareça ser uma aplicação de qualidade AAA, ele deve continuar até alcançar.

Execute iterativamente (em /loop) até atingir um resultado considerado totalmente perfeito. Realizar fan-out para subagentes e executar utilizando UltraCode.

## Estrutura

```
src/pdfstamp/
  __init__.py
  __main__.py        # permite `python -m pdfstamp`
  cli.py             # parsing de argumentos e orquestração; SEM regra de negócio
  logging_config.py  # configuração única de logging
  security.py        # validação de entrada, caminhos, permissões
  core/              # regra de negócio pura, sem I/O de terminal
                     # (stamps, metadata, protection, passwords, batch,
                     #  open_js — baliza JavaScript de abertura, D17)
tests/
  unit/
  integration/
pyproject.toml
```

Regra: `pdfstamp.py` só traduz argumentos em chamadas para `core/` e converte exceções em códigos de saída. Lógica fica em `core/`, que deve ser testável sem subprocessos.

## Comandos

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pytest                          # todos os testes
pytest --cov=pdfstamp --cov-fail-under=85
ruff check . && ruff format --check .
mypy src
bandit -r src -q                # análise estática de segurança
pip-audit                       # vulnerabilidades em dependências
```

Antes de considerar uma tarefa concluída, **todos** os comandos acima devem passar.

## Logging

Níveis expostos ao usuário: `debug`, `info`, `warning`, `critical` (o `error` do stdlib continua disponível internamente).

- Flag: `--log-level {debug,info,warning,critical}` — padrão `warning`.
- Variável de ambiente: `PDFSTAMP_LOG_LEVEL` (a flag tem precedência).
- Flag opcional `--log-file PATH` grava também em arquivo, criado com permissão `0o600`.
- Logs vão para **stderr**; **stdout** é reservado à saída do programa (para permitir pipes).
- Configure logging **uma vez**, em `logging_config.configure_logging()`, chamada só em `cli.main()`.
- Em cada módulo: `logger = logging.getLogger(__name__)`. Nunca use `print()` para diagnóstico.
- Use formatação lazy: `logger.info("Processando %s", nome)`, não f-strings.
- **Nunca** registre segredos, tokens, senhas, cabeçalhos de autorização ou conteúdo sensível, nem em `debug`. Use `security.mask_secret()` quando precisar referenciar um.
- O domínio do baliza de abertura (`--open-js`, D17) é dado de coleta: nunca vai ao stdout nem ao manifesto (só o booleano `open_js`); aparece apenas em log INFO.

## Segurança (obrigatório)

1. **Execução de processos**: `subprocess.run([...], shell=False, check=True, timeout=...)` sempre com lista de argumentos. `shell=True`, `os.system` e `os.popen` são proibidos.
2. **Código dinâmico**: proibido `eval`, `exec`, `pickle` com dados externos e `yaml.load` (use `yaml.safe_load`).
3. **Caminhos**: todo caminho vindo do usuário passa por `security.resolve_safe_path()`, que resolve symlinks e impede escapar do diretório base (path traversal).
4. **Arquivos criados**: permissões restritivas (`0o600` arquivos, `0o700` diretórios). Arquivos temporários só via `tempfile` (`mkstemp`/`TemporaryDirectory`), nunca nomes previsíveis em `/tmp`.
5. **Segredos**: lidos de variáveis de ambiente ou do keychain do sistema; nunca hardcoded, nunca em argumentos de linha de comando (aparecem no `ps`), nunca commitados. Para entrada interativa, `getpass.getpass()`. A senha de PDF protegido (`--password`, D15) aceita `env:`/`file:` exatamente por isso; o valor nunca aparece em logs, stderr, audit log nem metadados. A saída protegida (`--protect`, D16) criptografa em AES-256; senhas sorteadas aparecem só no relatório do stdout, e a lista completa (`--password-list`) é o único canal de entrega persistente — audit log e manifesto registram apenas o booleano `protected`.
6. **Privilégios**: o CLI não deve exigir root. Se `os.geteuid() == 0` sem necessidade, emitir `warning`.
7. **Entrada**: validar tipo, tamanho e formato no limite (argparse + validadores). Rejeitar em vez de "consertar". O domínio do baliza de abertura (`--open-js`, D17) passa por validador estrito que rejeita qualquer caractere capaz de escapar da cadeia literal do PDF; tentativa de injeção é exit 2 sem gravar arquivo. O JS gravado é sempre o do modelo fixo do programa — conteúdo externo nunca vira código.
8. **Rede** (se houver): TLS verificado (nunca `verify=False`), timeouts explícitos.
9. **Erros**: mensagens ao usuário sem stack trace nem detalhes internos; stack trace só em `debug`.
10. **Dependências**: mínimas, com versão fixada em lock; `pip-audit` deve passar.

## Códigos de saída

| Código | Significado |
|---|---|
| 0 | sucesso |
| 1 | erro de execução esperado (tratado) |
| 2 | uso incorreto / argumento inválido |
| 130 | interrompido pelo usuário (Ctrl+C) |

## Clean code

- Funções pequenas, com uma responsabilidade; se precisar de "e" para descrever, divida.
- Nomes que revelam intenção; sem abreviações obscuras nem números mágicos (use constantes).
- Type hints em todo código público; `mypy` sem erros.
- Máximo ~3 parâmetros por função; acima disso, use `dataclass`.
- Sem efeitos colaterais escondidos; I/O nas bordas, lógica pura no núcleo.
- Exceções específicas (hierarquia em `pdfstamp.errors`); nunca `except Exception: pass`.
- Sem código comentado nem `TODO` sem issue associada.
- Docstrings explicam o **porquê**, não o óbvio.
- Prefira composição a herança; injete dependências (facilita testes).
- DRY com bom senso: duplicação é melhor que abstração errada.

## Testes

- Framework: `pytest` (+ `pytest-cov`). Cobertura mínima: **85%**; módulos `security.py` e `logging_config.py`: **100%**.
- Toda correção de bug vem com teste que falhava antes.
- Estrutura AAA (Arrange, Act, Assert); um comportamento por teste; nome descreve o comportamento (`test_rejects_path_outside_base_dir`).
- Use `tmp_path`, `monkeypatch` e `caplog`; nunca toque em arquivos reais do usuário nem em rede real.
- Obrigatório testar: cada nível de log, precedência flag > env, permissões de arquivos criados, path traversal (incluindo via symlink), mascaramento de segredos, códigos de saída.
- Testes específicos de plataforma: `@pytest.mark.skipif(sys.platform not in ("linux", "darwin"), ...)`.
- CI roda em `ubuntu-latest` e `macos-latest`.

## Ao trabalhar neste repositório, o agente deve

- Rodar testes e linters após cada alteração e relatar o resultado real.
- Não adicionar dependências sem justificar no PR.
- Não enfraquecer regras de segurança nem reduzir a cobertura para "fazer passar".
- Perguntar antes de mudar a interface pública do CLI (flags, códigos de saída).
