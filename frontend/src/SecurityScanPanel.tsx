import { useState, type FormEvent } from "react";

type Scanner = {
  tool: { tool_id: string; version: string | null };
  status: string;
  reason: string | null;
  in_scope_files: number;
  out_of_scope_files: number;
};
type Finding = {
  id: string;
  rule_id: string;
  tool: string;
  excerpt: string;
  eligibility_reason: string;
};
const formLayout = { display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 } as const;
const inputLayout = { maxWidth: "100%" };

type Scan = {
  status: "FINDINGS" | "CLEAN" | "INCOMPLETE";
  scanners: Scanner[];
  findings: Finding[];
  intake_exclusions: number;
  prompt: string;
  report_pdf: string;
};

async function post(path: string, body?: object) {
  const response = await fetch(path, {
    method: "POST",
    credentials: "same-origin",
    cache: "no-store",
    ...(body && {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  });
  if (!response.ok) throw new Error(String(response.status));
  return response;
}

export function SecurityScanPanel() {
  const [connected, setConnected] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [scan, setScan] = useState<Scan | null>(null);

  async function connect(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const grant = String(new FormData(form).get("grant") ?? "");
    form.reset();
    setPending(true);
    setError("");
    setScan(null);
    try {
      await post("/api/security/session", { grant });
      setConnected(true);
    } catch {
      setConnected(false);
      setError("The connection code is invalid, expired, or unavailable.");
    } finally {
      setPending(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const version = String(new FormData(event.currentTarget).get("version") ?? "").trim();
    if (!/^version:[0-9a-f]{32}$/.test(version)) {
      setError("Enter the snapshot version ID issued when the source was uploaded.");
      return;
    }
    setPending(true);
    setError("");
    setScan(null);
    try {
      const response = await post(`/api/versions/${encodeURIComponent(version)}/security-scan`);
      setScan((await response.json()) as Scan);
    } catch (cause) {
      if (cause instanceof Error && cause.message === "401") {
        setConnected(false);
        setError("The session expired. Connect again with a new code.");
      } else {
        setError("The snapshot is unavailable or the scan could not be verified.");
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="fixture-banner" aria-labelledby="security-scan-title">
      <div>
        <h2 id="security-scan-title">Security scan</h2>
        <p>Scan an uploaded source snapshot for findings that need manual review.</p>
        {!connected ? (
          <form onSubmit={connect} aria-describedby="security-scan-code-help" style={formLayout}>
            <p id="security-scan-code-help" style={{ flexBasis: "100%" }}>
              Use a connection code issued by your source intake operator.
            </p>
            <label htmlFor="security-scan-grant">Single-use connection code</label>{" "}
            <input
              name="grant"
              id="security-scan-grant"
              type="password"
              minLength={43}
              maxLength={43}
              autoComplete="off"
              style={inputLayout}
              required
            />{" "}
            <button className="primary-button" type="submit" disabled={pending}>Connect</button>
          </form>
        ) : (
          <form onSubmit={submit} style={formLayout}>
            <label htmlFor="security-scan-version">Snapshot version ID</label>
            <input
              name="version" id="security-scan-version" autoComplete="off" size={42}
              style={inputLayout} required
            />
            <button className="primary-button" type="submit" disabled={pending}>
              Run security scan
            </button>
          </form>
        )}
        {pending && <p role="status">Working…</p>}
        {error && <p role="alert">{error}</p>}
        {scan && (
          <div aria-label="Security scan results">
            <p role="status">Scan result: {scan.status}</p>
            <p>Files excluded during source intake: {scan.intake_exclusions}</p>
            <ul>
              {scan.scanners.map((scanner) => (
                <li key={scanner.tool.tool_id}>
                  {scanner.tool.tool_id} {scanner.tool.version} · {scanner.status} ·{" "}
                  {scanner.in_scope_files} in scope, {scanner.out_of_scope_files} outside scope
                  {scanner.reason && ` · ${scanner.reason}`}
                </li>
              ))}
            </ul>
            {scan.findings.length > 0 && (
              <>
                <p>{scan.findings[0].eligibility_reason}</p>
                <ul aria-label="Security findings">
                  {scan.findings.map((finding) => (
                    <li key={finding.id}>{finding.tool} · {finding.rule_id} · {finding.excerpt}</li>
                  ))}
                </ul>
              </>
            )}
            <details>
              <summary>Security review prompt</summary>
              <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{scan.prompt}</pre>
            </details>
            {/^[A-Za-z0-9+/]+={0,2}$/.test(scan.report_pdf) && (
              <a
                href={`data:application/pdf;base64,${scan.report_pdf}`}
                download="genesis-security-review.pdf"
              >
                Download security report (PDF)
              </a>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
