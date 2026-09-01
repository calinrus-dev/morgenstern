"""Tests de la API pública del paquete providers."""

from __future__ import annotations

from pathlib import Path

import pytest

from herramientas.providers import (
    AnthropicClient,
    CompositeLLMClient,
    DeepSeekClient,
    GeminiClient,
    GrokClient,
    KimiClient,
    MockLLMClient,
    OllamaClient,
    OpenAIClient,
    OpenRouterClient,
    VllmClient,
    _local_fallback_habilitado,
    cargar_system_prompt,
    crear_cliente_llm,
)


@pytest.mark.parametrize(
    "proveedor,esperado,env_key,env_value",
    [
        ("kimi", KimiClient, "KIMI_API_KEY", "sk-test"),
        ("openai", OpenAIClient, "OPENAI_API_KEY", "sk-test"),
        ("openrouter", OpenRouterClient, "OPENROUTER_API_KEY", "sk-or-test"),
        ("deepseek", DeepSeekClient, "DEEPSEEK_API_KEY", "sk-ds-test"),
        ("grok", GrokClient, "GROK_API_KEY", "sk-grok-test"),
        ("anthropic", AnthropicClient, "ANTHROPIC_API_KEY", "sk-ant-test"),
        ("gemini", GeminiClient, "GEMINI_API_KEY", "sk-gem-test"),
        ("ollama", OllamaClient, None, None),
        ("vllm", VllmClient, None, None),
        ("mock", MockLLMClient, None, None),
    ],
)
def test_crear_cliente_llm_devuelve_tipo_esperado(
    monkeypatch: pytest.MonkeyPatch,
    proveedor: str,
    esperado: type,
    env_key: str | None,
    env_value: str | None,
) -> None:
    if env_key:
        monkeypatch.setenv(env_key, env_value or "")
    cliente = crear_cliente_llm(proveedor)
    assert isinstance(cliente, esperado)


def test_crear_cliente_llm_default_es_kimi(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.setenv("KIMI_API_KEY", "sk-test")
    cliente = crear_cliente_llm()
    assert isinstance(cliente, KimiClient)


def test_crear_cliente_llm_pasa_modelo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KIMI_API_KEY", "sk-kimi-test")
    cliente = crear_cliente_llm("kimi", "kimi-k2.6")
    assert isinstance(cliente, KimiClient)
    assert cliente.model == "kimi-k2.6"


def test_crear_cliente_llm_no_activa_fallback_si_deshabilitado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_LOCAL_FALLBACK_ENABLED", "false")
    cliente = crear_cliente_llm("mock")
    assert isinstance(cliente, MockLLMClient)
    assert not isinstance(cliente, CompositeLLMClient)


def test_crear_cliente_llm_activa_fallback_cuando_habilitado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_LOCAL_FALLBACK_ENABLED", "true")
    cliente = crear_cliente_llm("mock")
    assert isinstance(cliente, CompositeLLMClient)
    assert isinstance(cliente.primario, MockLLMClient)
    assert isinstance(cliente.fallback, OllamaClient)


def test_local_fallback_habilitado(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_LOCAL_FALLBACK_ENABLED", "true")
    assert _local_fallback_habilitado() is True
    monkeypatch.setenv("LLM_LOCAL_FALLBACK_ENABLED", "false")
    assert _local_fallback_habilitado() is False


def test_cargar_system_prompt_escritura_usa_global(tmp_path: Path) -> None:
    prompt = cargar_system_prompt("escritura", root_dir=tmp_path)
    assert isinstance(prompt, str)
    assert len(prompt) > 0


def test_cargar_system_prompt_mapea_agentes(tmp_path: Path) -> None:
    prompts_dir = tmp_path / "herramientas" / "prompts"
    prompts_dir.mkdir(parents=True)
    (prompts_dir / "redactor.md").write_text("soy redactor", encoding="utf-8")
    (prompts_dir / "auditor_narrativo.md").write_text("soy auditor", encoding="utf-8")
    (prompts_dir / "auditor_formato.md").write_text("soy formato", encoding="utf-8")

    assert "soy redactor" in cargar_system_prompt("redactor", root_dir=tmp_path)
    assert "soy auditor" in cargar_system_prompt("auditor_narrativo", root_dir=tmp_path)
    assert "soy formato" in cargar_system_prompt("auditor_formato", root_dir=tmp_path)


def test_cargar_system_prompt_usa_esquema_especializado(tmp_path: Path) -> None:
    prompts_dir = tmp_path / "herramientas" / "prompts"
    prompts_dir.mkdir(parents=True)
    (prompts_dir / "redactor.md").write_text("soy redactor", encoding="utf-8")
    (prompts_dir / "redactor_manual_tecnico.md").write_text(
        "soy redactor técnico", encoding="utf-8"
    )

    proyecto = tmp_path / "proyectos" / "manual"
    proyecto.mkdir(parents=True)
    (proyecto / "config_proyecto.md").write_text(
        "# Config\n\n- **Tipo de obra:** manual_tecnico\n", encoding="utf-8"
    )

    prompt = cargar_system_prompt("redactor", proyecto="manual", root_dir=tmp_path)
    assert "soy redactor técnico" in prompt
