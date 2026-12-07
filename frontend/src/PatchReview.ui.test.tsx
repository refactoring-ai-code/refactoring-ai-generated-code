// @vitest-environment jsdom
import { Blob as NodeBlob } from "node:buffer";
import { webcrypto } from "node:crypto";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { createPatchDiffEditor } from "./monaco";

vi.mock("./monaco", () => ({
  createSourceEditor: vi.fn(() => () => {}),
  createPatchDiffEditor: vi.fn(() => () => {}),
}));

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
let host: HTMLDivElement;
let root: Root;

beforeEach(async () => {
  vi.stubGlobal("crypto", webcrypto);
  vi.mocked(createPatchDiffEditor).mockClear();
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  await act(async () => root.render(<App />));
  await click(button("Open patch review fixture"));
  await settle(() => expect(choice("patch:first")).not.toBeNull());
});

afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

async function settle(assertion: () => void) {
  await vi.waitFor(async () => {
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });
    assertion();
  }, { timeout: 3000 });
}

function button(label: string) {
  const found = [...host.querySelectorAll("button")].find((item) => item.textContent?.trim() === label);
  if (!found) throw new Error("Missing button " + label);
  return found;
}

function choice(id: string) {
  return host.querySelector<HTMLInputElement>('input[aria-label="Select ' + id + '"]');
}

async function click(element: HTMLElement) {
  await act(async () => element.click());
}

describe("second approval fixture UI", () => {
  it("shows evidence and displays the selected file in Monaco", async () => {
    const details = host.querySelector('[aria-label="Candidate details"]');
    for (const label of ["finding:quality", "fixture-model", "fixture:extract-method", "attempt:review-correction",
      "test:candidate", "2/2 passed", "evidence:security", "IMPROVED", "CLEAN"]) {
      expect(details?.textContent).toContain(label);
    }
    await click(button("src/Helper.java"));
    await settle(() => expect(vi.mocked(createPatchDiffEditor).mock.calls.at(-1)?.[1]).toBe("src/Helper.java"));
  });

  it("keeps a read-only unified diff visible if the editor fails", async () => {
    vi.mocked(createPatchDiffEditor).mockImplementationOnce(() => { throw new Error("editor unavailable"); });
    await click(button("src/Helper.java"));
    await settle(() => expect(host.textContent).toContain("Monaco could not load"));
    expect(host.querySelector('[aria-label="Read-only unified diff"]')).not.toBeNull();
  });

  it("prepares only allowed IDs and clears the preview and selection on a fresh snapshot", async () => {
    const network = vi.spyOn(globalThis, "fetch");
    expect(button("Review selected patches").disabled).toBe(true);
    for (const id of ["patch:rejected", "patch:unverified", "patch:exhausted"]) {
      expect(choice(id)?.disabled).toBe(true);
    }
    await click(choice("patch:first")!);
    await click(button("Review selected patches"));
    expect(host.querySelector('[aria-label="Normal patch approval"]')?.textContent).toContain("patch:first");
    await click(button("Reload approval snapshot"));
    await settle(() => expect(host.textContent).toContain("fixture-patch-review-2"));
    expect(choice("patch:first")?.checked).toBe(false);
    expect(button("Review selected patches").disabled).toBe(true);
    expect(host.textContent).not.toContain("Confirm fixture approval");
    await click(choice("patch:first")!);
    await click(button("Review selected patches"));
    await click(button("Confirm fixture approval"));
    expect(host.textContent).toContain("Fixture approval prepared for patch:first");
    expect(choice("patch:first")?.disabled).toBe(true);
    expect(network).not.toHaveBeenCalled();
  });

  it("exports draft metadata for a failed candidate without creating an approval", async () => {
    vi.stubGlobal("Blob", NodeBlob);
    const artifacts: NodeBlob[] = [];
    vi.stubGlobal("URL", class extends URL {
      static createObjectURL(body: Blob | MediaSource) {
        if (body instanceof NodeBlob) artifacts.push(body);
        return "blob:fixture-receipt";
      }
      static revokeObjectURL() {}
    });
    const download = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe("patch-review-draft.json");
    });
    const inspect = (id: string) => choice(id)!.closest("article")!.querySelector("button")!;
    await click(inspect("patch:unverified"));
    expect(host.querySelector('[aria-label="Candidate details"]')?.textContent).toContain("Candidate validation unavailable");
    await click(inspect("patch:rejected"));
    expect(host.querySelector('[aria-label="Candidate details"]')?.textContent).toContain("test:rejected · FAILED");
    await click(button("Export draft metadata"));
    expect(download).toHaveBeenCalledOnce();
    expect(artifacts).toHaveLength(1);
    const draft = JSON.parse(await artifacts[0].text());
    expect(draft).toMatchObject({ kind: "PATCH_REVIEW_DRAFT", patchId: "patch:rejected", reviewStatus: "FAILED",
      combinedValidation: "NOT_RUN" });
    expect(draft).not.toHaveProperty("selectedPatchIds");
    expect(button("Review selected patches").disabled).toBe(true);
  });
});
