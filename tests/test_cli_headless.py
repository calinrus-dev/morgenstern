"""Tests de cobertura para herramientas.cli (CLI headless)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from herramientas import cli as cli_mod


@pytest.fixture
def tmp_proyecto(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(cli_mod.paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(cli_mod.paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    base = tmp_path / "proyectos" / "demo"
    cap_dir = base / "arcos" / "001_arc" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Cap\n\nTexto.", encoding="utf-8")
    return base


@pytest.fixture
def tmp_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Fixture que redirige todo el ROOT_DIR a un path temporal."""
    monkeypatch.setattr(cli_mod.config, "ROOT_DIR", tmp_path)
    monkeypatch.setattr("herramientas.bricks.ROOT_DIR", tmp_path)
    monkeypatch.setattr(cli_mod.paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(cli_mod.paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    return tmp_path


class TestProyectoValido:
    def test_proyecto_valido_existente_devuelve_ruta(self, tmp_proyecto: Path) -> None:
        assert cli_mod._proyecto_valido("demo") == tmp_proyecto

    def test_falla(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(cli_mod.paths_mod, "ROOT_DIR", tmp_path)
        monkeypatch.setattr(cli_mod.paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
        with pytest.raises(SystemExit, match="no encontrado"):
            cli_mod._proyecto_valido("inexistente")

    def test_slug_invalido_rechazado(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Un slug con path traversal se rechaza antes de tocar el filesystem."""
        monkeypatch.setattr(cli_mod.paths_mod, "ROOT_DIR", tmp_path)
        monkeypatch.setattr(cli_mod.paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
        with pytest.raises(SystemExit, match="inválido"):
            cli_mod._proyecto_valido("../otro_dir")


class TestBuild:
    @pytest.mark.asyncio
    async def test_build_ok(self, tmp_proyecto: Path) -> None:
        args = SimpleNamespace(
            proyecto="demo",
            arco="001_arc",
            capitulo="001_cap",
            negative_constraint=[],
            temperatura=None,
        )
        artifact = SimpleNamespace(task_id="t_1")
        with (
            patch(
                "herramientas.cli.ApplicationService.generar_borrador",
                new=AsyncMock(return_value=artifact),
            ),
            patch(
                "herramientas.cli.ArtifactService.aplicar",
                return_value=Path("/tmp/texto_v2.md"),
            ),
        ):
            codigo = await cli_mod.cmd_build(args)
        assert codigo == 0

    @pytest.mark.asyncio
    async def test_build_falta_arco(self, tmp_proyecto: Path) -> None:
        args = SimpleNamespace(proyecto="demo", arco="", capitulo="001_cap")
        with pytest.raises(SystemExit, match="--arco y --capitulo"):
            await cli_mod.cmd_build(args)


class TestExport:
    @pytest.mark.asyncio
    async def test_export_ok(self, tmp_proyecto: Path) -> None:
        args = SimpleNamespace(
            proyecto="demo",
            titulo=None,
            autor="x",
            formato="epub",
            descripcion=None,
            serie=None,
            numero_tomo=None,
            editorial=None,
            isbn=None,
            derechos=None,
            fecha_publicacion=None,
            skip_validacion=True,
            force=False,
        )
        resultado = {"epub": {"ok": True, "ruta": Path("/tmp/libro.epub")}}
        with patch(
            "herramientas.cli.DeliveryPipeline.exportar", new=AsyncMock(return_value=resultado)
        ):
            codigo = await cli_mod.cmd_export(args)
        assert codigo == 0

    @pytest.mark.asyncio
    async def test_export_formato_invalido(self, tmp_proyecto: Path) -> None:
        args = SimpleNamespace(
            proyecto="demo",
            titulo=None,
            autor="x",
            formato="pdf",
            descripcion=None,
            serie=None,
            numero_tomo=None,
            editorial=None,
            isbn=None,
            derechos=None,
            fecha_publicacion=None,
            skip_validacion=True,
        )
        with pytest.raises(SystemExit, match="Formatos invalidos"):
            await cli_mod.cmd_export(args)

    @pytest.mark.asyncio
    async def test_export_falla(self, tmp_proyecto: Path) -> None:
        args = SimpleNamespace(
            proyecto="demo",
            titulo=None,
            autor="x",
            formato="audio",
            descripcion=None,
            serie=None,
            numero_tomo=None,
            editorial=None,
            isbn=None,
            derechos=None,
            fecha_publicacion=None,
            skip_validacion=True,
            force=False,
        )
        resultado = {"audio": {"ok": False, "error": "no hay audio"}}
        with patch(
            "herramientas.cli.DeliveryPipeline.exportar", new=AsyncMock(return_value=resultado)
        ):
            codigo = await cli_mod.cmd_export(args)
        assert codigo == 1


class TestAutopilot:
    @pytest.mark.asyncio
    async def test_autopilot_sin_proyecto_ni_all(self) -> None:
        args = SimpleNamespace(
            proyecto=None,
            all=False,
            plan=None,
            max_intentos=3,
            max_concurrency=None,
            max_global_concurrency=None,
            resume=False,
        )
        with pytest.raises(SystemExit, match="--proyecto es obligatorio"):
            await cli_mod.cmd_autopilot(args)

    @pytest.mark.asyncio
    async def test_autopilot_proyecto_ok(self, tmp_proyecto: Path) -> None:
        args = SimpleNamespace(
            proyecto="demo",
            all=False,
            plan=None,
            max_intentos=3,
            max_concurrency=None,
            max_global_concurrency=None,
            resume=False,
            # --force: el fixture ya tiene texto_v1.md y este test verifica
            # que el worker arranca, no el filtrado de niveles producidos.
            force=True,
        )
        with patch("herramientas.cli.AutopilotWorker.run", new=AsyncMock()) as mock_run:
            codigo = await cli_mod.cmd_autopilot(args)
        assert codigo == 0
        mock_run.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_autopilot_halted(self, tmp_proyecto: Path) -> None:
        from herramientas.services import AutopilotHaltedError

        args = SimpleNamespace(
            proyecto="demo",
            all=False,
            plan=None,
            max_intentos=3,
            max_concurrency=None,
            max_global_concurrency=None,
            resume=False,
            force=True,
        )
        with patch(
            "herramientas.cli.AutopilotWorker.run",
            new=AsyncMock(side_effect=AutopilotHaltedError("stop")),
        ):
            codigo = await cli_mod.cmd_autopilot(args)
        assert codigo == 1

    @pytest.mark.asyncio
    async def test_autopilot_all_sin_proyectos(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cli_mod.paths_mod, "ROOT_DIR", tmp_path)
        monkeypatch.setattr(cli_mod.paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
        (tmp_path / "proyectos").mkdir()
        args = SimpleNamespace(
            proyecto=None,
            all=True,
            plan=None,
            max_intentos=3,
            max_concurrency=None,
            max_global_concurrency=None,
            resume=False,
        )
        codigo = await cli_mod.cmd_autopilot(args)
        assert codigo == 0

    @pytest.mark.asyncio
    async def test_autopilot_all_con_proyecto(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cli_mod.paths_mod, "ROOT_DIR", tmp_path)
        monkeypatch.setattr(cli_mod.paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
        base = tmp_path / "proyectos" / "demo"
        cap_dir = base / "arcos" / "001_arc" / "capitulos" / "001_cap"
        cap_dir.mkdir(parents=True)
        args = SimpleNamespace(
            proyecto=None,
            all=True,
            plan=None,
            max_intentos=3,
            max_concurrency=None,
            max_global_concurrency=None,
            resume=False,
        )
        with (
            patch("herramientas.cli.AutopilotWorker.run", new=AsyncMock()) as mock_run,
            patch(
                "herramientas.cli.TaskRegistry.pendientes_aprobadas",
                return_value=[SimpleNamespace(id="t1")],
            ),
        ):
            codigo = await cli_mod.cmd_autopilot(args)
        assert codigo == 0
        mock_run.assert_awaited_once()


class TestDoctor:
    @pytest.mark.asyncio
    async def test_doctor_json(self, tmp_path: Path) -> None:
        args = SimpleNamespace(json=True)
        with patch(
            "herramientas.cli.doctor_mod.ejecutar_diagnostico",
            new=AsyncMock(return_value=([], True)),
        ):
            codigo = await cli_mod.cmd_doctor(args)
        assert codigo == 0

    @pytest.mark.asyncio
    async def test_doctor_texto(self, tmp_path: Path) -> None:
        args = SimpleNamespace(json=False)
        with (
            patch(
                "herramientas.cli.doctor_mod.ejecutar_diagnostico",
                new=AsyncMock(return_value=([], False)),
            ),
            patch("herramientas.cli.doctor_mod.imprimir_resultados") as mock_imp,
        ):
            codigo = await cli_mod.cmd_doctor(args)
        assert codigo == 1
        mock_imp.assert_called_once()

    @pytest.mark.asyncio
    async def test_doctor_offline_se_propaga_al_diagnostico(self) -> None:
        args = SimpleNamespace(json=True, offline=True)
        with patch(
            "herramientas.cli.doctor_mod.ejecutar_diagnostico",
            new=AsyncMock(return_value=([], True)),
        ) as mock_diagnostico:
            codigo = await cli_mod.cmd_doctor(args)

        assert codigo == 0
        mock_diagnostico.assert_awaited_once_with(comprobar_red=False)


class TestPrueba:
    @pytest.mark.asyncio
    async def test_prueba_ok(self) -> None:
        args = SimpleNamespace()
        with patch(
            "herramientas.services.demo_tester.ejecutar_demo_completo",
            new=AsyncMock(return_value=(True, "ok")),
        ):
            codigo = await cli_mod.cmd_prueba(args)
        assert codigo == 0


class TestConfig:
    @pytest.mark.asyncio
    async def test_config(self, tmp_path: Path) -> None:
        env_path = tmp_path / ".env"
        args = SimpleNamespace(env=str(env_path), root=str(tmp_path))
        with (
            patch(
                "herramientas.cli.setup_assistant.configuracion_interactiva",
                return_value={"LLM_PROVIDER": "mock"},
            ) as mock_cfg,
            patch("herramientas.cli.setup_assistant.aplicar_a_entorno") as mock_app,
        ):
            codigo = await cli_mod.cmd_config(args)
        assert codigo == 0
        mock_cfg.assert_called_once()
        mock_app.assert_called_once()


class TestRestore:
    @pytest.mark.asyncio
    async def test_restore_ok(self, tmp_proyecto: Path) -> None:
        args = SimpleNamespace(proyecto="demo", checkpoint="abc123")
        with patch("herramientas.cli.GitCheckpointService.restaurar") as mock_res:
            codigo = await cli_mod.cmd_restore(args)
        assert codigo == 0
        mock_res.assert_called_once_with("abc123")

    @pytest.mark.asyncio
    async def test_restore_error(self, tmp_proyecto: Path) -> None:
        from herramientas.services import GitCheckpointError

        args = SimpleNamespace(proyecto="demo", checkpoint="abc123")
        with patch(
            "herramientas.cli.GitCheckpointService.restaurar",
            side_effect=GitCheckpointError("fail"),
        ):
            codigo = await cli_mod.cmd_restore(args)
        assert codigo == 1


class TestInit:
    @pytest.mark.asyncio
    async def test_init_crea_proyecto(self, tmp_root: Path) -> None:
        args = SimpleNamespace(
            slug="demo",
            nombre="Demo",
            tipo_obra="manual",
            esquema="manual_tecnico",
            genero=None,
            subgenero=None,
            tono=None,
            estilo=None,
            pov=None,
            voz=None,
            narrador=None,
            publico=None,
            longitud=None,
            objetivo=None,
        )
        codigo = await cli_mod.cmd_init(args)
        assert codigo == 0
        assert (tmp_root / "proyectos" / "demo" / "config_proyecto.md").exists()


class TestCreate:
    @pytest.mark.asyncio
    async def test_create_parte(self, tmp_root: Path) -> None:
        await cli_mod.cmd_init(
            SimpleNamespace(
                slug="demo",
                nombre="Demo",
                tipo_obra="manual",
                esquema="manual_tecnico",
                genero=None,
                subgenero=None,
                tono=None,
                estilo=None,
                pov=None,
                voz=None,
                narrador=None,
                publico=None,
                longitud=None,
                objetivo=None,
            )
        )
        args = SimpleNamespace(
            proyecto="demo",
            tipo="parte",
            slug="001_intro",
            titulo="Introducción",
            padre=[],
            rol=None,
        )
        codigo = await cli_mod.cmd_create(args)
        assert codigo == 0
        assert (tmp_root / "proyectos" / "demo" / "partes" / "001_intro").exists()


class TestStatus:
    @pytest.mark.asyncio
    async def test_status_resumen(self, tmp_root: Path) -> None:
        await cli_mod.cmd_init(
            SimpleNamespace(
                slug="demo",
                nombre="Demo",
                tipo_obra="manual",
                esquema="manual_tecnico",
                genero=None,
                subgenero=None,
                tono=None,
                estilo=None,
                pov=None,
                voz=None,
                narrador=None,
                publico=None,
                longitud=None,
                objetivo=None,
            )
        )
        await cli_mod.cmd_create(
            SimpleNamespace(
                proyecto="demo",
                tipo="parte",
                slug="001_intro",
                titulo="Introducción",
                padre=[],
                rol=None,
            )
        )
        args = SimpleNamespace(proyecto="demo")
        codigo = await cli_mod.cmd_status(args)
        assert codigo == 0


class TestParseArgs:
    def test_parsea_subcomando_build(self) -> None:
        args = cli_mod.parse_args(
            ["build", "--proyecto", "demo", "--arco", "a", "--capitulo", "c"]
        )
        assert args.comando == "build"
        assert args.proyecto == "demo"

    def test_parsea_subcomando_export(self) -> None:
        args = cli_mod.parse_args(["export", "--proyecto", "demo"])
        assert args.comando == "export"

    def test_parsea_subcomando_autopilot(self) -> None:
        args = cli_mod.parse_args(["autopilot", "--proyecto", "demo"])
        assert args.comando == "autopilot"

    def test_parsea_subcomando_init(self) -> None:
        args = cli_mod.parse_args(
            ["init", "--slug", "demo", "--nombre", "Demo", "--tipo-obra", "novela"]
        )
        assert args.comando == "init"

    def test_parsea_subcomando_create(self) -> None:
        args = cli_mod.parse_args(
            [
                "create",
                "--proyecto",
                "demo",
                "--tipo",
                "parte",
                "--slug",
                "intro",
                "--titulo",
                "Intro",
            ]
        )
        assert args.comando == "create"

    def test_parsea_subcomando_status(self) -> None:
        args = cli_mod.parse_args(["status", "--proyecto", "demo"])
        assert args.comando == "status"


class TestMain:
    @pytest.mark.asyncio
    async def test_main_async(self, tmp_proyecto: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(cli_mod.config, "configurar_logging", lambda: None)
        with patch(
            "herramientas.cli.doctor_mod.ejecutar_diagnostico",
            new=AsyncMock(return_value=([], True)),
        ):
            codigo = await cli_mod.main_async(["doctor"])
        assert codigo == 0
