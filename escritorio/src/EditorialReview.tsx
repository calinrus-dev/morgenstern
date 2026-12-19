import { useEffect, useState } from "react";
import { ChevronDown, CircleHelp, Gauge, Sparkles } from "lucide-react";
import { engine } from "./api";
import "./editorial-review.css";

const profiles = {
  guided: "Guiado",
  standard: "Intermedio",
  demanding: "Exigente",
};
type Profile = keyof typeof profiles;

const dimensions = {
  projection: "Proyección",
  progress: "Avance",
  coherence: "Coherencia",
};

type Result = {
  overall: number | null;
  axes: Record<keyof typeof dimensions, {
    score: number | null;
    explanation: string;
    evidence: { path: string; quote: string }[];
    contradiction: boolean;
  }>;
  nextStep: string;
  sourceCount: number;
};

type Status = { review: Result | null; available: boolean };
type Overview = {
  scores: Record<keyof typeof dimensions | "overall", number | null>;
  reviewed: number;
  chapters: number;
};
type Props = {
  project: string;
  path: string;
  revision: string;
  slugs: string[];
  dirty: boolean;
  busy: boolean;
};

function Signal({ score }: { score: number | null }) {
  const level = score === null ? "unknown" : score < 2.5 ? "red" : score < 4 ? "amber" : "green";
  const labels = { unknown: "Sin evidencia", red: "Revisar", amber: "En desarrollo", green: "Va bien" };
  return <span className={`review-score review-score--${level}`}>
    <span className="review-dot" aria-hidden="true" />
    {score === null ? labels[level] : <><strong>{score.toFixed(1)} / 5.0</strong> <span>{labels[level]}</span></>}
  </span>;
}

export function EditorialOverview({ project }: { project: string }) {
  const [profile, setProfile] = useState<Profile>("standard");
  const key = `${project}:${profile}`;
  const [state, setState] = useState<{ key: string; report?: Overview; error?: string }>();
  const report = state?.key === key ? state.report : undefined;
  const error = state?.key === key ? state.error : undefined;
  useEffect(() => {
    let current = true;
    engine<Overview>("review_overview", { project, profile })
      .then((report) => { if (current) setState({ key, report }); })
      .catch((cause: Error) => { if (current) setState({ key, error: cause.message }); });
    return () => { current = false; };
  }, [key, project, profile]);
  return (
    <section className="review-overview" aria-labelledby="work-review-heading">
      <div className="review-controls">
        <h2 id="work-review-heading"><Gauge size={18} aria-hidden="true" /> Semáforo de la obra</h2>
        <label>Nivel
          <select value={profile} onChange={(event) => setProfile(event.target.value as Profile)}>
            {Object.entries(profiles).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
      </div>
      {error && <p role="alert" className="review-error">{error}</p>}
      {report && (report.reviewed ? <>
        <div className="review-overview-global">
          <Signal score={report.scores.overall} />
          <small>{report.reviewed} de {report.chapters} textos guardados evaluados</small>
        </div>
        <dl>{Object.entries(dimensions).map(([id, label]) => (
          <div key={id}><dt>{label}</dt><dd><Signal score={report.scores[id as keyof typeof dimensions]} /></dd></div>
        ))}</dl>
      </> : <p className="review-context">Abre un capítulo guardado y evalúalo para ver aquí el progreso de la obra.</p>)}
    </section>
  );
}

export default function EditorialReview({ project, path, revision, slugs, dirty, busy }: Props) {
  const [profile, setProfile] = useState<Profile>("standard");
  const [open, setOpen] = useState(false);
  const key = JSON.stringify([project, path, revision, profile]);
  const [state, setState] = useState<{ key: string; status?: Status; error?: string }>();
  const [running, setRunning] = useState(false);
  const status = state?.key === key ? state.status : undefined;
  const error = state?.key === key ? state.error : undefined;
  const review = status?.review;
  const slugKey = slugs.join("/");

  useEffect(() => {
    let current = true;
    engine<Status>("review_status", { project, path, revision, profile, slugs: slugKey.split("/") })
      .then((loaded) => { if (current) setState({ key, status: loaded }); })
      .catch((cause: Error) => { if (current) setState({ key, error: cause.message }); });
    return () => { current = false; };
  }, [key, path, profile, project, revision, slugKey]);

  async function evaluate() {
    setRunning(true);
    setState({ key });
    try {
      setState({ key, status: await engine<Status>("review", { project, path, revision, profile, slugs }) });
    } catch (cause) {
      setState({ key, error: cause instanceof Error ? cause.message : String(cause) });
    } finally {
      setRunning(false);
    }
  }

  return (
    <section className="editorial-review" aria-label="Lectura editorial">
      <button type="button" className="review-summary" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Gauge size={17} aria-hidden="true" />
        <strong>Semáforo editorial</strong>
        {review && <Signal score={review.overall} />}
        {dirty && review && <small>Versión guardada</small>}
        <ChevronDown size={17} className={open ? "review-chevron-open" : ""} aria-hidden="true" />
      </button>
      {open && <div className="review-content">
        <div className="review-controls">
          <label>Nivel de exigencia
            <select disabled={running} value={profile} onChange={(event) => setProfile(event.target.value as Profile)}>
              {Object.entries(profiles).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          {!review && <button type="button" className="button small" disabled={dirty || busy || running || (!status?.available && !error)}
            onClick={() => void evaluate()}>
            <Sparkles size={15} /> {running ? "Evaluando…" : "Evaluar capítulo"}
          </button>}
        </div>
        {dirty && <p className="review-context">Guarda los cambios para evaluar esta versión.</p>}
        {(running || (!status && !error)) && <p role="status" className="review-context">
          {running ? "Leyendo el capítulo y su contexto…" : "Buscando la última lectura…"}
        </p>}
        {error && <p role="alert" className="review-error">{error}</p>}
        {!review && !error && !dirty && !running && status && <p className="review-context">
          {status?.available === false ? "Escribe y guarda al menos 60 palabras para evaluar."
            : "La evaluación usa OpenAI y comparte el cupo del asistente. Lee el capítulo y una selección del contexto de la obra."}
        </p>}
        {review && <>
          <ol className="review-dimensions">
            {Object.entries(dimensions).map(([id, label]) => {
              const axis = review.axes[id as keyof typeof dimensions];
              return <li key={id}>
                <div><strong>{label}</strong><Signal score={axis.score} /></div>
                <p>{axis.explanation}</p>
                {axis.contradiction && <p className="review-conflict">Posible contradicción</p>}
                {axis.evidence.length > 0 && <details><summary>Ver evidencia</summary>
                  {axis.evidence.map(({ path: source, quote }, index) => <blockquote key={index}>
                    {quote}
                    <cite title={source}>{source.replaceAll("/", " / ")}</cite>
                  </blockquote>)}
                </details>}
              </li>;
            })}
          </ol>
          <p className="review-next"><strong>Siguiente paso</strong> {review.nextStep}</p>
          <p className="review-context"><CircleHelp size={14} aria-hidden="true" /> Sugerencia de IA basada en {review.sourceCount} fuentes de la obra.</p>
        </>}
      </div>}
    </section>
  );
}
