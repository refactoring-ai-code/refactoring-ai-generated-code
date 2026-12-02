import { useState, type FormEvent } from "react";
import { exchangeExplorerGrant } from "./liveAnalysis";

export function LiveWorkspaceForm({
  onOpen,
  onDemo,
  active,
  disabled,
}: {
  onOpen: (id: string) => void;
  onDemo: () => void;
  active: boolean;
  disabled: boolean;
}) {
  const [analysis, setAnalysis] = useState("");
  const [grant, setGrant] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);

  async function open(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const id = analysis.trim();
    const code = grant.trim();
    setGrant("");
    setError(false);
    setBusy(true);
    try {
      if (code) await exchangeExplorerGrant(code);
      onOpen(id);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="live-workspace-form" onSubmit={(event) => void open(event)}>
      <label>
        Analysis ID
        <input
          required
          value={analysis}
          placeholder="analysis:…"
          maxLength={137}
          onChange={(event) => setAnalysis(event.target.value)}
        />
      </label>
      <label>
        One-time access code
        <input
          type="password"
          autoComplete="off"
          value={grant}
          maxLength={43}
          onChange={(event) => setGrant(event.target.value)}
        />
      </label>
      <button className="primary-button" disabled={disabled || busy || !analysis.trim()}>
        {busy ? "Connecting…" : "Open live analysis"}
      </button>
      {active && (
        <button className="text-button" type="button" onClick={onDemo} disabled={disabled || busy}>
          Return to fixture
        </button>
      )}
      {error && <p role="alert">The access code is invalid or expired.</p>}
    </form>
  );
}
