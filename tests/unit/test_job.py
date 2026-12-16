import hashlib
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pypdf import PdfReader

from pdfstamp import __version__
from pdfstamp.core.job import (
    TRACE_CREATED_AT_KEY,
    TRACE_DOC_ID_KEY,
    TRACE_SOURCE_SHA256_KEY,
    TRACE_VERSION_KEY,
    JobEnvironment,
    StampJob,
    format_utc_timestamp,
    run_job,
    sha256_file,
    validate_doc_id,
)
from pdfstamp.core.models import FixedPosition, ResolvedTextStamp, TextStampSpec
from pdfstamp.errors import ExecutionError, UsageError

_FIXED_MOMENT = datetime(2026, 3, 4, 9, 8, 7, tzinfo=timezone(timedelta(hours=-3)))


def _environment(doc_id="fixo123"):
    return JobEnvironment(clock=lambda: _FIXED_MOMENT, new_doc_id=lambda: doc_id)


def _text_stamp(text):
    return ResolvedTextStamp(spec=TextStampSpec(text=text, position=FixedPosition(x=100, y=100)))


def _job(make_pdf, tmp_path, text="X", **overrides):
    fields = {
        "input_path": make_pdf(page_count=1),
        "output_path": tmp_path / "output.pdf",
        "stamps": (_text_stamp(text),),
    }
    fields.update(overrides)
    return StampJob(**fields)


def _metadata(tmp_path):
    return PdfReader(str(tmp_path / "output.pdf")).metadata


def _page_text(tmp_path):
    return PdfReader(str(tmp_path / "output.pdf")).pages[0].extract_text()


def test_run_job_exposes_builtin_document_variables_to_text(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, text="{doc_id}|{date}|{datetime}")

    run_job(job, _environment())

    assert "fixo123|2026-03-04|2026-03-04T09:08:07-03:00" in _page_text(tmp_path)


def test_run_job_uses_generated_doc_id_when_none_is_given(make_pdf, tmp_path):
    result = run_job(_job(make_pdf, tmp_path), _environment(doc_id="gerado9"))

    assert result.doc_id == "gerado9"


def test_run_job_uses_explicit_doc_id_over_generated_one(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, text="{doc_id}", doc_id="EXPLICITO-1")

    result = run_job(job, _environment(doc_id="ignorado"))

    assert result.doc_id == "EXPLICITO-1"
    assert "EXPLICITO-1" in _page_text(tmp_path)


def test_run_job_rejects_invalid_generated_doc_id(make_pdf, tmp_path):
    with pytest.raises(UsageError):
        run_job(_job(make_pdf, tmp_path), _environment(doc_id="../mau"))


def test_run_job_with_trace_writes_all_trace_metadata(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, trace=True)
    expected_sha = hashlib.sha256(job.input_path.read_bytes()).hexdigest()

    result = run_job(job, _environment())

    metadata = _metadata(tmp_path)
    assert metadata[f"/{TRACE_DOC_ID_KEY}"] == "fixo123"
    assert metadata[f"/{TRACE_CREATED_AT_KEY}"] == "2026-03-04T12:08:07Z"
    assert metadata[f"/{TRACE_SOURCE_SHA256_KEY}"] == expected_sha
    assert metadata[f"/{TRACE_VERSION_KEY}"] == __version__
    assert result.source_sha256 == expected_sha
    assert result.created_at == _FIXED_MOMENT


def test_run_job_without_trace_writes_no_trace_metadata(make_pdf, tmp_path):
    result = run_job(_job(make_pdf, tmp_path), _environment())

    metadata = _metadata(tmp_path) or {}
    assert f"/{TRACE_DOC_ID_KEY}" not in metadata
    assert result.source_sha256 is None


def test_run_job_rejects_user_metadata_colliding_with_trace_key(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, trace=True, metadata={TRACE_DOC_ID_KEY: "falso"})

    with pytest.raises(UsageError, match=TRACE_DOC_ID_KEY):
        run_job(job, _environment())
    assert not (tmp_path / "output.pdf").exists()


def test_run_job_renders_builtin_variables_in_user_metadata(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, metadata={"Copia": "{doc_id}@{date}"})

    run_job(job, _environment())

    assert _metadata(tmp_path)["/Copia"] == "fixo123@2026-03-04"


def test_run_job_reports_stamped_count_and_output_path(make_pdf, tmp_path):
    result = run_job(_job(make_pdf, tmp_path), _environment())

    assert result.stamped_count == 1
    assert result.output_path == tmp_path / "output.pdf"


def test_run_job_uses_default_environment_when_none_given(make_pdf, tmp_path):
    first = run_job(_job(make_pdf, tmp_path))
    second = run_job(_job(make_pdf, tmp_path))

    assert first.doc_id != second.doc_id
    assert len(first.doc_id) == 32
    assert first.created_at.tzinfo is not None


def test_stamp_job_rejects_reserved_variables(make_pdf, tmp_path):
    with pytest.raises(UsageError, match="reservada"):
        _job(make_pdf, tmp_path, variables={"doc_id": "x"})


def test_stamp_job_rejects_invalid_explicit_doc_id(make_pdf, tmp_path):
    with pytest.raises(UsageError, match="doc_id inválido"):
        _job(make_pdf, tmp_path, doc_id="com espaço")


@pytest.mark.parametrize("doc_id", ["a", "A1", "abc.def_ghi-1", "9" * 64])
def test_validate_doc_id_accepts_safe_ids(doc_id):
    assert validate_doc_id(doc_id) == doc_id


@pytest.mark.parametrize("doc_id", ["", "-a", ".a", "a/b", "a b", "{x}", "ç", "9" * 65])
def test_validate_doc_id_rejects_unsafe_ids(doc_id):
    with pytest.raises(UsageError):
        validate_doc_id(doc_id)


def test_sha256_file_matches_hashlib(tmp_path):
    path = tmp_path / "dados.bin"
    path.write_bytes(b"conteudo" * 1000)

    assert sha256_file(path) == hashlib.sha256(path.read_bytes()).hexdigest()


def test_sha256_file_raises_execution_error_for_missing_file(tmp_path):
    with pytest.raises(ExecutionError):
        sha256_file(tmp_path / "inexistente.pdf")


def test_format_utc_timestamp_converts_to_utc_with_z_suffix():
    assert format_utc_timestamp(_FIXED_MOMENT) == "2026-03-04T12:08:07Z"


def test_format_utc_timestamp_keeps_utc_moment_unchanged():
    moment = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)

    assert format_utc_timestamp(moment) == "2026-01-01T00:00:00Z"


@pytest.mark.parametrize("output_name", ["input.pdf", "INPUT.PDF"])
def test_stamp_job_rejects_output_that_is_the_input(make_pdf, tmp_path, output_name):
    with pytest.raises(UsageError, match="próprio arquivo de entrada"):
        _job(make_pdf, tmp_path, output_path=tmp_path / output_name)


def test_run_job_uses_precomputed_source_hash(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, trace=True, source_sha256="ab" * 32)

    result = run_job(job, _environment())

    assert result.source_sha256 == "ab" * 32
