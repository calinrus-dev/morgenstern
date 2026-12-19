import { useEffect, useRef } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Bookmark,
  ChevronRight,
  FileText,
  FolderOpen,
  Plus,
  Users,
} from "lucide-react";
import type { Project, WorkNode } from "./types";
import { EditorialOverview } from "./EditorialReview";
import "./work-outline.css";

interface WorkOutlineProps {
  project: Project;
  scope: string[];
  resume?: WorkNode;
  busy: boolean;
  reviewsEnabled: boolean;
  onScope: (slugs: string[]) => void;
  onLibrary: () => void;
  onChapter: (path: string) => void;
  onCharacters: () => void;
  onLore: () => void;
  onCreate: (slugs: string[]) => void;
}

export function WorkOutline({
  project,
  scope,
  resume,
  busy,
  reviewsEnabled,
  onScope,
  onLibrary,
  onChapter,
  onCharacters,
  onLore,
  onCreate,
}: WorkOutlineProps) {
  let rows = project.nodes;
  const ancestors: WorkNode[] = [];
  for (const slug of scope) {
    const node = rows.find((entry) => entry.slugs.at(-1) === slug);
    if (!node || node.leaf) break;
    ancestors.push(node);
    rows = node.children;
  }
  const current = ancestors.at(-1);
  const level = project.levels[ancestors.length]?.label.toLocaleLowerCase("es");
  const title = current?.title ?? project.title;
  const chapterPath = resume?.document;
  const heading = useRef<HTMLHeadingElement>(null);
  const page = useRef<HTMLElement>(null);
  const locationKey = current?.slugs.join("/") ?? project.slug;

  useEffect(() => {
    if (page.current) page.current.scrollTop = 0;
    heading.current?.focus({ preventScroll: true });
  }, [locationKey]);

  return (
    <section className="work-outline" aria-labelledby="work-outline-title" ref={page}>
      <nav className="work-outline-ancestors" aria-label="Ruta de la obra">
        <button type="button" onClick={onLibrary}>
          <ArrowLeft size={16} /> Biblioteca
        </button>
        {current && (
          <>
            <span>
              <ChevronRight size={14} aria-hidden="true" />
              <button type="button" onClick={() => onScope([])}>{project.title}</button>
            </span>
            {ancestors.slice(0, -1).map((ancestor) => (
              <span key={ancestor.slugs.join("/")}>
                <ChevronRight size={14} aria-hidden="true" />
                <button type="button" onClick={() => onScope(ancestor.slugs)}>
                  {ancestor.title}
                </button>
              </span>
            ))}
          </>
        )}
      </nav>
      <header className="work-outline-heading">
        <div>
          <p>{current?.kind ?? project.schemaLabel}</p>
          <h1 id="work-outline-title" tabIndex={-1} ref={heading}>{title}</h1>
        </div>
        {!current && (
          <p className="work-outline-progress">
            {project.produced} de {project.leaves} textos guardados
          </p>
        )}
      </header>
      {!current && (
        <div className="work-outline-links">
          {chapterPath && (
            <button
              className="work-outline-resume"
              type="button"
              disabled={busy}
              onClick={() => onChapter(chapterPath)}
            >
              <Bookmark size={18} />
              <span>Continuar escribiendo <small>{resume.title}</small></span>
              <ArrowRight size={15} />
            </button>
          )}
          {project.characters && (
            <button type="button" disabled={busy} onClick={onCharacters}>
              <Users size={18} /> Personajes <ChevronRight size={15} />
            </button>
          )}
          {project.documents.some(({ group }) => group === "lore") && (
            <button type="button" disabled={busy} onClick={onLore}>
              <BookOpen size={18} /> Universo <ChevronRight size={15} />
            </button>
          )}
        </div>
      )}
      {!current && reviewsEnabled && <EditorialOverview project={project.slug} />}
      <div className="work-outline-index-heading">
        <h2>{current ? "Contenido" : "Estructura"}</h2>
        {level && (
          <button
            className="button"
            type="button"
            disabled={busy}
            onClick={() => onCreate(current?.slugs ?? [])}
          >
            <Plus size={16} /> Añadir {level}
          </button>
        )}
      </div>
      {rows.length ? (
        <ul className="work-outline-rows">
          {rows.map((node) => (
            <li key={node.slugs.join("/")}>
              <button
                type="button"
                disabled={busy || (node.leaf && !node.document)}
                onClick={() => {
                  if (!node.leaf) onScope(node.slugs);
                  else if (node.document) onChapter(node.document);
                }}
              >
                <span className="work-outline-row-icon">
                  {node.leaf ? <FileText size={19} /> : <FolderOpen size={19} />}
                </span>
                <span className="work-outline-row-copy">
                  <strong>{node.title}</strong>
                  <small>{node.kind} · {nodeStatus(node)}</small>
                </span>
                <ChevronRight size={18} />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="work-outline-empty">Todavía no hay secciones.</p>
      )}
    </section>
  );
}

function nodeStatus(node: WorkNode) {
  if (node.leaf) return node.produced ? "Texto guardado" : "Borrador";
  const total = node.children.length;
  return total === 1 ? "1 sección" : `${total} secciones`;
}
