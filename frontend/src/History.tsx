import { useEffect, useState } from "react";
import { analysisPath, explorerHeaders } from "./liveAnalysis";

type Run = {
  run_id: string;
  analysis_id: string;
  version_id: string;
  project_id: string;
  source_revision: string;
  state: string;
  created_at: string;
  report_available: boolean;
};
type Page = { runs: Run[]; next_offset: number | null };
type Observation = {
  id: string | null;
  value: number | null;
  measurement: string;
  evidence_ids: string[];
};
type Measurement = {
  label: string;
  unit: string;
  before: Observation;
  after: Observation;
  percent_change: number | null;
  percentage_points: number | null;
  status: string;
  reason: string | null;
};
type Report = Run & {
  measurements: Measurement[];
  attempts: { attempt_id: string; created_at: string; stage: string; transport_failure_count: number }[];
  timeline: { target_state: string; created_at: string }[];
  new_quality_findings: { tool: string; new_findings: number; evidence_id: string }[];
  new_security_finding_ids: string[];
  zip_artifact_id: string | null;
  narrative_available: boolean;
};
type Statement = { text: string; evidence_ids: string[] };

const reasonText: Record<string, string> = {
  MEASUREMENT_MISSING: "One or both measurements are missing.",
  ZERO_MEASUREMENT_DENOMINATOR: "A measurement has a zero denominator.",
  MEASUREMENT_UNAVAILABLE: "One or both measurements lack usable evidence.",
  FINGERPRINT_UNAVAILABLE: "Tool, configuration, rules, environment or suite fingerprint is missing.",
  INVALID_FINGERPRINT: "The stored fingerprint differs from the reported measurement definition.",
  CONTEXT_MISMATCH: "Tool, rules, measurement scope or execution fingerprints differ.",
};

async function request(path: string, signal?: AbortSignal, method = "GET") {
  const response = await fetch(path, {
    headers: explorerHeaders, credentials: "same-origin", signal, method,
  });
  if (response.status === 401 || response.status === 403) {
    throw new Error("Open a live workspace and sign in to see your history.");
  }
  if (response.status === 404) throw new Error("This run or download is unavailable.");
  if (!response.ok) throw new Error("The report service is unavailable.");
  return response;
}

function display(value: number | null, suffix = "") {
  return value === null ? "N/A" : new Intl.NumberFormat("en-US", {
    maximumFractionDigits: 3,
  }).format(value) + suffix;
}

function ObservationCell({ item, unit }: { item: Observation; unit: string }) {
  return (
    <td>
      {display(item.value, unit === "PERCENT" ? "%" : "")}
      {item.value === null && <small>{item.measurement.replaceAll("_", " ").toLowerCase()}</small>}
      {item.id && <code>{item.id}</code>}
      {item.evidence_ids.map((id) => <code key={id}>{id}</code>)}
    </td>
  );
}

function ReportDownload({ path, name, label }: { path: string; name: string; label: string }) {
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState("");

  async function download() {
    setDownloading(true);
    setError("");
    try {
      const response = await request(path);
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = name;
      link.click();
      const revoke = URL.revokeObjectURL;
      window.setTimeout(() => revoke(url), 1000);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Download unavailable.");
    } finally {
      setDownloading(false);
    }
  }

  return <div>
    <button type="button" onClick={() => void download()} disabled={downloading}>
      {downloading ? "Downloading " + label + "…" : "Download " + label}
    </button>
    {error && <p role="alert">{label}: {error}</p>}
  </div>;
}

function ReportNarrative({ path }: { path: string }) {
  const [statements, setStatements] = useState<Statement[] | null>(null);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");

  async function generate() {
    setGenerating(true);
    setError("");
    setStatements(null);
    try {
      const response = await request(path, undefined, "POST");
      const result: { statements: Statement[] } = await response.json();
      setStatements(result.statements);
    } catch {
      setError("The evidence summary is unavailable. Try again.");
    } finally {
      setGenerating(false);
    }
  }

  return <section aria-label="Evidence summary">
    <button type="button" onClick={() => void generate()} disabled={generating}>
      {generating ? "Generating evidence summary…" : "Generate AI evidence summary"}
    </button>
    {error && <p role="alert">{error}</p>}
    {statements && (statements.length ? <ul>{statements.map((statement, index) => (
      <li key={index}>{statement.text} {statement.evidence_ids.map((id) => (
        <code key={id}>{id} </code>
      ))}</li>
    ))}</ul> : <p>No measured evidence is available for a summary.</p>)}
  </section>;
}

type Outcomes = {
  scope: { run_id: string; analysis_id: string };
  denominator: number;
  solved: number;
  rejected: number;
  kept_at_v0: number;
  still_open: number;
  units: {
    job_id: string; stage: string; selected: boolean; solved: boolean; kept_at_v0: boolean;
  }[];
};

const jobStages = new Set([
  "APPLICABLE", "REJECTED", "CONTEXT_REQUIRED", "UNVERIFIED", "TRANSPORT_UNAVAILABLE",
]);

function UnitOutcomes({ report }: { report: Report }) {
  const [data, setData] = useState<Outcomes | null>();
  const { analysis_id, run_id } = report;

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    request(analysisPath(analysis_id) + "/unit-outcomes", signal)
      .then((response) => response.json())
      .then((result: Outcomes) => {
        const { units, denominator, scope } = result;
        if (scope.run_id !== run_id || scope.analysis_id !== analysis_id
            || !Array.isArray(units) || !units.length || units.length !== denominator
            || new Set(units.map((u) => u.job_id)).size !== denominator
            || !units.every((u) => typeof u.job_id === "string" && /^job:[a-f0-9]{64}$/.test(u.job_id)
              && jobStages.has(u.stage) && typeof u.selected === "boolean"
              && (!u.selected || u.stage === "APPLICABLE") && (!u.solved || u.selected)
              && typeof u.solved === "boolean" && u.kept_at_v0 === !u.solved)
            || units.filter((u) => u.solved).length !== result.solved
            || units.filter((u) => u.stage === "REJECTED").length !== result.rejected
            || result.kept_at_v0 !== denominator - result.solved
            || result.still_open !== result.kept_at_v0) {
          throw new Error("Inconsistent unit evidence");
        }
        if (!signal.aborted) setData(result);
      })
      .catch(() => { if (!signal.aborted) setData(null); });
    return () => controller.abort();
  }, [analysis_id, run_id]);

  if (!data) return <p>{data === null
    ? "Unit outcomes are unavailable for this run." : "Loading unit outcomes..."}</p>;
  return <section aria-label="Unit outcomes">
    <h3>Unit outcomes</h3>
    <dl className="unit-counts">
      {Object.entries({
        Solved: data.solved, Rejected: data.rejected,
        "Kept at V0": data.kept_at_v0, "Still open": data.still_open,
      }).map(([label, count]) => <div key={label}>
        <dt>{label}</dt><dd>{count} / {data.denominator}</dd>
      </div>)}
    </dl>
    <details>
      <summary>View individual units</summary>
      <p>Rejected units also count as open and keep their original code.</p>
      <ul>{data.units.map((u) => <li key={u.job_id}>
        <code>{u.job_id}</code> {u.stage.replaceAll("_", " ")}
        {u.solved ? " (solved)" : " (kept at V0)"}
      </li>)}</ul>
    </details>
  </section>;
}

function ReportDetail({ report }: { report: Report }) {
  const path = analysisPath(report.analysis_id);
  return (
    <article aria-labelledby="report-title">
      <h2 id="report-title">Run report</h2>
      <p>{report.state.replaceAll("_", " ")} · <code>{report.run_id}</code></p>
      <p>Source version <code>{report.version_id}</code></p>
      <p>Project <code>{report.project_id}</code> · Revision <code>{report.source_revision}</code></p>
      <div className="history-actions">
        <ReportDownload path={path + "/report.html"} name="genesis-report.html" label="HTML" />
        <ReportDownload path={path + "/report.pdf"} name="genesis-report.pdf" label="PDF" />
        {report.zip_artifact_id && <ReportDownload label="final ZIP" name="final.zip" path={
          path + "/artifacts/" + encodeURIComponent(report.zip_artifact_id) + "/download"
        } />}
      </div>
      {report.narrative_available && <ReportNarrative path={path + "/report/narrative"} />}
      <div className="history-table" tabIndex={0} aria-label="Measurement comparison">
        <table>
          <caption>Before and after</caption>
          <thead><tr>
            <th scope="col">Measurement</th><th scope="col">Before</th><th scope="col">After</th>
            <th scope="col">Change (%)</th><th scope="col">Percentage points</th>
            <th scope="col">Comparison</th>
          </tr></thead>
          <tbody>{report.measurements.map((row) => (
            <tr key={row.label + (row.before.id ?? row.after.id ?? "")}>
              <th scope="row">{row.label}</th>
              <ObservationCell item={row.before} unit={row.unit} />
              <ObservationCell item={row.after} unit={row.unit} />
              <td>{display(row.percent_change, "%")}</td>
              <td>{display(row.percentage_points)}</td>
              <td>{row.reason ? <>Not comparable<small>{reasonText[row.reason]}</small></> : "Comparable"}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <h3>Recorded attempts</h3>
      {report.attempts.length ? <ul>{report.attempts.map((item) => (
        <li key={item.attempt_id}>
          {item.stage.replaceAll("_", " ")} · <time dateTime={item.created_at}>{item.created_at}</time>
          {" · "}{item.transport_failure_count} transport failures <code>{item.attempt_id}</code>
        </li>
      ))}</ul> : <p>No attempts recorded.</p>}
      <UnitOutcomes key={report.run_id} report={report} />
      <h3>New findings</h3>
      {report.new_quality_findings.length || report.new_security_finding_ids.length ? (
        <ul>
          {report.new_quality_findings.map((item) => <li key={item.evidence_id}>
            {item.tool.toUpperCase()} · {item.new_findings} new observations <code>{item.evidence_id}</code>
          </li>)}
          {report.new_security_finding_ids.map((id) => <li key={id}>Security · <code>{id}</code></li>)}
        </ul>
      ) : <p>No finding comparison evidence is available.</p>}
      <h3>Run timeline</h3>
      <ol>{report.timeline.map((event, index) => <li key={index}>
        {event.target_state.replaceAll("_", " ")} · <time dateTime={event.created_at}>{event.created_at}</time>
      </li>)}</ol>
    </article>
  );
}

export function History({ onClose, initialAnalysisId }: {
  onClose: () => void;
  initialAnalysisId: string | null;
}) {
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<Page | null>(null);
  const [pageError, setPageError] = useState("");
  const [selected, setSelected] = useState(initialAnalysisId);
  const [report, setReport] = useState<Report | null>(null);
  const [reportError, setReportError] = useState("");

  useEffect(() => {
    const abort = new AbortController();
    request("/api/analyses/history?offset=" + offset, abort.signal).then((result) => result.json())
      .then((data: Page) => { if (!abort.signal.aborted) setPage(data); })
      .catch((reason: Error) => { if (!abort.signal.aborted) setPageError(reason.message); });
    return () => abort.abort();
  }, [offset]);

  useEffect(() => {
    if (!selected) return;
    const abort = new AbortController();
    request(analysisPath(selected) + "/report", abort.signal).then((result) => result.json())
      .then((data: Report) => { if (!abort.signal.aborted) setReport(data); })
      .catch((reason: Error) => { if (!abort.signal.aborted) setReportError(reason.message); });
    return () => abort.abort();
  }, [selected]);

  function showPage(next: number) {
    setPage(null);
    setPageError("");
    setOffset(next);
  }

  return (
    <main className="report-history">
      <button type="button" onClick={onClose}>Back to workspace</button>
      <h1>History</h1>
      {pageError && <p role="alert">{pageError}</p>}
      {!page && !pageError && <p role="status">Loading runs…</p>}
      {page?.runs.length === 0 && <p>No runs available.</p>}
      {page && !!page.runs.length && <ul className="history-runs">
        {page.runs.map((item) => (
          <li key={item.run_id}>
            <button type="button" disabled={!item.report_available} aria-pressed={selected === item.analysis_id}
              onClick={() => {
                if (selected === item.analysis_id) return;
                setReport(null);
                setReportError("");
                setSelected(item.analysis_id);
              }}>
              <time dateTime={item.created_at}>{item.created_at}</time>
              <span>{item.state.replaceAll("_", " ")}{!item.report_available && " · Report expired"}</span>
              <code>{item.analysis_id}</code>
              <small>Source version <code>{item.version_id}</code></small>
            </button>
          </li>
        ))}
      </ul>}
      <div className="history-actions">
        {offset > 0 && <button type="button" onClick={() => showPage(offset - 20)}>Previous runs</button>}
        {page?.next_offset != null && <button type="button" onClick={() => showPage(page.next_offset!)}>
          More runs
        </button>}
      </div>
      {reportError && <p role="alert">{reportError}</p>}
      {selected && !report && !reportError && <p role="status">Loading run report…</p>}
      {report && <ReportDetail key={report.run_id} report={report} />}
    </main>
  );
}
