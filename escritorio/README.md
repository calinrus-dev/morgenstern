# MORGENSTERN · escritorio

React 19 + Tauri 2, con tema oscuro predeterminado. Rust gestiona la ventana,
el puente JSON y trabajos multimedia; Python conserva agentes, contexto, canon,
Bricks, aprobación, staging, versionado y planificación. No hay Electron, Node
residente ni un servidor HTTP en la aplicación instalada. Node se usa al desarrollar
la interfaz. El motor Python arranca por operación y termina al responder.

## Desarrollo

Instala primero el motor siguiendo el README principal. Se necesitan Node >=22.12,
Rust estable y FFmpeg/ffprobe para multimedia. En Windows, instala las herramientas
MSVC de Visual Studio y WebView2. En Debian/Ubuntu:

```bash
sudo apt install libwebkit2gtk-4.1-dev libgtk-3-dev librsvg2-dev patchelf
cd escritorio
npm ci
npm run desktop:dev
```

`desktop:dev` compila también el núcleo nativo. Para trabajar solo con la interfaz:
`npm run dev`, disponible en http://127.0.0.1:1477. El endpoint HTTP existe únicamente
en desarrollo, escucha localhost y valida el origen.

Para usar un espacio de trabajo de prueba o un entorno distinto, define
`MORGENSTERN_ROOT` y `MORGENSTERN_PYTHON` antes de iniciar. En la aplicación instalada,
usa **Conectar mi factoría** o **Configuración → Conectar otra factoría** con rutas
absolutas. Las preferencias se guardan en el directorio de datos del usuario.
Las claves se leen del entorno o `.env` de la factoría; nunca se envían a React.

## Estudio web y móvil

La [edición web con cuentas](WEB.md) comparte el motor editorial y se puede instalar en el móvil desde el navegador. Cada cuenta tiene su biblioteca. Puedes crear una obra, escribir un capítulo en el teléfono y continuar en otro dispositivo conectado al mismo servidor. El [asistente de OpenAI](OPENAI.md) se configura en el servidor o en el equipo que ejecuta el escritorio.

## Funciones

- Biblioteca y creación de obras con esquemas de novela, saga, ensayo y manual.
- Árbol estructural basado en WorkSchema, personajes y documentos del universo.
- Editor Markdown, lectura, modo foco, búsqueda, palabras e historial de versiones.
- Borrador local recuperable, comprobación de revisiones y versiones secuenciales.
- Chat contextual persistente por obra o nivel, con inserción explícita en el borrador.
- Factoría: objetivo → tareas → aprobación → producción → diff → aplicar/descartar.
- Auditoría editorial, métricas, diagnóstico local y exportación EPUB versionada.

La generación y la auditoría usan los servicios reales del motor. Selecciona un
proveedor configurado, incluido Ollama/vLLM para modelos locales. `mock` ofrece
respuestas breves para probar el chat: sus textos no cumplen los requisitos de
completitud de un capítulo y la factoría los rechaza sin crear un manuscrito.
Cada producción espera aprobación; cada propuesta espera revisión antes de aplicarse.
El escritorio no reanuda automáticamente tareas al abrirse. Para planes de autopilot,
reanudación o exportación de audio/vídeo, siguen disponibles los comandos del motor.

## Distribución

```bash
npm run desktop:build
```

Compila en cada sistema de destino. Linux produce paquetes deb/rpm/AppImage;
Windows produce un instalador NSIS. El paquete predeterminado incluye la interfaz
nativa y `morgenstern-native`, y conecta con un motor Python ya instalado. Usa
el WebView del sistema; su disponibilidad forma parte de los requisitos del sistema.

Opcionalmente, `npm run desktop:build:portable` incluye el motor Python con PyInstaller
(`pip install -e ".[desktop]"` en la raíz). Esta distribución crece por el runtime
Python y sus dependencias; no incluye modelos, FFmpeg ni extras de TTS/embeddings.
Las primeras pruebas del motor empaquetado ocupaban unos 138 MB en Linux.
La CI compila y verifica por separado Linux y Windows.

## Núcleo Rust

`npm run native:build` instala el ejecutable para el CLI en `../bin/` y prepara
el sidecar de Tauri. El binario recibe un trabajo JSON por stdin y responde por stdout:
hashes SHA-256 en lotes, mastering WAV y render MP4. La concurrencia está acotada;
FFmpeg sigue realizando la codificación. Los trabajos usan temporales, timeout,
logs en disco y publicación atómica. Sin binario, el CLI conserva su implementación
Python; un fallo de un binario configurado se propaga.

Variables: `MORGENSTERN_NATIVE_BIN`, `MORGENSTERN_MEDIA_THREADS` (1–16, defecto 2),
`MORGENSTERN_MEDIA_TIMEOUT_SECONDS` (defecto 900), `MORGENSTERN_HASH_CONCURRENCY`
(1–16, defecto 2). Rust no descarga modelos ni instala paquetes al arrancar.

## Comprobaciones

```bash
npm test
npm run check
cargo test --manifest-path src-tauri/Cargo.toml
cargo test --manifest-path ../herramientas/native/Cargo.toml
```

La raíz conserva pytest, Ruff y mypy. `tests/test_native_runtime.py` prueba hashes,
mastering in-place y vídeo con el binario real y FFmpeg cuando están disponibles.
Las pruebas usan directorios temporales y proveedores simulados.

## Medición reproducible

Después de compilar el núcleo, ejecuta desde la raíz:

```bash
.venv/bin/python escritorio/scripts/benchmark-native.py
```

El script compara SHA-256 Python/Rust con 16 fuentes temporales de 8 MiB,
verifica igualdad y reporta la mediana con caché de disco caliente. Una medición
local dio 224 ms en Python y 107 ms en Rust con dos hilos; depende del equipo y
no representa el tiempo de render de FFmpeg. Para menos de cuatro archivos y
menos de 1 MiB total, se conserva el hash Python para evitar arrancar un proceso.
El acceso inicial del puente a las obras pasó de 3,36 s / 95 MiB de RSS máximo
a 0,33 s / 27 MiB tras diferir importaciones (mediana de tres procesos en Linux).
Estas cifras no miden la memoria total de la ventana ni de los modelos.
