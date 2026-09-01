"""Tests para setup_assistant."""

from __future__ import annotations

from herramientas import setup_assistant


def test_proveedor_por_id_existente():
    p = setup_assistant.proveedor_por_id("kimi")
    assert p is not None
    assert p.id == "kimi"
    assert p.recomendado


def test_proveedor_por_id_openrouter():
    p = setup_assistant.proveedor_por_id("openrouter")
    assert p is not None
    assert p.env_key == "OPENROUTER_API_KEY"


def test_proveedor_por_id_deepseek():
    p = setup_assistant.proveedor_por_id("deepseek")
    assert p is not None
    assert p.modelo_default == "deepseek-chat"


def test_proveedor_por_id_no_existente():
    assert setup_assistant.proveedor_por_id("xyz") is None


def test_construir_valores_env_incluye_openrouter_headers():
    p = setup_assistant.proveedor_por_id("openrouter")
    assert p is not None
    valores = setup_assistant.construir_valores_env(p, "sk-or-test")
    assert valores["LLM_PROVIDER"] == "openrouter"
    assert valores["OPENROUTER_API_KEY"] == "sk-or-test"
    assert "OPENROUTER_BASE_URL" in valores


def test_construir_valores_env_deepseek():
    p = setup_assistant.proveedor_por_id("deepseek")
    assert p is not None
    valores = setup_assistant.construir_valores_env(p, "sk-ds-test")
    assert valores["LLM_PROVIDER"] == "deepseek"
    assert valores["DEEPSEEK_API_KEY"] == "sk-ds-test"


def test_es_configuracion_minima_valida_con_mock(monkeypatch, tmp_path):
    monkeypatch.setattr(setup_assistant.Path, "exists", lambda self: True)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    assert setup_assistant.es_configuracion_minima_valida()


def test_escribir_env_mantiene_comentarios(tmp_path):
    template = tmp_path / ".env.example"
    template.write_text("# comentario\nFOO=bar\n", encoding="utf-8")
    env = tmp_path / ".env"
    setup_assistant.escribir_env(env, {"FOO": "baz"}, template_path=template)
    contenido = env.read_text(encoding="utf-8")
    assert "# comentario" in contenido
    assert "FOO=baz" in contenido


def test_instalar_globalmente_resuelve_contra_root_sin_shell(monkeypatch, tmp_path):
    """El instalador se resuelve contra la raíz del repo y no usa shell=True."""
    from types import SimpleNamespace

    monkeypatch.setattr(setup_assistant.platform, "system", lambda: "Windows")
    script = tmp_path / "install_global.cmd"
    script.write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setenv("MORGENSTERN_ROOT", str(tmp_path))

    llamadas = {}

    def fake_run(cmd, check=False, **kwargs):
        llamadas["cmd"] = cmd
        llamadas["kwargs"] = kwargs
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(setup_assistant.subprocess, "run", fake_run)

    assert setup_assistant.instalar_globalmente() is True
    assert llamadas["cmd"][:2] == ["cmd", "/c"]
    assert llamadas["cmd"][2] == str(script.resolve())
    assert not llamadas["kwargs"].get("shell", False)


def test_instalar_globalmente_sin_script_devuelve_false(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(setup_assistant.platform, "system", lambda: "Windows")
    monkeypatch.setenv("MORGENSTERN_ROOT", str(tmp_path))
    assert setup_assistant.instalar_globalmente() is False
    assert "No se encontró install_global.cmd" in capsys.readouterr().out
