"""Selectores modales reutilizables para proyectos, nodos, modelos y chats."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.events import Key
from textual.widgets import Button, Input, OptionList, Static
from textual.widgets.option_list import Option

T = TypeVar("T")


class PickerInput(Input):
    """Input de filtrado que redirige navegación al picker padre."""

    def __init__(self, picker: PickerModal[Any] | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._picker = picker

    def on_key(self, event: Key) -> None:
        picker = self._picker
        if picker is None:
            return

        # Interceptamos solo flechas para mover la lista, deteniendo el evento
        # para que el input no mueva también su cursor. Enter y Escape se dejan
        # propagar: Enter genera Input.Submitted y Escape cierra el picker.
        if event.key == "up":
            picker.action_cursor_up()
            event.prevent_default()
            event.stop()
        elif event.key == "down":
            picker.action_cursor_down()
            event.prevent_default()
            event.stop()


@dataclass
class PickerItem(Generic[T]):
    """Elemento mostrable en un picker."""

    label: str
    value: T
    meta: dict[str, Any] | None = None


class PickerModal(Vertical, Generic[T]):
    """Selector flotante con búsqueda fuzzy, preview y acciones opcionales."""

    def __init__(
        self,
        title: str,
        *,
        placeholder: str = "Search...",
        show_create: bool = False,
        show_delete: bool = False,
        on_select: Callable[[T], None] | None = None,
        on_create: Callable[[], None] | None = None,
        on_delete: Callable[[T], None] | None = None,
        on_close: Callable[[], None] | None = None,
        preview_fn: Callable[[T], str] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._title = title
        self._placeholder = placeholder
        self._show_create = show_create
        self._show_delete = show_delete
        self._on_select = on_select
        self._on_create = on_create
        self._on_delete = on_delete
        self._on_close = on_close
        self._preview_fn = preview_fn
        self._all_items: list[PickerItem[T]] = []
        self._filtered_items: list[PickerItem[T]] = []

    def compose(self) -> ComposeResult:
        yield Static(f"[b]{self._title}[/b]", classes="picker-header")
        yield PickerInput(
            placeholder=self._placeholder, id="picker-input", picker=self
        )
        with Horizontal(classes="picker-body"):
            yield OptionList(id="picker-options")
            yield Static("", id="picker-preview")
        if self._show_create or self._show_delete:
            with Horizontal(classes="picker-actions"):
                if self._show_create:
                    yield Button("New", id="picker-create")
                if self._show_delete:
                    yield Button("Delete", id="picker-delete", variant="error")

    @property
    def option_list(self) -> OptionList:
        return self.query_one("#picker-options", OptionList)

    @property
    def preview(self) -> Static:
        return self.query_one("#picker-preview", Static)

    @property
    def input(self) -> Input:
        return self.query_one("#picker-input", Input)

    def update_items(self, items: list[PickerItem[T]]) -> None:
        """Recarga la lista completa de elementos y aplica el filtro actual."""
        self._all_items = items
        self._filter(self.input.value or "")

    def _filter(self, query: str) -> None:
        q = query.lower()
        self._filtered_items = [
            it for it in self._all_items if q in it.label.lower()
        ]
        ol = self.option_list
        ol.clear_options()
        ol.add_options([Option(it.label) for it in self._filtered_items])
        if ol.option_count:
            ol.highlighted = 0
        self._update_preview()

    def _update_preview(self) -> None:
        if self._preview_fn is None:
            return
        selected = self.selected_item
        if selected is not None:
            self.preview.update(self._preview_fn(selected.value))
        else:
            self.preview.update("")

    @property
    def selected_item(self) -> PickerItem[T] | None:
        """Devuelve el elemento actualmente resaltado."""
        ol = self.option_list
        if ol.highlighted is None:
            return None
        idx = ol.highlighted
        if idx < 0 or idx >= len(self._filtered_items):
            return None
        return self._filtered_items[idx]

    def on_input_changed(self, event: Input.Changed) -> None:
        """Filtra la lista mientras el usuario escribe."""
        self._filter(event.value)

    def on_input_submitted(self, _event: Input.Submitted) -> None:
        """Enter en el input confirma la selección."""
        self._confirm_selection()

    def on_option_list_option_highlighted(
        self, _event: OptionList.OptionHighlighted
    ) -> None:
        """Actualiza el preview al mover el cursor."""
        self._update_preview()

    def on_option_list_option_selected(self, _event: OptionList.OptionSelected) -> None:
        """Click o doble click en una opción la confirma."""
        self._confirm_selection()

    def _confirm_selection(self) -> None:
        selected = self.selected_item
        if selected is not None and self._on_select is not None:
            self._on_select(selected.value)

    def action_confirm(self) -> None:
        """Acción programática para confirmar la selección."""
        self._confirm_selection()

    def action_cursor_up(self) -> None:
        """Mueve el cursor arriba en la lista."""
        self.option_list.action_cursor_up()

    def action_cursor_down(self) -> None:
        """Mueve el cursor abajo en la lista."""
        self.option_list.action_cursor_down()

    def action_close(self) -> None:
        """Cierra el picker."""
        self.styles.display = "none"
        if self._on_close is not None:
            self._on_close()

    def reset(self) -> None:
        """Limpia el input y restaura la lista."""
        self.input.value = ""
        self._filter("")

    def show(self) -> None:
        """Muestra el picker y enfoca el input."""
        self.styles.display = "block"
        self.input.focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Botones de acción secundarios."""
        if event.button.id == "picker-create" and self._on_create:
            self._on_create()
        elif event.button.id == "picker-delete":
            selected = self.selected_item
            if selected is not None and self._on_delete:
                self._on_delete(selected.value)
