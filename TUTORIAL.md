# Guía y Tutorial Exhaustivo — MORGENSTERN v13.2

¡Bienvenido al manual definitivo de **MORGENSTERN**! Esta guía técnica y operativa detalla la arquitectura, el flujo de trabajo cerrado de producción y cómo explotar al máximo el potencial del monorepo desde la aplicación interactiva full-screen (TUI), el CLI headless y la automatización desatendida (Autopilot).

---

## 1. Introducción y Arquitectura del Monorepo

MORGENSTERN es un monorepo industrial diseñado para la automatización, redacción, auditoría y distribución de propiedad intelectual (IP) literaria a gran escala. Su principio fundamental es la **separación estricta de responsabilidades**:

*   **`/herramientas/` (El Motor)**: Aloja toda la lógica de negocio reutilizable, los clientes de LLM (nativos y locales), el recuperador de contexto, la base de datos vectorial, los validadores de formato y los pipelines de renderizado final (EPUB, audio y vídeo). **Nunca contiene lore ni datos específicos de proyectos.**
*   **`/proyectos/` (Los Búnkeres de IP)**: Cada proyecto o universo narrativo es un subdirectorio aislado. Contiene su propia cronología, personajes, arcos, borradores, checkpoints de estado, histórico de chat y presupuestos de gasto. **Ningún proyecto puede importar o depender de otro.**

> **WorkSchema**: desde v13.2 el motor ya no asume la estructura fija `arcos/capitulos`. Cada proyecto define su esquema estructural (`novela`, `saga`, `manual_tecnico`, `ensayo`...) y los niveles se identifican internamente por una tupla de `slugs`. Los comandos y ejemplos de esta guía siguen usando novela por claridad, pero el mismo flujo aplica a cualquier esquema.

---

## 2. Puesta en Marcha y Configuración

El motor de MORGENSTERN v13.2 se configura a través de variables de entorno definidas en un archivo `.env` en la raíz del proyecto.

### Requisitos Previos
1. Python 3.11+.
2. Extensión C `sqlite-vec` (para soporte de memoria vectorial RAG de precisión).
3. `ffmpeg` y `ffprobe` en el PATH del sistema (para la exportación de vídeo). El script de instalación automática se encarga de descargarlos si faltan en Windows y Linux; en macOS avisa para instalar vía `brew`.

### Instalación automática (recomendada)

Ejecuta el script de un solo clic para tu sistema operativo. Creará el entorno virtual, instalará las dependencias, descargará FFmpeg si falta, configurará el hook de pre-commit, generará `.env` desde la plantilla, ejecutará el diagnóstico y **registrará los comandos `morgen` y `morgenstern` de forma global** para usarlos desde cualquier carpeta.

```powershell
# Windows
.\setup.bat

# Linux / macOS
./setup.sh
```

> **Sin reiniciar PowerShell**: `setup.bat` actualiza el PATH de la sesión actual, así que `morgen` y `morgenstern` funcionan en la misma ventana inmediatamente después de terminar.
>
> **Desde cualquier carpeta**: los wrappers cambian automáticamente al directorio del proyecto antes de ejecutar, por lo que `.env` y los paths relativos siempre son correctos.
>
> **Para saltar el "Pulsa Enter" final** (útil en scripts o CI):
> ```powershell
> .\setup.bat -NoWait
> ```

### Configuración asistida

En lugar de editar `.env` a mano, usa el asistente interactivo:

```bash
morgen config
```

En la aplicación `morgenstern`, pulsa **F2** o **Configurar** para elegir proveedor,
modelo, tema y respaldo local. Marca **Guardar preferencias** si quieres persistirlos en
`.env`; de lo contrario solo afectan a esta sesión. Las claves se introducen con
`morgen config` o editando el `.env` local, nunca en el chat.

El explorador lateral permite abrir proyectos y documentos. El botón `+` muestra un
formulario de proyecto; `+ Nivel` respeta el esquema activo. Revisa el preview y pulsa
**Aceptar** para materializarlo. **Adjuntar al chat** en el visor solo prepara el mensaje:
el contenido se comparte con el proveedor cuando lo envías (hasta 50 KiB por archivo).

**CHAT** conversa sin herramientas; **AUTO** permite usar el registro del agente. Puedes
inspeccionar las capacidades disponibles con **F1** y consultar los comandos con `/help`.
`/settings` abre configuración y `/explorer` alterna el árbol. Los comandos existentes
siguen funcionando. Usa `morgenstern --provider mock` para explorar la interfaz sin red.

### Diagnóstico

Verifica que sqlite-vec, FFmpeg y el proveedor de LLM activo funcionen correctamente:

```bash
morgen doctor
```

> **Nota**: las APIs de otros proveedores que no estén configuradas (o que contengan placeholders como `xxxxx`, `your-key`, etc.) se muestran como `SKIP`, no como fallos críticos. Solo el proveedor activo (`LLM_PROVIDER`) puede marcar el diagnóstico como fallido.
> Para comprobar únicamente dependencias y estado local, sin realizar llamadas
> de red, usa `morgen doctor --offline`.

### Hooks de pre-commit

Tras ejecutar `setup.bat`/`setup.sh`, Git usará `.githooks/pre-commit`. El hook bloquea commits de `.env`, claves y errores de `ruff`/`pytest`. Para forzar el uso manual:

```bash
git config core.hooksPath .githooks
```

### Variables de Entorno Clave (`.env`)
```bash
# Directorio raíz del monorepo
MORGENSTERN_ROOT="C:/Users/calin/Desktop/morgenstern"

# Proveedor de LLM Principal (kimi, openai, anthropic, gemini, openrouter, deepseek, ollama, vllm, mock)
LLM_PROVIDER="kimi"
KIMI_API_KEY="tu-api-key-aqui"
# KIMI_BASE_URL se deja vacío para resolución automática:
#   sk-kimi-*      -> https://api.kimi.com/coding/v1
#   otras keys     -> https://api.moonshot.cn/v1
# Solo sobrescribir si usas un proxy personalizado.
KIMI_BASE_URL=""
LLM_MODEL="kimi-k2.5"

# OpenRouter / DeepSeek
OPENROUTER_API_KEY="sk-or-..."
OPENROUTER_HTTP_REFERER="https://morgenstern.local"
OPENROUTER_X_TITLE="MORGENSTERN"
DEEPSEEK_API_KEY="sk-..."

# Reintentos y fallback automático ante cortes de red
LLM_MAX_RETRIES=3
LLM_FALLBACK_PROVIDER="ollama"
OLLAMA_BASE_URL="http://localhost:11434"
OLLAMA_MODEL="qwen2.5:7b"
LLM_LOCAL_FALLBACK_ENABLED=false

# Presupuesto diario de LLM en USD (0.0 para bloquear todo gasto, vacío para ilimitado)
LLM_DAILY_BUDGET_LIMIT=5.0

# Feature Flags de v13.2
MORGENSTERN_USE_SQLITE_VEC=true
MORGENSTERN_USE_MULTI_AGENT_AUDIT=true

# Context Shield: ventana de contexto en tokens (fallback si el modelo no es conocido)
CONTEXT_TOKEN_BUDGET=128000

# Autopilot Auto-Curativo: parches quirúrgicos ante rechazos del auditor
MORGENSTERN_USE_PATCH_AGENT=true

# Semantic Canon Guard: pre-auditoría canónica offline
MORGENSTERN_USE_CANON_GUARD=true

# Configuración del Escudo de Alertas (Notificaciones en caso de AUTO_HALTED)
MORGENSTERN_NOTIFY_PROVIDER="discord" # discord, slack, telegram, webhook, noop
MORGENSTERN_NOTIFY_URL="https://discord.com/api/webhooks/..."

# Embeddings: openai | ollama | local | mock
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_MAX_RETRIES=3
OLLAMA_BASE_URL=http://localhost:11434

# Normalización tipográfica automática en generación de borradores
MORGENSTERN_AUTO_TYPO_FIX=true

# Mastering de audio (loudnorm + fades); desactivar para renderizado rápido
TTS_SKIP_MASTERING=false

# Metadatos EPUB por defecto (sobrescribibles por CLI o config_export.json)
MORGENSTERN_EPUB_EDITORIAL=Morgenstern Press
MORGENSTERN_EPUB_DERECHOS=© 2026 Morgenstern
```

### Docker (opcional)

Para un entorno aislado sin instalar dependencias locales:

```bash
docker compose run --rm morgenstern doctor
docker compose run --rm morgenstern config
```

---

## 3. Flujo de Trabajo Paso a Paso (El Ciclo Morgenstern)

El ciclo de vida del desarrollo de una obra literaria en MORGENSTERN se estructura en 5 fases clave:

```mermaid
graph TD
    A[Fase 1: Bricks - Inicializar IP] --> B[Fase 2: Redacción y Orquestación]
    B --> C[Fase 3: Panel de Especialistas / Auditoría]
    C -- RECHAZADO --> B
    C -- APROBADO --> D[Fase 4: Staging e Inyección de Cambios]
    D --> E[Fase 5: Delivery Pipeline - Exportar]
```

### Paso 1: Inicialización de Estructuras (Bricks)
Nunca se crean carpetas a mano. Se utiliza el generador generativo `bricks.py` (o comandos equivalentes en la CLI):
1.  **Crear el Proyecto (IP) de forma interactiva** (recomendado para nuevos usuarios):
    ```bash
    python herramientas/bricks.py init
    ```
    O directamente con argumentos:
    ```bash
    python herramientas/bricks.py init mi_novela --nombre "El Misterio de Morgenstern" --genero "fantasia" --tono "oscuro"
    ```
2.  **Crear un Arco Narrativo**:
    ```bash
    python herramientas/bricks.py arco mi_novela --titulo "Acto 1: El Despertar" --tipo "introduccion"
    ```
3.  **Crear un Capítulo**:
    ```bash
    python herramientas/bricks.py capitulo mi_novela 001_acto_1 --titulo "El Portal de Ceniza" --tension 4
    ```
4.  **Crear un Personaje**:
    ```bash
    python herramientas/bricks.py personaje mi_novela "Vlad Tenebris" --rol "protagonista" --esencia "nigromante"
    ```

> **Otras estructuras**: el mismo flujo funciona para cualquier `WorkSchema`. Por ejemplo, un manual técnico de tres niveles (`partes/capitulos/secciones`):
> ```bash
> python herramientas/bricks.py init mi_manual --tipo_obra manual_tecnico --nombre "Python Avanzado"
> python herramientas/bricks.py parte mi_manual --titulo "I. Fundamentos"
> python herramientas/bricks.py capitulo mi_manual 001_fundamentos --titulo "Iteradores"
> python herramientas/bricks.py seccion mi_manual 001_fundamentos 001_iteradores --titulo "Generadores"
> ```

---

### Paso 2: Redacción y Orquestación Asíncrona (`orquestador.py`)
El orquestador divide el contexto del capítulo en **capas por nivel de estabilidad** antes de llamar al LLM:
*   **Capa Inmutable**: Lore base, reglas del mundo y magia.
*   **Capa Configuración**: Reglas de estilo del proyecto.
*   **Capa Arco**: Objetivos y curva de tensión del acto actual.
*   **Capa Dinámica (Personajes)**: El motor analiza el borrador, detecta qué personajes se mencionan (por nombre o alias) e inyecta **únicamente** las fichas de los personajes activos, evitando saturar la ventana de contexto.
*   **Capa Trabajo**: El borrador actual y las notas de cambio del cliente.

Ejecutar la redacción en consola:
```bash
python herramientas/orquestador.py --proyecto mi_novela --arco 001_acto_1 --capitulo 001_el_portal_de_ceniza --workers 4
```

---

### Paso 3: El Panel de Especialistas de Auditoría (`MultiAgentAuditor`)
Cuando se activa `MORGENSTERN_USE_MULTI_AGENT_AUDIT=true`, el capítulo generado entra a debate en un panel concurrente de agentes especialistas:
1.  **Auditor de Estilo**: Comprueba que se cumplan las convenciones lingüísticas en español (ej. guiones largos `—` en diálogos y ausencia de clichés de IA como *"en conclusión"*, *"cabe destacar"*).
2.  **Auditor de Canon**: Ejecuta consultas RAG cruzadas (usando la herramienta `search_lore` con `sqlite-vec`) para verificar que el capítulo no contradiga eventos temporales o fichas de personajes del compendio.
3.  **Auditor de Estructura**: Valida que la curva de tensión del capítulo se alinee con las directrices del arco.
4.  **Agente de Síntesis**: Recopila los informes individuales y emite un veredicto definitivo:
    - **`APROBADO`**: El capítulo se copia a la zona de aislamiento (`staging`) listo para producción.
    - **`RECHAZADO`**: Envía el *feedback* detallado de vuelta al agente Redactor para corregir en el siguiente intento (máximo 3 reintentos). Si encalla, el AutopilotWorker frena de emergencia en modo `AUTO_HALTED` y envía una notificación push al usuario.

---

### Paso 4: Control de Staging, Rollbacks e Inyección Quirúrgica
*   **Aislamiento**: Todo lo generado vive en `staging` (`ArtifactService`). Nunca se sobreescribe el trabajo anterior sin supervisión.
*   **Reversión (`/revert`)**: Si el usuario rechaza manualmente un borrador en staging o desea volver atrás, el comando `/revert <task_id>` en la terminal archiva la versión fallida y restaura la versión previa generando una nueva iteración.
*   **Inyección Quirúrgica (`client_injector.py`)**: Si el cliente o editor solicita cambios precisos (especificados en `cambios_cliente.txt`), el inyector no regenera el texto completo desde cero. Aplica una modificación quirúrgica preservando el ritmo y la continuidad del resto del texto.

---

### Paso 5: El Pipeline de Entrega (`DeliveryPipeline`)
Una vez completados los capítulos de un arco narrativo, el pipeline final de distribución los exporta a formatos comerciales de forma automatizada:
1.  **Normalización tipográfica** (`typo_fixer.py`): comillas `«»`, elipsis `…`, em-dashes `—` y espacios irregulares se corrigen antes de exportar.
2.  **Validación previa**: si `MORGENSTERN_USE_CANON_GUARD=true` o `MORGENSTERN_USE_MULTI_AGENT_AUDIT=true`, el pipeline valida el proyecto antes de renderizar. Fallos críticos abortan la exportación salvo que se use `--skip-validacion`.
3.  **EPUB**: Convierte el Markdown en XHTML estructurado, inyecta portadas, metadatos ricos (serie, tomo, editorial, ISBN, derechos, fecha), hojas de estilo CSS personalizadas y un índice jerárquico por arcos.
4.  **Audio (Audiolibro TTS)**:
    - Lee el manuscrito final y detecta quién habla en cada línea de diálogo.
    - Asigna voces diferenciadas basándose en las fichas del personaje o en un mapa de voces manual.
    - Renderiza en local mediante `kokoro-82M` vía ONNX en fragmentos seguros y los concatena sin clics ni ruido.
    - Cada capítulo WAV se masteriza con `loudnorm` (-16 LUFS) y fades. Desactiva con `TTS_SKIP_MASTERING=true`.
5.  **Vídeo (Promo Trailer)**: Combina audio con bucles visuales en una pista sincronizada con FFmpeg y genera un subtítulo `.srt` aproximado.
6.  **Caché Incremental (`ManifestManager`)**: Al exportar, se guarda una caché de firmas SHA-256 de las fuentes. Si el capítulo no ha sufrido cambios desde la última compilación, **se salta el renderizado**, ahorrando hasta el 100% de coste computacional.

---

## 4. Interfaces de Control

### El bucle interactivo (Interactive CLI)
Se ejecuta mediante `morgenstern` o `morgen-tui`. Es una interfaz full-screen estilo terminal moderna (Claude/Kimi Code): header superior, área de chat scrollable, separadores, input persistente abajo (`morgenstern ❯ `) y una **statusline inferior** oscura con modo/modelo/cwd/git/tokens.

*   **Arranque**: Si no existe `.env` o no tiene proveedor LLM configurado, se lanza el asistente de configuración interactivo, genera el archivo y recarga el motor en caliente.
*   **Atajos**: `Ctrl+P` abre el menú de proyectos, `Ctrl+S` el de sesiones, `Ctrl+N` el de creación y `Ctrl+O` la paleta de comandos slash. `Esc` cierra cualquier menú flotante.
*   **Autocompletado**: Escribe `/` en el input para ver los comandos slash disponibles; filtra escribiendo más texto.
*   **Chat con streaming**: Cualquier texto sin `/` va al agente de chat. Los tokens de razonamiento `<think>` se muestran en gris tenue y la respuesta final aparece justo debajo. El agente responde siempre, con o sin proyecto activo.
*   **Comandos clave**:
    - `/help`, `/guia`: ayuda y guía rápida.
    - `/info`, `/prueba`: estado del sistema y test de integración.
    - `/pricing`, `/proveedores`: precios y estado de proveedores LLM.
    - `/sesiones`, `/chat listar/cargar/nuevo/borrar`: gestión de sesiones de chat.
    - `/adjuntar`: adjunta un archivo local al chat.
    - `/system`: edita el system prompt del proyecto (o global) desde stdin.
    - `/cd <proyecto> [arco] [capitulo]`: cambia el contexto activo.
    - `/find <patrón>`: busca y activa proyectos, arcos o capítulos.
    - `/redactar`, `/auditar`, `/validar`, `/compilar`, `/audio`, `/video`, `/inyectar`, `/exportar`: pipelines de producción.
    - `/plan`, `/auto`, `/stop`: planificador y piloto automático.
    - `/artefactos`, `/aceptar`, `/denegar`, `/modificar`, `/revert`: gestión de staging.
    - `/status`, `/costes`, `/dashboard`: métricas de producción.
    - `/clear`, `/reload`, `/guardar`, `/compactar`, `/limpiar_chat`, `/tema`: utilidades de sesión.
    - `/exit` o `/quit`: salir.
*   **Context Shield**: protege automáticamente la ventana de contexto del LLM, resumiendo o truncando el historial cuando es necesario.

### La CLI Headless (Línea de Comandos)
Perfecto para integración en servidores CI/CD. El CLI respeta el esquema estructural de cada proyecto (novela, saga, manual técnico, ensayo...).

*   **Configurar entorno**:
    ```bash
    morgen config
    ```
*   **Diagnosticar dependencias y credenciales**:
    ```bash
    morgen doctor
    ```
*   **Ejecutar test de integración de Kimi y renderizado**:
    ```bash
    morgen prueba
    ```
*   **Crear un proyecto**:
    ```bash
    morgen init --slug mi_novela --nombre "Mi Novela" --tipo-obra novela --esquema novela
    ```
*   **Crear estructura y personajes**:
    ```bash
    morgen create --proyecto mi_novela --tipo arco --slug acto_1 --titulo "Acto I"
    morgen create --proyecto mi_novela --tipo capitulo --slug inicio --titulo "Inicio" \
      --padre 001_acto_1
    morgen create --proyecto mi_novela --tipo personaje --slug vlad --titulo "Vlad" --rol protagonista
    ```
*   **Ver estado del proyecto**:
    ```bash
    morgen status --proyecto mi_novela
    ```
*   **Construir Capítulos**:
    ```bash
    morgen build --proyecto mi_novela --arco 001_acto_1 --capitulo 001_inicio
    ```
*   **Ejecutar Piloto Automático**:
    ```bash
    morgen autopilot --proyecto mi_novela --max-intentos 3
    ```
*   **Compilar y Exportar Distribución**:
    ```bash
    morgen export --proyecto mi_novela --formato epub,audio,video
    ```

    Con metadatos EPUB ricos:
    ```bash
    morgen export \
      --proyecto mi_novela \
      --titulo "El Misterio de Morgenstern" \
      --autor "A. N. Ónimo" \
      --descripcion "Una novela de fantasía oscura." \
      --serie "Saga Morgenstern" \
      --numero-tomo 1 \
      --editorial "Morgenstern Press" \
      --isbn "978-3-16-148410-0" \
      --derechos "© 2026 Morgenstern" \
      --fecha-publicacion 2026-07-08 \
      --formato epub
    ```

### Defensas Nivel Dios

MORGENSTERN incluye mecanismos de autoprotección avanzados:

*   **Autopilot Auto-Curativo**: ante un rechazo del auditor, intenta primero un parche quirúrgico (`PatchAgent`); si persiste, ajusta la temperatura e inyecta constraints negativos antes de rendirse.
*   **Semantic Canon Guard**: validador canónico offline que detecta contradicciones de lore, fechas, lugares y personajes. Se ejecuta en `morgen doctor` y como pre-auditoría en autopilot cuando `MORGENSTERN_USE_CANON_GUARD=true`.
*   **Git Auto-Checkpoint**: cada proyecto es un repo Git local. Los cambios destructivos dejan un checkpoint recuperable; usa `morgen restore --proyecto X --checkpoint Y` para volver atrás.

---

## 5. Resumen de Convenciones y Buenas Prácticas

1.  **Estructuración Numérica**: Todos los arcos, capítulos y personajes **deben** empezar con prefijo numérico de tres cifras (ej. `001_genesis`, `002_el_vuelo`).
2.  **Guiones Largos**: Los diálogos literarios en español deben abrir siempre con raya larga (`—`) pegada a la primera palabra y usar rayas para delimitar incisos (ej. `—Hola —dijo él—. ¿Cómo estás?`).
3.  **Variables de Fallback**: Mantén siempre una instancia de Ollama corriendo en local. Si la API principal de Kimi o OpenAI excede su cuota o cae, MORGENSTERN conmutará de forma automática y transparente al motor local para no detener la cola de producción.

---

## 6. Checklist de Producción

Antes de declarar el motor listo para desplegar o entregar, ejecuta:

```bash
morgen doctor --json
pytest tests -q
ruff check herramientas tests
mypy herramientas --ignore-missing-imports --python-version 3.12
```

Todos los checks deben terminar sin errores.
