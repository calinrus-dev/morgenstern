"""Gestión del manifiesto de distribución para exportación incremental."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path

from herramientas.paths import ruta_manifest_memoria
from herramientas.services.lock_manager import lock_manifest
from herramientas.services.models import DistributionManifest
from herramientas.utils.hash_utils import hash_contenido

logger = logging.getLogger("morgenstern.services.manifest_manager")


class ManifestManager:
    """Lee, escribe y consulta el manifiesto de hashes de distribución."""

    def __init__(self, proyecto: str) -> None:
        self.proyecto = proyecto
        self.ruta = ruta_manifest_memoria(proyecto)

    def cargar(self) -> DistributionManifest:
        with lock_manifest(self.proyecto).acquire():
            return self._cargar_desprotegido()

    def _cargar_desprotegido(self) -> DistributionManifest:
        if not self.ruta.exists():
            return DistributionManifest(hash_por_nivel={})
        try:
            data = json.loads(self.ruta.read_text(encoding="utf-8"))
            return DistributionManifest.from_dict(data)
        except Exception as exc:
            logger.warning(
                "Manifiesto de distribución corrupto en %s (%s: %s); se reinicia vacío.",
                self.ruta,
                type(exc).__name__,
                exc,
            )
            return DistributionManifest(hash_por_nivel={})

    def actualizar_bajo_lock(
        self, mutador: Callable[[DistributionManifest], None]
    ) -> DistributionManifest:
        """Aplica ``mutador`` al manifiesto de forma atómica y lo devuelve.

        Adquiere el lock una única vez para la secuencia completa
        cargar → mutar → guardar, evitando que pasos concurrentes del
        pipeline de entrega sobrescriban cambios ajenos. Si el mutador
        lanza una excepción no se guarda nada y el error se propaga.
        """
        with lock_manifest(self.proyecto).acquire():
            manifest = self._cargar_desprotegido()
            mutador(manifest)
            self._guardar_desprotegido(manifest)
            return manifest

    def guardar(self, manifest: DistributionManifest) -> None:
        with lock_manifest(self.proyecto).acquire():
            self._guardar_desprotegido(manifest)

    def _guardar_desprotegido(self, manifest: DistributionManifest) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(manifest.to_dict(), ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.ruta)

    @staticmethod
    def hash_texto(texto: str) -> str:
        return hash_contenido(texto)

    @staticmethod
    def hash_archivo(ruta: Path) -> str | None:
        if not ruta.exists():
            return None
        from herramientas.utils.hash_utils import hash_archivo as _hash_archivo

        return _hash_archivo(ruta)

    def epub_actualizado(
        self,
        manifest: DistributionManifest,
        ruta_epub: Path,
        hash_capitulos: str,
    ) -> bool:
        if manifest.hash_epub != hash_capitulos or not manifest.hash_archivo_epub:
            return False
        try:
            return self.hash_archivo(ruta_epub) == manifest.hash_archivo_epub
        except FileNotFoundError:
            return False

    def audio_actualizado(
        self,
        manifest: DistributionManifest,
        hash_audio: str,
    ) -> bool:
        return manifest.hash_audio == hash_audio

    def video_actualizado(
        self,
        manifest: DistributionManifest,
        hash_video: str,
    ) -> bool:
        return manifest.hash_video == hash_video

    @staticmethod
    def construir_grafo(slugs_por_nivel: list[tuple[str, ...]]) -> dict[str, list[str]]:
        """Construye un grafo de dependencias padre -> hijo.

        Cada nivel hoja depende de todos sus contenedores intermedios.
        Los slugs se normalizan a una clave ``padre/hijo``.
        """
        grafo: dict[str, list[str]] = {}
        for slugs in slugs_por_nivel:
            if not slugs:
                continue
            nivel_id = "/".join(slugs)
            dependencias: list[str] = []
            for i in range(1, len(slugs)):
                dependencias.append("/".join(slugs[:i]))
            grafo[nivel_id] = dependencias
        return grafo

    def niveles_desactualizados(
        self,
        manifest: DistributionManifest,
        hashes_actuales: dict[str, str],
    ) -> set[str]:
        """Devuelve los niveles cuyo hash cambió o cuyas dependencias cambiaron."""
        desactualizados: set[str] = set()
        for nivel_id, hash_actual in hashes_actuales.items():
            hash_guardado = manifest.hash_por_nivel.get(nivel_id)
            if hash_guardado is None or hash_guardado != hash_actual:
                desactualizados.add(nivel_id)
                continue
            for dep in manifest.grafo_dependencias.get(nivel_id, []):
                if dep in desactualizados:
                    desactualizados.add(nivel_id)
                    break
                hash_dep_guardado = manifest.hash_por_nivel.get(dep)
                hash_dep_actual = hashes_actuales.get(dep)
                if hash_dep_actual != hash_dep_guardado:
                    desactualizados.add(nivel_id)
                    break
        return desactualizados

    def actualizar(
        self,
        manifest: DistributionManifest,
        *,
        hash_por_nivel: dict[str, str] | None = None,
        hash_por_capitulo: dict[str, str] | None = None,
        hash_audio: str | None = None,
        hash_video: str | None = None,
        hash_epub: str | None = None,
        grafo_dependencias: dict[str, list[str]] | None = None,
    ) -> DistributionManifest:
        niveles = hash_por_nivel if hash_por_nivel is not None else hash_por_capitulo
        if niveles is not None:
            manifest.hash_por_nivel = niveles
        if hash_audio is not None:
            manifest.hash_audio = hash_audio
        if hash_video is not None:
            manifest.hash_video = hash_video
        if hash_epub is not None and hash_epub != manifest.hash_epub:
            manifest.hash_epub = hash_epub
            manifest.hash_archivo_epub = None
        if grafo_dependencias is not None:
            manifest.grafo_dependencias = grafo_dependencias
        return manifest

    def main(self) -> None:
        """CLI mínimo para inspeccionar el manifiesto."""
        import argparse

        parser = argparse.ArgumentParser(description="Inspector de manifiesto MORGENSTERN")
        parser.add_argument("--proyecto", required=True, help="Slug del proyecto.")
        args = parser.parse_args()
        manager = ManifestManager(args.proyecto)
        manifest = manager.cargar()
        print(json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False))


def main() -> None:
    ManifestManager("").main()
