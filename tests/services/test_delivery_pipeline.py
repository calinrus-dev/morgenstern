"""Tests para el pipeline de entrega end-to-end."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from herramientas.compilador import CompiladorEPUB
from herramientas.services import DeliveryPipeline, DeliveryPipelineError, ManifestManager


@pytest.fixture
def tmp_proyecto(tmp_path: Path) -> str:
    """Crea un proyecto mínimo de prueba y devuelve su slug."""
    slug = "test_delivery"
    cap_dir = tmp_path / "proyectos" / slug / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Capítulo 1\n\nTexto de prueba.", encoding="utf-8")
    return slug


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    from herramientas import config as config_mod
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(config_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(config_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    return DeliveryPipeline(proyecto="demo", titulo="Demo", autor="Tester")


def _configurar_hash_fuentes(mock_audio_cls, mock_video_cls) -> None:
    mock_audio_cls.return_value.hash_fuentes = lambda: "hash_audio"
    mock_video_cls.return_value.hash_fuentes = lambda: "hash_video"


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

        mock_epub_cls.return_value.compilar_con_estado.return_value = (epub_path, False)
        mock_audio_cls.return_value.renderizar.return_value = audio_paths
        mock_video_cls.return_value.renderizar.return_value = video_path
        _configurar_hash_fuentes(mock_audio_cls, mock_video_cls)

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
            descripcion=None,
            serie=None,
            numero_tomo=None,
            editorial=None,
            isbn=None,
            derechos=None,
            fecha_publicacion=None,
            slugs=None,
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

        mock_epub_cls.return_value.compilar_con_estado.side_effect = ValueError("Sin capítulos")
        mock_audio_cls.return_value.renderizar.return_value = audio_paths
        mock_video_cls.return_value.renderizar.return_value = video_path
        _configurar_hash_fuentes(mock_audio_cls, mock_video_cls)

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
        mock_epub_cls.return_value.compilar_con_estado.return_value = (tmp_path / "x.epub", False)
        mock_audio_cls.return_value.renderizar.return_value = []
        mock_video_cls.return_value.renderizar.return_value = tmp_path / "x.mp4"
        _configurar_hash_fuentes(mock_audio_cls, mock_video_cls)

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
        mock_epub_cls.return_value.compilar_con_estado.return_value = (epub_path, False)
        mock_audio_cls.return_value.renderizar.return_value = []
        mock_video_cls.return_value.renderizar.return_value = tmp_path / "x.mp4"
        _configurar_hash_fuentes(mock_audio_cls, mock_video_cls)

        pipeline = DeliveryPipeline(proyecto=tmp_proyecto)
        await pipeline.exportar()

        assert (tmp_path / "proyectos" / tmp_proyecto / "distribucion" / "epub").exists()
        assert (tmp_path / "proyectos" / tmp_proyecto / "distribucion" / "audio").exists()
        assert (tmp_path / "proyectos" / tmp_proyecto / "distribucion" / "video").exists()


@pytest.mark.asyncio
async def test_exportar_ejecuta_todos_los_formatos(pipeline, tmp_path):
    ruta_proyecto = tmp_path / "proyectos" / "demo"
    ruta_proyecto.mkdir(parents=True)
    (ruta_proyecto / "arcos").mkdir()

    ruta_epub = ruta_proyecto / "distribucion" / "epub" / "demo.epub"
    ruta_audio = ruta_proyecto / "distribucion" / "audio" / "demo_001.mp3"
    ruta_video = ruta_proyecto / "distribucion" / "video" / "demo_trailer.mp4"

    with (
        patch("herramientas.services.delivery_pipeline.CompiladorEPUB") as mock_epub,
        patch("herramientas.services.delivery_pipeline.PipelineAudio") as mock_audio,
        patch("herramientas.services.delivery_pipeline.PipelineVideo") as mock_video,
    ):
        mock_epub.return_value.compilar_con_estado.return_value = (ruta_epub, False)
        mock_audio.return_value.renderizar = lambda ruta, manifest_manager=None: [ruta_audio]
        mock_audio.return_value.hash_fuentes = lambda: "hash_audio"
        mock_video.return_value.renderizar = lambda ruta, manifest_manager=None: ruta_video
        mock_video.return_value.hash_fuentes = lambda: "hash_video"

        resultado = await pipeline.exportar(formatos={"epub", "audio", "video"})

    assert resultado["ok"] is True
    assert resultado["epub"]["ok"] is True
    assert resultado["audio"]["ok"] is True
    assert resultado["video"]["ok"] is True


@pytest.mark.asyncio
async def test_exportar_aisla_errores(pipeline, tmp_path):
    ruta_proyecto = tmp_path / "proyectos" / "demo"
    ruta_proyecto.mkdir(parents=True)
    (ruta_proyecto / "arcos").mkdir()

    ruta_epub = ruta_proyecto / "distribucion" / "epub" / "demo.epub"

    with (
        patch("herramientas.services.delivery_pipeline.CompiladorEPUB") as mock_epub,
        patch("herramientas.services.delivery_pipeline.PipelineAudio") as mock_audio,
    ):
        mock_epub.return_value.compilar_con_estado.return_value = (ruta_epub, False)

        def _fallar(*args, **kwargs):
            raise RuntimeError("TTS falló")

        mock_audio.return_value.renderizar = _fallar
        mock_audio.return_value.hash_fuentes = lambda: "hash_audio"

        resultado = await pipeline.exportar(formatos={"epub", "audio"})

    assert resultado["ok"] is False
    assert resultado["epub"]["ok"] is True
    assert resultado["audio"]["ok"] is False
    assert "error" in resultado["audio"]


@pytest.mark.asyncio
async def test_validar_calidad_uses_texto_v_version(pipeline, tmp_path, monkeypatch):
    """La validación de calidad usa la versión más reciente del capítulo."""
    monkeypatch.setenv("MORGENSTERN_USE_CANON_GUARD", "true")
    ruta_proyecto = tmp_path / "proyectos" / "demo"
    cap_dir = ruta_proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto.md").write_text("contenido fallback", encoding="utf-8")
    (cap_dir / "texto_v001.md").write_text("contenido v1", encoding="utf-8")
    (cap_dir / "texto_v002.md").write_text("contenido v2", encoding="utf-8")

    fake_resultado = MagicMock()
    fake_resultado.ok = True
    fake_resultado.fallos = []

    with patch(
        "herramientas.services.delivery_pipeline.preauditar_nivel",
        return_value=fake_resultado,
    ) as mock_preauditar:
        await pipeline._validar_calidad({"epub"})

    mock_preauditar.assert_called_once()
    assert mock_preauditar.call_args.args == (pipeline.proyecto, "001_arco", "001_cap")
    assert mock_preauditar.call_args.kwargs.get("texto") == "contenido v2"


@pytest.mark.asyncio
async def test_exportar_con_slugs_restringe_a_epub(tmp_path: Path, tmp_proyecto: str) -> None:
    """--slugs solo permite exportar EPUB; la capa de servicios lanza error controlado."""
    pipeline = DeliveryPipeline(
        proyecto=tmp_proyecto, slugs=("001_arco", "001_cap")
    )
    with pytest.raises(DeliveryPipelineError, match="--slugs"):
        await pipeline.exportar(formatos={"epub", "audio"})
    # DeliveryPipelineError es una ValueError para consumidores genéricos.
    assert issubclass(DeliveryPipelineError, ValueError)


@pytest.mark.asyncio
async def test_exportar_con_slugs_pasa_slugs_a_compilador(
    tmp_path: Path, tmp_proyecto: str
) -> None:
    """--slugs se propaga al CompiladorEPUB y cambia el nombre de salida."""
    with (
        patch("herramientas.services.delivery_pipeline.CompiladorEPUB") as mock_epub_cls,
        patch("herramientas.services.delivery_pipeline.config.ROOT_DIR", tmp_path),
    ):
        epub_path = (
            tmp_path
            / "proyectos"
            / tmp_proyecto
            / "distribucion"
            / "epub"
            / f"{tmp_proyecto}_001_arco_001_cap.epub"
        )
        mock_epub_cls.return_value.compilar_con_estado.return_value = (epub_path, False)

        pipeline = DeliveryPipeline(
            proyecto=tmp_proyecto,
            slugs=("001_arco", "001_cap"),
        )
        resultado = await pipeline.exportar(formatos={"epub"})

        assert resultado["ok"] is True
        assert resultado["epub"]["ruta"] == epub_path
        _, kwargs = mock_epub_cls.call_args
        assert kwargs["slugs"] == ("001_arco", "001_cap")


@pytest.fixture
def rutas_aisladas(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Aísla paths y config en tmp_path para que el manifiesto persista en disco temporal."""
    from herramientas import config as config_mod
    from herramientas import paths as paths_mod

    monkeypatch.setattr(paths_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(paths_mod, "PROYECTOS_DIR", tmp_path / "proyectos")
    monkeypatch.setattr(config_mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(config_mod, "PROYECTOS_DIR", tmp_path / "proyectos")


def _mockear_pasos_con_salidas_reales(
    mock_audio_cls: MagicMock,
    mock_video_cls: MagicMock,
) -> None:
    """Configura los mocks para que generen archivos reales y hashes estables."""

    def _renderizar_audio(ruta_dir: Path, manifest_manager: object = None) -> list[Path]:
        salida = ruta_dir / "capitulo_001.wav"
        salida.parent.mkdir(parents=True, exist_ok=True)
        salida.write_text("wav", encoding="utf-8")
        return [salida]

    def _renderizar_video(ruta: Path, manifest_manager: object = None) -> Path:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("mp4", encoding="utf-8")
        return ruta

    mock_audio_cls.return_value.renderizar = _renderizar_audio
    mock_video_cls.return_value.renderizar = _renderizar_video
    _configurar_hash_fuentes(mock_audio_cls, mock_video_cls)


@pytest.mark.asyncio
async def test_exportar_skipped_refleja_cache_real(
    tmp_path: Path,
    tmp_proyecto: str,
    rutas_aisladas: None,
) -> None:
    """Primera ejecución skipped=False; segunda con mismas fuentes skipped=True."""
    with (
        patch("herramientas.services.delivery_pipeline.PipelineAudio") as mock_audio_cls,
        patch("herramientas.services.delivery_pipeline.PipelineVideo") as mock_video_cls,
    ):
        _mockear_pasos_con_salidas_reales(mock_audio_cls, mock_video_cls)

        primero = await DeliveryPipeline(proyecto=tmp_proyecto).exportar()
        segundo = await DeliveryPipeline(proyecto=tmp_proyecto).exportar()

    for paso in ("epub", "audio", "video"):
        assert primero[paso]["ok"] is True
        assert primero[paso]["skipped"] is False
        assert segundo[paso]["ok"] is True
        assert segundo[paso]["skipped"] is True


@pytest.mark.asyncio
async def test_exportar_concurrente_persiste_todos_los_hashes(
    tmp_path: Path,
    tmp_proyecto: str,
    rutas_aisladas: None,
) -> None:
    """Los pasos paralelos no se sobrescriben: los tres hashes queden en el manifiesto."""
    with (
        patch("herramientas.services.delivery_pipeline.PipelineAudio") as mock_audio_cls,
        patch("herramientas.services.delivery_pipeline.PipelineVideo") as mock_video_cls,
    ):
        _mockear_pasos_con_salidas_reales(mock_audio_cls, mock_video_cls)

        resultado = await DeliveryPipeline(proyecto=tmp_proyecto).exportar()

    assert resultado["ok"] is True
    manifest = ManifestManager(tmp_proyecto).cargar()
    compilador = CompiladorEPUB(tmp_proyecto, tmp_proyecto, "MORGENSTERN")
    assert manifest.hash_epub == compilador.hash_fuentes()
    assert manifest.hash_audio == "hash_audio"
    assert manifest.hash_video == "hash_video"
    assert manifest.hash_por_nivel


@pytest.mark.asyncio
async def test_entrega_repara_epub_truncado(tmp_proyecto: str) -> None:
    from ebooklib import epub

    async def exportar() -> dict:
        resultado = await DeliveryPipeline(proyecto=tmp_proyecto).exportar(formatos={"epub"})
        assert resultado["ok"], resultado["epub"]
        return resultado["epub"]

    primera = await exportar()
    ruta = primera["ruta"]
    assert primera["skipped"] is False
    ruta.write_bytes(ruta.read_bytes()[:64])

    reparada = await exportar()
    assert reparada["skipped"] is False
    libro = epub.read_epub(str(ruta))
    assert b"Texto de prueba." in libro.get_item_with_id("cap1").get_content()
    assert (await exportar())["skipped"] is True


@pytest.mark.asyncio
async def test_entrega_actualiza_creditos(tmp_proyecto: str, tmp_path: Path) -> None:
    from ebooklib import epub

    proyecto = tmp_path / "proyectos" / tmp_proyecto
    creditos = proyecto / "recursos" / "creditos.md"
    creditos.parent.mkdir()
    for texto in ("Edición original", "Edición revisada"):
        creditos.write_text(texto, encoding="utf-8")
        resultado = await DeliveryPipeline(proyecto=tmp_proyecto).exportar(formatos={"epub"})
        assert resultado["ok"], resultado["epub"]
        assert resultado["epub"]["skipped"] is False
        libro = epub.read_epub(str(resultado["epub"]["ruta"]))
        assert texto.encode() in libro.get_item_with_id("creditos").get_content()
