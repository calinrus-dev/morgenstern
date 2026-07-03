# Guía y Tutorial Exhaustivo — MORGENSTERN v13.0.0

¡Bienvenido al manual definitivo de **MORGENSTERN**! Esta guía técnica y operativa detalla la arquitectura, el flujo de trabajo cerrado de producción y cómo explotar al máximo el potencial del monorepo tanto desde la interfaz visual (TUI), la consola (CLI) y la automatización desatendida (Autopilot).

---

## 1. Introducción y Arquitectura del Monorepo

MORGENSTERN es un monorepo industrial diseñado para la automatización, redacción, auditoría y distribución de propiedad intelectual (IP) literaria a gran escala. Su principio fundamental es la **separación estricta de responsabilidades**:

*   **`/herramientas/` (El Motor)**: Aloja toda la lógica de negocio reutilizable, los clientes de LLM (nativos y locales), el recuperador de contexto, la base de datos vectorial, los validadores de formato y los pipelines de renderizado final (EPUB, audio y vídeo). **Nunca contiene lore ni datos específicos de proyectos.**
*   **`/proyectos/` (Los Búnkeres de IP)**: Cada proyecto o universo narrativo es un subdirectorio aislado. Contiene su propia cronología, personajes, arcos, borradores, checkpoints de estado, histórico de chat y presupuestos de gasto. **Ningún proyecto puede importar o depender de otro.**

---

## 2. Puesta en Marcha y Configuración

El motor de MORGENSTERN v13.0.0 se configura a través de variables de entorno definidas en un archivo `.env` en la raíz del proyecto.

### Requisitos Previos
1. Python 3.11+.
2. Extensión C `sqlite-vec` (para soporte de memoria vectorial RAG de precisión).
3. `ffmpeg` y `ffprobe` en el PATH del sistema (para la exportación de vídeo). El script de instalación automática se encarga de descargarlos si faltan en Windows y Linux; en macOS avisa para instalar vía `brew`.

### Instalación automática (recomendada)

Ejecuta el script de un solo clic para tu sistema operativo. Creará el entorno virtual, instalará las dependencias, descargará FFmpeg si falta, configurará el hook de pre-commit, generará `.env` desde la plantilla y ejecutará el diagnóstico:

```bash
# Windows
setup.bat

# Linux / macOS
./setup.sh
```

### Configuración asistida

En lugar de editar `.env` a mano, usa el asistente interactivo:

```bash
morgen config
```

Si prefieres la TUI, al ejecutar `morgenstern` sin configuración aparecerá un modal de bienvenida que genera `.env` y recarga el motor en caliente.

### Diagnóstico

Verifica que sqlite-vec, FFmpeg y las credenciales de API configuradas funcionen correctamente:

```bash
morgen doctor
```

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

# Feature Flags de v13.0.0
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
Nunca se crean carpetas a mano. Se utiliza el generador generativo `bricks.py` (o comandos equivalentes en la TUI):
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
*   **Reversión (`/revert`)**: Si el usuario rechaza manualmente un borrador en staging o desea volver atrás, el comando `/revert <task_id>` en la TUI archiva la versión fallida y restaura la versión previa generando una nueva iteración.
*   **Inyección Quirúrgica (`client_injector.py`)**: Si el cliente o editor solicita cambios precisos (especificados en `cambios_cliente.txt`), el inyector no regenera el texto completo desde cero. Aplica una modificación quirúrgica preservando el ritmo y la continuidad del resto del texto.

---

### Paso 5: El Pipeline de Entrega (`DeliveryPipeline`)
Una vez completados los capítulos de un arco narrativo, el pipeline final de distribución los exporta a formatos comerciales de forma automatizada:
1.  **EPUB**: Convierte el Markdown en XHTML estructurado, inyecta portadas, metadatos, hojas de estilo CSS personalizadas e índice dinámico.
2.  **Audio (Audiolibro TTS)**:
    - Lee el manuscrito final y detecta quién habla en cada línea de diálogo.
    - Asigna voces diferenciadas (p. ej., una voz femenina para narrador, masculina para un guerrero) basándose en las fichas del personaje o en un mapa de voces manual.
    - Renderiza en local mediante `kokoro-82M` vía ONNX en fragmentos seguros y los concatena sin clics ni ruido.
3.  **Vídeo (Promo Trailer)**: Combina los archivos de audio con bucles de vídeo promocionales (loops visuales) en una pista sincronizada utilizando FFmpeg.
4.  **Caché Incremental (`ManifestManager`)**: Al exportar, se guarda una caché de firmas SHA-256 de las fuentes. Si el capítulo no ha sufrido cambios desde la última compilación, **se salta el renderizado**, ahorrando hasta el 100% de coste computacional.

---

## 4. Interfaces de Control

### La TUI (Interfaz de Terminal de Textual)
Se ejecuta mediante `morgenstern`, `morgen-tui` o `python herramientas/tui/app.py`. Dispone de las siguientes consolas:
*   **Splash & Onboarding**: Introducción y configuración guiada interactiva. Si no existe `.env` o no tiene proveedor LLM configurado, se muestra primero un modal de setup que genera el archivo y recarga el motor en caliente.
*   **Chat Console**: Consola conversacional interactiva con soporte para comandos de barra (Slash commands):
    - Escribe cualquier mensaje sin `/` para hablar con el agente.
    - Pulsa `/` para abrir la **paleta de comandos**: navega con las flechas, escribe para filtrar y `Enter` para ejecutar.
    - `/help`: Muestra una ayuda agrupada por áreas de trabajo con separadores y atajos.
    - `/info` y `/prueba`: Muestran el estado del sistema o ejecutan un test de integración completo con Kimi y pipelines.
    - `/sesiones`: Abre el selector visual interactivo de sesiones del chat (cargar, crear, borrar).
    - `/adjuntar`: Adjunta un archivo local de forma asíncrona mediante el explorador nativo con borrado atómico.
    - `/system`: Abre un editor modal para editar el system prompt del proyecto (o global).
    - `/stream <mensaje>`: Inicia un chat interactivo consumiendo tokens en tiempo real.
    - El **Context Shield** protege automáticamente contra el desbordamiento de la ventana de contexto del LLM, resumiendo o truncando el historial cuando es necesario.
    - `/revert <task_id>`: Revierte de forma controlada el artefacto de staging seleccionado.
    - `/exportar [capitulo|arco|obra] [epub|markdown]`: Exporta el alcance seleccionado a EPUB o Markdown. Si omites el alcance, se infiere del nodo activo.
    - `/tema`, `/reload`, `/guardar`, `/compactar`, `/limpiar_chat`: utilidades de interfaz y sesión.
*   **Dashboard Screen**: Gráficos e indicadores visuales de progreso, palabras escritas, tokens consumidos y gasto acumulado en USD. También muestra el presupuesto diario (`LLM_DAILY_BUDGET_LIMIT`) y frena automáticamente si se supera.

### La CLI Headless (Línea de Comandos)
Perfecto para integración en servidores CI/CD:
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
