import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  ArrowUp,
  ArrowRight,
  Bookmark,
  LogOut,
  ListTree,
  Menu,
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
import {
  configureRuntime,
  downloadAccountEpub,
  engine,
  nativeDesktop,
} from "./api";
import FactoryView from "./FactoryView";
import { CharacterAppearances, CharacterDirectory, characterFolder } from "./Characters";
import EditorialReview from "./EditorialReview";
import { WorkOutline } from "./WorkOutline";
import {
  accountStoragePrefix,
  countWords,
  discardStoredDraft,
  draftKey,
  flattenNodes,
  insertText,
  manuscriptSlot,
  readDraft,
  type StoredDraft,
} from "./editor";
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
  outline: "Obra",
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

interface StudioProps {
  account?: { id: string; email: string };
  onSignOut?: () => void;
  chatEnabled?: boolean;
}

export default function App(props: StudioProps) {
  return <Studio key={props.account?.id ?? "desktop"} {...props} />;
}

function Studio({ account, onSignOut, chatEnabled = true }: StudioProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [libraryFilter, setLibraryFilter] = useState("");
  const [resume, setResume] = useState<{
    project: string;
    path: string;
    title: string;
  } | null>(null);
  const legacyStorage = account ? sessionStorage : localStorage;
  const storage = localStorage;
  const [draftOwner] = useState(() =>
    crypto.getRandomValues(new Uint32Array(4)).join("-"),
  );
  const recoveredDraft = useRef<StoredDraft | undefined>(undefined);
  const storageScope = account
    ? accountStoragePrefix(account.id)
    : "morgenstern:";
  const smallScreen = () => window.matchMedia("(max-width: 800px)").matches;

  const [connectOpen, setConnectOpen] = useState(false);
  const [engineRoot, setEngineRoot] = useState("");
  const [enginePython, setEnginePython] = useState("");
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [view, setView] = useState<View>("works");
  const [outlinePath, setOutlinePath] = useState<string[]>([]);
  const [document, setDocument] = useState<Document | null>(null);
  const [content, setContent] = useState("");
  const [conflictDraft, setConflictDraft] = useState<{
    path: string;
    content: string;
  } | null>(null);
  const [chat, setChat] = useState<Chat>({ messages: [] });
  const [message, setMessage] = useState("");
  const [conflict, setConflict] = useState<{
    latest: Document;
    draft: string;
  } | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState<string | null>(null);
  const [preview, setPreview] = useState(false);
  const [focus, setFocus] = useState(false);
  const [showChat, setShowChat] = useState(() => chatEnabled && !smallScreen());
  const [showTree, setShowTree] = useState(
    () => !window.matchMedia("(max-width: 800px)").matches,
  );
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
  const historyRequest = useRef(0);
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

  const historical = !!(
    document?.versions[0] &&
    document.versions[0] !== document.path &&
    /(?:^|\/)(?:borrador|texto(?:_v\d+)?)\.md$/u.test(document.path)
  );

  useEffect(() => {
    engine<Workspace>("workspace")
      .then((data) => {
        setWorkspace(data);
        setSettings(data.settings);
      })
      .catch((e) => setError(String(e.message)));
  }, []);
  useEffect(() => {
    if (!workspace) return;
    try {
      const saved = JSON.parse(
        storage.getItem(storageScope + "resume:" + workspace.root) ?? "null",
      );
      if (
        saved &&
        typeof saved.project === "string" &&
        typeof saved.path === "string" &&
        manuscriptSlot(saved.path) !== saved.path &&
        typeof saved.title === "string"
      )
        setResume(saved);
    } catch {
      /* Una posición de lectura obsoleta no interrumpe el editor. */
    }
  }, [storage, storageScope, workspace?.root]);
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
    const key = ownDraftKey(workspace.root, project.slug, document.path);
    try {
      if (dirty && !(
        recoveredDraft.current?.content === content &&
        recoveredDraft.current?.revision === document.revision &&
        recoveredDraft.current.storage.getItem(recoveredDraft.current.key) === recoveredDraft.current.raw
      ))
        storage.setItem(
          key,
          JSON.stringify({ content, revision: document.revision, updated: Date.now() }),
        );
      else if (!dirty && conflictDraft?.path !== document.path) storage.removeItem(key);
    } catch {
      setError(
        "No se pudo respaldar el borrador local. Guarda una versión para conservarlo.",
      );
    }
  }, [
    account?.id,
    content,
    dirty,
    document,
    project,
    workspace,
    conflictDraft,
    storage,
  ]);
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
        setMenuOpen(false);
        if (smallScreen()) setShowTree(false);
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
  function ownDraftKey(root: string, slug: string, path: string) {
    return `${draftKey(root, slug, manuscriptSlot(path), account?.id)}:${draftOwner}`;
  }

  function findDocumentDraft(root: string, slug: string, doc: Document) {
    const slot = manuscriptSlot(doc.path);
    const prefix = `${draftKey(root, slug, slot, account?.id)}:`;
    const legacyPaths = slot === doc.path ? [doc.path] : [
      doc.path, ...doc.versions, `${slot}borrador.md`, `${slot}texto.md`,
    ];
    return readDraft(storage, legacyStorage, prefix,
      legacyPaths.map((old) => draftKey(root, slug, old, account?.id)),
      ownDraftKey(root, slug, doc.path));
  }

  function clearDraft(root: string, slug: string, path: string) {
    try {
      storage.removeItem(ownDraftKey(root, slug, path));
      discardStoredDraft(recoveredDraft.current);
      recoveredDraft.current = undefined;
    } catch {
      setNotice("El navegador no pudo eliminar la copia local del borrador.");
    }
  }
  async function refreshWorks() {
    const data = await engine<Workspace>("workspace");
    setWorkspace(data);
  }
  function navigate(next: View) {
    setMenuOpen(false);
    setFocus(false);
    setView(next);
    if (smallScreen()) {
      setShowTree(next === "lore" || next === "characters");
      setShowChat(false);
    }
  }

  function rememberPosition(selected: Project, doc: Document) {
    if (!workspace || manuscriptSlot(doc.path) === doc.path) return;
    const position = {
      project: selected.slug,
      path: doc.path,
      title: doc.title,
    };
    setResume(position);
    try {
      storage.setItem(
        storageScope + "resume:" + workspace.root,
        JSON.stringify(position),
      );
    } catch {
      /* La lectura puede continuar si el navegador bloquea el almacenamiento. */
    }
  }

  async function openWork(work: Work, destination?: "outline" | "studio") {
    if (operation.current || !canLeave()) return;
    await run("Abriendo obra", async () => {
      const next = await engine<Project>("project", { project: work.slug });
      setProject(next);
      setDocument(null);
      setContent("");
      setConflictDraft(null);
      setChat({ messages: [] });
      ++historyRequest.current;
      setMessage("");
      setOutlinePath([]);
      const nextView = destination ?? (smallScreen() ? "outline" : "studio");
      navigate(nextView);
      if (nextView === "outline") return;
      const nodes = flattenNodes(next.nodes);
      const last = resume?.project === next.slug
        ? nodes.find((node) => node.document &&
            manuscriptSlot(node.document) === manuscriptSlot(resume.path))?.document
          ?? next.documents.find((item) => item.path === resume.path)?.path
        : null;
      const first = nodes.find(
        (node) => node.leaf && node.document,
      );
      const path = last ?? first?.document;
      if (path) {
        await readDocument(next, path);
      } else if (chatEnabled) {
        setChat(await engine<Chat>("history", { project: work.slug }));
      }
    });
  }

  async function loadDocument(path: string, next?: View) {
    if (!project || operation.current || !canLeave()) return;
    await run("Abriendo documento", async () => {
      await readDocument(project, path);
      if (next) {
        navigate(next);
        if (smallScreen()) setShowTree(false);
      }
    });
  }

  function openOutline() {
    setOutlinePath(leaf?.slugs.slice(0, -1) ?? []);
    navigate("outline");
  }

  function openOutlineChapter(path: string) {
    if (document?.path === path) navigate("studio");
    else void loadDocument(path, "studio");
  }

  async function readDocument(selected: Project, path: string) {
    const doc = await engine<Document>("read", {
      project: selected.slug,
      path,
    });
    let draft = doc.content;
    let hasConflict = false;
    setConflictDraft(null);
    recoveredDraft.current = undefined;
    if (workspace && (!doc.versions[0] || doc.versions[0] === doc.path || manuscriptSlot(doc.path) === doc.path)) {
      try {
        const saved = findDocumentDraft(workspace.root, selected.slug, doc);
        if (saved && saved.content !== doc.content) {
          recoveredDraft.current = saved;
          if (saved.revision === doc.revision) {
            draft = saved.content;
            setNotice("Borrador local recuperado.");
          } else {
            hasConflict = true;
            setConflictDraft({ path: doc.path, content: saved.content });
            setNotice(
              "Hay un borrador local de una revisión anterior. Puedes recuperarlo para compararlo con el archivo actual.",
            );
          }
        }
      } catch {
        setNotice("El navegador no pudo consultar los borradores locales.");
      }
    }
    const node = flattenNodes(selected.nodes).find(
      (n) =>
        n.leaf &&
        path.startsWith(
          n.document?.slice(0, n.document.lastIndexOf("/") + 1) || "!",
        ),
    );
    const historyVersion = ++historyRequest.current;
    setDocument(doc);
    setContent(draft);
    setChat({ messages: [] });
    setMessage("");
    setShowVersions(false);
    rememberPosition(selected, doc);
    if (smallScreen()) setShowTree(false);
    if (chatEnabled) {
      void engine<Chat>("history", { project: selected.slug, slugs: node?.slugs ?? [] })
        .then((history) => {
          if (historyRequest.current === historyVersion) setChat(history);
        })
        .catch(() => {
          if (historyRequest.current === historyVersion) {
            setNotice("No se pudo abrir el historial del asistente.");
          }
        });
    }
    return { draft, hasConflict };
  }

  async function annotateCharacter(path: string, note: string) {
    if (!project || operation.current || (document?.path !== path && !canLeave())) return;
    await run("Preparando nota de evolución", async () => {
      const target = document?.path === path
        ? { draft: content, hasConflict: conflictDraft?.path === path }
        : await readDocument(project, path);
      if (target.hasConflict) {
        setNotice("Revisa el borrador de Evolución antes de añadir la nota.");
        return;
      }
      if (target.draft.includes(note)) {
        setNotice("Esta referencia ya está en Evolución.");
        return;
      }
      const separator = /\n\n$/.test(target.draft) ? "" : target.draft.endsWith("\n") ? "\n" : "\n\n";
      setContent(`${target.draft}${separator}${note}\n`);
      setPreview(false);
      setNotice("Nota preparada en Evolución. Puedes editarla antes de guardar.");
    });
  }

  function signOut() {
    if (!onSignOut || busy) return;
    const hasPendingDrafts =
      account &&
      [storage, legacyStorage].some((store) => Object.keys(store).some((key) =>
        key.startsWith(storageScope + "draft:"),
      ));
    if (
      (dirty || hasPendingDrafts) &&
      !window.confirm(
        "Hay borradores sin guardar en este navegador. ¿Cerrar sesión y descartarlos?",
      )
    )
      return;
    onSignOut();
  }

  async function restoreHistorical() {
    if (!historical || !document || !workspace || !project) return;
    await run("Comparando versiones", async () => {
      const latest = await engine<Document>("read", {
        project: project.slug, path: document.versions[0],
      });
      const draft = findDocumentDraft(workspace.root, project.slug, latest);
      if (draft && draft.content !== latest.content) {
        setNotice("Abre la última versión y resuelve el borrador pendiente antes de restaurar.");
        return;
      }
      setConflict({ latest, draft: document.content });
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
    if (!project || !document || !dirty || historical || operation.current) return;
    const source = document;
    const selected = project;
    await run("Guardando versión", async () => {
      let saved: Document;
      try {
        saved = await engine<Document>("save", {
          project: selected.slug,
          path: source.path,
          content,
          revision: source.revision,
          latest: source.versions[0] ?? null,
        });
      } catch (e) {
        const detail = e instanceof Error ? e.message : "";
        if (!/cambió fuera del editor|versión más reciente/i.test(detail))
          throw e;
        const current = await engine<Document>("read", {
          project: selected.slug,
          path: source.path,
        });
        const newestPath =
          /(?:^|\/)(?:borrador|texto(?:_v\d+)?)\.md$/u.test(current.path) &&
          current.versions[0];
        const latest =
          newestPath && newestPath !== current.path
            ? await engine<Document>("read", {
                project: selected.slug,
                path: newestPath,
              })
            : current;
        setConflict({ latest, draft: content });
        return;
      }
      if (workspace) clearDraft(workspace.root, selected.slug, source.path);
      setDocument(saved);
      setContent(saved.content);
      rememberPosition(selected, saved);
      setProject(await engine<Project>("project", { project: selected.slug }));
      await refreshWorks();
      setNotice(
        account
          ? "Versión guardada en tu cuenta."
          : "Versión guardada en tu equipo.",
      );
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
        setOutlinePath([]);
        navigate(smallScreen() ? "outline" : "studio");
        setConflictDraft(null);
        setShowVersions(false);
        setMessage("");
      } else if (project) {
        const created = await engine<{ path: string }>(
          modal.type === "node" ? "create_node" : "create_character",
          { project: project.slug, title, slugs: modal.slugs },
        );
        const updated = await engine<Project>("project", {
          project: project.slug,
        });
        setProject(updated);
        if (modal.type === "node") {
          const leaf = flattenNodes(updated.nodes).find((n) =>
            n.document?.startsWith(created.path + "/"),
          );
          if (leaf?.document && !dirty && view !== "outline")
            await readDocument(updated, leaf.document);
          else if (smallScreen()) setShowTree(false);
        } else if (!dirty) {
          await readDocument(updated, `${created.path}/ficha.md`);
          setView("characters");
        }
        await refreshWorks();
      }
      setModal(null);
      setTitle("");
      setNotice(
        modal.type === "work"
          ? "Obra creada."
          : modal.type === "character"
            ? "Personaje creado."
            : "Sección creada.",
      );
    });
  }
  function newItem(type: "work" | "node" | "character", slugs: string[] = []) {
    if (type === "work" && !canLeave()) return;
    setTitle("");
    setModal({ type, slugs });
  }
  async function send(e?: FormEvent, prompt?: string) {
    e?.preventDefault();
    if (!chatEnabled || !project || (!prompt && !message.trim())) return;
    const text = prompt ?? message;
    const sent = await run("El asistente está escribiendo", async () => {
      ++historyRequest.current;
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
    if (!document || busy || historical) return;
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
      if (account) {
        await downloadAccountEpub(project.slug);
        setNotice("Tu EPUB está listo. La descarga ha comenzado.");
        return;
      }
      const result = await engine<{
        epub: { ruta?: string; archivo?: string };
      }>("export", { project: project.slug });
      setNotice(
        `EPUB guardado en ${result.epub.ruta ?? result.epub.archivo ?? "la carpeta de distribución de tu obra"}`,
      );
    });
  }
  const filteredDocs =
    project?.documents.filter(
      (d) =>
        d.title.toLowerCase().includes((search ?? "").toLowerCase()) ||
        d.path.toLowerCase().includes((search ?? "").toLowerCase()),
    ) ?? [];
  const visibleWorks =
    workspace?.projects.filter((work) =>
      (work.title + " " + work.schemaLabel)
        .toLocaleLowerCase("es")
        .includes(libraryFilter.trim().toLocaleLowerCase("es")),
    ) ?? [];
  const nodes = project ? flattenNodes(project.nodes) : [];
  const resumeChapter = project?.slug === resume?.project && resume?.path
    ? nodes.find(
        (node) => node.leaf && node.document &&
          manuscriptSlot(node.document) === manuscriptSlot(resume.path),
      )
    : undefined;
  const unfinished = nodes.find((node) => !node.leaf && !node.children.length);
  const firstSection =
    project?.levels[unfinished?.slugs.length ?? 0]?.label.toLocaleLowerCase(
      "es",
    );
  const recentlyOpened = workspace?.projects.find(
    (work) => work.slug === resume?.project,
  );
  const onCharacterDocument = project?.documents.some(
    (entry) => entry.group === "characters" && entry.path === document?.path,
  );
  const openCharacter = view === "characters" ? characterFolder(document?.path) : undefined;
  const evolutionDocument = openCharacter && project?.documents.find(
    (entry) => entry.path === `personajes/${openCharacter}/evolucion.md`,
  );

  return (
    <div className={`app ${focus ? "focus-mode" : ""}`}>
      <aside className="sidebar" aria-label="Navegación del estudio">
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            navigate(project ? "studio" : "works");
          }}
        >
          <span className="brand-mark">
            M<span>✦</span>
          </span>
          <span>
            MORGENSTERN<small>Estudio de escritura</small>
          </span>
        </a>
        <button
          aria-label="Abrir biblioteca de obras"
          className="workspace-switch"
          onClick={() => navigate("works")}
        >
          <span className="workspace-avatar">
            {account?.email.charAt(0).toUpperCase() ?? "M"}
          </span>
          <span>
            {account ? "Mi cuenta" : "Mi biblioteca"}
            <small>{account?.email ?? "En este equipo"}</small>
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
          {navItems
            .filter((item) => !account || item.view !== "factory")
            .map(({ view: item, icon: Icon, label }) => (
              <button
                key={item}
                aria-label={label}
                title={label}
                className={`nav-item ${view === item ? "active" : ""}`}
                onClick={() => navigate(item)}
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
        </div>
        <div className="sidebar-bottom">
          <div className="local-badge">
            <span className="live-dot" />
            <span>
              {account ? "Cuenta conectada" : "Espacio local"}
              <small>{account?.email ?? "Guardado en este equipo"}</small>
            </span>
          </div>
          {account ? (
            <button
              className="nav-item"
              aria-label="Cerrar sesión"
              onClick={signOut}
              disabled={!!busy}
            >
              <LogOut size={18} />
              <span>Cerrar sesión</span>
            </button>
          ) : (
            <button
              aria-label="Configuración"
              className={`nav-item ${view === "settings" ? "active" : ""}`}
              onClick={() => setView("settings")}
            >
              <Settings2 size={18} />
              <span>Configuración</span>
            </button>
          )}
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
          <button
            className="mobile-menu-button icon-button"
            onClick={() => setMenuOpen(true)}
            aria-label="Abrir menú de navegación"
          >
            <Menu size={21} />
          </button>
          <div className="breadcrumb">
            <span>{viewNames[view]}</span>
            {project && view !== "works" && view !== "settings" && (
              <>
                <ChevronRight size={14} />
                {view === "outline" ? (
                  <strong>{project.title}</strong>
                ) : (
                  <button
                    className="breadcrumb-work"
                    onClick={openOutline}
                    title="Abrir estructura de la obra"
                    aria-label={`Abrir estructura de ${project.title}`}
                  >
                    <strong>{project.title}</strong>
                  </button>
                )}
              </>
            )}
          </div>
          <div className="topbar-actions">
            <span className="saved-indicator">
              <span className={dirty ? "unsaved-dot" : "live-dot"} />
              {busy ||
                (dirty
                  ? "Cambios sin guardar"
                  : document
                    ? "Versión guardada"
                    : "Estudio disponible")}
            </span>
            <IconButton
              label={theme === "light" ? "Tema oscuro" : "Tema claro"}
              onClick={() => setTheme(theme === "light" ? "dark" : "light")}
            >
              {theme === "light" ? <Moon size={17} /> : <Sun size={17} />}
            </IconButton>
            {project && view !== "works" && view !== "settings" && (
              <button
                className="button small export-book-action"
                aria-label={account ? "Descargar EPUB" : "Exportar"}
                disabled={!!busy}
                onClick={() => void exportBook()}
              >
                <Download size={15} />
                {account ? (
                  <>
                    <span className="full-epub-label">Descargar EPUB</span>
                    <span className="mobile-epub-label" aria-hidden="true">EPUB</span>
                  </>
                ) : "Exportar"}
              </button>
            )}
          </div>
        </header>
        {conflict && project && workspace && (
          <Modal
            title="Hay una versión más reciente"
            onClose={() => setConflict(null)}
          >
            <p className="modal-description">
              La obra cambió desde que abriste este documento. Compara ambos
              textos antes de continuar.
            </p>
            <div className="revision-compare">
              <section>
                <h3>Versión guardada</h3>
                <pre>{conflict.latest.content}</pre>
              </section>
              <section>
                <h3>Tu borrador</h3>
                <pre>{conflict.draft}</pre>
              </section>
            </div>
            <div className="modal-actions">
              {(["saved", "draft"] as const).map((choice) => (
                <button
                  key={choice}
                  className={choice === "draft" ? "button primary" : "button"}
                  onClick={() => {
                    if (document) clearDraft(workspace.root, project.slug, document.path);
                    setDocument(conflict.latest);
                    setContent(
                      choice === "draft"
                        ? conflict.draft
                        : conflict.latest.content,
                    );
                    rememberPosition(project, conflict.latest);
                    setNotice(
                      choice === "draft"
                        ? "Tu borrador está listo para editar. Guarda para crear una versión."
                        : "Versión guardada abierta.",
                    );
                    setConflict(null);
                  }}
                >
                  {choice === "draft"
                    ? "Seguir con mi borrador"
                    : "Usar versión guardada"}
                </button>
              ))}
            </div>
          </Modal>
        )}
        {menuOpen && (
          <Modal title="Navegación" onClose={() => setMenuOpen(false)}>
            <nav className="mobile-navigation">
              {navItems
                .filter((item) => !account || item.view !== "factory")
                .map(({ view: item, icon: Icon, label }) => (
                  <button
                    key={item}
                    onClick={() => navigate(item)}
                    aria-current={view === item ? "page" : undefined}
                  >
                    <Icon size={19} />
                    {label}
                  </button>
                ))}
              <button
                onClick={() => {
                  setMenuOpen(false);
                  setSearch("");
                }}
              >
                <Search size={19} />
                Buscar en la obra
              </button>
              {account ? (
                <>
                  <p>{account.email}</p>
                  <button onClick={signOut} disabled={!!busy}>
                    <LogOut size={19} />
                    Cerrar sesión
                  </button>
                </>
              ) : (
                <button onClick={() => navigate("settings")}>
                  <Settings2 size={19} />
                  Configuración
                </button>
              )}
            </nav>
          </Modal>
        )}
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
                  if (!document || document.path !== conflictDraft.path) return;
                  setConflict({ latest: document, draft: conflictDraft.content });
                  setConflictDraft(null);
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
                <h1>Biblioteca</h1>
                <p>
                  {account
                    ? "Tus manuscritos y sus versiones, disponibles al iniciar sesión."
                    : "Tus manuscritos y sus versiones, guardados en este equipo."}
                </p>
              </div>
              {workspace.projects.length > 0 && (
                <button
                  className="button primary"
                  disabled={!!busy}
                  onClick={() => newItem("work")}
                >
                  <Plus size={17} />
                  Nueva obra
                </button>
              )}
            </div>
            {workspace.projects.length === 0 ? (
              <div className="shelf-empty">
                <div className="folio-art" aria-hidden="true">
                  <i />
                  <i />
                  <div>
                    <Bookmark size={28} strokeWidth={1} />
                    <span />
                  </div>
                </div>
                <div className="shelf-empty-copy">
                  <h2>Tu primera obra</h2>
                  <p>
                    Elige un título y un formato. Podrás organizar el manuscrito
                    por capítulos, guardar versiones y volver al punto donde lo
                    dejaste.
                  </p>
                  <button
                    className="button primary"
                    onClick={() => newItem("work")}
                    disabled={!!busy}
                  >
                    Crear mi primera obra <ArrowRight size={16} />
                  </button>
                </div>
              </div>
            ) : (
              <>
                {recentlyOpened && resume && (
                  <button
                    className="resume-work"
                    disabled={!!busy}
                    onClick={() => void openWork(recentlyOpened, "studio")}
                  >
                    <span className="resume-mark">
                      <Bookmark size={22} strokeWidth={1.5} />
                    </span>
                    <span>
                      <small>Continuar escribiendo</small>
                      <strong>{recentlyOpened.title}</strong>
                      <span>{resume.title}</span>
                    </span>
                    <ArrowRight size={19} />
                  </button>
                )}
                <div className="library-stats">
                  <span>
                    <strong>{workspace.projects.length}</strong> obras
                  </span>
                  <span>
                    <strong>
                      {number(
                        workspace.projects.reduce((s, w) => s + w.words, 0),
                      )}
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
                {workspace.projects.length > 1 && (
                  <label className="filter-library">
                    <Search size={17} />
                    <input
                      type="search"
                      aria-label="Filtrar obras"
                      placeholder="Buscar por título o formato"
                      value={libraryFilter}
                      onChange={(e) => setLibraryFilter(e.target.value)}
                    />
                  </label>
                )}
                {!visibleWorks.length && (
                  <p className="library-no-results">
                    Ninguna obra coincide con «{libraryFilter}».
                  </p>
                )}
                <div className="work-grid">
                  {visibleWorks.map((work) => (
                    <button
                      className="work-card"
                      key={work.slug}
                      onClick={() => void openWork(work)}
                      disabled={!!busy}
                    >
                      <div
                        className={`book-cover color-${workspace.projects.indexOf(work) % 4}`}
                        aria-hidden="true"
                      >
                        <Feather size={26} strokeWidth={1.25} />
                        <strong>{work.title}</strong>
                        <small>{work.schemaLabel}</small>
                        <div className="cover-orbit" />
                      </div>
                      <div className="work-card-info">
                        <h2>{work.title}</h2>
                        <p>
                          {number(work.words)} palabras <span>·</span>{" "}
                          {work.leaves} unidades
                          <span className="work-card-format"> · {work.schemaLabel}</span>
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
                </div>
              </>
            )}
          </section>
        )}

        {project && view === "outline" && (
          <WorkOutline
            project={project}
            scope={outlinePath}
            resume={resumeChapter}
            busy={!!busy}
            reviewsEnabled={account ? chatEnabled : !!workspace?.openai?.configured}
            onScope={setOutlinePath}
            onLibrary={() => navigate("works")}
            onChapter={openOutlineChapter}
            onCharacters={() => navigate("characters")}
            onLore={() => navigate("lore")}
            onCreate={(slugs) => newItem("node", slugs)}
          />
        )}

        {workspace && !account && view === "settings" && (
          <section className="settings-view">
            <h1>Configuración</h1>
            <p>
              Elige el proveedor del asistente y revisa el estado del motor de
              escritura.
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
                    onChange={(e) => {
                      const provider = e.target.value;
                      setSettings({
                        provider,
                        model:
                          provider === "openai"
                            ? (workspace.openai?.defaultModel ?? "")
                            : "",
                      });
                    }}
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
                    list={
                      settings.provider === "openai"
                        ? "openai-models"
                        : undefined
                    }
                    placeholder="Modelo predeterminado del proveedor"
                  />
                  {settings.provider === "openai" && workspace.openai && (
                    <datalist id="openai-models">
                      {workspace.openai.models.map((id) => (
                        <option key={id} value={id} />
                      ))}
                    </datalist>
                  )}
                </label>
                {settings.provider === "openai" && workspace.openai ? (
                  <p className="hint">
                    {workspace.openai.configured
                      ? "Clave API detectada en el motor."
                      : "Configura OPENAI_API_KEY en el entorno del motor para usar este proveedor."}{" "}
                    {workspace.openai.officialEndpoint
                      ? "Destino: API de OpenAI."
                      : "Destino: servidor personalizado."}
                  </p>
                ) : (
                  <p className="hint">
                    El modo de prueba permite explorar el chat. Para generar
                    texto selecciona un proveedor con credenciales configuradas
                    en el motor.
                  </p>
                )}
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
            <h1>
              {workspace.projects.length
                ? "Elige una obra"
                : "Abre tu mesa de escritura"}
            </h1>
            <p>
              {workspace.projects.length
                ? "Abre tu manuscrito desde la biblioteca para trabajar en sus capítulos."
                : "Crea una obra para organizar tus capítulos y empezar un borrador."}
            </p>
            <button
              className="button primary"
              disabled={!!busy}
              onClick={() => newItem("work")}
            >
              <Plus size={17} />
              {workspace.projects.length
                ? "Crear otra obra"
                : "Crear mi primera obra"}
            </button>
            {workspace.projects.length > 0 && (
              <button className="text-button" onClick={() => navigate("works")}>
                Abrir una obra existente <ChevronRight size={15} />
              </button>
            )}
          </section>
        )}

        {workspace && !account && project && view === "factory" && (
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
          !["works", "outline", "settings", "factory"].includes(view) && (
            <div
              className={`studio ${showChat && chatEnabled ? "" : "chat-hidden"} ${showTree ? "" : "tree-hidden"}`}
            >
              {showTree && (
                <button
                  tabIndex={-1}
                  className="index-backdrop"
                  aria-label="Cerrar índice de la obra"
                  onClick={() => setShowTree(false)}
                />
              )}
              <aside className="project-panel" aria-label="Índice de la obra">
                <div className="project-panel-heading">
                  <button
                    className="dismiss-index icon-button"
                    aria-label="Cerrar índice"
                    onClick={() => setShowTree(false)}
                  >
                    <X size={18} />
                  </button>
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
                  onClick={() => navigate("works")}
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
                {view === "characters" ? (
                  project.characters ? (
                    <CharacterDirectory
                      documents={project.documents}
                      active={document?.path}
                      disabled={!!busy}
                      onOpen={(path) => void loadDocument(path)}
                    />
                  ) : (
                    <p className="panel-empty">Este esquema no utiliza personajes.</p>
                  )
                ) : (
                  <div className="document-list">
                    {project.documents
                      .filter((d) =>
                        view === "studio"
                          ? !d.path.match(/texto_v|borrador\.md/) && d.group === "manuscript"
                          : d.group === "lore",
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

              {view === "characters" && !onCharacterDocument ? (
                <section className="editor-panel">
                  <div className="editor-empty">
                    <span className="paper-icon"><Users size={35} strokeWidth={1} /></span>
                    <h2>Personajes</h2>
                    {project.characters ? (
                      <>
                        <p>Abre una ficha para editarla y consultar sus apariciones.</p>
                        <button className="button" onClick={() => setShowTree(true)}>
                          <ListTree size={16} /> Abrir personajes
                        </button>
                      </>
                    ) : (
                      <p>Este esquema no utiliza personajes.</p>
                    )}
                  </div>
                </section>
              ) : (
              <section className="editor-panel">
                <div className="editor-tabs">
                  <div className="document-tab">
                    <FileText size={15} />
                    <span>{document?.title ?? project.title}</span>
                    {dirty && <span className="unsaved-dot" />}
                  </div>
                  <div className="editor-tab-actions">
                    <button
                      className="index-toggle"
                      aria-expanded={showTree}
                      onClick={() => setShowTree(!showTree)}
                    >
                      <ListTree size={17} /> Índice
                    </button>
                    {chatEnabled && (
                      <IconButton
                        label={
                          showChat ? "Ocultar asistente" : "Mostrar asistente"
                        }
                        onClick={() => setShowChat(!showChat)}
                        active={showChat}
                      >
                        <MessageSquare size={16} />
                      </IconButton>
                    )}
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
                    {!account && (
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
                    )}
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
                {openCharacter && (
                  <CharacterAppearances
                    key={`${project.slug}/${openCharacter}/${document?.revision}`}
                    project={project.slug}
                    character={openCharacter}
                    disabled={!!busy}
                    onOpen={(path) => void loadDocument(path, "studio")}
                    onAnnotate={evolutionDocument
                      ? (note) => void annotateCharacter(evolutionDocument.path, note)
                      : undefined}
                  />
                )}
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
                {historical && document && (
                  <div className="versions">
                    <strong>Versión anterior</strong>
                    <button disabled={!!busy} onClick={() => void loadDocument(document.versions[0])}>
                      Abrir última versión
                    </button>
                    <button disabled={!!busy} onClick={() => void restoreHistorical()}>
                      Recuperar como borrador
                    </button>
                  </div>
                )}
                {document && leaf && !historical && document.versions[0] === document.path &&
                 (account ? chatEnabled : workspace?.openai?.configured) && (
                  <EditorialReview project={project.slug} path={document.path} revision={document.revision}
                    slugs={leaf.slugs} dirty={dirty} busy={!!busy} />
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
                        readOnly={historical}
                        placeholder="Empieza a escribir…"
                        disabled={!!busy}
                      />
                    )}
                  </div>
                ) : (
                  <div className="editor-empty">
                    <span className="paper-icon">
                      <FileText size={35} strokeWidth={1} />
                    </span>
                    <h2>
                      {project.leaves
                        ? "Elige un documento"
                        : "Empieza el manuscrito"}
                    </h2>
                    <p>
                      {project.leaves
                        ? "Abre un capítulo en el índice de la obra."
                        : unfinished
                          ? `Añade la siguiente sección dentro de «${unfinished.title}».`
                          : `Organiza tu ${project.schemaLabel.toLowerCase()} empezando por su primera sección.`}
                    </p>
                    {project.leaves ? (
                      <button
                        className="button primary"
                        onClick={() => setShowTree(true)}
                      >
                        <ListTree size={16} />
                        Abrir índice
                      </button>
                    ) : (
                      <button
                        className="button primary"
                        disabled={!!busy}
                        onClick={() => newItem("node", unfinished?.slugs)}
                      >
                        <Plus size={16} />
                        Añadir {firstSection}
                      </button>
                    )}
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
                    {dirty && account ? " en este navegador" : ""}
                  </span>
                </footer>
              </section>
              )}

              {chatEnabled && (view !== "characters" || onCharacterDocument) && (
                <aside className="chat-panel" aria-label="Asistente editorial">
                  <div className="chat-heading">
                    <div>
                      <span className="assistant-icon">
                        <Sparkles size={18} />
                      </span>
                      <span>
                        Asistente editorial
                        <small>
                          {workspace.settings.model ||
                            workspace.settings.provider}
                        </small>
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
                        <h2>Trabaja el texto</h2>
                        <p>
                          Pide una lectura de tu borrador o explora una idea
                          para la siguiente escena.
                        </p>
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
                    Las sugerencias se añaden cuando eliges insertarlas.
                  </p>
                </aside>
              )}
            </div>
          )}
        <footer className="statusbar">
          <span>
            <span className="live-dot" />
            {account
              ? "Edición en cuenta"
              : `Motor local ${workspace?.version ?? ""}`}
          </span>
          <span>
            {account
              ? account.email
              : settings.provider === "mock"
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
                ? "Elige el formato que corresponde a tu proyecto. Cada formato organiza el manuscrito en sus propios niveles."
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
                    ? "Título de la obra"
                    : "Título de esta sección"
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
                <strong>{title || "Sin título"}</strong>
                <small>
                  {modal.type === "work"
                    ? workspace?.schemas.find((s) => s.slug === schema)?.label
                    : project?.title}{" "}
                  · {account ? "En tu cuenta" : "En este equipo"}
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
