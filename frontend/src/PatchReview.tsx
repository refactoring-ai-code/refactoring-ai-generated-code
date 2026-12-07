import { useEffect, useState } from "react";
import { PatchDiffPane } from "./PatchDiffPane";
import { preparePatchApproval, type CandidateReview, type PatchReviewData } from "./patchReviewModel";
import { loadPatchReviewFixture } from "./patchReviewFixture";

function CandidateDetails({ item }: { item: CandidateReview }) {
  const { candidate, finding, files } = item;
  const [path, setPath] = useState<string>();
  const file = files?.find((entry) => entry.path === path) ?? files?.[0];

  return (
    <section aria-label="Candidate details" className="patch-detail">
      <h3>{candidate.id}</h3>
      <dl className="patch-metadata">
        <dt>Finding</dt><dd>{candidate.target_finding_id}{finding && " · " + finding.rule_id}</dd>
        <dt>Job</dt><dd>{candidate.job_id}</dd>
        <dt>Attempt</dt><dd>{candidate.attempt_id}</dd>
        <dt>Model</dt><dd>{candidate.model.provider} / {candidate.model.model}
          {" · "}{candidate.model.revision ?? "Revision unavailable"}</dd>
        <dt>Technique</dt><dd>{candidate.technique}</dd>
        <dt>Behavior</dt><dd>{candidate.behavior_status}</dd>
        <dt>Quality</dt><dd>{candidate.quality_outcome}</dd>
        <dt>Security</dt><dd>{candidate.security_status}</dd>
      </dl>
      {candidate.rejection_reasons.length > 0 && <p>{candidate.rejection_reasons.join(" · ")}</p>}
      <h4>Changed files</h4>
      {file && files ? <>
        <div className="location-tabs patch-files" role="group" aria-label="Changed files">
          {files.map((entry) => <button key={entry.path} type="button"
            aria-pressed={file.path === entry.path} onClick={() => setPath(entry.path)}>{entry.path}</button>)}
        </div>
        <PatchDiffPane file={file} />
      </> : <p>Diff artifact unavailable for this candidate.</p>}
      <div className="patch-evidence">
        <section>
          <h4>Attempt history</h4>
          <ul>{item.attempts.map((entry) => <li key={entry.id}>
            {entry.number} · {entry.id} · {entry.execution_status}
            {entry.failure_kind && " · " + entry.failure_kind}
          </li>)}</ul>
          {!item.attempts.length && <p>Attempt records unavailable.</p>}
        </section>
        <section>
          <h4>Validation and tests</h4>
          {!item.validations.length && <p>Candidate validation unavailable.</p>}
          {item.validations.length > 0 && <ul>{item.validations.map((entry) => <li key={entry.id}>
            {entry.id} · {entry.execution_status} · Build {entry.build_status}
            {entry.behavior_reason && " · " + entry.behavior_reason}
            {entry.quality_reason && " · " + entry.quality_reason}
            {entry.security_reason && " · " + entry.security_reason}
          </li>)}</ul>}
          {item.tests.length ? <ul>{item.tests.map((entry) => <li key={entry.id}>
            {entry.id} · {entry.outcome} · {entry.passed === null || entry.total === null ? "Counts unavailable"
              : entry.passed + "/" + entry.total + " passed · " + (entry.skipped ?? "Unknown") + " skipped"}
            {" · "}{entry.suite_id}
          </li>)}</ul> : <p>Frozen test results unavailable.</p>}
        </section>
        <section>
          <h4>Evidence references</h4>
          {item.evidence.length ? <ul>{item.evidence.map((entry) => <li key={entry.id}>
            {entry.id} · {entry.verification} · {entry.tool.tool_id}
            {" · "}{entry.artifact_id}
          </li>)}</ul> : <p>Evidence records unavailable.</p>}
        </section>
      </div>
    </section>
  );
}

function ReviewSnapshot({ data }: { data: PatchReviewData }) {
  const [activeId, setActiveId] = useState(data.candidates[0]?.candidate.id);
  const [chosen, setChosen] = useState<string[]>([]);
  const [preview, setPreview] = useState(false);
  const [approved, setApproved] = useState<ReturnType<typeof preparePatchApproval>>(null);
  const active = data.candidates.find((item) => item.candidate.id === activeId);
  const selected = chosen.filter((id) => preparePatchApproval(data, [id]));
  const proposal = preparePatchApproval(data, selected);

  function exportDraft(item: CandidateReview) {
    const body = new Blob([JSON.stringify({
      kind: "PATCH_REVIEW_DRAFT",
      snapshotId: data.snapshot.id,
      scope: data.snapshot.scope,
      patchId: item.candidate.id,
      attemptId: item.candidate.attempt_id,
      jobId: item.candidate.job_id,
      reviewStatus: item.status,
      combinedValidation: "NOT_RUN",
    }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(body);
    const link = document.createElement("a");
    link.href = url;
    link.download = "patch-review-draft.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  return <>
    <p className="patch-context">
      <code>{data.snapshot.scope.run_id}</code> · <code>{data.snapshot.id}</code>
    </p>
    <div className="patch-layout">
      <section className="patch-candidates" aria-label="Patch candidates">
        <h3>Candidates</h3>
        {!data.candidates.length && <p>No candidates in this snapshot.</p>}
        {data.candidates.map((item, index) => {
          const id = item.candidate.id;
          const reasonId = "patch-choice-reason-" + index;
          return <article key={id} className="patch-choice">
            <button type="button" className="inspect-button" aria-pressed={activeId === id}
              onClick={() => setActiveId(id)}><strong>{id}</strong><span>{item.status}</span></button>
            <label className="choice">
              <input type="checkbox" aria-label={"Select " + id} aria-describedby={reasonId}
                disabled={Boolean(item.blocker || approved)} checked={selected.includes(id)}
                onChange={() => {
                  setPreview(false);
                  setChosen((ids) => ids.includes(id) ? ids.filter((value) => value !== id) : [...ids, id]);
                }} />
              <span>Include in approval</span>
            </label>
            <p id={reasonId}>{item.blocker ?? "Eligible for fixture approval."}</p>
          </article>;
        })}
      </section>
      {active && <CandidateDetails key={active.candidate.id} item={active} />}
    </div>
    <section className="patch-actions" aria-label="Normal patch approval">
      <h3>Normal patch approval</h3>
      <p aria-live="polite">Selected patch IDs{selected.length ? " · " + selected.join(", ") : " · None"}</p>
      <button type="button" className="primary-button" disabled={!proposal || !!approved}
        aria-expanded={preview} onClick={() => setPreview((shown) => !shown)}>Review selected patches</button>
      {preview && proposal && !approved && <div className="patch-confirmation">
        <p>Confirm these IDs for the current fixture snapshot. Combined validation is pending.</p>
        <button type="button" className="primary-button" onClick={() => {
          setApproved(preparePatchApproval(data, selected));
          setPreview(false);
        }}>Confirm fixture approval</button>
      </div>}
      {approved && <p role="status">Fixture approval prepared for {approved.selectedPatchIds.join(", ")}.
        {" "}Combined validation · NOT_RUN.</p>}
    </section>
    {active && <section className="patch-actions patch-draft" aria-label="Draft export">
      <h3>Draft export</h3>
      <p>Download a JSON review receipt for {active.candidate.id}. Combined validation · NOT_RUN.</p>
      <button type="button" className="text-button" onClick={() => exportDraft(active)}>Export draft metadata</button>
    </section>}
  </>;
}

export function PatchReview() {
  const [revision, setRevision] = useState(0);
  const [loaded, setLoaded] = useState<{ revision: number; data: PatchReviewData | null }>();
  useEffect(() => {
    let active = true;
    loadPatchReviewFixture(revision).then((data) => {
      if (active) setLoaded({ revision, data });
    }).catch(() => {
      if (active) setLoaded({ revision, data: null });
    });
    return () => { active = false; };
  }, [revision]);

  return (
    <section id="patch-review" className="patch-review" aria-labelledby="patch-review-heading">
      <div className="patch-heading">
        <div>
          <h2 id="patch-review-heading">Second approval · Patch review</h2>
          <p>Synthetic CIR 1.0.0 fixture. Approval is prepared locally.</p>
        </div>
        <button type="button" className="text-button" onClick={() => setRevision((value) => value + 1)}>
          Reload approval snapshot
        </button>
      </div>
      {loaded?.revision !== revision ? <p role="status">Checking patch evidence…</p>
        : loaded.data ? <ReviewSnapshot key={loaded.data.snapshot.id} data={loaded.data} />
          : <p role="alert">The patch review fixture could not be loaded.</p>}
    </section>
  );
}
