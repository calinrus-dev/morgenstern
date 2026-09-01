# AGENTS.md — Reglas para agentes de código en MORGENSTERN

## Alcance y arquitectura

MORGENSTERN es un monorepo industrial que separa estrictamente:

- **`/herramientas/`**: Código reutilizable, motor de producción, validadores y pipelines.
- **`/proyectos/`**: Búnkeres estancos de IP. Cada proyecto contiene su propio cerebro, lore, personajes y output.

Nunca introduzcas dependencias de contenido en `/herramientas/`. Nunca pongas lógica de negocio global en `/proyectos/`.

La jerarquía de cada proyecto la define un **`WorkSchema`** (novela, saga, manual técnico, ensayo, divulgación...). Bricks y el CLI headless usan el esquema activo para crear niveles y rutas; nunca codifiques rutas fijas como `arcos/capitulos` si puedes consultar el esquema.

- Los servicios internos identifican un nivel hoja mediante `slugs: tuple[str, ...]`. Para novelas de dos niveles eso coincide con `(arco, capitulo)`, pero para otros esquemas puede tener más elementos.
- `Task`, `Artifact`, `TaskRegistry`, `ArtifactService`, `MultiAgentAuditor`, `CanonGuard` y `lock_manager` ya usan `slugs` como argumento principal. Los nombres `arco`/`capitulo` solo se conservan como propiedades derivadas o wrappers legacy; no los uses en código nuevo de producción.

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
- Los niveles se organizan según el `WorkSchema` activo (por ejemplo `/proyectos/<slug>/arcos/<NNN_slug_arco>/capitulos/<NNN_slug_cap>/` para novelas o `/proyectos/<slug>/partes/<NNN_slug_parte>/capitulos/<NNN_slug_cap>/secciones/<NNN_slug_sec>/` para manuales).
- Los personajes se organizan bajo `/proyectos/<slug>/personajes/<NNN_slug_pj>/` con fichas modulares, si el esquema los admite.
- Los prefijos numéricos de tres cifras (`001_`, `002_`) son obligatorios para niveles estructurales y personajes.
- Las versiones de texto (`texto_vNNN.md`) se generan SIEMPRE con el versionado secuencial compartido de `herramientas/services/artifact_service.py` (`siguiente_version_texto`, `ultima_version_texto`, `versiones_texto`); los lectores ordenan por el entero extraído, no lexicográficamente. Las versiones legacy con `time.time_ns()` son válidas y cuentan como las más recientes por su valor.

## Bricks

- Usa `herramientas/bricks.py` para generar nuevos proyectos, arcos, capítulos y personajes.
- Las plantillas usan Jinja2 y residen en `herramientas/bricks_templates/`.
- Nunca generes estructuras de proyecto a mano si puede hacerse mediante Bricks.

## Interactive CLI (conversational_cli)

- El CLI interactivo full-screen vive en el paquete `herramientas/conversational_cli/` y es una TUI de **Textual** con renderizado Rich.
  - `herramientas/conversational_cli/main.py` — entry point síncrono (`morgenstern` / `morgen-tui`).
  - `herramientas/conversational_cli/app.py` — aplicación full-screen de Textual (header con breadcrumb, chat scrollable, input persistente y statusline inferior).
  - `herramientas/conversational_cli/commands.py` — registro de comandos slash (en inglés).
  - `herramientas/conversational_cli/input_handler.py` — lista canónica `COMMANDS` y parseo del input.
  - `herramientas/conversational_cli/session.py` — `ConversationalSession`, fachada de UI sobre `MorgenSession`.
  - `herramientas/conversational_cli/renderer.py` — renderizado Rich de mensajes, tarjetas de tool calls y streaming token a token.
  - `herramientas/conversational_cli/message_store.py` — historial persistente con esquema canónico `role`/`content` y confirmaciones visuales.
  - `herramientas/conversational_cli/agent_controller.py` — bucle del agente; carga el system prompt `agente_cli_v3.md`.
  - `herramientas/conversational_cli/global_tools.py` — herramientas disponibles sin proyecto activo.
  - `herramientas/conversational_cli/pickers.py` — selectores flotantes de proyectos, nodos, modelos y chats.
  - `herramientas/conversational_cli/theme.py` — paleta claro/oscuro conmutada con `/theme`.
- Los entry points `morgenstern` y `morgen-tui` apuntan directamente a `herramientas.conversational_cli.main:main`.
- La antigua TUI de prompt_toolkit (`herramientas/cli_app/`) queda como **legacy importable, sin entry points**:
  - `herramientas/cli_app/app.py` — aplicación full-screen de `prompt_toolkit` (header, área de chat scrollable, input fijo abajo, statusline Powerline y menús flotantes).
  - `herramientas/cli_app/session.py` y `herramientas/cli_app/use_cases.py` — shims que reexportan `MorgenSession` y los casos de uso desde `herramientas/services/` (ubicación neutra; código nuevo debe importar desde ahí).
  - `herramientas/cli_app/commands/` — registro de comandos slash legacy, con nombres en español (`/aceptar`, `/denegar`, `/modificar`, `/exportar`, `/guardar`, `/compactar`, `/limpiar_chat`, `/historial`, `/contexto`, `/tema`, `/info`, `/system`, `/telemetry`, `/autopilot_status`, `/autopilot_continue`, `/autopilot_stop`...).
  - La TUI de Textual anterior (`herramientas/tui/`) y las herramientas legacy (`herramientas/tui_tools.py`, `herramientas/inline_command_handlers.py`, `herramientas/inline_chat_manager.py`) han sido eliminadas.
- La lógica de negocio no debe acoplarse a la UI: usa `herramientas/services/` como capa de servicios.
- Los servicios clave son:
  - `ArtifactService` — staging de artefactos.
  - `TaskRegistry` + `StateMachine` — modos de vuelo y planificador.
  - `ToolRegistry` — jaula semántica de 14 herramientas: 7 core en `tooling/schema_core.py` (`read`, `create_artifact`, `edit_staging`, `audit`, `plan`, `search_lore`, `compile_verify`) y 7 de gestión en `tooling/schema_extra.py` (`init_project`, `create_container`, `update_system_prompt`, `status`, `create_arc`, `create_chapter`, `create_character`).
  - `MorgenSession` (`herramientas/services/session_state.py`) — estado puro de sesión CLI compartido por todas las UI.
  - Casos de uso del CLI (`herramientas/services/use_cases.py`) — wrappers async sobre `ApplicationService` con callbacks, compartidos por todas las UI.
  - `AgentLoop` — bucle multi-step con tool calling emulado/nativo.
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
- Los prompts del agente de la TUI activa van en `herramientas/prompts/agente_cli_v3.md` (global) o en `proyectos/<slug>/.agentes/prompts/agente_cli_v3.md` (override por proyecto). El legacy cli_app usa `agente_tui_v2.md`.
- Las sesiones de chat se persisten por nivel hoja en la carpeta `.agentes/` del nodo (para novelas, `proyectos/<slug>/arcos/<a>/capitulos/<c>/.agentes/`). La sesión por defecto es `sesion_chat.json`; las adicionales van en la subcarpeta `chats/`.
- Los resúmenes de memoria, índice de contexto y costes se guardan en `proyectos/<slug>/.agentes/memoria/` (con fallback de lectura a la ubicación anterior).
- `/` en el input activa el autocompletado inline de comandos slash. Atajos: `Ctrl+P` proyectos, `Ctrl+N` nodos, `Ctrl+M` modelos, `Ctrl+H` chats, `Ctrl+Shift+N` nuevo chat, `Ctrl+Shift+P` nuevo proyecto. Navegación del chat: `PgUp/PgDn/Home/End` con el chat enfocado (es focusable) y `Ctrl+U`/`Ctrl+D` desde cualquier foco; el chat usa `anchor()` nativo de Textual (se ancla al fondo y se libera al subir) con indicador flotante "↓ Nuevos mensajes" cuando llega contenido estando desanclado.
- Comandos de la TUI activa (en inglés; `/help` los lista todos): `/project`, `/node`, `/chat`, `/model`, `/provider`, `/fallback`, `/create`, `/build`, `/export`, `/autopilot`, `/plan`, `/accept`, `/deny`, `/status`, `/dashboard`, `/costs`, `/preview`, `/diffs`, `/context`, `/lore`, `/history`, `/tools`, `/checkpoint`, `/restore`, `/doctor`, `/goal`, `/auto`, `/stream`, `/todo`, `/copy`, `/theme`, `/save`, `/clear`, `/exit`.
- El chat libre (mensaje sin `/`) está siempre disponible. Con proyecto activo enriquece el contexto, pero **no usa herramientas salvo en modo AUTO** (`/auto`), que activa `AgentLoop` + `ToolRegistry`.
- **Creación estructural conversacional**: el agente puede invocar `init_project`, `create_arc`, `create_chapter` y `create_character` desde el chat (o el usuario con `/create ...`). Cada operación genera un preview y pausa en `WAITING_HUMAN` hasta que el usuario use `/accept` o `/deny`.
- **Diffs visuales**: los previews de `create_artifact` se renderizan como diffs coloreados y se guardan en `.agentes/memoria/pending_diffs/<task_id>.diff`.
- **Autopilot conversacional**: `/autopilot <objetivo>` genera un plan de tareas con `AutopilotPlanner`, lo muestra al usuario y espera confirmación (`/accept` o `/deny`) antes de ejecutar `AutopilotWorker`.

## Nuevas convenciones de v13.0

- **CLI headless**: usa `herramientas/cli.py` (`morgen init/create/build/export/status/autopilot`) para CI/CD; no acoples el CLI interactivo a pipelines de producción.
- **Caché incremental**: los pipelines de audio, vídeo y EPUB calculan hashes SHA-256 de sus fuentes y saltan la renderización si el manifest no cambia (`ManifestManager`).
- **Fallback a LLM local**: el fallback a Ollama/vLLM solo se activa cuando `LLM_LOCAL_FALLBACK_ENABLED=true` y `LLM_FALLBACK_PROVIDER` está configurado; `morgen doctor` omite el check del servicio local si está desactivado.
- **Nuevos proveedores de LLM**: `crear_cliente_llm()` soporta `openrouter` (requiere `OPENROUTER_API_KEY`, `OPENROUTER_HTTP_REFERER`, `OPENROUTER_X_TITLE`) y `deepseek` (requiere `DEEPSEEK_API_KEY`). Ambos son compatibles OpenAI.
- **Resolución de endpoint Kimi**: `KimiClient` detecta automáticamente el endpoint según el prefijo de la key: `sk-kimi-*` usa `https://api.kimi.com/coding/v1`; otras keys de Moonshot usan `https://api.moonshot.cn/v1`. Solo forzar `KIMI_BASE_URL` para proxies personalizados.
- **Modelos de razonamiento**: `RespuestaLLM` expone `pensamiento`, extraído de `reasoning_content` (APIs nativas) o del tag `<think>` en el texto (heurística para modelos locales). Los modelos `kimi-k2.*` fuerzan `temperature=1`.
- **Métricas de respuesta**: `RespuestaLLM` expone `tokens_entrada`, `tokens_salida` y `tokens_total` para contabilización de uso y costes.
- **Streaming de tokens**: el CLI soporta `/stream <mensaje>` consumiendo `generate_stream()` de los clientes OpenAI-compatible.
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

## Robustez y operación

- **Locks por proyecto**: `TaskRegistry`, `StateMachine` y `ManifestManager` usan `filelock` sobre `.agentes/.morgenstern.lock` para evitar condiciones de carrera. Timeout configurable con `MORGENSTERN_LOCK_TIMEOUT_SECONDS` (default 10 s).
- **Contenedores**: la imagen Docker incluye `HEALTHCHECK` local basado en `morgen doctor --json --offline`, usuario no-root y variables de entorno saneadas. `docker-compose.yml` añade `restart: unless-stopped` y healthcheck propio. Las APIs externas se comprueban fuera del healthcheck para que una caída del proveedor no vuelva insalubre el contenedor.
- **CI/CD**: `.github/workflows/ci.yml` ejecuta lint, type check y tests en Python 3.11, 3.12 y 3.13, además de validar la build de Docker.
- **Telemetría**: `TelemetryCollector` registra llamadas LLM, tareas, artefactos y duración de pipelines en `logs/telemetry.jsonl`. `/telemetry` muestra métricas en el legacy cli_app. Logs JSON activables con `MORGENSTERN_LOG_FORMAT=json`.

## Motor de producción concurrente (Fase 4)

- **Rate limiting**: `LLMClient` aplica un token bucket global sobre RPM (`LLM_MAX_RPM`) y TPM (`LLM_MAX_TPM`). Ambos son opcionales; si no se configuran el motor no ralentiza las llamadas.
- **Worker pool**: `AutopilotWorker` procesa hasta `AUTOPILOT_MAX_CONCURRENCY` tareas por proyecto en paralelo (default 1 para mantener el comportamiento previo). Cada tarea adquiere un lock granular por capítulo (`lock_capitulo`) para evitar colisiones.
- **Reanudación segura**: `morgen autopilot --proyecto X --resume` reencola tareas marcadas como `FAILED` por `sesion_interrumpida` y arranca el piloto. Nunca se reanuda `AUTO_RUNNING` automáticamente tras un reinicio.
- **Encolado incremental**: sin `--resume`, `morgen autopilot` solo encola niveles hoja sin `texto_v*.md` (misma lógica que `AutopilotPlanner`, vía `niveles_hoja_sin_texto`); `--force` reencola TODOS los niveles y regenera la obra.
- **Multi-proyecto**: `morgen autopilot --all` descubre proyectos con tareas pendientes y ejecuta un worker por proyecto, limitando la concurrencia global con `AUTOPILOT_MAX_GLOBAL_CONCURRENCY` (default 2).
- **Presupuesto por tarea**: antes de cada tarea el worker verifica que haya saldo suficiente estimado usando `AUTOPILOT_ESTIMATED_TOKENS_PER_TASK` (default 4000) y la matriz de costes. El límite diario sigue controlado por `LLM_DAILY_BUDGET_LIMIT`.
- **Exportación paralela**: `DeliveryPipeline` compila EPUB, audio y vídeo concurrentemente cuando se solicitan varios formatos; cada paso sigue ejecutándose en su propio hilo.

## Acabado profesional y validación de entregables (Fase 5)

- **Normalización tipográfica**: `herramientas/typo_fixer.py` limpia comillas, elipsis, em-dashes y espacios antes de exportar. Se aplica siempre en `CompiladorEPUB`.
- **Metadatos EPUB ricos**: `CompiladorEPUB` acepta descripción, serie, número de tomo, editorial, ISBN, derechos y fecha de publicación. Se pueden pasar por CLI, variables `MORGENSTERN_EPUB_*` o `proyectos/<slug>/.agentes/config_export.json`.
- **Tabla de contenidos jerárquica**: el EPUB genera secciones por arco y capítulos como ítems.
- **Mastering de audio**: cada capítulo WAV pasa por `herramientas/audio_mastering.py` con `loudnorm` (objetivo -16 LUFS) y fades. Deshabilitar con `TTS_SKIP_MASTERING=true`.
- **Validación previa**: `DeliveryPipeline` ejecuta `CanonGuard` y `MultiAgentAuditor` antes de exportar cuando están activados. Fallos críticos abortan la exportación salvo que se use `--skip-validacion`. El reporte se guarda en `distribucion/validacion_<timestamp>.json`.
- **Subtítulos aproximados**: `PipelineVideo` genera un `.srt` junto al MP4 usando heurística de palabras por minuto sobre el primer capítulo disponible.

## Tests

- Cada módulo en `/herramientas/` debe tener tests en `/tests/`.
- Usa fixtures temporales (`tmp_path`) para no tocar proyectos reales.
- Simula llamadas a API; nunca ejecutes requests reales en tests.
- Mantén la suite completa verde antes de finalizar cualquier cambio.

### v13.3 — Mejoras recientes de flujo humano-agente y UI

- Las rutas estructurales se resuelven mediante `WorkSchema` (`herramientas/paths.py`); los wrappers legacy `ruta_arco`/`ruta_capitulo` han sido eliminados.
- La sesión CLI detecta el proyecto/nodo desde el cwd usando el esquema del proyecto y carga automáticamente el chat persistente al llegar a un nivel hoja.
- Nuevos comandos slash: `/preview`, `/diffs`, `/history`, `/context`, `/lore` (en el legacy cli_app: `/historial` y `/contexto`).
- Tema visual claro/oscuro alternable con `/theme` (TUI activa) o `/tema [claro|oscuro]` (legacy cli_app); `herramientas/cli_app/theme.py` y `herramientas/conversational_cli/theme.py` centralizan cada paleta.
- `morgen export` acepta `--slugs` para exportar un subárbol concreto a EPUB.
- Las herramientas `audit` y `compile_verify` del `ToolRegistry` usan `slugs` y soportan esquemas multinivel (la firma legacy `arco`/`capitulo` sigue funcionando internamente como compatibilidad).
- Nuevo CLI conversacional `morgenstern`/`morgen-tui` en `herramientas/conversational_cli/`: TUI full-screen con Textual (renderizado Rich), tarjetas de tool calls, confirmaciones visuales, historial persistente y autocompletado de comandos slash. La antigua TUI de prompt_toolkit (`herramientas/cli_app/`) queda como legacy fuera de los entry points.

### v14.0 — Saneamiento de versión y superficie

- **Versión única**: `herramientas/__init__.py` (`__version__ = "14.0.0"`) es la fuente de verdad. `pyproject.toml` la lee de forma dinámica (`[tool.setuptools.dynamic]`) y todas las UI la importan con `from herramientas import __version__`; `tests/test_version.py` hace fallar la suite si divergen o reaparece una versión `1x.y.z` hardcodeada en `herramientas/`.
- **TUI activa = Textual**: los entry points `morgenstern`/`morgen-tui` apuntan a `herramientas.conversational_cli.main:main`; `cli_app` (prompt_toolkit) queda como legacy importable, sin entry points.
- **Capa de servicios neutra**: `MorgenSession` y los casos de uso viven en `herramientas/services/session_state.py` y `herramientas/services/use_cases.py`; los módulos homónimos de `cli_app` son shims de re-export y `conversational_cli` no importa nada de `cli_app`.
- **ToolRegistry ampliado**: 14 herramientas (7 core + 7 de gestión de proyecto), ya no "6 palancas".
- **Comandos slash en inglés**: la TUI activa solo registra los comandos de `conversational_cli/commands.py` e `input_handler.COMMANDS`; los comandos españoles (`/aceptar`, `/exportar`, `/compactar`, `/limpiar_chat`, `/modificar`, `/system`, `/info`, `/telemetry`) pertenecen al legacy cli_app. No existen `/language` ni `/jobs`.
- **Chat libre sin tools**: el chat libre solo invoca herramientas en modo AUTO (`/auto`).
- **Autopilot headless incremental**: `morgen autopilot` filtra por defecto los niveles ya producidos; `--force` reencola y regenera todo.
- **Locks auto-recuperables**: los locks huérfanos se detectan por PID (con `OpenProcess` en Windows, nunca `os.kill(pid, 0)`) y se invalidan de forma segura.
- **Versionado de artefactos unificado**: `texto_vNNN.md` secuencial vía `artifact_service`; las versiones legacy con `time.time_ns()` se toleran como las más recientes.
- **Memoria y chats saneados**: resúmenes en `proyectos/<slug>/.agentes/memoria/` con fallback de lectura a la ubicación anterior; esquema de mensajes de chat canónico `role`/`content`.

### Checklist de producción

Antes de declarar el motor listo para producción, ejecuta:

```bash
morgen doctor --json
pytest tests -q
ruff check herramientas tests
mypy herramientas --ignore-missing-imports --python-version 3.12
```

Todos deben terminar sin errores.

## Permisos

- No modifiques `/proyectos/_plantilla_ip/` directamente salvo que se te pida explícitamente.
- No commitees archivos `.env`, claves, modelos binarios ni outputs de distribución.
