"""Proveedor de comandos para la paleta integrada de MORGENSTERN."""

from __future__ import annotations

from typing import Any

from textual.command import DiscoveryHit, Hit, Provider


class MorgenCommandProvider(Provider):
    """Lista todos los comandos slash de MORGENSTERN con ayuda integrada."""

    COMANDOS: list[tuple[str, str, bool]] = [
        ("/help", "Muestra la ayuda completa", False),
        ("/info", "Versión y especificaciones del sistema", False),
        ("/clear", "Limpia la consola", False),
        ("/prueba", "Prueba de integración y diagnóstico de Kimi", False),
        ("/sesiones", "Gestión interactiva de sesiones de chat", False),
        ("/adjuntar", "Adjunta un archivo al chat asíncronamente", False),
        ("/config", "Configuración de entorno relevante", False),
        ("/reload", "Recarga el explorador de proyectos", False),
        ("/tema", "Cambia entre modo claro y oscuro", False),
        ("/init", "Crea un nuevo proyecto", True),
        ("/arco", "Crea un arco narrativo", True),
        ("/capitulo", "Crea un capítulo", True),
        ("/personaje", "Crea un personaje", True),
        ("/find", "Busca nodos en el explorador", True),
        ("/chat", "Envía un mensaje al agente o gestiona sesiones", True),
        ("/stream", "Chat con streaming de tokens", True),
        ("/system", "Edita el system prompt del proyecto", False),
        ("/redactar", "Orquesta el capítulo activo", False),
        ("/inyectar", "Aplica cambios del cliente al capítulo activo", False),
        ("/auditar", "Audita el capítulo activo", False),
        ("/validar", "Valida el capítulo activo", False),
        ("/compilar", "Compila el proyecto activo a EPUB", False),
        ("/audio", "Renderiza audio del proyecto activo", False),
        ("/video", "Renderiza video del proyecto activo", False),
        ("/exportar", "Exporta capítulo, arco u obra a EPUB o Markdown", True),
        ("/artefactos", "Lista artefactos en staging", False),
        ("/aceptar", "Aplica un artefacto al capítulo", True),
        ("/denegar", "Rechaza un artefacto", True),
        ("/modificar", "Guarda feedback para refinar un artefacto", True),
        ("/revert", "Deshace la aplicación de un artefacto", True),
        ("/plan", "Activa modo planificador", True),
        ("/auto", "Ejecuta tareas aprobadas", False),
        ("/stop", "Detiene el piloto automático", False),
        ("/resumen", "Resumen del nodo activo", False),
        ("/personajes", "Lista personajes del proyecto activo", False),
        ("/mundo", "Lista archivos de mundo del proyecto activo", False),
        ("/status", "Cuadro de mandos del proyecto activo", False),
        ("/costes", "Tokens e iteraciones consumidas", False),
        ("/dashboard", "Dashboard de producción y presupuesto", False),
        ("/guardar", "Fuerza el guardado del chat activo", False),
        ("/compactar", "Compacta manualmente la memoria del chat", False),
        ("/limpiar_chat", "Limpia el historial de chat visible", False),
    ]

    async def discover(self) -> Any:
        """Comandos mostrados por defecto al abrir la paleta."""
        for nombre, ayuda, _ in self.COMANDOS:
            yield DiscoveryHit(
                display=nombre,
                command=self._build_callback(nombre),
                text=nombre,
                help=ayuda,
            )

    async def search(self, query: str) -> Any:
        """Filtra comandos según la entrada del usuario."""
        matcher = self.matcher(query)
        for nombre, ayuda, _ in self.COMANDOS:
            score = matcher.match(nombre)
            if score > 0:
                yield Hit(
                    score,
                    nombre,
                    self._build_callback(nombre),
                    text=nombre,
                    help=ayuda,
                )

    def _build_callback(self, comando: str):
        """Devuelve el callback que ejecutará el comando seleccionado."""
        def callback() -> None:
            app: Any = self.app
            if comando in {"/help", "/info", "/clear", "/config", "/reload",
                           "/tema", "/redactar", "/inyectar", "/auditar",
                           "/validar", "/compilar", "/audio", "/video",
                           "/artefactos", "/auto", "/stop", "/resumen",
                           "/personajes", "/mundo", "/status", "/costes",
                           "/dashboard", "/guardar", "/compactar",
                           "/limpiar_chat", "/system", "/prueba",
                           "/sesiones", "/adjuntar"}:
                app._procesar_comando(comando)
            else:
                app._focus_command_with_text(f"{comando} ")

        return callback
