import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import { ComponentStatus } from "./ComponentStatus";
import { scenarioPayload, type Record, type ResultEnvelope } from "./workspace";

it("reports unavailable coverage separately for each routed component", () => {
  const fixture = scenarioPayload("contract") as ResultEnvelope;
  const declaration = fixture.data.records.find((record) => record.kind === "LanguageAdapterCapabilities")!;
  const typescript = {
    ...declaration,
    id: "adaptercaps:typescript",
    adapter_id: "adapter:typescript-ts-compiler",
    component_id: "component:typescript",
    language: "TYPESCRIPT" as const,
  };
  const original = fixture.data.records.filter(
    (record): record is Extract<Record, { kind: "Capability" }> =>
      record.kind === "Capability" && record.component_id === declaration.component_id,
  );
  const capabilities = original.map((record) => ({
    ...record,
    id: "capability:typescript-" + record.capability,
    language: typescript.language,
    component_id: typescript.component_id,
    toolchain: [],
    evidence_ids: [],
    status: "UNAVAILABLE" as const,
    reason: "TypeScript observation was not measured.",
  }));
  typescript.capability_ids = capabilities.map((record) => record.id) as typeof declaration.capability_ids;
  fixture.data.records.push(typescript, ...capabilities);
  const html = renderToStaticMarkup(<ComponentStatus bundle={fixture.data} />);
  expect(html).toContain("Component evidence (2)");
  expect(html).toContain("Cross-component behavior is unverified.");
  expect(html).toContain("Component results alone cannot authorize a combined ZIP.");
  const section = html.split("component:typescript")[1].split("</section>")[0];
  expect(section).toContain("No scoped test result for this component.");
  expect(html).toContain("component:typescript");
  expect(html).toContain("TypeScript observation was not measured.");
  expect(html).toContain("No scoped coverage measurement.");
});
