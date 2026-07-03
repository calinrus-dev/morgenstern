"""Tests para la capa de servicios de la TUI."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas import bricks, tui_services
from herramientas import compilador as compilador_mod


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
def proyecto_scope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    _crear_proyecto_multiples(tmp_path)
    monkeypatch.setattr(tui_services, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(compilador_mod, "ROOT_DIR", tmp_path)
    return "test_export"


def test_servicio_exportar_markdown_obra(proyecto_scope: str) -> None:
    ruta = tui_services.servicio_exportar_markdown(proyecto_scope)
    assert ruta.exists()
    contenido = ruta.read_text(encoding="utf-8")
    assert "Capítulo A1" in contenido
    assert "Capítulo A2" in contenido
    assert "Capítulo B1" in contenido


def test_servicio_exportar_markdown_arco(proyecto_scope: str) -> None:
    ruta = tui_services.servicio_exportar_markdown(proyecto_scope, arco="001_arco_a")
    contenido = ruta.read_text(encoding="utf-8")
    assert "Capítulo A1" in contenido
    assert "Capítulo A2" in contenido
    assert "Capítulo B1" not in contenido


def test_servicio_exportar_markdown_capitulo(proyecto_scope: str) -> None:
    ruta = tui_services.servicio_exportar_markdown(
        proyecto_scope, arco="001_arco_a", capitulo="002_cap_a2"
    )
    contenido = ruta.read_text(encoding="utf-8")
    assert "Capítulo A2" in contenido
    assert "Capítulo A1" not in contenido


def test_servicio_compilar_arco(proyecto_scope: str) -> None:
    ruta = tui_services.servicio_compilar_arco(proyecto_scope, arco="001_arco_a")
    assert ruta.exists()
    assert ruta.stat().st_size > 0
    assert "001_arco_a" in ruta.name


def test_servicio_compilar_capitulo(proyecto_scope: str) -> None:
    ruta = tui_services.servicio_compilar_capitulo(
        proyecto_scope, arco="001_arco_a", capitulo="002_cap_a2"
    )
    assert ruta.exists()
    assert ruta.stat().st_size > 0
    assert "002_cap_a2" in ruta.name


def test_servicio_listar_proyectos(tmp_path, monkeypatch):
    proyectos = tmp_path / "proyectos"
    (proyectos / "a").mkdir(parents=True)
    (proyectos / "b").mkdir(parents=True)
    monkeypatch.setattr(tui_services, "PROYECTOS_DIR", proyectos)
    resultado = tui_services.servicio_listar_proyectos()
    assert len(resultado) == 2


def test_servicio_estado_capitulo(proyecto_scope):
    estado = tui_services.servicio_estado_capitulo(
        proyecto_scope, "001_arco_a", "001_cap_a1"
    )
    assert estado["existe"]
    assert estado["versiones"]


def test_servicio_resumen_texto(tmp_path):
    ruta = tmp_path / "texto.md"
    ruta.write_text("Hola mundo", encoding="utf-8")
    assert tui_services.servicio_resumen_texto(ruta) == "Hola mundo"


def test_ruta_epub_y_md(proyecto_scope):
    ruta_epub = tui_services._ruta_epub(proyecto_scope, arco="001_arco_a")
    assert ruta_epub.name.endswith("_001_arco_a.epub")
    ruta_md = tui_services._ruta_md(proyecto_scope, capitulo="001_cap_a1")
    assert ruta_md.name.endswith("_001_cap_a1.md")


def _patch_root(monkeypatch, tmp_path):
    monkeypatch.setattr(tui_services, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)


def test_servicio_init_proyecto(tmp_path, monkeypatch):
    _patch_root(monkeypatch, tmp_path)
    ruta = tui_services.servicio_init_proyecto("nuevo_proyecto", nombre="Nuevo")
    assert ruta.exists()
    assert (ruta / "config_proyecto.md").exists()


def test_servicio_crear_arco(tmp_path, monkeypatch):
    _patch_root(monkeypatch, tmp_path)
    tui_services.servicio_init_proyecto("p")
    ruta = tui_services.servicio_crear_arco("p", "acto_2", "Acto 2")
    assert ruta.exists()


def test_servicio_crear_capitulo(tmp_path, monkeypatch):
    _patch_root(monkeypatch, tmp_path)
    tui_services.servicio_init_proyecto("p")
    tui_services.servicio_crear_arco("p", "acto_1", "Acto 1")
    ruta = tui_services.servicio_crear_capitulo("p", "001_acto_1", "cap_01", "Cap 1")
    assert ruta.exists()


def test_servicio_crear_personaje(tmp_path, monkeypatch):
    _patch_root(monkeypatch, tmp_path)
    tui_services.servicio_init_proyecto("p")
    ruta = tui_services.servicio_crear_personaje("p", "vlad", rol="protagonista")
    assert ruta.exists()


class FakeMotor:
    def __init__(self, respuesta: str = "OK"):
        self.respuesta = respuesta

    def cargar_contexto_capas(self, proyecto: str, arco: str, capitulo: str) -> str:
        return "contexto"

    async def llamar_api_llm(self, contexto: str, rol: str):
        from types import SimpleNamespace

        return SimpleNamespace(texto=self.respuesta, ruta=None)

    async def _procesar_capitulo(self, *args, **kwargs) -> None:
        return None


class FakeInjector:
    def __init__(self, *args, **kwargs):
        pass

    async def inyectar(self):
        return Path("/tmp/inyectado.md")


def _crear_cap_con_texto(tmp_path: Path) -> Path:
    proyecto = tmp_path / "proyectos" / "gen"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("## Inicio\n\nHabía una vez...", encoding="utf-8")
    return proyecto


@pytest.fixture
def proyecto_gen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    _crear_cap_con_texto(tmp_path)
    monkeypatch.setattr(tui_services, "ROOT_DIR", tmp_path)
    return "gen"


async def test_servicio_generar_borrador_llama_motor(proyecto_gen: str, monkeypatch):
    monkeypatch.setattr(
        "herramientas.orquestador.MotorMorgenstern", lambda *a, **k: FakeMotor("Borrador")
    )
    respuesta = await tui_services.servicio_generar_borrador(
        proyecto_gen, "001_arco", "001_cap"
    )
    assert respuesta.texto == "Borrador"


async def test_servicio_redactar_capitulo_llama_motor(proyecto_gen: str, monkeypatch):
    monkeypatch.setattr(
        "herramientas.orquestador.MotorMorgenstern", lambda *a, **k: FakeMotor()
    )
    await tui_services.servicio_redactar_capitulo(proyecto_gen, "001_arco", "001_cap")


async def test_servicio_auditar_capitulo_llama_motor(proyecto_gen: str, monkeypatch):
    monkeypatch.setattr(
        "herramientas.orquestador.MotorMorgenstern", lambda *a, **k: FakeMotor("Auditoría")
    )
    texto = await tui_services.servicio_auditar_capitulo(proyecto_gen, "001_arco", "001_cap")
    assert texto == "Auditoría"


async def test_servicio_reescribir_capitulo_llama_injector(proyecto_gen: str, monkeypatch):
    monkeypatch.setattr(
        "herramientas.client_injector.ClientInjector", FakeInjector
    )
    ruta = await tui_services.servicio_reescribir_capitulo(proyecto_gen, "001_arco", "001_cap")
    assert ruta.name == "inyectado.md"


async def test_servicio_renderizar_audio_ok(proyecto_gen: str, monkeypatch):
    async def fake(*args, **kwargs):
        return ("ok", "", 0)

    monkeypatch.setattr(tui_services, "_lanzar_subproceso_cli", fake)
    salida = await tui_services.servicio_renderizar_audio(proyecto_gen)
    assert salida == "ok"


async def test_servicio_renderizar_audio_falla(proyecto_gen: str, monkeypatch):
    async def fake(*args, **kwargs):
        return ("", "error", 1)

    monkeypatch.setattr(tui_services, "_lanzar_subproceso_cli", fake)
    with pytest.raises(tui_services.TUIPipelineError, match="Audio falló"):
        await tui_services.servicio_renderizar_audio(proyecto_gen)


async def test_servicio_renderizar_video_ok(proyecto_gen: str, monkeypatch):
    async def fake(*args, **kwargs):
        return ("ok", "", 0)

    monkeypatch.setattr(tui_services, "_lanzar_subproceso_cli", fake)
    salida = await tui_services.servicio_renderizar_video(proyecto_gen)
    assert salida == "ok"


async def test_servicio_exportar_entregables_llama_pipeline(proyecto_gen: str, monkeypatch):
    class FakePipeline:
        def __init__(self, *args, **kwargs):
            pass

        async def exportar(self):
            return {"epub": "ok"}

    monkeypatch.setattr(
        "herramientas.services.delivery_pipeline.DeliveryPipeline", FakePipeline
    )
    resultado = await tui_services.servicio_exportar_entregables(proyecto_gen)
    assert resultado == {"epub": "ok"}


async def test_lanzar_subproceso_cli_timeout(tmp_path, monkeypatch):
    import asyncio

    exe = tmp_path / "python.exe"
    exe.write_text("fake", encoding="utf-8")
    monkeypatch.setattr(tui_services, "_exe_entry_point", lambda _: exe)

    class FakeProc:
        async def communicate(self):
            await asyncio.sleep(10)
            return (b"", b"")

        def kill(self):
            pass

    async def fake_exec(*args, **kwargs):
        return FakeProc()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    with pytest.raises(tui_services.TUIPipelineError, match="excedió"):
        await tui_services._lanzar_subproceso_cli("x", [], timeout=0.01)


def test_exe_entry_point_no_encontrado(tmp_path, monkeypatch):
    fake_sys = type("Sys", (), {"executable": str(tmp_path / "python.exe")})()
    monkeypatch.setattr(tui_services, "sys", fake_sys)
    monkeypatch.setattr(tui_services.shutil, "which", lambda _n: None)
    with pytest.raises(tui_services.TUIPipelineError, match="No se encontró"):
        tui_services._exe_entry_point("comando_inexistente")


def test_servicio_validar_capitulo(tmp_path, monkeypatch):
    from herramientas import validadores

    monkeypatch.setattr(tui_services, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(validadores, "ROOT_DIR", tmp_path)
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
    assert tui_services.servicio_validar_capitulo("val", "001_arco", "001_cap")


def test_servicio_validar_proyecto(tmp_path):
    proyecto = tmp_path / "p"
    proyecto.mkdir()
    assert not tui_services.servicio_validar_proyecto(proyecto)


def test_servicio_compilar_proyecto(tmp_path, monkeypatch):
    from herramientas import compilador

    monkeypatch.setattr(tui_services, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(compilador, "ROOT_DIR", tmp_path)
    proyecto = tmp_path / "proyectos" / "comp"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Cap\n\nTexto.", encoding="utf-8")
    ruta = tui_services.servicio_compilar_proyecto("comp")
    assert ruta.exists()


def test_servicio_exportar_markdown_sin_capitulos(proyecto_scope):
    with pytest.raises(tui_services.TUIPipelineError, match="No hay capítulos"):
        tui_services.servicio_exportar_markdown(proyecto_scope, capitulo="999_cap")


async def test_servicio_renderizar_video_falla(proyecto_gen, monkeypatch):
    async def fake(*args, **kwargs):
        return ("", "error", 1)

    monkeypatch.setattr(tui_services, "_lanzar_subproceso_cli", fake)
    with pytest.raises(tui_services.TUIPipelineError, match="Video falló"):
        await tui_services.servicio_renderizar_video(proyecto_gen)


def test_servicio_estado_capitulo_checkpoint_error(proyecto_gen):
    raiz = tui_services.ROOT_DIR / "proyectos" / proyecto_gen
    checkpoint_dir = raiz / ".agentes" / "checkpoints"
    checkpoint_dir.mkdir(parents=True)
    (checkpoint_dir / "001_arco_001_cap.json").write_text("no json", encoding="utf-8")
    estado = tui_services.servicio_estado_capitulo(proyecto_gen, "001_arco", "001_cap")
    assert "checkpoint_error" in estado


def test_servicio_resumen_texto_no_existe(tmp_path):
    assert tui_services.servicio_resumen_texto(tmp_path / "no.md") == ""
