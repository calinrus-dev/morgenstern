"""Tests para clientes compatibles con OpenAI."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from herramientas.providers import (
    KimiClient,
    OpenAIClient,
    OpenRouterClient,
    RespuestaLLM,
    VllmClient,
    _extraer_pensamiento_texto,
)


def test_kimi_retry_policy_uses_constructor_retries() -> None:
    client = KimiClient(api_key="fake", max_retries=5)
    policy = client._retry_policy()
    assert policy.stop.max_attempt_number == 5


def test_openai_retry_policy_uses_constructor_retries() -> None:
    client = OpenAIClient(api_key="fake", max_retries=7)
    policy = client._retry_policy()
    assert policy.stop.max_attempt_number == 7


def test_kimi_resuelve_endpoint_coding_para_sk_kimi(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KIMI_API_KEY", "sk-kimi-test")
    client = KimiClient()
    assert client.base_url == "https://api.kimi.com/coding/v1"


def test_kimi_fuerza_temperature_1_para_razonadores() -> None:
    client = KimiClient(api_key="fake", model="kimi-k2.5")
    assert client.temperature == 1.0


@pytest.mark.asyncio
async def test_openai_compatible_stream() -> None:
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


@pytest.mark.asyncio
async def test_generate_stream_records_cost() -> None:
    client = OpenAIClient(api_key="fake")

    class FakeDelta:
        content = "hola "

    class FakeChoice:
        delta = FakeDelta()

    class FakeChunk:
        choices = [FakeChoice()]

    async def fake_response():
        yield FakeChunk()
        yield FakeChunk()

    client._client = MagicMock()
    client._client.chat.completions.create = AsyncMock(return_value=fake_response())
    registrar_mock = MagicMock()
    client._registrar_coste = registrar_mock

    tokens = [t async for t in client.generate_stream("system", "user prompt")]
    assert "".join(tokens) == "hola hola "
    assert registrar_mock.call_count == 1
    respuesta = registrar_mock.call_args[0][0]
    assert isinstance(respuesta, RespuestaLLM)
    assert respuesta.tokens_salida > 0
    assert respuesta.proveedor == "openai"


def test_openrouter_client_usa_cabeceras_especificas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setenv("OPENROUTER_HTTP_REFERER", "https://test.local")
    monkeypatch.setenv("OPENROUTER_X_TITLE", "TestApp")
    cliente = OpenRouterClient()
    assert cliente._client.default_headers["HTTP-Referer"] == "https://test.local"
    assert cliente._client.default_headers["X-Title"] == "TestApp"


def test_extraer_pensamiento_desde_tag_think() -> None:
    texto = "<think>Debo planear la escena.</think>\n\nEra una noche oscura."
    limpio, pensamiento = _extraer_pensamiento_texto(texto)
    assert pensamiento == "Debo planear la escena."
    assert "<think>" not in limpio
    assert "Era una noche oscura." in limpio


def test_extraer_pensamiento_devuelve_texto_original_si_no_hay_tag() -> None:
    texto = "Era una noche oscura."
    limpio, pensamiento = _extraer_pensamiento_texto(texto)
    assert pensamiento is None
    assert limpio == texto


def test_vllm_client_default_config() -> None:
    client = VllmClient()
    assert client.proveedor == "vllm"
    assert client.api_key == "not-needed"
