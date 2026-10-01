import { useEffect, useState, type FormEvent } from "react";
import {
  Check,
  ChevronRight,
  CircleCheck,
  Clock3,
  Eye,
  FileText,
  GitCompare,
  Layers3,
  LoaderCircle,
  Play,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { engine } from "./api";
import { flattenNodes } from "./editor";
import type {
  ArtifactPreview,
  FactoryStatus,
  Project,
  WorkNode,
} from "./types";

const labels = {
  pending: "Por aprobar",
  approved: "Lista para generar",
  running: "En producción",
  completed: "Generada",
  failed: "Necesita atención",
  rejected: "Descartada",
};
interface Props {
  project: Project;
  busy: string;
  scope: string[];
  run: <T>(label: string, task: () => Promise<T>) => Promise<T | undefined>;
  onRefresh: () => Promise<void>;
  onOpen: (node: WorkNode) => void;
  onError: (message: string) => void;
  onNotice: (message: string) => void;
}

export default function FactoryView({
  project,
  busy,
  scope,
  run,
  onRefresh,
  onOpen,
  onError,
  onNotice,
}: Props) {
  const [status, setStatus] = useState<FactoryStatus | null>(null);
  const [goal, setGoal] = useState(
    "Redactar un primer borrador coherente con el universo, el estilo y el resumen de cada nivel.",
  );
  const [selected, setSelected] = useState(JSON.stringify(scope));
  const [preview, setPreview] = useState<ArtifactPreview | null>(null);
  const [diff, setDiff] = useState(true);
  const [report, setReport] = useState("");
  const leaves = flattenNodes(project.nodes).filter((n) => n.leaf);
  const nodeTitle = (slugs: string[]) =>
    leaves.find((n) => JSON.stringify(n.slugs) === JSON.stringify(slugs))
      ?.title ??
    slugs.at(-1)?.slice(4).replaceAll("_", " ") ??
    "Obra";

  useEffect(() => {
    let stale = false;
    setStatus(null);
    setPreview(null);
    setReport("");
    setSelected(JSON.stringify(scope));
    engine<FactoryStatus>("factory_status", { project: project.slug })
      .then((data) => {
        if (!stale) setStatus(data);
      })
      .catch((error) => {
        if (!stale) onError(error.message);
      });
    return () => {
      stale = true;
    };
  }, [project.slug]);

  async function act(
    action: string,
    data: Record<string, unknown> = {},
    label = "Actualizando la factoría",
  ) {
    return await run(label, async () => {
      const next = await engine<FactoryStatus>(action, {
        project: project.slug,
        ...data,
      });
      setStatus(next);
      await onRefresh();
      return true;
    });
  }
  async function propose(e: FormEvent) {
    e.preventDefault();
    const success = await act(
      "factory_propose",
      { goal, slugs: JSON.parse(selected) },
      "Preparando tareas",
    );
    if (success)
      onNotice(
        "Las tareas quedan pendientes. Revisa el objetivo y aprueba cada una antes de generar.",
      );
  }
  async function inspect(taskId: string) {
    await run("Abriendo propuesta", async () => {
      setPreview(
        await engine<ArtifactPreview>("factory_preview", {
          project: project.slug,
          task_id: taskId,
        }),
      );
      setDiff(true);
    });
  }
  async function decide(action: "factory_accept" | "factory_decline") {
    if (!preview) return;
    await run(
      action === "factory_accept"
        ? "Aplicando nueva versión"
        : "Archivando propuesta",
      async () => {
        await engine(action, {
          project: project.slug,
          task_id: preview.task_id,
          revision: preview.revision,
          baseRevision: preview.baseRevision,
        });
        setPreview(null);
        setStatus(
          await engine<FactoryStatus>("factory_status", {
            project: project.slug,
          }),
        );
        await onRefresh();
        onNotice(
          action === "factory_accept"
            ? "Propuesta aplicada como nueva versión del manuscrito."
            : "Propuesta descartada y conservada en el archivo de rechazos.",
        );
      },
    );
  }

  return (
    <section className="factory-view">
      <div className="page-heading">
        <div>
          <span className="eyebrow">DE LA IDEA A LA OBRA</span>
          <h1>Tu factoría editorial.</h1>
          <p>
            Planifica, produce y revisa. Tú decides qué llega al manuscrito.
          </p>
        </div>
        <button
          className="button"
          disabled={!!busy}
          onClick={() => void act("factory_status")}
        >
          <RefreshCw size={15} />
          Actualizar
        </button>
      </div>
      <div className="factory-flow">
        <span>
          <Layers3 size={16} />
          1. Preparar tareas
        </span>
        <ChevronRight size={15} />
        <span>
          <Check size={16} />
          2. Aprobar producción
        </span>
        <ChevronRight size={15} />
        <span>
          <Sparkles size={16} />
          3. Generar
        </span>
        <ChevronRight size={15} />
        <span>
          <ShieldCheck size={16} />
          4. Revisar y aplicar
        </span>
      </div>
      <div className="factory-metrics">
        <div>
          <small>TEXTOS VERSIONADOS</small>
          <strong>
            {project.produced}
            <span> / {project.leaves}</span>
          </strong>
          <div className="progress-track">
            <span
              style={{
                width: `${project.leaves ? (project.produced / project.leaves) * 100 : 0}%`,
              }}
            />
          </div>
        </div>
        <div>
          <small>ESPERANDO TU REVISIÓN</small>
          <strong>
            {status?.artifacts.length ?? 0}
            <span> propuestas</span>
          </strong>
        </div>
        <div>
          <small>USO REGISTRADO DEL MOTOR</small>
          <strong>
            {(
              (status?.costs.tokens_entrada ?? 0) +
              (status?.costs.tokens_salida ?? 0)
            ).toLocaleString("es-ES")}
            <span> tokens</span>
          </strong>
        </div>
        <div>
          <small>COSTE REGISTRADO</small>
          <strong>${(status?.costs.dinero_quemado_usd ?? 0).toFixed(4)}</strong>
        </div>
      </div>
      <div className="factory-columns">
        <div>
          <form className="factory-planner" onSubmit={(e) => void propose(e)}>
            <div className="factory-card-heading">
              <Layers3 size={19} />
              <h2>Preparar producción</h2>
            </div>
            <p>
              El motor recupera los documentos y el contexto de cada nodo. Las
              propuestas se guardan en staging para que puedas revisarlas.
            </p>
            <label>
              Qué quieres conseguir
              <textarea
                value={goal}
                onChange={(e) => setGoal(e.target.value)}
                rows={3}
                required
                maxLength={8000}
              />
            </label>
            <label>
              Alcance
              <select
                value={selected}
                onChange={(e) => setSelected(e.target.value)}
              >
                <option value="[]">
                  Obra completa · solo niveles sin texto
                </option>
                {leaves.map((n) => (
                  <option
                    key={n.slugs.join("/")}
                    value={JSON.stringify(n.slugs)}
                  >
                    {n.kind} · {n.title}
                  </option>
                ))}
              </select>
            </label>
            <button
              className="button primary"
              disabled={!!busy || !leaves.length || !goal.trim()}
            >
              <Plus size={16} />
              Proponer tareas
            </button>
            {leaves.length === 0 && (
              <small className="hint">
                Crea la estructura de la obra en el estudio para empezar.
              </small>
            )}
          </form>
          <div className="factory-section-heading">
            <h2>Cola de producción</h2>
            <span>
              {status?.tasks.filter((t) => t.status !== "rejected").length ?? 0}
            </span>
          </div>
          {!status && (
            <div className="factory-empty">
              <LoaderCircle className="spin" size={20} />
              Leyendo la cola del motor…
            </div>
          )}
          {status?.tasks.length === 0 && (
            <div className="factory-empty">
              <Clock3 size={22} />
              <p>
                Todo empieza con un objetivo.
                <br />
                Prepara las primeras tareas de tu obra.
              </p>
            </div>
          )}
          <div className="factory-tasks">
            {status?.tasks
              .filter((t) => t.status !== "rejected")
              .map((task) => (
                <article key={task.id} className="factory-task">
                  <div className="task-top">
                    <span className={`task-status ${task.status}`}>
                      {task.status === "completed" ? (
                        <CircleCheck size={12} />
                      ) : (
                        <Clock3 size={12} />
                      )}
                      {labels[task.status]}
                    </span>
                    <span className="task-kind">{task.modo}</span>
                  </div>
                  <h3>{nodeTitle(task.slugs)}</h3>
                  <p>{task.descripcion}</p>
                  {task.metadata.error && task.status === "failed" && (
                    <p className="task-error">{task.metadata.error}</p>
                  )}
                  <div className="task-actions">
                    {["pending", "failed"].includes(task.status) && (
                      <button
                        className="button small"
                        disabled={!!busy}
                        onClick={() =>
                          void act("factory_approve_task", { task_id: task.id })
                        }
                      >
                        <Check size={14} />
                        Aprobar tarea
                      </button>
                    )}
                    {task.status === "approved" && (
                      <button
                        className="button primary small"
                        disabled={!!busy}
                        onClick={() =>
                          void act(
                            "factory_run",
                            { task_id: task.id },
                            "Generando borrador con el motor",
                          )
                        }
                      >
                        <Play size={13} />
                        Generar borrador
                      </button>
                    )}
                    {["pending", "approved", "failed"].includes(
                      task.status,
                    ) && (
                      <button
                        className="text-button muted"
                        disabled={!!busy}
                        onClick={() =>
                          void act("factory_reject_task", { task_id: task.id })
                        }
                      >
                        Descartar tarea
                      </button>
                    )}
                    {task.metadata.artifact_id &&
                      status.artifacts.some(
                        (a) => a.task_id === task.metadata.artifact_id,
                      ) && (
                        <button
                          className="button small"
                          disabled={!!busy}
                          onClick={() =>
                            void inspect(task.metadata.artifact_id!)
                          }
                        >
                          <Eye size={14} />
                          Revisar propuesta
                        </button>
                      )}
                  </div>
                </article>
              ))}
          </div>
        </div>
        <div className="factory-review">
          <div className="factory-section-heading">
            <h2>
              <ShieldCheck size={18} />
              Mesa de revisión
            </h2>
            <span>{status?.artifacts.length ?? 0}</span>
          </div>
          <p className="review-intro">
            Cada propuesta necesita tu aprobación. El texto anterior se conserva
            al aplicar una nueva versión.
          </p>
          {status?.artifacts.length === 0 && (
            <div className="factory-empty">
              <FileText size={27} />
              <p>
                Un espacio para tu criterio.
                <br />
                Las propuestas del motor aparecerán aquí.
              </p>
            </div>
          )}
          {status?.artifacts.map((artifact) => (
            <button
              className={`artifact-card ${preview?.task_id === artifact.task_id ? "active" : ""}`}
              key={artifact.task_id}
              disabled={!!busy}
              onClick={() => void inspect(artifact.task_id)}
            >
              <span className="artifact-icon">
                <FileText size={19} />
              </span>
              <span>
                <strong>{nodeTitle(artifact.slugs)}</strong>
                <small>
                  {artifact.tipo} ·{" "}
                  {artifact.tokens_out.toLocaleString("es-ES")} tokens de salida
                </small>
              </span>
              <ChevronRight size={16} />
            </button>
          ))}
          {preview && (
            <div className="artifact-preview">
              <div className="preview-heading">
                <strong>{nodeTitle(preview.slugs)}</strong>
                <button
                  className="icon-button"
                  aria-label="Cerrar propuesta"
                  onClick={() => setPreview(null)}
                >
                  <X size={17} />
                </button>
              </div>
              <div className="preview-switch">
                <button
                  className={diff ? "active" : ""}
                  onClick={() => setDiff(true)}
                >
                  <GitCompare size={14} />
                  Cambios
                </button>
                <button
                  className={!diff ? "active" : ""}
                  onClick={() => setDiff(false)}
                >
                  <Eye size={14} />
                  Texto completo
                </button>
              </div>
              {diff ? (
                <pre className="artifact-diff">
                  {preview.diff.split("\n").map((line, i) => (
                    <span
                      className={
                        line.startsWith("+")
                          ? "added"
                          : line.startsWith("-")
                            ? "removed"
                            : ""
                      }
                      key={i}
                    >
                      {line}
                      {"\n"}
                    </span>
                  ))}
                </pre>
              ) : (
                <div className="markdown artifact-text">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {preview.content}
                  </ReactMarkdown>
                </div>
              )}
              <div className="artifact-decisions">
                <button
                  className="button"
                  disabled={!!busy}
                  onClick={() => void decide("factory_decline")}
                >
                  Descartar propuesta
                </button>
                <button
                  className="button primary"
                  disabled={!!busy}
                  onClick={() => void decide("factory_accept")}
                >
                  <Check size={15} />
                  Aplicar nueva versión
                </button>
              </div>
            </div>
          )}
          <div className="factory-section-heading audit-heading">
            <h2>Auditoría editorial</h2>
          </div>
          <p className="review-intro">
            Una revisión del contexto y el texto producido, con el auditor del
            motor.
          </p>
          <div className="audit-list">
            {leaves
              .filter((n) => n.produced)
              .map((node) => (
                <div key={node.slugs.join("/")}>
                  <button
                    className="audit-document"
                    disabled={!!busy}
                    onClick={() => onOpen(node)}
                  >
                    <FileText size={13} />
                    {node.title}
                  </button>
                  <button
                    className="text-button"
                    disabled={!!busy}
                    onClick={() =>
                      void run("Auditando con el motor", async () => {
                        const result = await engine<{ report: string }>(
                          "factory_audit",
                          { project: project.slug, slugs: node.slugs },
                        );
                        setReport(result.report);
                      })
                    }
                  >
                    Auditar
                    <ChevronRight size={13} />
                  </button>
                </div>
              ))}
          </div>
          {report && (
            <div className="markdown audit-report">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>
                {report}
              </ReactMarkdown>
            </div>
          )}
        </div>
      </div>
      {!!busy && (
        <div className="factory-running" role="status">
          <LoaderCircle className="spin" size={17} />
          {busy}
          <small>
            El motor valida el resultado antes de dejarlo en staging.
          </small>
        </div>
      )}
    </section>
  );
}
