import type { WorkNode } from "./types";

export function countWords(text: string): number {
  return text.trim().match(/\S+/gu)?.length ?? 0;
}
export function flattenNodes(nodes: WorkNode[]): WorkNode[] {
  return nodes.flatMap((node) => [node, ...flattenNodes(node.children)]);
}
export function accountStoragePrefix(id: string): string {
  return `morgenstern:account:${JSON.stringify(id)}:`;
}

export function draftKey(
  root: string,
  project: string,
  path: string,
  accountId?: string,
): string {
  const prefix = accountId ? accountStoragePrefix(accountId) : "morgenstern:";
  return `${prefix}draft:${JSON.stringify([root, project, path])}`;
}

export function manuscriptSlot(path: string): string {
  return path.replace(/(?:^|\/)(?:borrador|texto(?:_v\d+)?)\.md$/u, "/");
}

export type StoredDraft = {
  storage: Storage;
  key: string;
  raw: string;
  revision: string;
  content: string;
  updated: number;
};

export function readDraft(
  primary: Storage,
  legacy: Storage,
  prefix: string,
  legacyKeys: string[],
  ownKey: string,
): StoredDraft | undefined {
  const candidates = [
    ...Object.keys(primary).filter((key) => key.startsWith(prefix)).map((key) => ({ storage: primary, key })),
    ...legacyKeys.map((key) => ({ storage: legacy, key })),
  ];
  const drafts = candidates.flatMap(({ storage, key }) => {
    const raw = storage.getItem(key);
    if (!raw) return [];
    try {
      const value = JSON.parse(raw);
      if (typeof value?.revision !== "string" || typeof value.content !== "string") return [];
      return [{ storage, key, raw, revision: value.revision, content: value.content,
        updated: typeof value.updated === "number" ? value.updated : 0 }];
    } catch {
      return [];
    }
  });
  return drafts.find((draft) => draft.key === ownKey)
    ?? drafts.sort((a, b) => b.updated - a.updated)[0];
}

export function discardStoredDraft(draft: StoredDraft | undefined) {
  if (draft && draft.storage.getItem(draft.key) === draft.raw) {
    draft.storage.removeItem(draft.key);
  }
}
export function insertText(
  content: string,
  start: number,
  end: number,
  suggestion: string,
): string {
  return content.slice(0, start) + suggestion + content.slice(end);
}
