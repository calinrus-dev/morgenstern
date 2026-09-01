```
╔════════════════════════════════════════════════════════════════╗
║                ✦ MORGENSTERN — AYUDA ✦                         ║
║      Escribe cualquier mensaje sin / para hablar con el agente ║
╚════════════════════════════════════════════════════════════════╝
```

---

## 🚀 Proyecto
| Comando | Descripción |
|---------|-------------|
| `/init [slug] [--nombre N]` | Crea un proyecto (interactivo sin slug) |
| `/arco <p> <slug> <título>` | Crea un arco narrativo |
| `/capitulo <p> <a> <slug> <título>` | Crea un capítulo |
| `/personaje <p> <nombre>` | Crea un personaje |
| `/find <patrón>` | Busca nodos en el explorador |

## ✏️ Edición
| Comando | Descripción |
|---------|-------------|
| `/chat <mensaje>` | Envía un mensaje al agente |
| `/stream <mensaje>` | Chat con streaming de tokens |
| `/system` | Edita el system prompt del proyecto |
| `/redactar` | Orquesta el capítulo activo |
| `/inyectar` | Aplica cambios del cliente al capítulo activo |

## 💬 Sesiones de chat
| Comando | Descripción |
|---------|-------------|
| `/chat nuevo <nombre>` | Crea una sesión de chat |
| `/chat listar` | Lista sesiones del capítulo activo |
| `/chat cargar <nombre>` | Carga una sesión de chat |
| `/chat borrar <nombre>` | Borra una sesión de chat |
| `/chat renombrar <viejo> <nuevo>` | Renombra una sesión de chat |

## 🏭 Producción
| Comando | Descripción |
|---------|-------------|
| `/auditar` | Audita el capítulo activo |
| `/validar` | Valida el capítulo activo |
| `/compilar` | Compila el proyecto activo a EPUB |
| `/audio` | Renderiza audio del proyecto activo |
| `/video` | Renderiza video del proyecto activo |
| `/exportar [alcance] [formato]` | Exporta `capitulo/arco/obra` a EPUB o Markdown |

## 📦 Artefactos y planificación
| Comando | Descripción |
|---------|-------------|
| `/artefactos` | Lista artefactos en staging |
| `/aceptar [task_id]` | Confirma el cambio pendiente (artefacto o estructura) |
| `/denegar [task_id]` | Rechaza el cambio pendiente |
| `/modificar [task_id] <feedback>` | Guarda feedback para refinar un artefacto |
| `/revert <task_id>` | Deshace una aplicación |
| `/plan [descripción]` | Activa modo planificador |
| `/auto` | Ejecuta tareas aprobadas |
| `/autopilot <objetivo>` | Planifica un objetivo de producción y espera confirmación |
| `/autopilot_status` | Muestra estado del piloto automático |
| `/autopilot_continue` | Reanuda el piloto automático |
| `/autopilot_stop` / `/stop` | Detiene el piloto automático |

## 🧭 Contexto
| Comando | Descripción |
|---------|-------------|
| `/preview` | Preview de la confirmación pendiente o del nodo activo |
| `/diffs` | Lista diffs de artefactos pendientes |
| `/historial` | Muestra el historial de chat actual |
| `/contexto` | Muestra el system prompt y esquema de herramientas |
| `/lore <consulta>` | Busca lore relevante en el proyecto |
| `/resumen` | Resumen del nodo activo |
| `/personajes` | Lista personajes del proyecto activo |
| `/mundo` | Lista archivos de mundo del proyecto activo |
| `/status` | Cuadro de mandos del proyecto activo |
| `/costes` | Tokens e iteraciones consumidas |
| `/dashboard` | Dashboard de producción y presupuesto |
| `/telemetry` | Métricas de sesión (LLM, tareas, pipelines) |
| `/config` | Configuración de entorno relevante |
| `/info` | Versión y especificaciones del sistema |

## 🖥️ Consola y sesión
| Comando | Descripción |
|---------|-------------|
| `/help` | Muestra esta ayuda |
| `/guia` | Guía rápida de primeros pasos |
| `/info` | Versión y especificaciones del sistema |
| `/clear` | Limpia la consola |
| `/reload` | Recarga el explorador de proyectos |
| `/tema` | Alterna entre modo claro y oscuro |
| `/modelo [proveedor/modelo]` | Cambia proveedor y/o modelo LLM en caliente |
| `/guardar` | Fuerza el guardado del chat activo |
| `/compactar` | Compacta manualmente la memoria del chat |
| `/limpiar_chat` | Limpia el historial visible del chat |

## 💰 Costes y proveedores
| Comando | Descripción |
|---------|-------------|
| `/pricing` | Tabla de precios de modelos LLM |
| `/proveedores` | Proveedores configurados y disponibles |
| `/costes` | Tokens e iteraciones consumidas |

---

**Atajos:** `1` Explorador · `2` Consola · `3` Chat · `/` Paleta · `q` Salir · `r/a/v/b/i/e` acciones rápidas.
