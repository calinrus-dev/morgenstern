# Curva Maestra del Proyecto — {{ nombre_proyecto }}

## Estructura por arcos

| Arco | Posición | Tipo de arco | Pico de tensión (0-10) | Estado emocional objetivo |
|------|----------|--------------|------------------------|---------------------------|
{% for arco in arcos | default([]) %}
| {{ arco.nombre }} | {{ arco.posicion }} | {{ arco.tipo }} | {{ arco.tension }} | {{ arco.emocion }} |
{% else %}
|      | 1        | setup        | 3                      | curiosidad                |
|      | 2        | desarrollo   | 5                      | inquietud                 |
|      | 3        | clímax       | 9                      | angustia / éxtasis        |
|      | 4        | resolución   | 4                      | catarsis                  |
{% endfor %}

## Curva global

### Inicio (setup)
- 

### Incidente detonante
- 

### Punto de no retorno
- 

### Escalada
- 

### Clímax
- 

### Resolución
- 

## Temas centrales
- 
- 
