# MORGENSTERN

## Factoría Transmedia de Propiedad Intelectual

Este repositorio no es un bloc de notas creativo. Es un sistema industrial de manufactura literaria: una línea de ensamblaje automatizada que convierte materia prima narrativa —borradores caóticos, notas de cliente, mapas de mundo— en productos terminados: libros EPUB comercialmente válidos, audiolibros con voz clonada y activos de vídeo promocional.

El código no escribe la historia. El código controla la fábrica.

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
│   ├── api_client.py                  # Cliente unificado de LLM (Kimi/OpenAI/Anthropic/Gemini/OpenRouter/DeepSeek/Ollama/vLLM/Mock)
│   ├── orquestador.py                 # Pool de workers asíncronos + observabilidad de costes
│   ├── compilador.py                  # Markdown → EPUB con EbookLib
│   ├── validadores.py                 # Escudo técnico: estructura, formato, EPUB y presupuesto
│   ├── audio_pipeline.py              # Generación de audiolibros (Kokoro/F5-TTS/Coqui)
│   ├── video_pipeline.py              # Generación de clips promocionales con FFmpeg
│   ├── client_injector.py             # Reescritura quirúrgica desde cambios_cliente.txt
│   ├── bricks.py                      # Generador de proyectos, arcos, capítulos y personajes
│   ├── cli.py                         # CLI headless: morgen build/export/autopilot/doctor/config/prueba
│   ├── doctor.py                      # Diagnóstico de dependencias, credenciales y sanity checks
│   ├── setup_assistant.py             # Asistente interactivo de configuración inicial
│   ├── config.py                      # Constantes y paths centralizados
│   ├── paths.py                       # Resolución de rutas del monorepo
│   ├── services/                      # Capa de servicios desacoplada de la TUI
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
│   │   ├── tool_registry.py           # Jaula semántica de 6 palancas
│   │   └── vector_store.py            # Backend vectorial sqlite-vec
│   ├── tui/                           # Interfaz de terminal con Textual
│   │   ├── app.py                     # Aplicación principal
│   │   ├── command_provider.py        # Paleta de comandos /
│   │   ├── screens/                   # Pantallas modales
│   │   └── widgets/                   # Paneles reutilizables
│   ├── tui_services.py                # Servicios llamados por la TUI
│   ├── tui_tools.py                   # Fachada legacy de herramientas del agente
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

## El Enjambre: Diagrama de Flujo

```
┌──────────────────────────────────────────────────────────────────────┐
│                              INPUT                                    │
│  arcos/*/capitulos/*/borrador.md + cambios_cliente.txt + brief       │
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
│  ├── arcos/<arco>/capitulos/<cap>/texto_v<N>.md                       │
│  ├── arcos/<arco>/capitulos/<cap>/contexto_enviado_v<N>.md            │
│  ├── arcos/<arco>/capitulos/<cap>/log_auditoria_narrativa_v<N>.md     │
│  ├── arcos/<arco>/capitulos/<cap>/log_auditoria_formato_v<N>.md       │
│  ├── arcos/<arco>/capitulos/<cap>/resumen_capitulo.md                 │
│  ├── arcos/<arco>/resumen_arco.md                                     │
│  ├── tension/curva_maestra.md                                         │
│  ├── distribucion/epub/*.epub                                         │
│  ├── distribucion/audio/*.mp3 / *.wav                                 │
│  └── distribucion/video/*.mp4                                         │
└──────────────────────────────────────────────────────────────────────┘
```

---

## Instalación

### Opción A: instalación automática (recomendada)

Ejecuta el script de un solo clic para tu sistema operativo. Creará el entorno virtual, instalará las dependencias, descargará FFmpeg si falta, configurará el hook de pre-commit, generará `.env` desde la plantilla y ejecutará el diagnóstico:

```bash
# Windows
setup.bat

# Linux / macOS
./setup.sh
```

> **Nota**: `setup.sh` en macOS solo avisa para instalar FFmpeg vía `brew`; en Linux descarga una build estática automáticamente.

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

O realizar un test de integración completo del flujo con Kimi y los pipelines de renderizado:

```bash
morgen prueba
```

### Docker (opcional)

Para un entorno aislado sin instalar dependencias locales:

```bash
docker compose run --rm morgenstern doctor
docker compose run --rm morgenstern config
```

---

## TUI — Terminal User Interface v13.0

MORGENSTERN incluye una interfaz interactiva basada en Textual para explorar proyectos, leer capítulos, chatear con el agente literario y ejecutar los pipelines sin salir de la terminal.

La v13.0 añade y consolida: **staging de artefactos**, **modos de vuelo** (manual/plan/auto), **tool calling emulado** con 6 palancas semánticas, **compactación de memoria**, **recuperación de contexto híbrida** (TF-IDF + embeddings + sqlite-vec), **streaming de tokens**, **dashboard de producción**, **fallback a LLM local** (Ollama/vLLM), **exportación integral** (EPUB + audio + vídeo), **caché incremental** por hash, **notificaciones de freno de emergencia** y **auditoría multi-agente** con panel de especialistas.

### Lanzar la TUI

```bash
# Comando principal (recomendado)
morgenstern

# Alias
morgen-tui
```

### Atajos de teclado

| Tecla | Acción |
|---|---|
| `1` | Pestaña Explorador |
| `2` | Pestaña Consola |
| `3` | Pestaña Chat |
| `/` | Abre la paleta de comandos (fuzzy finder) |
| `q` | Salir |
| `r` | Redactar capítulo activo |
| `a` | Auditar capítulo activo |
| `v` | Validar capítulo activo |
| `b` | Compilar proyecto activo |
| `i` | Inyectar cambios del cliente |

### Comandos slash

Cualquier texto que no empiece por `/` se envía directamente al agente de chat. No necesitas memorizar comandos para preguntar.

Pulsa `/` para abrir la **paleta de comandos**: navega con las flechas, escribe para filtrar fuzzy y pulsa `Enter` para ejecutar. Los comandos que admiten argumentos se insertan en el input con un espacio al final para que completes.

| Comando | Descripción |
|---|---|
| `/help` | Muestra la ayuda completa en el visor. |
| `/info` | Muestra versión, entorno y estado del sistema. |
| `/clear` | Limpia la consola. |
| `/prueba` | Ejecuta la prueba de integración y diagnóstico de Kimi. |
| `/reload` | Recarga el explorador de proyectos. |
| `/tema` | Alterna entre modo claro y oscuro. |
| `/init [slug] [--nombre N]` | Crea un nuevo proyecto (interactivo si omites el slug). |
| `/arco <p> <slug> <título>` | Crea un arco en un proyecto. |
| `/capitulo <p> <a> <slug> <título>` | Crea un capítulo en un arco. |
| `/personaje <p> <nombre> [--rol R]` | Crea un personaje. |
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
| `/stop` | Detiene el piloto automático. |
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

Desde la TUI puedes editarlo en caliente con `/system`, que abre un editor modal. Escribe el prompt, pulsa **Guardar** y se persistirá en el proyecto (o global si no hay proyecto activo).

### Jaula semántica del agente

El agente v2 dispone de 6 palancas controladas:

- `read(ruta)` — lectura restringida a archivos del proyecto.
- `edit_staging(task_id, contenido)` — escritura obligatoriamente en staging.
- `audit(proyecto, arco, capitulo)` — validación + estado estructurado.
- `plan(accion, parametros)` — manipulación del registro de tareas.
- `search_lore(consulta, top_k)` — recuperación RAG semántica del lore y mundo.
- `compile_verify(arco, capitulo)` — compilación de prueba a EPUB asíncrona para verificación técnica.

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

Para CI/CD y automatización, MORGENSTERN expone el comando `morgen` con subcomandos headless que no requieren interfaz interactiva.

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

### Piloto automático headless

```bash
morgen autopilot \
  --proyecto mi_nueva_ip \
  --plan ruta/a/plan.txt \
  --max-intentos 3
```

## Comandos CLI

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

---

## Configuración rápida para Kimi (Moonshot AI / Kimi Coding)

1. Copia el ejemplo de entorno:

```bash
cp .env.example .env
```

2. Edita `.env` y pega tu clave de Kimi:

```env
LLM_PROVIDER=kimi
KIMI_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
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

## Variables de entorno adicionales de v13.0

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
- **TUI**: `textual`
- **CLI**: `argparse` (`morgen`, `morgenstern`, etc.)
- **Configuración**: variables de entorno vía `.env`
- **Calidad de código**: hook de pre-commit con `ruff` y `pytest`.
- **Caché incremental**: hashes SHA-256 para audio, vídeo y EPUB vía `ManifestManager`.
- **Observabilidad**: métricas de tokens, costes y tiempos en `logs/metricas.jsonl`.
- **Tests**: `pytest` + `pytest-asyncio`; tests de integración opt-in bajo `tests/integration/`.
- **Lint**: `ruff`
- **Type checking**: `mypy`
