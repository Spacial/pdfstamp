import os
import stat
import sys
import unicodedata

import pytest

from pdfstamp.errors import PathTraversalError, UsageError
from pdfstamp.security import (
    DIRECTORY_PERMISSIONS,
    FILE_PERMISSIONS,
    ensure_private_directory,
    has_owner_only_permissions,
    mask_secret,
    path_identity_key,
    refers_to_same_file,
    resolve_safe_path,
    set_owner_only_directory_permissions,
    set_owner_only_file_permissions,
    warn_if_running_as_root,
    write_private_file_atomically,
    write_private_text_atomically,
)


def test_resolve_safe_path_accepts_relative_path_inside_base(tmp_path):
    (tmp_path / "inner.txt").touch()

    resolved = resolve_safe_path("inner.txt", tmp_path)

    assert resolved == (tmp_path / "inner.txt").resolve()


def test_resolve_safe_path_accepts_absolute_path_inside_base(tmp_path):
    target = tmp_path / "inner.txt"
    target.touch()

    resolved = resolve_safe_path(str(target), tmp_path)

    assert resolved == target.resolve()


def test_resolve_safe_path_rejects_dotdot_traversal(tmp_path):
    base_dir = tmp_path / "base"
    base_dir.mkdir()

    with pytest.raises(PathTraversalError):
        resolve_safe_path("../secret.txt", base_dir)


def test_resolve_safe_path_rejects_absolute_path_outside_base(tmp_path):
    base_dir = tmp_path / "base"
    base_dir.mkdir()
    outside = tmp_path / "outside.txt"
    outside.touch()

    with pytest.raises(PathTraversalError):
        resolve_safe_path(str(outside), base_dir)


def test_resolve_safe_path_rejects_symlink_escaping_base_dir(tmp_path):
    base_dir = tmp_path / "base"
    base_dir.mkdir()
    outside_target = tmp_path / "outside.txt"
    outside_target.touch()
    symlink = base_dir / "escape.txt"
    symlink.symlink_to(outside_target)

    with pytest.raises(PathTraversalError):
        resolve_safe_path("escape.txt", base_dir)


def test_resolve_safe_path_allows_nonexistent_output_path_inside_base(tmp_path):
    resolved = resolve_safe_path("does-not-exist-yet.pdf", tmp_path)

    assert resolved == (tmp_path / "does-not-exist-yet.pdf").resolve()


@pytest.mark.parametrize(
    ("secret", "expected"),
    [
        ("", "***"),
        ("a", "***"),
        ("ab", "***"),
        ("abc", "ab***"),
        ("supersecrettoken", "su***"),
    ],
)
def test_mask_secret_hides_all_but_first_two_characters(secret, expected):
    assert mask_secret(secret) == expected


def test_mask_secret_never_contains_full_original_secret():
    secret = "topsecretvalue123"

    masked = mask_secret(secret)

    assert secret not in masked


def test_set_owner_only_file_permissions_sets_0600(tmp_path):
    target = tmp_path / "file.txt"
    target.touch()
    os.chmod(target, 0o644)

    set_owner_only_file_permissions(target)

    assert stat.S_IMODE(os.stat(target).st_mode) == FILE_PERMISSIONS


def test_set_owner_only_directory_permissions_sets_0700(tmp_path):
    target = tmp_path / "dir"
    target.mkdir()
    os.chmod(target, 0o755)

    set_owner_only_directory_permissions(target)

    assert stat.S_IMODE(os.stat(target).st_mode) == DIRECTORY_PERMISSIONS


def test_has_owner_only_permissions_true_for_restricted_file(tmp_path):
    target = tmp_path / "file.txt"
    target.touch()
    set_owner_only_file_permissions(target)

    assert has_owner_only_permissions(target) is True


def test_has_owner_only_permissions_false_for_permissive_file(tmp_path):
    target = tmp_path / "file.txt"
    target.touch()
    os.chmod(target, 0o644)

    assert has_owner_only_permissions(target) is False


def test_has_owner_only_permissions_true_for_restricted_directory(tmp_path):
    target = tmp_path / "dir"
    target.mkdir()
    set_owner_only_directory_permissions(target)

    assert has_owner_only_permissions(target) is True


@pytest.mark.skipif(sys.platform not in ("linux", "darwin"), reason="geteuid é específico de POSIX")
def test_warn_if_running_as_root_logs_warning_when_euid_is_zero(monkeypatch, caplog):
    monkeypatch.setattr(os, "geteuid", lambda: 0)

    with caplog.at_level("WARNING", logger="pdfstamp.security"):
        warn_if_running_as_root()

    assert any("root" in record.message for record in caplog.records)


@pytest.mark.skipif(sys.platform not in ("linux", "darwin"), reason="geteuid é específico de POSIX")
def test_warn_if_running_as_root_silent_when_not_root(monkeypatch, caplog):
    monkeypatch.setattr(os, "geteuid", lambda: 501)

    with caplog.at_level("WARNING", logger="pdfstamp.security"):
        warn_if_running_as_root()

    assert caplog.records == []


def test_warn_if_running_as_root_silent_when_geteuid_unavailable(monkeypatch, caplog):
    monkeypatch.delattr(os, "geteuid", raising=False)

    with caplog.at_level("WARNING", logger="pdfstamp.security"):
        warn_if_running_as_root()

    assert caplog.records == []


_POSIX_ONLY = pytest.mark.skipif(sys.platform not in ("linux", "darwin"), reason="permissões POSIX")


@_POSIX_ONLY
def test_ensure_private_directory_creates_every_missing_component_with_0o700(tmp_path):
    target = tmp_path / "a" / "b" / "c"

    created = ensure_private_directory(target)

    assert created == [tmp_path / "a", tmp_path / "a" / "b", target]
    for component in (tmp_path / "a", tmp_path / "a" / "b", target):
        assert stat.S_IMODE(os.stat(component).st_mode) == DIRECTORY_PERMISSIONS


@_POSIX_ONLY
def test_ensure_private_directory_keeps_permissions_of_existing_directories(tmp_path):
    existing = tmp_path / "existente"
    existing.mkdir()
    os.chmod(existing, 0o755)

    ensure_private_directory(existing / "nova")

    assert stat.S_IMODE(os.stat(existing).st_mode) == 0o755
    assert stat.S_IMODE(os.stat(existing / "nova").st_mode) == DIRECTORY_PERMISSIONS


def test_ensure_private_directory_rejects_path_that_is_a_file(tmp_path):
    target = tmp_path / "arquivo"
    target.touch()

    with pytest.raises(UsageError, match="arquivo"):
        ensure_private_directory(target)


@_POSIX_ONLY
def test_write_private_text_atomically_creates_file_with_0o600(tmp_path):
    target = tmp_path / "manifesto.csv"

    write_private_text_atomically(target, "a,b\n")

    assert target.read_text(encoding="utf-8") == "a,b\n"
    assert stat.S_IMODE(os.stat(target).st_mode) == FILE_PERMISSIONS


@_POSIX_ONLY
def test_write_private_text_atomically_replaces_existing_permissive_file(tmp_path):
    target = tmp_path / "manifesto.csv"
    target.write_text("conteudo antigo", encoding="utf-8")
    os.chmod(target, 0o644)

    write_private_text_atomically(target, "novo")

    assert target.read_text(encoding="utf-8") == "novo"
    assert stat.S_IMODE(os.stat(target).st_mode) == FILE_PERMISSIONS


@_POSIX_ONLY
def test_write_private_text_atomically_replaces_symlink_instead_of_following_it(tmp_path):
    victim = tmp_path / "vitima.txt"
    victim.write_text("intacto", encoding="utf-8")
    link = tmp_path / "link.csv"
    link.symlink_to(victim)

    write_private_text_atomically(link, "novo")

    assert victim.read_text(encoding="utf-8") == "intacto"
    assert not link.is_symlink()
    assert link.read_text(encoding="utf-8") == "novo"


def test_write_private_text_atomically_keeps_old_content_and_no_temp_on_failure(
    tmp_path, monkeypatch
):
    target = tmp_path / "manifesto.csv"
    target.write_text("antigo", encoding="utf-8")

    def failing_replace(_source, _destination):
        raise OSError("falha simulada")

    monkeypatch.setattr(os, "replace", failing_replace)

    with pytest.raises(OSError, match="falha simulada"):
        write_private_text_atomically(target, "novo")

    assert target.read_text(encoding="utf-8") == "antigo"
    assert list(tmp_path.iterdir()) == [target]


def test_path_identity_key_ignores_case(tmp_path):
    assert path_identity_key(tmp_path / "Doc.PDF") == path_identity_key(tmp_path / "doc.pdf")


def test_path_identity_key_resolves_relative_segments(tmp_path):
    assert path_identity_key(tmp_path / "a" / ".." / "b.pdf") == path_identity_key(
        tmp_path / "b.pdf"
    )


def test_path_identity_key_distinguishes_different_files(tmp_path):
    assert path_identity_key(tmp_path / "a.pdf") != path_identity_key(tmp_path / "b.pdf")


def test_ensure_private_directory_returns_nothing_for_existing_directory(tmp_path):
    assert ensure_private_directory(tmp_path) == []


def test_path_identity_key_ignores_unicode_normalization(tmp_path):
    composed = unicodedata.normalize("NFC", "Café.pdf")
    decomposed = unicodedata.normalize("NFD", "Café.pdf")

    assert path_identity_key(tmp_path / composed) == path_identity_key(tmp_path / decomposed)


def test_refers_to_same_file_detects_hardlink(tmp_path):
    original = tmp_path / "H.pdf"
    original.write_bytes(b"x")
    link = tmp_path / "outro_nome.pdf"
    os.link(original, link)

    assert refers_to_same_file(original, link)


def test_refers_to_same_file_detects_case_variant_of_missing_file(tmp_path):
    assert refers_to_same_file(tmp_path / "A.pdf", tmp_path / "a.pdf")


def test_refers_to_same_file_is_false_for_distinct_or_missing_files(tmp_path):
    first = tmp_path / "a.pdf"
    first.write_bytes(b"x")

    assert not refers_to_same_file(first, tmp_path / "b.pdf")


def test_write_private_file_atomically_streams_binary_content(tmp_path):
    target = tmp_path / "saida.pdf"

    write_private_file_atomically(target, lambda handle: handle.write(b"%PDF"))

    assert target.read_bytes() == b"%PDF"


@_POSIX_ONLY
def test_write_private_file_atomically_does_not_truncate_hardlinked_file(tmp_path):
    original = tmp_path / "entrada.pdf"
    original.write_bytes(b"original")
    link = tmp_path / "saida.pdf"
    os.link(original, link)

    write_private_file_atomically(link, lambda handle: handle.write(b"novo"))

    assert original.read_bytes() == b"original"
    assert link.read_bytes() == b"novo"
