import type { PatchCandidate } from "./contracts/types";

export interface DiffHunk {
  header: string;
  oldStart: number;
  newStart: number;
  original: string[];
  modified: string[];
  lines: string[];
}

export interface DiffFile {
  path: string;
  hunks: DiffHunk[];
}

// F10 emits unquoted a/ and b/ paths followed by a tab, LF headers and
// source-EOL hunk bodies. Read the admitted artifact without applying it.
export function parsePatchDiff(diff: string, changedFiles: PatchCandidate["changed_files"]): DiffFile[] | null {
  if (!diff.endsWith("\n")) return null;
  const lines = diff.slice(0, -1).split("\n");
  const paths = new Map(changedFiles.map((file) => [file.path, file.operation]));
  const files: DiffFile[] = [];
  let index = 0;

  while (index < lines.length) {
    const path = /^--- a\/(.+)\t$/.exec(lines[index++])?.[1];
    if (!path || paths.get(path) !== "MODIFY" || lines[index++] !== "+++ b/" + path + "\t")
      return null;

    const hunks: DiffHunk[] = [];
    let oldEnd = 0;
    let newEnd = 0;
    while (lines[index]?.startsWith("@@ ")) {
      const header = lines[index++];
      const match = /^@@ -(\d+),(\d+) \+(\d+),(\d+) @@$/.exec(header);
      if (!match) return null;
      const [oldStart, oldCount, newStart, newCount] = match.slice(1).map(Number);
      if (![oldStart, oldCount, newStart, newCount, oldStart + oldCount, newStart + newCount].every(Number.isSafeInteger)
          || oldStart < Math.max(1, oldEnd) || newStart < Math.max(1, newEnd)
          || oldCount < 1 || newCount < 1) return null;

      const original: string[] = [];
      const modified: string[] = [];
      const body: string[] = [];
      let changed = false;
      while (original.length < oldCount || modified.length < newCount) {
        const line = lines[index++]?.replace(/\r$/, "");
        if (line === undefined || !/^[ +\-]/.test(line)) return null;
        if (line[0] !== "+") original.push(line.slice(1));
        if (line[0] !== "-") modified.push(line.slice(1));
        if (original.length > oldCount || modified.length > newCount) return null;
        changed ||= line[0] !== " ";
        body.push(line);
      }
      if (!changed) return null;
      hunks.push({ header, oldStart, newStart, original, modified, lines: body });
      oldEnd = oldStart + oldCount;
      newEnd = newStart + newCount;
    }
    if (!hunks.length) return null;
    files.push({ path, hunks });
    paths.delete(path);
  }
  return files.length === changedFiles.length ? files : null;
}
