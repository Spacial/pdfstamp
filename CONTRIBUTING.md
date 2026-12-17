# Guia de contribuição

Bem-vindo! Ficamos contentes que você esteja interessado em contribuir com o
`pdfstamp`. Aceitamos contribuições de pessoas de todas as origens interessadas
em criar um bom software.

Se você tiver ideias de colaboração, abra uma issue no repositório.

## Issues

### Novas funcionalidades

Se você tem ideias ou sugestões de melhoria, abra uma issue no GitHub. Inclua
detalhes sobre a funcionalidade ou mudança e descreva os casos de uso que ela
habilitaria.

Pedidos de funcionalidade serão marcados com a tag `enhancement` e seu status
será atualizado nos comentários da issue.

### Bugs

Ao reportar um bug ou comportamento inesperado, descreva na issue os passos
para reproduzir o comportamento, incluindo a plataforma utilizada, os passos
seguidos e as mensagens de erro.

**Segurança:** nunca reporte vulnerabilidades publicamente. Veja a seção
"Segurança" de [`docs/agents.md`](docs/agents.md).

Bugs reproduzíveis serão marcados com a tag `bug` e seu status será atualizado
nos comentários da issue.

### Wontfix

Issues serão fechadas e marcadas com a tag `wontfix` se decidirmos que não
desejamos implementá-las, geralmente por estarem desalinhadas com a visão do
projeto ou fora do escopo. Comentaremos na issue com o raciocínio detalhado.

## Fluxo de contribuição

### Issues abertas

Se você está pronto para contribuir, comece olhando as issues abertas marcadas
com [`help wanted`](./issues?q=is%3Aopen+is%3Aissue+label%3A"help+wanted") ou
[`good first issue`](./issues?q=is%3Aopen+is%3Aissue+label%3A"good+first+issue").

Você pode comentar na issue para avisar que pretende trabalhar nela ou para
fazer perguntas.

### Fazendo mudanças

1. Faça um fork do repositório.

2. Crie um novo branch de funcionalidade.

3. Faça suas mudanças. Antes de qualquer commit ou PR, rode a suíte completa
   (todas as ferramentas estão no venv de desenvolvimento):

   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -e ".[dev]"

   pytest --cov=pdfstamp --cov-fail-under=85
   ruff check . && ruff format --check .
   mypy src
   bandit -r src -q
   pip-audit
   ```

4. Siga as convenções do repositório: commits atômicos no imperativo com o
   identificador da tarefa entre colchetes (ex.: `[T14] ...`); nunca use
   `--force`, `--no-verify` ou `--no-gpg-sign`; nunca commite segredos nem
   senhas reais em testes.

5. Abra um pull request descrevendo o que você fez. A CI executa Python
   3.10–3.13 em Linux e macOS a cada push e PR; o PR precisa passar em todas
   as versões.

6. Um mantenedor revisará seu pull request e poderá pedir mudanças.

## Diretrizes de código

Este é um projeto Python. Além da suíte acima:

* Siga as convenções PEP 8 (o `ruff format` cuida da formatação).
* Tipos estáticos em todo código novo (`mypy src` não pode acusar erros).
* `cli.py` não contém regra de negócio: só parsing, orquestração e exit codes.
* Funções com no máximo ~3 parâmetros; acima disso, use uma `dataclass`.
* Erros que chegam ao usuário nunca expõem caminho absoluto, comando shell ou
  traceback; exceções locais não herdam de builtins.

O guia completo e obrigatório está em [`docs/agents.md`](docs/agents.md) e o
protocolo de tarefas em [`docs/handoff/README.md`](docs/handoff/README.md).

## Licenciagem

Este projeto é licenciado sob a GNU General Public License v3.0 apenas
(GPL-3.0-only). Veja [LICENSE](LICENSE).

## Termos do colaborador

Obrigado pelo seu interesse neste projeto de código aberto. Ao fornecer uma
contribuição (código novo ou modificado, outra entrada, feedback ou sugestões
etc.) você concorda com estes Termos do Colaborador.

Você confirma que cada contribuição sua foi criada por você e que você é o
detentor dos direitos autorais. Também confirma que tem o direito de fornecer a
contribuição e que o faz sob a licença GPL-3.0-only.

Se você quiser contribuir com algo que não é criação sua, envie isso
separadamente, incluindo detalhes da sua origem e de qualquer licença ou outra
restrição (como patentes, marcas ou acordos relacionados).

Note também que este projeto é publicado com um
[Código de Conduta para Colaboradores](CODE_OF_CONDUCT.md) para garantir que
seja um lugar acolhedor para todos contribuírem. Ao participar deste projeto,
você concorda em seguir o Código de Conduta.
