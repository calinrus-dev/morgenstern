"""Panel del explorador de proyectos con lazy loading."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from textual.containers import Vertical
from textual.message import Message
from textual.widgets import Tree
from textual.widgets._tree import TreeNode

from herramientas import paths as paths_mod
from herramientas.tui.widgets.node_data import NodeData

# Marcador de nodo que aún no ha sido cargado (lazy loading).
_PLACEHOLDER_LABEL = "Cargando..."


class NodeSelected(Message):
    """Evento emitido cuando el usuario selecciona un nodo del explorador."""

    def __init__(self, data: NodeData) -> None:
        self.data = data
        super().__init__()


class ExplorerPanel(Vertical):
    """Árbol de proyectos, arcos, capítulos y personajes con carga perezosa."""

    def __init__(self, root_dir: Path | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.root_dir = root_dir or paths_mod.ROOT_DIR

    def compose(self) -> Any:
        tree: Tree[NodeData] = Tree("Proyectos", id="explorador-arbol")
        tree.guide_depth = 2
        yield tree

    def on_mount(self) -> None:
        self.cargar()

    def _ruta_proyectos(self) -> Path:
        return self.root_dir / "proyectos"

    def _listar_proyectos(self) -> list[Path]:
        """Devuelve los directorios de proyecto ordenados."""
        ruta = self._ruta_proyectos()
        if not ruta.exists():
            return []
        return sorted(p for p in ruta.iterdir() if p.is_dir())

    @staticmethod
    def _contar_capitulos(ruta_proyecto: Path) -> int:
        """Cuenta las carpetas de capítulo de un proyecto."""
        ruta_arcos = ruta_proyecto / "arcos"
        if not ruta_arcos.exists():
            return 0
        total = 0
        for arco in ruta_arcos.iterdir():
            if not arco.is_dir():
                continue
            caps = arco / "capitulos"
            if caps.exists():
                total += len([c for c in caps.iterdir() if c.is_dir()])
        return total

    @staticmethod
    def _contar_personajes(ruta_proyecto: Path) -> int:
        """Cuenta las carpetas de personaje de un proyecto."""
        ruta_personajes = ruta_proyecto / "personajes"
        if not ruta_personajes.exists():
            return 0
        return len([p for p in ruta_personajes.iterdir() if p.is_dir()])

    @staticmethod
    def _leer_estado_checkpoint(ruta_checkpoint: Path) -> str | None:
        """Lee el campo 'estado' de un checkpoint si existe."""
        if not ruta_checkpoint.exists():
            return None
        try:
            data = json.loads(ruta_checkpoint.read_text(encoding="utf-8"))
            return str(data.get("estado", "")).upper() or None
        except Exception:
            return None

    @staticmethod
    def _emoji_estado(estado: str | None) -> str:
        """Devuelve un emoji representativo para un estado de checkpoint."""
        if not estado:
            return "⚪"
        mapping = {
            "COMPLETADO": "✅",
            "EN_PROCESO": "🟡",
            "ENCALLADO": "🔴",
            "ERROR": "❌",
        }
        return mapping.get(estado, "⚪")

    def _estado_checkpoint(self, ruta_proyecto: Path) -> str:
        """Devuelve un resumen rápido del último checkpoint si existe."""
        ruta_checkpoints = ruta_proyecto / ".agentes" / "checkpoints"
        if not ruta_checkpoints.exists():
            return "sin checkpoints"
        checkpoints = sorted(ruta_checkpoints.glob("*.json"), reverse=True)
        if not checkpoints:
            return "sin checkpoints"
        return checkpoints[0].stem

    def _estado_proyecto(self, ruta_proyecto: Path) -> tuple[str, str]:
        """Devuelve (emoji, texto_estado) del último checkpoint del proyecto."""
        ruta_checkpoints = ruta_proyecto / ".agentes" / "checkpoints"
        if not ruta_checkpoints.exists():
            return "⚪", "sin checkpoints"
        checkpoints = sorted(ruta_checkpoints.glob("*.json"), reverse=True)
        if not checkpoints:
            return "⚪", "sin checkpoints"
        estado = self._leer_estado_checkpoint(checkpoints[0])
        return self._emoji_estado(estado), estado or "desconocido"

    def _estado_capitulo(
        self, ruta_proyecto: Path, arco: str, capitulo: str
    ) -> tuple[str, str]:
        """Devuelve (emoji, texto_estado) del checkpoint de un capítulo."""
        ruta_checkpoint = (
            ruta_proyecto / ".agentes" / "checkpoints" / f"{arco}_{capitulo}.json"
        )
        estado = self._leer_estado_checkpoint(ruta_checkpoint)
        return self._emoji_estado(estado), estado or "sin checkpoint"

    def cargar(self) -> None:
        """Carga la raíz del explorador con los proyectos disponibles."""
        tree = self.query_one("#explorador-arbol", Tree)
        tree.clear()
        tree.root.set_label("Proyectos")
        proyectos = self._listar_proyectos()
        if not proyectos:
            tree.root.add_leaf("No hay proyectos")
            return
        for ruta_proyecto in proyectos:
            n_caps = self._contar_capitulos(ruta_proyecto)
            n_pjs = self._contar_personajes(ruta_proyecto)
            emoji, estado = self._estado_proyecto(ruta_proyecto)
            label = f"{emoji} {ruta_proyecto.name} ({n_caps} caps, {n_pjs} pjs) [{estado}]"
            nodo_proyecto = tree.root.add(
                label,
                data=NodeData(
                    tipo="proyecto",
                    ruta=ruta_proyecto,
                    proyecto=ruta_proyecto.name,
                ),
                expand=False,
            )
            nodo_proyecto.add(_PLACEHOLDER_LABEL)

    def on_tree_node_expanded(self, event: Any) -> None:
        data = event.node.data
        if not isinstance(data, NodeData):
            return
        if not self._tiene_placeholder(event.node):
            return
        event.node.remove_children()
        if data.tipo == "proyecto" and data.ruta:
            self._agregar_arcos(event.node, data.ruta)
            self._agregar_personajes(event.node, data.ruta)
            self._agregar_mundo(event.node, data.ruta)
        elif data.tipo == "arcos" and data.ruta:
            self._agregar_lista_arcos(event.node, data.ruta, data.proyecto or "")
        elif data.tipo == "arco" and data.ruta:
            self._agregar_capitulos(event.node, data.ruta, data.proyecto or "")
        elif data.tipo == "capitulo" and data.ruta:
            self._agregar_versiones_y_archivos(
                event.node, data.ruta, data.proyecto or "", data.arco or ""
            )
        elif data.tipo == "personajes" and data.ruta:
            self._agregar_lista_personajes(event.node, data.ruta, data.proyecto or "")
        elif data.tipo == "personaje" and data.ruta:
            self._agregar_archivos_personaje(event.node, data.ruta, data.proyecto or "")
        elif data.tipo in {"mundo", "directorio"} and data.ruta:
            self._agregar_directorio_mundo(event.node, data.ruta, data.proyecto or "")

    @staticmethod
    def _label_str(node: TreeNode) -> str:
        """Devuelve el texto plano de la etiqueta de un nodo."""
        label = node.label
        return label.plain if hasattr(label, "plain") else str(label)

    @staticmethod
    def _tiene_placeholder(node: TreeNode) -> bool:
        """Devuelve True si el nodo solo contiene el placeholder de carga."""
        children = list(node.children)
        return len(children) == 1 and ExplorerPanel._label_str(children[0]) == _PLACEHOLDER_LABEL

    def _agregar_arcos(self, nodo_proyecto: TreeNode, ruta_proyecto: Path) -> None:
        ruta_arcos = ruta_proyecto / "arcos"
        if not ruta_arcos.exists():
            return
        nodo_arcos = nodo_proyecto.add(
            "Arcos",
            data=NodeData(
                tipo="arcos",
                ruta=ruta_arcos,
                proyecto=ruta_proyecto.name,
            ),
            expand=False,
        )
        nodo_arcos.add(_PLACEHOLDER_LABEL)

    def _agregar_lista_arcos(
        self, nodo_arcos: TreeNode, ruta_arcos: Path, proyecto: str
    ) -> None:
        arcos = sorted(ruta_arcos.iterdir())
        dirs = [p for p in arcos if p.is_dir()]
        if not dirs:
            nodo_arcos.add_leaf("Sin arcos")
            return
        for ruta_arco in dirs:
            nodo_arco = nodo_arcos.add(
                ruta_arco.name,
                data=NodeData(
                    tipo="arco",
                    ruta=ruta_arco,
                    proyecto=proyecto,
                    arco=ruta_arco.name,
                ),
                expand=False,
            )
            nodo_arco.add(_PLACEHOLDER_LABEL)

    def _agregar_capitulos(
        self, nodo_arco: TreeNode, ruta_arco: Path, proyecto: str
    ) -> None:
        ruta_capitulos = ruta_arco / "capitulos"
        if not ruta_capitulos.exists():
            nodo_arco.add_leaf("Sin capítulos")
            return
        caps = sorted(ruta_capitulos.iterdir())
        dirs = [p for p in caps if p.is_dir()]
        if not dirs:
            nodo_arco.add_leaf("Sin capítulos")
            return
        ruta_proyecto = self.root_dir / "proyectos" / proyecto
        for ruta_cap in dirs:
            emoji, estado = self._estado_capitulo(ruta_proyecto, ruta_arco.name, ruta_cap.name)
            label = f"{emoji} {ruta_cap.name} [{estado}]"
            nodo_cap = nodo_arco.add(
                label,
                data=NodeData(
                    tipo="capitulo",
                    ruta=ruta_cap,
                    proyecto=proyecto,
                    arco=ruta_arco.name,
                    capitulo=ruta_cap.name,
                ),
                expand=False,
            )
            nodo_cap.add(_PLACEHOLDER_LABEL)

    def _agregar_versiones_y_archivos(
        self,
        nodo_cap: TreeNode,
        ruta_cap: Path,
        proyecto: str,
        arco: str,
    ) -> None:
        base_data = NodeData(
            tipo="capitulo",
            ruta=ruta_cap,
            proyecto=proyecto,
            arco=arco,
            capitulo=ruta_cap.name,
        )
        for version in sorted(ruta_cap.glob("texto_v*.md"), reverse=True):
            nodo_cap.add_leaf(
                version.name,
                data=NodeData(
                    tipo="version",
                    ruta=version,
                    proyecto=proyecto,
                    arco=arco,
                    capitulo=ruta_cap.name,
                ),
            )
        for extra in ("borrador.md", "resumen_capitulo.md"):
            ruta_extra = ruta_cap / extra
            if ruta_extra.exists():
                nodo_cap.add_leaf(
                    extra,
                    data=NodeData(
                        tipo="archivo",
                        ruta=ruta_extra,
                        proyecto=proyecto,
                        arco=arco,
                        capitulo=ruta_cap.name,
                    ),
                )
        if not list(nodo_cap.children):
            nodo_cap.add_leaf(
                "Sin archivos",
                data=base_data,
            )

    def _agregar_personajes(self, nodo_proyecto: TreeNode, ruta_proyecto: Path) -> None:
        ruta_personajes = ruta_proyecto / "personajes"
        if not ruta_personajes.exists():
            return
        nodo_pjs = nodo_proyecto.add(
            "Personajes",
            data=NodeData(
                tipo="personajes",
                ruta=ruta_personajes,
                proyecto=ruta_proyecto.name,
            ),
            expand=False,
        )
        nodo_pjs.add(_PLACEHOLDER_LABEL)

    def _agregar_lista_personajes(
        self, nodo_pjs: TreeNode, ruta_personajes: Path, proyecto: str
    ) -> None:
        pjs = sorted(ruta_personajes.iterdir())
        dirs = [p for p in pjs if p.is_dir()]
        if not dirs:
            nodo_pjs.add_leaf("Sin personajes")
            return
        for ruta_pj in dirs:
            nodo_pj = nodo_pjs.add(
                ruta_pj.name,
                data=NodeData(
                    tipo="personaje",
                    ruta=ruta_pj,
                    proyecto=proyecto,
                ),
                expand=False,
            )
            nodo_pj.add(_PLACEHOLDER_LABEL)

    def _agregar_archivos_personaje(
        self,
        nodo_pj: TreeNode,
        ruta_pj: Path,
        proyecto: str,
    ) -> None:
        archivos = sorted(ruta_pj.glob("*.md"))
        if not archivos:
            nodo_pj.add_leaf("Sin ficha")
            return
        for archivo in archivos:
            nodo_pj.add_leaf(
                archivo.name,
                data=NodeData(
                    tipo="archivo",
                    ruta=archivo,
                    proyecto=proyecto,
                ),
            )

    def _agregar_mundo(self, nodo_proyecto: TreeNode, ruta_proyecto: Path) -> None:
        nodo_mundo = nodo_proyecto.add(
            "Mundo y Configuración",
            data=NodeData(
                tipo="mundo",
                ruta=ruta_proyecto,
                proyecto=ruta_proyecto.name,
            ),
            expand=False,
        )
        nodo_mundo.add(_PLACEHOLDER_LABEL)

    def _agregar_directorio_mundo(
        self,
        nodo_padre: TreeNode,
        ruta_dir: Path,
        proyecto: str,
    ) -> None:
        items = sorted(ruta_dir.iterdir())
        archivos_md = [p for p in items if p.is_file() and p.suffix == ".md"]
        dirs = [p for p in items if p.is_dir()]
        if not archivos_md and not dirs:
            nodo_padre.add_leaf("Vacío")
            return
        for ruta in archivos_md:
            nodo_padre.add_leaf(
                ruta.name,
                data=NodeData(
                    tipo="archivo",
                    ruta=ruta,
                    proyecto=proyecto,
                ),
            )
        for ruta in dirs:
            nodo = nodo_padre.add(
                ruta.name,
                data=NodeData(
                    tipo="directorio",
                    ruta=ruta,
                    proyecto=proyecto,
                ),
                expand=False,
            )
            nodo.add(_PLACEHOLDER_LABEL)

    def on_tree_node_selected(self, event: Any) -> None:
        data = event.node.data
        if not isinstance(data, NodeData):
            return
        self.post_message(NodeSelected(data))
