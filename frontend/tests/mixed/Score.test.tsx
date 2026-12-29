// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Score } from "./Score";

const host = document.createElement("div");
let root: ReturnType<typeof createRoot>;
beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  vi.unstubAllGlobals();
});

it.each([
  ["0", 200, "application/json", "0"],
  ["12", 200, "application/json; charset=utf-8", "12"],
  ['"wrong"', 200, "application/json", "Unavailable"],
  ["-1", 200, "application/json", "Unavailable"],
  ["0.5", 200, "application/json", "Unavailable"],
  ["9007199254740992", 200, "application/json", "Unavailable"],
  ["true", 200, "application/json", "Unavailable"],
  ["[3]", 200, "application/json", "Unavailable"],
  ["null", 200, "application/json", "Unavailable"],
  ["{", 200, "application/json", "Unavailable"],
  ["3", 500, "application/json", "Unavailable"],
  ["3", 200, "text/plain", "Unavailable"],
] as const)("handles %s with status %i and type %s", async (body, status, type, expected) => {
  const request = vi.fn(async () => new Response(body, {status, headers: {"Content-Type": type}}));
  vi.stubGlobal("fetch", request);
  await act(async () => root.render(<Score />));
  expect(request).toHaveBeenCalledWith("/api/score", expect.objectContaining({signal: expect.anything()}));
  expect(host.querySelector("output")?.getAttribute("aria-busy")).toBe("false");
  expect(host.textContent).toBe(expected);
});

it("settles on a network failure", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  await act(async () => root.render(<Score />));
  expect(host.querySelector("output")?.getAttribute("aria-busy")).toBe("false");
  expect(host.textContent).toBe("Unavailable");
});

it("cancels the outstanding request on removal", async () => {
  const request = vi.fn(() => new Promise(() => {}));
  vi.stubGlobal("fetch", request);
  act(() => root.render(<Score />));
  const signal = vi.mocked(fetch).mock.calls[0][1]?.signal;
  expect(signal?.aborted).toBe(false);
  act(() => root.render(null));
  expect(signal?.aborted).toBe(true);
});
