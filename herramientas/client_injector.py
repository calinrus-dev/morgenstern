"""
MORGENSTERN — Client Injector

Reescritura quirúrgica a partir de las notas de cambios del cliente.
No regenera todo el capítulo desde cero; inyecta modificaciones precisas
sobre la última versión aprobada o generada.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from herramientas import config
from herramientas import paths as paths_mod
from herramientas.providers import LLMClient, RespuestaLLM, cargar_system_prompt, crear_cliente_llm
from herramientas.services import GitCheckpointService
from herramientas.services.artifact_service import siguiente_version_texto, ultima_version_texto

SYSTEM_PROMPT_REESCRITURA = """\
You are a surgical revision editor for MORGENSTERN.
You receive a Spanish chapter and a list of precise client change requests.
Your job is to rewrite ONLY the necessary parts to satisfy each request,
preserving the voice, rhythm, and continuity of the rest of the text.

Rules:
1. Output is strictly Spanish Markdown.
2. Do not explain your changes. Return only the revised chapter.
3. Keep all unchanged scenes identical unless the request explicitly touches them.
4. Maintain em-dash dialogue typography and the existing heading structure.
5. If a request is impossible or contradicts canon, silently ignore it and continue.
"""


class ClientInjector:
    def __init__(
        self,
        proyecto: str,
        *slugs: str,
        proveedor_llm: str | None = None,
        llm_client: LLMClient | None = None,
        instrucciones: str | None = None,
    ):
        if len(slugs) < 1:
            raise ValueError("Se requiere al menos un slug de nivel.")
        self.proyecto = proyecto
        self.slugs = slugs
        self.arco = slugs[0]
        self.capitulo = slugs[-1]
        self.capitulo_id = "_".join(slugs)
        self.ruta_capitulo = paths_mod.ruta_nivel_hoja(
            proyecto, *slugs, root_dir=config.ROOT_DIR
        )
        self.llm_client: LLMClient = llm_client or crear_cliente_llm(proveedor_llm)
        self.instrucciones = instrucciones

    def _ultimo_texto(self) -> Path:
        ultima = ultima_version_texto(self.ruta_capitulo)
        if ultima is None:
            raise FileNotFoundError(
                f"No hay texto previo para {self.proyecto} :: {self.capitulo_id}"
            )
        return ultima

    def _cargar_cambios(self) -> str:
        ruta = self.ruta_capitulo / "cambios_cliente.txt"
        if not ruta.exists():
            return ""
        return ruta.read_text(encoding="utf-8").strip()

    def _construir_prompt(self, texto: str, cambios: str) -> str:
        instrucciones = (
            "Aplica los cambios solicitados de forma quirúrgica. "
            "Devuelve el capítulo completo revisado en español, sin metatexto."
        )
        partes = [
            f"[TEXTO_ACTUAL]\n{texto}",
            f"[CAMBIOS_DEL_CLIENTE]\n{cambios}",
        ]
        if self.instrucciones:
            partes.append(f"[INSTRUCCIONES_ADICIONALES]\n{self.instrucciones}")
        partes.append(f"[INSTRUCCIONES]\n{instrucciones}")
        return "\n\n".join(partes)

    async def inyectar(self) -> Path:
        cambios = self._cargar_cambios()
        if not cambios:
            raise ValueError("No hay cambios del cliente para inyectar.")

        # Checkpoint automático antes de la reescritura quirúrgica.
        GitCheckpointService(self.proyecto).checkpoint(
            f"pre-inject {self.arco}/{self.capitulo}"
        )

        ruta_texto = self._ultimo_texto()
        texto_actual = ruta_texto.read_text(encoding="utf-8")

        prompt = self._construir_prompt(texto_actual, cambios)
        system = cargar_system_prompt("reescritura", self.proyecto, config.ROOT_DIR)
        # Enriquecemos el system prompt con las reglas quirúrgicas.
        system += "\n\n" + SYSTEM_PROMPT_REESCRITURA

        respuesta: RespuestaLLM = await self.llm_client.generate(system, prompt)

        # Versionado secuencial unificado con ArtifactService.
        version = siguiente_version_texto(self.ruta_capitulo)
        ruta_nueva = self.ruta_capitulo / f"texto_v{version:03d}.md"
        ruta_nueva.write_text(respuesta.texto, encoding="utf-8")

        # Marcar los cambios como aplicados renombrando el archivo.
        ruta_cambios = self.ruta_capitulo / "cambios_cliente.txt"
        ruta_aplicados = self.ruta_capitulo / f"cambios_cliente_aplicados_v{version}.txt"
        ruta_cambios.rename(ruta_aplicados)
        # Recrear vacío para futuros cambios.
        ruta_cambios.write_text("", encoding="utf-8")

        return ruta_nueva


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Client Injector MORGENSTERN")
    parser.add_argument("--proyecto", type=str, required=True)
    parser.add_argument("--arco", type=str, required=True)
    parser.add_argument("--capitulo", type=str, required=True)
    parser.add_argument(
        "--proveedor",
        type=str,
        default=os.getenv("LLM_PROVIDER", "kimi"),
        choices=["kimi", "openai", "mock"],
    )
    return parser.parse_args()


async def main_async() -> None:
    args = _parse_args()
    injector = ClientInjector(
        args.proyecto, args.arco, args.capitulo, proveedor_llm=args.proveedor
    )
    ruta = await injector.inyectar()
    print(f"Reescritura quirúrgica guardada en: {ruta}")


def main() -> None:
    import asyncio

    asyncio.run(main_async())


if __name__ == "__main__":
    main()
