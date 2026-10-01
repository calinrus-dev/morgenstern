import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  ArrowUp,
  BookOpen,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Command,
  Download,
  Feather,
  FileText,
  FolderOpen,
  History,
  Library,
  LoaderCircle,
  Maximize2,
  MessageSquare,
  Moon,
  PanelLeftClose,
  Plus,
  Search,
  Settings2,
  ShieldCheck,
  Workflow,
  Sparkles,
  Sun,
  Users,
  WandSparkles,
  X,
  Check,
  Eye,
  Pencil,
  RefreshCw,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { configureRuntime, engine, nativeDesktop } from "./api";
import FactoryView from "./FactoryView";
import { countWords, draftKey, flattenNodes, insertText } from "./editor";
import type {
  Chat,
  Diagnosis,
  Document,
  Project,
  Settings,
  View,
  Work,
  WorkNode,
  Workspace,
} from "./types";

const number = (n: number) => n.toLocaleString("es-ES");
const viewNames: Record<View, string> = {
  studio: "Estudio",
  works: "Mis obras",
  lore: "Universo",
  characters: "Personajes",
  factory: "Factoría editorial",
  settings: "Configuración",
};
const navItems = [
  { view: "studio" as const, icon: Feather, label: "Estudio de escritura" },
  { view: "works" as const, icon: Library, label: "Mis obras" },
  { view: "factory" as const, icon: Workflow, label: "Factoría editorial" },
  { view: "lore" as const, icon: BookOpen, label: "Universo y referencias" },
  { view: "characters" as const, icon: Users, label: "Personajes" },
];

function IconButton({
  label,
  children,
  onClick,
  active = false,
  disabled = false,
}: {
  label: string;
  children: ReactNode;
  onClick: () => void;
  active?: boolean;
  disabled?: boolean;
}) {
  return (
    <button
      className={`icon-button ${active ? "selected" : ""}`}
      title={label}
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
    >
      {children}
    </button>
  );
}
function Markdown({ content }: { content: string }) {
  return <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>;
}
function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className="modal"
      onCancel={onClose}
      aria-label={title}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
    >
      <div className="modal-heading">
        <h2>{title}</h2>
        <IconButton label="Cerrar diálogo" onClick={onClose}>
          <X size={18} />
        </IconButton>
      </div>
      {children}
    </dialog>
  );
}
function Tree({
  nodes,
  active,
  onOpen,
  onCreate,
  busy,
  depth = 0,
}: {
  nodes: WorkNode[];
  active?: string;
  onOpen: (node: WorkNode) => void;
  onCreate: (node: WorkNode) => void;
  busy: boolean;
  depth?: number;
}) {
  return (
    <div className="tree-list">
      {nodes.map((node) => (
        <div key={node.slugs.join("/")}>
          <div
            className={`tree-row ${node.document === active ? "active" : ""}`}
            style={{ paddingLeft: 12 + depth * 13 }}
          >
            <button
              onClick={() => onOpen(node)}
              disabled={busy}
              title={node.title}
            >
              {node.leaf ? <FileText size={15} /> : <ChevronDown size={14} />}
              <span>{node.title}</span>
              {node.produced && (
                <span className="produced-dot" title="Texto versionado" />
              )}
            </button>
            {!node.leaf && (
              <IconButton
                label={`Añadir dentro de ${node.title}`}
                onClick={() => onCreate(node)}
                disabled={busy}
              >
                <Plus size={13} />
              </IconButton>
            )}
          </div>
          <Tree
            nodes={node.children}
            active={active}
            onOpen={onOpen}
            onCreate={onCreate}
            busy={busy}
            depth={depth + 1}
          />
        </div>
      ))}
    </div>
  );
}

export default function App() {
  const [connectOpen, setConnectOpen] = useState(false);
  const [engineRoot, setEngineRoot] = useState("");
  const [enginePython, setEnginePython] = useState("");
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [view, setView] = useState<View>("studio");
  const [document, setDocument] = useState<Document | null>(null);
  const [content, setContent] = useState("");
  const [conflictDraft, setConflictDraft] = useState<{
    path: string;
    content: string;
  } | null>(null);
  const [chat, setChat] = useState<Chat>({ messages: [] });
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState<string | null>(null);
  const [preview, setPreview] = useState(false);
  const [focus, setFocus] = useState(false);
  const [showChat, setShowChat] = useState(true);
  const [showTree, setShowTree] = useState(() => !window.matchMedia("(max-width: 800px)").matches);
  const [showVersions, setShowVersions] = useState(false);
  const [modal, setModal] = useState<{
    type: "work" | "node" | "character";
    slugs: string[];
  } | null>(null);
  const [title, setTitle] = useState("");
  const [schema, setSchema] = useState("novela");
  const [settings, setSettings] = useState<Settings>({
    provider: "mock",
    model: "",
  });
  const [diagnosis, setDiagnosis] = useState<Diagnosis | null>(null);
  const [theme, setTheme] = useState(
    () => localStorage.getItem("morgenstern:theme") || "dark",
  );
  const editor = useRef<HTMLTextAreaElement>(null);
  const chatEnd = useRef<HTMLDivElement>(null);
  const loadId = useRef(0);
  const operation = useRef(false);
  const dirty = !!document && content !== document.content;
  const wordCount = countWords(content);
  const leaf =
    project && document
      ? flattenNodes(project.nodes).find(
          (n) =>
            n.leaf &&
            document.path.startsWith(
              n.document?.slice(0, n.document.lastIndexOf("/") + 1) || "!",
            ),
        )
      : undefined;

  useEffect(() => {
    engine<Workspace>("workspace")
      .then((data) => {
        setWorkspace(data);
        setSettings(data.settings);
      })
      .catch((e) => setError(String(e.message)));
  }, []);
  useEffect(() => {
    window.document.documentElement.dataset.theme = theme;
    localStorage.setItem("morgenstern:theme", theme);
  }, [theme]);
  useEffect(() => {
    chatEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [chat.messages, busy]);
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (dirty) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  useEffect(() => {
    if (!workspace || !project || !document) return;
    const key = draftKey(workspace.root, project.slug, document.path);
    try {
      if (dirty)
        localStorage.setItem(
          key,
          JSON.stringify({ content, revision: document.revision }),
        );
      else if (conflictDraft?.path !== document.path)
        localStorage.removeItem(key);
    } catch {
      setError(
        "No se pudo respaldar el borrador local. Guarda una versión para conservarlo.",
      );
    }
  }, [content, dirty, document, project, workspace, conflictDraft]);
  useEffect(() => {
    const shortcut = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        void save();
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearch("");
      }
      if (e.key === "Escape") {
        setSearch(null);
        setFocus(false);
      }
    };
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  });

  async function run<T>(
    label: string,
    task: () => Promise<T>,
  ): Promise<T | undefined> {
    if (operation.current) return;
    operation.current = true;
    setBusy(label);
    setError("");
    setNotice("");
    try {
      return await task();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      operation.current = false;
      setBusy("");
    }
  }
  function canLeave() {
    return (
      !dirty ||
      window.confirm(
        "Tienes cambios sin guardar. Se conservarán como borrador local. ¿Cambiar de documento?",
      )
    );
  }
  async function refreshWorks() {
    const data = await engine<Workspace>("workspace");
    setWorkspace(data);
  }
  async function openWork(work: Work) {
    if (operation.current || !canLeave()) return;
    const id = ++loadId.current;
    await run("Abriendo obra", async () => {
      const next = await engine<Project>("project", { project: work.slug });
      const history = await engine<Chat>("history", { project: work.slug });
      if (id !== loadId.current) return;
      setProject(next);
      setDocument(null);
      setContent("");
      setChat(history);
      setView("studio");
    });
  }
  async function loadDocument(path: string) {
    if (!project || operation.current || !canLeave()) return;
    const selected = project;
    await run("Abriendo documento", async () => {
      const doc = await engine<Document>("read", {
        project: selected.slug,
        path,
      });
      let draft = doc.content;
      setConflictDraft(null);
      if (workspace) {
        const raw = localStorage.getItem(
          draftKey(workspace.root, selected.slug, path),
        );
        if (raw) {
          try {
            const saved = JSON.parse(raw);
            if (
              saved.revision === doc.revision &&
              typeof saved.content === "string"
            ) {
              draft = saved.content;
              setNotice("Borrador local recuperado.");
            } else if (typeof saved.content === "string") {
              setConflictDraft({ path, content: saved.content });
              setNotice(
                "Hay un borrador local de una revisión anterior. Puedes recuperarlo para compararlo con el archivo actual.",
              );
            }
          } catch {
            setNotice("El borrador local no se pudo leer.");
          }
        }
      }
      const node = flattenNodes(selected.nodes).find(
        (n) =>
          n.leaf &&
          path.startsWith(
            n.document?.slice(0, n.document.lastIndexOf("/") + 1) || "!",
          ),
      );
      const history = await engine<Chat>("history", {
        project: selected.slug,
        slugs: node?.slugs ?? [],
      });
      setDocument(doc);
      setContent(draft);
      setChat(history);
      setShowVersions(false);
    });
  }
  async function openNode(node: WorkNode) {
    if (!node.leaf) {
      const firstLeaf = flattenNodes(node.children).find((n) => n.leaf);
      if (firstLeaf?.document) await loadDocument(firstLeaf.document);
      else {
        setTitle("");
        setModal({ type: "node", slugs: node.slugs });
      }
      return;
    }
    if (node.document) await loadDocument(node.document);
  }
  async function save() {
    if (!project || !document || !dirty || operation.current) return;
    const source = document;
    const selected = project;
    await run("Guardando versión", async () => {
      const saved = await engine<Document>("save", {
        project: selected.slug,
        path: source.path,
        content,
        revision: source.revision,
        latest: source.versions[0] ?? null,
      });
      if (workspace)
        localStorage.removeItem(
          draftKey(workspace.root, selected.slug, source.path),
        );
      setDocument(saved);
      setContent(saved.content);
      setProject(await engine<Project>("project", { project: selected.slug }));
      await refreshWorks();
      setNotice(`Guardado · ${saved.path.split("/").pop()}`);
    });
  }
  async function create(e: FormEvent) {
    e.preventDefault();
    if (!modal || !title.trim()) return;
    await run("Creando estructura", async () => {
      if (modal.type === "work") {
        const work = await engine<Work>("create_project", { title, schema });
        await refreshWorks();
        const next = await engine<Project>("project", { project: work.slug });
        setProject(next);
        setDocument(null);
        setContent("");
        setChat({ messages: [] });
        setView("studio");
      } else if (project) {
        await engine(
          modal.type === "node" ? "create_node" : "create_character",
          { project: project.slug, title, slugs: modal.slugs },
        );
        setProject(await engine<Project>("project", { project: project.slug }));
        await refreshWorks();
      }
      setModal(null);
      setTitle("");
      setNotice("Estructura creada con Bricks.");
    });
  }
  function newItem(type: "work" | "node" | "character", slugs: string[] = []) {
    if (type === "work" && !canLeave()) return;
    setTitle("");
    setModal({ type, slugs });
  }
  async function send(e?: FormEvent, prompt?: string) {
    e?.preventDefault();
    if (!project || (!prompt && !message.trim())) return;
    const text = prompt ?? message;
    const sent = await run("El asistente está escribiendo", async () => {
      const response = await engine<Chat>("chat", {
        project: project.slug,
        slugs: leaf?.slugs ?? [],
        message: text,
        context: document ? `${document.title}\n\n${content}` : "",
      });
      setChat(response);
      return true;
    });
    if (sent) setMessage("");
  }
  function applySuggestion(text: string) {
    if (!document || busy) return;
    const area = editor.current;
    setContent(
      insertText(
        content,
        area?.selectionStart ?? content.length,
        area?.selectionEnd ?? content.length,
        text,
      ),
    );
    setPreview(false);
    setNotice(
      "Sugerencia insertada en el borrador. Revisa y guarda cuando esté lista.",
    );
    setTimeout(() => editor.current?.focus(), 0);
  }
  async function exportBook() {
    if (!project) return;
    if (dirty) {
      setError("Guarda el borrador antes de exportar la obra.");
      return;
    }
    await run("Preparando EPUB", async () => {
      const result = await engine<{
        epub: { ruta?: string; archivo?: string };
      }>("export", { project: project.slug });
      setNotice(`EPUB guardado en ${result.epub.ruta ?? result.epub.archivo ?? "la carpeta de distribución de tu obra"}`);
    });
  }
  const filteredDocs =
    project?.documents.filter(
      (d) =>
        d.title.toLowerCase().includes((search ?? "").toLowerCase()) ||
        d.path.toLowerCase().includes((search ?? "").toLowerCase()),
    ) ?? [];
  const currentGroup =
    view === "characters"
      ? "characters"
      : view === "lore"
        ? "lore"
        : "manuscript";

  return (
    <div className={`app ${focus ? "focus-mode" : ""}`}>
      <aside className="sidebar">
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            setView("studio");
          }}
        >
          <span className="brand-mark">
            M<span>✦</span>
          </span>
          <span>
            MORGENSTERN<small>EL ESTUDIO DE TU OBRA</small>
          </span>
        </a>
        <button
          aria-label="Abrir biblioteca de obras"
          className="workspace-switch"
          onClick={() => setView("works")}
        >
          <span className="workspace-avatar">C</span>
          <span>
            Mi espacio creativo
            <small>{workspace?.projects.length ?? 0} obras · local</small>
          </span>
          <ChevronDown size={15} />
        </button>
        <button
          aria-label="Buscar en la obra"
          className="search-button"
          onClick={() => setSearch("")}
        >
          <Search size={16} />
          <span>Buscar en la obra</span>
          <kbd>⌘ K</kbd>
        </button>
        <span className="section-label">ESPACIO DE TRABAJO</span>
        <nav>
          {navItems.map(({ view: item, icon: Icon, label }) => (
            <button
              key={item}
              aria-label={label}
              title={label}
              className={`nav-item ${view === item ? "active" : ""}`}
              onClick={() => setView(item)}
            >
              <Icon size={18} />
              <span>{label}</span>
              {item === "works" && (
                <span className="nav-count">
                  {workspace?.projects.length ?? 0}
                </span>
              )}
            </button>
          ))}
        </nav>
        <div className="sidebar-section">
          <span className="section-label">TUS OBRAS</span>
          <IconButton
            label="Crear obra"
            onClick={() => newItem("work")}
            disabled={!!busy}
          >
            <Plus size={15} />
          </IconButton>
        </div>
        <div className="work-shortcuts">
          {workspace?.projects.map((work, i) => (
            <button
              key={work.slug}
              className={`work-shortcut ${project?.slug === work.slug ? "active" : ""}`}
              aria-label={`Abrir ${work.title}`}
              disabled={!!busy}
              onClick={() => void openWork(work)}
            >
              <span className={`work-dot color-${i % 4}`} />
              <span>{work.title}</span>
            </button>
          ))}
          {workspace?.projects.length === 0 && (
            <p className="sidebar-empty">
              Cada historia empieza con un espacio propio.
            </p>
          )}
        </div>
        <div className="sidebar-bottom">
          <div className="local-badge">
            <span className="live-dot" />
            <span>
              Tu escritura, en tu equipo
              <small>Archivos locales · versiones seguras</small>
            </span>
          </div>
          <button
            aria-label="Configuración"
            className={`nav-item ${view === "settings" ? "active" : ""}`}
            onClick={() => setView("settings")}
          >
            <Settings2 size={18} />
            <span>Configuración</span>
          </button>
          <button
            aria-label="Guía rápida"
            className="nav-item"
            onClick={() => {
              setNotice(
                "Ctrl+S: guardar · Ctrl+K: buscar · Escape: salir del modo foco. Crea una obra y sus niveles, abre un borrador y empieza a escribir.",
              );
            }}
          >
            <CircleHelp size={18} />
            <span>Guía rápida</span>
          </button>
        </div>
      </aside>

      <main className="main-shell">
        <h1 className="sr-only">MORGENSTERN · Estudio de escritura</h1>
        <header className="topbar">
          <div className="breadcrumb">
            <span>{viewNames[view]}</span>
            {project && view !== "works" && view !== "settings" && (
              <>
                <ChevronRight size={14} />
                <strong>{project.title}</strong>
              </>
            )}
          </div>
          <div className="topbar-actions">
            <span className="saved-indicator">
              <span className={dirty ? "unsaved-dot" : "live-dot"} />
              {busy || (dirty ? "Borrador sin guardar" : "Todo en su sitio")}
            </span>
            <IconButton
              label={theme === "light" ? "Tema oscuro" : "Tema claro"}
              onClick={() => setTheme(theme === "light" ? "dark" : "light")}
            >
              {theme === "light" ? <Moon size={17} /> : <Sun size={17} />}
            </IconButton>
            <button
              className="button small"
              disabled={!!busy || !project}
              onClick={() => void exportBook()}
            >
              <Download size={15} />
              Exportar
            </button>
          </div>
        </header>
        {(error || notice) && (
          <div
            className={`notification ${error ? "error" : ""}`}
            role={error ? "alert" : "status"}
          >
            <span>{error || notice}</span>
            {conflictDraft && (
              <button
                className="button small"
                onClick={() => {
                  setContent(conflictDraft.content);
                  setConflictDraft(null);
                  setNotice(
                    "Borrador recuperado. Revisa los cambios antes de guardar.",
                  );
                }}
              >
                Recuperar borrador local
              </button>
            )}
            <IconButton
              label="Cerrar aviso"
              onClick={() => {
                setError("");
                setNotice("");
              }}
            >
              <X size={16} />
            </IconButton>
          </div>
        )}
        {!workspace && (
          <div className="empty-state">
            <LoaderCircle className="spin" size={28} />
            <h2>Abriendo el estudio…</h2>
            {error && (
              <button
                className="button"
                onClick={() => window.location.reload()}
              >
                Reintentar
              </button>
            )}
            {nativeDesktop && (
              <button
                className="button primary"
                onClick={() => setConnectOpen(true)}
              >
                Conectar mi factoría
              </button>
            )}
          </div>
        )}

        {workspace && view === "works" && (
          <section className="library-view">
            <div className="page-heading">
              <div>
                <span className="eyebrow">TU BIBLIOTECA PERSONAL</span>
                <h1>Un lugar para cada historia.</h1>
                <p>
                  De la primera idea al último punto. Todas tus obras, a mano.
                </p>
              </div>
              <button
                className="button primary"
                disabled={!!busy}
                onClick={() => newItem("work")}
              >
                <Plus size={17} />
                Nueva obra
              </button>
            </div>
            <div className="library-stats">
              <span>
                <strong>{workspace.projects.length}</strong> obras
              </span>
              <span>
                <strong>
                  {number(workspace.projects.reduce((s, w) => s + w.words, 0))}
                </strong>{" "}
                palabras escritas
              </span>
              <span>
                <strong>
                  {workspace.projects.reduce((s, w) => s + w.produced, 0)}
                </strong>{" "}
                textos versionados
              </span>
            </div>
            <div className="work-grid">
              {workspace.projects.map((work, i) => (
                <button
                  className="work-card"
                  key={work.slug}
                  onClick={() => void openWork(work)}
                  disabled={!!busy}
                >
                  <div className={`book-cover color-${i % 4}`}>
                    <span>M / {String(i + 1).padStart(2, "0")}</span>
                    <BookOpen size={52} strokeWidth={1} />
                    <strong>{work.title}</strong>
                    <small>{work.schemaLabel}</small>
                    <div className="cover-orbit" />
                  </div>
                  <div className="work-card-info">
                    <h2>{work.title}</h2>
                    <p>
                      {number(work.words)} palabras <span>·</span> {work.leaves}{" "}
                      unidades
                    </p>
                    <div className="progress-track">
                      <span
                        style={{
                          width: `${work.leaves ? (work.produced / work.leaves) * 100 : 0}%`,
                        }}
                      />
                    </div>
                    <small>
                      {work.produced} de {work.leaves} textos versionados
                      <ChevronRight size={14} />
                    </small>
                  </div>
                </button>
              ))}
              <button
                className="new-work-card"
                onClick={() => newItem("work")}
                disabled={!!busy}
              >
                <span>
                  <Plus size={24} />
                </span>
                <strong>Una nueva posibilidad</strong>
                <p>
                  Novela, ensayo, manual, saga…
                  <br />
                  Dale espacio a tu siguiente idea.
                </p>
              </button>
            </div>
          </section>
        )}

        {workspace && view === "settings" && (
          <section className="settings-view">
            <span className="eyebrow">A TU MANERA</span>
            <h1>Un estudio que se adapta a ti.</h1>
            <p>
              Elige tu asistente y comprueba que todo está listo para escribir.
            </p>
            <div className="settings-grid">
              <form
                className="settings-card"
                onSubmit={(e) => {
                  e.preventDefault();
                  void run("Guardando configuración", async () => {
                    await engine("settings", { ...settings });
                    await refreshWorks();
                    setNotice("Configuración del asistente guardada.");
                  });
                }}
              >
                <Sparkles size={23} />
                <h2>Asistente editorial</h2>
                <label>
                  Proveedor
                  <select
                    value={settings.provider}
                    onChange={(e) =>
                      setSettings({ ...settings, provider: e.target.value })
                    }
                  >
                    {workspace.providers.map((p) => (
                      <option key={p}>{p}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Modelo
                  <input
                    value={settings.model}
                    onChange={(e) =>
                      setSettings({ ...settings, model: e.target.value })
                    }
                    placeholder="Predeterminado del proveedor"
                  />
                </label>
                <p className="hint">
                  La producción requiere un proveedor configurado. Mock devuelve
                  una respuesta breve de prueba para el chat. Las credenciales
                  se cargan desde el entorno o el archivo .env del espacio de
                  trabajo. Puedes usar Ollama o vLLM para trabajar con modelos
                  locales.
                </p>
                <button className="button primary" disabled={!!busy}>
                  Guardar preferencias
                </button>
              </form>
              <div className="settings-card">
                <ShieldCheck size={23} />
                <h2>Estado del motor</h2>
                <p>Versión {workspace.version}</p>
                <label>
                  Carpeta de trabajo
                  <code className="root-path">{workspace.root}</code>
                </label>
                {nativeDesktop && (
                  <button
                    className="text-button"
                    onClick={() => {
                      setEngineRoot(workspace.root);
                      setConnectOpen(true);
                    }}
                  >
                    Conectar otra factoría
                    <ChevronRight size={14} />
                  </button>
                )}
                <button
                  className="button"
                  disabled={!!busy}
                  onClick={() =>
                    void run("Comprobando el motor", async () =>
                      setDiagnosis(await engine<Diagnosis>("doctor")),
                    )
                  }
                >
                  <RefreshCw size={15} />
                  Diagnóstico local
                </button>
                {diagnosis && (
                  <div className="diagnosis">
                    {diagnosis.checks.map((c, i) => (
                      <div key={i}>
                        <span
                          className={`check-state ${c.estado.toLowerCase()}`}
                        >
                          {c.estado}
                        </span>
                        <span>
                          <strong>{c.componente}</strong>
                          <small>{c.mensaje}</small>
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </section>
        )}

        {workspace && !["works", "settings"].includes(view) && !project && (
          <section className="welcome">
            <span className="welcome-emblem">
              <Feather size={42} strokeWidth={1.2} />
            </span>
            <span className="eyebrow">MORGENSTERN · ESTUDIO DE ESCRITURA</span>
            <h1>
              Hay una historia
              <br />
              que solo tú puedes contar.
            </h1>
            <p>
              Un espacio tranquilo para escribir, construir tu universo
              <br />y conversar con tu asistente editorial.
            </p>
            <button
              className="button primary"
              disabled={!!busy}
              onClick={() => newItem("work")}
            >
              <Plus size={17} />
              Crear mi primera obra
            </button>
            {workspace.projects.length > 0 && (
              <button className="text-button" onClick={() => setView("works")}>
                Abrir una obra existente <ChevronRight size={15} />
              </button>
            )}
            <div className="welcome-features">
              <span>
                <Pencil size={17} />
                Escribe sin distracciones
              </span>
              <span>
                <FolderOpen size={17} />
                Organiza tu universo
              </span>
              <span>
                <History size={17} />
                Conserva cada versión
              </span>
            </div>
          </section>
        )}

        {workspace && project && view === "factory" && (
          <FactoryView
            project={project}
            scope={leaf?.slugs ?? []}
            busy={busy}
            run={run}
            onError={setError}
            onNotice={setNotice}
            onOpen={(node) => {
              setView("studio");
              void openNode(node);
            }}
            onRefresh={async () => {
              setProject(
                await engine<Project>("project", { project: project.slug }),
              );
              await refreshWorks();
            }}
          />
        )}

        {workspace &&
          project &&
          !["works", "settings", "factory"].includes(view) && (
            <div
              className={`studio ${showChat ? "" : "chat-hidden"} ${showTree ? "" : "tree-hidden"}`}
            >
              <aside className="project-panel">
                <div className="project-panel-heading">
                  <span className="section-label">
                    {view === "studio"
                      ? "MANUSCRITO"
                      : viewNames[view].toUpperCase()}
                  </span>
                  <IconButton
                    label={
                      view === "characters"
                        ? "Crear personaje"
                        : "Crear nivel raíz"
                    }
                    onClick={() =>
                      newItem(view === "characters" ? "character" : "node")
                    }
                    disabled={
                      !!busy || (view === "characters" && !project.characters)
                    }
                  >
                    <Plus size={17} />
                  </IconButton>
                </div>
                <button
                  className="project-title"
                  onClick={() => setView("works")}
                >
                  <BookOpen size={20} />
                  <span>
                    {project.title}
                    <small>{project.schemaLabel}</small>
                  </span>
                </button>
                {view === "studio" && (
                  <>
                    <Tree
                      nodes={project.nodes}
                      active={leaf?.document ?? document?.path}
                      onOpen={(n) => void openNode(n)}
                      onCreate={(n) => newItem("node", n.slugs)}
                      busy={!!busy}
                    />
                    {project.nodes.length === 0 && (
                      <div className="panel-empty">
                        <p>Traza la estructura de tu obra.</p>
                        <button
                          className="text-button"
                          onClick={() => newItem("node")}
                        >
                          Añadir {project.levels[0].label.toLowerCase()}{" "}
                          <Plus size={14} />
                        </button>
                      </div>
                    )}
                    <div className="panel-subheading">
                      DOCUMENTOS DE LA OBRA
                    </div>
                  </>
                )}
                <div className="document-list">
                  {project.documents
                    .filter((d) =>
                      view === "studio"
                        ? !d.path.match(/texto_v|borrador\.md/) &&
                          d.group === "manuscript"
                        : d.group === currentGroup,
                    )
                    .map((d) => (
                      <button
                        key={d.path}
                        className={document?.path === d.path ? "active" : ""}
                        disabled={!!busy}
                        onClick={() => void loadDocument(d.path)}
                        title={d.path}
                      >
                        <FileText size={14} />
                        <span>{d.title}</span>
                      </button>
                    ))}
                </div>
                {view === "characters" && !project.characters && (
                  <p className="panel-empty">
                    Este esquema no utiliza personajes.
                  </p>
                )}
                <div className="project-progress">
                  <div>
                    <span>Tu obra, paso a paso</span>
                    <strong>
                      {project.produced}/{project.leaves}
                    </strong>
                  </div>
                  <div className="progress-track">
                    <span
                      style={{
                        width: `${project.leaves ? (project.produced / project.leaves) * 100 : 0}%`,
                      }}
                    />
                  </div>
                  <small>{number(project.words)} palabras versionadas</small>
                </div>
              </aside>

              <section className="editor-panel">
                <div className="editor-tabs">
                  <div className="document-tab">
                    <FileText size={15} />
                    <span>{document?.title ?? "Tu mesa de escritura"}</span>
                    {dirty && <span className="unsaved-dot" />}
                  </div>
                  <div className="editor-tab-actions">
                    <IconButton
                      label={
                        showTree ? "Ocultar estructura" : "Mostrar estructura"
                      }
                      onClick={() => setShowTree(!showTree)}
                    >
                      <PanelLeftClose size={16} />
                    </IconButton>
                    <IconButton
                      label={
                        showChat ? "Ocultar asistente" : "Mostrar asistente"
                      }
                      onClick={() => setShowChat(!showChat)}
                      active={showChat}
                    >
                      <MessageSquare size={16} />
                    </IconButton>
                  </div>
                </div>
                <div className="editor-toolbar">
                  <div>
                    <button
                      className={`toolbar-button ${!preview ? "active" : ""}`}
                      onClick={() => setPreview(false)}
                      disabled={!document}
                    >
                      <Pencil size={14} />
                      Escribir
                    </button>
                    <button
                      className={`toolbar-button ${preview ? "active" : ""}`}
                      onClick={() => setPreview(true)}
                      disabled={!document}
                    >
                      <Eye size={14} />
                      Leer
                    </button>
                  </div>
                  <div>
                    <IconButton
                      label="Historial de versiones"
                      active={showVersions}
                      onClick={() => setShowVersions(!showVersions)}
                      disabled={!document}
                    >
                      <History size={16} />
                    </IconButton>
                    <IconButton
                      label={focus ? "Salir del modo foco" : "Modo foco"}
                      onClick={() => setFocus(!focus)}
                    >
                      <Maximize2 size={16} />
                    </IconButton>
                    <button
                      className="toolbar-button generate-button"
                      disabled={!leaf || dirty || !!busy}
                      title={
                        dirty
                          ? "Guarda el borrador para producir desde el contexto actual"
                          : "Preparar producción para este nodo"
                      }
                      onClick={() => setView("factory")}
                    >
                      <Sparkles size={14} />
                      Producir
                    </button>
                    <button
                      className="button small save-button"
                      disabled={!dirty || !!busy}
                      onClick={() => void save()}
                    >
                      <Check size={14} />
                      Guardar
                    </button>
                  </div>
                </div>
                {showVersions && document && (
                  <div className="versions">
                    <strong>Versiones conservadas</strong>
                    {document.versions.length === 0 ? (
                      <small>
                        Aún no hay versiones. Guarda el primer texto.
                      </small>
                    ) : (
                      document.versions.map((path) => (
                        <button
                          key={path}
                          disabled={!!busy}
                          onClick={() => void loadDocument(path)}
                        >
                          {path.split("/").pop()}{" "}
                          {path === document.path && <Check size={13} />}
                        </button>
                      ))
                    )}
                  </div>
                )}
                {document ? (
                  <div className="writing-surface">
                    <div className="document-meta">
                      <span>
                        {leaf?.kind ?? "DOCUMENTO"}{" "}
                        {leaf && ` / ${leaf.slugs.at(-1)?.slice(0, 3)}`}
                      </span>
                      <span>{preview ? "VISTA DE LECTURA" : "MARKDOWN"}</span>
                    </div>
                    {preview ? (
                      <article className="markdown document-preview">
                        <Markdown content={content} />
                      </article>
                    ) : (
                      <textarea
                        ref={editor}
                        className="manuscript"
                        aria-label="Editor del manuscrito"
                        value={content}
                        onChange={(e) => setContent(e.target.value)}
                        spellCheck
                        placeholder="Deja que aparezca la primera frase…"
                        disabled={!!busy}
                      />
                    )}
                  </div>
                ) : (
                  <div className="editor-empty">
                    <span className="paper-icon">
                      <FileText size={35} strokeWidth={1} />
                    </span>
                    <h2>La página está esperando.</h2>
                    <p>
                      Abre un documento de la estructura
                      <br />o crea el siguiente paso de tu obra.
                    </p>
                    <button
                      className="button"
                      disabled={!!busy}
                      onClick={() => newItem("node")}
                    >
                      <Plus size={15} />
                      Añadir {project.levels[0].label.toLowerCase()}
                    </button>
                    <div className="editor-tip">
                      <Command size={14} /> Ctrl+K para encontrar cualquier
                      documento
                    </div>
                  </div>
                )}
                <footer className="editor-footer">
                  <span>
                    {number(wordCount)} palabras <span>·</span>{" "}
                    {Math.max(1, Math.ceil(wordCount / 220))} min de lectura
                  </span>
                  <span>
                    {dirty
                      ? "Borrador local"
                      : document
                        ? "Guardado"
                        : "Sin documento"}
                    <span>·</span> UTF-8
                  </span>
                </footer>
              </section>

              <aside className="chat-panel">
                <div className="chat-heading">
                  <div>
                    <span className="assistant-icon">
                      <Sparkles size={18} />
                    </span>
                    <span>
                      Asistente editorial
                      <small>Una segunda mirada a tu obra</small>
                    </span>
                  </div>
                  <span className="live-dot" />
                </div>
                <div className="context-chip">
                  <FileText size={13} />
                  <span>{document ? document.title : project.title}</span>
                  <span>Contexto</span>
                </div>
                <div className="chat-scroll">
                  {chat.messages.length === 0 && (
                    <div className="chat-welcome">
                      <span className="chat-spark">
                        <Sparkles size={25} strokeWidth={1.3} />
                      </span>
                      <h2>
                        Hagamos que tu
                        <br />
                        historia avance.
                      </h2>
                      <p>
                        Puedo ayudarte a encontrar una voz,
                        <br />
                        desatar una idea o revisar ese párrafo
                        <br />
                        que todavía no termina de encajar.
                      </p>
                      <span className="section-label">POR DÓNDE EMPEZAMOS</span>
                      {[
                        {
                          icon: WandSparkles,
                          text: "Explorar una idea",
                          prompt:
                            "Ayúdame a explorar una idea para esta obra. Hazme una pregunta concreta para empezar.",
                        },
                        {
                          icon: Pencil,
                          text: "Revisar el texto",
                          prompt:
                            "Revisa el documento del contexto. Señala tres mejoras concretas de estilo y claridad, sin reescribir todavía.",
                        },
                        {
                          icon: BookOpen,
                          text: "Construir el universo",
                          prompt:
                            "Ayúdame a desarrollar el universo o los conceptos de esta obra. Identifica qué información falta y propone un siguiente paso.",
                        },
                      ].map((s) => (
                        <button
                          className="suggestion"
                          key={s.text}
                          disabled={!!busy}
                          onClick={() => void send(undefined, s.prompt)}
                        >
                          <s.icon size={16} />
                          <span>{s.text}</span>
                          <ChevronRight size={14} />
                        </button>
                      ))}
                    </div>
                  )}
                  {chat.messages
                    .filter((m) => ["user", "assistant"].includes(m.role))
                    .map((m, i) => (
                      <div key={i} className={`chat-message ${m.role}`}>
                        <div className="message-author">
                          {m.role === "assistant" ? (
                            <>
                              <Sparkles size={13} />
                              MORGENSTERN
                            </>
                          ) : (
                            "TÚ"
                          )}
                        </div>
                        <div className="markdown">
                          <Markdown content={m.content} />
                        </div>
                        {m.role === "assistant" && document && (
                          <button
                            className="insert-suggestion"
                            disabled={!!busy}
                            onClick={() => applySuggestion(m.content)}
                          >
                            <Plus size={13} />
                            Insertar en el borrador
                          </button>
                        )}
                      </div>
                    ))}
                  {busy === "El asistente está escribiendo" && (
                    <div className="thinking">
                      <LoaderCircle className="spin" size={14} />
                      Buscando las palabras…
                    </div>
                  )}
                  <div ref={chatEnd} />
                </div>
                <form className="composer" onSubmit={(e) => void send(e)}>
                  <textarea
                    maxLength={32000}
                    aria-label="Mensaje al asistente"
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                    placeholder="Conversa sobre tu obra…"
                    disabled={!!busy}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        void send();
                      }
                    }}
                    rows={3}
                  />
                  <div className="composer-footer">
                    <span>
                      <Sparkles size={12} />
                      {workspace.settings.provider === "mock"
                        ? "Modo de prueba · mock"
                        : workspace.settings.model ||
                          workspace.settings.provider}
                    </span>
                    <button
                      type="submit"
                      className="send-button"
                      aria-label="Enviar mensaje"
                      disabled={!message.trim() || !!busy}
                    >
                      <ArrowUp size={18} />
                    </button>
                  </div>
                </form>
                <p className="chat-disclaimer">
                  Tu voz siempre tiene la última palabra.
                </p>
              </aside>
            </div>
          )}
        <footer className="statusbar">
          <span>
            <span className="live-dot" />
            Motor local {workspace?.version ?? ""}
          </span>
          <span>
            {settings.provider === "mock"
              ? "Modo de prueba"
              : settings.provider}
            <span>·</span>
            {project?.schemaLabel ?? "Listo para crear"}
          </span>
          <button onClick={() => setSearch("")}>
            <Search size={11} />
            Buscar <kbd>Ctrl K</kbd>
          </button>
        </footer>
      </main>

      {connectOpen && (
        <Modal
          title="Conectar tu factoría"
          onClose={() => {
            if (!busy) setConnectOpen(false);
          }}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void run("Conectando el motor", async () => {
                await configureRuntime(engineRoot, enginePython);
                const next = await engine<Workspace>("workspace");
                setWorkspace(next);
                setSettings(next.settings);
                setProject(null);
                setDocument(null);
                setContent("");
                setChat({ messages: [] });
                setConnectOpen(false);
                setNotice(
                  "Factoría conectada. Tus obras ya están disponibles.",
                );
              });
            }}
          >
            <p className="modal-description">
              Usa el Python del entorno donde has instalado MORGENSTERN. La
              aplicación inicia el motor solo al realizar una operación.
            </p>
            <label>
              Carpeta del espacio de trabajo
              <input
                required
                value={engineRoot}
                onChange={(e) => setEngineRoot(e.target.value)}
                placeholder="/home/usuario/morgenstern o C:\MORGENSTERN"
              />
            </label>
            <label>
              Ruta absoluta al ejecutable Python
              <input
                required
                value={enginePython}
                onChange={(e) => setEnginePython(e.target.value)}
                placeholder=".venv/bin/python o .venv\Scripts\python.exe (ruta completa)"
              />
            </label>
            <p className="hint">
              Instala primero el motor con setup.sh en Linux o setup.ps1 en
              Windows. La configuración se conserva para la siguiente sesión.
            </p>
            <div className="modal-actions">
              <button
                type="button"
                className="button"
                disabled={!!busy}
                onClick={() => setConnectOpen(false)}
              >
                Cancelar
              </button>
              <button className="button primary" disabled={!!busy}>
                Conectar
              </button>
            </div>
          </form>
        </Modal>
      )}
      {modal && (
        <Modal
          title={
            modal.type === "work"
              ? "Una nueva obra"
              : modal.type === "character"
                ? "Un nuevo personaje"
                : `Añadir ${project?.levels[modal.slugs.length]?.label.toLowerCase() ?? "nivel"}`
          }
          onClose={() => {
            if (!busy) setModal(null);
          }}
        >
          <form onSubmit={(e) => void create(e)}>
            <p className="modal-description">
              {modal.type === "work"
                ? "Dale un nombre a la idea. La estructura se adaptará al tipo de obra que elijas."
                : "Se creará la estructura y sus documentos con las plantillas de tu obra."}
            </p>
            <label>
              {modal.type === "character" ? "Nombre" : "Título"}
              <input
                autoFocus
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
                maxLength={100}
                placeholder={
                  modal.type === "work"
                    ? "El comienzo de algo"
                    : "Un nuevo comienzo"
                }
              />
            </label>
            {modal.type === "work" && (
              <label>
                Tipo de obra
                <select
                  value={schema}
                  onChange={(e) => setSchema(e.target.value)}
                >
                  {workspace?.schemas.map((s) => (
                    <option key={s.slug} value={s.slug}>
                      {s.label}
                    </option>
                  ))}
                </select>
                <small>
                  {
                    workspace?.schemas.find((s) => s.slug === schema)
                      ?.description
                  }
                </small>
              </label>
            )}
            <div className="creation-preview">
              <FolderOpen size={18} />
              <div>
                <strong>{title || "Tu nueva creación"}</strong>
                <small>
                  {modal.type === "work"
                    ? workspace?.schemas.find((s) => s.slug === schema)?.label
                    : project?.title}{" "}
                  · Archivos locales con plantillas
                </small>
              </div>
            </div>
            <div className="modal-actions">
              <button
                className="button"
                type="button"
                onClick={() => setModal(null)}
                disabled={!!busy}
              >
                Cancelar
              </button>
              <button
                className="button primary"
                type="submit"
                disabled={!!busy || !title.trim()}
              >
                {busy ? (
                  <LoaderCircle size={16} className="spin" />
                ) : (
                  <Plus size={16} />
                )}
                Crear{" "}
                {modal.type === "work"
                  ? "obra"
                  : modal.type === "character"
                    ? "personaje"
                    : "nivel"}
              </button>
            </div>
          </form>
        </Modal>
      )}
      {search !== null && (
        <Modal title="Buscar en tu obra" onClose={() => setSearch(null)}>
          <div className="search-input">
            <Search size={18} />
            <input
              autoFocus
              aria-label="Buscar documentos"
              placeholder="Título, personaje, referencia…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <div className="search-results">
            {project ? (
              filteredDocs.map((d) => (
                <button
                  key={d.path}
                  disabled={!!busy}
                  onClick={() => {
                    setSearch(null);
                    void loadDocument(d.path);
                  }}
                >
                  <FileText size={16} />
                  <span>
                    {d.title}
                    <small>{d.path}</small>
                  </span>
                  <ChevronRight size={14} />
                </button>
              ))
            ) : (
              <p>Abre una obra para buscar en sus documentos.</p>
            )}
            {project && filteredDocs.length === 0 && (
              <p>No hay documentos que coincidan.</p>
            )}
          </div>
        </Modal>
      )}
    </div>
  );
}
