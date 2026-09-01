"""Tests de auditoría: versionado unificado de ``texto_v*`` y unicidad de task_id."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from herramientas import config
from herramientas import paths as paths_mod
from herramientas.services import ArtifactService
from herramientas.services import artifact_service as artifact_service_mod
from herramientas.services.artifact_service import (
    extraer_numero_version,
    siguiente_version_texto,
    ultima_version_texto,
    versiones_texto,
)

NS_LEGACY = 1783004407903806700


@pytest.fixture
def ruta_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    ruta = paths_mod.ruta_nivel_hoja("test_ip", "001_arco", "001_cap")
    ruta.mkdir(parents=True)
    return ruta


def test_extraer_numero_version(ruta_cap: Path) -> None:
    assert extraer_numero_version(ruta_cap / "texto_v001.md") == 1
    assert extraer_numero_version(ruta_cap / f"texto_v{NS_LEGACY}.md") == NS_LEGACY
    assert extraer_numero_version(ruta_cap / "texto.md") is None


def test_orden_mezcla_secuencial_y_legacy_ns(ruta_cap: Path) -> None:
    (ruta_cap / f"texto_v{NS_LEGACY}.md").write_text("legacy", encoding="utf-8")
    (ruta_cap / "texto_v001.md").write_text("primera", encoding="utf-8")
    (ruta_cap / "texto_v002.md").write_text("segunda", encoding="utf-8")

    nombres = [p.name for p in versiones_texto(ruta_cap)]
    assert nombres == ["texto_v001.md", "texto_v002.md", f"texto_v{NS_LEGACY}.md"]
    # La versión legacy ns cuenta como la más reciente por su valor entero.
    ultima = ultima_version_texto(ruta_cap)
    assert ultima is not None
    assert ultima.name == f"texto_v{NS_LEGACY}.md"
    # La siguiente versión continúa desde el máximo para preservar monotonía.
    assert siguiente_version_texto(ruta_cap) == NS_LEGACY + 1


def test_siguiente_version_secuencial(ruta_cap: Path) -> None:
    assert siguiente_version_texto(ruta_cap) == 1
    (ruta_cap / "texto_v003.md").write_text("x", encoding="utf-8")
    assert siguiente_version_texto(ruta_cap) == 4
    ultima = ultima_version_texto(ruta_cap)
    assert ultima is not None
    assert ultima.name == "texto_v003.md"


def test_aplicar_tras_version_legacy_ns_no_toca_existentes(ruta_cap: Path) -> None:
    (ruta_cap / "texto_v001.md").write_text("primera", encoding="utf-8")
    (ruta_cap / f"texto_v{NS_LEGACY}.md").write_text("legacy", encoding="utf-8")
    service = ArtifactService("test_ip")
    artifact = service.crear_artefacto(
        "001_arco", "001_cap", tipo="redaccion", contenido="nuevo"
    )
    ruta_destino = service.aplicar(artifact.task_id)
    assert ruta_destino.name == f"texto_v{NS_LEGACY + 1}.md"
    # Las versiones preexistentes nunca se borran ni renombran.
    assert (ruta_cap / "texto_v001.md").read_text(encoding="utf-8") == "primera"
    assert (ruta_cap / f"texto_v{NS_LEGACY}.md").read_text(encoding="utf-8") == "legacy"


def test_task_id_unico_en_el_mismo_segundo(
    ruta_cap: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(artifact_service_mod.time, "time", lambda: 1_700_000_000)
    service = ArtifactService("test_ip")
    a1 = service.crear_artefacto("001_arco", "001_cap", tipo="redaccion", contenido="A")
    a2 = service.crear_artefacto("001_arco", "001_cap", tipo="redaccion", contenido="B")
    assert a1.task_id != a2.task_id
    assert a1.ruta_staging != a2.ruta_staging
    assert (a1.ruta_staging / "texto.md").read_text(encoding="utf-8") == "A"
    assert (a2.ruta_staging / "texto.md").read_text(encoding="utf-8") == "B"


@pytest.mark.asyncio
async def test_client_injector_usa_versionado_secuencial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from herramientas import client_injector as injector_mod
    from herramientas.providers import LLMClient, RespuestaLLM

    class _MockLLM(LLMClient):
        async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
            return RespuestaLLM(
                texto="Revisado.", tokens_entrada=1, tokens_salida=1, modelo="mock"
            )

    cap_dir = tmp_path / "proyectos" / "test_inj" / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v001.md").write_text("Original.", encoding="utf-8")
    (cap_dir / "cambios_cliente.txt").write_text("Cambia cosas.", encoding="utf-8")
    monkeypatch.setattr(config, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")

    injector = injector_mod.ClientInjector(
        "test_inj", "001_arco", "001_cap", llm_client=_MockLLM()
    )
    with (
        patch("herramientas.client_injector.GitCheckpointService.checkpoint"),
        patch("herramientas.client_injector.cargar_system_prompt", return_value="system"),
    ):
        ruta = await injector.inyectar()
    assert ruta.name == "texto_v002.md"
    assert (cap_dir / "cambios_cliente_aplicados_v2.txt").exists()


def test_orquestador_guarda_version_secuencial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from herramientas import orquestador as orq_mod
    from herramientas.providers import RespuestaLLM

    monkeypatch.setattr(orq_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    cap_dir = tmp_path / "proyectos" / "test_ip" / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v001.md").write_text("viejo", encoding="utf-8")

    motor = orq_mod.MotorMorgenstern(num_workers=1, proveedor_llm="mock")
    artefacto = motor._guardar_artefacto(
        "test_ip",
        "001_arco",
        "001_cap",
        "# Cap\n\nTexto.",
        "contexto",
        [],
        RespuestaLLM(texto="APROBADO", tokens_entrada=0, tokens_salida=0, modelo="mock"),
    )
    assert artefacto.version == 2
    assert artefacto.ruta_texto.name == "texto_v002.md"
