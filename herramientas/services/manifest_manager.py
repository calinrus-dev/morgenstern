"""Gestión del manifiesto de distribución para exportación incremental."""

from __future__ import annotations

import json
from pathlib import Path

from herramientas.paths import ruta_manifest_distribucion
from herramientas.services.models import DistributionManifest
from herramientas.utils.hash_utils import hash_contenido


class ManifestManager:
    """Lee, escribe y consulta el manifiesto de hashes de distribución."""

    def __init__(self, proyecto: str) -> None:
        self.proyecto = proyecto
        self.ruta = ruta_manifest_distribucion(proyecto)

    def cargar(self) -> DistributionManifest:
        if not self.ruta.exists():
            return DistributionManifest(hash_por_capitulo={})
        try:
            data = json.loads(self.ruta.read_text(encoding="utf-8"))
            return DistributionManifest.from_dict(data)
        except Exception:
            return DistributionManifest(hash_por_capitulo={})

    def guardar(self, manifest: DistributionManifest) -> None:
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
        return ruta_epub.exists() and manifest.hash_epub == hash_capitulos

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

    def actualizar(
        self,
        manifest: DistributionManifest,
        *,
        hash_por_capitulo: dict[str, str] | None = None,
        hash_audio: str | None = None,
        hash_video: str | None = None,
        hash_epub: str | None = None,
    ) -> DistributionManifest:
        if hash_por_capitulo is not None:
            manifest.hash_por_capitulo = hash_por_capitulo
        if hash_audio is not None:
            manifest.hash_audio = hash_audio
        if hash_video is not None:
            manifest.hash_video = hash_video
        if hash_epub is not None:
            manifest.hash_epub = hash_epub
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
