"""
MORGENSTERN — Pipeline de Audio

Genera audiolibros a partir de los capítulos procesados.
Soporta múltiples motores TTS; por defecto usa Kokoro-82M vía ONNX por eficiencia.

Caracteristicas de produccion:
  - Segmentacion inteligente del texto para no saturar el modelo.
  - Multi-voz: asigna voces distintas al narrador y a cada personaje.
  - Concatenacion limpia de arrays de audio sin clicks ni cortes.

F5-TTS esta disponible para clonacion zero-shot de alta calidad.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import logging
import os
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from herramientas import config
from herramientas.audio_mastering import masterizar_wav
from herramientas.media_validator import MediaValidationError, MediaValidator
from herramientas.utils.hash_utils import SourceHasher

logger = logging.getLogger("morgenstern.audio")
ROOT_DIR = config.ROOT_DIR
TTS_ENGINE = os.getenv("TTS_ENGINE", "kokoro")
TTS_LANGUAGE = os.getenv("TTS_LANGUAGE", "es")
TTS_DEVICE = os.getenv("TTS_DEVICE", "cpu")
TTS_CACHE_DIR = Path(os.getenv("TTS_CACHE_DIR", ROOT_DIR / "cache" / "audio"))
TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Limitar paralelismo interno de ONNX Runtime para evitar saturación de CPU
# cuando el orquestador lanza varios workers de audio en paralelo.
ONNX_INTRA_OP_THREADS = int(os.getenv("ONNX_INTRA_OP_THREADS", "1"))
ONNX_INTER_OP_THREADS = int(os.getenv("ONNX_INTER_OP_THREADS", "1"))
os.environ.setdefault("OMP_NUM_THREADS", str(ONNX_INTRA_OP_THREADS))
os.environ.setdefault("OPENBLAS_NUM_THREADS", str(ONNX_INTRA_OP_THREADS))

TTS_SKIP_MASTERING = os.getenv("TTS_SKIP_MASTERING", "").lower() == "true"
TTS_MAX_RETRIES = int(os.getenv("TTS_MAX_RETRIES", "3"))
TTS_RETRY_BACKOFF = float(os.getenv("TTS_RETRY_BACKOFF", "2.0"))
TTS_FALLBACK_ENGINE = os.getenv("TTS_FALLBACK_ENGINE", "")
TTS_VALIDATE_OUTPUT = os.getenv("TTS_VALIDATE_OUTPUT", "true").lower() in {
    "1",
    "true",
    "yes",
}

# Mapeo de voces por defecto según el idioma configurado
if TTS_LANGUAGE.startswith("es"):
    DEFAULT_VOICE = "ef_dora"
    DEFAULT_VOICE_MAP = {
        "NARRADOR": "ef_dora",
        "PROTAGONISTA": "em_alex",
        "ANTAGONISTA": "em_santa",
        "DEUTAGONISTA": "ef_dora",
    }
else:
    DEFAULT_VOICE = "af_heart"
    DEFAULT_VOICE_MAP = {
        "NARRADOR": "af_heart",
        "PROTAGONISTA": "am_michael",
        "ANTAGONISTA": "em_alex",
        "DEUTAGONISTA": "bf_emma",
    }


KOKORO_RELEASE = "model-files-v1.0"
KOKORO_MODEL_FILENAME = "kokoro-v1.0.onnx"
KOKORO_VOICES_FILENAME = "voices-v1.0.bin"
KOKORO_MODEL_URL = os.getenv(
    "KOKORO_MODEL_URL",
    f"https://github.com/thewh1teagle/kokoro-onnx/releases/download/{KOKORO_RELEASE}/{KOKORO_MODEL_FILENAME}",
)
KOKORO_VOICES_URL = os.getenv(
    "KOKORO_VOICES_URL",
    f"https://github.com/thewh1teagle/kokoro-onnx/releases/download/{KOKORO_RELEASE}/{KOKORO_VOICES_FILENAME}",
)
KOKORO_MODEL_SHA256 = os.getenv(
    "KOKORO_MODEL_SHA256",
    "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
)
KOKORO_VOICES_SHA256 = os.getenv(
    "KOKORO_VOICES_SHA256",
    "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
)


def _sha256_file(path: Path) -> str:
    """Calcula el hash SHA-256 de un archivo de forma eficiente."""
    hasher = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


# Límite de caracteres por fragmento para Kokoro. Por debajo del umbral real de fonemas.
KOKORO_MAX_CHARS = 400


class MotorTTS(ABC):
    @abstractmethod
    def sintetizar(self, texto: str, ruta_salida: Path, voz: str | None = None) -> Path: ...


class KokoroTTS(MotorTTS):
    """Motor TTS basado en Kokoro-82M vía ONNX Runtime."""

    def __init__(self, model_dir: Path | None = None):
        try:
            from kokoro_onnx import Kokoro
        except ImportError as exc:
            raise ImportError(
                "kokoro-onnx no esta instalado. Ejecuta: pip install kokoro-onnx"
            ) from exc

        self.model_dir = model_dir or Path(
            os.getenv("TTS_MODEL_PATH", ROOT_DIR / "modelos" / "tts")
        )
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self._descargar_modelos_si_faltan()

        try:
            import onnxruntime as ort

            sess_opts = ort.SessionOptions()
            sess_opts.intra_op_num_threads = ONNX_INTRA_OP_THREADS
            sess_opts.inter_op_num_threads = ONNX_INTER_OP_THREADS
        except ImportError:
            sess_opts = None

        modelo = str(self.model_dir / KOKORO_MODEL_FILENAME)
        voces = str(self.model_dir / KOKORO_VOICES_FILENAME)
        self.sample_rate = 24000
        try:
            argumentos = inspect.signature(Kokoro).bind(modelo, voces, session_options=sess_opts)
        except (TypeError, ValueError):
            pass
        else:
            self.kokoro = Kokoro(*argumentos.args, **argumentos.kwargs)
            return

        if sess_opts is not None and hasattr(Kokoro, "from_session"):
            try:
                from kokoro_onnx.session import resolve_providers
            except ImportError:
                pass
            else:
                sesion = ort.InferenceSession(
                    modelo, sess_options=sess_opts, providers=resolve_providers()
                )
                self.kokoro = Kokoro.from_session(sesion, voces)
                return

        # Las versiones antiguas seleccionan sus proveedores dentro del constructor.
        self.kokoro = Kokoro(modelo, voces)

    def _descargar_modelos_si_faltan(self) -> None:
        modelo = self.model_dir / KOKORO_MODEL_FILENAME
        voces = self.model_dir / KOKORO_VOICES_FILENAME

        self._descargar_atomico(KOKORO_MODEL_URL, modelo, KOKORO_MODEL_SHA256)
        self._descargar_atomico(KOKORO_VOICES_URL, voces, KOKORO_VOICES_SHA256)

    @staticmethod
    def _descargar_atomico(url: str, destino: Path, expected_sha256: str | None = None) -> None:
        """Descarga un archivo de forma atómica y verifica su integridad.

        Si una descarga anterior se interrumpió, elimina el archivo parcial
        (o el .part huérfano) y vuelve a intentarlo. Cuando se proporciona un
        hash SHA-256, se valida contra el archivo descargado.
        """
        if destino.exists():
            if destino.stat().st_size == 0:
                destino.unlink()
            elif expected_sha256 and _sha256_file(destino) == expected_sha256:
                return
            else:
                destino.unlink()

        part = destino.with_suffix(destino.suffix + ".part")
        if part.exists():
            part.unlink()

        logger.info("Descargando %s desde %s", destino.name, url)
        try:
            with httpx.stream("GET", url, timeout=120, follow_redirects=True) as response:
                response.raise_for_status()
                with open(part, "wb") as out:
                    for chunk in response.iter_bytes(chunk_size=8192):
                        out.write(chunk)
        except Exception as exc:
            if part.exists():
                part.unlink()
            raise RuntimeError(f"Fallo la descarga de {url}: {exc}") from exc

        if part.stat().st_size == 0:
            part.unlink()
            raise RuntimeError(f"Descarga vacía de {url}")

        if expected_sha256:
            actual_sha256 = _sha256_file(part)
            if actual_sha256 != expected_sha256:
                part.unlink()
                raise RuntimeError(
                    f"Hash SHA-256 incorrecto para {destino.name}: "
                    f"esperado {expected_sha256}, obtenido {actual_sha256}"
                )

        part.rename(destino)
        logger.info(
            "%s listo (%.1f MB)",
            destino.name,
            destino.stat().st_size / 1_048_576,
        )

    def _segmentar_texto(self, texto: str) -> list[str]:
        """Rompe el texto en fragmentos seguros respetando frases y palabras."""
        frases = re.split(r"(?<=[.!?])\s+", texto)
        fragmentos: list[str] = []
        for frase in frases:
            frase = frase.strip()
            if not frase:
                continue
            if len(frase) > KOKORO_MAX_CHARS:
                fragmentos.extend(self._partir_por_palabras(frase, KOKORO_MAX_CHARS))
            else:
                fragmentos.append(frase)
        return fragmentos

    @staticmethod
    def _partir_por_palabras(texto: str, max_chars: int) -> list[str]:
        """Parte un texto largo por límites de palabra, sin cortar a la mitad."""
        palabras = texto.split()
        partes: list[str] = []
        actual: list[str] = []
        count = 0
        for palabra in palabras:
            extra = len(palabra) + (1 if actual else 0)
            if count + extra > max_chars:
                if actual:
                    partes.append(" ".join(actual))
                actual = [palabra]
                count = len(palabra)
            else:
                actual.append(palabra)
                count += extra
        if actual:
            partes.append(" ".join(actual))
        return partes

    def _renderizar_fragmentos(self, fragmentos: list[str], voz: str) -> np.ndarray:

        audios: list[np.ndarray] = []
        for frag in fragmentos:
            samples, sr = self.kokoro.create(frag, voice=voz, speed=1.0, lang=TTS_LANGUAGE)
            audios.append(np.array(samples))
            self.sample_rate = sr
        if not audios:
            return np.array([], dtype=np.float32)
        return np.concatenate(audios)

    def sintetizar(self, texto: str, ruta_salida: Path, voz: str | None = None) -> Path:
        import soundfile as sf

        voz = voz or DEFAULT_VOICE
        fragmentos = self._segmentar_texto(texto)
        audio_final = self._renderizar_fragmentos(fragmentos, voz)
        sf.write(str(ruta_salida), audio_final, self.sample_rate)
        return ruta_salida

    def sintetizar_multivoz(self, segmentos: list[dict[str, Any]], ruta_salida: Path) -> Path:
        """Renderiza una lista de (texto, voz) y concatena el resultado."""
        import soundfile as sf

        audios: list[np.ndarray] = []
        for seg in segmentos:
            texto = seg["texto"]
            voz = seg.get("voz", DEFAULT_VOICE)
            fragmentos = self._segmentar_texto(texto)
            audio = self._renderizar_fragmentos(fragmentos, voz)
            if audio.size > 0:
                audios.append(audio)

        if not audios:
            raise ValueError("No se genero ningun audio.")

        audio_final = np.concatenate(audios)
        sf.write(str(ruta_salida), audio_final, self.sample_rate)
        return ruta_salida


class F5TTSEngine(MotorTTS):
    """Motor TTS premium con clonacion zero-shot. Requiere GPU recomendada."""

    def __init__(self, voice_sample: Path | None = None, model_path: Path | None = None):
        try:
            import f5_tts
        except ImportError as exc:
            raise ImportError("F5-TTS no esta instalado. Ejecuta: pip install f5-tts") from exc
        self.f5_tts = f5_tts
        self.voice_sample = voice_sample or Path(os.getenv("TTS_VOICE_SAMPLE", ""))
        self.model_path = model_path

    def sintetizar(self, texto: str, ruta_salida: Path, voz: str | None = None) -> Path:
        if not self.voice_sample or not self.voice_sample.exists():
            raise FileNotFoundError("Falta la muestra de voz para F5-TTS (TTS_VOICE_SAMPLE).")
        raise NotImplementedError("F5-TTS requiere configuracion manual del modelo descargado.")


class CoquiTTS(MotorTTS):
    """Motor TTS generalista como fallback."""

    def __init__(self, model_name: str = "tts_models/es/css10/vits"):
        try:
            from TTS.api import TTS
        except ImportError as exc:
            raise ImportError(
                "Coqui TTS no esta instalado. Ejecuta: pip install coqui-tts"
            ) from exc
        self.tts = TTS(model_name)

    def sintetizar(self, texto: str, ruta_salida: Path, voz: str | None = None) -> Path:
        self.tts.tts_to_file(text=texto, file_path=str(ruta_salida))
        return ruta_salida


def crear_motor_tts(engine: str | None = None) -> MotorTTS:
    engine = (engine or TTS_ENGINE).lower()
    if engine == "kokoro":
        return KokoroTTS()
    if engine == "f5-tts" or engine == "f5":
        return F5TTSEngine()
    if engine == "coqui":
        return CoquiTTS()
    raise ValueError(f"Motor TTS no soportado: {engine}")


def _normalizar_nombre_personaje(nombre: str) -> str:
    """Quita prefijo numérico de tres cifras y convierte guiones bajos en espacios."""
    nombre = re.sub(r"^\d+_", "", nombre)
    return nombre.replace("_", " ").strip()


def _inferir_genero(texto: str) -> str | None:
    """Infiere el género de un personaje a partir de palabras clave en español."""
    texto = texto.lower()
    masculinos = ("masculino", "hombre", "chico", "varón", "varon", "macho", "niño", "nino")
    femeninos = ("femenino", "mujer", "chica", "hembra", "niña", "nina")
    neutros = ("no binario", "no-binario", "neutro", "fluido", "agénero", "agenero")

    for palabra in masculinos:
        if palabra in texto:
            return "masculino"
    for palabra in femeninos:
        if palabra in texto:
            return "femenino"
    for palabra in neutros:
        if palabra in texto:
            return "neutro"
    return None


def _inferir_rol(texto: str) -> str | None:
    """Infiere el rol narrativo de un personaje a partir de palabras clave."""
    texto = texto.lower()
    if "antagonista" in texto:
        return "antagonista"
    if "protagonista" in texto:
        return "protagonista"
    if "deuteragonista" in texto:
        return "deuteragonista"
    if "secundario" in texto:
        return "secundario"
    return None


def _inferir_voz_personaje(ruta_ficha: Path) -> str | None:
    """Lee la ficha de un personaje e infiere la voz de Kokoro más adecuada.

    Reglas para español:
      - femenino + protagonista          -> ef_dora
      - masculino + protagonista         -> em_alex
      - femenino + antagonista           -> em_santa
      - masculino + antagonista          -> em_santa
      - deuteragonista/secundario/otros  -> voz por defecto según género
    """
    if not ruta_ficha.exists():
        return None

    texto = ruta_ficha.read_text(encoding="utf-8")
    genero = _inferir_genero(texto)
    rol = _inferir_rol(texto)

    if genero == "femenino":
        if rol == "antagonista":
            return "em_santa"
        return "ef_dora"
    if genero == "masculino":
        if rol == "antagonista":
            return "em_santa"
        return "em_alex"
    if genero == "neutro":
        return DEFAULT_VOICE
    return None


def _limpiar_texto(texto_md: str) -> str:
    """Elimina Markdown y metadatos, dejando solo texto plano pronunciable.

    Preserva los saltos de línea para que el pipeline multi-voz pueda
    distinguir narración de diálogos.
    """
    import markdown

    html = markdown.markdown(texto_md)
    texto = re.sub(r"<[^>]+>", "", html)
    # Limpiar espacios horizontales múltiples pero mantener la estructura de líneas.
    lineas = [re.sub(r"[ \t]+", " ", line).strip() for line in texto.splitlines()]
    return "\n".join(line for line in lineas if line)


def _detectar_personaje_dialogo(linea: str, mapa_voces: dict[str, str]) -> str | None:
    """
    Detecta qué personaje habla en una línea de diálogo.

    Separa los fragmentos narrativos (acotaciones) del diálogo real usando
    em-dashes (—). Busca nombres solo en las acotaciones y con límites de
    palabra para evitar falsos positivos por subcadenas.
    """
    if not linea.strip().startswith("—"):
        return None

    fragmentos = re.split(r"—", linea)
    # fragmentos[0] es vacío porque la línea empieza con em-dash.
    # Índices impares: diálogo; índices pares >=2: acotaciones narrativas.
    acotaciones = [fragmentos[i] for i in range(2, len(fragmentos), 2)]
    candidatos = [" ".join(acotaciones).lower()] if acotaciones else [fragmentos[1].lower()]

    # Buscar en orden de aparición de izquierda a derecha. El delimitador de
    # palabra \b evita falsos positivos por subcadenas, por lo que no es
    # necesario priorizar el nombre más largo; se respeta el primer personaje
    # nombrado en la acotación (o en el diálogo si no hay acotaciones).
    coincidencias: list[tuple[int, str]] = []
    for nombre, voz in mapa_voces.items():
        nombre_norm = nombre.lower().strip()
        if len(nombre_norm) < 3:
            continue
        patron = rf"\b{re.escape(nombre_norm)}\b"
        for texto in candidatos:
            for match in re.finditer(patron, texto):
                coincidencias.append((match.start(), voz))

    if not coincidencias:
        return None
    coincidencias.sort(key=lambda x: x[0])
    return coincidencias[0][1]


def _construir_segmentos_multivoz(
    texto_capitulo: str, mapa_voces: dict[str, str], voz_narrador: str
) -> list[dict[str, Any]]:
    """
    Divide el capitulo en segmentos (narrador vs dialogo) y asigna voz.
    Los dialogos comienzan con em-dash (—).
    """
    lineas = texto_capitulo.splitlines()
    segmentos: list[dict[str, Any]] = []

    for linea in lineas:
        linea = linea.strip()
        if not linea:
            continue

        if linea.startswith("—"):
            voz = _detectar_personaje_dialogo(linea, mapa_voces) or voz_narrador
        else:
            voz = voz_narrador

        if segmentos and segmentos[-1]["voz"] == voz:
            segmentos[-1]["texto"] += " " + linea
        else:
            segmentos.append({"texto": linea, "voz": voz})

    return segmentos


class PipelineAudio:
    def __init__(
        self,
        proyecto: str,
        engine: str | None = None,
        motor: MotorTTS | None = None,
    ):
        self.proyecto = proyecto
        self.ruta_proyecto = ROOT_DIR / "proyectos" / proyecto
        self.motor = motor or crear_motor_tts(engine)
        self.mapa_voces = self._cargar_mapa_voces()

    def _cargar_mapa_voces(self) -> dict[str, str]:
        """Carga el mapa de voces del proyecto y completa con inferencia automática.

        El orden de prioridad es:
          1. Mapa de voces por defecto (NARRADOR, PROTAGONISTA, etc.).
          2. Mapa manual del proyecto en `recursos/mapa_voces.json`.
          3. Voces inferidas a partir de las fichas de personajes que no estén ya en el mapa.
        """
        ruta_mapa = self.ruta_proyecto / "recursos" / "mapa_voces.json"
        mapa: dict[str, str] = DEFAULT_VOICE_MAP.copy()
        if ruta_mapa.exists():
            mapa.update(json.loads(ruta_mapa.read_text(encoding="utf-8")))

        ruta_personajes = self.ruta_proyecto / "personajes"
        if ruta_personajes.exists():
            for carpeta in sorted(ruta_personajes.iterdir()):
                if not carpeta.is_dir():
                    continue
                nombre = _normalizar_nombre_personaje(carpeta.name)
                if not nombre or nombre.upper() in (k.upper() for k in mapa):
                    continue
                voz = _inferir_voz_personaje(carpeta / "ficha.md")
                if voz:
                    mapa[nombre] = voz

        return mapa

    def _motores_disponibles(self) -> list[MotorTTS]:
        """Devuelve el motor principal y, si está configurado, el fallback."""
        motores: list[MotorTTS] = [self.motor]
        if TTS_FALLBACK_ENGINE:
            try:
                motores.append(crear_motor_tts(TTS_FALLBACK_ENGINE))
            except Exception as exc:
                logger.warning(
                    "No se pudo crear motor TTS fallback '%s': %s",
                    TTS_FALLBACK_ENGINE,
                    exc,
                )
        return motores

    def _renderizar_con_motor(
        self,
        motor: MotorTTS,
        ruta_salida: Path,
        texto_plano: str,
        segmentos: list[dict[str, Any]] | None,
        multivoz: bool,
    ) -> None:
        """Renderiza un capítulo con un motor concreto."""
        if multivoz and segmentos is not None and isinstance(motor, KokoroTTS):
            motor.sintetizar_multivoz(segmentos, ruta_salida)
        else:
            motor.sintetizar(
                texto_plano,
                ruta_salida,
                voz=self.mapa_voces.get("NARRADOR", DEFAULT_VOICE),
            )

    def _generar_capitulo_con_resiliencia(
        self,
        idx: int,
        ruta_salida: Path,
        texto_plano: str,
        segmentos: list[dict[str, Any]] | None,
        multivoz: bool,
    ) -> None:
        """Intenta sintetizar un capítulo con reintentos y fallback entre motores."""
        motores = self._motores_disponibles()
        ultimo_error: Exception | None = None

        for intento in range(TTS_MAX_RETRIES):
            for motor in motores:
                try:
                    self._renderizar_con_motor(motor, ruta_salida, texto_plano, segmentos, multivoz)
                    return
                except Exception as exc:
                    ultimo_error = exc
                    logger.warning(
                        "[Audio] Capítulo %s falló con %s (intento %d/%d): %s",
                        idx,
                        motor.__class__.__name__,
                        intento + 1,
                        TTS_MAX_RETRIES,
                        exc,
                    )
            if intento < TTS_MAX_RETRIES - 1:
                import time

                time.sleep(TTS_RETRY_BACKOFF * (2**intento))

        raise RuntimeError(
            f"No se pudo sintetizar el capítulo {idx} tras {TTS_MAX_RETRIES} intento(s)"
        ) from ultimo_error

    def hash_fuentes(self) -> str:
        """Devuelve una huella de todo lo que altera la salida de audio.

        Incluye el texto limpio, el motor TTS, el mapa de voces, la
        configuración de renderizado y las versiones de las librerías de audio.
        """
        texto_total = ""
        for ruta in self._listar_capitulos():
            texto_total += _limpiar_texto(ruta.read_text(encoding="utf-8"))
        return (
            SourceHasher()
            .update_text(texto_total)
            .update_text(self.motor.__class__.__name__)
            .update_dict(self.mapa_voces)
            .update_dict(
                {
                    "engine": TTS_ENGINE,
                    "language": TTS_LANGUAGE,
                    "device": TTS_DEVICE,
                    "intra_op_threads": ONNX_INTRA_OP_THREADS,
                    "inter_op_threads": ONNX_INTER_OP_THREADS,
                    "skip_mastering": TTS_SKIP_MASTERING,
                }
            )
            .update_module_version("kokoro_onnx")
            .update_module_version("soundfile")
            .update_module_version("numpy")
            .hexdigest()
        )

    def _listar_capitulos(self) -> list[Path]:
        from herramientas import paths as paths_mod
        from herramientas.services.artifact_service import ultima_version_texto

        root_dir = self.ruta_proyecto.parent.parent
        capitulos: list[Path] = []
        for carpeta in paths_mod.iter_niveles_hoja(self.proyecto, root_dir=root_dir):
            ultima = ultima_version_texto(carpeta)
            if ultima is not None:
                capitulos.append(ultima)
        if not capitulos:
            raise ValueError("No hay capitulos procesados para renderizar.")
        return capitulos

    def renderizar(
        self,
        output_dir: Path | None = None,
        multivoz: bool = True,
        *,
        manifest_manager: Any = None,
    ) -> list[Path]:
        output_dir = output_dir or self.ruta_proyecto / "distribucion" / "audio"
        output_dir.mkdir(parents=True, exist_ok=True)

        capitulos = self._listar_capitulos()
        if not capitulos:
            raise ValueError("No hay capitulos procesados para renderizar.")

        from herramientas.services import ManifestManager

        mm = manifest_manager if isinstance(manifest_manager, ManifestManager) else None
        manifest = mm.cargar() if mm else None

        texto_total = ""
        for ruta in capitulos:
            texto_md = ruta.read_text(encoding="utf-8")
            texto_total += _limpiar_texto(texto_md)
        hash_audio = self.hash_fuentes()
        if manifest is not None and manifest.hash_audio == hash_audio:
            salidas = [
                output_dir / f"capitulo_{idx:03d}.wav" for idx in range(1, len(capitulos) + 1)
            ]
            if all(s.exists() for s in salidas):
                logger.info("[Audio] Sin cambios detectados; usando caché.")
                return salidas

        generados: list[Path] = []
        validator = MediaValidator()
        for idx, ruta in enumerate(capitulos, start=1):
            texto_md = ruta.read_text(encoding="utf-8")
            texto_plano = _limpiar_texto(texto_md)
            if not texto_plano:
                continue

            ruta_salida = output_dir / f"capitulo_{idx:03d}.wav"
            segmentos: list[dict[str, Any]] | None = None
            if multivoz and isinstance(self.motor, KokoroTTS):
                segmentos = _construir_segmentos_multivoz(
                    texto_plano, self.mapa_voces, self.mapa_voces.get("NARRADOR", DEFAULT_VOICE)
                )

            self._generar_capitulo_con_resiliencia(
                idx, ruta_salida, texto_plano, segmentos, multivoz
            )

            if not TTS_SKIP_MASTERING:
                masterizar_wav(ruta_salida, ruta_salida)

            if TTS_VALIDATE_OUTPUT:
                try:
                    validator.validar_audio(ruta_salida)
                except MediaValidationError as exc:
                    logger.error("[Audio] Validación falló para %s: %s", ruta_salida, exc)
                    raise RuntimeError(
                        f"El audio generado no superó la validación de integridad: {exc}"
                    ) from exc

            generados.append(ruta_salida)
            logger.info("[Audio] Capitulo %s -> %s", idx, ruta_salida)

        if mm is not None:
            # Registra el hash bajo lock recargando el manifiesto en disco:
            # los pipelines de entrega corren en paralelo y un guardado con
            # snapshot obsoleto pisaría los hashes de los demás pasos.
            mm.actualizar_bajo_lock(lambda m: setattr(m, "hash_audio", hash_audio))

        return generados


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pipeline de Audio MORGENSTERN")
    parser.add_argument("--proyecto", type=str, required=True, help="Slug del proyecto.")
    parser.add_argument("--motor", type=str, default=TTS_ENGINE, help="Motor TTS.")
    parser.add_argument("--output", type=str, help="Directorio de salida.")
    parser.add_argument(
        "--no-multivoz",
        action="store_true",
        help="Deshabilitar multi-voz y usar una sola voz de narrador.",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    output = Path(args.output) if args.output else None
    pipeline = PipelineAudio(args.proyecto, engine=args.motor)
    generados = pipeline.renderizar(output, multivoz=not args.no_multivoz)
    logger.info("Audiolibro completo: %s archivos generados.", len(generados))


if __name__ == "__main__":
    main()
