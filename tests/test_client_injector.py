"""Tests para ClientInjector."""

from __future__ import annotations

import pytest

from herramientas import client_injector as injector_mod
from herramientas import config
from herramientas import paths as paths_mod
from herramientas.api_client import LLMClient, RespuestaLLM


class _MockLLM(LLMClient):
    def __init__(self, texto: str):
        self.texto = texto

    async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
        return RespuestaLLM(
            texto=self.texto,
            tokens_entrada=10,
            tokens_salida=10,
            modelo="mock",
            proveedor="mock",
        )


@pytest.fixture
def tmp_proyecto(tmp_path, monkeypatch):
    proyecto = tmp_path / "proyectos" / "test_inj"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Capítulo\n\nTexto original.", encoding="utf-8")
    (cap_dir / "cambios_cliente.txt").write_text(
        "Cambia 'original' por 'modificado'.", encoding="utf-8"
    )
    proyectos_dir = tmp_path / "proyectos"
    monkeypatch.setattr(config, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(config, "PROYECTOS_DIR", proyectos_dir)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", proyectos_dir)
    monkeypatch.setattr(injector_mod, "config", config)
    return proyecto


@pytest.mark.asyncio
async def test_inyectar_genera_nueva_version(tmp_proyecto):
    injector = injector_mod.ClientInjector(
        "test_inj", "001_arco", "001_cap", llm_client=_MockLLM("Texto modificado.")
    )
    ruta = await injector.inyectar()
    assert ruta.exists()
    assert "Texto modificado." in ruta.read_text(encoding="utf-8")
    cap_dir = tmp_proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    assert list(cap_dir.glob("cambios_cliente_aplicados_*.txt"))


@pytest.mark.asyncio
async def test_inyectar_requiere_cambios(tmp_proyecto):
    cap_dir = tmp_proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    (cap_dir / "cambios_cliente.txt").write_text("", encoding="utf-8")
    injector = injector_mod.ClientInjector(
        "test_inj", "001_arco", "001_cap", llm_client=_MockLLM("x")
    )
    with pytest.raises(ValueError, match="No hay cambios"):
        await injector.inyectar()
