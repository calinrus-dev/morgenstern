"""Comandos de metadatos, pricing, proveedores y tema del CLI de MORGENSTERN."""

from __future__ import annotations

import os

from herramientas.cli_app.commands.base import Command
from herramientas.cli_app.session import MorgenSession
from herramientas.cli_app.view import CLIView
from herramientas.services import get_collector, listar_modelos_con_costes


async def cmd_pricing(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del session, args
    modelos = listar_modelos_con_costes()
    view.print_text("Pricing de modelos LLM (USD/Mtok):")
    view.print_text(f"{'Proveedor / Modelo':<30} {'Entrada':>12} {'Salida':>12}")
    for key, tarifas in sorted(modelos.items()):
        view.print_text(f"{key:<30} {tarifas['in']:>12.2f} {tarifas['out']:>12.2f}")


async def cmd_proveedores(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del session, args
    from herramientas import setup_assistant

    proveedor_actual = os.getenv("LLM_PROVIDER", "no configurado")
    modelo_actual = os.getenv("LLM_MODEL", "no configurado")
    view.print_text("Proveedores de LLM:")
    view.print_text(f"  Actual: {proveedor_actual} / {modelo_actual}")
    p = setup_assistant.proveedor_por_id(proveedor_actual)
    if p and p.env_key:
        key = os.getenv(p.env_key, "")
        if key and not setup_assistant.es_placeholder(key):
            estado = "configurada"
        else:
            estado = "no configurada"
        view.print_text(f"  API key: {estado}")
    view.print_text("")
    view.print_text("Soportados:")
    for p in setup_assistant.PROVEEDORES_LLM:
        marca = " ⭐ recomendado" if p.recomendado else ""
        view.print_text(f"  {p.id} — {p.nombre}{marca}")


async def cmd_telemetry(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args, session
    resumen = get_collector().summary()
    lineas = ["## Métricas de sesión"]
    for clave, valor in resumen.items():
        if clave == "timestamp":
            continue
        lineas.append(f"- **{clave}**: {valor}")
    view.print_markdown("\n".join(lineas))


async def cmd_tema(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del session
    from herramientas.cli_app.theme import set_tema_claro, set_tema_oscuro, toggle_tema

    if args:
        modo = args[0].lower()
        if modo in {"claro", "light"}:
            set_tema_claro()
        elif modo in {"oscuro", "dark"}:
            set_tema_oscuro()
        else:
            view.notify("Uso: /tema [claro|oscuro]", severity="warning")
            return
    else:
        toggle_tema()
    if hasattr(view, "reload_theme"):
        view.reload_theme()
    view.notify("Tema actualizado.")


async def cmd_palancas(session: MorgenSession, args: list[str], view: CLIView) -> None:
    del args, session
    lineas = [
        "## 🛠️ Jaula Semántica de 6 Palancas",
        "MORGENSTERN implementa una jaula semántica de 6 palancas "
        "de acción controladas para el agente:",
        "",
        "| Palanca | Herramienta | Descripción | Estado |",
        "| :--- | :--- | :--- | :---: |",
        "| **1. read** | `read` | "
        "Lectura de archivos Markdown del proyecto activo | 🟢 OK |",
        "| **2. edit_staging** | `create_artifact`, `edit_staging` | "
        "Escritura/edición en zona de aislamiento (staging) | 🟢 OK |",
        "| **3. audit** | `audit` | "
        "Auditoría de estilo y consistencia (Multi-Agent Audit) | 🟢 OK |",
        "| **4. plan** | `plan` | "
        "Manipulación controlada del registro de tareas | 🟢 OK |",
        "| **5. search_lore** | `search_lore` | "
        "Recuperación híbrida TF-IDF + sqlite-vec de documentos | 🟢 OK |",
        "| **6. compile_verify** | `compile_verify` | "
        "Compilación EPUB/audio/vídeo y chequeo de CanonGuard | 🟢 OK |",
        "",
        "Estas palancas aseguran que el agente no pueda realizar path traversal, "
        "modificar archivos críticos fuera de staging ni ejecutar código arbitrario.",
    ]
    view.print_markdown("\n".join(lineas))


COMMANDS: list[Command] = [
    Command("pricing", "tabla de precios de modelos", cmd_pricing),
    Command("proveedores", "proveedores LLM configurados", cmd_proveedores),
    Command("telemetry", "mostrar métricas de sesión", cmd_telemetry),
    Command(
        "tema",
        "alternar claro/oscuro",
        cmd_tema,
        arg_choices={0: ["claro", "light", "oscuro", "dark"]},
    ),
    Command(
        "palancas",
        "visualizar las 6 palancas semánticas del agente",
        cmd_palancas,
    ),
]
