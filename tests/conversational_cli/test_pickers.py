"""Tests para los selectores modales del CLI conversacional."""

from __future__ import annotations

from unittest.mock import MagicMock, PropertyMock, patch

import pytest
from textual.events import Key

from herramientas.conversational_cli.pickers import PickerInput, PickerItem, PickerModal


@pytest.mark.asyncio
async def test_picker_input_redirects_navigation_actions() -> None:
    """PickerInput redirige las acciones de cursor al picker padre."""
    picker = PickerModal[str]("Test", on_select=MagicMock())
    inp = PickerInput(picker=picker)

    called: dict[str, bool] = {}
    picker.action_cursor_up = lambda: called.setdefault("up", True)  # type: ignore[method-assign]
    picker.action_cursor_down = lambda: called.setdefault("down", True)  # type: ignore[method-assign]

    for key_name, action in [("up", "up"), ("down", "down")]:
        event = Key(key_name, character=key_name)
        event.prevent_default = MagicMock()
        event.stop = MagicMock()
        inp.on_key(event)
        assert called.get(action), f"Expected {action} to be called for {key_name}"
        event.prevent_default.assert_called_once()
        event.stop.assert_called_once()
        called.clear()

    # Enter y Escape no deben ser interceptados.
    for key_name in ("enter", "escape"):
        event = Key(key_name, character=None)
        event.prevent_default = MagicMock()
        event.stop = MagicMock()
        inp.on_key(event)
        assert key_name not in called
        event.prevent_default.assert_not_called()
        event.stop.assert_not_called()


def test_picker_modal_confirm_calls_on_select() -> None:
    """_confirm_selection invoca on_select con el valor resaltado."""
    on_select = MagicMock()
    picker = PickerModal[str]("Test", on_select=on_select)

    # Simulamos estado interno sin necesidad de montar la app.
    picker._filtered_items = [PickerItem(label="alpha", value="a")]
    option_list = MagicMock()
    option_list.highlighted = 0
    with patch.object(
        PickerModal, "option_list", new_callable=PropertyMock, return_value=option_list
    ):
        picker._confirm_selection()
    on_select.assert_called_once_with("a")


def test_picker_modal_close_calls_on_close() -> None:
    """action_close invoca on_close si está configurado."""
    on_close = MagicMock()
    picker = PickerModal[str]("Test", on_close=on_close)
    picker.styles = MagicMock()
    picker.action_close()
    on_close.assert_called_once()
