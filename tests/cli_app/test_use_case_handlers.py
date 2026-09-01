"""Tests de comportamiento para los casos de uso del CLI."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from herramientas.cli_app.use_cases import (
    UseCaseCallbacks,
    _extraer_scope,
    _tarea_con_progreso,
    auditar_capitulo,
    compilar_proyecto,
    ejecutar_autopilot,
    ejecutar_autopilot_plan,
    exportar_arco,
    exportar_capitulo,
    exportar_entregables,
    exportar_obra,
    inyectar_cambios,
    redactar_capitulo,
    renderizar_audio,
    renderizar_video,
    validar_capitulo,
)
from herramientas.services import Artifact, ValidationResult


@pytest.fixture
def session() -> SimpleNamespace:
    nodo = SimpleNamespace(proyecto="demo", arco="001_arc", capitulo="001_cap")
    return SimpleNamespace(
        active_node=nodo,
        active_project="demo",
        llm_client=SimpleNamespace(proveedor="mock", model="mock"),
        state_machine=SimpleNamespace(
            modo=SimpleNamespace(name="MANUAL"),
            transicionar=lambda _m: None,
            es=lambda _m: False,
            mutar_a_auto_halted=lambda _msg: None,
        ),
        task_registry=SimpleNamespace(
            listar=lambda: [],
            limpiar=lambda: None,
            agregar=lambda *_args, **_kwargs: SimpleNamespace(
                id="t_1", arco="001_arc", capitulo="001_cap"
            ),
            aprobar=lambda _tid: None,
            pendientes_aprobadas=lambda: [],
        ),
    )


@pytest.fixture
def callbacks() -> UseCaseCallbacks:
    return UseCaseCallbacks(
        log=MagicMock(),
        phase=MagicMock(),
        ok=MagicMock(),
        fail=MagicMock(),
    )


@pytest.fixture
def spinner_factory() -> MagicMock:
    spinner = MagicMock()
    spinner.start = MagicMock()
    spinner.stop = AsyncMock()
    return MagicMock(return_value=spinner)


class TestHelpers:
    def test_extraer_scope_ok(self, session: SimpleNamespace) -> None:
        assert _extraer_scope(session) == ("demo", "001_arc", "001_cap")

    def test_extraer_scope_falta_nodo(self) -> None:
        with pytest.raises(ValueError, match="capítulo activo"):
            _extraer_scope(SimpleNamespace(active_node=None))

    @pytest.mark.asyncio
    async def test_tarea_con_progreso_ok(self, callbacks: UseCaseCallbacks) -> None:
        spinner_factory = MagicMock()
        spinner = MagicMock()
        spinner.start = MagicMock()
        spinner.stop = AsyncMock()
        spinner_factory.return_value = spinner
        resultado = await _tarea_con_progreso(
            AsyncMock(return_value="ok")(), callbacks, spinner_factory
        )
        assert resultado == "ok"
        spinner.start.assert_called_once()
        spinner.stop.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_tarea_con_progreso_error(self, callbacks: UseCaseCallbacks) -> None:
        spinner_factory = MagicMock()
        spinner = MagicMock()
        spinner.start = MagicMock()
        spinner.stop = AsyncMock()
        spinner_factory.return_value = spinner
        with pytest.raises(RuntimeError):
            await _tarea_con_progreso(
                AsyncMock(side_effect=RuntimeError("boom"))(),
                callbacks,
                spinner_factory,
            )
        callbacks.fail.assert_called_once()
        spinner.stop.assert_awaited_once()


class TestCapitulo:
    @pytest.mark.asyncio
    async def test_redactar_capitulo(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.generar_borrador",
            AsyncMock(
                return_value=Artifact(
                    task_id="t_123",
                    proyecto="demo",
                    slugs=("001_arc", "001_cap"),
                    tipo="redaccion",
                    ruta_staging=Path("x"),
                    ruta_diff=None,
                    ruta_meta=Path("x"),
                )
            ),
        ):
            await redactar_capitulo(session, callbacks, spinner_factory)
        callbacks.ok.assert_called_once()

    @pytest.mark.asyncio
    async def test_auditar_capitulo(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.auditar_capitulo",
            AsyncMock(return_value="## Informe"),
        ):
            texto = await auditar_capitulo(session, callbacks, spinner_factory)
        assert "## Informe" in texto
        callbacks.ok.assert_called_once()

    @pytest.mark.asyncio
    async def test_validar_capitulo_ok(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.validar_capitulo",
            return_value=ValidationResult(ok=True, fallos=[]),
        ):
            ok = await validar_capitulo(session, callbacks, spinner_factory)
        assert ok is True
        callbacks.ok.assert_called_once()

    @pytest.mark.asyncio
    async def test_validar_capitulo_fallos(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.validar_capitulo",
            return_value=ValidationResult(ok=False, fallos=["f1"]),
        ):
            ok = await validar_capitulo(session, callbacks, spinner_factory)
        assert ok is False
        callbacks.fail.assert_called()

    @pytest.mark.asyncio
    async def test_inyectar_cambios(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.reescribir_capitulo",
            AsyncMock(return_value=Path("/tmp/cap.md")),
        ):
            ruta = await inyectar_cambios(
                session, callbacks, spinner_factory, feedback="más acción"
            )
        assert ruta == Path("/tmp/cap.md")
        callbacks.ok.assert_called_once()


class TestProyecto:
    @pytest.mark.asyncio
    async def test_compilar_proyecto(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.compilar",
            return_value=Path("/tmp/libro.epub"),
        ):
            ruta = await compilar_proyecto(session, callbacks, spinner_factory)
        assert ruta.name == "libro.epub"
        callbacks.ok.assert_called_once()

    @pytest.mark.asyncio
    async def test_renderizar_audio(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.renderizar_audio",
            AsyncMock(return_value=[Path("/tmp/audio.wav")]),
        ):
            salida = await renderizar_audio(session, callbacks, spinner_factory)
        assert "audio.wav" in salida
        callbacks.ok.assert_called_once()

    @pytest.mark.asyncio
    async def test_renderizar_audio_vacio(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.renderizar_audio",
            AsyncMock(return_value=[]),
        ):
            salida = await renderizar_audio(session, callbacks, spinner_factory)
        assert "renderizado correctamente" in salida

    @pytest.mark.asyncio
    async def test_renderizar_video(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.renderizar_video",
            AsyncMock(return_value=Path("/tmp/video.mp4")),
        ):
            salida = await renderizar_video(session, callbacks, spinner_factory)
        assert "video.mp4" in salida
        callbacks.ok.assert_called_once()

    @pytest.mark.asyncio
    async def test_exportar_entregables_ok(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        resultado = {
            "epub": {"ok": True, "ruta": Path("/tmp/libro.epub")},
            "audio": {"ok": True, "rutas": [Path("/tmp/a.wav")]},
            "video": {"ok": True, "ruta": Path("/tmp/v.mp4")},
        }
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.exportar_entregables",
            AsyncMock(return_value=resultado),
        ):
            res = await exportar_entregables(session, callbacks, spinner_factory)
        assert res == resultado
        assert callbacks.ok.call_count == 3

    @pytest.mark.asyncio
    async def test_exportar_entregables_fallos(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        resultado = {
            "epub": {"ok": False, "error": "sin capítulos"},
            "audio": {"ok": False, "error": "no audio"},
            "video": {"ok": False, "error": "no video"},
        }
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.exportar_entregables",
            AsyncMock(return_value=resultado),
        ):
            await exportar_entregables(session, callbacks, spinner_factory)
        assert callbacks.fail.call_count == 3


class TestExportar:
    @pytest.mark.asyncio
    async def test_exportar_capitulo_markdown(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.exportar_markdown",
            return_value=Path("/tmp/cap.md"),
        ):
            ruta = await exportar_capitulo(session, callbacks, spinner_factory, formato="md")
        assert ruta.name == "cap.md"
        callbacks.ok.assert_called_once()

    @pytest.mark.asyncio
    async def test_exportar_capitulo_epub(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.compilar",
            return_value=Path("/tmp/cap.epub"),
        ):
            ruta = await exportar_capitulo(session, callbacks, spinner_factory, formato="epub")
        assert ruta.name == "cap.epub"

    @pytest.mark.asyncio
    async def test_exportar_arco_markdown(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.exportar_markdown",
            return_value=Path("/tmp/arco.md"),
        ):
            ruta = await exportar_arco(session, callbacks, spinner_factory, formato="markdown")
        assert ruta.name == "arco.md"

    @pytest.mark.asyncio
    async def test_exportar_arco_epub(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.compilar",
            return_value=Path("/tmp/arco.epub"),
        ):
            ruta = await exportar_arco(session, callbacks, spinner_factory, formato="epub")
        assert ruta.name == "arco.epub"

    @pytest.mark.asyncio
    async def test_exportar_arco_sin_arco(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        session.active_node = SimpleNamespace(proyecto="demo", arco=None, capitulo=None)
        with pytest.raises(ValueError, match="arco activo"):
            await exportar_arco(session, callbacks, spinner_factory, formato="epub")

    @pytest.mark.asyncio
    async def test_exportar_obra_markdown(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.exportar_markdown",
            return_value=Path("/tmp/obra.md"),
        ):
            ruta = await exportar_obra(session, callbacks, spinner_factory, formato="md")
        assert ruta.name == "obra.md"

    @pytest.mark.asyncio
    async def test_exportar_obra_epub(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.ApplicationService.compilar",
            return_value=Path("/tmp/obra.epub"),
        ):
            ruta = await exportar_obra(session, callbacks, spinner_factory, formato="epub")
        assert ruta.name == "obra.epub"

    @pytest.mark.asyncio
    async def test_exportar_obra_sin_proyecto(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        session.active_project = None
        with pytest.raises(ValueError, match="proyecto activo"):
            await exportar_obra(session, callbacks, spinner_factory, formato="epub")


class TestAutopilot:
    @pytest.mark.asyncio
    async def test_ejecutar_autopilot_plan(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with (
            patch(
                "herramientas.cli_app.use_cases.AutopilotWorker.run", new=AsyncMock()
            ) as mock_run,
            patch(
                "herramientas.cli_app.use_cases.ApplicationService.generar_borrador",
                AsyncMock(
                    return_value=Artifact(
                        task_id="t_1",
                        proyecto="demo",
                        slugs=("001_arc", "001_cap"),
                        tipo="redaccion",
                        ruta_staging=Path("x"),
                        ruta_diff=None,
                        ruta_meta=Path("x"),
                    )
                ),
            ),
        ):
            await ejecutar_autopilot_plan(
                session,
                callbacks,
                spinner_factory,
                plan=[{"arco": "001_arc", "capitulo": "001_cap", "descripcion": "escribir"}],
                objetivo="producir",
            )
        mock_run.assert_awaited_once()
        callbacks.log.assert_called_once()

    @pytest.mark.asyncio
    async def test_ejecutar_autopilot(
        self, session: SimpleNamespace, callbacks: UseCaseCallbacks, spinner_factory: MagicMock
    ) -> None:
        with patch(
            "herramientas.cli_app.use_cases.AutopilotWorker.run", new=AsyncMock()
        ) as mock_run:
            await ejecutar_autopilot(session, callbacks, spinner_factory)
        mock_run.assert_awaited_once()
