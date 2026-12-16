import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Link
from pypdf.generic import RectangleObject

from pdfstamp.cli import main
from pdfstamp.errors import EXIT_SUCCESS


def _label_origin(page, label):
    origins = []

    def visitor(text, cm, tm, _font_dict, _font_size):
        if label in text:
            origins.append(
                (cm[0] * tm[4] + cm[2] * tm[5] + cm[4], cm[1] * tm[4] + cm[3] * tm[5] + cm[5])
            )

    page.extract_text(visitor_text=visitor)
    [origin] = origins
    return origin


def _rewrite(source, target, mutate):
    writer = PdfWriter(clone_from=str(source))
    mutate(writer.pages[0])
    with target.open("wb") as handle:
        writer.write(handle)


def _classify(tmp_path, monkeypatch, input_name):
    monkeypatch.chdir(tmp_path)
    return main(
        ["text", "--input", input_name, "--output", "output.pdf", "--text", "CORPO"]
        + ["--classification", "tlp-red"]
    )


def test_anchor_is_relative_to_shifted_mediabox(make_pdf, tmp_path, monkeypatch):
    base = make_pdf(page_count=1)
    shifted = tmp_path / "shifted.pdf"
    _rewrite(
        base, shifted, lambda page: setattr(page, "mediabox", RectangleObject([100, 100, 712, 892]))
    )

    exit_code = _classify(tmp_path, monkeypatch, shifted.name)

    assert exit_code == EXIT_SUCCESS
    x, y = _label_origin(PdfReader(str(tmp_path / "output.pdf")).pages[0], "TLP:RED")
    assert 100 + 612 * 0.75 < x < 712
    assert 100 + 792 * 0.9 < y < 892


def _visible_page(pdf_path):
    """A página como o leitor a vê: rotação aplicada ao conteúdo, só para medir."""
    writer = PdfWriter(clone_from=str(pdf_path))
    page = writer.pages[0]
    page.transfer_rotation_to_content()
    return page


@pytest.mark.parametrize("degrees", [90, 180, 270])
def test_anchor_follows_visible_orientation_of_rotated_page(
    make_pdf, tmp_path, monkeypatch, degrees
):
    base = make_pdf(page_count=1)
    rotated = tmp_path / "rotated.pdf"
    writer = PdfWriter(clone_from=str(base))
    writer.pages[0].rotate(degrees)
    writer.add_annotation(
        page_number=0, annotation=Link(rect=(100, 690, 200, 715), url="https://x")
    )
    with rotated.open("wb") as handle:
        writer.write(handle)

    exit_code = _classify(tmp_path, monkeypatch, rotated.name)

    assert exit_code == EXIT_SUCCESS
    output = tmp_path / "output.pdf"
    page = PdfReader(str(output)).pages[0]
    assert page.rotation == degrees
    [annotation] = page["/Annots"]
    assert [float(v) for v in annotation.get_object()["/Rect"]] == [100, 690, 200, 715]
    visible = _visible_page(output)
    visible_width, visible_height = float(visible.mediabox.width), float(visible.mediabox.height)
    x, y = _label_origin(visible, "TLP:RED")
    assert x > visible_width * 0.75
    assert y > visible_height * 0.9
