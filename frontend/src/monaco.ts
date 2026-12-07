import * as monaco from "monaco-editor/editor/editor.api";
import EditorWorker from "monaco-editor/editor/editor.worker?worker";
import type { DiffHunk } from "./patchDiff";
import type { SourceView } from "./workspace";

globalThis.MonacoEnvironment = { getWorker: () => new EditorWorker() };

monaco.editor.defineTheme("genesis-source", {
  base: "vs-dark",
  inherit: true,
  rules: [],
  colors: {
    "editor.background": "#142625",
    "editor.foreground": "#d6e4db",
    "editorLineNumber.foreground": "#718d84",
    "editor.selectionBackground": "#395c4c",
  },
});

export function createSourceEditor(element: HTMLElement, view: SourceView) {
  const model = monaco.editor.createModel(view.source, "plaintext");
  const editor = monaco.editor.create(element, {
    model,
    theme: "genesis-source",
    readOnly: true,
    domReadOnly: true,
    ariaLabel: `Read-only fixture source: ${view.path}`,
    automaticLayout: true,
    minimap: { enabled: false },
    scrollBeyondLastLine: false,
    fontFamily: "Consolas, ui-monospace, monospace",
    fontSize: 15,
    lineHeight: 28,
    padding: { top: 22, bottom: 22 },
    renderWhitespace: "all",
    glyphMargin: false,
    lineNumbersMinChars: 3,
    folding: false,
    wordWrap: "on",
    tabSize: 4,
    links: false,
    contextmenu: false,
    hover: { enabled: "off" },
  });
  editor.createDecorationsCollection([
    {
      range: view.range,
      options: {
        inlineClassName: "source-highlight",
        className: "source-line-highlight",
        isWholeLine: false,
      },
    },
  ]);
  editor.setSelection(view.range);
  editor.revealRangeInCenter(view.range);
  return () => {
    editor.dispose();
    model.dispose();
  };
}

export function createPatchDiffEditor(element: HTMLElement, path: string, hunk: DiffHunk) {
  const original = monaco.editor.createModel(hunk.original.join("\n"), "plaintext");
  const modified = monaco.editor.createModel(hunk.modified.join("\n"), "plaintext");
  try {
    const editor = monaco.editor.createDiffEditor(element, {
      theme: "genesis-source",
      readOnly: true,
      domReadOnly: true,
      originalEditable: false,
      originalAriaLabel: "Original read-only source for " + path,
      modifiedAriaLabel: "Candidate read-only source for " + path,
      renderSideBySide: false,
      ignoreTrimWhitespace: false,
      automaticLayout: true,
      minimap: { enabled: false },
      scrollBeyondLastLine: false,
      wordWrap: "on",
      links: false,
      contextmenu: false,
      folding: false,
    });
    try {
      editor.setModel({ original, modified });
      editor.getOriginalEditor().updateOptions({ lineNumbers: (line) => String(hunk.oldStart + line - 1) });
      editor.getModifiedEditor().updateOptions({ lineNumbers: (line) => String(hunk.newStart + line - 1) });
    } catch (error) {
      editor.dispose();
      throw error;
    }
    return () => {
      editor.dispose();
      original.dispose();
      modified.dispose();
    };
  } catch (error) {
    original.dispose();
    modified.dispose();
    throw error;
  }
}
