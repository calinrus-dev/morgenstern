"""El explorador respeta el esquema, los límites de lectura y el aislamiento de IP."""

from pathlib import Path

import pytest

from herramientas import bricks
from herramientas.services.workspace_browser import PREVIEW_LIMIT, WorkspaceBrowser


@pytest.fixture
def browser(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> WorkspaceBrowser:
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    bricks.init_proyecto("manual", tipo_obra="manual_tecnico")
    return WorkspaceBrowser(tmp_path)


def test_schema_three_levels(browser: WorkspaceBrowser) -> None:
    parents: tuple[str, ...] = ()
    for slug in ("001_parte", "002_capitulo", "003_seccion"):
        path = bricks.crear_nivel("manual", *parents, slug=slug, titulo=slug)
        parents += (path.name,)
        assert browser.entry(path).slugs == parents
    assert browser.entry(browser.projects / "manual").slugs == ()
    assert browser.entry(browser.projects / "manual" / "partes").slugs is None


def test_hidden_and_binary_files_are_excluded(browser: WorkspaceBrowser) -> None:
    project = browser.projects / "manual"
    (project / ".env").write_text("SECRET=example", encoding="utf-8")
    (project / "model.bin").write_bytes(b"binary")
    names = {entry.path.name for entry in browser.children(project)}
    assert ".env" not in names
    assert ".git" not in names
    assert ".agentes" not in names
    assert "model.bin" not in names
    assert "config_proyecto.md" in names


def test_versions_sorted_numerically_latest_first(browser: WorkspaceBrowser) -> None:
    project = browser.projects / "manual"
    versions = ["texto_v999.md", "texto_v1000.md", "texto_v99999999999.md"]
    for version in versions:
        (project / version).write_text("example", encoding="utf-8")
    found = [entry.path.name for entry in browser.children(project) if "texto_v" in entry.path.name]
    assert found == list(reversed(versions))


def test_preview_bounded_utf8(browser: WorkspaceBrowser) -> None:
    path = browser.projects / "manual" / "example.md"
    path.write_text("a" * (PREVIEW_LIMIT - 1) + "ñ" * 8, encoding="utf-8")
    content, truncated = browser.preview(path)
    assert truncated
    assert content == "a" * (PREVIEW_LIMIT - 1)


def test_preview_rejects_external_and_hidden(browser: WorkspaceBrowser) -> None:
    outside = browser.root / "private.md"
    outside.write_text("private", encoding="utf-8")
    with pytest.raises(ValueError):
        browser.preview(outside)
    hidden = browser.projects / "manual" / ".secret.md"
    hidden.write_text("private", encoding="utf-8")
    with pytest.raises(ValueError):
        browser.preview(hidden)


def test_preview_rejects_binary(browser: WorkspaceBrowser) -> None:
    path = browser.projects / "manual" / "binary.md"
    path.write_bytes(b"abc\x00def")
    with pytest.raises(ValueError, match="binario"):
        browser.preview(path)


def test_preview_rejects_cross_project_link(browser: WorkspaceBrowser) -> None:
    target = bricks.init_proyecto("second") / "config_proyecto.md"
    link = browser.projects / "manual" / "linked.md"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("El sistema no permite symlinks sin privilegios")
    with pytest.raises(ValueError, match="otros proyectos"):
        browser.preview(link)
    assert "linked.md" not in {entry.path.name for entry in browser.children(link.parent)}
