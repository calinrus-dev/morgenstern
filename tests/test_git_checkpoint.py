"""Tests para GitCheckpointService."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas.services import GitCheckpointError, GitCheckpointService


@pytest.fixture
def servicio(tmp_path: Path) -> GitCheckpointService:
    """Crea un proyecto temporal y devuelve el servicio configurado."""
    slug = "test_git"
    ruta = tmp_path / "proyectos" / slug
    ruta.mkdir(parents=True)
    (ruta / "mundo").mkdir()
    (ruta / "arcos").mkdir()
    (ruta / "personajes").mkdir()
    (ruta / "config_proyecto.md").write_text("# Test\n", encoding="utf-8")
    return GitCheckpointService(slug, ruta_base=tmp_path)


def test_asegurar_repo_crea_git(servicio: GitCheckpointService) -> None:
    assert not (servicio.ruta_proyecto / ".git").exists()
    servicio.asegurar_repo()
    assert (servicio.ruta_proyecto / ".git").exists()


def test_checkpoint_crea_commit_y_devuelve_hash(servicio: GitCheckpointService) -> None:
    servicio.asegurar_repo()

    ruta_archivo = servicio.ruta_proyecto / "mundo" / "lore.md"
    ruta_archivo.write_text("Lore inicial\n", encoding="utf-8")

    hash_corto = servicio.checkpoint("checkpoint de prueba")
    assert isinstance(hash_corto, str)
    assert len(hash_corto) >= 7

    checkpoints = servicio.listar_checkpoints()
    assert len(checkpoints) >= 1
    assert checkpoints[0]["mensaje"] == "checkpoint de prueba"
    assert checkpoints[0]["hash_corto"] == hash_corto


def test_checkpoint_sin_cambios_devuelve_head(servicio: GitCheckpointService) -> None:
    hash1 = servicio.checkpoint("primero")
    hash2 = servicio.checkpoint("segundo sin cambios")
    assert hash1 == hash2


def test_listar_checkpoints_orden_descendente(servicio: GitCheckpointService) -> None:
    servicio.asegurar_repo()

    for i in range(3):
        (servicio.ruta_proyecto / f"f{i}.md").write_text(f"v{i}\n", encoding="utf-8")
        servicio.checkpoint(f"commit {i}")

    checkpoints = servicio.listar_checkpoints()
    assert len(checkpoints) == 3
    assert [c["mensaje"] for c in checkpoints] == ["commit 2", "commit 1", "commit 0"]


def test_restaurar_vuelve_a_version_anterior(servicio: GitCheckpointService) -> None:
    ruta_archivo = servicio.ruta_proyecto / "borrador.md"

    ruta_archivo.write_text("versión A\n", encoding="utf-8")
    hash_a = servicio.checkpoint("versión A")

    ruta_archivo.write_text("versión B\n", encoding="utf-8")
    servicio.checkpoint("versión B")

    assert "versión B" in ruta_archivo.read_text(encoding="utf-8")
    servicio.restaurar(hash_a)
    assert "versión A" in ruta_archivo.read_text(encoding="utf-8")


def test_restaurar_checkpoint_invalido(servicio: GitCheckpointService) -> None:
    with pytest.raises(GitCheckpointError):
        servicio.restaurar("noexiste123")


def test_gitignore_en_proyecto_no_se_rastrea(servicio: GitCheckpointService) -> None:
    gitignore = servicio.ruta_proyecto / ".gitignore"
    gitignore.write_text(".agentes/\ndistribucion/\n", encoding="utf-8")
    (servicio.ruta_proyecto / ".agentes").mkdir()
    (servicio.ruta_proyecto / ".agentes" / "cache.json").write_text("{}", encoding="utf-8")
    (servicio.ruta_proyecto / "mundo" / "lore.md").write_text("lore\n", encoding="utf-8")

    servicio.checkpoint("con gitignore")
    status = servicio._git(["status", "--porcelain"])
    assert ".agentes/" not in status.stdout
    assert "mundo/lore.md" in status.stdout or status.stdout == ""


def test_gc_preview_mantiene_ultimos_n(servicio: GitCheckpointService) -> None:
    for i in range(5):
        (servicio.ruta_proyecto / f"f{i}.md").write_text(f"v{i}\n", encoding="utf-8")
        servicio.checkpoint(f"commit {i}")

    preview = servicio.gc(retencion_dias=0, max_checkpoints=2, dry_run=True)
    assert len(preview["mantenidos"]) == 2
    assert len(preview["eliminados"]) == 3
    assert preview["commit_corte"] is not None


def test_gc_no_ejecuta_sin_criterios(servicio: GitCheckpointService) -> None:
    servicio.checkpoint("unico")
    with pytest.raises(GitCheckpointError):
        servicio.gc(retencion_dias=0, max_checkpoints=0, dry_run=True)


def test_gc_aborta_con_cambios_no_commiteados(servicio: GitCheckpointService) -> None:
    servicio.checkpoint("primero")
    (servicio.ruta_proyecto / "nuevo.md").write_text("cambio\n", encoding="utf-8")
    with pytest.raises(GitCheckpointError):
        servicio.gc(dry_run=False, force=False)


def test_gc_elimina_historia_antigua(servicio: GitCheckpointService) -> None:
    for i in range(5):
        (servicio.ruta_proyecto / f"f{i}.md").write_text(f"v{i}\n", encoding="utf-8")
        servicio.checkpoint(f"commit {i}")

    assert len(servicio.listar_checkpoints()) == 5
    servicio.gc(retencion_dias=0, max_checkpoints=2, dry_run=False)
    assert len(servicio.listar_checkpoints()) == 2
