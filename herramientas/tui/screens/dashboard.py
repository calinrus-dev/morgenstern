"""Pantalla de dashboard de producción y costes."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import Screen
from textual.widgets import Button, Markdown, Static

from herramientas.services.dashboard_service import DashboardService


class DashboardScreen(Screen[None]):
    """Modal con métricas de producción del proyecto activo."""

    def __init__(self, proyecto: str) -> None:
        super().__init__()
        self.proyecto = proyecto

    def compose(self) -> ComposeResult:
        yield Static(f"Dashboard: {self.proyecto}", id="dashboard-title")
        yield Markdown(self._render_markdown(), id="dashboard-content")
        with Vertical(id="dashboard-actions"):
            yield Button("Cerrar", id="close-dashboard", variant="primary")

    def _render_markdown(self) -> str:
        try:
            dashboard = DashboardService(self.proyecto)
            estado = dashboard.estado_proyecto()
            costes = dashboard.resumen_costes()
            productividad = dashboard.resumen_productividad()
            por_modelo = dashboard.metricas_por_modelo()

            lineas = [f"# Dashboard de {self.proyecto}", ""]
            lineas.append("## Progreso")
            lineas.append(
                f"- Capítulos: {estado['capitulos_con_texto']}/{estado['capitulos_total']} "
                f"({estado['progreso_porcentaje']}%)"
            )
            lineas.append(f"- Palabras totales: {estado['palabras_totales']}")
            lineas.append(f"- Artefactos en staging: {estado['artefactos_en_staging']}")
            lineas.append("")
            lineas.append("## Costes")
            lineas.append(f"- Tokens entrada: {costes.tokens_entrada}")
            lineas.append(f"- Tokens salida: {costes.tokens_salida}")
            lineas.append(f"- Dinero quemado: ${costes.dinero_quemado_usd:.4f} USD")
            if costes.presupuesto_usd:
                lineas.append(
                    f"- Presupuesto: ${costes.presupuesto_usd:.2f} "
                    f"({costes.porcentaje_presupuesto():.1f}% usado)"
                )
            lineas.append("")
            lineas.append("## Productividad")
            lineas.append(f"- Llamadas LLM: {productividad['llamadas_llm']}")
            lineas.append(f"- Coste total: ${productividad['coste_total_usd']:.4f} USD")
            if por_modelo:
                lineas.append("")
                lineas.append("## Por modelo")
                for modelo, m in por_modelo.items():
                    lineas.append(
                        f"- {modelo}: {m['llamadas']} llamadas, ${m['coste_usd']:.4f} USD"
                    )
            presupuesto = dashboard.resumen_presupuesto_diario()
            lineas.append("")
            lineas.append("## Presupuesto diario (LLM)")
            limite = presupuesto["limite_usd"]
            if limite:
                lineas.append(
                    f"- Gastado: ${presupuesto['gastado_usd']:.4f} / ${limite:.2f} USD "
                    f"({(presupuesto['gastado_usd'] / limite) * 100:.1f}%)"
                )
            else:
                lineas.append(f"- Gastado: ${presupuesto['gastado_usd']:.4f} USD (sin límite)")
            lineas.append(f"- Llamadas hoy: {presupuesto['llamadas']}")
            return "\n".join(lineas)
        except Exception as exc:
            return f"# Error\n\nNo se pudo cargar el dashboard: {exc}"

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "close-dashboard":
            self.dismiss()
