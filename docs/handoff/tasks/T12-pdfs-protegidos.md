# T12 — Abrir e regravar PDFs protegidos por senha

- **Estado**: concluída
- **Depende de**: — (T01–T11 concluídas)
- **Decisões**: D05, D12, D14; nova decisão necessária (ver "Decisões a registrar")
- **Funcionalidade**: #1 (objetivo do ciclo atual no README: "PDFs protegidos por senha")

## Objetivo
Permitir estampar PDFs abertos com senha de usuário — regravando a saída sem
proteção — e dar ao usuário uma mensagem de uso clara (código 2) quando o PDF
exige senha e nenhuma foi informada, em vez do erro genérico "PDF inválido".

## Contexto
O `old/` abria PDFs protegidos com `pikepdf.PasswordError` → `open(fn,
password=senha)` e salvava sem encryption. O PDFStamp atual abre com `mode='rb'`
e qualquer falha vira `InvalidPdfError` → código 1, sem indicar que o problema é
senha e sem meio de fornecê-la.

Pontos não óbvios:

1. **Senha nunca vai para CLI nem log** (regra do docs/agents.md: segredos não vão
   para log). A flag deve aceitar `=` (literal), `file:` (arquivo) e `env:`
   (variável de ambiente), no estilo `curl --netrc-file`, para permitir uso sem
   expor a senha no histórico de shell nem em `ps`.
2. `pikepdf.open(password=...)` aceita tanto senha de usuário quanto de
   owner; após `save()` **sem** `encryption=`, o PDF sai descriptografado —
   decisão de produto já tomada em `old/` (a cópia estampada é a entregável,
   não precisa permanecer protegida).
3. A classe de erro nova deve ser **subclasse de `UsageError`** (código 2):
   falta de senha é erro de argumentos, análogo a `PageSelectionError` (D na
   ficha de exceções de 2026-12-16). Já falta de arquivo é erro de ambiente
   (`ExecutionError`), não muda.
4. Em batch, uma senha só faz sentido por execução inteira (o CSV é dos
   destinatários, não de senhas). PDFs com **senhas diferentes** seguem fora de
   escopo.
5. A abertura ocorre em dois caminhos: `reader=` (PDF aberto pelo chamador —
   a senha é responsabilidade de quem abriu) e `source=` (o core abre; é aqui
   que a senha se aplica). `core/batch.py` propaga `source` para `_plan` →
   `core.stamp`.

## Contrato (interface)

```python
# core/document.py
def open_pdf(source: Path, *, password: str | None = None) -> pikepdf.Pdf
# password é repassado a pikepdf.open(password=...).

# errors.py
class PasswordRequiredError(UsageError):
    """PDF exige senha e nenhuma foi informada ou a senha informada é inválida."""

# core/document.py — em vez do InvalidPdfError genérico quando a causa for
# pikepdf.PasswordError:
#   senha ausente   -> PasswordRequiredError("PDF protegido por senha: use --password")
#   senha incorreta -> PasswordRequiredError("senha do PDF incorreta")
# Outras PasswordError/PdfError continuam -> InvalidPdfError.

# cli.py — flag nova em `apply` e `batch`:
#   --password  TEXT   senha do PDF de entrada; aceita literal,
#                      file:<caminho> (conteúdo do arquivo, sem newline final)
#                      ou env:<NOME>  (valor da variável de ambiente)
# A senha não é ecoada em nenhuma mensagem/log; valida-se apenas presença.

# core/batch.py
@dataclass(frozen=True)
class BatchOptions:
    ...
    password: str | None = None    # repassado a open_pdf em _plan
```

`render_stamps`, `stamp_pdf` e afins **não** mudam de assinatura: quem abre o
PDF é `open_pdf`; as funções puras continuam recebendo `reader`/`source`.

## Arquivos
- Criar: nada obrigatório (extensão dos módulos existentes).
- Alterar: `src/pdfstamp/errors.py`, `src/pdfstamp/core/document.py`,
  `src/pdfstamp/core/stamp.py` (thread de `password` no caminho `source=`),
  `src/pdfstamp/core/batch.py` (`BatchOptions.password`), `src/pdfstamp/cli.py`
  (flag `--password` + resolução de `file:`/`env:`), `tests/`, `README.md`,
  `docs/agents.md` (seção "Uso" de apply/batch), `docs/handoff/DECISIONS.md`,
  `docs/handoff/README.md`.

## Critérios de aceite
- [ ] PDF com senha de usuário + `--password` (literal, `file:` e `env:`) é
      estampado com sucesso; saída regravada abre sem senha.
- [ ] PDF com senha sem `--password`: código de saída **2**, mensagem orienta a
      usar `--password`; nenhum traceback.
- [ ] Senha incorreta: código 2, mensagem "senha do PDF incorreta" (não revela
      a senha esperada nem a informada).
- [ ] `--password` não aparece no log nem em mensagens (testar com string
      sentinela). `file:` inexistente ou `env:` vazia → `UsageError`.
- [ ] `batch --password` funciona; senha incorreta aborta o lote de forma
      transacional (D13) com código 2.
- [ ] PDF sem senha com `--password` informado: funciona normalmente (pikepdf
      ignora senha quando não necessária) — documentar.
- [ ] Rotação (`/Rotate`) e carimbo por destinatário continuam íntegros na
      saída regravada (D14/D12).
- [ ] Suíte completa verde com cobertura ≥ 85%; 100% mantido em `security.py`.

## Testes obrigatórios
- Geração de fixture: criar PDF protegido em teste com
  `pikepdf.Pdf.save(path, encryption=pikepdf.Encryption(owner="o", user="u", R=6))`
  (`tests/conftest.py`: novos fixtures `protected_pdf`, `protected_pdf_owner_only`).
- `tests/unit/test_document.py::test_open_pdf_with_password_abre_pdf_protegido`
- `tests/unit/test_document.py::test_open_pdf_sem_senha_levanta_password_required`
- `tests/unit/test_document.py::test_open_pdf_senha_incorreta_levanta_password_required`
- `tests/unit/test_document.py::test_open_pdf_senha_owner_funciona`
- `tests/unit/test_stamp.py::test_stamp_pdf_source_com_senha_estampa`
- `tests/unit/test_batch.py::test_batch_opcao_password_repassada_ao_abrir`
- `tests/integration/test_cli.py::test_apply_com_password_file_e_env_estampa`
- `tests/integration/test_cli.py::test_apply_pdf_protegido_sem_password_codigo_2`
- `tests/integration/test_cli.py::test_password_nao_aparece_no_log`
- `tests/integration/test_cli_classification.py::test_pdf_protegido_e_classificado_como_erro_de_uso`

## Fora de escopo
- Senhas distintas por documento no `batch` (uma senha por execução).
- Senha de dono apenas (owner password sem user password): comportamento do
  pikepdf vale; se abrir, estampa; não é caso dedicado.
- Preservar/atualizar a criptografia na saída (a cópia estampada sai aberta —
  como em `old/`).
- PDFs corrompidos cifrados (continua `InvalidPdfError`).
- Flag por destinatário no CSV.

## Decisões a registrar
Ao concluir, abrir **D15 — PDFs protegidos por senha** em `docs/handoff/DECISIONS.md`
com: flag `--password` e sintaxe `file:`/`env:`; saída regravada sem
proteção; `PasswordRequiredError(UsageError)` → código 2; senha nunca em
log/mensagens; escopo limitado a uma senha por execução. Atualizar quadro de
status em `docs/handoff/README.md`.

## Log
- 2026-12-17 — opencode — ficha criada a partir do objetivo "PDFs protegidos
  por senha" do README; ainda não iniciada. Armadilha: confirmar na versão de
  pikepdf instalada que `open(password=)` aceita `str` (aceita também `bytes`)
  e que `PasswordError` é levantada tanto por senha ausente quanto incorreta
  (a distinção entre os dois casos é feita pela presença/ausência de `--password`,
  não pela exceção).
- 2026-12-17 — opencode (Qwen H200 TP2) — concluída. Implementação adaptada à
  arquitetura real (a folha previa `core/document.py`/`open_pdf`, que não existem):
  o ponto único de abertura é `core/pdf_processor.py`.
  - `errors.py`: `PasswordRequiredError(UsageError)` → código 2 (D12 preservado:
    arquivo inexistente continua `ExecutionError`/4; PDF cifrado corrompido
    continua `InvalidPdfError`/1).
  - `security.py`: `resolve_document_password(valor, environ)` com `env:<NOME>`,
    `file:<caminho>` (1ª linha; contido no CWD via `resolve_safe_path`, critério
    D10; symlink que escapa é bloqueado) e literal. Nenhum erro ecoa a senha.
  - `core/pdf_processor.py`: `StampOptions.password`; `stamp_text`/`stamp_image`
    aceitam `options=`. Descriptografia com `pypdf.decrypt` (AES-256) na leitura
    (`_read_pdf`/`_open_pdf_bytes`), com retorno pikepdf pelo `PdfReadError`.
    Saída sempre salva sem proteção. Mensagens: "O PDF de entrada está protegido
    por senha: … Use --password para informá-la." / "A senha informada não abre o
    PDF de entrada: …".
  - `cli.py`: `--password` em `text`, `image`, `combine` e `batch` (uma senha por
    execução; por documento no CSV fica fora de escopo, como na folha).
  - `pyproject.toml`: `pikepdf>=9,<11` (caminho de erro + futuro).
  - Testes: unidade do resolver (52, incl. symlink-escape e sentinela de não-eco),
    integração do processador (AES-256 literal/env/file, senha faltando/incorreta,
    owner-pw, corrompido cifrado → InvalidPdfError, output abre sem senha) e CLI
    (sentinela nunca em stderr/auditoria/`--dry-run`; exit 2; regressão arquivo
    inexistente ≠ senha). 678 testes; cov 98.69%; ruff/format/mypy/bandit/pip-audit
    limpos. Registrada D15; quadro de status atualizado.
