"""Tests para el pipeline de entrega end-to-end."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from herramientas.services.delivery_pipeline import DeliveryPipeline


@pytest.fixture
def tmp_proyecto(tmp_path: Path) -> str:
    """Crea un proyecto mínimo de prueba y devuelve su slug."""
    slug = "test_delivery"
    cap_dir = tmp_path / "proyectos" / slug / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Capítulo 1\n\nTexto de prueba.", encoding="utf-8")
    return slug


@pytest.mark.asyncio
async def test_exportar_exitoso(tmp_path: Path, tmp_proyecto: str) -> None:
    """Una exportación completa registra las tres rutas generadas."""
    with (
        patch("herramientas.services.delivery_pipeline.CompiladorEPUB") as mock_epub_cls,
        patch("herramientas.services.delivery_pipeline.PipelineAudio") as mock_audio_cls,
        patch("herramientas.services.delivery_pipeline.PipelineVideo") as mock_video_cls,
        patch("herramientas.services.delivery_pipeline.config.ROOT_DIR", tmp_path),
    ):
        epub_path = (
            tmp_path / "proyectos" / tmp_proyecto / "distribucion" / "epub" / f"{tmp_proyecto}.epub"
        )
        audio_paths = [
            tmp_path / "proyectos" / tmp_proyecto / "distribucion" / "audio" / "capitulo_001.wav"
        ]
        video_path = (
            tmp_path
            / "proyectos"
            / tmp_proyecto
            / "distribucion"
            / "video"
            / f"{tmp_proyecto}_trailer.mp4"
        )

        mock_epub_cls.return_value.compilar.return_value = epub_path
        mock_audio_cls.return_value.renderizar.return_value = audio_paths
        mock_video_cls.return_value.renderizar.return_value = video_path

        pipeline = DeliveryPipeline(proyecto=tmp_proyecto, titulo="Obra de prueba", autor="Test")
        resultado = await pipeline.exportar()

        assert resultado["proyecto"] == tmp_proyecto
        assert resultado["ok"] is True
        assert resultado["epub"]["ok"] is True
        assert resultado["epub"]["ruta"] == epub_path
        assert resultado["audio"]["ok"] is True
        assert resultado["audio"]["rutas"] == audio_paths
        assert resultado["video"]["ok"] is True
        assert resultado["video"]["ruta"] == video_path

        mock_epub_cls.assert_called_once_with(
            proyecto=tmp_proyecto,
            titulo="Obra de prueba",
            autor="Test",
        )
        mock_audio_cls.assert_called_once_with(proyecto=tmp_proyecto)
        mock_video_cls.assert_called_once_with(proyecto=tmp_proyecto)


@pytest.mark.asyncio
async def test_exportar_continua_aunque_falle_un_paso(tmp_path: Path, tmp_proyecto: str) -> None:
    """Si un paso falla, el pipeline continúa y reporta el error."""
    with (
        patch("herramientas.services.delivery_pipeline.CompiladorEPUB") as mock_epub_cls,
        patch("herramientas.services.delivery_pipeline.PipelineAudio") as mock_audio_cls,
        patch("herramientas.services.delivery_pipeline.PipelineVideo") as mock_video_cls,
        patch("herramientas.services.delivery_pipeline.config.ROOT_DIR", tmp_path),
    ):
        audio_paths = [
            tmp_path / "proyectos" / tmp_proyecto / "distribucion" / "audio" / "capitulo_001.wav"
        ]
        video_path = (
            tmp_path
            / "proyectos"
            / tmp_proyecto
            / "distribucion"
            / "video"
            / f"{tmp_proyecto}_trailer.mp4"
        )

        mock_epub_cls.return_value.compilar.side_effect = ValueError("Sin capítulos")
        mock_audio_cls.return_value.renderizar.return_value = audio_paths
        mock_video_cls.return_value.renderizar.return_value = video_path

        pipeline = DeliveryPipeline(proyecto=tmp_proyecto)
        resultado = await pipeline.exportar()

        assert resultado["ok"] is False
        assert resultado["epub"]["ok"] is False
        assert "ValueError" in resultado["epub"]["error"]
        assert resultado["audio"]["ok"] is True
        assert resultado["video"]["ok"] is True

        mock_audio_cls.return_value.renderizar.assert_called_once()
        mock_video_cls.return_value.renderizar.assert_called_once()


@pytest.mark.asyncio
async def test_exportar_titulo_por_defecto_igual_a_proyecto(
    tmp_path: Path,
    tmp_proyecto: str,
) -> None:
    """Si no se indica título, se usa el slug del proyecto."""
    with (
        patch("herramientas.services.delivery_pipeline.CompiladorEPUB") as mock_epub_cls,
        patch("herramientas.services.delivery_pipeline.PipelineAudio") as mock_audio_cls,
        patch("herramientas.services.delivery_pipeline.PipelineVideo") as mock_video_cls,
        patch("herramientas.services.delivery_pipeline.config.ROOT_DIR", tmp_path),
    ):
        mock_epub_cls.return_value.compilar.return_value = tmp_path / "x.epub"
        mock_audio_cls.return_value.renderizar.return_value = []
        mock_video_cls.return_value.renderizar.return_value = tmp_path / "x.mp4"

        pipeline = DeliveryPipeline(proyecto=tmp_proyecto)
        await pipeline.exportar()

        _, kwargs = mock_epub_cls.call_args
        assert kwargs["titulo"] == tmp_proyecto


@pytest.mark.asyncio
async def test_exportar_crea_directorios_distribucion(tmp_path: Path, tmp_proyecto: str) -> None:
    """El pipeline crea los directorios de distribución si no existen."""
    with (
        patch("herramientas.services.delivery_pipeline.CompiladorEPUB") as mock_epub_cls,
        patch("herramientas.services.delivery_pipeline.PipelineAudio") as mock_audio_cls,
        patch("herramientas.services.delivery_pipeline.PipelineVideo") as mock_video_cls,
        patch("herramientas.services.delivery_pipeline.config.ROOT_DIR", tmp_path),
    ):
        epub_path = (
            tmp_path / "proyectos" / tmp_proyecto / "distribucion" / "epub" / f"{tmp_proyecto}.epub"
        )
        mock_epub_cls.return_value.compilar.return_value = epub_path
        mock_audio_cls.return_value.renderizar.return_value = []
        mock_video_cls.return_value.renderizar.return_value = tmp_path / "x.mp4"

        pipeline = DeliveryPipeline(proyecto=tmp_proyecto)
        await pipeline.exportar()

        assert (tmp_path / "proyectos" / tmp_proyecto / "distribucion" / "epub").exists()
        assert (tmp_path / "proyectos" / tmp_proyecto / "distribucion" / "audio").exists()
        assert (tmp_path / "proyectos" / tmp_proyecto / "distribucion" / "video").exists()
