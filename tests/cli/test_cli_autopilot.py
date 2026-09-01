"""Tests de los nuevos flags del comando autopilot."""

from __future__ import annotations

import pytest

from herramientas import cli


def test_autopilot_cli_parsea_modo_resume():
    args = cli.parse_args(
        ["autopilot", "--proyecto", "demo", "--resume", "--max-concurrency", "3"]
    )
    assert args.comando == "autopilot"
    assert args.proyecto == "demo"
    assert args.resume is True
    assert args.max_concurrency == 3


def test_autopilot_cli_parsea_modo_all():
    args = cli.parse_args(["autopilot", "--all", "--max-global-concurrency", "4"])
    assert args.comando == "autopilot"
    assert args.all is True
    assert args.max_global_concurrency == 4


def test_autopilot_cli_parsea_flag_force():
    args = cli.parse_args(["autopilot", "--proyecto", "demo"])
    assert args.force is False
    args = cli.parse_args(["autopilot", "--proyecto", "demo", "--force"])
    assert args.force is True


def _args_autopilot(**overrides):
    base = {
        "proyecto": "test_ip",
        "plan": None,
        "max_intentos": 1,
        "max_concurrency": None,
        "max_global_concurrency": None,
        "resume": False,
        "all": False,
        "force": False,
    }
    base.update(overrides)
    return type("Args", (), base)()


def _preparar_proyecto(tmp_path, monkeypatch):
    """Crea un proyecto tmp con un nivel con texto y otro sin texto."""
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    ruta = paths_mod.ruta_proyecto("test_ip")
    cap_lleno = ruta / "arcos" / "acto_1" / "capitulos" / "01"
    cap_vacio = ruta / "arcos" / "acto_1" / "capitulos" / "02"
    cap_lleno.mkdir(parents=True)
    cap_vacio.mkdir(parents=True)
    (cap_lleno / "texto_v001.md").write_text("texto producido", encoding="utf-8")
    return "test_ip"


class _FakeWorker:
    """Worker de prueba que captura los kwargs y no ejecuta nada."""

    capturas: dict = {}

    def __init__(self, **kwargs):
        _FakeWorker.capturas = kwargs

    async def run(self):
        return None


@pytest.mark.asyncio
async def test_autopilot_omite_niveles_con_texto(tmp_path, monkeypatch, capsys):
    proyecto = _preparar_proyecto(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "AutopilotWorker", _FakeWorker)

    codigo = await cli._run_autopilot_for_project(proyecto, _args_autopilot())

    assert codigo == 0
    tareas = _FakeWorker.capturas["task_registry"].listar()
    assert [t.slugs for t in tareas] == [("acto_1", "02")]
    assert "1 nivel(es) omitidos" in capsys.readouterr().out


@pytest.mark.asyncio
async def test_autopilot_force_reencola_todos_los_niveles(tmp_path, monkeypatch):
    proyecto = _preparar_proyecto(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "AutopilotWorker", _FakeWorker)

    codigo = await cli._run_autopilot_for_project(proyecto, _args_autopilot(force=True))

    assert codigo == 0
    tareas = _FakeWorker.capturas["task_registry"].listar()
    assert sorted(t.slugs for t in tareas) == [("acto_1", "01"), ("acto_1", "02")]


@pytest.mark.asyncio
async def test_autopilot_all_sin_proyectos(tmp_path, monkeypatch):
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    (tmp_path / "proyectos").mkdir()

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
            "all": True,
        },
    )()
    codigo = await cli.cmd_autopilot(args)
    assert codigo == 0
