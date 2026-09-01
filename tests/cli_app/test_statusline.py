"""Tests de cobertura para herramientas.cli_app.statusline."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from herramientas.cli_app.statusline import (
    _format_context_text,
    _format_git_text,
    _format_mode_badge,
    _format_tokens,
    _git_status,
    _GitStatusCache,
    _left_section,
    _right_section,
    _safe_cwd,
    build_statusline,
)
from herramientas.services import FlightMode


class TestSafeCwd:
    def test_corto(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(Path, "cwd", classmethod(lambda cls: Path("/tmp/foo")))
        assert "foo" in _safe_cwd()

    def test_desde_home(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
        sub = tmp_path / "bar"
        sub.mkdir()
        monkeypatch.setattr(Path, "cwd", classmethod(lambda cls: sub))
        assert _safe_cwd().startswith("~/")

    def test_largo(self, monkeypatch: pytest.MonkeyPatch) -> None:
        largo = Path("/tmp") / ("x" * 100)
        monkeypatch.setattr(Path, "cwd", classmethod(lambda cls: largo))
        assert _safe_cwd().startswith("...")


class TestGitStatus:
    def test_git_status_parsea_rama_y_cambios(self) -> None:
        with patch("herramientas.cli_app.statusline.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(
                returncode=0,
                stdout="## main\nA  file.txt\n D other.txt\n?? new.txt\n",
            )
            branch, added, deleted = _git_status()
        assert branch == "main"
        assert added == 2
        assert deleted == 1

    def test_linea_vacia(self) -> None:
        with patch("herramientas.cli_app.statusline.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(
                returncode=0,
                stdout="## main\n\nA  file.txt\n",
            )
            branch, added, deleted = _git_status()
        assert branch == "main"

    def test_error(self) -> None:
        with patch(
            "herramientas.cli_app.statusline.subprocess.run",
            side_effect=RuntimeError("no git"),
        ):
            branch, added, deleted = _git_status()
        assert branch is None

    def test_returncode_no_cero(self) -> None:
        with patch("herramientas.cli_app.statusline.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(returncode=1, stdout="")
            branch, added, deleted = _git_status()
        assert branch is None


class TestGitStatusCache:
    def test_ttl_evita_subprocess_repetidos(self) -> None:
        """Llamadas repetidas dentro del TTL no lanzan subprocess adicionales."""
        cache = _GitStatusCache(ttl=60.0)
        with patch("herramientas.cli_app.statusline.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(returncode=0, stdout="## main\n")
            primero = cache.obtener()
            for _ in range(10):
                assert cache.obtener() == primero
        assert mock_run.call_count == 1
        assert primero == ("main", 0, 0)

    def test_ttl_expirado_relance_subprocess(self) -> None:
        cache = _GitStatusCache(ttl=0.0)
        with patch("herramientas.cli_app.statusline.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(returncode=0, stdout="## main\n")
            cache.obtener()
            cache.obtener()
        assert mock_run.call_count == 2

    def test_cache_por_directorio(self) -> None:
        cache = _GitStatusCache(ttl=60.0)
        with patch("herramientas.cli_app.statusline.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(returncode=0, stdout="## main\n")
            cache.obtener(Path("/tmp/a"))
            cache.obtener(Path("/tmp/b"))
            cache.obtener(Path("/tmp/a"))
        assert mock_run.call_count == 2

    @pytest.mark.asyncio
    async def test_con_loop_no_bloquea_y_refresca_en_background(self) -> None:
        """Con loop activo el render devuelve lo cacheado sin subprocess síncrono."""
        cache = _GitStatusCache(ttl=60.0)
        with patch("herramientas.cli_app.statusline.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(returncode=0, stdout="## main\nA  f.txt\n")
            primero = cache.obtener()
            assert primero == (None, 0, 0)
            assert mock_run.call_count == 0
            await asyncio.sleep(0.1)
            segundo = cache.obtener()
        assert segundo == ("main", 1, 0)
        assert mock_run.call_count == 1

    @pytest.mark.asyncio
    async def test_con_loop_llamadas_repetidas_no_lanzan_mas_subprocess(self) -> None:
        cache = _GitStatusCache(ttl=60.0)
        with patch("herramientas.cli_app.statusline.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(returncode=0, stdout="## dev\n")
            for _ in range(10):
                cache.obtener()
            await asyncio.sleep(0.1)
            for _ in range(10):
                cache.obtener()
        assert mock_run.call_count == 1

    @pytest.mark.asyncio
    async def test_tarea_background_referenciada_hasta_completar(self) -> None:
        """La tarea de refresco se guarda en un set para que el GC no la cancele."""
        cache = _GitStatusCache(ttl=60.0)
        with patch("herramientas.cli_app.statusline.subprocess.run") as mock_run:
            mock_run.return_value = SimpleNamespace(returncode=0, stdout="## main\n")
            cache.obtener()
            assert len(cache._tareas) == 1
            await asyncio.gather(*cache._tareas)
            await asyncio.sleep(0)
        assert len(cache._tareas) == 0


class TestFormatTokens:
    def test_millones(self) -> None:
        assert _format_tokens(1_500_000) == "1.5M"

    def test_miles(self) -> None:
        assert _format_tokens(2500) == "2k"

    def test_bajo(self) -> None:
        assert _format_tokens(500) == "500"


class TestFormatModeBadge:
    def test_manual(self) -> None:
        html = _format_mode_badge(FlightMode.MANUAL)
        assert "MANUAL" in str(html)

    def test_halted(self) -> None:
        html = _format_mode_badge(FlightMode.AUTO_HALTED)
        assert "HALTED" in str(html)


class TestFormatGitText:
    def test_sin_repo(self) -> None:
        html = _format_git_text(None, 0, 0)
        assert "no git" in str(html)

    def test_con_cambios(self) -> None:
        html = _format_git_text("main", 3, 1)
        text = str(html)
        assert "main" in text
        assert "+3" in text
        assert "-1" in text


class TestFormatContextText:
    def test_normal(self) -> None:
        session = SimpleNamespace(
            context_shield=SimpleNamespace(tokens_usados=lambda _h: 1500, umbral=100_000),
            chat_history=[],
        )
        html = _format_context_text(session)
        assert "ctx" in str(html)
        assert "2k" in str(html)

    def test_umbral_superado(self) -> None:
        session = SimpleNamespace(
            context_shield=SimpleNamespace(tokens_usados=lambda _h: 90_000, umbral=100_000),
            chat_history=[],
        )
        html = _format_context_text(session)
        assert "ctx" in str(html)


class TestSections:
    def test_left_con_cliente(self) -> None:
        session = SimpleNamespace(
            state_machine=SimpleNamespace(modo=FlightMode.MANUAL),
            llm_client=SimpleNamespace(proveedor="mock", model="m"),
        )
        html = _left_section(session)
        assert "MANUAL" in str(html)
        assert "mock/m" in str(html)

    def test_left_sin_cliente(self) -> None:
        session = SimpleNamespace(
            state_machine=SimpleNamespace(modo=FlightMode.MANUAL),
            llm_client=None,
        )
        html = _left_section(session)
        assert "no model" in str(html)

    def test_right_con_proyecto(self) -> None:
        session = SimpleNamespace(
            active_project="demo",
            context_shield=None,
            chat_history=[],
        )
        html = _right_section(session)
        assert "R·E·A·P·L·V" in str(html)

    def test_build_statusline_devuelve_vsplit(self) -> None:
        session = SimpleNamespace(
            state_machine=SimpleNamespace(modo=FlightMode.MANUAL),
            llm_client=None,
            active_project=None,
            context_shield=None,
            chat_history=[],
        )
        container = build_statusline(session)
        assert container is not None
