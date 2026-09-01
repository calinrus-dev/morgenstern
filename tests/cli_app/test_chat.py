"""Tests para el streaming de chat."""

from __future__ import annotations

from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from rich.console import Console

from herramientas.cli_app import chat
from herramientas.providers import RespuestaLLM
from herramientas.services import FlightMode


class MockView:
    def __init__(self) -> None:
        self.printed: list[str] = []
        self.logs: list[tuple[str, str | None]] = []
        self.console = Console(force_terminal=False, file=StringIO())

    def print_text(self, texto: str) -> None:
        self.printed.append(texto)

    def print_markdown(self, texto: str) -> None:
        self.printed.append(texto)

    def print_rich(self, renderable: Any) -> None:
        self.printed.append(str(renderable))

    def render_diff(self, diff_text: str, title: str = "Diff propuesto") -> None:
        self.printed.append(diff_text)

    def render_thinking(self, token: str) -> None:
        self.printed.append(f"[think]{token}")

    def _append(self, ansi: str) -> None:
        self.printed.append(ansi)

    def log(self, mensaje: str, *, style: str | None = None) -> None:
        self.logs.append((mensaje, style))

    def spinner(self, text: str = "Procesando...") -> Any:
        class _FakeSpinner:
            def start(self) -> None:
                pass

            async def stop(self) -> None:
                pass

        return _FakeSpinner()


class StreamLLM:
    def __init__(self, tokens: list[str]) -> None:
        self.tokens = tokens
        self.proveedor = "mock"
        self.model = "mock-model"

    async def generate_stream(self, _system: str, _user: str):
        for token in self.tokens:
            yield token

    async def llamar_llm_nativo(self, mensajes: list[dict[str, Any]], esquema_tools: Any = None):
        texto = "".join(self.tokens)
        pensamiento = None
        if "<think>" in texto and "</think>" in texto:
            pensamiento = texto.split("<think>")[1].split("</think>")[0]
            texto = texto.split("</think>", 1)[1]
        return RespuestaLLM(
            texto=texto.strip(),
            tokens_entrada=5,
            tokens_salida=5,
            modelo=self.model,
            proveedor=self.proveedor,
            pensamiento=pensamiento,
        )


class FakeTaskRegistry:
    def listar(self):
        return []


@pytest.fixture
def session(tmp_path: Path) -> Any:
    cap = tmp_path / "proyectos" / "demo" / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap.mkdir(parents=True)
    s = SimpleNamespace(
        active_project="demo",
        active_node=SimpleNamespace(
            tipo="capitulo",
            proyecto="demo",
            arco="001_arco",
            capitulo="001_cap",
            ruta=cap,
        ),
        chat_history=[],
        chat_session="default",
        llm_client=StreamLLM(["<think>", "Razono", "</think>", " ", "Respuesta."]),
        context_shield=None,
        state_machine=SimpleNamespace(
            modo=FlightMode.MANUAL,
            es=lambda _m: False,
            transicionar=lambda _m: None,
        ),
        task_registry=FakeTaskRegistry(),
        pending_confirmation=None,
    )
    return s


@pytest.mark.asyncio
async def test_enviar_chat_stream_extrae_pensamiento(session: Any) -> None:
    view = MockView()
    await chat.enviar_chat_stream(session, "hola", view)
    agente = [m for m in session.chat_history if m.get("rol") == "agente"]
    assert agente
    assert agente[-1]["mensaje"] == "Respuesta."
    assert agente[-1].get("pensamiento") == "Razono"


@pytest.mark.asyncio
async def test_enviar_chat_stream_think_partido_entre_tokens(tmp_path: Path) -> None:
    cap = tmp_path / "proyectos" / "demo" / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap.mkdir(parents=True)
    session = SimpleNamespace(
        active_project="demo",
        active_node=SimpleNamespace(
            tipo="capitulo", proyecto="demo", arco="001_arco", capitulo="001_cap", ruta=cap
        ),
        chat_history=[],
        chat_session="default",
        llm_client=StreamLLM(["<thi", "nk>", "Razono", "</thi", "nk>", " Respuesta."]),
        context_shield=None,
        state_machine=SimpleNamespace(
            modo=FlightMode.MANUAL, es=lambda _m: False, transicionar=lambda _m: None
        ),
        task_registry=FakeTaskRegistry(),
        pending_confirmation=None,
    )
    view = MockView()
    await chat.enviar_chat_stream(session, "hola", view)
    agente = [m for m in session.chat_history if m.get("rol") == "agente"]
    assert agente
    assert agente[-1]["mensaje"] == "Respuesta."
    assert agente[-1].get("pensamiento") == "Razono"


@pytest.mark.asyncio
async def test_chat_agente_muestra_confirmacion_pendiente(
    session: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Si el agente devuelve pending_confirmation, la UI lo guarda en session."""
    view = MockView()
    pending = {
        "tool_name": "create_artifact",
        "task_id": "t_999",
        "preview": "+ línea añadida",
    }

    class FakeAgentLoop:
        def __init__(self, *args, **kwargs) -> None: ...
        async def run(self, *args, **kwargs):
            from herramientas.services import AgentResult, CostSnapshot

            return AgentResult(
                texto="He preparado un borrador.",
                pasos=1,
                cost=CostSnapshot(tokens_entrada=10, tokens_salida=10),
                pending_confirmation=pending,
            )

    monkeypatch.setattr(chat, "AgentLoop", FakeAgentLoop)
    await chat._chat_agente(session, view, "redacta")
    assert session.pending_confirmation == pending
    assert any("t_999" in m for m in view.printed)


# ── Parseo de <think> en streaming directo ───────────────────────────────


def _stream_session(tokens: list[str]) -> Any:
    """Sesión mínima sin proyecto para ejercitar ``_stream_directo``."""
    return SimpleNamespace(
        active_project=None,
        active_node=None,
        chat_history=[],
        chat_session="default",
        llm_client=StreamLLM(tokens),
    )


async def _correr_stream(tokens: list[str]) -> tuple[Any, MockView]:
    session = _stream_session(tokens)
    view = MockView()
    await chat._stream_directo(session, view, "system", "prompt")
    return session, view


def _ultimo_agente(session: Any) -> dict[str, Any]:
    agente = [m for m in session.chat_history if m.get("rol") == "agente"]
    assert agente
    return agente[-1]


@pytest.mark.asyncio
async def test_stream_tag_apertura_partido_en_todas_las_posiciones() -> None:
    tag = "<think>"
    for i in range(1, len(tag)):
        tokens = [tag[:i], tag[i:], "Razono", "</think>", "Respuesta."]
        session, view = await _correr_stream(tokens)
        msg = _ultimo_agente(session)
        assert msg["mensaje"] == "Respuesta.", f"corte en {i}"
        assert msg["pensamiento"] == "Razono", f"corte en {i}"
        assert "<thi" not in " ".join(view.printed), f"corte en {i}"


@pytest.mark.asyncio
async def test_stream_tag_cierre_partido_en_todas_las_posiciones() -> None:
    tag = "</think>"
    for i in range(1, len(tag)):
        tokens = ["<think>", "Razono", tag[:i], tag[i:], "Respuesta."]
        session, view = await _correr_stream(tokens)
        msg = _ultimo_agente(session)
        assert msg["mensaje"] == "Respuesta.", f"corte en {i}"
        assert msg["pensamiento"] == "Razono", f"corte en {i}"
        assert "</th" not in " ".join(view.printed), f"corte en {i}"


@pytest.mark.asyncio
async def test_stream_texto_antes_del_tag_en_mismo_chunk() -> None:
    session, _ = await _correr_stream(["hola <think>abc</think> fin"])
    msg = _ultimo_agente(session)
    assert "hola" in msg["mensaje"]
    assert "fin" in msg["mensaje"]
    assert "abc" not in msg["mensaje"]
    assert msg["pensamiento"] == "abc"


@pytest.mark.asyncio
async def test_stream_pensamiento_multi_chunk_no_se_sale() -> None:
    """El segundo token de pensamiento no debe volcarse en la respuesta."""
    session, _ = await _correr_stream(["<think>a", "b", "c", "</think>d"])
    msg = _ultimo_agente(session)
    assert msg["mensaje"] == "d"
    assert msg["pensamiento"] == "abc"


@pytest.mark.asyncio
async def test_stream_chunk_exactamente_el_tag() -> None:
    session, _ = await _correr_stream(["<think>", "R", "</think>", "x"])
    msg = _ultimo_agente(session)
    assert msg["mensaje"] == "x"
    assert msg["pensamiento"] == "R"


@pytest.mark.asyncio
async def test_stream_multiples_bloques_think() -> None:
    session, _ = await _correr_stream(
        ["<think>a</think> uno ", "<think>b</think> dos"]
    )
    msg = _ultimo_agente(session)
    assert "uno" in msg["mensaje"]
    assert "dos" in msg["mensaje"]
    assert msg["pensamiento"] == "ab"


@pytest.mark.asyncio
async def test_stream_prefijo_parcial_no_se_imprime_literal() -> None:
    session, view = await _correr_stream(["texto<thi", "nk>p</think> resto"])
    msg = _ultimo_agente(session)
    assert msg["mensaje"] == "texto resto"
    assert msg["pensamiento"] == "p"
    assert "<thi" not in " ".join(view.printed)


@pytest.mark.asyncio
async def test_stream_sin_tags() -> None:
    session, _ = await _correr_stream(["hola ", "mundo"])
    msg = _ultimo_agente(session)
    assert msg["mensaje"] == "hola mundo"
    assert msg["pensamiento"] is None


@pytest.mark.asyncio
async def test_stream_pensamiento_sin_cierre() -> None:
    session, _ = await _correr_stream(["<think>abc", "def"])
    msg = _ultimo_agente(session)
    assert msg["mensaje"] == ""
    assert msg["pensamiento"] == "abcdef"


@pytest.mark.asyncio
async def test_stream_think_partido_con_texto_alrededor() -> None:
    tokens = ["antes <th", "ink>razono</th", "ink> después"]
    session, view = await _correr_stream(tokens)
    msg = _ultimo_agente(session)
    assert msg["mensaje"] == "antes  después"
    assert msg["pensamiento"] == "razono"
    assert "<th" not in " ".join(view.printed)


@pytest.mark.asyncio
async def test_stream_parser_retiene_prefijo_en_flush() -> None:
    """Un '<' literal al final del stream aparece como prosa al hacer flush."""
    session, _ = await _correr_stream(["valor <", " otro <"])
    msg = _ultimo_agente(session)
    assert msg["mensaje"] == "valor < otro <"
