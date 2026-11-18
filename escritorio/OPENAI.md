# OpenAI en el estudio editorial

El chat usa el documento abierto como referencia. Puedes pedir una lectura crítica o una propuesta de reescritura, revisar la respuesta e insertarla en el borrador desde el editor. El historial se guarda en la obra o capítulo correspondiente.

## Conectar el escritorio

1. En la plataforma de OpenAI, selecciona la organización que recibe los créditos y crea una clave de proyecto para el motor. [Créditos de API para suscriptores de ChatGPT](https://developers.openai.com/api/docs/guides/chatgpt-api-credits)
2. Proporciona la clave mediante la variable de entorno `OPENAI_API_KEY` del motor o su archivo local `.env`. Reinicia la aplicación si la variable procede del proceso que la lanzó.
3. En Configuración, selecciona OpenAI. El estudio muestra si el motor detecta la variable y si el destino es el endpoint oficial. Para usar los créditos el destino debe ser `https://api.openai.com/v1`.
4. Selecciona el modelo, guarda las preferencias y abre una obra. El botón de enviar en el asistente realiza la petición. La detección de la clave se ejecuta localmente. El saldo y los permisos de modelos se consultan en la plataforma. [Facturación](https://platform.openai.com/settings/organization/billing/overview) · [Consumo](https://platform.openai.com/usage)

El modelo propuesto es `gpt-6.1-terra`. La generación editorial usa Responses con `store=false`. Las alternativas del selector incluyen `gpt-5.4-mini` y `gpt-4.1-mini`. La autorización y disponibilidad dependen del proyecto de OpenAI. [GPT-6.1 Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra) · [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) · [GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini)

## Edición web con cuentas

El operador configura los créditos y habilita el asistente en el servicio. Cada cuenta conserva el historial y las métricas dentro de su espacio. En modo web el motor fija el modelo, el destino oficial y un intento de generación. El mensaje admite 4 000 bytes UTF-8. Se incluyen hasta 6 000 bytes del documento y las intervenciones recientes que quepan en los 12 288 bytes de la consulta. La salida admite 1 024 tokens, incluido el razonamiento.

Consulta la [configuración del servicio web](WEB.md) para las reservas de uso. El importe que muestra el motor es una estimación basada en tokens y tarifas estándar. El consumo facturado y los créditos disponibles corresponden a la organización seleccionada en OpenAI.
