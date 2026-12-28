import { sameScope, type Bundle, type Record } from "./workspace";

type Capability = Extract<Record, { kind: "Capability" }>;
type TestResult = Extract<Record, { kind: "TestResult" }>;
type Metric = Extract<Record, { kind: "Metric" }>;

function CapabilityEvidence({ capability, records }: {
  capability: Capability;
  records: Record[];
}) {
  const tests = records.filter((record): record is TestResult =>
    record.kind === "TestResult" && capability.capability === "test"
    && record.evidence_ids.some((id) => capability.evidence_ids.includes(id)),
  );
  const coverage = records.filter((record): record is Metric =>
    record.kind === "Metric" && capability.capability === "coverage"
    && record.unit === "PERCENT" && record.phase === "BASELINE"
    && record.evidence_ids.some((id) => capability.evidence_ids.includes(id)),
  );
  return (
    <>
      <strong>{capability.status}</strong>
      {capability.reason && <p>{capability.reason}</p>}
      {capability.toolchain.length > 0 && (
        <ul>{capability.toolchain.map((tool) => (
          <li key={tool.name}>{tool.name} {tool.version ?? tool.status}</li>
        ))}</ul>
      )}
      {capability.capability === "test" && tests.length === 0 && (
        <p>No scoped test result for this component.</p>
      )}
      {tests.map((test) => (
        <p key={test.id}>{test.outcome} · {test.passed ?? "Unknown"} passed · {test.failed ?? "Unknown"} failed · {test.skipped ?? "Unknown"} skipped</p>
      ))}
      {coverage.map((metric) => (
        <p key={metric.id}>{metric.value === null ? metric.reason : String(metric.value) + "%"}</p>
      ))}
      {capability.capability === "coverage" && coverage.length === 0 && <p>No scoped coverage measurement.</p>}
    </>
  );
}

export function ComponentStatus({ bundle }: { bundle: Bundle }) {
  const records = bundle.records.filter((record) =>
    sameScope(record.scope, bundle.scope)
    && record.subject_sha256 === bundle.scope.baseline_sha256,
  );
  const components = records.filter((record) => record.kind === "LanguageAdapterCapabilities");
  const unresolved = records.filter((record) =>
    record.kind === "DependencyEdge" && record.resolution === "UNRESOLVED",
  );
  if (!components.length) return null;
  return (
    <details className="component-status">
      <summary>Component evidence ({components.length})</summary>
      {components.length > 1 && (
        <p role="status">
          Cross-component behavior is unverified. Each measurement belongs to its own component.
          Component results alone cannot authorize a combined ZIP.
        </p>
      )}
      {unresolved.length > 0 && <p role="status">{unresolved.length} unresolved dependency observations.</p>}
      {components.map((component) => (
        <section key={component.id} aria-label={component.language + " component"}>
          <h3>{component.language} <code>{component.component_id}</code></h3>
          <p>{component.adapter_id} · {component.implementation_state}</p>
          <dl>
            {records.filter((record): record is Capability => record.kind === "Capability"
              && record.component_id === component.component_id && record.language === component.language
              && component.capability_ids.includes(record.id)
            ).map((capability) => (
              <div key={capability.id}>
                <dt>{capability.capability.replaceAll("_", " ")}</dt>
                <dd><CapabilityEvidence capability={capability} records={records} /></dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
    </details>
  );
}
