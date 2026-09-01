# Configuración del Proyecto — {{ nombre_proyecto }}

## Identidad
- **Slug:** `{{ slug }}`
- **Título provisional:** {{ nombre_proyecto }}
- **Tipo de obra:** {{ tipo_obra }}
- **Esquema estructural:** {{ esquema }}
- **Dominio:** {{ dominio }}
- **Objetivo del libro:** {{ objetivo }}
{% if dominio == 'ficcion' %}- **Género:** {{ genero }}
{% if subgenero %}- **Subgénero / etiquetas:** {{ subgenero }}
{% endif %}{% endif %}- **Tono:** {{ tono }}
- **Estilo / registro:** {{ estilo }}
- **Voz narrativa:** {{ voz }}
- **Punto de vista / narrador:** {{ narrador }}
- **Público objetivo:** {{ publico }}
- **Longitud estimada:** {{ longitud }}

## Directrices de voz
- **Ritmo de lectura deseado:**
- **Nivel de descripción:**
- **Tratamiento del diálogo:**
- **Uso de metáforas / simbolismo:**
- **Palabras o frases prohibidas:**

## Estructura prevista
{% if dominio == 'ficcion' %}- **Número de arcos:**
- **Arco de apertura:**
- **Arco central:**
- **Arco final:**
{% else %}- **Número de partes:**
- **Objetivo por parte:**
- **Capítulos por parte estimados:**
{% endif %}

## Notas del autor / cliente
<!-- Escribe aquí cualquier directriz general que deba respetar todo el pipeline. -->
