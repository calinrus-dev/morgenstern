"""Tests legacy para ApplicationService como reemplazo de tui_services."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from herramientas import bricks
from herramientas import compilador as compilador_mod
from herramientas import config as config_mod
from herramientas import validadores as validadores_mod
from herramientas.services import ApplicationService, ApplicationServiceError


def _app(proyecto: str) -> ApplicationService:
    """Crea una ApplicationService con un LLM client de prueba."""
    mock = AsyncMock()
    mock.proveedor = "mock"
    mock.model = "mock"
    return ApplicationService(proyecto, llm_client=mock)


@pytest.fixture(autouse=True)
def _patch_root_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Redirige todas las rutas de trabajo a tmp_path."""
    monkeypatch.setattr(config_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(config_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(compilador_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(validadores_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(
        "herramientas.services.application_service.crear_cliente_llm",
        lambda *a, **k: AsyncMock(),
    )


def _crear_proyecto_multiples(tmp_path: Path) -> Path:
    proyecto = tmp_path / "proyectos" / "test_export"
    estructura = [
        ("001_arco_a", "001_cap_a1", "Capítulo A1"),
        ("001_arco_a", "002_cap_a2", "Capítulo A2"),
        ("002_arco_b", "001_cap_b1", "Capítulo B1"),
    ]
    for arco, cap, titulo in estructura:
        cap_dir = proyecto / "arcos" / arco / "capitulos" / cap
        cap_dir.mkdir(parents=True)
        (cap_dir / "texto_v1.md").write_text(
            f"# {titulo}\n\nTexto del {titulo}.", encoding="utf-8"
        )
    return proyecto


@pytest.fixture
def proyecto_scope(tmp_path: Path) -> str:
    _crear_proyecto_multiples(tmp_path)
    return "test_export"


def test_exportar_markdown_obra(proyecto_scope: str) -> None:
    ruta = _app(proyecto_scope).exportar_markdown()
    assert ruta.exists()
    contenido = ruta.read_text(encoding="utf-8")
    assert "Capítulo A1" in contenido
    assert "Capítulo A2" in contenido
    assert "Capítulo B1" in contenido


def test_exportar_markdown_arco(proyecto_scope: str) -> None:
    ruta = _app(proyecto_scope).exportar_markdown(arco="001_arco_a")
    contenido = ruta.read_text(encoding="utf-8")
    assert "Capítulo A1" in contenido
    assert "Capítulo A2" in contenido
    assert "Capítulo B1" not in contenido


def test_exportar_markdown_capitulo(proyecto_scope: str) -> None:
    ruta = _app(proyecto_scope).exportar_markdown(
        arco="001_arco_a", capitulo="002_cap_a2"
    )
    contenido = ruta.read_text(encoding="utf-8")
    assert "Capítulo A2" in contenido
    assert "Capítulo A1" not in contenido


def test_compilar_arco(proyecto_scope: str) -> None:
    ruta = _app(proyecto_scope).compilar(arco="001_arco_a")
    assert ruta.exists()
    assert ruta.stat().st_size > 0
    assert "001_arco_a" in ruta.name


def test_compilar_capitulo(proyecto_scope: str) -> None:
    ruta = _app(proyecto_scope).compilar(arco="001_arco_a", capitulo="002_cap_a2")
    assert ruta.exists()
    assert ruta.stat().st_size > 0
    assert "002_cap_a2" in ruta.name


def test_listar_proyectos(tmp_path: Path) -> None:
    proyectos = tmp_path / "proyectos"
    a = proyectos / "a"
    b = proyectos / "b"
    a.mkdir(parents=True)
    b.mkdir(parents=True)
    (a / "config_proyecto.md").write_text("# A", encoding="utf-8")
    (b / "arcos").mkdir()
    resultado = ApplicationService.listar_proyectos()
    assert len(resultado) == 2
    assert {p.name for p in resultado} == {"a", "b"}


def test_listar_proyectos_filtra_test_y_plantillas(tmp_path: Path) -> None:
    proyectos = tmp_path / "proyectos"
    (proyectos / "_plantilla").mkdir(parents=True)
    (proyectos / "test_x").mkdir(parents=True)
    (proyectos / "tui_test").mkdir(parents=True)
    (proyectos / "manual_test").mkdir(parents=True)
    (proyectos / "real").mkdir(parents=True)
    (proyectos / "real" / "config_proyecto.md").write_text("# R", encoding="utf-8")
    resultado = ApplicationService.listar_proyectos()
    assert [p.name for p in resultado] == ["real"]


def test_estado_capitulo(proyecto_scope: str) -> None:
    estado = _app(proyecto_scope).estado_capitulo("001_arco_a", "001_cap_a1")
    assert estado["existe"]
    assert estado["versiones"]


def test_resumen_texto(tmp_path: Path) -> None:
    ruta = tmp_path / "texto.md"
    ruta.write_text("Hola mundo", encoding="utf-8")
    assert ApplicationService.resumen_texto(ruta) == "Hola mundo"


def test_resumen_texto_no_existe(tmp_path: Path) -> None:
    assert ApplicationService.resumen_texto(tmp_path / "no.md") == ""


def test_crear_proyecto(tmp_path: Path) -> None:
    ruta = ApplicationService.crear_proyecto("nuevo_proyecto", nombre="Nuevo")
    assert ruta.exists()
    assert (ruta / "config_proyecto.md").exists()


def test_crear_arco(tmp_path: Path) -> None:
    ApplicationService.crear_proyecto("p")
    ruta = _app("p").crear_arco(slug="acto_2", titulo="Acto 2")
    assert ruta.exists()


def test_crear_capitulo(tmp_path: Path) -> None:
    ApplicationService.crear_proyecto("p")
    _app("p").crear_arco(slug="acto_1", titulo="Acto 1")
    ruta = _app("p").crear_capitulo(
        arco="001_acto_1", slug="cap_01", titulo="Cap 1"
    )
    assert ruta.exists()


def test_crear_personaje(tmp_path: Path) -> None:
    ApplicationService.crear_proyecto("p")
    ruta = _app("p").crear_personaje(nombre="vlad", rol="protagonista")
    assert ruta.exists()


class FakeMotor:
    def __init__(self, respuesta: str = "OK"):
        self.respuesta = respuesta

    def cargar_contexto_capas(self, proyecto: str, arco: str, capitulo: str) -> str:
        return "contexto"

    async def llamar_api_llm(self, contexto: str, rol: str):
        from types import SimpleNamespace

        return SimpleNamespace(texto=self.respuesta, ruta=None)

    async def procesar_capitulo(self, *args, **kwargs) -> None:
        return None

    # Alias legacy del motor real.
    _procesar_capitulo = procesar_capitulo


class FakeInjector:
    def __init__(self, *args, **kwargs):
        pass

    async def inyectar(self):
        return Path("/tmp/inyectado.md")


def _crear_cap_con_texto(tmp_path: Path) -> Path:
    proyecto = tmp_path / "proyectos" / "gen"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text(
        "## Inicio\n\nHabía una vez...", encoding="utf-8"
    )
    return proyecto


@pytest.fixture
def proyecto_gen(tmp_path: Path) -> str:
    _crear_cap_con_texto(tmp_path)
    return "gen"


async def test_redactar_capitulo_llama_motor(proyecto_gen: str, monkeypatch):
    monkeypatch.setattr(
        "herramientas.orquestador.MotorMorgenstern", lambda *a, **k: FakeMotor()
    )
    await _app(proyecto_gen).redactar_capitulo("001_arco", "001_cap")


async def test_reescribir_capitulo_llama_injector(proyecto_gen: str, monkeypatch):
    monkeypatch.setattr("herramientas.client_injector.ClientInjector", FakeInjector)
    ruta = await _app(proyecto_gen).reescribir_capitulo("001_arco", "001_cap")
    assert ruta.name == "inyectado.md"


async def test_exportar_entregables_llama_pipeline(proyecto_gen: str, monkeypatch):
    class FakePipeline:
        def __init__(self, *args, **kwargs):
            pass

        async def exportar(self, formatos=None):
            return {"epub": "ok"}

    monkeypatch.setattr(
        "herramientas.services.delivery_pipeline.DeliveryPipeline", FakePipeline
    )
    resultado = await _app(proyecto_gen).exportar_entregables()
    assert resultado == {"epub": "ok"}


def test_validar_capitulo(tmp_path: Path) -> None:
    proyecto = tmp_path / "proyectos" / "val"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (proyecto / "config_proyecto.md").write_text("# x", encoding="utf-8")
    (proyecto / "mundo/setting").mkdir(parents=True)
    for nombre in ("genero.md", "tono.md", "reglas_del_mundo.md"):
        (proyecto / "mundo/setting" / nombre).write_text("# x", encoding="utf-8")
    carpetas = (
        "mundo/sistemas",
        "mundo/geografia/mapa",
        "personajes",
        "tension",
        "linea_temporal",
        "arcos",
    )
    for carpeta in carpetas:
        (proyecto / carpeta).mkdir(parents=True, exist_ok=True)
    archivos = (
        "mundo/eventos_pasivos.md",
        "mundo/geografia/facciones.md",
        "tension/curva_maestra.md",
        "linea_temporal/cronologia.md",
    )
    for archivo in archivos:
        (proyecto / archivo).write_text("# x", encoding="utf-8")
    (cap_dir / "resumen_capitulo.md").write_text("# R", encoding="utf-8")
    (cap_dir / "borrador.md").write_text("# C\n\n—Hola.", encoding="utf-8")
    resultado = _app("val").validar_capitulo("001_arco", "001_cap")
    assert resultado.ok


def test_validar_proyecto(tmp_path: Path) -> None:
    proyecto = tmp_path / "p"
    proyecto.mkdir()
    assert not ApplicationService.validar_proyecto(proyecto)


def test_compilar_proyecto(tmp_path: Path) -> None:
    proyecto = tmp_path / "proyectos" / "comp"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Cap\n\nTexto.", encoding="utf-8")
    ruta = _app("comp").compilar()
    assert ruta.exists()


def test_exportar_markdown_sin_capitulos(proyecto_scope: str) -> None:
    with pytest.raises(ApplicationServiceError, match="No hay capítulos"):
        _app(proyecto_scope).exportar_markdown(capitulo="999_cap")


def test_estado_capitulo_checkpoint_error(proyecto_gen: str, tmp_path: Path) -> None:
    checkpoint_dir = tmp_path / "proyectos" / proyecto_gen / ".agentes" / "checkpoints"
    checkpoint_dir.mkdir(parents=True)
    (checkpoint_dir / "001_arco_001_cap.json").write_text("no json", encoding="utf-8")
    estado = _app(proyecto_gen).estado_capitulo("001_arco", "001_cap")
    assert "checkpoint_error" in estado
