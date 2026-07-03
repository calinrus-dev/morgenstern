# AGENTS.md — Reglas para agentes de código en MORGENSTERN

## Alcance y arquitectura

MORGENSTERN es un monorepo industrial que separa estrictamente:

- **`/herramientas/`**: Código reutilizable, motor de producción, validadores y pipelines.
- **`/proyectos/`**: Búnkeres estancos de IP. Cada proyecto contiene su propio cerebro, lore, personajes y output.

Nunca introduzcas dependencias de contenido en `/herramientas/`. Nunca pongas lógica de negocio global en `/proyectos/`.

## Convenciones de código

- **Lenguaje**: Python 3.11+.
- **Estilo**: `ruff` con `line-length = 100`.
- **Tipado**: Anotaciones obligatorias en funciones públicas.
- **Type checking**: ejecutar `mypy herramientas --ignore-missing-imports --python-version 3.12` (se usa 3.12 para evitar incompatibilidades de stubs de `.venv`).
- **Configuración**: Todo lo configurable vive en variables de entorno cargadas por `python-dotenv`.
- **Asyncio**: Las llamadas a red y los pipelines de larga duración deben ser asíncronos.
- **Errores**: Nunca silencies excepciones. Loguea y propaga o convierte en estados de pipeline rechazados.

## Estructura de archivos

- Todo módulo nuevo en `/herramientas/` debe tener un `main()` ejecutable y un CLI mínimo.
- Cada pipeline genera artefactos versionados; nunca sobrescribe output anterior salvo explícita orden de limpieza.
- Los prompts globales van en `/herramientas/prompts/` en inglés.
- Los prompts específicos de IP van en `/proyectos/<slug>/.agentes/prompts/` y anulan a los globales.
- Los capítulos se organizan bajo `/proyectos/<slug>/arcos/<NNN_slug_arco>/capitulos/<NNN_slug_cap>/`.
- Los personajes se organizan bajo `/proyectos/<slug>/personajes/<NNN_slug_pj>/` con fichas modulares.
- Los prefijos numéricos de tres cifras (`001_`, `002_`) son obligatorios para arcos, capítulos y personajes.

## Bricks

- Usa `herramientas/bricks.py` para generar nuevos proyectos, arcos, capítulos y personajes.
- Las plantillas usan Jinja2 y residen en `herramientas/bricks_templates/`.
- Nunca generes estructuras de proyecto a mano si puede hacerse mediante Bricks.

## TUI v13.0

- El código de la TUI vive en `herramientas/tui/` (paquete modular).
- La lógica de negocio no debe acoplarse a Textual: usa `herramientas/services/` como capa de servicios.
- Los servicios clave son:
  - `ArtifactService` — staging de artefactos.
  - `TaskRegistry` + `StateMachine` — modos de vuelo y planificador.
  - `ToolRegistry` — jaula semántica de 6 palancas (`read`, `edit_staging`, `audit`, `plan`, `search_lore`, `compile_verify`).
  - `AgentLoop` — bucle multi-step con tool calling emulado.
  - `MemoryCompactor` — resúmenes de historial de chat.
  - `ContextRetriever` — recuperación híbrida TF-IDF + embeddings de documentos del proyecto.
  - `EmbeddingClient` — cliente unificado para embeddings con fallback a local.
  - `VectorStore` — backend vectorial embebido con sqlite-vec.
  - `DashboardService` — métricas de producción y costes.
  - `AutopilotWorker` — ejecución automática de tareas aprobadas con reanudación segura.
  - `ManifestManager` + `DistributionManifest` — caché incremental por hash para exportación.
  - `DeliveryPipeline` — exportación integral de EPUB, audio y vídeo.
  - `NotificationService` — alertas ante freno de emergencia (`AUTO_HALTED`).
  - `MultiAgentAuditor` — panel de especialistas para auditoría editorial.
  - `ContextShield` — protección de la ventana de contexto del LLM.
  - `PatchAgent` — generación y aplicación de parches quirúrgicos ante rechazos del auditor.
  - `CanonIndex` + `CanonGuard` — validación canónica offline de lore, fechas, lugares, reglas y personajes.
  - `GitCheckpointService` — checkpoints Git locales por proyecto.
- Las herramientas legacy del agente están en `herramientas/tui_tools.py`; el nuevo agente usa `herramientas/services/tool_registry.py`.
- Los prompts del agente de chat van en `herramientas/prompts/agente_tui_v2.md` (global) o en `proyectos/<slug>/.agentes/prompts/agente_tui_v2.md` (override por proyecto).
- Las sesiones de chat se persisten por capítulo en `proyectos/<slug>/arcos/<a>/capitulos/<c>/.agentes/`. La sesión por defecto es `sesion_chat.json`; las adicionales van en la subcarpeta `chats/`.
- Los resúmenes de memoria, índice de contexto y costes se guardan en `proyectos/<slug>/.agentes/memoria/`.
- Si añades pantallas modales (splash, onboarding, diálogos), asegúrate de poder desactivarlas en tests mediante parámetros del constructor (`mostrar_splash`, `mostrar_onboarding`).
- La interfaz TUI está modularizada en paneles reutilizables bajo `herramientas/tui/widgets/`: `ExplorerPanel`, `ChatPanel`, `ConsolePanel` y `WarningPanel`. La lógica de cada panel debe residir en su widget; `app.py` solo orquesta eventos.
- La tecla `/` abre una **paleta de comandos** (`MorgenCommandProvider`) con búsqueda fuzzy; los comandos se ejecutan con `Enter` y los que requieren argumentos dejan el cursor en el input.
- `/info` muestra versión y estado del sistema; `/help` muestra la ayuda formateada en el visor; `/system` abre un editor modal para el system prompt.
- `/exportar [capitulo|arco|obra] [epub|markdown]` exporta el alcance seleccionado usando `CompiladorEPUB` (filtros por arco/capítulo) o `servicio_exportar_markdown`. No se copia código fuente al escritorio.
- Comandos de utilidad: `/reload` recarga el explorador, `/tema` alterna claro/oscuro, `/guardar` fuerza guardado del chat, `/compactar` compacta memoria y `/limpiar_chat` vacía el historial visible.

## Nuevas convenciones de v13.0

- **CLI headless**: usa `herramientas/cli.py` (`morgen build/export/autopilot`) para CI/CD; no acoples la TUI a pipelines de producción.
- **Caché incremental**: los pipelines de audio, vídeo y EPUB calculan hashes SHA-256 de sus fuentes y saltan la renderización si el manifest no cambia (`ManifestManager`).
- **Fallback a LLM local**: el fallback a Ollama/vLLM solo se activa cuando `LLM_LOCAL_FALLBACK_ENABLED=true` y `LLM_FALLBACK_PROVIDER` está configurado; `morgen doctor` omite el check del servicio local si está desactivado.
- **Nuevos proveedores de LLM**: `crear_cliente_llm()` soporta `openrouter` (requiere `OPENROUTER_API_KEY`, `OPENROUTER_HTTP_REFERER`, `OPENROUTER_X_TITLE`) y `deepseek` (requiere `DEEPSEEK_API_KEY`). Ambos son compatibles OpenAI.
- **Resolución de endpoint Kimi**: `KimiClient` detecta automáticamente el endpoint según el prefijo de la key: `sk-kimi-*` usa `https://api.kimi.com/coding/v1`; otras keys de Moonshot usan `https://api.moonshot.cn/v1`. Solo forzar `KIMI_BASE_URL` para proxies personalizados.
- **Modelos de razonamiento**: `RespuestaLLM` expone `pensamiento`, extraído de `reasoning_content` (APIs nativas) o del tag `<think>` en el texto (heurística para modelos locales). Los modelos `kimi-k2.*` fuerzan `temperature=1`.
- **Métricas de respuesta**: `RespuestaLLM` expone `tokens_entrada`, `tokens_salida` y `tokens_total` para contabilización de uso y costes.
- **Streaming de tokens**: la TUI soporta `/stream <mensaje>` consumiendo `generate_stream()` de los clientes OpenAI-compatible.
- **Recuperación híbrida**: `ContextRetriever` combina TF-IDF y embeddings con RRF; si fallan los embeddings, se usa TF-IDF puro.
- **Backend vectorial embebido**: activa `MORGENSTERN_USE_SQLITE_VEC=true` para usar `VectorStore`/`sqlite-vec` como backend de embeddings; el índice JSON legacy sigue disponible como respaldo.
- **Auditoría multi-agente**: activa `MORGENSTERN_USE_MULTI_AGENT_AUDIT=true` para auditar capítulos con un panel de especialistas (estilo, canon, estructura) y un síntesis con veredicto binario.
- **Notificaciones de freno de emergencia**: configura `MORGENSTERN_NOTIFY_*` para recibir alertas cuando el autopilot mute a `AUTO_HALTED`.
- **Tests de integración opt-in**: los tests que tocan APIs reales viven en `tests/integration/` y solo se ejecutan con `RUN_INTEGRATION_TESTS=1`.

## Defensas Nivel Dios

Nuevas convenciones de autoprotección del motor:

- **Zero-Down Network Gateway**: reintentos unificados (`LLM_MAX_RETRIES`, `EMBEDDING_MAX_RETRIES`) con jitter y fallback transparente a proveedor local (`LLM_FALLBACK_PROVIDER=ollama|vllm` + `LLM_LOCAL_FALLBACK_ENABLED=true`) si el principal falla.
- **Context Shield**: si un payload supera el 85% de la ventana del modelo, resume mensajes antiguos o trunca excedente (`CONTEXT_TOKEN_BUDGET`).
- **Autopilot Auto-Curativo**: ante rechazo del auditor, `AutopilotWorker` intenta primero un parche quirúrgico (`PatchAgent`); si persiste, ajusta temperatura e inyecta `negative_constraints`; solo al final frena a `AUTO_HALTED`.
- **Semantic Canon Guard**: `CanonGuard` parsea lore, personajes y cronología para detectar contradicciones antes de gastar tokens en auditoría LLM. Se activa con `MORGENSTERN_USE_CANON_GUARD=true` y se ejecuta en `morgen doctor`.
- **Git Auto-Checkpoint**: cada proyecto nuevo se inicializa como repositorio Git local. Antes de aplicar artefactos o inyectar cambios destructivos se crea un checkpoint; se puede restaurar con `morgen restore --proyecto X --checkpoint Y`.

## Tests

- Cada módulo en `/herramientas/` debe tener tests en `/tests/`.
- Usa fixtures temporales (`tmp_path`) para no tocar proyectos reales.
- Simula llamadas a API; nunca ejecutes requests reales en tests.
- Mantén la suite completa verde antes de finalizar cualquier cambio.

## Permisos

- No modifiques `/proyectos/_plantilla_ip/` directamente salvo que se te pida explícitamente.
- No commitees archivos `.env`, claves, modelos binarios ni outputs de distribución.
