"""Constructor de contexto para generación de capítulos.

Extrae la lógica de ensamblaje de capas de contexto que vivía en
`orquestador.py` a un módulo puro y reutilizable de `services/`.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from herramientas import config
from herramientas.paths import ruta_proyecto
from herramientas.services.artifact_service import ultima_version_texto
from herramientas.services.character_filter import filtrar_personajes
from herramientas.services.work_schema import cargar_esquema_proyecto

logger = logging.getLogger("morgenstern.services.context_builder")


class ContextBuilder:
    """Construye el contexto completo para redactar o auditar un capítulo."""

    INMUTABLE_PATHS = (
        # Setting y reglas del mundo (siempre presentes).
        "mundo/setting/genero.md",
        "mundo/setting/tono.md",
        "mundo/setting/reglas_del_mundo.md",
        "mundo/setting/tecnologia_o_magia.md",
        "mundo/eventos_pasivos.md",
        # Sistemas de poder (opcionales según género).
        "mundo/sistemas/magia_dura.md",
        "mundo/sistemas/poderes.md",
        "mundo/sistemas/limites.md",
        # Geografía y facciones.
        "mundo/geografia/facciones.md",
        "mundo/geografia/mapa/regiones.md",
        "mundo/geografia/mapa/ciudades.md",
        "mundo/geografia/mapa/rutas_y_lugares.md",
    )

    def __init__(self, proyecto: str) -> None:
        self.proyecto = proyecto
        self._ruta_proyecto = ruta_proyecto(proyecto)
        root_dir = self._ruta_proyecto.parent.parent
        self.esquema = cargar_esquema_proyecto(proyecto, root_dir=root_dir)

    def construir(
        self,
        *slugs: str,
        incluir_borrador: bool = True,
        incluir_cambios_cliente: bool = True,
    ) -> str:
        """Devuelve el contexto ensamblado para un nivel de la obra.

        El número de ``slugs`` debe coincidir con al menos un nivel del esquema.
        El último slug es el nivel objetivo (p. ej. capítulo o sección).
        """
        if not self._ruta_proyecto.exists():
            raise FileNotFoundError(f"No existe el proyecto: {self._ruta_proyecto}")
        if not slugs:
            raise ValueError("Se requiere al menos un slug para construir el contexto")
        if len(slugs) > len(self.esquema.niveles):
            raise ValueError("Demasiados slugs para la profundidad del esquema")

        nivel_objetivo = self.esquema.niveles[len(slugs) - 1]
        ruta_objetivo = self.esquema.ruta_nivel(
            self.proyecto, *slugs, root_dir=self._ruta_proyecto.parent.parent
        )

        config_proyecto = self._leer(self._ruta_proyecto / "config_proyecto.md")

        # Preferir texto_vNNN.md si borrador.md está vacío o es un esquema.
        ruta_borrador = ruta_objetivo / "borrador.md"
        if incluir_borrador:
            ultima = ultima_version_texto(ruta_objetivo)
            texto_borrador = ""
            if ruta_borrador.exists():
                texto_borrador = ruta_borrador.read_text(encoding="utf-8")
            if ultima is not None and (
                not texto_borrador.strip()
                or self._es_borrador_plantilla(texto_borrador)
            ):
                borrador = self._leer(ultima)
            else:
                borrador = self._leer(ruta_borrador)
        else:
            borrador = ""

        partes: list[str] = []
        if self.esquema.tiene_mundo:
            partes.append(self._capa_inmutable())
        partes.append("\n[CONFIGURACION_DEL_PROYECTO]")
        partes.append(config_proyecto)

        if self.esquema.tiene_tension or self.esquema.tiene_cronologia:
            partes.append("\n[CAPA_DINAMICA_MACRO]")
            if self.esquema.tiene_tension:
                partes.append(self._leer(self._ruta_proyecto / "tension" / "curva_maestra.md"))
            if self.esquema.tiene_cronologia:
                partes.append(
                    self._leer(self._ruta_proyecto / "linea_temporal" / "cronologia.md")
                )

        if len(slugs) > 1:
            nivel_padre = self.esquema.niveles[len(slugs) - 2]
            ruta_padre = self.esquema.ruta_nivel(
                self.proyecto, *slugs[:-1], root_dir=self._ruta_proyecto.parent.parent
            )
            partes.append(f"\n[CAPA_{nivel_padre.slug.upper()}]")
            partes.append(self._leer(ruta_padre / f"resumen_{nivel_padre.slug}.md"))
            if nivel_padre.slug == "arco":
                partes.append(self._leer(ruta_padre / "curva_tension.md"))
            partes.append(self._leer(ruta_padre / "objetivos.md"))

        partes.append(f"\n[CAPA_{nivel_objetivo.slug.upper()}]")
        partes.append(self._leer(ruta_objetivo / f"resumen_{nivel_objetivo.slug}.md"))

        # Personajes filtrados por aparición en el borrador.
        if self.esquema.tiene_personajes:
            for ruta in self._filtrar_personajes(borrador):
                partes.append(self._leer(ruta))

        partes.append("\n[CAPA_TRABAJO]")
        if incluir_borrador:
            partes.append(borrador)
        if incluir_cambios_cliente:
            partes.append(self._leer(ruta_objetivo / "cambios_cliente.txt"))

        return "\n\n".join(partes)

    def _capa_inmutable(self) -> str:
        """Carga la capa inmutable del proyecto, con caché por hash."""
        archivos = [self._ruta_proyecto / subpath for subpath in self.INMUTABLE_PATHS]
        hash_inm = self._hash_archivos(archivos)
        ruta_cache = config.CACHE_DIR / f"ctx_inmutable_{self.proyecto}_{hash_inm}.md"

        if ruta_cache.exists():
            logger.debug("[Cache] Capa inmutable recuperada de %s", ruta_cache)
            return ruta_cache.read_text(encoding="utf-8")

        partes = ["[CAPA_INMUTABLE]"]
        for ruta in archivos:
            partes.append(self._leer(ruta))
        contenido = "\n\n".join(partes)

        ruta_cache.parent.mkdir(parents=True, exist_ok=True)
        ruta_cache.write_text(contenido, encoding="utf-8")
        logger.info("[Cache] Capa inmutable generada y guardada: %s", ruta_cache)
        return contenido

    @staticmethod
    def _hash_archivos(rutas: list[Path]) -> str:
        h = hashlib.sha256()
        for ruta in rutas:
            if ruta.exists():
                h.update(ruta.read_bytes())
            else:
                h.update(b"__ausente__")
        return h.hexdigest()[:16]

    @staticmethod
    def _leer(ruta: Path) -> str:
        if ruta.exists():
            return f"<!-- {ruta.name} -->\n" + ruta.read_text(encoding="utf-8")
        return f"<!-- {ruta.name} [AUSENTE] -->\n"

    @staticmethod
    def _es_borrador_plantilla(texto: str) -> bool:
        """Detecta si borrador.md aún es un esquema/plantilla sin prosa real."""
        if not texto.strip():
            return True
        # Marcas explícitas de plantilla.
        if "<!-- Borrador libre" in texto:
            return True
        # Buscar al menos un párrafo con prosa continua (>200 chars sin contar listas/diálogos).
        lineas = texto.splitlines()
        acumulado = 0
        for linea in lineas:
            linea = linea.strip()
            if not linea or linea.startswith(("-", "*", ">", "#", "[")):
                acumulado = 0
                continue
            acumulado += len(linea)
            if acumulado > 200:
                return False
        return True

    def _filtrar_personajes(self, borrador: str) -> list[Path]:
        """Carga las fichas modulares de los personajes que aparecen en el borrador.

        Delega en ``services.character_filter``, la implementación única
        compartida con el orquestador (palabra completa, mínimo 3 caracteres,
        aliases y fichas modulares ficha/evolución/relaciones).
        """
        return filtrar_personajes(self._ruta_proyecto, borrador)
