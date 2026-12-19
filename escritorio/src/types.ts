export interface Work {
  slug: string;
  title: string;
  schema: string;
  schemaLabel: string;
  words: number;
  leaves: number;
  produced: number;
  characters: boolean;
}
export interface WorkNode {
  slugs: string[];
  title: string;
  kind: string;
  leaf: boolean;
  document: string | null;
  produced: boolean;
  children: WorkNode[];
}
export interface DocumentRef {
  path: string;
  title: string;
  group: string;
}
export interface Project extends Work {
  nodes: WorkNode[];
  documents: DocumentRef[];
  levels: { slug: string; label: string }[];
}
export interface Settings {
  provider: string;
  model: string;
}
export interface Workspace {
  openai?: {
    configured: boolean;
    officialEndpoint: boolean;
    defaultModel: string;
    models: string[];
  };
  version: string;
  root: string;
  projects: Work[];
  settings: Settings;
  providers: string[];
  schemas: { slug: string; label: string; description: string }[];
}
export interface Document {
  path: string;
  content: string;
  revision: string;
  title: string;
  versions: string[];
}
export interface Message {
  role: string;
  content: string;
}
export interface Chat {
  messages: Message[];
  model?: string;
  tokens?: number;
}
export interface Diagnosis {
  ok: boolean;
  checks: { componente: string; estado: string; mensaje: string }[];
}
export type View =
  | "studio"
  | "works"
  | "outline"
  | "lore"
  | "characters"
  | "factory"
  | "settings";
export interface FactoryTask {
  id: string;
  slugs: string[];
  modo: string;
  descripcion: string;
  status:
    | "pending"
    | "approved"
    | "running"
    | "completed"
    | "failed"
    | "rejected";
  metadata: { artifact_id?: string; error?: string };
}
export interface FactoryArtifact {
  task_id: string;
  slugs: string[];
  tipo: string;
  coste_usd: number;
  tokens_in: number;
  tokens_out: number;
}
export interface FactoryStatus {
  tasks: FactoryTask[];
  artifacts: FactoryArtifact[];
  costs: {
    dinero_quemado_usd: number;
    tokens_entrada: number;
    tokens_salida: number;
  };
  budget: { gastado_usd?: number; limite_usd?: number };
}
export interface ArtifactPreview extends FactoryArtifact {
  content: string;
  diff: string;
  revision: string;
  baseRevision: string;
}
