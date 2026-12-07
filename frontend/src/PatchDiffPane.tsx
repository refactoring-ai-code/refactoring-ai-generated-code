import { useEffect, useRef, useState } from "react";
import type { DiffFile, DiffHunk } from "./patchDiff";

function HunkEditor({ path, hunk }: { path: string; hunk: DiffHunk }) {
  const host = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  useEffect(() => {
    let active = true;
    let dispose: (() => void) | undefined;
    import("./monaco").then(({ createPatchDiffEditor }) => {
      if (!active || !host.current) return;
      dispose = createPatchDiffEditor(host.current, path, hunk);
      setState("ready");
    }).catch(() => {
      if (active) setState("failed");
    });
    return () => {
      active = false;
      dispose?.();
    };
  }, [path, hunk]);

  return (
    <section className="patch-hunk" aria-label={"Diff hunk " + hunk.header}>
      <div className="patch-hunk-heading"><code>{hunk.header}</code></div>
      <div ref={host} className="patch-diff-host" hidden={state !== "ready"} />
      {state !== "ready" && <pre tabIndex={0} aria-label="Read-only unified diff">
        <code>{hunk.lines.join("\n")}</code>
      </pre>}
      {state === "failed" && <p className="editor-warning" role="status">
        Monaco could not load. The read-only unified diff is displayed above.
      </p>}
    </section>
  );
}

export function PatchDiffPane({ file }: { file: DiffFile }) {
  return (
    <section aria-label={"Read-only diff for " + file.path}>
      {file.hunks.map((hunk) => <HunkEditor key={file.path + hunk.header} path={file.path} hunk={hunk} />)}
    </section>
  );
}
