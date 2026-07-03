"""
Semantic Canon Guard — validador de coherencia canónica para MORGENSTERN.

CanonIndex parsea el lore, personajes y cronología de un proyecto y construye
una base de hechos estructurados. CanonGuard audita un texto contra esa base,
detectando contradicciones de lugar, fecha, reglas mágicas/tecnológicas y
estado de personajes.

La extracción funciona sin LLM mediante heurísticas de texto; se acepta un
cliente LLM opcional para futuras mejoras de extracción semántica.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from herramientas.paths import ROOT_DIR

logger = logging.getLogger("morgenstern.canon_guard")


class CanonGuardError(Exception):
    """Error controlado del guardián canónico."""


@dataclass
class CanonFault:
    """Una contradicción detectada respecto al canon."""

    tipo: str
    descripcion: str
    gravedad: str
    fuente: str


@dataclass
class CanonReport:
    """Resultado de auditar un texto contra el canon."""

    fallos: list[CanonFault] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.fallos

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "fallos": [
                {
                    "tipo": f.tipo,
                    "descripcion": f.descripcion,
                    "gravedad": f.gravedad,
                    "fuente": f.fuente,
                }
                for f in self.fallos
            ],
        }


class CanonIndex:
    """Índice canónico construido a partir del lore, personajes y cronología."""

    GLOBS_FUENTES: dict[str, str] = {
        "mundo": "mundo/**/*.md",
        "personajes": "personajes/**/*.md",
        "cronologia": "linea_temporal/cronologia.md",
    }

    def __init__(
        self,
        proyecto: str,
        root_dir: Path | None = None,
        llm_client: Any | None = None,
    ) -> None:
        self.proyecto = proyecto
        self.root_dir = root_dir or ROOT_DIR
        self.proyecto_path = self.root_dir / "proyectos" / proyecto
        self.cache_path = self.proyecto_path / ".agentes" / "memoria" / "canon_index.json"
        self.llm_client = llm_client

        self.lugares: dict[str, dict[str, Any]] = {}
        self.personajes: dict[str, dict[str, Any]] = {}
        self.cronologia: dict[str, str] = {}
        self.reglas: list[dict[str, Any]] = []
        self.tripletas: list[tuple[str, str, str]] = []
        self._hashes: dict[str, str] = {}

        self._cargar_o_construir()

    # ------------------------------------------------------------------
    # Persistencia y cache
    # ------------------------------------------------------------------
    def _cargar_o_construir(self) -> None:
        if self.cache_path.exists():
            try:
                data = json.loads(self.cache_path.read_text(encoding="utf-8"))
                hashes_actuales = self._calcular_hashes()
                if data.get("hashes") == hashes_actuales:
                    self._desde_dict(data)
                    logger.debug("CanonIndex cargado desde caché para %s", self.proyecto)
                    return
            except Exception as exc:  # pragma: no cover - caché corrupta se reconstruye
                logger.warning("Caché canónico corrupto, reconstruyendo: %s", exc)

        self._construir()
        self._guardar()

    def _guardar(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "version": 1,
            "generado": datetime.now(UTC).isoformat(),
            "hashes": self._hashes,
            "lugares": self.lugares,
            "personajes": self.personajes,
            "cronologia": self.cronologia,
            "reglas": self.reglas,
            "tripletas": [list(t) for t in self.tripletas],
        }
        self.cache_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def _calcular_hashes(self) -> dict[str, str]:
        hashes: dict[str, str] = {}
        for ruta in self._iterar_fuentes():
            relativa = ruta.relative_to(self.proyecto_path).as_posix()
            hashes[relativa] = hashlib.sha256(ruta.read_bytes()).hexdigest()
        return hashes

    def _iterar_fuentes(self) -> list[Path]:
        if not self.proyecto_path.exists():
            return []
        rutas: list[Path] = []
        for _, glob in self.GLOBS_FUENTES.items():
            if "**" in glob:
                rutas.extend(self.proyecto_path.glob(glob))
            else:
                ruta = self.proyecto_path / glob
                if ruta.exists():
                    rutas.append(ruta)
        return sorted(p for p in rutas if p.is_file())

    def _desde_dict(self, data: dict[str, Any]) -> None:
        self._hashes = data.get("hashes", {})
        self.lugares = data.get("lugares", {})
        self.personajes = data.get("personajes", {})
        self.cronologia = data.get("cronologia", {})
        self.reglas = data.get("reglas", [])
        self.tripletas = [tuple(t) for t in data.get("tripletas", [])]

    # ------------------------------------------------------------------
    # Construcción del índice
    # ------------------------------------------------------------------
    def _construir(self) -> None:
        self._hashes = self._calcular_hashes()
        for ruta in self._iterar_fuentes():
            relativa = ruta.relative_to(self.proyecto_path).as_posix()
            texto = ruta.read_text(encoding="utf-8")
            self._parsear_archivo(relativa, texto)

    def _parsear_archivo(self, fuente: str, texto: str) -> None:
        if "personajes" in fuente.lower():
            self._parsear_personaje(fuente, texto)
        if "cronologia" in fuente.lower() or "linea_temporal" in fuente.lower():
            self._parsear_cronologia(fuente, texto)
        # Lugares y reglas pueden vivir en mundo/ o en cualquier archivo de lore.
        self._parsear_lugares(fuente, texto)
        self._parsear_reglas(fuente, texto)
        self._parsear_tripletas(fuente, texto)

    # -- Personajes ------------------------------------------------------
    def _parsear_personaje(self, fuente: str, texto: str) -> None:
        for linea in texto.splitlines():
            linea_limpia = linea.strip().lstrip("#-* ")
            match_nombre = re.match(r"(?:Nombre|nombre)\s*[:\-]\s*(.+)", linea_limpia)
            if match_nombre:
                nombre = self._normalizar_nombre(match_nombre.group(1))
                if nombre not in self.personajes:
                    alias = nombre.split()[0] if " " in nombre else ""
                    self.personajes[nombre] = {"fuente": fuente, "alias": alias}
                continue
            match_estado = re.match(r"(?:Estado|estado)\s*[:\-]\s*(.+)", linea_limpia)
            if match_estado:
                # Asigna el estado al último nombre encontrado en la ficha.
                if self.personajes:
                    ultimo = list(self.personajes.keys())[-1]
                    self.personajes[ultimo]["estado"] = self._normalizar_estado(
                        match_estado.group(1)
                    )
                continue
            # Detección de muerte en narrativa.
            match_muerte = re.search(
                r"(?:murió|falleció|muerto|asesinado|caído)\s+(?:en\s+)?([^\.\n]{0,120})",
                linea_limpia,
                re.IGNORECASE,
            )
            if match_muerte and self.personajes:
                ultimo = list(self.personajes.keys())[-1]
                self.personajes[ultimo]["estado"] = "muerto"

    def _normalizar_estado(self, estado: str) -> str:
        estado_lower = estado.lower()
        if any(p in estado_lower for p in ("muerto", "fallecido", "asesinado", "caído")):
            return "muerto"
        if any(p in estado_lower for p in ("vivo", "viv", "superviviente")):
            return "vivo"
        return estado_lower

    # -- Cronología ------------------------------------------------------
    def _parsear_cronologia(self, fuente: str, texto: str) -> None:
        for linea in texto.splitlines():
            match = re.search(
                r"(?:año\s+)?(\d{1,4})(?:\s*d\.?\s*c\.?)?\s*[:\-–]\s*(.+)",
                linea,
                re.IGNORECASE,
            )
            if match:
                anio = match.group(1)
                evento = match.group(2).strip()
                self.cronologia[anio] = evento
                # También indexamos el evento por su nombre para detectar años incorrectos.
                nombre_evento = re.split(r"[\.\-,;]", evento)[0].strip()
                if nombre_evento:
                    self.cronologia[nombre_evento.lower()] = anio

    # -- Lugares ---------------------------------------------------------
    def _parsear_lugares(self, fuente: str, texto: str) -> None:
        lineas = texto.splitlines()
        i = 0
        while i < len(lineas):
            linea = lineas[i]
            encabezado = re.match(r"^#{1,3}\s+(.+)", linea)
            campo_lugar = re.match(r"(?:Lugar|lugar|Ubicación|ubicación)\s*[:\-]\s*(.+)", linea)
            match = encabezado or campo_lugar
            if match:
                nombre_raw = match.group(1).strip()
                nombre = self._normalizar_lugar(nombre_raw)
                bloque: list[str] = []
                j = i + 1
                while j < len(lineas) and not re.match(r"^#{1,3}\s+", lineas[j]):
                    bloque.append(lineas[j])
                    j += 1
                self._indexar_lugar(fuente, nombre, "\n".join(bloque))
                i = j
                continue
            i += 1

    def _indexar_lugar(self, fuente: str, nombre: str, bloque: str) -> None:
        if nombre not in self.lugares:
            self.lugares[nombre] = {"fuente": fuente}
        bloque_lower = bloque.lower()
        destruido = any(
            p in bloque_lower
            for p in ("destruid", "destrucción", "derrumb", "en ruinas", "arrasad")
        )
        inalcanzable = any(
            p in bloque_lower
            for p in ("inalcanz", "inaccesible", "prohibido el paso", "selad")
        )
        self.lugares[nombre]["destruido"] = (
            self.lugares[nombre].get("destruido", False) or destruido
        )
        self.lugares[nombre]["inalcanzable"] = (
            self.lugares[nombre].get("inalcanzable", False) or inalcanzable
        )

    # -- Reglas ----------------------------------------------------------
    def _parsear_reglas(self, fuente: str, texto: str) -> None:
        for linea in texto.splitlines():
            linea_limpia = linea.strip().lstrip("#-* ")
            match = re.match(
                r"(?:Regla|Ley|Restricción)\s*"
                r"(?:mágica|tecnológica|de\s+\w+)?\s*[:\-]\s*(.+)",
                linea_limpia,
                re.IGNORECASE,
            )
            if not match and re.search(
                r"(?:está\s+)?prohibido|estrictamente\s+prohibido|nadie\s+puede",
                linea_limpia,
                re.IGNORECASE,
            ):
                match = re.match(r"(?:[-*]\s*)?(.+)", linea_limpia)
            if match:
                descripcion = match.group(1).strip()
                lower = descripcion.lower()
                if any(p in lower for p in ("magia", "hechizo", "conjuro", "mana")):
                    tipo = "magia"
                elif any(p in lower for p in ("tecnología", "tecnológic", "cibernético", "nano")):
                    tipo = "tecno"
                else:
                    tipo = "general"
                prohibida = any(
                    p in lower for p in ("prohibido", "imposible", "nadie puede", "no puede")
                )
                self.reglas.append(
                    {
                        "tipo": tipo,
                        "descripcion": descripcion,
                        "prohibida": prohibida,
                        "fuente": fuente,
                    }
                )

    # -- Tripletas -------------------------------------------------------
    def _parsear_tripletas(self, fuente: str, texto: str) -> None:
        patrones = [
            re.compile(r"(.+?)\s+(es|era|fue|son|será)\s+(.+)", re.IGNORECASE),
            re.compile(r"(.+?)\s+(tiene|posee|poseía|tuvo)\s+(.+)", re.IGNORECASE),
            re.compile(r"(.+?)\s+(odia|ama|mató|derrotó|salvó)\s+a\s+(.+)", re.IGNORECASE),
        ]
        for linea in texto.splitlines():
            linea_limpia = linea.strip().lstrip("#-* ")
            for patron in patrones:
                match = patron.match(linea_limpia)
                if match:
                    sujeto = match.group(1).strip()
                    rel = match.group(2).strip()
                    obj = match.group(3).strip()
                    if len(sujeto) > 2 and len(obj) > 2:
                        self.tripletas.append((sujeto, rel, obj))
                    break

    # ------------------------------------------------------------------
    # Normalización
    # ------------------------------------------------------------------
    @staticmethod
    def _normalizar_nombre(nombre: str) -> str:
        return re.sub(r"[^\w\sáéíóúüñ]", "", nombre).strip().lower()

    @staticmethod
    def _normalizar_lugar(nombre: str) -> str:
        return re.sub(r"[^\w\sáéíóúüñ]", "", nombre).strip().lower()


class CanonGuard:
    """Audita textos contra un CanonIndex."""

    VERBOS_USO_ACTIVO = (
        "llegó", "llega", "entró", "entra", "vivió", "vive", "habitó", "habita",
        "se reunió", "se reúne", "visitó", "visita", "camina", "caminó", "habla",
        "habló", "se encuentra", "se encontró", "está en", "estuvo en",
    )
    VERBOS_ACCION = (
        "camina", "caminó", "habla", "habló", "pelea", "peleó", "lucha", "luchó",
        "dispara", "disparó", "usa", "usó", "corre", "corrió", "levanta", "levantó",
        "mata", "mató", "salva", "salvó", "decide", "decidió",
    )
    CONTEXTOS_MEMORIA = (
        "recuerdo",
        "flashback",
        "memoria",
        "antes de",
        "antiguamente",
        "en el pasado",
    )

    def __init__(self, indice: CanonIndex) -> None:
        self.indice = indice

    def auditar(self, texto: str) -> CanonReport:
        fallos: list[CanonFault] = []
        fallos.extend(self._auditar_lugares(texto))
        fallos.extend(self._auditar_fechas(texto))
        fallos.extend(self._auditar_reglas(texto))
        fallos.extend(self._auditar_personajes(texto))
        return CanonReport(fallos=fallos)

    def _oraciones(self, texto: str) -> list[str]:
        return [s.strip() for s in re.split(r"(?<=[.!?])\s+", texto) if s.strip()]

    def _es_contexto_memoria(self, oracion: str) -> bool:
        lower = oracion.lower()
        return any(p in lower for p in self.CONTEXTOS_MEMORIA)

    # -- Lugares ---------------------------------------------------------
    def _auditar_lugares(self, texto: str) -> list[CanonFault]:
        fallos: list[CanonFault] = []
        for nombre, datos in self.indice.lugares.items():
            if not datos.get("destruido") and not datos.get("inalcanzable"):
                continue
            for oracion in self._oraciones(texto):
                if nombre not in oracion.lower():
                    continue
                if self._es_contexto_memoria(oracion):
                    continue
                if any(v in oracion.lower() for v in self.VERBOS_USO_ACTIVO):
                    estado = "destruido" if datos.get("destruido") else "inalcanzable"
                    fallos.append(
                        CanonFault(
                            tipo="lugar",
                            descripcion=(
                                f"El lugar '{nombre}' aparece como {estado} en el lore, "
                                f"pero el borrador lo utiliza activamente."
                            ),
                            gravedad="critico" if estado == "destruido" else "mayor",
                            fuente=datos.get("fuente", "desconocida"),
                        )
                    )
                    break  # Una falta por lugar es suficiente.
        return fallos

    # -- Fechas ----------------------------------------------------------
    def _auditar_fechas(self, texto: str) -> list[CanonFault]:
        fallos: list[CanonFault] = []
        for anio, evento in self.indice.cronologia.items():
            if anio.isdigit():
                continue
            # Las claves no numéricas son nombres de eventos indexados.
            anio_canonico = str(evento)
            for oracion in self._oraciones(texto):
                if anio not in oracion.lower():
                    continue
                match = re.search(
                    r"(?:año\s+)?(\d{1,4})(?:\s*d\.?\s*c\.?)?",
                    oracion,
                    re.IGNORECASE,
                )
                if match:
                    anio_texto = match.group(1)
                    if anio_texto != anio_canonico:
                        fallos.append(
                            CanonFault(
                                tipo="fecha",
                                descripcion=(
                                    f"El evento '{anio}' está datado en el año {anio_canonico} "
                                    f"en la cronología, pero el borrador lo sitúa en {anio_texto}."
                                ),
                                gravedad="mayor",
                                fuente="linea_temporal/cronologia.md",
                            )
                        )
                        break
        return fallos

    # -- Reglas ----------------------------------------------------------
    def _auditar_reglas(self, texto: str) -> list[CanonFault]:
        fallos: list[CanonFault] = []
        for regla in self.indice.reglas:
            if not regla.get("prohibida"):
                continue
            descripcion = regla["descripcion"].lower()
            # Extraemos el sujeto/objeto prohibido: términos clave de la regla.
            terminos = self._extraer_terminos_prohibidos(descripcion)
            for oracion in self._oraciones(texto):
                lower = oracion.lower()
                if not any(t in lower for t in terminos):
                    continue
                if self._verbos_de_uso(lower):
                    fallos.append(
                        CanonFault(
                            tipo="regla",
                            descripcion=(
                                "El borrador parece violar la regla canónica: "
                                f"'{regla['descripcion']}'."
                            ),
                            gravedad="critico",
                            fuente=regla.get("fuente", "desconocida"),
                        )
                    )
                    break
        return fallos

    def _extraer_terminos_prohibidos(self, descripcion: str) -> list[str]:
        terminos: list[str] = []
        # Palabras después de "usar", "utilizar", "conjurar".
        match = re.search(
            r"(?:usar|utilizar|conjurar|practicar|emplear)\s+"
            r"(.+?)(?:\s+(?:es|está|estrictamente|queda))?\s*$",
            descripcion,
        )
        if match:
            fragmento = match.group(1)
            terminos = [
                re.sub(r"[^\w\sáéíóúüñ]+", "", t.strip().lower())
                for t in re.split(r"[,;y]", fragmento)
                if len(t.strip()) > 2
            ]
        # Fallback: sustantivos relevantes (magia, sangre, etc.).
        if not terminos:
            terminos = [
                t
                for t in re.findall(r"\b\w{3,}\b", descripcion)
                if t
                not in {
                    "que",
                    "porque",
                    "para",
                    "está",
                    "prohibido",
                    "imposible",
                    "nadie",
                    "puede",
                }
            ]
        return terminos

    def _verbos_de_uso(self, lower: str) -> bool:
        return any(
            v in lower
            for v in (
                "usó",
                "usa",
                "utilizó",
                "utiliza",
                "conjuró",
                "conjura",
                "lanzó",
                "lanza",
                "empleó",
                "emplea",
            )
        )

    # -- Personajes ------------------------------------------------------
    def _auditar_personajes(self, texto: str) -> list[CanonFault]:
        fallos: list[CanonFault] = []
        for nombre, datos in self.indice.personajes.items():
            if datos.get("estado") != "muerto":
                continue
            alias = datos.get("alias", "")
            for oracion in self._oraciones(texto):
                lower = oracion.lower()
                if nombre not in lower and (not alias or alias not in lower):
                    continue
                if self._es_contexto_memoria(oracion):
                    continue
                if any(v in lower for v in self.VERBOS_ACCION):
                    display = nombre.title()
                    fallos.append(
                        CanonFault(
                            tipo="personaje",
                            descripcion=(
                                f"El personaje '{display}' está registrado como muerto, "
                                "pero el borrador lo muestra actuando sin explicación."
                            ),
                            gravedad="critico",
                            fuente=datos.get("fuente", "desconocida"),
                        )
                    )
                    break
        return fallos


# ----------------------------------------------------------------------
# Helper de integración (expuesto para futura fase 3 / autopilot)
# ----------------------------------------------------------------------
def preauditar_capitulo(
    proyecto: str,
    arco: str,
    capitulo: str,
    texto: str,
    root_dir: Path | None = None,
    llm_client: Any | None = None,
) -> CanonReport:
    """Construye el índice del proyecto y audita el texto de un capítulo."""
    indice = CanonIndex(proyecto, root_dir=root_dir, llm_client=llm_client)
    guard = CanonGuard(indice)
    return guard.auditar(texto)
