// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { SecurityScanPanel } from "./SecurityScanPanel";

(
  globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }
).IS_REACT_ACT_ENVIRONMENT = true;

let root: Root;
let host: HTMLDivElement;
beforeEach(async () => {
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  await act(async () => root.render(<SecurityScanPanel />));
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});

async function submit(name: string, value: string) {
  const input = host.querySelector<HTMLInputElement>(`input[name="${name}"]`)!;
  input.value = value;
  await act(async () => input.form!.requestSubmit());
}

const CODE = "a".repeat(43);
const VERSION = `version:${"7".repeat(32)}`;

it("uses a one-time exchange and keeps scan findings separate from quality selection", async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(new Response(JSON.stringify({
      status: "INCOMPLETE",
      intake_exclusions: 0,
      scanners: [{
        tool: { tool_id: "osv-scanner", version: "2.7.1" },
        status: "INCOMPLETE",
        reason: "Offline advisory data is unavailable.",
        in_scope_files: 1,
        out_of_scope_files: 1,
      }],
      findings: [{
        id: "finding:test", tool: "gitleaks", rule_id: "genesis-synthetic-secret",
        excerpt: "[REDACTED]", eligibility_reason: "Security findings require manual review.",
      }],
      prompt: "genesis-synthetic-secret: [REDACTED]",
      report_pdf: "JVBERi0xLjQK",
    }), { status: 200 }));
  vi.stubGlobal("fetch", request);
  await submit("grant", CODE);
  expect(host.querySelector('input[name="grant"]')).toBeNull();
  expect(request).toHaveBeenNthCalledWith(1, "/api/security/session", expect.objectContaining({
    credentials: "same-origin",
    body: JSON.stringify({ grant: CODE }),
  }));
  await submit("version", VERSION);
  expect(request.mock.calls[1][0]).toBe(`/api/versions/${encodeURIComponent(VERSION)}/security-scan`);
  expect(request.mock.calls[1][1]).not.toHaveProperty("headers");
  expect(host.textContent).toContain("Offline advisory data is unavailable");
  expect(host.textContent).toContain("[REDACTED]");
  expect(host.querySelector("input[type=checkbox]")).toBeNull();
  expect(host.querySelector("a[download]")?.getAttribute("href")).toMatch(/^data:application\/pdf/);
});

it("requires a fresh one-time code when a browser session expires", async () => {
  const request = vi.fn()
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(new Response(null, { status: 401 }));
  vi.stubGlobal("fetch", request);
  await submit("grant", CODE);
  await submit("version", VERSION);
  expect(host.querySelector("[role=alert]")?.textContent).toContain("session expired");
  expect(host.querySelector<HTMLInputElement>('input[name="grant"]')?.value).toBe("");
});
