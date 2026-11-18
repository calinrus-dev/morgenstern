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
export function insertText(
  content: string,
  start: number,
  end: number,
  suggestion: string,
): string {
  return content.slice(0, start) + suggestion + content.slice(end);
}
