"""Tests para la pantalla de dashboard de producción."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from textual.widgets import Button, Markdown, Static

from herramientas.services.dashboard_service import DashboardService
from herramientas.services.models import CostSnapshot
from herramientas.tui.screens.dashboard import DashboardScreen


@pytest.fixture
def dashboard_service_mock() -> MagicMock:
    """Mock completo de DashboardService con datos representativos."""
    mock = MagicMock(spec=DashboardService)
    mock.estado_proyecto.return_value = {
        "proyecto": "demo",
        "arcos": 2,
        "capitulos_total": 10,
        "capitulos_con_texto": 4,
        "capitulos_pendientes": 6,
        "palabras_totales": 12345,
        "progreso_porcentaje": 40.0,
        "artefactos_en_staging": 3,
        "tareas_pendientes_aprobadas": 1,
        "detalle_arcos": [],
    }
    mock.resumen_costes.return_value = CostSnapshot(
        tokens_entrada=1000,
        tokens_salida=500,
        dinero_quemado_usd=1.2345,
        iteraciones=7,
        presupuesto_usd=10.0,
    )
    mock.resumen_productividad.return_value = {
        "capitulos_completados": 4,
        "capitulos_total": 10,
        "palabras_totales": 12345,
        "llamadas_llm": 20,
        "coste_total_usd": 2.5,
    }
    mock.metricas_por_modelo.return_value = {
        "openai/gpt-4": {
            "tokens_in": 800,
            "tokens_out": 400,
            "coste_usd": 1.0,
            "llamadas": 10,
        },
    }
    mock.resumen_presupuesto_diario.return_value = {
        "limite_usd": 5.0,
        "gastado_usd": 1.5,
        "tokens_in": 200,
        "tokens_out": 100,
        "llamadas": 3,
    }
    return mock


def test_dashboard_screen_guarda_proyecto() -> None:
    screen = DashboardScreen("demo")
    assert screen.proyecto == "demo"


@pytest.mark.asyncio
async def test_compose_genera_widgets_esperados() -> None:
    from textual.app import App, ComposeResult

    class TestApp(App[None]):
        def compose(self) -> ComposeResult:
            yield Static("app")

    app = TestApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        screen = DashboardScreen("demo")
        app.push_screen(screen)
        await pilot.pause()

        assert screen.query_one("#dashboard-title", Static)
        assert screen.query_one("#dashboard-content")
        assert screen.query_one("#dashboard-actions")
        assert screen.query_one("#close-dashboard", Button)


def test_render_markdown_incluye_metricas(
    dashboard_service_mock: MagicMock,
) -> None:
    with patch(
        "herramientas.tui.screens.dashboard.DashboardService",
        return_value=dashboard_service_mock,
    ):
        screen = DashboardScreen("demo")
        texto = screen._render_markdown()

    assert "# Dashboard de demo" in texto
    assert "Capítulos: 4/10 (40.0%)" in texto
    assert "Palabras totales: 12345" in texto
    assert "Artefactos en staging: 3" in texto
    assert "Tokens entrada: 1000" in texto
    assert "Tokens salida: 500" in texto
    assert "Dinero quemado: $1.2345 USD" in texto
    assert "Presupuesto: $10.00 (12.3% usado)" in texto
    assert "Llamadas LLM: 20" in texto
    assert "openai/gpt-4" in texto
    assert "Gastado: $1.5000 / $5.00 USD (30.0%)" in texto
    assert "Llamadas hoy: 3" in texto


def test_render_markdown_sin_presupuesto(
    dashboard_service_mock: MagicMock,
) -> None:
    dashboard_service_mock.resumen_costes.return_value = CostSnapshot(
        tokens_entrada=100,
        tokens_salida=50,
        dinero_quemado_usd=0.5,
        presupuesto_usd=None,
    )
    dashboard_service_mock.resumen_presupuesto_diario.return_value = {
        "limite_usd": None,
        "gastado_usd": 0.1,
        "tokens_in": 10,
        "tokens_out": 5,
        "llamadas": 1,
    }
    dashboard_service_mock.metricas_por_modelo.return_value = {}

    with patch(
        "herramientas.tui.screens.dashboard.DashboardService",
        return_value=dashboard_service_mock,
    ):
        screen = DashboardScreen("demo")
        texto = screen._render_markdown()

    assert "Dinero quemado: $0.5000 USD" in texto
    assert "Presupuesto: $" not in texto
    assert "Gastado: $0.1000 USD (sin límite)" in texto
    assert "## Por modelo" not in texto


def test_render_markdown_maneja_excepcion() -> None:
    with patch(
        "herramientas.tui.screens.dashboard.DashboardService",
        side_effect=RuntimeError("boom"),
    ):
        screen = DashboardScreen("demo")
        texto = screen._render_markdown()

    assert "# Error" in texto
    assert "No se pudo cargar el dashboard" in texto
    assert "boom" in texto


def test_on_button_pressed_cierra_dashboard(monkeypatch: pytest.MonkeyPatch) -> None:
    screen = DashboardScreen("demo")
    cerrado = {"veces": 0}

    def fake_dismiss() -> None:
        cerrado["veces"] += 1

    monkeypatch.setattr(screen, "dismiss", fake_dismiss)

    boton = Button("Cerrar", id="close-dashboard", variant="primary")
    evento = Button.Pressed(boton)
    screen.on_button_pressed(evento)

    assert cerrado["veces"] == 1


def test_on_button_pressed_ignora_otros_botones(monkeypatch: pytest.MonkeyPatch) -> None:
    screen = DashboardScreen("demo")
    cerrado = {"veces": 0}

    def fake_dismiss() -> None:
        cerrado["veces"] += 1

    monkeypatch.setattr(screen, "dismiss", fake_dismiss)

    boton = Button("Otro", id="otro-boton")
    evento = Button.Pressed(boton)
    screen.on_button_pressed(evento)

    assert cerrado["veces"] == 0


@pytest.mark.asyncio
async def test_dashboard_screen_renderiza_en_app() -> None:
    """Integración ligera: la pantalla se puede empujar y contiene el título."""
    from textual.app import App, ComposeResult

    class TestApp(App[None]):
        def compose(self) -> ComposeResult:
            yield Static("app")

    app = TestApp()
    with patch(
        "herramientas.tui.screens.dashboard.DashboardService",
        return_value=_make_dashboard_mock(),
    ):
        async with app.run_test() as pilot:
            await pilot.pause()
            screen = DashboardScreen("demo")
            app.push_screen(screen)
            await pilot.pause()

            assert app.screen is screen
            contenido = screen.query_one("#dashboard-content", Markdown)
            assert "# Dashboard de demo" in contenido._markdown


def _make_dashboard_mock() -> MagicMock:
    """Helper no-fixture para el test async."""
    mock = MagicMock(spec=DashboardService)
    mock.estado_proyecto.return_value = {
        "proyecto": "demo",
        "arcos": 0,
        "capitulos_total": 0,
        "capitulos_con_texto": 0,
        "capitulos_pendientes": 0,
        "palabras_totales": 0,
        "progreso_porcentaje": 0.0,
        "artefactos_en_staging": 0,
        "tareas_pendientes_aprobadas": 0,
        "detalle_arcos": [],
    }
    mock.resumen_costes.return_value = CostSnapshot()
    mock.resumen_productividad.return_value = {
        "capitulos_completados": 0,
        "capitulos_total": 0,
        "palabras_totales": 0,
        "llamadas_llm": 0,
        "coste_total_usd": 0.0,
    }
    mock.metricas_por_modelo.return_value = {}
    mock.resumen_presupuesto_diario.return_value = {
        "limite_usd": None,
        "gastado_usd": 0.0,
        "tokens_in": 0,
        "tokens_out": 0,
        "llamadas": 0,
    }
    return mock
