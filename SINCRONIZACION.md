# Sincronizar MORGENSTERN entre Linux y Windows

El código completo vive en el repositorio privado `calinrus-dev/morgenstern`.
La rama predeterminada es `sync/cachyos-2026-09-30`, que contiene el escritorio
React/Tauri y el runtime Rust. `main` conserva una copia anterior con un historial
independiente; no hay que mezclarla ni reemplazarla para trasladar la aplicación.
El showcase público contiene documentación y capturas, no el motor.

## Primera copia en Windows

Con Git instalado y acceso a la cuenta propietaria del repositorio:

```powershell
git clone --branch sync/cachyos-2026-09-30 https://github.com/calinrus-dev/morgenstern.git
cd morgenstern
git status -sb
.\setup.bat -Desktop -BuildNative
cd escritorio
npm run desktop:dev
```

Requisitos: Python 3.11+, Node 22.12+, Rust estable, herramientas C++/MSVC de
Visual Studio y WebView2. Para audio/vídeo, FFmpeg y ffprobe deben estar disponibles.
El instalador crea `.venv` y compila los ejecutables para Windows. Consulta
[el escritorio](escritorio/README.md) para generar el instalador NSIS.

## Si el repositorio ya existe en Windows

Desde la raíz de esa copia:

```powershell
git status -sb
git fetch origin
git switch sync/cachyos-2026-09-30
git pull --ff-only
.\setup.bat -Desktop -BuildNative
```

`git switch` usa la rama local si existe o crea su seguimiento desde `origin`.
Si hay cambios locales, guárdalos en un commit antes de actualizar. No se utilizan
`reset --hard`, limpieza de carpetas ni pushes forzados.

## Trabajar alternando equipos

Antes de empezar, comprueba la rama y actualiza:

```text
git status -sb
git pull --ff-only
```

Al terminar cambios de código, revisa y selecciona los archivos que quieres guardar,
crea el commit y ejecuta `git push`. En el otro equipo, vuelve a hacer pull antes
de editar. Si ambos equipos han creado commits diferentes, resuelve esa divergencia
antes de continuar; `--ff-only` la detecta y no altera el historial para ocultarla.

Si cambian las dependencias, actualiza el motor con el instalador del sistema y
ejecuta `npm ci` dentro de `escritorio`. Cada sistema genera su propio `.venv`,
`node_modules` y binarios Rust/Tauri. No copies los ejecutables de Linux a Windows.
`.gitattributes` mantiene LF en el código y CRLF en los scripts de Windows.

## Qué viaja con Git y qué se traslada aparte

Git sincroniza código, plantillas, prompts globales, pruebas, configuración de
compilación y lockfiles. La privacidad del repositorio no cambia estas exclusiones:

| Contenido local | Traslado entre equipos |
| --- | --- |
| `proyectos/` | Copia o backup completo de la carpeta, incluyendo `.agentes/`, chats, versiones y staging. |
| `.env` | Configura las claves en cada equipo; si lo copias por un canal privado, adapta las rutas al sistema destino. |
| `.agentes/desktop.json` | Preferencias locales; se pueden volver a configurar en el escritorio. |
| Modelos y distribuciones | Trasládalos aparte si necesitas conservarlos; Git no los incorpora. |
| `.venv`, `node_modules`, `target` y ejecutables | Se regeneran en cada sistema. |

Para trasladar obras, cierra las operaciones de producción y la aplicación antes
de hacer la copia, y evita producir sobre dos copias simultáneamente. No omitas las
carpetas ocultas `.agentes/`, porque contienen el estado y las conversaciones.
Al abrir el cliente instalado, conecta la factoría de Windows y su Python local
desde **Configuración → Conectar otra factoría**. Las rutas absolutas de Linux
no son válidas en Windows.
