"""Tests de contrato para ApplicationService."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from herramientas import bricks as bricks_mod
from herramientas import compilador as compilador_mod
from herramientas import paths as paths_mod
from herramientas import validadores as validadores_mod
from herramientas.providers import RespuestaLLM
from herramientas.services import (
    ApplicationService,
    ApplicationServiceError,
    StructureService,
    ValidationResult,
)


def _crear_estructura_ip(base: Path) -> None:
    """Crea la estructura mínima que exige ValidadorMorgenstern."""
    for subpath in (
        "mundo/setting/genero.md",
        "mundo/setting/tono.md",
        "mundo/setting/reglas_del_mundo.md",
        "mundo/eventos_pasivos.md",
        "mundo/geografia/facciones.md",
        "tension/curva_maestra.md",
        "linea_temporal/cronologia.md",
    ):
        ruta = base / subpath
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("contenido", encoding="utf-8")
    for carpeta in (
        "mundo/sistemas",
        "mundo/geografia/mapa",
        "personajes",
        "arcos",
    ):
        (base / carpeta).mkdir(parents=True, exist_ok=True)
    (base / "config_proyecto.md").write_text("config", encoding="utf-8")


@pytest.fixture
def tmp_proyecto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Crea un proyecto mínimo con un capítulo procesado."""
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(compilador_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(validadores_mod, "ROOT_DIR", tmp_path)
    slug = "test_app_svc"
    base = tmp_path / "proyectos" / slug
    _crear_estructura_ip(base)
    cap_dir = base / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Capítulo 1\n\nTexto de prueba.", encoding="utf-8")
    (cap_dir / "resumen_capitulo.md").write_text("Resumen.", encoding="utf-8")
    return slug


def _texto_completo() -> str:
    cuerpo = " ".join(["palabra"] * 900)
    return (
        "# Capítulo de prueba\n\n"
        + cuerpo
        + "\n\n***\n\n"
        + cuerpo
        + ".\n\n<!-- RESUMEN_CAPITULO -->\n"
        "- **Posición en el arco:** 1\n"
    )


@pytest.fixture
def mock_llm() -> AsyncMock:
    cliente = AsyncMock()
    cliente.generate.return_value = RespuestaLLM(
        texto=_texto_completo(),
        tokens_entrada=10,
        tokens_salida=10,
        modelo="mock",
        proveedor="mock",
    )
    cliente.proveedor = "mock"
    cliente.model = "mock"
    return cliente


@pytest.mark.asyncio
async def test_generar_borrador(tmp_proyecto: str, mock_llm: AsyncMock) -> None:
    app = ApplicationService(tmp_proyecto, llm_client=mock_llm)
    artifact = await app.generar_borrador("001_arco", "001_cap")
    assert artifact.proyecto == tmp_proyecto
    assert artifact.arco == "001_arco"
    assert artifact.capitulo == "001_cap"
    assert artifact.tipo == "redaccion"
    mock_llm.generate.assert_awaited_once()


def test_validar_capitulo(tmp_proyecto: str) -> None:
    app = ApplicationService(tmp_proyecto)
    resultado = app.validar_capitulo("001_arco", "001_cap")
    assert isinstance(resultado, ValidationResult)
    assert resultado.ok is True


def test_compilar_y_exportar_markdown(tmp_proyecto: str) -> None:
    app = ApplicationService(tmp_proyecto)
    ruta_epub = app.compilar()
    assert ruta_epub.name.endswith(".epub")
    assert ruta_epub.exists()

    ruta_md = app.exportar_markdown()
    assert ruta_md.name.endswith(".md")
    assert ruta_md.exists()
    contenido = ruta_md.read_text(encoding="utf-8")
    assert "Capítulo 1" in contenido


@pytest.mark.asyncio
async def test_auditar_capitulo_usa_llm(tmp_proyecto: str, mock_llm: AsyncMock) -> None:
    app = ApplicationService(tmp_proyecto, llm_client=mock_llm)
    texto = await app.auditar_capitulo("001_arco", "001_cap", usar_multi_agente=False)
    assert texto == _texto_completo()
    mock_llm.generate.assert_awaited_once()


@pytest.mark.asyncio
async def test_generar_borrador_reintenta_texto_truncado(
    tmp_proyecto: str, mock_llm: AsyncMock
) -> None:
    truncado = "# Capítulo\n\nTexto corto..."
    completo = _texto_completo()
    respuestas = [
        RespuestaLLM(
            texto=truncado, tokens_entrada=10, tokens_salida=5, modelo="mock", proveedor="mock"
        ),
        RespuestaLLM(
            texto=completo, tokens_entrada=10, tokens_salida=10, modelo="mock", proveedor="mock"
        ),
    ]
    mock_llm.generate.side_effect = respuestas

    app = ApplicationService(tmp_proyecto, llm_client=mock_llm)
    artifact = await app.generar_borrador("001_arco", "001_cap")
    texto_generado = (artifact.ruta_staging / "texto.md").read_text(encoding="utf-8")
    assert completo in texto_generado
    assert mock_llm.generate.await_count == 2


@pytest.mark.asyncio
async def test_generar_borrador_falla_si_siempre_truncado(
    tmp_proyecto: str, mock_llm: AsyncMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MORGENSTERN_GENERAR_MAX_INTENTOS", "2")
    truncado = "# Capítulo\n\nTexto corto"
    mock_llm.generate.return_value = RespuestaLLM(
        texto=truncado, tokens_entrada=10, tokens_salida=5, modelo="mock", proveedor="mock"
    )

    app = ApplicationService(tmp_proyecto, llm_client=mock_llm)
    with pytest.raises(ApplicationServiceError, match="No se pudo generar un nivel completo"):
        await app.generar_borrador("001_arco", "001_cap")
    assert mock_llm.generate.await_count == 2


@pytest.mark.asyncio
async def test_generar_borrador_pasa_negative_constraints_y_temperatura(
    tmp_proyecto: str, mock_llm: AsyncMock
) -> None:
    app = ApplicationService(tmp_proyecto, llm_client=mock_llm)
    await app.generar_borrador(
        "001_arco",
        "001_cap",
        negative_constraints=["No usar flashbacks."],
        temperatura=0.5,
    )
    contexto_llamado = mock_llm.generate.await_args[0][1]
    assert "No usar flashbacks" in contexto_llamado
    assert "temperatura objetivo 0.5" in contexto_llamado


def test_compilar_esquema_manual_tecnico(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un proyecto manual_tecnico compila usando partes/capitulos/secciones."""
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(compilador_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(validadores_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(bricks_mod, "ROOT_DIR", tmp_path)

    slug = "manual_test"
    StructureService().init_project(
        slug=slug,
        nombre="Manual de prueba",
        tipo_obra="manual",
        esquema="manual_tecnico",
    )

    app = ApplicationService(slug)
    app.crear_nivel(slug="001_parte", titulo="Parte I")
    app.crear_nivel("001_parte", slug="001_cap", titulo="Capítulo 1")
    app.crear_nivel("001_parte", "001_cap", slug="001_sec", titulo="Sección 1")

    sec_dir = (
        tmp_path
        / "proyectos"
        / slug
        / "partes"
        / "001_parte"
        / "capitulos"
        / "001_cap"
        / "secciones"
        / "001_sec"
    )
    (sec_dir / "texto_v1.md").write_text(
        "# Sección 1\n\nTexto de prueba.", encoding="utf-8"
    )

    ruta_epub = app.compilar()
    assert ruta_epub.name.endswith(".epub")
    assert ruta_epub.exists()

    ruta_md = app.exportar_markdown()
    assert ruta_md.name.endswith(".md")
    assert ruta_md.exists()


