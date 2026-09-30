"""Explorador y ventanas del espacio de trabajo, desacoplados del bucle del agente."""

from __future__ import annotations

import logging
import os
import re
import shlex
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rich.markdown import Markdown
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Select, Static, Tree

from herramientas.conversational_cli.global_tools import PROVEEDORES_SOPORTADOS
from herramientas.services.work_schema import WORK_SCHEMAS, cargar_esquema_proyecto
from herramientas.services.workspace_browser import WorkspaceBrowser, WorkspaceEntry

logger = logging.getLogger(__name__)


class WorkspacePanel(Vertical):
    """Árbol perezoso: solo carga los directorios que el usuario abre."""

    class Selected(Message):
        def __init__(self, entry: WorkspaceEntry) -> None:
            super().__init__()
            self.entry = entry

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.browser = WorkspaceBrowser()
        self.project: str | None = None
        self._loaded: set[Path] = set()

    def compose(self) -> ComposeResult:
        yield Static("ESPACIO DE TRABAJO", classes="workspace-title")
        with Horizontal(classes="workspace-buttons"):
            yield Button("Proyectos", id="workspace-projects")
            yield Button("+", id="workspace-new", tooltip="Crear proyecto")
        yield Static("Sin proyecto seleccionado", id="workspace-summary", markup=False)
        yield Tree[WorkspaceEntry]("Selecciona un proyecto", id="workspace-tree")
        with Horizontal(classes="workspace-buttons"):
            yield Button("+ Nivel", id="workspace-node")
            yield Button("↻", id="workspace-refresh", tooltip="Recargar documentos")
        yield Static(
            "Enter abre · Flechas navegan\nCtrl+W oculta el explorador", id="workspace-hint"
        )

    def show_project(self, project: str | None, *, force: bool = False) -> None:
        """Actualiza el árbol solo al cambiar de proyecto o pedir recarga explícita."""
        if project == self.project and not force:
            return
        self.project = project
        tree = self.query_one(Tree)
        tree.clear()
        self._loaded.clear()
        self.query_one("#workspace-node", Button).disabled = project is None
        summary = self.query_one("#workspace-summary", Static)
        if not project:
            tree.root.set_label("Sin proyecto")
            tree.root.data = None
            summary.update("Abre o crea un proyecto para explorar su estructura y documentos.")
            return
        try:
            entry = self.browser.entry(self.browser.projects / project)
            schema = cargar_esquema_proyecto(project, root_dir=self.browser.root)
            tree.root.data = entry
            tree.root.set_label(Text(project))
            summary.update(schema.etiqueta)
            self._load(tree.root)
            tree.root.expand()
        except (OSError, ValueError) as exc:
            logger.warning("No se pudo abrir el explorador: %s", exc)
            summary.update(f"No se pudo abrir: {exc}")

    def _load(self, node: Any) -> None:
        entry = node.data
        if entry is None or not entry.directory or entry.path in self._loaded:
            return
        try:
            children = self.browser.children(entry.path)
        except (OSError, ValueError) as exc:
            logger.warning("No se pudo listar el directorio: %s", exc)
            self.notify(str(exc), severity="error")
            return
        for child in children:
            label = Text(child.path.name)
            node.add(label, data=child, allow_expand=child.directory)
        self._loaded.add(entry.path)

    def on_tree_node_expanded(self, event: Tree.NodeExpanded[WorkspaceEntry]) -> None:
        self._load(event.node)

    def on_tree_node_selected(self, event: Tree.NodeSelected[WorkspaceEntry]) -> None:
        event.stop()
        if event.node.data:
            self.post_message(self.Selected(event.node.data))


class WorkbenchModal(ModalScreen[Any]):
    """Ventana accesible con Escape y tamaño adaptable."""

    BINDINGS = [("escape", "dismiss", "Cerrar")]
    DEFAULT_CSS = """
    WorkbenchModal { align: center middle; background: $background 75%; }
    WorkbenchModal > Vertical {
        width: 88%; max-width: 110; height: 90%; max-height: 40;
        background: $surface; border: round $primary; padding: 1 2;
    }
    WorkbenchModal .dialog-title { text-style: bold; color: $primary; margin-bottom: 1; }
    WorkbenchModal .dialog-body { height: 1fr; min-height: 3; }
    WorkbenchModal .dialog-actions { height: auto; margin-top: 1; }
    WorkbenchModal .dialog-actions Button { width: 1fr; }
    WorkbenchModal .dialog-error { height: auto; color: $error; }
    WorkbenchModal .dialog-note { height: auto; color: $text-muted; margin: 1 0; }
    DocumentScreen > Vertical { height: 90%; }
    DocumentScreen #document-body { height: 1fr; }
    DocumentScreen #document-path { height: auto; color: $text-muted; }
    """


class DocumentScreen(WorkbenchModal):
    """Visor sin escritura; adjuntar solo prepara un borrador, nunca envía al modelo."""

    def __init__(self, path: Path, content: str, truncated: bool = False) -> None:
        super().__init__()
        self.path = path
        self.content = content
        self.truncated = truncated

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(Text(self.path.name), classes="dialog-title")
            yield Static(Text(str(self.path)), id="document-path")
            if self.truncated:
                yield Static("Vista limitada a 128 KiB. El archivo original no se modifica.")
            with VerticalScroll(id="document-body"):
                yield Static(
                    Markdown(self.content) if self.path.suffix == ".md" else Text(self.content),
                    id="document-content",
                )
            yield Static(
                "Adjuntar prepara @archivo en el chat. Solo se comparte al enviar; límite 50 KiB.",
                classes="dialog-note",
            )
            with Horizontal(classes="dialog-actions"):
                yield Button("Adjuntar al chat", id="document-attach", variant="primary")
                yield Button("Cerrar", id="dialog-close")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(self.path if event.button.id == "document-attach" else None)


class SettingsScreen(WorkbenchModal):
    """Configuración de sesión; guardar en .env requiere una elección explícita."""

    def __init__(
        self,
        provider: str,
        model: str,
        theme: str,
        apply: Callable[[dict[str, str], bool], None],
    ) -> None:
        super().__init__()
        self.provider = provider if provider in PROVEEDORES_SOPORTADOS else "mock"
        self.model = model
        self.theme_name = theme
        self.apply = apply
        fallback = os.getenv("LLM_FALLBACK_PROVIDER", "")
        self.fallback = (
            fallback
            if fallback in {"ollama", "vllm"}
            and os.getenv("LLM_LOCAL_FALLBACK_ENABLED", "").lower() in {"true", "1", "yes"}
            else "off"
        )

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static("Configuración", classes="dialog-title")
            with VerticalScroll(classes="dialog-body"):
                yield Static("Proveedor de IA")
                yield Select(
                    [(p, p) for p in PROVEEDORES_SOPORTADOS],
                    value=self.provider,
                    allow_blank=False,
                    id="settings-provider",
                )
                yield Static("Modelo · admite cualquier identificador del proveedor")
                yield Input(
                    self.model,
                    placeholder="Vacío = predeterminado del proveedor",
                    id="settings-model",
                )
                yield Static("", id="settings-credentials", markup=False)
                yield Static("Tema")
                yield Select(
                    [("Oscuro", "oscuro"), ("Claro", "claro")],
                    value=self.theme_name,
                    allow_blank=False,
                    id="settings-theme",
                )
                yield Static("Respaldo local cuando falla el proveedor")
                yield Select(
                    [("Desactivado", "off"), ("Ollama", "ollama"), ("vLLM", "vllm")],
                    value=self.fallback,
                    allow_blank=False,
                    id="settings-fallback",
                )
                yield Checkbox(
                    "Guardar preferencias para próximos inicios (.env)", id="settings-persist"
                )
                yield Static(
                    "Las claves se gestionan en .env y nunca se muestran aquí. "
                    "Aplicar no realiza llamadas a la API ni consume tokens. "
                    "Mock permite probar la interfaz sin proveedor real.",
                    classes="dialog-note",
                )
                yield Static("", id="settings-error", classes="dialog-error", markup=False)
            with Horizontal(classes="dialog-actions"):
                yield Button("Aplicar", id="settings-apply", variant="primary")
                yield Button("Cancelar", id="dialog-close")

    def on_mount(self) -> None:
        self._credentials(self.provider)

    def _credentials(self, provider: str) -> None:
        key = f"{provider.upper()}_API_KEY"
        if provider == "grok" and not os.getenv(key) and os.getenv("XAI_API_KEY"):
            key = "XAI_API_KEY"
        credential_status = (
            "presente (sin verificar)" if os.getenv(key) else "no configurada en .env"
        )
        label = (
            "Proveedor local / de prueba"
            if provider in {"mock", "ollama", "vllm"}
            else f"{key}: {credential_status}"
        )
        self.query_one("#settings-credentials", Static).update(label)

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "settings-provider":
            provider = str(event.value)
            if provider != self.provider:
                self.query_one("#settings-model", Input).value = ""
            self.provider = provider
            self._credentials(provider)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id != "settings-apply":
            self.dismiss(None)
            return
        fallback = str(self.query_one("#settings-fallback", Select).value)
        values = {
            "LLM_PROVIDER": str(self.query_one("#settings-provider", Select).value),
            "LLM_MODEL": self.query_one("#settings-model", Input).value.strip(),
            "MORGENSTERN_THEME": str(self.query_one("#settings-theme", Select).value),
            "LLM_LOCAL_FALLBACK_ENABLED": str(fallback != "off").lower(),
            "LLM_FALLBACK_PROVIDER": "" if fallback == "off" else fallback,
        }
        try:
            self.apply(values, self.query_one("#settings-persist", Checkbox).value)
        except Exception as exc:
            logger.warning("No se pudo aplicar la configuración: %s", exc)
            self.query_one("#settings-error", Static).update(str(exc))
            return
        self.dismiss(True)


class CreateScreen(WorkbenchModal):
    """Formulario que prepara el mismo preview que /create; nunca elude /accept."""

    def __init__(self, *, parents: tuple[str, ...] | None = None, level: str = "") -> None:
        super().__init__()
        self.parents = parents
        self.level = level

    def compose(self) -> ComposeResult:
        project = self.parents is None
        with Vertical():
            yield Static(
                "Nuevo proyecto" if project else f"Crear {self.level}", classes="dialog-title"
            )
            with VerticalScroll(classes="dialog-body"):
                if not project:
                    yield Static(Text("Dentro de: " + (" / ".join(self.parents or ()) or "raíz")))
                yield Static("Título")
                yield Input(
                    placeholder="Título de la obra" if project else "Título del nivel",
                    id="create-title",
                )
                yield Static("Identificador · minúsculas, números y guiones")
                yield Input(
                    placeholder="mi_obra" if project else "001_introduccion", id="create-slug"
                )
                if project:
                    yield Static("Tipo de obra")
                    yield Select(
                        [(s.etiqueta, s.slug) for s in WORK_SCHEMAS.values()],
                        value="novela",
                        allow_blank=False,
                        id="create-schema",
                    )
                    yield Static("", id="create-schema-description", markup=False)
                    yield Input(
                        placeholder="¿Qué quieres conseguir con esta obra?", id="create-objective"
                    )
                yield Static("Se mostrará un preview antes de crear nada.", classes="dialog-note")
                yield Static("", id="create-error", classes="dialog-error", markup=False)
            with Horizontal(classes="dialog-actions"):
                yield Button("Ver preview", id="create-preview", variant="primary")
                yield Button("Cancelar", id="dialog-close")

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "create-schema" and str(event.value) in WORK_SCHEMAS:
            schema = WORK_SCHEMAS[str(event.value)]
            self.query_one("#create-schema-description", Static).update(
                schema.descripcion + "\n" + " → ".join(n.etiqueta for n in schema.niveles)
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id != "create-preview":
            self.dismiss(None)
            return
        slug = self.query_one("#create-slug", Input).value.strip()
        title = self.query_one("#create-title", Input).value.strip()
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", slug) or not title:
            self.query_one("#create-error", Static).update(
                "Escribe un título y un identificador válido (máximo 80 caracteres)."
            )
            return
        if self.parents is None:
            args = [
                "project",
                slug,
                "--nombre",
                title,
                "--tipo_obra",
                str(self.query_one("#create-schema", Select).value),
                "--objetivo",
                self.query_one("#create-objective", Input).value.strip(),
            ]
        else:
            if not re.match(r"^\d{3}_", slug):
                self.query_one("#create-error", Static).update(
                    "Usa el prefijo de tres cifras: 001_…"
                )
                return
            args = ["level", *self.parents, slug, "--titulo", title]
        self.dismiss(" ".join(shlex.quote(arg) for arg in args))


class ToolsScreen(WorkbenchModal):
    """Catálogo real de herramientas del registro activo, consultable sin ejecutarlas."""

    def __init__(self, schema: list[dict[str, Any]], auto: bool) -> None:
        super().__init__()
        self.schema = schema
        self.auto = auto

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static("Herramientas de IA", classes="dialog-title")
            yield Static(
                "AUTO activo: el agente puede invocar estas herramientas."
                if self.auto
                else "CHAT: conversación sin herramientas. Activa AUTO para permitir su uso.",
                classes="dialog-note",
            )
            yield Input(placeholder="Buscar herramienta…", id="tools-filter")
            with VerticalScroll(classes="dialog-body", id="tools-list"):
                for tool in self.schema:
                    function = tool.get("function", tool)
                    name = function.get("name", function.get("nombre", ""))
                    description = function.get("description", function.get("descripcion", ""))
                    parameters = function.get("parametros", {})
                    required = function.get("required", [])
                    inputs = (
                        ", ".join(f"{key}{'*' if key in required else ''}" for key in parameters)
                        or "sin parámetros"
                    )
                    yield Static(
                        Text(f"{name}\n{description}\nEntradas: {inputs} (* obligatoria)\n"),
                        classes="tool-description",
                    )
            yield Static(
                "Los cambios sujetos a aprobación siguen requiriendo Aceptar / Rechazar.",
                classes="dialog-note",
            )
            with Horizontal(classes="dialog-actions"):
                yield Button("Cerrar", id="dialog-close")

    def on_input_changed(self, event: Input.Changed) -> None:
        for item in self.query(".tool-description").results(Static):
            item.display = event.value.casefold() in str(item.render()).casefold()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(None)


def main() -> None:
    """Abre la aplicación que aloja el espacio de trabajo."""
    from herramientas.conversational_cli.main import main as launch

    launch()


if __name__ == "__main__":
    main()
