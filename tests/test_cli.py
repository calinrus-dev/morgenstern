"""Tests para el CLI headless de MORGENSTERN."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from herramientas import cli
from herramientas import paths as paths_mod


class FakeRespuesta:
    def __init__(self, texto: str):
        self.texto = texto
        self.tokens_entrada = 10
        self.tokens_salida = 10


@pytest.fixture
def tmp_proyecto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    slug = "test_cli"
    cap_dir = tmp_path / "proyectos" / slug / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    return slug


@pytest.mark.asyncio
async def test_build_genera_borrador(tmp_path: Path, tmp_proyecto: str) -> None:
    with patch.object(
        cli,
        "_generar_borrador",
        return_value=FakeRespuesta("Borrador CLI"),
    ):
        codigo = await cli.cmd_build(
            type(
                "Args",
                (),
                {"proyecto": tmp_proyecto, "arco": "001_arco", "capitulo": "001_cap"},
            )()
        )
    assert codigo == 0
    ruta_cap = paths_mod.ruta_capitulo(tmp_proyecto, "001_arco", "001_cap")
    assert (ruta_cap / "texto_v001.md").exists()


@pytest.mark.asyncio
async def test_export_reporta_resultados(tmp_path: Path, tmp_proyecto: str) -> None:
    with (
        patch("herramientas.services.delivery_pipeline.CompiladorEPUB") as mock_epub_cls,
        patch("herramientas.services.delivery_pipeline.PipelineAudio") as mock_audio_cls,
        patch("herramientas.services.delivery_pipeline.PipelineVideo") as mock_video_cls,
    ):
        mock_epub_cls.return_value.compilar.return_value = tmp_path / "x.epub"
        mock_audio_cls.return_value.renderizar.return_value = [tmp_path / "x.wav"]
        mock_video_cls.return_value.renderizar.return_value = tmp_path / "x.mp4"

        codigo = await cli.cmd_export(
            type(
                "Args",
                (),
                {
                    "proyecto": tmp_proyecto,
                    "titulo": "Test",
                    "autor": "Tester",
                    "formato": "epub,audio",
                },
            )()
        )
    assert codigo == 0


@pytest.mark.asyncio
async def test_autopilot_crea_tareas(tmp_path: Path, tmp_proyecto: str) -> None:
    with patch.object(
        cli,
        "_generar_borrador",
        return_value=FakeRespuesta("Borrador auto"),
    ):
        codigo = await cli.cmd_autopilot(
            type(
                "Args",
                (),
                {"proyecto": tmp_proyecto, "plan": None, "max_intentos": 1},
            )()
        )
    assert codigo == 0


def test_parse_args_build() -> None:
    args = cli._parse_args(["build", "--proyecto", "ip", "--arco", "001", "--capitulo", "001"])
    assert args.comando == "build"
    assert args.proyecto == "ip"


def test_parse_args_doctor() -> None:
    args = cli._parse_args(["doctor"])
    assert args.comando == "doctor"
    assert args.json is False


def test_parse_args_config() -> None:
    args = cli._parse_args(["config", "--env", "custom.env"])
    assert args.comando == "config"
    assert args.env == "custom.env"


@pytest.mark.asyncio
async def test_config_escribe_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_path = tmp_path / ".env"
    # Simulamos las respuestas del asistente interactivo.
    inputs = iter(["1", "fake-key", "n", "1"])
    with (
        patch("builtins.input", side_effect=lambda _msg: next(inputs)),
        patch("getpass.getpass", return_value="fake-key"),
        patch.object(cli.setup_assistant, "aplicar_a_entorno") as mock_aplicar,
    ):
        args = type("Args", (), {"env": str(env_path), "root": str(tmp_path)})()
        codigo = await cli.cmd_config(args)

    assert codigo == 0
    assert env_path.exists()
    contenido = env_path.read_text(encoding="utf-8")
    assert "LLM_PROVIDER=kimi" in contenido
    assert "KIMI_API_KEY=fake-key" in contenido
    mock_aplicar.assert_called_once()
