import random
import stat
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter

from pdfstamp.core.models import (
    FixedPosition,
    ImageStampSpec,
    PageSelection,
    RandomPosition,
    TextStampSpec,
)
from pdfstamp.core.pdf_processor import StampOptions, stamp_image, stamp_text
from pdfstamp.errors import ExecutionError, InvalidPdfError, PasswordRequiredError


def test_stamp_text_stamps_single_selected_page(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=3)
    output_pdf = tmp_path / "output.pdf"
    spec = TextStampSpec(
        text="PAGINA_UNICA",
        pages=PageSelection.specific_pages((2,)),
        position=FixedPosition(x=100, y=100),
    )

    stamped_count = stamp_text(input_pdf, output_pdf, spec)

    assert stamped_count == 1
    reader = PdfReader(str(output_pdf))
    assert len(reader.pages) == 3
    assert "PAGINA_UNICA" not in reader.pages[0].extract_text()
    assert "PAGINA_UNICA" in reader.pages[1].extract_text()
    assert "PAGINA_UNICA" not in reader.pages[2].extract_text()


def test_stamp_text_stamps_all_pages_by_default(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=3)
    output_pdf = tmp_path / "output.pdf"
    spec = TextStampSpec(text="TODAS", position=FixedPosition(x=100, y=100))

    stamped_count = stamp_text(input_pdf, output_pdf, spec)

    assert stamped_count == 3
    reader = PdfReader(str(output_pdf))
    for page in reader.pages:
        assert "TODAS" in page.extract_text()


def test_stamp_text_output_file_has_owner_only_permissions(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=1)
    output_pdf = tmp_path / "output.pdf"
    spec = TextStampSpec(text="PERM", position=FixedPosition(x=100, y=100))

    stamp_text(input_pdf, output_pdf, spec)

    assert stat.S_IMODE(output_pdf.stat().st_mode) == 0o600


def test_stamp_text_random_position_is_deterministic_with_injected_rng(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=2)
    spec = TextStampSpec(text="ALEATORIO", position=RandomPosition(margin=20.0))

    output_a = tmp_path / "a.pdf"
    stamp_text(input_pdf, output_a, spec, rng=random.Random(7))
    output_b = tmp_path / "b.pdf"
    stamp_text(input_pdf, output_b, spec, rng=random.Random(7))

    assert output_a.read_bytes() == output_b.read_bytes()


def test_stamp_text_raises_for_missing_input_file(tmp_path):
    missing = tmp_path / "does-not-exist.pdf"
    output_pdf = tmp_path / "output.pdf"
    spec = TextStampSpec(text="X", position=FixedPosition(x=10, y=10))

    with pytest.raises(InvalidPdfError):
        stamp_text(missing, output_pdf, spec)


def test_stamp_text_raises_for_corrupted_pdf(tmp_path):
    corrupted = tmp_path / "corrupted.pdf"
    corrupted.write_bytes(b"not a real pdf")
    output_pdf = tmp_path / "output.pdf"
    spec = TextStampSpec(text="X", position=FixedPosition(x=10, y=10))

    with pytest.raises(InvalidPdfError):
        stamp_text(corrupted, output_pdf, spec)


def _make_encrypted_pdf(source: Path, target: Path, *, user_password: str) -> Path:
    reader = PdfReader(str(source))
    writer = PdfWriter()
    writer.append(reader)
    writer.encrypt(user_password=user_password, owner_password=f"{user_password}-owner")
    with target.open("wb") as handle:
        writer.write(handle)
    return target


def test_stamp_text_raises_password_required_for_encrypted_pdf(make_pdf, tmp_path):
    encrypted_pdf = _make_encrypted_pdf(
        make_pdf(page_count=1), tmp_path / "encrypted.pdf", user_password="segredo"
    )
    output_pdf = tmp_path / "output.pdf"
    spec = TextStampSpec(text="X", position=FixedPosition(x=10, y=10))

    with pytest.raises(PasswordRequiredError):
        stamp_text(encrypted_pdf, output_pdf, spec)


def test_stamp_text_decrypts_with_correct_password_and_output_is_plain(make_pdf, tmp_path):
    encrypted_pdf = _make_encrypted_pdf(
        make_pdf(page_count=2), tmp_path / "encrypted.pdf", user_password="segredo"
    )
    output_pdf = tmp_path / "output.pdf"
    spec = TextStampSpec(text="X", position=FixedPosition(x=10, y=10))

    stamp_text(encrypted_pdf, output_pdf, spec, options=StampOptions(password="segredo"))

    text = PdfReader(str(output_pdf)).pages[0].extract_text()
    assert "X" in text
    # T12: a saída é regravada sem cifra — reabre sem senha.
    assert not PdfReader(str(output_pdf)).is_encrypted


def test_stamp_text_raises_password_required_for_wrong_password(make_pdf, tmp_path):
    encrypted_pdf = _make_encrypted_pdf(
        make_pdf(page_count=1), tmp_path / "encrypted.pdf", user_password="segredo"
    )
    output_pdf = tmp_path / "output.pdf"
    spec = TextStampSpec(text="X", position=FixedPosition(x=10, y=10))

    with pytest.raises(PasswordRequiredError):
        stamp_text(encrypted_pdf, output_pdf, spec, options=StampOptions(password="errada"))


def test_stamp_text_opens_owner_only_pdf_with_owner_password(make_pdf, tmp_path):
    source = make_pdf(page_count=1)
    encrypted_pdf = tmp_path / "owner-only.pdf"
    reader = PdfReader(str(source))
    writer = PdfWriter()
    writer.append(reader)
    # Nenhuma permissão: o usuário comum não consegue abrir; a senha do
    # proprietário abre mesmo assim (T12).
    writer.encrypt(user_password="usuario", owner_password="dono", permissions_flag=0)
    with encrypted_pdf.open("wb") as handle:
        writer.write(handle)
    output_pdf = tmp_path / "output.pdf"
    spec = TextStampSpec(text="X", position=FixedPosition(x=10, y=10))

    stamp_text(encrypted_pdf, output_pdf, spec, options=StampOptions(password="dono"))

    assert "X" in PdfReader(str(output_pdf)).pages[0].extract_text()


@pytest.mark.parametrize(
    ("password", "expected"),
    [(None, PasswordRequiredError), ("errada", PasswordRequiredError), ("segredo", None)],
)
def test_stamp_image_password_matrix(make_pdf, make_png, tmp_path, password, expected):
    encrypted_pdf = _make_encrypted_pdf(
        make_pdf(page_count=1), tmp_path / "encrypted.pdf", user_password="segredo"
    )
    output_pdf = tmp_path / "output.pdf"
    spec = ImageStampSpec(position=FixedPosition(x=10, y=10))

    if expected is None:
        assert (
            stamp_image(
                encrypted_pdf,
                output_pdf,
                make_png("stamp.png"),
                spec,
                options=StampOptions(password=password),
            )
            == 1
        )
    else:
        with pytest.raises(expected):
            stamp_image(
                encrypted_pdf,
                output_pdf,
                make_png("stamp.png"),
                spec,
                options=StampOptions(password=password),
            )


def test_stamp_text_raises_for_pdf_with_no_pages(tmp_path):
    empty_pdf = tmp_path / "empty.pdf"
    writer = PdfWriter()
    with empty_pdf.open("wb") as handle:
        writer.write(handle)
    output_pdf = tmp_path / "output.pdf"
    spec = TextStampSpec(text="X", position=FixedPosition(x=10, y=10))

    with pytest.raises(InvalidPdfError):
        stamp_text(empty_pdf, output_pdf, spec)


def test_stamp_text_raises_execution_error_when_output_cannot_be_written(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=1)
    output_as_directory = tmp_path / "output_dir"
    output_as_directory.mkdir()
    spec = TextStampSpec(text="X", position=FixedPosition(x=10, y=10))

    with pytest.raises(ExecutionError):
        stamp_text(input_pdf, output_as_directory, spec)


def test_stamp_text_preserves_page_count_and_order(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=5)
    output_pdf = tmp_path / "output.pdf"
    spec = TextStampSpec(
        text="ORDEM", pages=PageSelection.specific_pages((1, 5)), position=FixedPosition(x=10, y=10)
    )

    stamp_text(input_pdf, output_pdf, spec)

    reader = PdfReader(str(output_pdf))
    assert len(reader.pages) == 5
    assert "ORDEM" in reader.pages[0].extract_text()
    assert "ORDEM" in reader.pages[4].extract_text()
