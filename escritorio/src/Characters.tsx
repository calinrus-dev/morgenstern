import { useId, useState } from "react";
import { BookOpen, ChevronDown, ChevronRight, FileText, UserRound } from "lucide-react";
import { engine } from "./api";
import type { DocumentRef } from "./types";
import "./characters.css";

export function characterFolder(path: string | undefined): string | undefined {
  const [category, folder, file] = path?.split("/") ?? [];
  return category === "personajes" && file ? folder : undefined;
}

export function CharacterDirectory({
  documents,
  active,
  disabled,
  onOpen,
}: {
  documents: DocumentRef[];
  active?: string;
  disabled: boolean;
  onOpen: (path: string) => void;
}) {
  const groups = new Map<string, DocumentRef[]>();
  for (const document of documents) {
    if (document.group !== "characters") continue;
    const folder = characterFolder(document.path) ?? "";
    const group = groups.get(folder) ?? [];
    group.push(document);
    groups.set(folder, group);
  }

  if (!groups.size) {
    return <p className="panel-empty">Crea un personaje para empezar su ficha.</p>;
  }

  return (
    <div className="document-list character-directory">
      {[...groups].map(([folder, files]) => {
        const profile = files.find((file) => file.path.endsWith("/ficha.md"));
        const modules = files.filter((file) => file !== profile);
        return (
          <section className="character-group" key={folder} aria-label={profile?.title}>
            {profile && (
              <button
                className={active === profile.path ? "character-name active" : "character-name"}
                disabled={disabled}
                onClick={() => onOpen(profile.path)}
                title={`Ficha de ${profile.title}`}
              >
                <UserRound size={17} /> <span>{profile.title}</span>
              </button>
            )}
            {modules.map((file) => (
              <button
                key={file.path}
                className={active === file.path ? "character-module active" : "character-module"}
                disabled={disabled}
                onClick={() => onOpen(file.path)}
                title={file.title}
              >
                <FileText size={14} />
                <span>{profile ? file.title.replace(` — ${profile.title}`, "") : file.title}</span>
              </button>
            ))}
          </section>
        );
      })}
    </div>
  );
}

interface Appearance {
  title: string;
  path: string;
  revision: string;
  line: number;
  excerpt: string;
  mentions: number;
}

interface AppearanceResult {
  names: string[];
  ambiguous: string[];
  documents: Appearance[];
  skipped: number;
}

function revisionLabel(path: string) {
  const version = /texto_v(\d+)\.md$/.exec(path)?.[1];
  return version ? `Versión ${version}` : "Texto guardado";
}

function appearanceNote(entry: Appearance): string {
  return [
    `### ${entry.title} · línea ${entry.line}`,
    `> ${entry.excerpt}`,
    `\`${entry.path}\` · revisión \`${entry.revision}\``,
  ].join("\n\n");
}

export function CharacterAppearances({
  project,
  character,
  disabled,
  onOpen,
  onAnnotate,
}: {
  project: string;
  character: string;
  disabled: boolean;
  onOpen: (path: string) => void;
  onAnnotate?: (note: string) => void;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<AppearanceResult>();
  const [error, setError] = useState("");

  async function fetchAppearances() {
    setLoading(true);
    setResult(undefined);
    setError("");
    try {
      setResult(await engine<AppearanceResult>("character_appearances", { project, character }));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "No se pudieron revisar las apariciones.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="character-appearances" aria-label="Apariciones del personaje">
      <button
        type="button"
        className="character-appearances-toggle"
        aria-expanded={open}
        aria-controls={id}
        disabled={disabled}
        onClick={() => {
          setOpen(!open);
          if (!open && !loading) void fetchAppearances();
        }}
      >
        <BookOpen size={17} />
        Apariciones
        {open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
      </button>
      <div id={id} className="character-appearances-body" hidden={!open} aria-busy={loading}>
        {loading && <p role="status">Buscando en los capítulos guardados…</p>}
        {error && (
          <div role="alert">
            <p>{error}</p>
            <button type="button" className="text-button" onClick={() => void fetchAppearances()}>
              Reintentar
            </button>
          </div>
        )}
        {result && (
          <>
            {result.names.length > 0 && (
              <p>Menciones de {result.names.join(", ")} en las últimas versiones guardadas.</p>
            )}
            {result.ambiguous.length > 0 && (
              <p>Nombres compartidos que se omiten: {result.ambiguous.join(", ")}.</p>
            )}
            {result.skipped > 0 && (
              <p>Hay capítulos cuya revisión guardada no se ha podido leer.</p>
            )}
            {result.documents.length === 0 && (
              <p>
                {result.names.length
                  ? "Todavía no hay apariciones por nombre."
                  : "Añade un nombre o alias distintivo a la ficha para rastrear menciones."}
              </p>
            )}
            <ul className="character-appearance-list">
              {result.documents.map((entry) => (
                <li key={entry.path}>
                  <button className="character-appearance-source" type="button" disabled={disabled} onClick={() => onOpen(entry.path)}>
                    <span>
                      <strong>{entry.title}</strong>
                      <small title={entry.revision}>
                        {revisionLabel(entry.path)} · Línea {entry.line} · {entry.mentions}{" "}
                        {entry.mentions === 1 ? "mención" : "menciones"}
                      </small>
                      <q>{entry.excerpt}</q>
                    </span>
                    <ChevronRight size={16} aria-hidden="true" />
                  </button>
                  {onAnnotate && (
                    <button type="button" className="text-button character-annotation" disabled={disabled} onClick={() => onAnnotate(appearanceNote(entry))}>
                      Anotar en evolución
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}
