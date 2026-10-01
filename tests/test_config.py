"""Tests para herramientas.config."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from herramientas import config as config_mod


class TestResolverRutaBinario:
    def test_prioridad_variable_entorno(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        ruta = tmp_path / "ffmpeg_custom.exe"
        ruta.write_text("")
        monkeypatch.setenv("FFMPEG_PATH", str(ruta))
        assert config_mod._resolver_ruta_binario("ffmpeg") == ruta

    def test_binario_empaquetado(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        monkeypatch.delenv("FFMPEG_PATH", raising=False)
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        ruta = bin_dir / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
        ruta.write_text("")
        monkeypatch.setattr(config_mod, "ROOT_DIR", tmp_path)
        assert config_mod._resolver_ruta_binario("ffmpeg") == ruta

    def test_fallback_path(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        # Sin env ni binario empaquetado, devuelve Path(nombre) si no está en PATH.
        monkeypatch.delenv("FFMPEG_PATH", raising=False)
        monkeypatch.setattr(config_mod, "ROOT_DIR", tmp_path)
        assert config_mod._resolver_ruta_binario("ffmpeg_que_no_existe") == Path(
            "ffmpeg_que_no_existe"
        )


class TestGetters:
    def test_get_llm_provider_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("LLM_PROVIDER", raising=False)
        assert config_mod.get_llm_provider() == "mock"

    def test_get_llm_provider_custom(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LLM_PROVIDER", "kimi")
        assert config_mod.get_llm_provider() == "kimi"

    def test_get_llm_model_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("LLM_MODEL", raising=False)
        assert config_mod.get_llm_model() == "kimi-k1-256k"

    def test_get_embedding_provider_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)
        assert config_mod.get_embedding_provider() is None


class TestConfigurarLogging:
    def test_configurar_logging_texto(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(config_mod, "LOG_DIR", tmp_path)
        monkeypatch.setattr(config_mod, "LOG_FORMAT", "text")
        log_file = tmp_path / "test.log"
        config_mod.configurar_logging(level="DEBUG", log_file=log_file)
        root = logging.getLogger()
        assert root.level == logging.DEBUG
        root.handlers.clear()

    def test_configurar_logging_json(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        monkeypatch.setattr(config_mod, "LOG_DIR", tmp_path)
        monkeypatch.setattr(config_mod, "LOG_FORMAT", "json")
        log_file = tmp_path / "test_json.log"
        with patch("herramientas.services.JsonFormatter") as mock_fmt:
            mock_fmt.return_value = logging.Formatter("%(message)s")
            config_mod.configurar_logging(level="INFO", log_file=log_file)
        mock_fmt.assert_called_once()
        root = logging.getLogger()
        root.handlers.clear()
