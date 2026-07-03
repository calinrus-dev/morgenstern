# Curva de Tensión — {{ nombre_arco }}

## Objetivo del arco
- 

## Curva por capítulos

| Capítulo | Beat | Tensión (0-10) | Emoción dominante | Revelación / Giro |
|----------|------|----------------|-------------------|-------------------|
{% for cap in capitulos | default([]) %}
| {{ cap.nombre }} | {{ cap.beat }} | {{ cap.tension }} | {{ cap.emocion }} | {{ cap.revelacion }} |
{% else %}
|          |      |                |                   |                   |
{% endfor %}

## Picos y valles
- **Pico principal:**
- **Valle necesario:**
- **Giro o revelación:**

## Relación con la curva maestra
- 
