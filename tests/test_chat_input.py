"""Tests para el componente ChatInput en la TUI."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from textual._context import active_app
from textual.events import Key, Paste

from herramientas.tui.widgets.chat_panel import ChatInput


@pytest.fixture(autouse=True)
def mock_textual_app() -> Any:
    """Mockea la app activa de Textual para evitar NoActiveAppError en inicializaciones."""
    mock_app = MagicMock()
    token = active_app.set(mock_app)
    yield
    active_app.reset(token)


def test_chat_input_paste_corto() -> None:
    """Verifica que un texto corto pegado no active el placeholder."""
    input_widget = ChatInput()

    # Mock del método padre para no llamar a las tripas reales de Textual
    with patch("textual.widgets.Input._on_paste") as mock_super_paste:
        event = Paste(text="Hola mundo")
        input_widget._on_paste(event)
        mock_super_paste.assert_called_once_with(event)

    assert input_widget.pasted_text is None
    assert input_widget.real_value == ""  # No interceptado, valor se mantiene


def test_chat_input_paste_largo_o_multilinea() -> None:
    """Verifica que un texto largo/multilínea active el placeholder unificado."""
    input_widget = ChatInput()

    # Evento de pegado multilínea
    text_largo = "Línea 1\nLínea 2\nLínea 3"
    event = Paste(text=text_largo)
    input_widget._on_paste(event)

    # El valor visible debe ser el placeholder, pero real_value debe ser el original
    assert input_widget.value == "[Texto pegado (3 líneas)]"
    assert input_widget.real_value == text_largo


@pytest.mark.asyncio
async def test_chat_input_borrado_atomico_con_tecla() -> None:
    """Verifica que al presionar retroceso, el placeholder se elimine de golpe."""
    input_widget = ChatInput()

    # Pegar texto largo
    event_paste = Paste(text="Línea 1\nLínea 2")
    input_widget._on_paste(event_paste)
    assert input_widget.value == "[Texto pegado (2 líneas)]"

    # Presionar retroceso (backspace)
    event_key = Key(key="backspace", character=None)
    await input_widget._on_key(event_key)

    # Debe limpiarse por completo en un solo paso
    assert input_widget.value == ""
    assert input_widget.pasted_text is None
    assert input_widget.real_value == ""


@pytest.mark.asyncio
async def test_chat_input_sobreescritura_con_caracter() -> None:
    """Al escribir un carácter, el placeholder se elimina y se escribe el nuevo carácter."""
    input_widget = ChatInput()

    # Pegar texto largo
    event_paste = Paste(text="Línea 1\nLínea 2")
    input_widget._on_paste(event_paste)

    # Presionar tecla 'a'
    event_key = Key(key="a", character="a")
    await input_widget._on_key(event_key)

    # Debe limpiar el placeholder y contener únicamente 'a'
    assert input_widget.value == "a"
    assert input_widget.pasted_text is None
    assert input_widget.real_value == "a"


@pytest.mark.asyncio
async def test_chat_input_enter_no_borra() -> None:
    """Verifica que al presionar Enter, el placeholder no se borre para permitir el submit."""
    input_widget = ChatInput()

    # Pegar texto largo
    event_paste = Paste(text="Línea 1\nLínea 2")
    input_widget._on_paste(event_paste)

    # Presionar Enter
    event_key = Key(key="enter", character=None)
    await input_widget._on_key(event_key)

    # Debe mantener el placeholder intacto
    assert input_widget.value == "[Texto pegado (2 líneas)]"
    assert input_widget.real_value == "Línea 1\nLínea 2"


@pytest.mark.asyncio
async def test_chat_input_navegacion_no_borra() -> None:
    """Verifica que teclas de navegación (como flechas) no limpien el placeholder."""
    input_widget = ChatInput()

    # Pegar texto largo
    event_paste = Paste(text="Línea 1\nLínea 2")
    input_widget._on_paste(event_paste)

    # Presionar Flecha Izquierda (no es imprimible ni borrado)
    event_key = Key(key="left", character=None)
    await input_widget._on_key(event_key)

    # Debe mantener el placeholder intacto
    assert input_widget.value == "[Texto pegado (2 líneas)]"
    assert input_widget.real_value == "Línea 1\nLínea 2"


def test_chat_input_adjuntar_formateo() -> None:
    """Verifica que el formato real_value de un archivo adjunto genere Markdown correcto."""
    input_widget = ChatInput()

    input_widget.attached_file_path = "C:/proyectos/lor.md"
    input_widget.attached_file_content = "# El Anillo Único\nVlad es el señor oscuro."
    input_widget.attached_placeholder = "[Archivo adjunto: lor.md]"
    input_widget.value = "[Archivo adjunto: lor.md]"

    expected = (
        "[Archivo adjunto: lor.md]\nRuta: C:/proyectos/lor.md\n\n"
        "CONTENIDO:\n```md\n# El Anillo Único\nVlad es el señor oscuro.\n```"
    )
    assert input_widget.real_value == expected


@pytest.mark.asyncio
async def test_chat_input_adjuntar_borrado_retroceso() -> None:
    """Verifica que presionar backspace elimine el archivo adjunto de un solo golpe."""
    input_widget = ChatInput()

    input_widget.attached_file_path = "C:/proyectos/lor.md"
    input_widget.attached_file_content = "contenido"
    input_widget.attached_placeholder = "[Archivo adjunto: lor.md]"
    input_widget.value = "[Archivo adjunto: lor.md]"

    # Presionar retroceso
    event_key = Key(key="backspace", character=None)
    await input_widget._on_key(event_key)

    assert input_widget.value == ""
    assert input_widget.attached_file_path is None
    assert input_widget.attached_file_content is None
    assert input_widget.attached_placeholder is None
    assert input_widget.real_value == ""


@pytest.mark.asyncio
async def test_chat_input_adjuntar_sobreescritura() -> None:
    """Verifica que escribir una tecla sobre el archivo adjunto lo limpie e inicie la escritura."""
    input_widget = ChatInput()

    input_widget.attached_file_path = "C:/proyectos/lor.md"
    input_widget.attached_file_content = "contenido"
    input_widget.attached_placeholder = "[Archivo adjunto: lor.md]"
    input_widget.value = "[Archivo adjunto: lor.md]"

    # Presionar 'x'
    event_key = Key(key="x", character="x")
    await input_widget._on_key(event_key)

    assert input_widget.value == "x"
    assert input_widget.attached_file_path is None
    assert input_widget.real_value == "x"


@pytest.mark.asyncio
async def test_chat_input_adjuntar_navegacion() -> None:
    """Verifica que las flechas de dirección no borren el archivo adjunto."""
    input_widget = ChatInput()

    input_widget.attached_file_path = "C:/proyectos/lor.md"
    input_widget.attached_file_content = "contenido"
    input_widget.attached_placeholder = "[Archivo adjunto: lor.md]"
    input_widget.value = "[Archivo adjunto: lor.md]"

    # Flecha derecha
    event_key = Key(key="right", character=None)
    await input_widget._on_key(event_key)

    assert input_widget.value == "[Archivo adjunto: lor.md]"
    assert input_widget.attached_file_path == "C:/proyectos/lor.md"

