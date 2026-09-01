"""Capa de aplicación de MORGENSTERN.

Orquesta los servicios del motor para los casos de uso del CLI y el agente.
Reemplaza progresivamente a la antigua capa de servicios TUI y al uso directo de
`herramientas/orquestador.py` desde la interfaz.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any

from herramientas import config as app_config
from herramientas import paths as paths_mod
from herramientas.audio_pipeline import PipelineAudio
from herramientas.compilador import CompiladorEPUB
from herramientas.providers import LLMClient, RespuestaLLM, cargar_system_prompt, crear_cliente_llm
from herramientas.services.artifact_service import (
    ArtifactService,
    ultima_version_texto,
    versiones_texto,
)
from herramientas.services.autopilot_planner import AutopilotPlanner
from herramientas.services.context_builder import ContextBuilder
from herramientas.services.context_shield import ContextShield
from herramientas.services.cost_matrix import calcular_coste_exacto
from herramientas.services.models import Artifact, ValidationResult
from herramientas.services.multi_agent_audit import MultiAgentAuditor
from herramientas.services.structure_service import StructureService
from herramientas.services.telemetry import get_collector
from herramientas.services.work_schema import cargar_esquema_proyecto
from herramientas.utils.validation import validar_slug
from herramientas.video_pipeline import PipelineVideo

logger = logging.getLogger("morgenstern.services.application_service")


class ApplicationServiceError(Exception):
    """Error controlado de la capa de aplicación."""


class _DefaultConfig:
    """Resuelve rutas y parámetros por defecto para entregables."""

    @staticmethod
    def ruta_epub(proyecto: str, *slugs: str) -> Path:
        sufijo = f"_{'_'.join(slugs)}" if slugs else ""
        return (
            app_config.ROOT_DIR
            / "proyectos"
            / proyecto
            / "distribucion"
            / "epub"
            / f"{proyecto}{sufijo}.epub"
        )

    @staticmethod
    def ruta_md(proyecto: str, *slugs: str) -> Path:
        sufijo = f"_{'_'.join(slugs)}" if slugs else ""
        return (
            app_config.ROOT_DIR
            / "proyectos"
            / proyecto
            / "distribucion"
            / "md"
            / f"{proyecto}{sufijo}.md"
        )


class ApplicationService:
    """Servicio de aplicación que orquesta el motor de producción."""

    def __init__(
        self,
        proyecto: str,
        *,
        llm_client: LLMClient | None = None,
    ) -> None:
        self.proyecto = validar_slug(proyecto, "proyecto")
        self._llm_client = llm_client or crear_cliente_llm()
        self._context_shield = ContextShield(
            modelo=getattr(self._llm_client, "model", None),
            llm_client=self._llm_client,
        )

    # ── Generación de contenido ──────────────────────────────────────────────

    async def generar_borrador(
        self,
        *slugs: str,
        negative_constraints: list[str] | None = None,
        temperatura: float | None = None,
        proveedor_llm: str | None = None,
    ) -> Artifact:
        """Genera un borrador literario y lo deja en staging como artefacto.

        Acepta ``*slugs`` para soportar cualquier esquema estructural. Para una
        novela se invoca con ``generar_borrador(arco, capitulo)``.

        Si el texto recibido no supera la validación de completitud, reintenta
        automáticamente inyectando constraints correctivos. El número máximo de
        intentos se controla con ``MORGENSTERN_GENERAR_MAX_INTENTOS`` (default 3).
        """
        from herramientas.validadores import ValidadorMorgenstern

        if not slugs:
            raise ApplicationServiceError("Se requiere al menos un slug de nivel.")
        slugs = tuple(validar_slug(s, f"nivel_{i}") for i, s in enumerate(slugs))
        schema = cargar_esquema_proyecto(
            self.proyecto, root_dir=app_config.ROOT_DIR
        )
        if len(slugs) != len(schema.niveles):
            raise ApplicationServiceError(
                f"El esquema '{schema.slug}' requiere {len(schema.niveles)} niveles, "
                f"se recibieron {len(slugs)}: {slugs}"
            )
        nivel_hoja = schema.nivel_hoja()
        marcador_resumen = f"<!-- RESUMEN_{nivel_hoja.slug.upper()} -->"
        display_id = "/".join(slugs)

        llm_client = self._llm_client
        if proveedor_llm:
            llm_client = crear_cliente_llm(proveedor_llm)

        max_intentos = max(
            1,
            int(os.getenv("MORGENSTERN_GENERAR_MAX_INTENTOS", "3")),
        )
        extras_constraints = list(negative_constraints) if negative_constraints else []
        ultimo_texto = ""
        ultimos_fallos: list[str] = []

        for intento in range(1, max_intentos + 1):
            contexto = ContextBuilder(self.proyecto).construir(*slugs)
            extras = self._construir_extras(extras_constraints, temperatura)
            if extras:
                contexto += "\n\n" + extras

            system = cargar_system_prompt("redactor", self.proyecto, app_config.ROOT_DIR)
            prompt = self._context_shield.proteger_texto(contexto)
            respuesta = await llm_client.generate(system, prompt)
            ultimo_texto = respuesta.texto

            coste_usd = self._coste_respuesta(respuesta, llm_client=llm_client)
            get_collector().record_llm_call(
                tokens_in=respuesta.tokens_entrada,
                tokens_out=respuesta.tokens_salida,
                cost_usd=coste_usd,
                modelo=respuesta.modelo,
                tokens_reasoning=getattr(respuesta, "tokens_razonamiento", 0) or 0,
            )

            ok_completitud, fallos_completitud = ValidadorMorgenstern.validar_completitud(
                ultimo_texto, esquema=schema
            )
            if ok_completitud:
                artifact_service = ArtifactService(self.proyecto)
                return artifact_service.crear_artefacto(
                    *slugs,
                    tipo="redaccion",
                    contenido=ultimo_texto,
                    coste_usd=coste_usd,
                    tokens_in=respuesta.tokens_entrada,
                    tokens_out=respuesta.tokens_salida,
                )

            ultimos_fallos = fallos_completitud
            logger.warning(
                "Nivel %s incompleto en intento %d/%d: %s",
                display_id,
                intento,
                max_intentos,
                "; ".join(fallos_completitud),
            )
            extras_constraints.extend(
                [
                    f"No truncar el {nivel_hoja.etiqueta.lower()}. "
                    "Completa todos los beats del resumen.",
                    f"El {nivel_hoja.etiqueta.lower()} debe terminar con el bloque "
                    f"{marcador_resumen}.",
                    f"Corregir los siguientes fallos detectados: "
                    f"{'; '.join(fallos_completitud)}.",
                ]
            )

        raise ApplicationServiceError(
            f"No se pudo generar un nivel completo para {display_id} "
            f"tras {max_intentos} intentos. Últimos fallos: {'; '.join(ultimos_fallos)}"
        )

    async def auditar_capitulo(
        self,
        *slugs: str,
        usar_multi_agente: bool | None = None,
        proveedor_llm: str | None = None,
    ) -> str:
        """Audita un nivel hoja y devuelve el análisis textual.

        Acepta ``*slugs`` para soportar cualquier esquema estructural.
        """
        if not slugs:
            raise ApplicationServiceError("Se requiere al menos un slug de nivel.")
        slugs = tuple(validar_slug(s, f"nivel_{i}") for i, s in enumerate(slugs))

        if usar_multi_agente is None:
            usar_multi_agente = os.getenv("MORGENSTERN_USE_MULTI_AGENT_AUDIT", "").lower() == "true"

        llm_client = self._llm_client
        if proveedor_llm:
            llm_client = crear_cliente_llm(proveedor_llm)

        if usar_multi_agente:
            return await self._auditar_multi_agente(*slugs, llm_client=llm_client)

        contexto = ContextBuilder(self.proyecto).construir(*slugs)
        system = cargar_system_prompt("auditor_narrativo", self.proyecto, app_config.ROOT_DIR)
        prompt = self._context_shield.proteger_texto(contexto)
        respuesta = await llm_client.generate(system, prompt)
        get_collector().record_llm_call(
            tokens_in=respuesta.tokens_entrada,
            tokens_out=respuesta.tokens_salida,
            cost_usd=self._coste_respuesta(respuesta, llm_client=llm_client),
            modelo=respuesta.modelo,
            tokens_reasoning=getattr(respuesta, "tokens_razonamiento", 0) or 0,
        )
        return respuesta.texto

    async def _auditar_multi_agente(
        self,
        *slugs: str,
        llm_client: LLMClient | None = None,
    ) -> str:
        ruta_cap = paths_mod.ruta_nivel_hoja(
            self.proyecto, *slugs, root_dir=app_config.ROOT_DIR
        )
        ultimo = ultima_version_texto(ruta_cap)
        display_id = "/".join(slugs)
        if ultimo is None:
            raise ApplicationServiceError(
                f"No hay texto para auditar en {display_id}"
            )
        texto = ultimo.read_text(encoding="utf-8")

        auditor = MultiAgentAuditor(
            llm_client=llm_client or self._llm_client,
            proyecto=self.proyecto,
            slugs=slugs,
        )
        resultado = await auditor.auditar(texto)
        lineas = [
            "## Veredicto del panel",
            "APROBADO" if resultado.aprobado else "RECHAZADO",
            "",
        ]
        if resultado.fallos:
            lineas.extend(
                ["## Problemas detectados", *(f"- {f}" for f in resultado.fallos), ""]
            )
        if resultado.metadata:
            metadata_json = json.dumps(resultado.metadata, ensure_ascii=False, indent=2)
            lineas.extend(["## Metadata", f"```json\n{metadata_json}\n```", ""])
        return "\n".join(lineas)

    async def reescribir_capitulo(
        self,
        *slugs: str,
        instrucciones: str | None = None,
    ) -> Path:
        """Aplica cambios quirúrgicos del cliente sobre la última versión del nivel hoja."""
        from herramientas.client_injector import ClientInjector

        if not slugs:
            raise ApplicationServiceError("Se requiere al menos un slug de nivel.")
        slugs = tuple(validar_slug(s, f"nivel_{i}") for i, s in enumerate(slugs))

        injector = ClientInjector(
            self.proyecto,
            *slugs,
            proveedor_llm=getattr(self._llm_client, "proveedor", None),
            instrucciones=instrucciones or None,
        )
        return await injector.inyectar()

    async def redactar_capitulo(
        self,
        *slugs: str,
        proveedor_llm: str | None = None,
    ) -> None:
        """Orquesta la escritura de un nivel hoja (escritura directa, legacy).

        Solo soporta esquemas de novela (arco + capítulo) por compatibilidad.
        """
        from herramientas.orquestador import MotorMorgenstern

        if not slugs:
            raise ApplicationServiceError("Se requiere al menos un slug de nivel.")
        slugs = tuple(validar_slug(s, f"nivel_{i}") for i, s in enumerate(slugs))
        if len(slugs) != 2:
            raise ApplicationServiceError(
                "redactar_capitulo solo soporta esquemas arco/capítulo."
            )
        motor = MotorMorgenstern(num_workers=1, proveedor_llm=proveedor_llm)
        await motor.procesar_capitulo(
            self.proyecto,
            slugs[0],
            slugs[1],
            "escritura",
            skip_auditoria=True,
        )

    async def planificar_autopilot(self, objetivo: str) -> list[dict[str, Any]]:
        """Genera un plan de tareas para el piloto automático."""
        planner = AutopilotPlanner(self.proyecto, llm_client=self._llm_client)
        return await planner.planificar(objetivo)

    # ── Validación ───────────────────────────────────────────────────────────

    def validar_capitulo(
        self,
        *slugs: str,
        limite_tokens: int | None = None,
    ) -> ValidationResult:
        """Valida un nivel hoja según las reglas del motor.

        Acepta ``*slugs`` para soportar cualquier esquema estructural.
        """
        from herramientas.validadores import ValidadorMorgenstern

        if not slugs:
            raise ApplicationServiceError("Se requiere al menos un slug de nivel.")
        slugs = tuple(validar_slug(s, f"nivel_{i}") for i, s in enumerate(slugs))

        if limite_tokens is None:
            limite_tokens = int(os.getenv("CONTEXT_TOKEN_BUDGET", "128000"))
        resultado = ValidadorMorgenstern().validar_nivel(
            self.proyecto, *slugs, limite_tokens=limite_tokens
        )
        assert isinstance(resultado, ValidationResult)
        return resultado

    @staticmethod
    def validar_proyecto(ruta_proyecto: str | Path) -> bool:
        """Valida la estructura de un proyecto."""
        from herramientas.validadores import ValidadorMorgenstern

        ok, _ = ValidadorMorgenstern.validar_estructura_ip(ruta_proyecto)
        return ok

    # ── Estructura del proyecto ──────────────────────────────────────────────

    @staticmethod
    def crear_proyecto(
        slug: str,
        nombre: str | None = None,
        genero: str = "fantasia",
        tono: str = "oscuro",
        estilo: str = "tercera_persona_cercana",
        pov: str = "tercera_persona",
        publico: str = "adulto_joven",
        longitud: str = "novela_estandar",
        subgenero: str = "",
        **kwargs: Any,
    ) -> Path:
        """Crea un nuevo proyecto/IP desde cero."""
        return StructureService().init_project(
            slug=slug,
            nombre=nombre,
            genero=genero,
            tono=tono,
            estilo=estilo,
            pov=pov,
            publico=publico,
            longitud=longitud,
            subgenero=subgenero,
            **kwargs,
        )

    def crear_arco(
        self,
        slug: str,
        titulo: str,
        tipo_arco: str = "desarrollo",
    ) -> Path:
        """Crea un nuevo arco narrativo dentro del proyecto activo."""
        return StructureService(self.proyecto).create_arc(
            proyecto=self.proyecto,
            slug=validar_slug(slug, "arco"),
            titulo=titulo,
            tipo_arco=tipo_arco,
        )

    def crear_capitulo(
        self,
        arco: str,
        slug: str,
        titulo: str,
        beat: str = "desarrollo",
        tension: int = 5,
        emocion: str = "inquietud",
    ) -> Path:
        """Crea un nuevo capítulo dentro de un arco del proyecto activo."""
        return StructureService(self.proyecto).create_chapter(
            proyecto=self.proyecto,
            arco=validar_slug(arco, "arco"),
            slug=validar_slug(slug, "capítulo"),
            titulo=titulo,
            beat=beat,
            tension=tension,
            emocion=emocion,
        )

    def crear_nivel(
        self,
        *slugs_padres: str,
        slug: str,
        titulo: str,
        **datos: Any,
    ) -> Path:
        """Crea un nivel estructural genérico según el esquema del proyecto.

        Args:
            *slugs_padres: slugs de los niveles padre, en orden jerárquico.
            slug: slug del nuevo nivel.
            titulo: título visible del nuevo nivel.
            **datos: datos adicionales (beat, tensión, etc.).
        """
        return StructureService(self.proyecto).create_level(
            self.proyecto,
            *slugs_padres,
            slug=validar_slug(slug, "nivel"),
            titulo=titulo,
            **datos,
        )

    def crear_personaje(
        self,
        nombre: str,
        rol: str = "secundario",
        **datos: Any,
    ) -> Path:
        """Crea una ficha de personaje modular dentro del proyecto activo."""
        return StructureService(self.proyecto).create_character(
            proyecto=self.proyecto,
            nombre=nombre,
            rol=rol,
            **datos,
        )

    # ── Compilación y exportación ────────────────────────────────────────────

    def compilar(
        self,
        *slugs: str,
        arco: str | None = None,
        capitulo: str | None = None,
        titulo: str | None = None,
        autor: str = "MORGENSTERN",
    ) -> Path:
        """Compila la obra, un arco o un capítulo a EPUB.

        Acepta ``*slugs`` para filtrar por cualquier esquema estructural. Los
        parámetros ``arco`` y ``capitulo`` se mantienen como atajos para novelas.
        """
        slugs_filtro = self._resolver_slugs_legacy(*slugs, arco=arco, capitulo=capitulo)

        if slugs_filtro:
            ruta_salida = _DefaultConfig.ruta_epub(self.proyecto, *slugs_filtro)
            titulo = titulo or f"{self.proyecto} — {' / '.join(slugs_filtro)}"
        else:
            ruta_salida = _DefaultConfig.ruta_epub(self.proyecto)
            titulo = titulo or self.proyecto

        ruta_salida.parent.mkdir(parents=True, exist_ok=True)
        compilador = CompiladorEPUB(
            proyecto=self.proyecto,
            titulo=titulo,
            autor=autor,
            arco=arco,
            capitulo=capitulo,
            slugs=slugs_filtro,
        )
        return compilador.compilar(ruta_salida)

    def exportar_markdown(
        self,
        *slugs: str,
        arco: str | None = None,
        capitulo: str | None = None,
        titulo: str | None = None,
        autor: str = "MORGENSTERN",
    ) -> Path:
        """Exporta la obra, un arco o un capítulo a Markdown.

        Acepta ``*slugs`` para filtrar por cualquier esquema estructural. Los
        parámetros ``arco`` y ``capitulo`` se mantienen como atajos para novelas.
        """
        slugs_filtro = self._resolver_slugs_legacy(*slugs, arco=arco, capitulo=capitulo)

        compilador = CompiladorEPUB(
            proyecto=self.proyecto,
            titulo=titulo or self.proyecto,
            autor="",
            arco=arco,
            capitulo=capitulo,
            slugs=slugs_filtro,
        )
        capitulos = compilador._listar_capitulos()
        if not capitulos:
            raise ApplicationServiceError("No hay capítulos procesados para exportar.")

        ruta_salida = _DefaultConfig.ruta_md(self.proyecto, *slugs_filtro)
        ruta_salida.parent.mkdir(parents=True, exist_ok=True)

        lineas: list[str] = [f"# {titulo or self.proyecto}", ""]
        if autor:
            lineas.extend([f"**Autor:** {autor}", ""])

        for idx, ruta in enumerate(capitulos, start=1):
            texto = ruta.read_text(encoding="utf-8")
            lineas.append(texto)
            if idx < len(capitulos):
                lineas.extend(["", "---", ""])

        ruta_salida.write_text("\n".join(lineas), encoding="utf-8")
        return ruta_salida

    # ── Audio / vídeo ────────────────────────────────────────────────────────

    async def renderizar_audio(self) -> list[Path]:
        """Renderiza el audiolibro del proyecto."""
        pipeline = PipelineAudio(self.proyecto)
        return await asyncio.to_thread(pipeline.renderizar)

    async def renderizar_video(
        self,
        audio: Path | None = None,
        visuales: Path | None = None,
    ) -> Path:
        """Renderiza el vídeo/trailer del proyecto."""
        pipeline = PipelineVideo(self.proyecto, audio=audio, visuales=visuales)
        return await asyncio.to_thread(pipeline.renderizar)

    # ── Entregables ──────────────────────────────────────────────────────────

    async def exportar_entregables(
        self,
        formatos: set[str] | None = None,
        *,
        titulo: str | None = None,
        autor: str = "MORGENSTERN",
    ) -> dict[str, Any]:
        """Exporta EPUB, audio y/o vídeo según los formatos solicitados."""
        from herramientas.services.delivery_pipeline import DeliveryPipeline

        formatos = formatos or {"epub", "audio", "video"}
        pipeline = DeliveryPipeline(proyecto=self.proyecto, titulo=titulo, autor=autor)
        resultado = await pipeline.exportar(formatos=formatos)
        return resultado

    # ── Utilidades ───────────────────────────────────────────────────────────

    @staticmethod
    def _resolver_slugs_legacy(
        *slugs: str,
        arco: str | None = None,
        capitulo: str | None = None,
    ) -> tuple[str, ...]:
        """Normaliza ``*slugs`` o los atajos legacy ``arco``/``capitulo``."""
        if slugs:
            return tuple(validar_slug(s, f"nivel_{i}") for i, s in enumerate(slugs))
        if arco and capitulo:
            return (validar_slug(arco, "arco"), validar_slug(capitulo, "capítulo"))
        if arco:
            return (validar_slug(arco, "arco"),)
        return ()

    @staticmethod
    def _construir_extras(
        negative_constraints: list[str] | None,
        temperatura: float | None,
    ) -> str:
        bloques: list[str] = []
        if negative_constraints:
            bloques.append(
                "[RESTRICCIONES_NEGATIVAS]\nNo incluyas, repitas ni contradigas lo siguiente:\n"
                + "\n".join(f"- {c}" for c in negative_constraints)
            )
        if temperatura is not None:
            bloques.append(
                f"[CONTROL_DE_CREATIVIDAD]\nAjusta la generación a baja creatividad "
                f"(temperatura objetivo {temperatura}). Prioriza coherencia, fidelidad al lore "
                "y corrección de los fallos señalados sobre originalidad."
            )
        return "\n\n".join(bloques)

    def _coste_respuesta(
        self,
        respuesta: RespuestaLLM,
        llm_client: LLMClient | None = None,
    ) -> float:
        cliente = llm_client or self._llm_client
        proveedor = getattr(cliente, "proveedor", "mock")
        modelo = getattr(cliente, "model", "mock")
        return calcular_coste_exacto(
            proveedor,
            modelo,
            respuesta.tokens_entrada,
            respuesta.tokens_salida,
        )

    @staticmethod
    def listar_proyectos() -> list[Path]:
        """Devuelve los directorios de proyecto válidos ordenados.

        Filtra plantillas (prefijo ``_``), directorios de prueba
        (``test*``) y carpetas sin señales mínimas de proyecto.
        """
        if not app_config.PROYECTOS_DIR.exists():
            return []
        return sorted(
            p
            for p in app_config.PROYECTOS_DIR.iterdir()
            if p.is_dir() and ApplicationService._es_directorio_proyecto(p)
        )

    @staticmethod
    def _es_directorio_proyecto(ruta: Path) -> bool:
        """Indica si un directorio tiene pinta de ser un proyecto real."""
        nombre = ruta.name
        if nombre.startswith("_") or nombre.startswith("."):
            return False
        if "test" in nombre.lower():
            return False
        # Señales mínimas de proyecto: config o estructura de niveles.
        # ``.agentes`` no cuenta porque se crea en runtime y puede dejar
        # directorios huérfanos de prueba.
        senales = (
            ruta / "config_proyecto.md",
            ruta / "arcos",
            ruta / "partes",
        )
        return any(s.exists() for s in senales)

    def estado_capitulo(
        self,
        *slugs: str,
        arco: str | None = None,
        capitulo: str | None = None,
    ) -> dict[str, Any]:
        """Devuelve metadatos del último checkpoint y versiones de un nivel hoja."""
        slugs_filtro = self._resolver_slugs_legacy(*slugs, arco=arco, capitulo=capitulo)
        if not slugs_filtro:
            raise ApplicationServiceError("Se requiere al menos un slug de nivel.")
        ruta_cap = paths_mod.ruta_nivel_hoja(
            self.proyecto, *slugs_filtro, root_dir=app_config.ROOT_DIR
        )
        ruta_checkpoints = (
            app_config.ROOT_DIR / "proyectos" / self.proyecto / ".agentes" / "checkpoints"
        )
        checkpoint_id = "_".join(slugs_filtro)
        checkpoint = ruta_checkpoints / f"{checkpoint_id}.json"
        estado: dict[str, Any] = {
            "existe": ruta_cap.exists(),
            "versiones": [],
            "checkpoint": None,
        }
        if ruta_cap.exists():
            # Orden descendente por número de versión (tolerante a legacy ns).
            estado["versiones"] = [v.name for v in reversed(versiones_texto(ruta_cap))]
        if checkpoint.exists():
            try:
                estado["checkpoint"] = json.loads(checkpoint.read_text(encoding="utf-8"))
            except Exception as exc:
                estado["checkpoint_error"] = str(exc)
        return estado

    @staticmethod
    def resumen_texto(ruta: Path, max_chars: int = 2000) -> str:
        """Lee un archivo Markdown y devuelve un fragmento seguro."""
        if not ruta.exists():
            return ""
        texto = ruta.read_text(encoding="utf-8")
        return texto if len(texto) <= max_chars else texto[:max_chars] + "\n\n..."
