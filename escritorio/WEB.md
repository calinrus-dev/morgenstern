# Estudio web y móvil

La misma cuenta abre su biblioteca, capítulos y versiones en el navegador de un ordenador o un móvil. Las obras viven en el servidor. El escritorio Tauri sigue utilizando su factoría local.

## Arranque personal

Desde `escritorio/`, con Node 24, Git y el motor Python del proyecto instalados:

```bash
npm ci
npm run build
npm run web:local
```

Abre **http://127.0.0.1:1478** y crea tu primera cuenta con tu correo y una contraseña de al menos 12 caracteres. El primer registro local abre la biblioteca en ese navegador. Las altas siguientes requieren la invitación del operador. El servidor usa la `.venv` del repositorio cuando existe y lee su archivo `.env` si está presente. El almacenamiento personal utiliza `$XDG_DATA_HOME/morgenstern-web`, con `~/.local/share/morgenstern-web` como ubicación predeterminada en Linux y `%LOCALAPPDATA%/morgenstern-web` en Windows. Puedes elegir otra carpeta con `MORGENSTERN_WEB_DATA`.

## Servidor por invitación

En una instalación compartida configura las variables de entorno en el gestor del servicio. Ejemplo para Bash:

```bash
export MORGENSTERN_WEB_DATA="${XDG_DATA_HOME:-$HOME/.local/share}/morgenstern-web"
read -rs -p "Invitación para el alta: " MORGENSTERN_WEB_INVITE && echo
export MORGENSTERN_WEB_INVITE
npm run web:serve
```

El servidor compartido exige invitación desde la primera alta. Puedes rotarla o quitarla y reiniciar el proceso. Las cuentas existentes mantienen su acceso. El cierre de sesión revoca únicamente la sesión de ese navegador.

El directorio de datos debe ser absoluto, externo al repositorio y privado para la cuenta del servicio. Contiene `accounts.sqlite` con verificadores scrypt y sesiones, y `workspaces/<id>/` con los manuscritos de cada cuenta. Para una copia consistente, detén el servidor y respalda el directorio completo. Conserva ese directorio al actualizar la aplicación.

## Abrir desde otro dispositivo

Usa un nombre de dominio con HTTPS y un proxy inverso hacia el servidor, que escucha en `127.0.0.1`. Define `MORGENSTERN_WEB_ORIGIN` con el origen público exacto, por ejemplo `https://estudio.example.org`. Configura el proxy para conservar el encabezado `Host` público y aceptar peticiones con cuerpo de hasta 2 MB. El backend comprueba el origen de cada operación de escritura y usa cookies `Secure` en HTTPS. `MORGENSTERN_WEB_PORT` permite cambiar el puerto interno. En móvil se abre el mismo origen HTTPS con la misma cuenta.

### Android por USB

Para probar el estudio personal desde un teléfono conectado a tu ordenador, activa la depuración USB en Android, autoriza ese ordenador y arranca `npm run web:local`. Con un solo teléfono autorizado en ADB, ejecuta:

```sh
adb reverse --no-rebind tcp:1478 tcp:1478
```

Abre **http://127.0.0.1:1478** en Chrome del teléfono. Inicia sesión con la cuenta que creaste en el ordenador. Para añadir el estudio a la pantalla de inicio, usa el menú de instalación de Chrome. La biblioteca necesita conexión con el servidor. Retira el reenvío con `adb reverse --remove tcp:1478`. Con varios dispositivos, selecciona el teléfono añadiendo `-s SERIAL` a ambos comandos de ADB.

## Asistente opcional con OpenAI

El arranque personal usa hasta 30 consultas al mes entre todas las cuentas y 10 por cuenta si encuentra `OPENAI_API_KEY`. Puedes modificar ambos cupos o poner uno a cero para desactivar el asistente. El servidor compartido lo habilita cuando defines las tres variables del servicio y lo reinicias:

| Variable | Uso |
| --- | --- |
| `OPENAI_API_KEY` | Clave del proyecto de API del operador. Se entrega únicamente al motor durante una consulta de chat. |
| `MORGENSTERN_WEB_CHAT_MONTHLY_REQUESTS` | Número máximo de consultas entre todas las cuentas por mes UTC. |
| `MORGENSTERN_WEB_CHAT_ACCOUNT_MONTHLY_REQUESTS` | Número máximo de consultas de una cuenta por mes UTC. |

Ambos cupos deben ser enteros positivos. Por ejemplo, 100 y 10 permiten hasta 100 intentos entre todos los usuarios y 10 por cuenta. Cada envío reserva su plaza de forma atómica antes de llamar al proveedor. Un error o un tiempo de espera consume esa plaza porque el proveedor podría haber recibido la petición. Los contadores persisten al reiniciar. Se reinician al pasar al siguiente mes UTC. El coste real y el crédito disponible se consultan en la cuenta del proveedor. El cliente web envía el mensaje y su contexto editorial al pulsar enviar.

Desde una obra con capítulos guardados, **Descargar EPUB** genera una edición y la entrega al navegador. Incluye los últimos textos guardados de esa cuenta. La descarga funciona con el asistente desactivado.

La API web admite biblioteca, obras, árbol, documentos, guardado con control de revisión, personajes, historial y descarga EPUB mediante `POST /api/epub` con el slug de la obra en `project`. Las operaciones sobre obras incluyen la identidad que devolvió la sesión en `X-Morgenstern-Account`. Si otra pestaña cambia de cuenta el servidor pide reabrir la biblioteca. La configuración de la instalación, los diagnósticos, la producción por lotes y la exportación de audio y vídeo se gestionan en el escritorio.
