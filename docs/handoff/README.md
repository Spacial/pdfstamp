# Handoff de trabalho

Este diretório permite que o trabalho seja interrompido e retomado por **qualquer**
agente de IA ou pessoa, sem depender do histórico de uma conversa. Todo o estado
necessário vive aqui e no git.

## Objetivo do ciclo atual

Trazer para o `pdfstamp` as ideias úteis dos protótipos em `old/` (`cria_marca.sh`,
`pdf_meta_stamp.py`), reimplementadas com a qualidade exigida por
[`docs/agents.md`](agents.md):

| # | Funcionalidade | Tarefas |
|---|---|---|
| 1 | Lote por CSV: um PDF por destinatário | T07 |
| 2 | Variáveis no texto do carimbo (`{nome}`, `{email}`…) | T02 |
| 3 | Várias ocorrências por página (`--count`) | T04 |
| 4 | `doc_id` único por cópia + metadados de rastreio | T03 |
| 5 | Presets de classificação TLP (RED/AMBER/GREEN/CLEAR) | T05, T06 |

## Quadro de status

Estados possíveis: `pendente` · `em andamento` · `concluída` · `bloqueada`.

Além das tarefas numeradas, há a ficha
[HANDOFF-EXCEPTIONS.md](HANDOFF-EXCEPTIONS.md) — análise de tratamento de
exceções, concluída em 2026-12-17 (pendências P1/P2 fechadas ou decididas;
decisão de manter `PageSelectionError(UsageError)` documentada lá).

| Tarefa | Título | Depende de | Estado | Commit |
|---|---|---|---|---|
| [T01](tasks/T01-fundacao.md) | Fundação: `StampOptions`, exclusão de `old/` | — | concluída | `git log --grep '\[T01\]'` |
| [T02](tasks/T02-templates.md) | Motor de templates e `--var` | T01 | concluída | `git log --grep '\[T02\]'` |
| [T03](tasks/T03-rastreabilidade.md) | `doc_id`, `--trace` e `StampJob` | T02 | concluída | `git log --grep '\[T03\]'` |
| [T04](tasks/T04-repeticoes.md) | Repetições por página (`--count`) | T01 | concluída | `git log --grep '\[T04\]'` |
| [T05](tasks/T05-fundo-e-ancoras.md) | Fundo de texto e posição ancorada | T04 | concluída | `git log --grep '\[T05\]'` |
| [T06](tasks/T06-classificacao-tlp.md) | Presets de classificação TLP | T03, T05 | concluída | `git log --grep '\[T06\]'` |
| [T07](tasks/T07-lote-csv.md) | Comando `batch` (CSV + manifesto) | T03, T06 | concluída | `git log --grep '\[T07\]'` |
| [T08](tasks/T08-documentacao-e-revisao.md) | README e revisão crítica final | T07 | concluída | `git log --grep '\[T08\]'` |
| [T09](tasks/T09-correcoes-revisao.md) | Correções da revisão crítica (R01–R16) | T08 | concluída | `git log --grep '\[T09\]'` |
| [T10](tasks/T10-segunda-revisao.md) | Correções da 2ª rodada de revisão (N1–N7) | T09 | concluída | `git log --grep '\[T10\]'` |
| [T11](tasks/T11-terceira-revisao.md) | Correções da 3ª rodada de revisão (M1–M3) | T10 | concluída | `git log --grep '\[T11\]'` |
| [T12](tasks/T12-pdfs-protegidos.md) | PDFs protegidos por senha (`--password`) | T01 | concluída | `git log --grep '\[T12\]'` |
| [T13](tasks/T13-saida-protegida.md) | Saída protegida por senha (abertura/dono) + senhas aleatórias | T12 | concluída | `git log --grep '\[T13\]'` |
| [T14](tasks/T14-js-abertura.md) | JavaScript na abertura com resolução DNS (`--open-js`) | T13 | concluída | `git log --grep '\[T14\]'` |

> Ao mudar um estado, edite **esta tabela** e a seção "Log" da ficha da tarefa no
> mesmo commit. Para achar o commit de uma tarefa: `git log --grep '\[T0X\]'`.

## Protocolo

1. **Pegar uma tarefa**: escolha a primeira `pendente` com dependências
   `concluída`. Mude para `em andamento` e registre no Log da ficha quem/quando.
2. **Antes de codar**: leia a ficha inteira, as decisões referenciadas em
   [DECISIONS.md](DECISIONS.md) e os arquivos listados em "Arquivos".
3. **Durante**: siga TDD (teste que falha → implementação → refatoração). Um
   commit por tarefa (ou mais, se grande), mensagem iniciando com `[T0X]`.
4. **Interrompido no meio?** Antes de parar, escreva no Log da ficha: o que foi
   feito, o que falta, e qualquer armadilha descoberta. Faça commit mesmo parcial
   (testes devem continuar passando; se não passarem, marque `bloqueada` e diga
   por quê).
5. **Concluir**: todos os critérios de aceite marcados, a verificação completa
   passando (abaixo), estado `concluída` no quadro.
6. **Mudou uma decisão?** Registre uma nova entrada em `DECISIONS.md` — nunca
   reescreva uma decisão antiga silenciosamente.

## Definição de pronto (vale para toda tarefa)

- [ ] Critérios de aceite da ficha atendidos, cada um com teste automatizado.
- [ ] `pytest --cov=pdfstamp --cov-fail-under=85` passa; `security.py` e
      `logging_config.py` continuam em 100%; módulos novos do `core/` em 100%.
- [ ] `ruff check . && ruff format --check .`, `mypy src`, `bandit -r src -q`,
      `pip-audit` limpos.
- [ ] Nenhuma regra de segurança de [`docs/agents.md`](agents.md) enfraquecida.
- [ ] `cli.py` continua sem regra de negócio (só parsing, orquestração e exit codes).
- [ ] Funções com no máximo ~3 parâmetros (acima disso, `dataclass`).
- [ ] README atualizado se a interface pública mudou.

## Mapa rápido do código

```
src/pdfstamp/cli.py              argparse → chamadas ao core → exit codes
src/pdfstamp/core/models.py      specs imutáveis (texto, imagem, posição, páginas)
src/pdfstamp/core/config.py      YAML (já carregado) → specs validadas
src/pdfstamp/core/pdf_processor.py  lê PDF, aplica estampas, grava (StampOptions)
src/pdfstamp/core/geometry.py    fixa / aleatória / ancorada → coordenadas
src/pdfstamp/core/text_stamp.py  overlay de texto (reportlab)
src/pdfstamp/core/image_stamp.py overlay de imagem + validação anti-XXE
src/pdfstamp/core/metadata.py    --metadata CHAVE=VALOR
src/pdfstamp/core/templating.py  (T02) {variavel} seguro, sem str.format
src/pdfstamp/core/job.py         (T03) StampJob/run_job: variáveis embutidas e rastreio
src/pdfstamp/core/presets.py     (T06) classificação TLP
src/pdfstamp/core/batch.py       (T07) CSV de destinatários, nomes de arquivo, manifesto
```
