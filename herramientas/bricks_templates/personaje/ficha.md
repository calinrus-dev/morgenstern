# {{ nombre }}

## IDENTIDAD
- **Nombre completo:** {{ nombre }}
- **Edad:** {{ edad }}
{%- if aliases %}
- **Alias:** {{ aliases }}
{%- endif %}
{%- if esencia %}
- **Esencia principal:** {{ esencia }}
{%- endif %}
{%- if otras_esencias %}
- **Otras esencias:** {{ otras_esencias }}
{%- endif %}
{%- if nivel %}
- **Nivel / Rango:** {{ nivel }}
{%- endif %}
{%- if variaciones %}
- **Variaciones:** {{ variaciones }}
{%- endif %}
{%- if especialidad %}
- **Especialidad:** {{ especialidad }}
{%- endif %}
{%- if campo %}
- **Campo / Entorno:** {{ campo }}
{%- endif %}
- **Rol narrativo:** {{ rol }}

## APARIENCIA FISICA

### Altura y complexión
{{ apariencia.altura_complexion | default('') }}

### Cabello
{{ apariencia.cabello | default('') }}

### Ojos
{{ apariencia.ojos | default('') }}

### Rostro y marcas visibles
{{ apariencia.rostro_marcas | default('') }}

### Otros rasgos distintivos
{{ apariencia.otros_rasgos | default('') }}

## INDUMENTARIA Y EQUIPAMIENTO

### Vestimenta habitual
{{ indumentaria.vestimenta | default('') }}

### Armadura / Protección
{{ indumentaria.armadura | default('') }}

### Armas y herramientas
{{ indumentaria.armas | default('') }}

### Objetos simbólicos
{{ indumentaria.objetos | default('') }}

## PRESENCIA Y LENGUAJE CORPORAL

### Postura
{{ presencia.postura | default('') }}

### Movimiento
{{ presencia.movimiento | default('') }}

### Gestos habituales
{{ presencia.gestos | default('') }}

### Aura o presencia
{{ presencia.aura | default('') }}

## COMUNICACION Y EXPRESIVIDAD

### Tono de voz
{{ comunicacion.tono_voz | default('') }}

### Humor
{{ comunicacion.humor | default('') }}

### Forma de hablar
{{ comunicacion.forma_hablar | default('') }}

### Expresividad facial
{{ comunicacion.expresividad | default('') }}

## PSIQUE Y PERSONALIDAD

### Rasgos centrales
{{ psique.rasgos | default('') }}

### Miedos y traumas
{{ psique.miedos | default('') }}

### Motivaciones
{{ psique.motivaciones | default('') }}

### Conflictos internos
{{ psique.conflictos | default('') }}

### Código moral
{{ psique.codigo_moral | default('') }}

## INTERACCIONES
{%- if relaciones %}
{%- for personaje, descripcion in relaciones.items() %}
### Con {{ personaje }}
{{ descripcion }}

{%- endfor %}
{%- else %}
<!-- Describe aquí las relaciones con otros personajes. -->
{%- endif %}

## EVOLUCION PREVISTA

### Arco interno
{{ evolucion.arco_interno | default('') }}

### Puntos de inflexión
{{ evolucion.puntos_inflexion | default('') }}

### Relación con la trama principal
{{ evolucion.trama_principal | default('') }}

## NOTAS DEL AUDITOR
- Verificar consistencia con `[CAPA_INMUTABLE]`.
