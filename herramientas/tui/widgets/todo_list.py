"""Widget de lista de tareas interactiva para el modo planificador."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Checkbox, Static

from herramientas.services.models import Task, TaskStatus


class TodoList(Static):
    """Lista de tareas con checkboxes para aprobación y ejecución manual."""

    DEFAULT_CSS = """
    TodoList {
        height: auto;
        border: round $primary;
        background: $surface;
        padding: 1;
    }
    .todo-item {
        height: auto;
        margin: 1 0;
    }
    .todo-desc {
        width: 1fr;
        content-align-vertical: middle;
    }
    TodoList Button {
        margin: 0 1;
    }
    """

    def __init__(self, tareas: list[Task], **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.tareas = tareas

    def compose(self) -> ComposeResult:
        with Vertical():
            if not self.tareas:
                yield Static("No hay tareas pendientes.")
                return
            for tarea in self.tareas:
                with Horizontal(classes="todo-item"):
                    yield Checkbox(
                        value=tarea.status == TaskStatus.APPROVED,
                        id=f"chk-{tarea.id}",
                    )
                    yield Static(
                        f"{tarea.arco}/{tarea.capitulo}: {tarea.descripcion}",
                        classes="todo-desc",
                    )
                    yield Button("▶", id=f"run-{tarea.id}", variant="primary")

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        from herramientas.tui.app import MorgensternTUI

        app = self.app
        if not isinstance(app, MorgensternTUI) or not event.checkbox.id:
            return
        task_id = event.checkbox.id.replace("chk-", "")
        if event.value:
            app.call_later(app._aprobar_tarea, task_id)
        else:
            app.call_later(app._rechazar_tarea, task_id)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        from herramientas.tui.app import MorgensternTUI

        app = self.app
        if not isinstance(app, MorgensternTUI) or not event.button.id:
            return
        task_id = event.button.id.replace("run-", "")
        app.call_later(app._ejecutar_tarea_manual, task_id)
