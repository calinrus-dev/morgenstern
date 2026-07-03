import sys
import types
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from herramientas.api_client import (
    AnthropicClient,
    CompositeLLMClient,
    DeepSeekClient,
    GeminiClient,
    KimiClient,
    MockLLMClient,
    OllamaClient,
    OpenAIClient,
    OpenRouterClient,
    RespuestaLLM,
    VllmClient,
    _extraer_pensamiento_texto,
    cargar_system_prompt,
    crear_cliente_llm,
)


@pytest.mark.asyncio
async def test_mock_llm_client_returns_text_and_tokens():
    client = MockLLMClient(respuesta_fija="Capítulo de prueba.")
    resp = await client.generate("system", "user prompt")

    assert isinstance(resp, RespuestaLLM)
    assert resp.texto == "Capítulo de prueba."
    assert resp.modelo == "mock"
    assert resp.tokens_entrada > 0
    assert resp.tokens_salida > 0


def test_kimi_retry_policy_uses_constructor_retries():
    client = KimiClient(api_key="fake", max_retries=5)
    policy = client._retry_policy()
    assert policy.stop.max_attempt_number == 5


def test_openai_retry_policy_uses_constructor_retries():
    client = OpenAIClient(api_key="fake", max_retries=7)
    policy = client._retry_policy()
    assert policy.stop.max_attempt_number == 7


@pytest.mark.asyncio
async def test_mock_llm_client_stream():
    client = MockLLMClient(respuesta_fija="Hola mundo")
    tokens = [t async for t in client.generate_stream("system", "user")]
    assert "".join(tokens) == "Hola mundo "


@pytest.mark.asyncio
async def test_openai_compatible_stream():
    client = OpenAIClient(api_key="fake")

    class FakeDelta:
        content = "hola"

    class FakeChoice:
        delta = FakeDelta()

    class FakeChunk:
        choices = [FakeChoice()]

    async def fake_response():
        yield FakeChunk()

    client._client = MagicMock()
    client._client.chat.completions.create = AsyncMock(return_value=fake_response())
    tokens = [t async for t in client.generate_stream("system", "user")]
    assert tokens == ["hola"]


def test_crear_cliente_llm_ollama():
    cliente = crear_cliente_llm("ollama")
    assert isinstance(cliente, OllamaClient)


def test_crear_cliente_llm_vllm():
    cliente = crear_cliente_llm("vllm")
    assert isinstance(cliente, VllmClient)


def test_crear_cliente_llm_no_activa_fallback_si_deshabilitado(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_LOCAL_FALLBACK_ENABLED", "false")
    cliente = crear_cliente_llm("mock")
    assert isinstance(cliente, MockLLMClient)
    assert not isinstance(cliente, CompositeLLMClient)


def test_crear_cliente_llm_activa_fallback_cuando_habilitado(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_LOCAL_FALLBACK_ENABLED", "true")
    cliente = crear_cliente_llm("mock")
    assert isinstance(cliente, CompositeLLMClient)
    assert isinstance(cliente.primario, MockLLMClient)
    assert isinstance(cliente.fallback, OllamaClient)


def test_crear_cliente_llm_reconoce_openrouter(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    cliente = crear_cliente_llm("openrouter")
    assert isinstance(cliente, OpenRouterClient)
    assert cliente.proveedor == "openrouter"


def test_crear_cliente_llm_reconoce_deepseek(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-ds-test")
    cliente = crear_cliente_llm("deepseek")
    assert isinstance(cliente, DeepSeekClient)
    assert cliente.proveedor == "deepseek"


def test_openrouter_client_usa_cabeceras_especificas(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setenv("OPENROUTER_HTTP_REFERER", "https://test.local")
    monkeypatch.setenv("OPENROUTER_X_TITLE", "TestApp")
    cliente = OpenRouterClient()
    assert cliente._client.default_headers["HTTP-Referer"] == "https://test.local"
    assert cliente._client.default_headers["X-Title"] == "TestApp"


def test_extraer_pensamiento_desde_tag_think():
    texto = "<think>Debo planear la escena.</think>\n\nEra una noche oscura."
    limpio, pensamiento = _extraer_pensamiento_texto(texto)
    assert pensamiento == "Debo planear la escena."
    assert "<think>" not in limpio
    assert "Era una noche oscura." in limpio


def test_extraer_pensamiento_devuelve_texto_original_si_no_hay_tag():
    texto = "Era una noche oscura."
    limpio, pensamiento = _extraer_pensamiento_texto(texto)
    assert pensamiento is None
    assert limpio == texto


@pytest.mark.asyncio
async def test_ollama_client_generate(monkeypatch):
    from unittest.mock import AsyncMock

    cliente = OllamaClient(base_url="http://test", model="test-model")

    async def fake_post(url, json):
        class FakeResponse:
            def raise_for_status(self): ...
            def json(self):
                return {"message": {"content": "respuesta local"}}

        return FakeResponse()

    cliente._client.post = AsyncMock(side_effect=fake_post)
    resp = await cliente.generate("system", "user")
    assert resp.texto == "respuesta local"
    assert resp.proveedor == "ollama"


def test_cargar_system_prompt_escritura_usa_global(tmp_path):
    # Sin proyecto específico, debe devolver el fallback mínimo o el global.
    prompt = cargar_system_prompt("escritura", root_dir=tmp_path)
    assert isinstance(prompt, str)
    assert len(prompt) > 0


def test_cargar_system_prompt_mapea_agentes(tmp_path):
    prompts_dir = tmp_path / "herramientas" / "prompts"
    prompts_dir.mkdir(parents=True)
    (prompts_dir / "redactor.md").write_text("soy redactor", encoding="utf-8")
    (prompts_dir / "auditor_narrativo.md").write_text("soy auditor", encoding="utf-8")
    (prompts_dir / "auditor_formato.md").write_text("soy formato", encoding="utf-8")

    assert "soy redactor" in cargar_system_prompt("redactor", root_dir=tmp_path)
    assert "soy auditor" in cargar_system_prompt("auditor_narrativo", root_dir=tmp_path)
    assert "soy formato" in cargar_system_prompt("auditor_formato", root_dir=tmp_path)


def _make_fake_anthropic_module():
    """Devuelve un mock de módulo `anthropic` con AsyncAnthropic."""
    fake_module = types.ModuleType("anthropic")

    class FakeMessage:
        def __init__(self, content, usage):
            self.content = content
            self.usage = usage

    class FakeUsage:
        def __init__(self, input_tokens, output_tokens):
            self.input_tokens = input_tokens
            self.output_tokens = output_tokens

    class FakeTextBlock:
        def __init__(self):
            self.type = "text"
            self.text = "Respuesta Anthropic"

    class FakeMessages:
        def __init__(self):
            self.last_kwargs: dict[str, Any] | None = None

        async def create(self, **kwargs):
            self.last_kwargs = kwargs
            return FakeMessage(
                content=[FakeTextBlock()],
                usage=FakeUsage(input_tokens=0, output_tokens=0),
            )

    class FakeAsyncAnthropic:
        def __init__(self, **_kwargs):
            self.messages = FakeMessages()

    fake_module.AsyncAnthropic = FakeAsyncAnthropic
    fake_module.RateLimitError = Exception
    fake_module.APIError = Exception
    fake_module.APIConnectionError = Exception
    fake_module.FakeMessage = FakeMessage
    fake_module.FakeUsage = FakeUsage
    return fake_module


def _make_fake_gemini_module():
    """Devuelve un mock de módulo `google.generativeai`."""
    fake_module = types.ModuleType("google.generativeai")
    fake_module.configure = MagicMock()

    class FakeFunctionCall:
        def __init__(self, name, args):
            self.name = name
            self.args = args

    class FakePart:
        def __init__(self, text=None, function_call=None):
            self.text = text
            self.function_call = function_call

    class FakeContent:
        def __init__(self, parts):
            self.parts = parts

    class FakeCandidate:
        def __init__(self, content):
            self.content = content

    class FakeUsageMetadata:
        def __init__(self):
            self.prompt_token_count = 7
            self.candidates_token_count = 3

    class FakeResponse:
        def __init__(self, candidates):
            self.candidates = candidates
            self.usage_metadata = FakeUsageMetadata()

    class FakeModel:
        def __init__(self, **_kwargs):
            self.last_kwargs = {}

        def generate_content(self, **kwargs):
            self.last_kwargs = kwargs
            return FakeResponse(
                candidates=[
                    FakeCandidate(content=FakeContent(parts=[FakePart(text="Respuesta Gemini")]))
                ]
            )

    class FakeFunctionDeclaration:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeTool:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    fake_module.GenerativeModel = FakeModel
    fake_module.protos = types.ModuleType("protos")
    fake_module.protos.FunctionDeclaration = FakeFunctionDeclaration
    fake_module.protos.Tool = FakeTool
    fake_module.FunctionCall = FakeFunctionCall
    fake_module.Part = FakePart
    return fake_module


@pytest.mark.asyncio
async def test_anthropic_client_llamar_llm_nativo_traduce_mensajes_y_tools(monkeypatch):
    fake_anthropic = _make_fake_anthropic_module()
    monkeypatch.setitem(sys.modules, "anthropic", fake_anthropic)

    client = AnthropicClient(api_key="fake-key", model="claude-test")

    async def create_with_text(**kwargs):
        client._client.messages.last_kwargs = kwargs
        text_block = MagicMock()
        text_block.type = "text"
        text_block.text = "Respuesta Anthropic"
        return fake_anthropic.FakeMessage(
            content=[text_block],
            usage=fake_anthropic.FakeUsage(10, 5),
        )

    client._client.messages.create = create_with_text

    mensajes = [
        {"role": "system", "content": "Eres un asistente."},
        {"role": "user", "content": "Hola"},
        {"role": "tool", "content": "resultado", "tool_call_id": "tc-1"},
    ]
    esquema_tools = [
        {
            "type": "function",
            "function": {
                "name": "buscar",
                "description": "Busca información.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
            },
        }
    ]

    resp = await client.llamar_llm_nativo(mensajes, esquema_tools)

    assert isinstance(resp, RespuestaLLM)
    assert resp.texto == "Respuesta Anthropic"
    assert resp.proveedor == "anthropic"
    assert resp.modelo == "claude-test"

    create_kwargs = client._client.messages.last_kwargs
    assert create_kwargs is not None
    assert create_kwargs["system"] == "Eres un asistente."
    assert create_kwargs["messages"] == [
        {"role": "user", "content": "Hola"},
        {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "tc-1", "content": "resultado"}],
        },
    ]
    assert create_kwargs["tools"] == [
        {
            "name": "buscar",
            "description": "Busca información.",
            "input_schema": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        }
    ]
    assert create_kwargs["tool_choice"] == {"type": "auto"}


@pytest.mark.asyncio
async def test_anthropic_client_traduce_tool_calls_de_respuesta(monkeypatch):
    fake_anthropic = _make_fake_anthropic_module()
    monkeypatch.setitem(sys.modules, "anthropic", fake_anthropic)

    client = AnthropicClient(api_key="fake-key")

    class FakeToolUseBlock:
        def __init__(self):
            self.type = "tool_use"
            self.id = "tu-1"
            self.name = "buscar"
            self.input = {"query": "test"}

    class FakeTextBlock:
        def __init__(self):
            self.type = "text"
            self.text = "Usaré la herramienta."

    async def create_with_tool(**kwargs):
        client._client.messages.last_kwargs = kwargs
        return fake_anthropic.FakeMessage(
            content=[FakeTextBlock(), FakeToolUseBlock()],
            usage=fake_anthropic.FakeUsage(4, 2),
        )

    client._client.messages.create = create_with_tool

    resp = await client.llamar_llm_nativo([{"role": "user", "content": "busca"}])

    assert resp.texto == "Usaré la herramienta."
    assert resp.tool_calls == [
        {
            "id": "tu-1",
            "function": {"name": "buscar", "arguments": '{"query": "test"}'},
        }
    ]


@pytest.mark.asyncio
async def test_gemini_client_llamar_llm_nativo_traduce_mensajes_y_tools(monkeypatch):
    fake_gemini = _make_fake_gemini_module()
    monkeypatch.setitem(sys.modules, "google.generativeai", fake_gemini)

    client = GeminiClient(api_key="fake-key", model="gemini-test")
    mensajes = [
        {"role": "system", "content": "Eres un asistente."},
        {"role": "user", "content": "Hola"},
        {"role": "assistant", "content": "¿Qué necesitas?"},
        {"role": "tool", "content": "resultado", "tool_call_id": "tc-1"},
    ]
    esquema_tools = [
        {
            "type": "function",
            "function": {
                "name": "buscar",
                "description": "Busca información.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
            },
        }
    ]

    resp = await client.llamar_llm_nativo(mensajes, esquema_tools)

    assert isinstance(resp, RespuestaLLM)
    assert resp.texto == "Respuesta Gemini"
    assert resp.proveedor == "gemini"
    assert resp.modelo == "gemini-test"
    assert resp.tokens_entrada == 7
    assert resp.tokens_salida == 3

    assert client._modelo.last_kwargs["contents"] == [
        {"role": "user", "parts": ["Hola"]},
        {"role": "model", "parts": ["¿Qué necesitas?"]},
        {
            "role": "user",
            "parts": [
                {
                    "function_response": {
                        "name": "",
                        "response": {
                            "tool_use_id": "tc-1",
                            "output": "resultado",
                        },
                    }
                }
            ],
        },
    ]

    tools = client._modelo.last_kwargs["tools"]
    assert len(tools) == 1
    gemini_tool = tools[0]
    assert len(gemini_tool.kwargs["function_declarations"]) == 1
    decl = gemini_tool.kwargs["function_declarations"][0]
    assert decl.kwargs["name"] == "buscar"
    assert decl.kwargs["description"] == "Busca información."
    assert decl.kwargs["parameters"]["type"] == "object"

    config = client._modelo.last_kwargs["generation_config"]
    assert config["temperature"] == client.temperature
    assert config["max_output_tokens"] == client.max_tokens


@pytest.mark.asyncio
async def test_gemini_client_traduce_function_call_de_respuesta(monkeypatch):
    fake_gemini = _make_fake_gemini_module()

    class FakeFunctionCall:
        def __init__(self):
            self.name = "buscar"
            self.args = {"query": "test"}

    class FakePart:
        def __init__(self):
            self.text = ""
            self.function_call = FakeFunctionCall()

    class FakeContent:
        def __init__(self):
            self.parts = [FakePart()]

    class FakeCandidate:
        def __init__(self):
            self.content = FakeContent()

    class FakeResponse:
        def __init__(self):
            self.candidates = [FakeCandidate()]
            self.usage_metadata = None

    class FakeModel:
        def __init__(self, **_kwargs):
            pass

        def generate_content(self, **_kwargs):
            return FakeResponse()

    fake_gemini.GenerativeModel = FakeModel
    monkeypatch.setitem(sys.modules, "google.generativeai", fake_gemini)

    client = GeminiClient(api_key="fake-key")
    resp = await client.llamar_llm_nativo([{"role": "user", "content": "busca"}])

    assert resp.texto == ""
    assert resp.tool_calls == [
        {
            "id": "",
            "function": {"name": "buscar", "arguments": '{"query": "test"}'},
        }
    ]


def test_crear_cliente_llm_pasa_modelo(monkeypatch):
    monkeypatch.setenv("KIMI_API_KEY", "sk-kimi-test")
    cliente = crear_cliente_llm("kimi", "kimi-k2.6")
    assert isinstance(cliente, KimiClient)
    assert cliente.model == "kimi-k2.6"


def test_crear_cliente_llm_reconoce_anthropic_y_gemini(monkeypatch):
    fake_anthropic = _make_fake_anthropic_module()
    fake_gemini = _make_fake_gemini_module()
    monkeypatch.setitem(sys.modules, "anthropic", fake_anthropic)
    monkeypatch.setitem(sys.modules, "google.generativeai", fake_gemini)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-anthropic-key")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")

    anthropic_client = crear_cliente_llm("anthropic")
    assert isinstance(anthropic_client, AnthropicClient)

    gemini_client = crear_cliente_llm("gemini")
    assert isinstance(gemini_client, GeminiClient)
