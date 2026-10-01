# MORGENSTERN

## Escritorio React + Tauri 2 y núcleo Rust

El estudio de escritura está en [`escritorio/`](escritorio/README.md): interfaz
oscura, obras, editor Markdown, chat contextual, personajes, universo y factoría
con aprobación y revisión de propuestas. Python conserva la orquestación de agentes.
Rust ejecuta hashes por lotes, mastering y renderizado mediante FFmpeg.

Con el motor instalado, Node >=22.12 y Rust estable:

```bash
cd escritorio
npm ci
npm run desktop:dev
```

`npm run desktop:build` produce el paquete nativo en el sistema de destino. La
aplicación predeterminada conecta con el entorno Python de la factoría; utiliza
el WebView del sistema y no incluye Electron ni Node en ejecución. La variante
portable con Python incluido es opcional y ocupa más espacio. Linux y Windows
se comprueban en CI. Consulta los requisitos y la conexión del motor en el README
del escritorio.

La instalación base ya no descarga extras de TTS ni embeddings. Actívalos cuando
los necesites con `pip install -e ".[audio,embeddings]"`; Coqui se instala por separado
con el extra `audio_coqui`. En Linux, `MORGENSTERN_BUILD_NATIVE=1 ./setup.sh` compila
el núcleo para el CLI. En Windows, `powershell -NoProfile -File setup.ps1 -BuildNative`
hace lo mismo; `-Desktop` prepara las dependencias de la interfaz. Docker instala
el motor base; añade `--build-arg MORGENSTERN_EXTRAS=audio,embeddings` si necesitas
esos modelos dentro de la imagen.

## Factoría Transmedia de Propiedad Intelectual

Este repositorio no es un bloc de notas creativo. Es un sistema industrial de manufactura literaria: una línea de ensamblaje automatizada que convierte materia prima narrativa —borradores caóticos, notas de cliente, mapas de mundo— en productos terminados: libros EPUB comercialmente válidos, audiolibros con voz clonada y activos de vídeo promocional.

El código no escribe la historia. El código controla la fábrica.

## Aplicación de trabajo

Abre `morgenstern` para usar la interfaz Textual. Para probarla sin llamadas a una API:

```powershell
.\.venv\Scripts\python.exe -m herramientas.conversational_cli.main --provider mock
```

- **Explorador de proyectos**: selecciona un proyecto, abre su árbol y navega por los niveles
  de su esquema. Los documentos se abren en un visor de solo lectura; **Adjuntar al chat**
  prepara un borrador y no envía nada hasta que pulses Enviar.
- **Crear sin memorizar comandos**: el botón `+` abre un formulario de proyecto. `+ Nivel`
  crea un hijo del nodo activo, o un hermano cuando estás en una hoja. Ambos muestran un
  preview y esperan **Aceptar / Rechazar** antes de escribir, usando Bricks.
- **Configuración (F2)**: proveedor, modelo personalizado, tema y respaldo local. Se aplica
  a la sesión; guardar en `.env` es opcional y explícito. Las claves no se muestran ni se
  editan aquí: se configuran con `morgen config` o en el `.env` local.
- **Chat y herramientas**: el botón CHAT/AUTO indica si la IA puede invocar herramientas.
  F1 abre el catálogo del registro activo, con búsqueda, descripciones y parámetros.
  Las aprobaciones pendientes permanecen visibles junto al editor.
- **Acciones directas**: chats, estado, borrador y exportación están en la barra superior.
  Borrador solo se habilita en un nivel hoja. Ctrl+W alterna el explorador; en ventanas
  estrechas se oculta inicialmente para dejar espacio al chat.

Enter envía; Shift+Enter añade una línea. Escape/Detener cancela la respuesta del agente
conservando el texto parcial. Los comandos de producción se dejan terminar para no liberar
la interfaz mientras siguen escribiendo archivos. Las preferencias no prueban la conexión
con el proveedor: usa `morgen doctor --json` para comprobarlo, o añade `--offline` para un
diagnóstico exclusivamente local.

La navegación y lectura viven en `services/workspace_browser.py`; la persistencia de
preferencias, en `services/ui_settings.py`; los paneles y formularios, en
`conversational_cli/workbench.py`. El CLI headless y el motor siguen separados de la UI.

---

## Filosofía de Operación

### Separación absoluta entre motor y materia

MORGENSTERN separa dos dominios inmutables:

- **`/herramientas/`**: El motor. Código, prompts paramilitares, validadores y compiladores. Universal. Reutilizable. Inmutable salvo decisión de arquitectura.
- **`/proyectos/`**: La materia. Cada IP vive en un búnker estanco con su propio cerebro, reglas del mundo, cronología, personajes y curva de tensión.

Mover una carpeta de proyecto es mover toda su identidad. Cero contaminación cruzada. Cero dependencias globales de contenido.

### Inglés para domar, español para publicar

Los System Prompts y los metaprompts de control se ejecutan en inglés. El Markdown de salida —capítulos, análisis, registros— se mantiene estrictamente en español. Esta es la ley.

### Produce o muere

Nada en este repositorio es decorativo. Cada archivo debe justificar su existencia en términos de calidad del output, velocidad de iteración o trazabilidad del cliente.

---

## Árbol de Directorios

```
morgenstern/
│
├── herramientas/                      # Motor global de la factoría (código real)
│   ├── providers/                     # Clientes unificados de LLM (Kimi/OpenAI/Anthropic/Gemini/OpenRouter/DeepSeek/Ollama/vLLM/Mock)
│   ├── orquestador.py                 # Pool de workers asíncronos + observabilidad de costes
│   ├── compilador.py                  # Markdown → EPUB con EbookLib
│   ├── validadores.py                 # Escudo técnico: estructura, formato, EPUB y presupuesto
│   ├── audio_pipeline.py              # Generación de audiolibros (Kokoro/F5-TTS/Coqui)
│   ├── video_pipeline.py              # Generación de clips promocionales con FFmpeg
│   ├── client_injector.py             # Reescritura quirúrgica desde cambios_cliente.txt
│   ├── bricks.py                      # Generador de proyectos, arcos, capítulos y personajes
│   ├── cli.py                         # CLI headless: morgen init/create/build/export/status/autopilot/doctor/config/prueba
│   ├── doctor.py                      # Diagnóstico de dependencias, credenciales y sanity checks
│   ├── setup_assistant.py             # Asistente interactivo de configuración inicial
│   ├── config.py                      # Constantes y paths centralizados
│   ├── paths.py                       # Resolución de rutas del monorepo
│   ├── services/                      # Capa de servicios desacoplada del CLI
│   │   ├── agent_loop.py              # Bucle multi-step con tool calling emulado
│   │   ├── artifact_service.py        # Staging de artefactos generados
│   │   ├── autopilot_worker.py        # Ejecución automática de tareas aprobadas
│   │   ├── budget_guard.py            # Presupuesto diario de tokens
│   │   ├── canon_guard.py             # Validación canónica offline de lore
│   │   ├── context_retriever.py       # Recuperación híbrida TF-IDF + embeddings
│   │   ├── context_shield.py          # Protección de la ventana de contexto
│   │   ├── cost_matrix.py             # Tarifas de modelos y cálculo de costes
│   │   ├── dashboard_service.py       # Métricas de producción y gasto
│   │   ├── delivery_pipeline.py       # Exportación integral EPUB/audio/vídeo
│   │   ├── embedding_client.py        # Cliente unificado de embeddings
│   │   ├── git_checkpoint.py          # Checkpoints Git locales por proyecto
│   │   ├── manifest_manager.py        # Caché incremental por hash SHA-256
│   │   ├── memory_compactor.py        # Resúmenes de historial de chat
│   │   ├── multi_agent_audit.py       # Panel de especialistas para auditoría
│   │   ├── notification_service.py    # Alertas ante AUTO_HALTED
│   │   ├── patch_agent.py             # Parches quirúrgicos ante rechazos
│   │   ├── state_machine.py           # Máquina de estados del autopilot
│   │   ├── task_registry.py           # Registro de tareas del planificador
│   │   ├── tooling/                   # Registro de 14 herramientas de IA
│   │   └── vector_store.py            # Backend vectorial sqlite-vec
│   ├── conversational_cli/            # TUI conversacional full-screen estilo Claude Code
│   │   ├── main.py                    # Entry point `morgen-tui` / `morgenstern`
│   │   ├── app.py                     # Aplicación full-screen con Textual (renderizado Rich)
│   │   ├── agent_controller.py        # Orquesta AgentLoop y ToolRegistry
│   │   ├── commands.py                # Comandos slash
│   │   ├── renderer.py                # Renderizado profesional con Rich
│   │   ├── session.py                 # Estado puro de sesión conversacional
│   │   ├── message_store.py           # Modelo de mensajes y confirmaciones
│   │   └── input_handler.py           # Autocompletado e historial de entrada
│   ├── cli_app/                       # TUI legacy (preservado por compatibilidad)
│   ├── utils/                         # Utilidades puras
│   │   ├── hash_utils.py              # Hashes SHA-256 de contenidos
│   │   └── validation.py              # Validadores de slugs y paths
│   ├── bricks_templates/              # Plantillas Jinja2 para cada brick
│   ├── prompts/                       # System prompts base en inglés (globales)
│   └── __init__.py
│
├── proyectos/                         # Búnkeres de IP
│   └── _plantilla_ip/                 # Plantilla estanca. Clonar, nunca editar in-situ
│       ├── .agentes/                  # Cerebro cognitivo de la IP
│       │   ├── prompts/               # System prompts específicos del proyecto
│       │   ├── staging/               # Zona de aislamiento de artefactos generados
│       │   ├── memoria/               # Índice de contexto, resúmenes y costes
│       │   └── checkpoints/           # Estado de producción por capítulo
│       ├── config_proyecto.md         # Género, tono, POV, estilo, público objetivo
│       ├── mundo/                     # Reglas inmutables del universo
│       │   ├── setting/               # Género, tono, reglas generales
│       │   │   ├── genero.md
│       │   │   ├── tono.md
│       │   │   ├── reglas_del_mundo.md
│       │   │   └── tecnologia_o_magia.md
│       │   ├── sistemas/              # Magia/tecnología: leyes, costes, límites (opcional)
│       │   │   ├── magia_dura.md
│       │   │   ├── poderes.md
│       │   │   └── limites.md
│       │   ├── geografia/
│       │   │   ├── facciones.md
│       │   │   └── mapa/              # Regiones, ciudades, rutas
│       │   │       ├── regiones.md
│       │   │       ├── ciudades.md
│       │   │       └── rutas_y_lugares.md
│       │   └── eventos_pasivos.md
│       ├── tension/
│       │   └── curva_maestra.md       # Curva de tensión macro del proyecto
│       ├── linea_temporal/
│       │   └── cronologia.md
│       ├── personajes/                # Perfiles jerarquizados y modulares
│       │   └── 001_vlad_tenebris/
│       │       ├── ficha.md           # Ficha completa modular
│       │       ├── relaciones.md
│       │       ├── evolucion.md
│       │       └── apariencia.md
│       ├── arcos/                     # Arcos narrativos
│       │   └── 001_genesis/
│       │       ├── resumen_arco.md
│       │       ├── curva_tension.md   # Curva micro del arco
│       │       ├── objetivos.md
│       │       └── capitulos/
│       │           └── 001_despertar/
│       │               ├── borrador.md
│       │               ├── resumen_capitulo.md
│       │               ├── cambios_cliente.txt
│       │               ├── texto_v<N>.md
│       │               ├── contexto_enviado_v<N>.md
│       │               ├── analisis_ritmo_v<N>.md
│       │               ├── log_auditoria_narrativa_v<N>.md
│       │               └── log_auditoria_formato_v<N>.md
│       ├── recursos/                  # Assets: portadas, CSS, ilustraciones, mapa de voces
│       │   └── mapa_voces.json
│       └── distribucion/              # Productos terminados
│           ├── epub/
│           ├── audio/
│           └── video/
│
├── tests/                             # Suite de pytest
├── .env.example                       # Variables de entorno requeridas
├── requirements.txt                   # Dependencias del sistema
├── pyproject.toml                     # Empaquetado y scripts de entrada
├── AGENTS.md                          # Reglas para otros agentes de código
├── .gitignore                         # Ignorados de producción
└── README.md                          # Este documento
```

---

## WorkSchema y modelo de slugs

MORGENSTERN v13.3 no asume que toda obra sea una novela con `arcos/capitulos`. Cada proyecto define su **`WorkSchema`** (`novela`, `saga`, `manual_tecnico`, `ensayo`, `divulgacion`...) y el motor genera la jerarquía de carpetas a partir de él.

- **Nivel hoja**: el contenedor más profundo del esquema. En una novela es el capítulo; en un manual técnico puede ser la sección dentro de un capítulo dentro de una parte.
- **Slugs**: tupla de slugs (`tuple[str, ...]`) que identifica un nivel hoja desde la raíz del proyecto. Para una novela de dos niveles es `(arco, capitulo)`; para un manual de tres niveles es `(parte, capitulo, seccion)`.
- **APIs internas**: `Task`, `Artifact`, `TaskRegistry`, `ArtifactService`, `MultiAgentAuditor`, `CanonGuard` y los locks trabajan con `slugs`. Los nombres `arco` y `capitulo` se mantienen como propiedades/alias de compatibilidad para novelas, pero el código de producción no debe depender de ellos.
- **Rutas**: usa `herramientas.paths.ruta_nivel_hoja(proyecto, *slugs)` en lugar de construir rutas como `proyectos/X/arcos/Y/capitulos/Z`. Bricks y el CLI headless resuelven rutas automáticamente según el esquema activo.

### Ejemplos de esquemas

| Esquema       | Jerarquía de carpetas generada                                      | Slugs de ejemplo                |
|---------------|----------------------------------------------------------------------|---------------------------------|
| `novela`      | `arcos/<arco>/capitulos/<cap>/`                                      | `("001_acto_1", "001_inicio")`  |
| `manual_tecnico` | `partes/<parte>/capitulos/<cap>/secciones/<sec>/`                 | `("001_intro", "002_instala", "001_requisitos")` |
| `saga`        | `tomos/<tomo>/arcos/<arco>/capitulos/<cap>/`                         | `("001_tomo", "001_acto", "001_cap")` |

---

## El Enjambre: Diagrama de Flujo

```
┌──────────────────────────────────────────────────────────────────────┐
│                              INPUT                                    │
│  <niveles_hoja>/*/borrador.md + cambios_cliente.txt + brief          │
└──────────────────────────────────┬───────────────────────────────────┘
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                     CONTEXT BUILDER                                   │
│  Config → Capa Inmutable → Curva Maestra → Arco → Capítulo → Personajes
│  Filtro inteligente de personajes según aparición en el borrador.    │
└──────────────────────────────────┬───────────────────────────────────┘
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                       REDACTOR / INJECTOR                             │
│  System Prompt: redactor.md  |  client_injector.py (quirúrgico)      │
│  Tarea: transformar borrador en texto.md con voz, ritmo y continuidad │
└──────────────────────────────────┬───────────────────────────────────┘
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    AUDITOR NARRATIVO                                  │
│  System Prompt: auditor_narrativo.md                                  │
│  Tarea: verificar continuidad, arco, coherencia y curva de tensión.   │
│  Output: APROBADO / RECHAZADO + log de fallos                         │
└──────────────────────────────────┬───────────────────────────────────┘
│  RECHAZADO → se inyecta el feedback al Redactor y se reintenta        │
│  (máx. 3 iteraciones). Luego Auditor de Formato.                      │
└──────────────────────────────────┬───────────────────────────────────┘
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                     AUDITOR DE FORMATO                                │
│  System Prompt: auditor_formato.md                                    │
│  Tarea: validar tipografía, estructura Markdown y limpieza de IA.     │
│  Output: texto final limpio + resumen de capítulo                     │
└──────────────────────────────────┬───────────────────────────────────┘
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    VALIDADOR TÉCNICO                                  │
│  Verifica: estructura, presupuesto de tokens, EPUB, audio y vídeo.    │
└──────────────────────────────────┬───────────────────────────────────┘
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                         OUTPUT                                        │
│  ├── <nivel_hoja>/texto_v<N>.md                                       │
│  ├── <nivel_hoja>/contexto_enviado_v<N>.md                            │
│  ├── <nivel_hoja>/log_auditoria_narrativa_v<N>.md                     │
│  ├── <nivel_hoja>/log_auditoria_formato_v<N>.md                       │
│  ├── <nivel_hoja>/resumen_<nivel>.md                                  │
│  ├── <contenedores_intermedios>/resumen_<contenedor>.md               │
│  ├── tension/curva_maestra.md                                         │
│  ├── distribucion/epub/*.epub                                         │
│  ├── distribucion/audio/*.mp3 / *.wav                                 │
│  └── distribucion/video/*.mp4                                         │
└──────────────────────────────────────────────────────────────────────┘
```

---

## Instalación

Para abrir la misma versión en Linux y Windows, consulta
[sincronización entre equipos](SINCRONIZACION.md). La rama actual predeterminada
es `sync/cachyos-2026-09-30`; las obras y la configuración local se trasladan aparte.

### Opción A: instalación automática (recomendada)

El instalador crea el entorno virtual, instala el motor y los extras de desarrollo,
prepara `.env`, configura los hooks y ejecuta el diagnóstico. Los modelos TTS y
embeddings se instalan solo al seleccionar sus extras.

```powershell
# Windows
.\setup.bat
# Opciones: -Desktop -BuildNative -SkipConfig -Extras "dev,audio"
```

```bash
# Linux / macOS
./setup.sh
# Opcional: MORGENSTERN_BUILD_NATIVE=1 MORGENSTERN_INSTALL_EXTRAS=dev,audio ./setup.sh
```

En Linux se aprovisiona FFmpeg si falta; macOS indica cómo instalarlo con Brew.
En Windows, el instalador avisa si falta FFmpeg y muestra el comando de Winget.
Los entry points quedan disponibles en `.venv/bin/` (Linux) o `.venv/Scripts/`
(Windows). El instalador Linux ofrece crear wrappers en `~/.local/bin`.
Para automatizar Windows sin abrir el configurador interactivo:

```powershell
powershell -NoProfile -File setup.ps1 -SkipConfig
```

### Opción B: instalación manual

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e .
```

Para audio local con GPU:

```bash
.venv/Scripts/python.exe -m pip install -e ".[audio]"
```

### Configuración inicial

El asistente interactivo genera o actualiza tu `.env` sin editar texto manual:

```bash
morgen config
```

También puedes diagnosticar dependencias y credenciales en cualquier momento:

```bash
morgen doctor
```

`morgen doctor` verifica sqlite-vec, FFmpeg/ffprobe (PATH o `bin/`), la escritura en `proyectos/`, locks huérfanos con PID muerto (solo los reporta, nunca los borra), la validez de `config_proyecto.md` de cada proyecto contra los `WORK_SCHEMAS`, la integridad de los manifiestos de distribución y el proveedor de LLM activo (`LLM_PROVIDER`). Las APIs de otros proveedores que no estén configuradas o tengan placeholders se muestran como `SKIP`, no como errores críticos.

Para healthchecks y diagnósticos reproducibles sin depender de Internet, usa
`morgen doctor --offline`. Este modo valida el motor local y omite todos los
pings HTTP a proveedores.

O realizar un test de integración completo del flujo con Kimi y los pipelines de renderizado:

```bash
morgen prueba
```

### Docker (opcional)

Para un entorno aislado sin instalar dependencias locales:

```bash
docker compose run --rm morgenstern doctor --offline
docker compose run --rm morgenstern config
```

---

## Quickstart

Flujo mínimo de principio a fin con el CLI headless (`morgen`):

```bash
# 0. Diagnóstico del entorno
morgen doctor

# 1. Crear el proyecto
morgen init --slug mi_obra --nombre "Mi Obra" --tipo-obra novela --esquema novela

# 2. Crear arco y capítulo
morgen create --proyecto mi_obra --tipo arco --slug genesis --titulo "El Génesis"
morgen create --proyecto mi_obra --tipo capitulo --slug despertar --titulo "El Despertar" \
  --padre 001_genesis

# 3. Producir el capítulo en piloto automático (encola los niveles sin texto)
morgen autopilot --proyecto mi_obra

# 4. Exportar a EPUB
morgen export --proyecto mi_obra --titulo "Mi Obra" --autor "Autor" --formato epub
```

Para el flujo interactivo (chat con el agente, confirmaciones visuales y autopilot
conversacional), lanza la TUI:

```bash
morgenstern   # o su alias: morgen-tui
```

---

## Interactive CLI v13.3 — Conversacional estilo Claude Code

`morgenstern` es ahora una TUI conversacional full-screen construida con `Textual` (renderizado `Rich`): muestra el historial como un chat profesional, tarjetas de tool calls, confirmaciones visuales con diff y una barra de métricas por turno.

Mantiene todas las capacidades del motor: **staging de artefactos**, **modos de vuelo** (manual/plan/auto/halted/waiting), **tool calling nativo y emulado** con la jaula semántica, **compactación de memoria**, **recuperación de contexto híbrida** (TF-IDF + embeddings + sqlite-vec), **dashboard de producción**, **fallback a LLM local** (Ollama/vLLM), **exportación integral** (EPUB + audio + vídeo), **caché incremental** por hash, **notificaciones de freno de emergencia** y **auditoría multi-agente**.

### Lanzar la aplicación interactiva

```bash
# Comando principal (recomendado)
morgenstern

# Alias
morgen-tui
```

### Layout y atajos

- **Chat**: historial scrollable con burbujas de usuario (`Tú`) y agente (`MORGENSTERN`), mensajes de sistema y tarjetas de herramientas.
- **Input**: prompt `>` con autocompletado fuzzy de comandos slash (`/`), historial persistente (flechas arriba/abajo) y entrada multilínea (`Shift+Enter`).
- **Adjuntos**: incluye rutas con `@ruta/archivo.md` para pasar contexto al agente.
- **Barra de métricas**: tokens de entrada/salida y coste estimado tras cada respuesta del agente.

Cualquier texto que no empiece por `/` se envía directamente al agente de chat.

### Comandos slash

| Comando | Descripción |
|---|---|
| `/help` | Muestra la ayuda de comandos disponibles. |
| `/exit` | Cierra la sesión. |
| `/clear` | Limpia el historial visible. |
| `/project [slug]` | Cambia de proyecto o lista los disponibles. |
| `/status` | Resumen del proyecto/nodo activo. |
| `/build` | Genera un borrador del nivel hoja activo. |
| `/export [formato]` | Exporta el nodo activo o el proyecto completo. |
| `/autopilot [objetivo]` | Planifica y/o ejecuta el piloto automático. |
| `/accept` | Aplica la confirmación pendiente. |
| `/deny` | Rechaza la confirmación pendiente. |
| `/tools` | Lista las herramientas del agente. |
| `/model prov mod` | Cambia proveedor y modelo LLM. |
| `/save` | Guarda el historial de chat persistente. |
| `/redactar` | Orquesta el capítulo activo. |
| `/auditar` | Audita el capítulo activo. |
| `/validar` | Valida el capítulo activo. |
| `/compilar` | Compila el proyecto activo a EPUB. |
| `/audio` | Renderiza el audiolibro en segundo plano. |
| `/video` | Renderiza el trailer en segundo plano. |
| `/inyectar` | Aplica los cambios del cliente al capítulo activo. |
| `/resumen` | Muestra el resumen del proyecto/arco/capítulo activo. |
| `/personajes` | Lista los personajes del proyecto activo. |
| `/mundo` | Lista los archivos de mundo del proyecto activo. |
| `/config` | Muestra la configuración de entorno relevante. |
| `/find <patrón>` | Busca y selecciona un nodo en el explorador. |
| `/chat <mensaje>` | Envía un mensaje al agente. |
| `/chat nuevo <nombre>` | Crea una nueva sesión de chat para el capítulo. |
| `/chat listar` | Lista las sesiones de chat del capítulo. |
| `/chat cargar <nombre>` | Carga una sesión de chat. |
| `/chat borrar <nombre>` | Borra una sesión de chat. |
| `/chat renombrar <viejo> <nuevo>` | Renombra una sesión de chat. |
| `/sesiones` | Abre el selector visual interactivo de sesiones de chat. |
| `/adjuntar` | Adjunta un archivo local al chat asíncronamente con borrado atómico. |
| `/system` | Abre el editor modal del system prompt del proyecto. |
| `/artefactos` | Lista artefactos en staging del proyecto activo. |
| `/aceptar <task_id>` | Aplica un artefacto de staging al capítulo. |
| `/denegar <task_id>` | Rechaza un artefacto de staging. |
| `/modificar <task_id> <feedback>` | Guarda feedback para refinar un artefacto. |
| `/revert <task_id>` | Deshace la aplicación de un artefacto generando una nueva versión. |
| `/plan [descripción]` | Activa modo planificador con tareas del proyecto. |
| `/auto` | Ejecuta tareas aprobadas en piloto automático. |
| `/autopilot <objetivo>` | Planifica y ejecuta un objetivo de producción completo. |
| `/autopilot_continue` | Reanuda un piloto automático interrumpido. |
| `/autopilot_status` | Muestra el estado del piloto automático. |
| `/autopilot_stop` | Detiene el piloto automático. |
| `/stop` | Alias para detener el piloto automático. |
| `/status` | Muestra el cuadro de mandos del proyecto activo. |
| `/costes` | Muestra tokens e iteraciones consumidas por el LLM. |
| `/dashboard` | Abre el dashboard de producción y métricas. |
| `/stream <mensaje>` | Envía un mensaje al agente con streaming de tokens. |
| `/exportar [alcance] [formato]` | Exporta `capitulo`/`arco`/`obra` a EPUB o Markdown. |
| `/guardar` | Fuerza el guardado del chat activo. |
| `/compactar` | Compacta manualmente la memoria del chat. |
| `/limpiar_chat` | Limpia el historial visible del chat. |

### Personalización del agente

El system prompt del agente de chat se resuelve en este orden:

1. `proyectos/<slug>/.agentes/prompts/agente_tui_v2.md` (específico del proyecto)
2. `herramientas/prompts/agente_tui_v2.md` (global por defecto)
3. Fallback a `agente_tui.md` (legacy)
4. Fallback interno

Desde el bucle interactivo puedes editarlo en caliente con `/system`. Pega el nuevo prompt y pulsa `Ctrl+D` (`Ctrl+Z` en Windows) para guardar. Se persistirá en el proyecto (o global si no hay proyecto activo).

### Jaula semántica del agente

El agente v2 dispone de 6 palancas controladas:

- `read(ruta)` — lectura restringida a archivos del proyecto.
- `edit_staging(task_id, contenido)` — escritura obligatoriamente en staging.
- `audit(proyecto, slugs)` — validación + estado estructurado de un nivel hoja.
- `plan(accion, parametros)` — manipulación del registro de tareas.
- `search_lore(consulta, top_k)` — recuperación RAG semántica del lore y mundo.
- `compile_verify(slugs)` — compilación de prueba a EPUB asíncrona para verificación técnica.

Para invocar una herramienta, el modelo responde exactamente:

```
TOOL:{"nombre": "read", "argumentos": {"ruta": "arcos/001_genesis/capitulos/001_despertar/borrador.md"}}
```

### Notificaciones de freno de emergencia

Cuando el piloto automático muta a `AUTO_HALTED`, MORGENSTERN puede disparar alertas vía webhook, Discord, Slack o Telegram. Configura el proveedor en `.env`:

```env
MORGENSTERN_NOTIFY_PROVIDER=discord
MORGENSTERN_NOTIFY_URL=https://discord.com/api/webhooks/...
```

El payload incluye proyecto, arco, capítulo, razón del halt y timestamp.

### Auditoría multi-agente (opt-in)

Activando `MORGENSTERN_USE_MULTI_AGENT_AUDIT=true`, el autopilot no se conforma con una auditoría técnica. Lanza un panel de tres especialistas:

- **Auditor de Estilo** — modismos de IA, diálogos con guion largo (`—`), repeticiones.
- **Auditor de Canon** — coherencia con el lore, reglas del mundo y cronología.
- **Auditor de Estructura** — ritmo, curva de tensión y arco del capítulo.

Un agente síntesis con voto binario y firma editorial emite el veredicto final en máximo dos rondas.

### Backend vectorial sqlite-vec

Por defecto (`MORGENSTERN_USE_SQLITE_VEC=true`), los embeddings se almacenan en una base SQLite embebida con `sqlite-vec`, permitiendo búsquedas vectoriales escalables sin servicios externos. El índice JSON legacy se mantiene como respaldo; desactiva el flag para usarlo.

## CLI headless (`morgen`)

Para CI/CD y automatización, MORGENSTERN expone el comando `morgen` con subcomandos headless que no requieren interfaz interactiva. El CLI respeta el **esquema estructural** de cada proyecto (novela, saga, manual técnico, ensayo...), por lo que `init` y `create` adaptan automáticamente las carpetas y plantillas.

### Crear un nuevo proyecto

```bash
morgen init \
  --slug mi_nueva_ip \
  --nombre "Título de la Obra" \
  --tipo-obra novela \
  --esquema novela \
  --genero fantasia \
  --subgenero "fantasia_epica" \
  --tono epico \
  --estilo "tercera_persona_cercana" \
  --pov "tercera_persona" \
  --publico "adulto_joven" \
  --longitud "novela_larga"
```

Esquemas disponibles: `novela`, `saga`, `manual_tecnico`, `ensayo`, `divulgacion`, `libro_psicologia`, `libro_economia`.

### Crear estructura y personajes

Crea un contenedor del esquema activo (`tomo`, `parte`, `arco`, `capitulo`, `seccion`) o un personaje. Usa `--padre` repetible para niveles anidados:

```bash
# Novela: arco y capítulo
morgen create --proyecto mi_nueva_ip --tipo arco --slug genesis --titulo "El Génesis"
morgen create --proyecto mi_nueva_ip --tipo capitulo --slug despertar --titulo "El Despertar" \
  --padre 001_genesis

# Manual técnico: parte, capítulo y sección
morgen create --proyecto mi_manual --tipo parte --slug introduccion --titulo "Introducción"
morgen create --proyecto mi_manual --tipo capitulo --slug presentacion --titulo "Presentación" \
  --padre 001_introduccion
morgen create --proyecto mi_manual --tipo seccion --slug objetivos --titulo "Objetivos" \
  --padre 001_introduccion --padre 001_presentacion

# Personaje
morgen create --proyecto mi_nueva_ip --tipo personaje --slug vlad_tenebris --titulo "Vlad Tenebris" \
  --rol protagonista
```

### Estado del proyecto

```bash
morgen status --proyecto mi_nueva_ip
```

Muestra el esquema activo, el dominio, la cadena de niveles y los contenedores raíz existentes.

### Generar un borrador

```bash
morgen build \
  --proyecto mi_nueva_ip \
  --arco 001_genesis \
  --capitulo 001_despertar
```

### Exportar entregables

```bash
morgen export \
  --proyecto mi_nueva_ip \
  --titulo "Título de la Obra" \
  --autor "Nombre del Autor" \
  --formato epub,audio,video
```

Exportación parcial de un subárbol (solo EPUB) usando `slugs`:

```bash
morgen export \
  --proyecto mi_nueva_ip \
  --titulo "Título de la Obra" \
  --autor "Nombre del Autor" \
  --formato epub \
  --slugs 001_genesis 001_despertar
```

Exportación con metadatos EPUB ricos y validación previa omitida:

```bash
morgen export \
  --proyecto mi_nueva_ip \
  --titulo "Título de la Obra" \
  --autor "Nombre del Autor" \
  --descripcion "Sinopsis de la obra" \
  --serie "Saga Morgenstern" \
  --numero-tomo 1 \
  --editorial "Morgenstern Press" \
  --isbn "978-3-16-148410-0" \
  --derechos "© 2026 Morgenstern" \
  --fecha-publicacion 2026-07-08 \
  --formato epub \
  --skip-validacion
```

### Piloto automático headless

```bash
morgen autopilot \
  --proyecto mi_nueva_ip \
  --plan ruta/a/plan.txt \
  --max-intentos 3
```

---

## Acabado profesional y validación de entregables (Fase 5)

Antes de que un producto salga del taller, el motor aplica un acabado profesional automatizado:

- **Normalización tipográfica** (`herramientas/typo_fixer.py`): comillas latinas `«»`, elipsis `…`, em-dashes `—` y espacios irregulares. Activa en generación de borradores con `MORGENSTERN_AUTO_TYPO_FIX=true`.
- **Mastering de audio** (`herramientas/audio_mastering.py`): cada capítulo WAV pasa por `loudnorm` (-16 LUFS) y fades. Deshabilita con `TTS_SKIP_MASTERING=true`.
- **Metadatos EPUB ricos**: título, autor, descripción, serie, número de tomo, editorial, ISBN, derechos y fecha de publicación. Se leen de CLI, variables `MORGENSTERN_EPUB_*` o `proyectos/<slug>/.agentes/config_export.json`.
- **TOC jerárquico**: el EPUB genera secciones por arco con sus capítulos como ítems.
- **Validación previa**: `DeliveryPipeline` ejecuta `CanonGuard` y `MultiAgentAuditor` antes de exportar cuando están activados. Fallos críticos abortan la exportación salvo `--skip-validacion`.
- **Subtítulos SRT**: `PipelineVideo` genera un `.srt` aproximado junto al MP4.

## Comandos CLI

Para automatización y CI/CD se recomienda el CLI headless (`morgen init/create/build/export/status/autopilot`). Los ejemplos de esta sección usan directamente el módulo `herramientas.bricks` para casos en los que se quiera invocar la utilidad sin el entry point principal.

### Crear un nuevo proyecto con Bricks

```bash
.venv/Scripts/python.exe -m herramientas.bricks init \
  mi_nueva_ip \
  --nombre "Título de la Obra" \
  --genero fantasia \
  --subgenero "fantasia_epica" \
  --tono epico \
  --estilo "tercera_persona_cercana" \
  --pov "tercera_persona" \
  --publico "adulto_joven" \
  --longitud "novela_larga"
```

### Crear un arco narrativo

```bash
.venv/Scripts/python.exe -m herramientas.bricks arco \
  mi_nueva_ip \
  --slug genesis \
  --titulo "El Génesis" \
  --tipo setup \
  --posicion 1
```

### Crear un capítulo

```bash
.venv/Scripts/python.exe -m herramientas.bricks capitulo \
  mi_nueva_ip \
  --arco 001_genesis \
  --slug despertar \
  --titulo "El Despertar" \
  --beat setup \
  --tension 3 \
  --emocion curiosidad
```

### Crear un personaje

```bash
.venv/Scripts/python.exe -m herramientas.bricks personaje \
  mi_nueva_ip \
  "Vlad Tenebris" \
  --rol protagonista \
  --edad "27" \
  --esencia Oscuridad \
  --nivel "18/20"
```

### Generar o regenerar un capítulo con Kimi (por defecto)

```bash
.venv/Scripts/python.exe -m herramientas.orquestador \
  --proyecto mi_nueva_ip \
  --arco 001_genesis \
  --capitulo 001_despertar \
  --workers 4 \
  --modo escritura
```

### Simulación sin gastar tokens (proveedor mock)

```bash
.venv/Scripts/python.exe -m herramientas.orquestador \
  --proyecto mi_nueva_ip \
  --arco 001_genesis \
  --capitulo 001_despertar \
  --proveedor mock
```

### Reescritura quirúrgica desde cambios del cliente

```bash
.venv/Scripts/python.exe -m herramientas.client_injector \
  --proyecto mi_nueva_ip \
  --arco 001_genesis \
  --capitulo 001_despertar
```

### Compilar EPUB

```bash
.venv/Scripts/python.exe -m herramientas.compilador \
  --proyecto mi_nueva_ip \
  --titulo "Título de la Obra" \
  --autor "Nombre del Autor" \
  --portada recursos/portada.jpg
```

### Generar audiolibro

```bash
.venv/Scripts/python.exe -m herramientas.audio_pipeline \
  --proyecto mi_nueva_ip \
  --motor kokoro
```

### Generar audiolibro con multi-voz

Crea `proyectos/<ip>/recursos/mapa_voces.json`:

```json
{
  "NARRADOR": "ef_dora",
  "PROTAGONISTA": "em_alex",
  "ANTAGONISTA": "em_santa",
  "DEUTAGONISTA": "ef_dora"
}
```

El pipeline detecta automáticamente líneas de diálogo (que empiezan con `—`) y asigna la voz del personaje si su nombre aparece en la línea. Luego ejecuta:

```bash
.venv/Scripts/python.exe -m herramientas.audio_pipeline \
  --proyecto mi_nueva_ip \
  --motor kokoro
```

Para forzar una sola voz:

```bash
.venv/Scripts/python.exe -m herramientas.audio_pipeline \
  --proyecto mi_nueva_ip \
  --motor kokoro \
  --no-multivoz
```

### Generar vídeo promocional

```bash
.venv/Scripts/python.exe -m herramientas.video_pipeline \
  --proyecto mi_nueva_ip \
  --audio distribucion/audio/capitulo_001.wav \
  --visuales recursos/loops/
```

### Validar un EPUB generado

```bash
.venv/Scripts/python.exe -m herramientas.validadores \
  --epub proyectos/mi_nueva_ip/distribucion/epub/mi_nueva_ip.epub
```

### Ejecutar validación estructural del proyecto

```bash
.venv/Scripts/python.exe -m herramientas.validadores \
  --proyecto mi_nueva_ip \
  --arco 001_genesis \
  --capitulo 001_despertar
```

### Ejecutar tests

```bash
.venv/Scripts/python.exe -m pytest tests/ -v
```

El runner usa automáticamente hasta **4 procesos** (`pytest-xdist`, reparto `worksteal`),
también en CI y en el hook de pre-commit. Cada prueba tiene su propio directorio temporal:
las rutas relativas, proyectos, logs, caché y distribución quedan fuera del repositorio.
No se carga el `.env` personal ni se heredan claves de proveedores en las pruebas unitarias.
Los temporales se eliminan al terminar, tanto si las pruebas pasan como si fallan; no hace
falta borrar carpetas de `proyectos/` a mano. Un cierre forzado del proceso desde el sistema
operativo puede impedir la limpieza.

Para depurar en serie: `python -m pytest tests/ -n 0 -q`. Para conservar los temporales de
una ejecución: añade `-o tmp_path_retention_policy=all -o tmp_path_retention_count=1`.
La cobertura sigue siendo obligatoria en la suite completa.

---

## Configuración rápida para Kimi (Moonshot AI / Kimi Coding)

1. Copia el ejemplo de entorno:

```bash
cp .env.example .env
```

2. Edita `.env` y pega tu clave de Kimi:

```env
LLM_PROVIDER=kimi
KIMI_API_KEY=sk-<tu-clave-kimi>
LLM_MODEL=kimi-k2.5
```

> **Nota sobre el endpoint**: el cliente detecta automáticamente el servidor correcto según el prefijo de la key:
> - Keys `sk-kimi-*` → `https://api.kimi.com/coding/v1` (Kimi Coding).
> - Otras keys de Moonshot → `https://api.moonshot.cn/v1`.
> Solo define `KIMI_BASE_URL` si usas un proxy o endpoint personalizado.

> **Nota sobre el modelo**: los modelos `kimi-k2.*` son razonadores y el cliente fuerza `temperature=1` automáticamente.

3. Ejecuta:

```bash
.venv/Scripts/python.exe -m herramientas.orquestador \
  --proyecto mi_nueva_ip \
  --arco 001_genesis \
  --capitulo 001_despertar
```

## Variables de entorno adicionales de v13.3

```env
# Presupuesto diario de LLM en USD (0.0 para bloquear todo gasto, vacío para ilimitado)
LLM_DAILY_BUDGET_LIMIT=5.0

# Reintentos y fallback transparente a proveedor local (ollama | vllm)
LLM_MAX_RETRIES=3
LLM_FALLBACK_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:7b
VLLM_BASE_URL=http://localhost:8000/v1
VLLM_MODEL=meta-llama/Meta-Llama-3-8B-Instruct
LLM_LOCAL_FALLBACK_ENABLED=false

# OpenRouter (enrutador de modelos compatibles con OpenAI)
OPENROUTER_API_KEY=sk-or-...
OPENROUTER_HTTP_REFERER=https://morgenstern.local
OPENROUTER_X_TITLE=MORGENSTERN

# DeepSeek (API nativa compatible con OpenAI)
DEEPSEEK_API_KEY=sk-...

# Embeddings: openai | ollama | local | mock (openai por defecto; si falla, fallback a TF-IDF)
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_MAX_RETRIES=3
OLLAMA_BASE_URL=http://localhost:11434

# Notificaciones de freno de emergencia: noop | webhook | discord | slack | telegram
MORGENSTERN_NOTIFY_PROVIDER=noop
MORGENSTERN_NOTIFY_URL=
MORGENSTERN_NOTIFY_TOKEN=
MORGENSTERN_NOTIFY_CHAT_ID=
MORGENSTERN_NOTIFY_TIMEOUT_SECONDS=10

# Panel de especialistas en autopilot: true | false
MORGENSTERN_USE_MULTI_AGENT_AUDIT=false

# Backend vectorial sqlite-vec: true | false
MORGENSTERN_USE_SQLITE_VEC=true

# Context Shield: ventana de contexto en tokens (solo si no se reconoce el modelo)
CONTEXT_TOKEN_BUDGET=128000

# Autopilot Auto-Curativo: parches quirúrgicos ante rechazos del auditor
MORGENSTERN_USE_PATCH_AGENT=true

# Semantic Canon Guard: pre-auditoría canónica offline en autopilot y doctor
MORGENSTERN_USE_CANON_GUARD=true

# Normalización tipográfica automática en generación de borradores
MORGENSTERN_AUTO_TYPO_FIX=true

# Mastering de audio (loudnorm + fades); desactivar para renderizado rápido
TTS_SKIP_MASTERING=false

# Metadatos EPUB por defecto (sobrescribibles por CLI o config_export.json)
MORGENSTERN_EPUB_EDITORIAL=Morgenstern Press
MORGENSTERN_EPUB_DERECHOS=© 2026 Morgenstern
```

### Context Shield

Si un payload (chat de la TUI, historial del agente o prompt del orquestador) supera el 85% de la ventana del modelo, el motor resume automáticamente los mensajes antiguos o trunca el texto excedente, evitando errores de "context window exceeded".

### Autopilot Auto-Curativo

Cuando el auditor rechaza un borrador, el autopilot no reescribe todo desde cero:
1. **Parche quirúrgico** (`PatchAgent`): localiza el fragmento conflictivo y lo corrige.
2. **Ajuste dinámico**: en el siguiente intento baja la temperatura e inyecta *constraints* negativos derivados de los fallos.
3. Solo tras agotar estas estrategias frena a `AUTO_HALTED`.

### Semantic Canon Guard

Validador canónico offline que parsea el lore, personajes y cronología del proyecto y detecta contradicciones narrativas (lugares destruidos, fechas imposibles, magia prohibida, personajes muertos) antes de gastar tokens en auditoría LLM.

### Git Auto-Checkpoint

Cada proyecto nuevo se inicializa como repositorio Git local. Antes de aplicar artefactos o inyectar cambios del cliente se crea un checkpoint silencioso. Si algo sale mal, `morgen restore --proyecto X --checkpoint Y` devuelve el proyecto a ese estado.

---

## Reglas de Oro

1. **Nunca edites `/proyectos/_plantilla_ip/` directamente.** Clónala y renómbrala.
2. **Todo prompt de control va en inglés.** Todo output publicable va en español.
3. **Un cambio del cliente solo toca `cambios_cliente.txt` y dispara reescritura quirúrgica.** Nada más.
4. **Ningún capítulo se compila sin pasar el validador técnico.**
5. **La curva de tensión manda sobre la inspiración.**
6. **Los capítulos viven dentro de su arco.** Los arcos viven dentro del proyecto.
7. **Los prefijos numéricos (001_, 002_) son sagrados.** Garantizan el orden de compilación.

---

## Stack Técnico

- **Orquestación**: Python 3.11+
- **LLMs**: Kimi (Moonshot AI) por defecto; OpenAI, Anthropic, Google, Ollama y vLLM como alternativas y fallback local.
- **Embeddings**: API compatible con OpenAI, Ollama local (`nomic-embed-text`), sentence-transformers o mock, con fallback a TF-IDF puro.
- **Recuperación de contexto**: TF-IDF + embeddings con RRF (Reciprocal Rank Fusion); backend vectorial embebido vía `sqlite-vec`.
- **Auditoría**: validadores técnicos + panel multi-agente opt-in con consenso a dos rondas.
- **Notificaciones**: webhooks genéricos, Discord, Slack y Telegram.
- **Templating**: Jinja2
- **Markdown → HTML**: `markdown` + `BeautifulSoup`
- **EPUB**: `EbookLib`
- **Audio local**: `F5-TTS` (calidad premium) / `Kokoro-82M` (rendimiento) / `Coqui TTS` (fallback)
- **Vídeo**: `FFmpeg` invocado por subprocesos Python
- **CLI interactivo**: `textual` + `rich`
- **CLI headless**: `typer` (`morgen`, `morgenstern`, etc.)
- **Configuración**: variables de entorno vía `.env`
- **Calidad de código**: hook de pre-commit con `ruff` y `pytest`.
- **Caché incremental**: hashes SHA-256 para audio, vídeo y EPUB vía `ManifestManager`.
- **Observabilidad**: métricas de tokens, costes y tiempos en `logs/metricas.jsonl`.
- **Tests**: `pytest` + `pytest-asyncio`; tests de integración opt-in bajo `tests/integration/`.
- **Lint**: `ruff`
- **Type checking**: `mypy`

---

## Checklist de Producción

Antes de declarar el motor listo para desplegar o entregar, ejecuta:

```bash
morgen doctor --json
pytest tests -q
ruff check herramientas tests
mypy herramientas --ignore-missing-imports --python-version 3.12
```

Todos los checks deben terminar sin errores.
