"""Tests para el CLI headless de MORGENSTERN."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from herramientas import cli
from herramientas import paths as paths_mod
from herramientas.services import ArtifactService


class FakeArtifact:
    def __init__(self, task_id: str, texto: str):
        self.task_id = task_id
        self.texto = texto
        self.tokens_entrada = 10
        self.tokens_salida = 10


def _fake_artifact(
    tmp_path: Path, proyecto: str, arco: str, capitulo: str, texto: str
) -> FakeArtifact:
    service = ArtifactService(proyecto)
    artifact = service.crear_artefacto(
        arco,
        capitulo,
        tipo="redaccion",
        contenido=texto,
    )
    return FakeArtifact(artifact.task_id, texto)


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
    fake = _fake_artifact(tmp_path, tmp_proyecto, "001_arco", "001_cap", "Borrador CLI")
    with patch.object(
        cli,
        "_generar_borrador",
        return_value=fake,
    ):
        codigo = await cli.cmd_build(
            type(
                "Args",
                (),
                {
                    "proyecto": tmp_proyecto,
                    "arco": "001_arco",
                    "capitulo": "001_cap",
                    "negative_constraint": [],
                    "temperatura": None,
                },
            )()
        )
    assert codigo == 0
    ruta_cap = paths_mod.ruta_nivel_hoja(tmp_proyecto, "001_arco", "001_cap")
    assert (ruta_cap / "texto_v001.md").exists()


@pytest.mark.asyncio
async def test_export_reporta_resultados(tmp_path: Path, tmp_proyecto: str) -> None:
    with (
        patch("herramientas.services.delivery_pipeline.CompiladorEPUB") as mock_epub_cls,
        patch("herramientas.services.delivery_pipeline.PipelineAudio") as mock_audio_cls,
        patch("herramientas.services.delivery_pipeline.PipelineVideo") as mock_video_cls,
    ):
        mock_epub_cls.return_value.compilar.return_value = tmp_path / "x.epub"
        mock_epub_cls.return_value.hash_fuentes = lambda: "hash_epub"
        mock_audio_cls.return_value.renderizar.return_value = [tmp_path / "x.wav"]
        mock_audio_cls.return_value.hash_fuentes = lambda: "hash_audio"
        mock_video_cls.return_value.renderizar.return_value = tmp_path / "x.mp4"
        mock_video_cls.return_value.hash_fuentes = lambda: "hash_video"

        codigo = await cli.cmd_export(
            type(
                "Args",
                (),
                {
                    "proyecto": tmp_proyecto,
                    "titulo": "Test",
                    "autor": "Tester",
                    "formato": "epub,audio",
                    "descripcion": None,
                    "serie": None,
                    "numero_tomo": None,
                    "editorial": None,
                    "isbn": None,
                    "derechos": None,
                    "fecha_publicacion": None,
                    "skip_validacion": False,
                    "force": False,
                },
            )()
        )
    assert codigo == 0


@pytest.mark.asyncio
async def test_autopilot_crea_tareas(tmp_path: Path, tmp_proyecto: str) -> None:
    from herramientas.services import AutopilotWorker

    fake = _fake_artifact(tmp_path, tmp_proyecto, "001_arco", "001_cap", "Borrador auto")
    with (
        patch("herramientas.cli.ApplicationService") as mock_app_cls,
        patch.object(AutopilotWorker, "_auditar_tarea", new=AsyncMock(return_value=True)),
    ):
        mock_app = mock_app_cls.return_value
        mock_app.generar_borrador = AsyncMock(return_value=fake)
        codigo = await cli.cmd_autopilot(
            type(
                "Args",
                (),
                {
                    "proyecto": tmp_proyecto,
                    "plan": None,
                    "max_intentos": 1,
                    "max_concurrency": None,
                    "max_global_concurrency": None,
                    "resume": False,
                    "all": False,
                },
            )()
        )
    assert codigo == 0


def test_parse_args_build() -> None:
    args = cli.parse_args(["build", "--proyecto", "ip", "--arco", "001", "--capitulo", "001"])
    assert args.comando == "build"
    assert args.proyecto == "ip"


def test_parse_args_doctor() -> None:
    args = cli.parse_args(["doctor"])
    assert args.comando == "doctor"
    assert args.json is False


def test_parse_args_config() -> None:
    args = cli.parse_args(["config", "--env", "custom.env"])
    assert args.comando == "config"
    assert args.env == "custom.env"


@pytest.mark.asyncio
async def test_build_uses_build_task(tmp_path: Path, tmp_proyecto: str) -> None:
    fake = _fake_artifact(tmp_path, tmp_proyecto, "001_arco", "001_cap", "Borrador CLI")
    captured: list[cli.BuildTask] = []

    async def fake_generar(task: cli.BuildTask) -> FakeArtifact:
        captured.append(task)
        return fake

    with patch.object(cli, "_generar_borrador", side_effect=fake_generar):
        codigo = await cli.cmd_build(
            type(
                "Args",
                (),
                {
                    "proyecto": tmp_proyecto,
                    "arco": "001_arco",
                    "capitulo": "001_cap",
                    "negative_constraint": [],
                    "temperatura": None,
                },
            )()
        )
    assert codigo == 0
    assert len(captured) == 1
    task = captured[0]
    assert isinstance(task, cli.BuildTask)
    assert task.proyecto == tmp_proyecto
    assert task.slugs == ("001_arco", "001_cap")


@pytest.mark.asyncio
async def test_doctor_json_suppresses_table(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from herramientas import doctor as doctor_mod

    resultado = doctor_mod.CheckResult("kimi", "OK", "todo bien")
    with (
        patch.object(doctor_mod, "ejecutar_diagnostico", return_value=([resultado], True)),
        patch.object(doctor_mod, "imprimir_resultados") as mock_print,
    ):
        args = type("Args", (), {"json": True})()
        codigo = await cli.cmd_doctor(args)

    assert codigo == 0
    mock_print.assert_not_called()
    salida = capsys.readouterr().out
    assert '"componente": "kimi"' in salida
    assert '"estado": "OK"' in salida


@pytest.mark.asyncio
async def test_autopilot_requires_project_or_all() -> None:
    args = type(
        "Args",
        (),
        {
            "proyecto": None,
            "plan": None,
            "max_intentos": 1,
            "max_concurrency": None,
            "max_global_concurrency": None,
            "resume": False,
            "all": False,
        },
    )()
    with pytest.raises(SystemExit, match="--proyecto es obligatorio salvo con --all"):
        await cli.cmd_autopilot(args)


@pytest.mark.asyncio
async def test_export_rejects_invalid_format(tmp_path: Path, tmp_proyecto: str) -> None:
    with pytest.raises(SystemExit, match="Formatos invalidos"):
        await cli.cmd_export(
            type(
                "Args",
                (),
                {
                    "proyecto": tmp_proyecto,
                    "titulo": "Test",
                    "autor": "Tester",
                    "formato": "epub,invalido",
                    "descripcion": None,
                    "serie": None,
                    "numero_tomo": None,
                    "editorial": None,
                    "isbn": None,
                    "derechos": None,
                    "fecha_publicacion": None,
                    "skip_validacion": False,
                    "force": False,
                },
            )()
        )


@pytest.mark.asyncio
async def test_config_escribe_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_path = tmp_path / ".env"
    # Simulamos las respuestas del asistente interactivo.
    # Flujo actual: proveedor, multi-agent (n), sqlite-vec (s), canon (s),
    # patch (s), notificaciones (1), instalar global (n).
    inputs = iter(["1", "n", "s", "s", "s", "1", "n"])
    with (
        patch("builtins.input", side_effect=lambda _msg: next(inputs)),
        patch("getpass.getpass", return_value="fake-key"),
        patch.object(cli.setup_assistant, "aplicar_a_entorno") as mock_aplicar,
        patch.object(cli.setup_assistant, "instalar_globalmente", return_value=False),
        patch.object(cli.setup_assistant, "_detectar_api_key_sistema", return_value=""),
    ):
        args = type("Args", (), {"env": str(env_path), "root": str(tmp_path)})()
        codigo = await cli.cmd_config(args)

    assert codigo == 0
    assert env_path.exists()
    contenido = env_path.read_text(encoding="utf-8")
    assert "LLM_PROVIDER=kimi" in contenido
    assert "KIMI_API_KEY=fake-key" in contenido
    mock_aplicar.assert_called_once()


def test_parse_args_build_negative_constraints_and_temperature() -> None:
    args = cli.parse_args(
        [
            "build",
            "--proyecto", "ip",
            "--arco", "001",
            "--capitulo", "001",
            "--negative-constraint", "No flashbacks",
            "--negative-constraint", "No romance",
            "--temperatura", "0.7",
        ]
    )
    assert args.negative_constraint == ["No flashbacks", "No romance"]
    assert args.temperatura == 0.7


@pytest.mark.asyncio
async def test_build_uses_negative_constraints_and_temperature(
    tmp_path: Path, tmp_proyecto: str
) -> None:
    fake = _fake_artifact(tmp_path, tmp_proyecto, "001_arco", "001_cap", "Borrador CLI")
    captured: list[cli.BuildTask] = []

    async def fake_generar(task: cli.BuildTask) -> Any:
        captured.append(task)
        return fake

    with patch.object(cli, "_generar_borrador", side_effect=fake_generar):
        codigo = await cli.cmd_build(
            type(
                "Args",
                (),
                {
                    "proyecto": tmp_proyecto,
                    "arco": "001_arco",
                    "capitulo": "001_cap",
                    "negative_constraint": ["No flashbacks"],
                    "temperatura": 0.7,
                },
            )()
        )
    assert codigo == 0
    assert len(captured) == 1
    assert captured[0].negative_constraints == ["No flashbacks"]
    assert captured[0].temperatura == 0.7


@pytest.mark.asyncio
async def test_export_force_se_pasa_a_pipeline(
    tmp_path: Path, tmp_proyecto: str
) -> None:
    with patch("herramientas.cli.DeliveryPipeline") as mock_pipeline_cls:
        mock_pipeline_cls.return_value.exportar = AsyncMock(
            return_value={
                "epub": {"ok": True, "ruta": tmp_path / "x.epub", "skipped": False},
                "ok": True,
            }
        )
        codigo = await cli.cmd_export(
            type(
                "Args",
                (),
                {
                    "proyecto": tmp_proyecto,
                    "titulo": "Test",
                    "autor": "Tester",
                    "formato": "epub",
                    "descripcion": None,
                    "serie": None,
                    "numero_tomo": None,
                    "editorial": None,
                    "isbn": None,
                    "derechos": None,
                    "fecha_publicacion": None,
                    "skip_validacion": False,
                    "force": True,
                },
            )()
        )
    assert codigo == 0
    mock_pipeline_cls.assert_called_once()
    assert mock_pipeline_cls.call_args.kwargs.get("force") is True
