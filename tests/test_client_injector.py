"""Tests para ClientInjector."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from herramientas import client_injector as injector_mod
from herramientas import config
from herramientas import paths as paths_mod
from herramientas.providers import LLMClient, RespuestaLLM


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


@pytest.mark.asyncio
async def test_inyectar_acepta_cliente_llm_externo(tmp_proyecto):
    fake_client = SimpleNamespace()
    injector = injector_mod.ClientInjector(
        "test_inj", "001_arco", "001_cap", llm_client=fake_client
    )
    assert injector.llm_client is fake_client


@pytest.mark.asyncio
async def test_inyectar_usa_instrucciones_adicionales(tmp_proyecto):
    """Las instrucciones adicionales deben llegar al prompt y producir una versión."""
    llamadas: list[tuple[str, str]] = []

    class _CapturingLLM(LLMClient):
        async def generate(self, system_prompt: str, user_prompt: str) -> RespuestaLLM:
            llamadas.append((system_prompt, user_prompt))
            return RespuestaLLM(
                texto="# Cap\n\nRevisado.",
                tokens_entrada=10,
                tokens_salida=10,
                modelo="mock",
                proveedor="mock",
            )

    injector = injector_mod.ClientInjector(
        "test_inj",
        "001_arco",
        "001_cap",
        llm_client=_CapturingLLM(),
        instrucciones="Mantén el tono épico.",
    )
    with (
        patch("herramientas.client_injector.GitCheckpointService.checkpoint"),
        patch("herramientas.client_injector.cargar_system_prompt", return_value="system"),
    ):
        ruta = await injector.inyectar()

    assert ruta.exists()
    assert "Revisado" in ruta.read_text(encoding="utf-8")
    assert any("Mantén el tono épico" in user for _, user in llamadas)
    assert any("[INSTRUCCIONES_ADICIONALES]" in user for _, user in llamadas)


@pytest.mark.asyncio
async def test_main_async_parsea_argumentos_y_ejecuta_inyeccion(
    tmp_proyecto, monkeypatch
) -> None:
    """La entrada principal del CLI parsea los argumentos y delega a inyectar."""
    monkeypatch.setattr(
        "sys.argv",
        [
            "client_injector",
            "--proyecto", "test_inj",
            "--arco", "001_arco",
            "--capitulo", "001_cap",
        ],
    )
    inyectada = False

    async def _inyectar_mock(self) -> Path:
        nonlocal inyectada
        inyectada = True
        return tmp_proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap" / "texto_v2.md"

    with (
        patch.object(injector_mod.ClientInjector, "inyectar", _inyectar_mock),
        patch("herramientas.client_injector.cargar_system_prompt", return_value="system"),
        patch("herramientas.client_injector.GitCheckpointService.checkpoint"),
    ):
        await injector_mod.main_async()

    assert inyectada
