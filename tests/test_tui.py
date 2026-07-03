import pytest
from textual.widgets import Button, Input, Markdown, TextArea, Tree

from herramientas import bricks
from herramientas import paths as paths_mod
from herramientas.api_client import LLMClient, RespuestaLLM
from herramientas.services import FlightMode
from herramientas.tui import MorgensternTUI
from herramientas.tui.screens.setup_screen import SetupScreen
from herramientas.tui.widgets.explorer_panel import ExplorerPanel


@pytest.fixture
def app_con_proyecto(tmp_path, monkeypatch):
    """Crea un proyecto de prueba y configura la TUI para usar tmp_path."""
    proyectos = tmp_path / "proyectos"
    proyecto = proyectos / "test_tui"
    (proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap").mkdir(parents=True)
    (proyecto / "personajes" / "001_vlad").mkdir(parents=True)
    (proyecto / "mundo" / "setting").mkdir(parents=True)
    (proyecto / "config_proyecto.md").write_text("# Test", encoding="utf-8")
    (proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap" / "borrador.md").write_text(
        "# Capítulo 1\n\nEra una noche oscura.", encoding="utf-8"
    )
    (proyecto / "personajes" / "001_vlad" / "ficha.md").write_text(
        "# Vlad\n\n## IDENTIDAD\nVampiro.", encoding="utf-8"
    )

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", proyectos)
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    return MorgensternTUI(mostrar_onboarding=False, mostrar_splash=False, mostrar_setup=False)


@pytest.mark.asyncio
async def test_app_inicializa_explorador_vacio(tmp_path, monkeypatch):
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    app = MorgensternTUI(mostrar_onboarding=False, mostrar_splash=False, mostrar_setup=False)
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one("#explorador-arbol", Tree)
        assert "Proyectos" in ExplorerPanel._label_str(tree.root)


@pytest.mark.asyncio
async def test_explorador_carga_proyectos_lazily(app_con_proyecto):
    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one("#explorador-arbol", Tree)
        hijos = list(tree.root.children)
        assert len(hijos) == 1
        assert "test_tui" in ExplorerPanel._label_str(hijos[0])
        # Lazy loading: el proyecto no tiene hijos reales todavía.
        assert ExplorerPanel._tiene_placeholder(hijos[0])


@pytest.mark.asyncio
async def test_expandir_proyecto_carga_arcos_y_personajes(app_con_proyecto):
    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one("#explorador-arbol", Tree)
        nodo_proyecto = tree.root.children[0]
        nodo_proyecto.expand()
        await pilot.pause()

        labels = [ExplorerPanel._label_str(n) for n in nodo_proyecto.children]
        assert "Arcos" in labels
        assert "Personajes" in labels
        assert "Mundo y Configuración" in labels


@pytest.mark.asyncio
async def test_seleccionar_capitulo_muestra_markdown(app_con_proyecto):
    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one("#explorador-arbol", Tree)
        nodo_proyecto = tree.root.children[0]
        nodo_proyecto.expand()
        await pilot.pause()

        nodo_arcos = next(
            n for n in nodo_proyecto.children if "Arcos" in ExplorerPanel._label_str(n)
        )
        nodo_arcos.expand()
        await pilot.pause()

        nodo_arco = nodo_arcos.children[0]
        nodo_arco.expand()
        await pilot.pause()

        nodo_cap = nodo_arco.children[0]
        tree.select_node(nodo_cap)
        await pilot.pause()

        visor = app.query_one("#visor", Markdown)
        assert "Capítulo 1" in visor._markdown


@pytest.mark.asyncio
async def test_comando_help_no_falla(app_con_proyecto):
    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        cmd_input = app.query_one("#command-input", Input)
        cmd_input.value = "/help"
        await cmd_input.action_submit()
        await pilot.pause()
        visor = app.query_one("#visor", Markdown)
        assert "MORGENSTERN v13.0" in visor._markdown
        assert "/exportar" in visor._markdown


@pytest.mark.asyncio
async def test_texto_sin_barra_va_al_agente(app_con_proyecto):
    app = app_con_proyecto
    llamadas: list[str] = []

    async def fake_enviar(mensaje: str) -> None:
        llamadas.append(mensaje)

    app.chat_manager._enviar_chat = fake_enviar

    async with app.run_test() as pilot:
        await pilot.pause()
        cmd_input = app.query_one("#command-input", Input)
        cmd_input.value = "hola agente"
        await cmd_input.action_submit()
        await pilot.pause()
        assert llamadas == ["hola agente"]


@pytest.mark.asyncio
async def test_comando_redactar_rechaza_contexto_invalido(app_con_proyecto):
    app = app_con_proyecto
    logs: list[str] = []
    original_log = app._log

    def fake_log(mensaje: str) -> None:
        logs.append(mensaje)
        original_log(mensaje)

    app._log = fake_log

    async with app.run_test() as pilot:
        await pilot.pause()
        # Seleccionamos el nodo raíz (sin capítulo).
        tree = app.query_one("#explorador-arbol", Tree)
        tree.select_node(tree.root)
        await pilot.pause()

        cmd_input = app.query_one("#command-input", Input)
        cmd_input.value = "/redactar"
        await cmd_input.action_submit()
        await pilot.pause()

        assert any("denegado" in line for line in logs)


@pytest.mark.asyncio
async def test_comando_init_actualiza_explorador(tmp_path, monkeypatch):
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(bricks, "ROOT_DIR", tmp_path)
    app = MorgensternTUI(mostrar_onboarding=False, mostrar_splash=False, mostrar_setup=False)
    async with app.run_test() as pilot:
        await pilot.pause()
        cmd_input = app.query_one("#command-input", Input)
        cmd_input.value = "/init tui_test --nombre 'Test TUI'"
        await cmd_input.action_submit()
        await pilot.pause(0.5)

        tree = app.query_one("#explorador-arbol", Tree)
        hijos = [ExplorerPanel._label_str(n) for n in tree.root.children]
        assert any("tui_test" in h for h in hijos)


@pytest.mark.asyncio
async def test_chat_se_persiste_por_capitulo(app_con_proyecto):
    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one("#explorador-arbol", Tree)
        nodo_proyecto = tree.root.children[0]
        nodo_proyecto.expand()
        await pilot.pause()

        nodo_arcos = next(
            n for n in nodo_proyecto.children if "Arcos" in ExplorerPanel._label_str(n)
        )
        nodo_arcos.expand()
        await pilot.pause()

        nodo_arco = nodo_arcos.children[0]
        nodo_arco.expand()
        await pilot.pause()

        nodo_cap = nodo_arco.children[0]
        tree.select_node(nodo_cap)
        await pilot.pause()

        chat_input = app.query_one("#chat-input", Input)
        chat_input.value = "¿Qué opinas de este capítulo?"
        await chat_input.action_submit()
        await pilot.pause(0.5)

        ruta_chat = app.active_node.ruta / ".agentes" / "sesion_chat.json"
        assert ruta_chat.exists()


class MockStreamLLM(LLMClient):
    """Cliente que simula streaming con pensamiento en <think>."""

    def __init__(self, tokens: list[str]):
        self.tokens = tokens

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        texto = "".join(self.tokens)
        return RespuestaLLM(
            texto=texto,
            tokens_entrada=4,
            tokens_salida=4,
            modelo="mock",
            proveedor="mock",
        )

    async def generate_stream(self, system_prompt: str, user_prompt: str):
        for token in self.tokens:
            yield token


@pytest.mark.asyncio
async def test_chat_streaming_extrae_pensamiento(app_con_proyecto):
    app = app_con_proyecto

    async with app.run_test() as pilot:
        await pilot.pause()
        app.llm_client = MockStreamLLM(["<think>", "Razono", "</think>", " ", "Respuesta."])
        tree = app.query_one("#explorador-arbol", Tree)
        nodo_proyecto = tree.root.children[0]
        nodo_proyecto.expand()
        await pilot.pause()

        nodo_arcos = next(
            n for n in nodo_proyecto.children if "Arcos" in ExplorerPanel._label_str(n)
        )
        nodo_arcos.expand()
        await pilot.pause()

        nodo_arco = nodo_arcos.children[0]
        nodo_arco.expand()
        await pilot.pause()

        nodo_cap = nodo_arco.children[0]
        tree.select_node(nodo_cap)
        await pilot.pause()

        chat_input = app.query_one("#chat-input", Input)
        chat_input.value = "hola"
        await chat_input.action_submit()
        await pilot.pause(0.5)

        agente = [m for m in app.chat_history if m.get("rol") == "agente"]
        assert agente
        assert agente[-1]["mensaje"] == "Respuesta."
        assert agente[-1].get("pensamiento") == "Razono"


def test_parseo_comando_init():
    from shlex import split

    cmd = "/init tui_test --nombre 'Test TUI'"
    partes = split(cmd[1:])
    assert partes[0] == "init"
    assert partes[1] == "tui_test"
    assert partes[2] == "--nombre"
    assert partes[3] == "Test TUI"


@pytest.mark.asyncio
async def test_chat_crear_y_cargar_sesion(app_con_proyecto):
    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one("#explorador-arbol", Tree)
        nodo_proyecto = tree.root.children[0]
        nodo_proyecto.expand()
        await pilot.pause()
        nodo_arcos = next(
            n for n in nodo_proyecto.children if "Arcos" in ExplorerPanel._label_str(n)
        )
        nodo_arcos.expand()
        await pilot.pause()
        nodo_arco = nodo_arcos.children[0]
        nodo_arco.expand()
        await pilot.pause()
        nodo_cap = nodo_arco.children[0]
        tree.select_node(nodo_cap)
        await pilot.pause()

        cmd_input = app.query_one("#command-input", Input)
        cmd_input.value = "/chat nuevo brainstorm"
        await cmd_input.action_submit()
        await pilot.pause()

        assert app.chat_session == "brainstorm"
        ruta_nueva = app.chat_manager._ruta_chat_persistente("brainstorm")
        assert ruta_nueva.exists()

        cmd_input.value = "/chat cargar default"
        await cmd_input.action_submit()
        await pilot.pause()
        assert app.chat_session == "default"


@pytest.mark.asyncio
async def test_agente_system_prompt_se_guarda(app_con_proyecto):
    from herramientas.tui.screens.system_prompt_screen import SystemPromptScreen

    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one("#explorador-arbol", Tree)
        tree.select_node(tree.root.children[0])
        await pilot.pause()

        cmd_input = app.query_one("#command-input", Input)
        cmd_input.value = "/system"
        await cmd_input.action_submit()
        await pilot.pause()

        screen = app.screen
        assert isinstance(screen, SystemPromptScreen)
        area = screen.query_one("#system-prompt-area", TextArea)
        area.text = "Eres un experto en steampunk."
        screen.query_one("#btn-guardar", Button).press()
        await pilot.pause()

        ruta_proyecto = app.active_node.ruta
        ruta_prompt = ruta_proyecto / ".agentes" / "prompts" / "agente_tui_v2.md"
        assert ruta_prompt.exists()
        assert "steampunk" in ruta_prompt.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_comando_find_muestra_capitulo(app_con_proyecto):
    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one("#explorador-arbol", Tree)
        nodo_proyecto = tree.root.children[0]
        nodo_proyecto.expand()
        await pilot.pause()
        nodo_arcos = next(
            n for n in nodo_proyecto.children if "Arcos" in ExplorerPanel._label_str(n)
        )
        nodo_arcos.expand()
        await pilot.pause()
        nodo_arco = nodo_arcos.children[0]
        nodo_arco.expand()
        await pilot.pause()

        cmd_input = app.query_one("#command-input", Input)
        cmd_input.value = "/find 001_cap"
        await cmd_input.action_submit()
        await pilot.pause()

        visor = app.query_one("#visor", Markdown)
        assert "Capítulo 1" in visor._markdown


@pytest.mark.asyncio
async def test_splash_y_onboarding_no_aparecen_en_tests(app_con_proyecto):
    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        # No debe haber pantallas modales activas.
        assert len(app.screen_stack) == 1


@pytest.mark.asyncio
async def test_comando_plan_genera_tareas(app_con_proyecto):
    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one("#explorador-arbol", Tree)
        tree.select_node(tree.root.children[0])
        await pilot.pause()

        cmd_input = app.query_one("#command-input", Input)
        cmd_input.value = "/plan"
        await cmd_input.action_submit()
        await pilot.pause()

        assert app.state_machine.es(FlightMode.PLANNING)
        assert len(app.task_registry.listar()) == 1


@pytest.mark.asyncio
async def test_comando_stop_detiene_auto(app_con_proyecto):
    from herramientas.services import FlightMode

    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        app.state_machine.transicionar(FlightMode.AUTO_RUNNING)
        cmd_input = app.query_one("#command-input", Input)
        cmd_input.value = "/stop"
        await cmd_input.action_submit()
        await pilot.pause()

        assert app.state_machine.es(FlightMode.AUTO_HALTED)


@pytest.mark.asyncio
async def test_comando_status_muestra_dashboard(app_con_proyecto):
    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one("#explorador-arbol", Tree)
        tree.select_node(tree.root.children[0])
        await pilot.pause()

        cmd_input = app.query_one("#command-input", Input)
        cmd_input.value = "/status"
        await cmd_input.action_submit()
        await pilot.pause()

        visor = app.query_one("#visor", Markdown)
        assert "Estado del proyecto" in visor._markdown


@pytest.mark.asyncio
async def test_comando_costes_muestra_costes(app_con_proyecto):
    app = app_con_proyecto
    async with app.run_test() as pilot:
        await pilot.pause()
        tree = app.query_one("#explorador-arbol", Tree)
        tree.select_node(tree.root.children[0])
        await pilot.pause()

        cmd_input = app.query_one("#command-input", Input)
        cmd_input.value = "/costes"
        await cmd_input.action_submit()
        await pilot.pause()

        visor = app.query_one("#visor", Markdown)
        assert "Costes de producción" in visor._markdown


@pytest.mark.asyncio
async def test_setup_screen_aparece_sin_configuracion(tmp_path, monkeypatch):
    from unittest.mock import patch

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")

    with patch(
        "herramientas.setup_assistant.es_configuracion_minima_valida",
        return_value=False,
    ):
        app = MorgensternTUI(
            mostrar_splash=False,
            mostrar_setup=True,
            mostrar_onboarding=False,
        )
        async with app.run_test() as pilot:
            await pilot.pause()
            # Debe haber una pantalla modal de setup encima de la principal.
            assert len(app.screen_stack) == 2
            from herramientas.tui.screens.setup_screen import SetupScreen

            assert isinstance(app.screen, SetupScreen)


@pytest.mark.asyncio
async def test_setup_screen_dismiss_con_mock(tmp_path, monkeypatch):
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")

    resultados: list[dict[str, str] | None] = []

    def _capturar(valores: dict[str, str] | None) -> None:
        resultados.append(valores)

    app = MorgensternTUI(mostrar_splash=False, mostrar_setup=False, mostrar_onboarding=False)
    async with app.run_test() as pilot:
        await pilot.pause()
        app.push_screen(SetupScreen(root_dir=tmp_path), callback=_capturar)
        await pilot.pause()

        from textual.widgets import Button

        screen = app.screen
        assert isinstance(screen, SetupScreen)
        btn = screen.query_one("#btn-mock")
        screen.on_button_pressed(Button.Pressed(btn))
        await pilot.pause(0.5)

        assert len(resultados) == 1
        assert resultados[0] is not None
        assert resultados[0].get("LLM_PROVIDER") == "mock"


def test_on_setup_complete_escribe_env(tmp_path, monkeypatch):
    from unittest.mock import patch

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")

    valores = {
        "LLM_PROVIDER": "mock",
        "MORGENSTERN_ROOT": str(tmp_path),
    }

    app = MorgensternTUI(mostrar_splash=False, mostrar_setup=False, mostrar_onboarding=False)
    with (
        patch("herramientas.tui.app.setup_assistant.escribir_env") as mock_escribir,
        patch("herramientas.tui.app.setup_assistant.aplicar_a_entorno") as mock_aplicar,
        patch.object(app, "_continuar_arranque"),
    ):
        app._on_setup_complete(valores)

    mock_escribir.assert_called_once_with(tmp_path / ".env", valores)
    mock_aplicar.assert_called_once_with(valores)
