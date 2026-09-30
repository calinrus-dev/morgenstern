"""Tests de comportamiento para los handlers del registro de comandos slash.

Este módulo complementa a tests/cli_app/test_commands.py ejecutando la mayoría
 de los handlers con dependencias externas mockeadas; no se tocan APIs reales.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from herramientas.cli_app.commands import (
    cmd_aceptar,
    cmd_adjuntar,
    cmd_arco,
    cmd_artefactos,
    cmd_audio,
    cmd_auto,
    cmd_autopilot,
    cmd_autopilot_continue,
    cmd_autopilot_status,
    cmd_autopilot_stop,
    cmd_capitulo,
    cmd_cd,
    cmd_chat,
    cmd_clear,
    cmd_compilar,
    cmd_config,
    cmd_costes,
    cmd_dashboard,
    cmd_denegar,
    cmd_exit,
    cmd_exportar,
    cmd_find,
    cmd_guardar,
    cmd_guia,
    cmd_init,
    cmd_limpiar_chat,
    cmd_modelo,
    cmd_modificar,
    cmd_mundo,
    cmd_palancas,
    cmd_personaje,
    cmd_personajes,
    cmd_plan,
    cmd_pricing,
    cmd_proveedores,
    cmd_prueba,
    cmd_redactar,
    cmd_reload,
    cmd_resumen,
    cmd_revert,
    cmd_sesiones,
    cmd_status,
    cmd_stop,
    cmd_stream,
    cmd_system,
    cmd_telemetry,
    cmd_tema,
    cmd_validar,
    cmd_video,
)
from herramientas.services import FlightMode


class MockSession:
    """Sesión mínima para ejecutar handlers de commands.py."""

    def __init__(self, tmp_path: Path | None = None) -> None:
        self.active_project: str | None = "demo"
        self.active_node: Any = SimpleNamespace(
            tipo="obra",
            proyecto="demo",
            arco=None,
            capitulo=None,
            ruta=(tmp_path or Path.cwd()) / "proyectos" / "demo",
        )
        self.chat_history: list[dict[str, Any]] = []
        self.chat_session = "default"
        self.state_machine = SimpleNamespace(
            modo=FlightMode.MANUAL,
            transicionar=lambda _m: None,
            es=lambda m: m == FlightMode.MANUAL,
        )
        self.llm_client: Any = SimpleNamespace(proveedor="mock", model="mock-model")
        self.pending_confirmation: dict[str, Any] | None = None
        self.context_shield: Any = SimpleNamespace(
            umbral=100000,
            tokens_usados=lambda _msg: 42,
            proteger_texto=lambda texto: texto,
        )
        self.archivo_adjunto: tuple[str, str] | None = None
        self._running = True
        self._save_called = False
        self.task_registry: Any = SimpleNamespace(
            listar=lambda: [],
            pendientes_aprobadas=lambda: [],
            limpiar=lambda: None,
            agregar=lambda **kwargs: SimpleNamespace(
                id="t1",
                status=SimpleNamespace(value="pending"),
                **kwargs,
            ),
            aprobar=lambda _tid: None,
            marcar_fallida=lambda _tid: None,
        )

    def change_llm(self, proveedor: str | None, modelo: str | None) -> None:
        self.llm_client = SimpleNamespace(
            proveedor=proveedor or "mock",
            model=modelo or "mock-model",
        )

    def set_active_project(self, proyecto: str) -> None:
        self.active_project = proyecto

    def set_active_node(self, nodo: Any) -> None:
        self.active_node = nodo

    def save_chat(self) -> None:
        self._save_called = True


class MockView:
    """Vista mínima que captura toda la salida de los handlers."""

    def __init__(self) -> None:
        self.logs: list[tuple[str, str | None]] = []
        self.notifications: list[tuple[str, str]] = []
        self.printed: list[str] = []
        self.cleared = False

    def log(self, mensaje: str, *, style: str | None = None) -> None:
        self.logs.append((mensaje, style))

    def log_ok(self, mensaje: str) -> None:
        self.logs.append((mensaje, "ok"))

    def log_fail(self, mensaje: str) -> None:
        self.logs.append((mensaje, "fail"))

    def log_phase(self, fase: int | str, total: int, mensaje: str) -> None:
        self.logs.append((f"FASE {fase}/{total} {mensaje}", None))

    def notify(self, mensaje: str, *, severity: str = "info") -> None:
        self.notifications.append((mensaje, severity))

    def print_text(self, texto: str) -> None:
        self.printed.append(texto)

    def print_markdown(self, texto: str) -> None:
        self.printed.append(texto)

    def print_rich(self, texto: Any) -> None:
        self.printed.append(str(texto))

    def render_thinking(self, texto: str) -> None:
        del texto

    def render_diff(self, diff: str, title: str = "") -> None:
        del diff, title

    def _append(self, texto: str) -> None:
        del texto

    def clear(self) -> None:
        self.cleared = True

    def spinner(self, text: str = "Procesando...") -> Any:
        del text

        class _FakeSpinner:
            def start(self) -> None:
                pass

            async def stop(self) -> None:
                pass

        return _FakeSpinner()


@pytest.fixture
def session(tmp_path: Path) -> MockSession:
    return MockSession(tmp_path)


@pytest.fixture
def view() -> MockView:
    return MockView()


# ── Comandos informativos y de configuración ───────────────────────────────


@pytest.mark.asyncio
async def test_cmd_guia(session: MockSession, view: MockView) -> None:
    await cmd_guia(session, [], view)
    assert any("Guía rápida" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_status(session: MockSession, view: MockView) -> None:
    estado = {
        "proyecto": "demo",
        "capitulos_con_texto": 1,
        "capitulos_total": 2,
        "progreso_porcentaje": 50.0,
        "palabras_totales": 100,
        "artefactos_en_staging": 0,
        "tareas_pendientes_aprobadas": 0,
        "detalle_arcos": [
            {
                "nombre": "001_arco",
                "con_texto": 1,
                "total": 2,
                "progreso": 50.0,
                "palabras": 100,
            }
        ],
    }
    with patch("herramientas.cli_app.commands.status_commands.DashboardService") as mock_dash:
        mock_dash.return_value.estado_proyecto.return_value = estado
        await cmd_status(session, [], view)
    assert any("Estado del proyecto" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_costes(session: MockSession, view: MockView) -> None:
    snapshot = MagicMock()
    snapshot.tokens_entrada = 10
    snapshot.tokens_salida = 20
    snapshot.tokens_total = 30
    snapshot.iteraciones = 2
    snapshot.dinero_quemado_usd = 0.0012
    snapshot.presupuesto_usd = 10.0
    snapshot.porcentaje_presupuesto.return_value = 0.01
    with patch("herramientas.cli_app.commands.status_commands.DashboardService") as mock_dash:
        mock_dash.return_value.resumen_costes.return_value = snapshot
        await cmd_costes(session, [], view)
    assert any("Costes de producción" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_config(session: MockSession, view: MockView) -> None:
    await cmd_config(session, [], view)
    assert any("Configuración de entorno" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_pricing(session: MockSession, view: MockView) -> None:
    await cmd_pricing(session, [], view)
    assert any("Pricing" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_proveedores(session: MockSession, view: MockView) -> None:
    await cmd_proveedores(session, [], view)
    assert any("Proveedores" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_modelo_muestra_actual(session: MockSession, view: MockView) -> None:
    await cmd_modelo(session, [], view)
    assert any("mock" in msg for msg, _ in view.logs)


# ── Comandos de creación estructural ───────────────────────────────────────


@pytest.mark.asyncio
async def test_cmd_init(session: MockSession, view: MockView) -> None:
    with patch(
        "herramientas.cli_app.commands.project_commands.ApplicationService.crear_proyecto",
        return_value=Path("proyectos/demo"),
    ):
        await cmd_init(session, ["demo"], view)
    assert any("Proyecto creado" in n for n, _ in view.notifications)


@pytest.mark.asyncio
async def test_cmd_arco(session: MockSession, view: MockView) -> None:
    with patch(
        "herramientas.cli_app.commands.project_commands.ApplicationService.crear_arco",
        return_value=Path("proyectos/demo/arcos/001_arco"),
    ):
        await cmd_arco(session, ["demo", "001_arco", "El Arco"], view)
    assert any("Arco creado" in n for n, _ in view.notifications)


@pytest.mark.asyncio
async def test_cmd_capitulo(session: MockSession, view: MockView) -> None:
    with patch(
        "herramientas.cli_app.commands.project_commands.ApplicationService.crear_capitulo",
        return_value=Path("proyectos/demo/arcos/001_arco/capitulos/001_cap"),
    ):
        await cmd_capitulo(session, ["demo", "001_arco", "001_cap", "El Capítulo"], view)
    assert any("Capítulo creado" in n for n, _ in view.notifications)


@pytest.mark.asyncio
async def test_cmd_personaje(session: MockSession, view: MockView) -> None:
    with patch(
        "herramientas.cli_app.commands.project_commands.ApplicationService.crear_personaje",
        return_value=Path("proyectos/demo/personajes/001_elena"),
    ):
        await cmd_personaje(session, ["demo", "Elena", "--rol", "protagonista"], view)
    assert any("Personaje creado" in n for n, _ in view.notifications)


# ── Navegación y resúmenes ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cmd_find(session: MockSession, view: MockView, tmp_path: Path) -> None:
    proyecto = tmp_path / "demo_find"
    proyecto.mkdir()
    with patch(
        "herramientas.cli_app.commands.project_commands.ApplicationService.listar_proyectos",
        return_value=[proyecto],
    ):
        await cmd_find(session, ["demo_find"], view)
    assert session.active_project == "demo_find"


@pytest.mark.asyncio
async def test_cmd_cd(session: MockSession, view: MockView) -> None:
    await cmd_cd(session, ["demo", "001_arco", "001_cap"], view)
    assert session.active_node is not None
    assert session.active_node.tipo == "capitulo"
    assert session.active_node.arco == "001_arco"
    assert session.active_node.capitulo == "001_cap"


@pytest.mark.asyncio
async def test_cmd_resumen(session: MockSession, view: MockView, tmp_path: Path) -> None:
    session.active_node = SimpleNamespace(
        tipo="capitulo",
        proyecto="demo",
        arco="001_arco",
        capitulo="001_cap",
        ruta=tmp_path,
    )
    ruta = (
        tmp_path
        / "proyectos"
        / "demo"
        / "arcos"
        / "001_arco"
        / "capitulos"
        / "001_cap"
        / "resumen_capitulo.md"
    )
    ruta.parent.mkdir(parents=True)
    ruta.write_text("# Resumen\n\nTexto de prueba.", encoding="utf-8")
    with patch("herramientas.cli_app.commands.chapter_commands.paths_mod.ROOT_DIR", tmp_path):
        await cmd_resumen(session, [], view)
    assert any("Resumen" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_personajes(session: MockSession, view: MockView, tmp_path: Path) -> None:
    personajes = tmp_path / "proyectos" / "demo" / "personajes"
    personajes.mkdir(parents=True)
    (personajes / "001_elena").mkdir()
    with patch("herramientas.cli_app.commands.project_commands.paths_mod.ROOT_DIR", tmp_path):
        await cmd_personajes(session, [], view)
    assert any("001_elena" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_mundo(session: MockSession, view: MockView, tmp_path: Path) -> None:
    mundo = tmp_path / "proyectos" / "demo" / "mundo"
    mundo.mkdir(parents=True)
    (mundo / "geografia.md").write_text("# Geografía", encoding="utf-8")
    with patch("herramientas.cli_app.commands.project_commands.paths_mod.ROOT_DIR", tmp_path):
        await cmd_mundo(session, [], view)
    assert any("geografia.md" in p for p in view.printed)


# ── Casos de uso de producción ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cmd_redactar(session: MockSession, view: MockView) -> None:
    session.active_node = SimpleNamespace(
        tipo="capitulo",
        proyecto="demo",
        arco="001_arco",
        capitulo="001_cap",
        ruta=Path.cwd(),
    )
    target = "herramientas.cli_app.commands.chapter_commands.use_cases.redactar_capitulo"
    with patch(target) as mock_uc:
        await cmd_redactar(session, [], view)
        mock_uc.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_validar(session: MockSession, view: MockView) -> None:
    session.active_node = SimpleNamespace(
        tipo="capitulo",
        proyecto="demo",
        arco="001_arco",
        capitulo="001_cap",
        ruta=Path.cwd(),
    )
    target = "herramientas.cli_app.commands.chapter_commands.use_cases.validar_capitulo"
    with patch(target) as mock_uc:
        await cmd_validar(session, [], view)
        mock_uc.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_compilar(session: MockSession, view: MockView) -> None:
    target = "herramientas.cli_app.commands.export_commands.use_cases.compilar_proyecto"
    with patch(target) as mock_uc:
        await cmd_compilar(session, [], view)
        mock_uc.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_audio(session: MockSession, view: MockView) -> None:
    target = "herramientas.cli_app.commands.export_commands.use_cases.renderizar_audio"
    with patch(target) as mock_uc:
        await cmd_audio(session, [], view)
        mock_uc.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_video(session: MockSession, view: MockView) -> None:
    target = "herramientas.cli_app.commands.export_commands.use_cases.renderizar_video"
    with patch(target) as mock_uc:
        await cmd_video(session, [], view)
        mock_uc.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_exportar_capitulo(session: MockSession, view: MockView) -> None:
    session.active_node = SimpleNamespace(
        tipo="capitulo",
        proyecto="demo",
        arco="001_arco",
        capitulo="001_cap",
        ruta=Path.cwd(),
    )
    target = "herramientas.cli_app.commands.export_commands.use_cases.exportar_capitulo"
    with patch(target) as mock_uc:
        await cmd_exportar(session, ["capitulo", "epub"], view)
        mock_uc.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_exportar_obra(session: MockSession, view: MockView) -> None:
    target = "herramientas.cli_app.commands.export_commands.use_cases.exportar_obra"
    with patch(target) as mock_uc:
        await cmd_exportar(session, ["obra", "md"], view)
        mock_uc.assert_awaited_once()


# ── Chat, sesiones y adjuntos ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cmd_chat_libre(session: MockSession, view: MockView) -> None:
    target = "herramientas.cli_app.commands.chat_commands.enviar_chat_stream"
    with patch(target, new=AsyncMock()) as mock_stream:
        await cmd_chat(session, ["hola", "mundo"], view)
        mock_stream.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_chat_gestionar(session: MockSession, view: MockView) -> None:
    session.active_node = SimpleNamespace(
        tipo="capitulo",
        proyecto="demo",
        arco="001_arco",
        capitulo="001_cap",
        ruta=Path.cwd(),
    )
    target = "herramientas.cli_app.commands.chat_commands.gestionar_chat"
    with patch(target, new=AsyncMock()) as mock_gestionar:
        await cmd_chat(session, ["listar"], view)
        mock_gestionar.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_sesiones(session: MockSession, view: MockView) -> None:
    session.active_node = SimpleNamespace(
        tipo="capitulo",
        proyecto="demo",
        arco="001_arco",
        capitulo="001_cap",
        ruta=Path.cwd(),
    )
    target = "herramientas.cli_app.commands.chat_commands.gestionar_chat"
    with patch(target, new=AsyncMock()) as mock_gestionar:
        await cmd_sesiones(session, [], view)
        mock_gestionar.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_adjuntar(session: MockSession, view: MockView, tmp_path: Path) -> None:
    archivo = tmp_path / "nota.md"
    archivo.write_text("contenido adjunto", encoding="utf-8")
    with patch(
        "herramientas.cli_app.commands.chat_commands._prompt_async",
        new=AsyncMock(return_value=str(archivo)),
    ):
        await cmd_adjuntar(session, [], view)
    assert session.archivo_adjunto is not None
    assert session.archivo_adjunto[0] == str(archivo)


# ── Artefactos, modificaciones y planificación ─────────────────────────────


@pytest.mark.asyncio
async def test_cmd_artefactos(session: MockSession, view: MockView) -> None:
    artifacto = SimpleNamespace(task_id="t_001", tipo="texto", arco="001_arco", capitulo="001_cap")
    with patch("herramientas.cli_app.commands.artifact_commands.ArtifactService") as mock_svc:
        mock_svc.return_value.listar_artefactos.return_value = [artifacto]
        await cmd_artefactos(session, [], view)
    assert any("t_001" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_modificar(session: MockSession, view: MockView) -> None:
    session.pending_confirmation = {"tool_name": "create_artifact", "task_id": "t_001"}
    with patch("herramientas.cli_app.commands.artifact_commands.ArtifactService") as mock_svc:
        await cmd_modificar(session, ["t_001", "más diálogo"], view)
        mock_svc.return_value.modificar.assert_called_once_with("t_001", "más diálogo")


@pytest.mark.asyncio
async def test_cmd_revert(session: MockSession, view: MockView) -> None:
    with patch("herramientas.cli_app.commands.artifact_commands.ArtifactService") as mock_svc:
        mock_svc.return_value.revertir.return_value = Path("texto_v001.md")
        await cmd_revert(session, ["t_001"], view)
        mock_svc.return_value.revertir.assert_called_once_with("t_001")


@pytest.mark.asyncio
async def test_cmd_plan(session: MockSession, view: MockView, tmp_path: Path) -> None:
    base = tmp_path / "proyectos" / "demo" / "arcos" / "001_arco" / "capitulos" / "001_cap"
    base.mkdir(parents=True)
    tareas: list[Any] = []
    session.task_registry = SimpleNamespace(
        listar=lambda: tareas,
        limpiar=lambda: tareas.clear(),
        agregar=lambda *_args, **_kwargs: SimpleNamespace(
            id="t1",
            status=SimpleNamespace(value="pending"),
            arco="001_arco",
            capitulo="001_cap",
            descripcion="producir capítulos",
        ),
    )
    with patch("herramientas.cli_app.commands.autopilot_commands.paths_mod.ROOT_DIR", tmp_path):
        await cmd_plan(session, ["producir capítulos"], view)
    assert any("Plan de Trabajo" in p or "No hay tareas" in p for p in view.printed)


# ── Autopilot ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cmd_auto(session: MockSession, view: MockView) -> None:
    target = "herramientas.cli_app.commands.autopilot_commands.use_cases.ejecutar_autopilot"
    with patch(target, new=AsyncMock()) as mock_auto:
        await cmd_auto(session, [], view)
        mock_auto.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_stop(session: MockSession, view: MockView) -> None:
    session.pending_confirmation = {"tool_name": "x"}
    await cmd_stop(session, [], view)
    assert session.pending_confirmation is None


@pytest.mark.asyncio
async def test_cmd_autopilot(session: MockSession, view: MockView) -> None:
    plan = [{"arco": "001_arco", "capitulo": "001_cap", "descripcion": "escribir"}]
    with (
        patch("herramientas.cli_app.commands.autopilot_commands.ApplicationService") as mock_app,
        patch(
            "herramientas.cli_app.commands.autopilot_commands.use_cases.ejecutar_autopilot_plan",
            new=AsyncMock(),
        ),
    ):
        mock_app.return_value.planificar_autopilot = AsyncMock(return_value=plan)
        await cmd_autopilot(session, ["escribir todo"], view)
    assert session.pending_confirmation is not None
    assert session.pending_confirmation.get("tool_name") == "autopilot"


@pytest.mark.asyncio
async def test_cmd_autopilot_stop(session: MockSession, view: MockView) -> None:
    await cmd_autopilot_stop(session, [], view)
    assert any("detenido" in n.lower() for n, _ in view.notifications)


@pytest.mark.asyncio
async def test_cmd_autopilot_status(session: MockSession, view: MockView) -> None:
    await cmd_autopilot_status(session, [], view)
    assert any("Estado autopilot" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_autopilot_continue(session: MockSession, view: MockView) -> None:
    target = "herramientas.cli_app.commands.autopilot_commands.use_cases.ejecutar_autopilot"
    with patch(target, new=AsyncMock()) as mock_auto:
        await cmd_autopilot_continue(session, [], view)
        mock_auto.assert_awaited_once()


# ── Utilidades de UI y sistema ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_cmd_clear(session: MockSession, view: MockView) -> None:
    await cmd_clear(session, [], view)
    assert view.cleared


@pytest.mark.asyncio
async def test_cmd_reload(session: MockSession, view: MockView) -> None:
    await cmd_reload(session, [], view)
    assert view.logs


@pytest.mark.asyncio
async def test_cmd_guardar(session: MockSession, view: MockView) -> None:
    await cmd_guardar(session, [], view)
    assert session._save_called


@pytest.mark.asyncio
async def test_cmd_limpiar_chat(session: MockSession, view: MockView) -> None:
    session.chat_history.append({"rol": "user", "mensaje": "hola"})
    await cmd_limpiar_chat(session, [], view)
    assert session.chat_history == []


@pytest.mark.asyncio
async def test_cmd_tema(session: MockSession, view: MockView) -> None:
    await cmd_tema(session, [], view)
    assert view.notifications


@pytest.mark.asyncio
async def test_cmd_dashboard(session: MockSession, view: MockView) -> None:
    estado = {
        "proyecto": "demo",
        "capitulos_con_texto": 0,
        "capitulos_total": 0,
        "progreso_porcentaje": 0.0,
        "palabras_totales": 0,
        "artefactos_en_staging": 0,
        "tareas_pendientes_aprobadas": 0,
        "detalle_arcos": [],
    }
    snapshot = MagicMock()
    snapshot.tokens_entrada = 0
    snapshot.tokens_salida = 0
    snapshot.tokens_total = 0
    snapshot.iteraciones = 0
    snapshot.dinero_quemado_usd = 0.0
    snapshot.presupuesto_usd = None
    with patch("herramientas.cli_app.commands.status_commands.DashboardService") as mock_dash:
        mock_dash.return_value.estado_proyecto.return_value = estado
        mock_dash.return_value.resumen_costes.return_value = snapshot
        await cmd_dashboard(session, [], view)
    assert any("Estado del proyecto" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_telemetry(session: MockSession, view: MockView) -> None:
    with patch("herramientas.services.telemetry.get_collector") as mock_get:
        mock_get.return_value.summary.return_value = {"llm_calls": 1}
        await cmd_telemetry(session, [], view)
    assert any("Métricas" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_exit(session: MockSession, view: MockView) -> None:
    with patch("herramientas.cli_app.commands.system_commands.get_app") as mock_get:
        await cmd_exit(session, [], view)
        mock_get.return_value.exit.assert_called_once()
    assert session._running is False


@pytest.mark.asyncio
async def test_cmd_palancas(session: MockSession, view: MockView) -> None:
    await cmd_palancas(session, [], view)
    assert any("Jaula Semántica" in p for p in view.printed)


@pytest.mark.asyncio
async def test_cmd_system_sin_editor(
    session: MockSession, view: MockView, tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.delenv("EDITOR", raising=False)
    with (
        patch("herramientas.cli_app.commands.system_commands.paths_mod.ROOT_DIR", tmp_path),
        patch(
            "herramientas.cli_app.commands.system_commands._prompt_async",
            side_effect=["línea de prueba", EOFError()],
        ),
    ):
        await cmd_system(session, [], view)
    assert any("guardado" in n.lower() for n, _ in view.notifications)


@pytest.mark.asyncio
async def test_cmd_system_editor_falla(
    session: MockSession, view: MockView, tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setenv("EDITOR", "fake_editor")
    with (
        patch("herramientas.cli_app.commands.system_commands.paths_mod.ROOT_DIR", tmp_path),
        patch(
            "herramientas.cli_app.commands.system_commands.subprocess.run",
            side_effect=Exception("editor no disponible"),
        ),
        patch(
            "herramientas.cli_app.commands.system_commands._prompt_async",
            side_effect=["contenido fallback", EOFError()],
        ),
    ):
        await cmd_system(session, [], view)
    assert any("No se pudo abrir" in n for n, _ in view.notifications)


# ── Handlers adicionales para aumentar cobertura ───────────────────────────


@pytest.mark.asyncio
async def test_cmd_aceptar_artefacto(session: MockSession, view: MockView) -> None:
    session.pending_confirmation = {"tool_name": "create_artifact", "task_id": "t_001"}
    session.state_machine.es = lambda m: m == FlightMode.WAITING_HUMAN
    with patch("herramientas.cli_app.commands.artifact_commands.ArtifactService") as mock_svc:
        mock_svc.return_value.aplicar.return_value = Path("texto_v002.md")
        await cmd_aceptar(session, [], view)
    assert session.pending_confirmation is None
    assert any("Aplicado" in msg for msg, _ in view.logs)


@pytest.mark.asyncio
async def test_cmd_aceptar_init_project(session: MockSession, view: MockView) -> None:
    session.active_project = None
    session.pending_confirmation = {
        "tool_name": "init_project",
        "task_id": "nuevo_proyecto",
        "arguments": {"slug": "nuevo_proyecto", "nombre": "Nuevo Proyecto"},
    }
    session.state_machine.es = lambda m: m == FlightMode.WAITING_HUMAN
    with patch("herramientas.cli_app.commands.artifact_commands.StructureService") as mock_svc:
        mock_svc.return_value.init_project.return_value = Path("proyectos/nuevo_proyecto")
        await cmd_aceptar(session, [], view)
    assert session.active_project == "nuevo_proyecto"


@pytest.mark.asyncio
async def test_cmd_aceptar_create_arc(session: MockSession, view: MockView) -> None:
    session.pending_confirmation = {
        "tool_name": "create_arc",
        "task_id": "nuevo_arco",
        "arguments": {"slug": "nuevo_arco", "titulo": "Nuevo Arco"},
    }
    session.state_machine.es = lambda m: m == FlightMode.WAITING_HUMAN
    with patch("herramientas.cli_app.commands.artifact_commands.StructureService") as mock_svc:
        mock_svc.return_value.create_arc.return_value = Path("proyectos/demo/arcos/001_nuevo_arco")
        await cmd_aceptar(session, [], view)
    assert any("Arco creado" in msg for msg, _ in view.logs)


@pytest.mark.asyncio
async def test_cmd_aceptar_autopilot(session: MockSession, view: MockView) -> None:
    session.pending_confirmation = {
        "tool_name": "autopilot",
        "task_id": "autopilot",
        "arguments": {
            "objetivo": "escribir",
            "plan": [{"arco": "001_arco", "capitulo": "001_cap"}],
        },
    }
    session.state_machine.es = lambda m: m == FlightMode.WAITING_HUMAN
    with patch(
        "herramientas.cli_app.commands.artifact_commands.use_cases.ejecutar_autopilot_plan",
        new=AsyncMock(),
    ):
        await cmd_aceptar(session, [], view)
    assert session.pending_confirmation is None


@pytest.mark.asyncio
async def test_cmd_denegar_artefacto(session: MockSession, view: MockView) -> None:
    session.pending_confirmation = {"tool_name": "create_artifact", "task_id": "t_001"}
    session.state_machine.es = lambda m: m == FlightMode.WAITING_HUMAN
    with patch("herramientas.cli_app.commands.artifact_commands.ArtifactService") as mock_svc:
        await cmd_denegar(session, [], view)
        mock_svc.return_value.rechazar.assert_called_once_with("t_001")
    assert session.pending_confirmation is None


@pytest.mark.asyncio
async def test_cmd_stream(session: MockSession, view: MockView) -> None:
    target = "herramientas.cli_app.commands.chat_commands.enviar_chat_stream"
    with patch(target, new=AsyncMock()) as mock_stream:
        await cmd_stream(session, ["hola"], view)
        mock_stream.assert_awaited_once()


@pytest.mark.asyncio
async def test_cmd_prueba(session: MockSession, view: MockView) -> None:
    with patch(
        "herramientas.services.demo_tester.ejecutar_demo_completo",
        new=AsyncMock(return_value=(True, "Integración verificada.")),
    ):
        await cmd_prueba(session, [], view)
    assert any("superada" in msg.lower() for msg, _ in view.logs)
