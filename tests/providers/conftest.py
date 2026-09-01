"""Fixtures y helpers compartidos para tests de providers."""

from __future__ import annotations

import sys
import types
from typing import Any

import pytest


def _make_fake_anthropic_module() -> types.ModuleType:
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


def _make_fake_gemini_module() -> types.ModuleType:
    """Devuelve un mock del SDK `google.genai`."""
    fake_types = types.ModuleType("google.genai.types")

    class FakeGenerateContentConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeFunctionDeclaration:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeTool:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeContent:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakePart:
        @classmethod
        def from_text(cls, *, text: str):
            instance = cls()
            instance.text = text
            return instance

        @classmethod
        def from_function_response(cls, *, name: str, response: dict[str, Any]):
            instance = cls()
            instance.function_response = {"name": name, "response": response}
            return instance

    fake_types.GenerateContentConfig = FakeGenerateContentConfig
    fake_types.FunctionDeclaration = FakeFunctionDeclaration
    fake_types.Tool = FakeTool
    fake_types.Content = FakeContent
    fake_types.Part = FakePart

    class FakeFunctionCall:
        def __init__(self, name, args):
            self.name = name
            self.args = args

    class FakePartResponse:
        def __init__(self, text=None, function_call=None):
            self.text = text
            self.function_call = function_call

    class FakeContentResponse:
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

    class FakeModels:
        def __init__(self):
            self.last_kwargs: dict[str, Any] = {}

        async def generate_content(self, **kwargs):
            self.last_kwargs = kwargs
            return FakeResponse(
                candidates=[
                    FakeCandidate(
                        content=FakeContentResponse(
                            parts=[FakePartResponse(text="Respuesta Gemini")]
                        )
                    )
                ]
            )

    class FakeAio:
        def __init__(self):
            self.models = FakeModels()

    class FakeClient:
        def __init__(self, **_kwargs):
            self.aio = FakeAio()

    fake_module = types.ModuleType("google.genai")
    fake_module.Client = FakeClient
    fake_module.types = fake_types
    fake_module.FunctionCall = FakeFunctionCall
    fake_module.PartResponse = FakePartResponse
    return fake_module


@pytest.fixture
def fake_anthropic(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    module = _make_fake_anthropic_module()
    monkeypatch.setitem(sys.modules, "anthropic", module)
    return module


@pytest.fixture
def fake_gemini(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    module = _make_fake_gemini_module()
    monkeypatch.setitem(sys.modules, "google.genai", module)
    # `from google import genai` también necesita que `google` exista.
    if "google" not in sys.modules:
        fake_google = types.ModuleType("google")
        fake_google.genai = module
        monkeypatch.setitem(sys.modules, "google", fake_google)
    else:
        sys.modules["google"].genai = module
    return module
