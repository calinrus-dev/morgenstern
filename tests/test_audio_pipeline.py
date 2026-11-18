"""Tests para funciones puras del pipeline de audio."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock, patch

import pytest

from herramientas import audio_pipeline as ap


def test_normalizar_nombre_personaje():
    assert ap._normalizar_nombre_personaje("001_vlad_tepes") == "vlad tepes"
    assert ap._normalizar_nombre_personaje("maria") == "maria"


def test_inferir_genero():
    assert ap._inferir_genero("Género: masculino") == "masculino"
    assert ap._inferir_genero("Es una mujer valiente") == "femenino"
    assert ap._inferir_genero("Identidad: no binario") == "neutro"
    assert ap._inferir_genero("Texto sin género") is None


def test_inferir_rol():
    assert ap._inferir_rol("Rol: antagonista") == "antagonista"
    assert ap._inferir_rol("Es el protagonista") == "protagonista"
    assert ap._inferir_rol("Personaje secundario") == "secundario"
    assert ap._inferir_rol("Extra") is None


def test_inferir_voz_personaje(tmp_path):
    ficha = tmp_path / "ficha.md"
    ficha.write_text("# Vlad\n\nGénero: masculino\nRol: protagonista", encoding="utf-8")
    assert ap._inferir_voz_personaje(ficha) == "em_alex"


def test_limpiar_texto():
    md = "# Título\n\nEste es **un** texto.\n\n- item 1\n- item 2"
    limpio = ap._limpiar_texto(md)
    assert "Título" in limpio
    assert "#" not in limpio
    assert "**" not in limpio


def test_detectar_personaje_dialogo():
    mapa = {"vlad": "em_alex", "maria": "ef_dora"}
    assert ap._detectar_personaje_dialogo("—Hola—dijo Vlad.", mapa) == "em_alex"
    assert ap._detectar_personaje_dialogo("—Hola—dijo Maria.", mapa) == "ef_dora"
    assert ap._detectar_personaje_dialogo("—Hola.", mapa) is None


def test_construir_segmentos_multivoz():
    texto = "Narrador habla.\n—Hola—dijo Vlad.\n—Adiós—dijo Maria.\nNarrador continúa."
    mapa = {"vlad": "em_alex", "maria": "ef_dora"}
    segmentos = ap._construir_segmentos_multivoz(texto, mapa, "ef_dora")
    assert len(segmentos) >= 3
    assert segmentos[0]["voz"] == "ef_dora"


def test_partir_por_palabras():
    partes = ap.KokoroTTS._partir_por_palabras("uno dos tres cuatro cinco", 10)
    assert all(len(p) <= 10 for p in partes)
    assert " ".join(partes) == "uno dos tres cuatro cinco"


@pytest.fixture
def kokoro_local(monkeypatch):
    kokoro = SimpleNamespace()
    ort = SimpleNamespace(SessionOptions=SimpleNamespace, InferenceSession=Mock())
    monkeypatch.setitem(sys.modules, "kokoro_onnx", kokoro)
    monkeypatch.setitem(sys.modules, "onnxruntime", ort)
    monkeypatch.setattr(ap.KokoroTTS, "_descargar_modelos_si_faltan", lambda self: None)
    return kokoro, ort


def test_kokoro_desde_sesion_respeta_proveedores_e_hilos(tmp_path, monkeypatch, kokoro_local):
    paquete, ort = kokoro_local

    class KokoroConSesion:
        def __init__(self, modelo, voces):
            pytest.fail("Se esperaba from_session")

        from_session = Mock()

    paquete.Kokoro = KokoroConSesion
    proveedores = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    monkeypatch.setitem(
        sys.modules, "kokoro_onnx.session", SimpleNamespace(resolve_providers=lambda: proveedores)
    )
    motor = ap.KokoroTTS(tmp_path)
    opciones = ort.InferenceSession.call_args.kwargs["sess_options"]
    assert opciones.intra_op_num_threads == ap.ONNX_INTRA_OP_THREADS
    assert opciones.inter_op_num_threads == ap.ONNX_INTER_OP_THREADS
    ort.InferenceSession.assert_called_once_with(
        str(tmp_path / ap.KOKORO_MODEL_FILENAME), sess_options=opciones, providers=proveedores
    )
    KokoroConSesion.from_session.assert_called_once_with(
        ort.InferenceSession.return_value, str(tmp_path / ap.KOKORO_VOICES_FILENAME)
    )
    assert motor.kokoro is KokoroConSesion.from_session.return_value


def test_kokoro_propaga_error_interno_del_constructor(tmp_path, kokoro_local):
    paquete, _ = kokoro_local

    class KokoroConOpciones:
        def __init__(self, modelo, voces, *, session_options=None):
            assert session_options is not None
            raise TypeError("fallo interno del motor")

    paquete.Kokoro = KokoroConOpciones
    with pytest.raises(TypeError, match="fallo interno del motor"):
        ap.KokoroTTS(tmp_path)


def test_kokoro_constructor_clasico(tmp_path, kokoro_local):
    paquete, _ = kokoro_local

    class KokoroClasico:
        def __init__(self, modelo, voces):
            self.rutas = (modelo, voces)

    paquete.Kokoro = KokoroClasico
    motor = ap.KokoroTTS(tmp_path)
    assert motor.kokoro.rutas == (
        str(tmp_path / ap.KOKORO_MODEL_FILENAME),
        str(tmp_path / ap.KOKORO_VOICES_FILENAME),
    )


class _MockMotor(ap.MotorTTS):
    def __init__(self):
        self.sintetizados: list[tuple[str, Path]] = []

    def sintetizar(self, texto: str, ruta_salida: Path, voz: str | None = None) -> Path:
        self.sintetizados.append((texto, ruta_salida))
        ruta_salida.write_bytes(b"audio")
        return ruta_salida

    def sintetizar_multivoz(self, segmentos: list[dict[str, Any]], ruta_salida: Path) -> Path:
        self.sintetizados.append((str(segmentos), ruta_salida))
        ruta_salida.write_bytes(b"audio")
        return ruta_salida


@pytest.fixture
def tmp_audio_proyecto(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(ap, "TTS_VALIDATE_OUTPUT", False)
    proyecto = tmp_path / "proyectos" / "test_audio"
    cap_dir = proyecto / "arcos" / "001_arco" / "capitulos" / "001_cap"
    cap_dir.mkdir(parents=True)
    (cap_dir / "texto_v1.md").write_text("# Capítulo 1\n\nTexto.", encoding="utf-8")
    return proyecto


def test_pipeline_audio_carga_mapa_voces(tmp_audio_proyecto):
    motor = _MockMotor()
    pipeline = ap.PipelineAudio("test_audio", motor=motor)
    assert "NARRADOR" in pipeline.mapa_voces


def test_pipeline_audio_lista_capitulos_para_renderizar(tmp_audio_proyecto):
    motor = _MockMotor()
    pipeline = ap.PipelineAudio("test_audio", motor=motor)
    capitulos = pipeline._listar_capitulos()
    assert len(capitulos) == 1
    assert capitulos[0].name == "texto_v1.md"


@patch("herramientas.audio_pipeline.masterizar_wav")
def test_pipeline_audio_renderizar(mock_masterizar, tmp_audio_proyecto):
    motor = _MockMotor()
    pipeline = ap.PipelineAudio("test_audio", motor=motor)
    salidas = pipeline.renderizar(multivoz=False)
    assert len(salidas) == 1
    assert salidas[0].exists()
    assert len(motor.sintetizados) == 1
    mock_masterizar.assert_called_once()


def test_pipeline_audio_renderizar_sin_capitulos(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(ap, "TTS_VALIDATE_OUTPUT", False)
    (tmp_path / "proyectos" / "test_vacio" / "arcos").mkdir(parents=True)
    motor = _MockMotor()
    pipeline = ap.PipelineAudio("test_vacio", motor=motor)
    with pytest.raises(ValueError, match="No hay capitulos"):
        pipeline.renderizar()


@patch("herramientas.audio_pipeline.masterizar_wav")
def test_pipeline_audio_usa_fallback_si_principal_falla(
    mock_masterizar, tmp_audio_proyecto, monkeypatch
):
    class FallaPrimero(_MockMotor):
        def sintetizar(self, texto, ruta_salida, voz=None):
            raise RuntimeError("motor principal falló")

    class FallbackMotor(_MockMotor):
        pass

    monkeypatch.setattr(ap, "TTS_FALLBACK_ENGINE", "coqui")
    monkeypatch.setattr(ap, "crear_motor_tts", lambda engine: FallbackMotor())
    monkeypatch.setattr(ap, "TTS_MAX_RETRIES", 1)

    pipeline = ap.PipelineAudio("test_audio", motor=FallaPrimero())
    salidas = pipeline.renderizar(multivoz=False)
    assert len(salidas) == 1
    assert salidas[0].exists()
    mock_masterizar.assert_called_once()


def test_descargar_atomico_hash_correcto(tmp_path):
    destino = tmp_path / "modelo.onnx"
    contenido = b"contenido"
    expected_hash = hashlib.sha256(contenido).hexdigest()
    destino.write_bytes(contenido)
    ap.KokoroTTS._descargar_atomico("http://example.com/x", destino, expected_hash)
    assert destino.exists()


def test_descargar_atomico_descarga_y_verifica(tmp_path, monkeypatch):

    destino = tmp_path / "modelo.onnx"
    contenido = b"contenido"
    expected_hash = hashlib.sha256(contenido).hexdigest()

    class FakeResponse:
        def raise_for_status(self):
            pass

        def iter_bytes(self, chunk_size: int = 8192):
            yield contenido

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(ap.httpx, "stream", lambda *args, **kwargs: FakeResponse())
    ap.KokoroTTS._descargar_atomico("http://example.com/x", destino, expected_hash)
    assert destino.exists()
    assert destino.read_bytes() == contenido


def test_descargar_atomico_hash_incorrecto(tmp_path, monkeypatch):
    destino = tmp_path / "modelo.onnx"
    contenido = b"contenido"

    class FakeResponse:
        def raise_for_status(self):
            pass

        def iter_bytes(self, chunk_size: int = 8192):
            yield contenido

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(ap.httpx, "stream", lambda *args, **kwargs: FakeResponse())
    with pytest.raises(RuntimeError, match="Hash SHA-256 incorrecto"):
        ap.KokoroTTS._descargar_atomico("http://example.com/x", destino, "00" * 32)
    assert not destino.exists()


def test_descargar_atomico_descarga_vacia(tmp_path, monkeypatch):
    destino = tmp_path / "modelo.onnx"

    class FakeResponse:
        def raise_for_status(self):
            pass

        def iter_bytes(self, chunk_size: int = 8192):
            yield b""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(ap.httpx, "stream", lambda *args, **kwargs: FakeResponse())
    with pytest.raises(RuntimeError, match="Descarga vacía"):
        ap.KokoroTTS._descargar_atomico("http://example.com/x", destino)


def test_descargar_atomico_limpia_part_si_falla(tmp_path, monkeypatch):
    destino = tmp_path / "modelo.onnx"

    def fail(*args, **kwargs):
        raise RuntimeError("network")

    monkeypatch.setattr(ap.httpx, "stream", fail)
    with pytest.raises(RuntimeError, match="network"):
        ap.KokoroTTS._descargar_atomico("http://example.com/x", destino)
    assert not (destino.with_suffix(destino.suffix + ".Part")).exists()
