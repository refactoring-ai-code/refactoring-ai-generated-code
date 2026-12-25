"""Produce a source-bound, unapplied patch candidate for a scheduled quality finding."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import PurePosixPath
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.analyzers.local_llm.context import SENSITIVE
from backend.analyzers.security.pipeline import MASK
from backend.core.schemas.coordinates import source_offsets
from backend.core.schemas.models import (
    Artifact,
    Attempt,
    Finding,
    ModelProvenance,
    PatchCandidate,
    SourceLocation,
)
from backend.core.schemas.patch_jobs import VERSION, Generated, Proposal, Target, ToolCandidate
from backend.core.schemas.validation import PatchPolicy, validate_patch_bundle
from backend.core.workflow import utc_now

from .conflicts import Job
from .context.gate1 import ApprovedSelection
from .patch_scope import Limits, Source, redact_source, source_allowed, validate_diff
from .providers import Failure, GenerationFailed, Provider
from .retry.feedback import GenerationAttempt
from .unit_scope import unit_diff, unit_source


class _Replacement(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    replacement: str = Field(min_length=1, max_length=48_000)
    explanation: str = Field(min_length=1, max_length=2048)


class _MultiReplacement(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    replacements: list[str] = Field(min_length=2, max_length=6)
    explanation: str = Field(min_length=1, max_length=2048)


class _Proposal(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    diff: str = Field(min_length=1, max_length=48_000)
    explanation: str = Field(min_length=1, max_length=2048)


@dataclass(frozen=True, slots=True)
class Egress:
    provider: str
    max_prompt_tokens: int = 6_000
    max_completion_tokens: int = 800

    def __post_init__(self):
        if any(
            type(value) is not int or value <= 0
            for value in (self.max_prompt_tokens, self.max_completion_tokens)
        ):
            raise ValueError("Provider token limits must be positive integers.")


@dataclass(frozen=True, slots=True, repr=False)
class PatchDraft:
    candidate: PatchCandidate
    attempt: Attempt
    artifact: Artifact
    diff: bytes
    explanation: str
    prompt_tokens: int
    completion_tokens: int
    response_sha256: str
    members: tuple[str, ...] = ()
    proposal: Proposal | None = None


@dataclass(frozen=True, slots=True)
class PatchOutcome:
    failure: Failure | None = None
    retry_after: int | None = None
    http_status: int | None = None
    draft: PatchDraft | None = field(default=None, repr=False)


def _record_masks(
    finding_records: dict, paths: set[str], reviewed_masks: dict[str, frozenset[int]],
) -> dict[str, set[int]]:
    masks = {path: set(reviewed_masks.get(path, ())) for path in paths}
    for record in finding_records.values():
        if not isinstance(record, Finding) or record.tool.tool_id != "gitleaks":
            continue
        for loc_id in record.location_ids:
            loc = finding_records[loc_id]
            if loc.path not in paths:
                continue
            if loc.resolution != "RESOLVED":
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            last_line = loc.end_line - int(loc.end_column == 1)
            masks[loc.path].update(range(loc.start_line, last_line + 1))
    return masks


class PatchManager:
    """Trusted, in-process generator. The provider never sets a repository path."""

    def __init__(
        self,
        approval: ApprovedSelection,
        provider: Provider,
        egress: Egress,
        *,
        cloud_consent: bool,
        limits: Limits,
        protected_paths: tuple[str, ...],
        reviewed_masks: dict[str, frozenset[int]],
    ):
        self._approval = approval
        self._provider = provider
        self._egress = egress
        self._cloud_consent = cloud_consent is True
        self._limits = limits
        self._policy_protected = PatchPolicy(approval.bundle.scope, (), (), ()).protected_paths
        self._policy_protected += protected_paths
        self._masks = reviewed_masks

    def _prepare(
        self, job: Job, workspace_sources: dict[str, bytes],
        attempt: GenerationAttempt | None,
    ) -> tuple[str, dict[str, Source]]:
        if not self._cloud_consent or self._provider.name != self._egress.provider:
            raise GenerationFailed(Failure.EGRESS_DENIED)
        if (
            job.masked_payload is None
            or job.finding_id not in self._approval.selection.selected_finding_ids
        ):
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)

        identities = {file.path: file for file in self._approval.bundle.files}
        records = {record.id: record for record in self._approval.bundle.records}
        finding = records[job.finding_id]
        if not isinstance(finding, Finding) or finding.classification != "QUALITY_REFACTOR":
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        paths = set(job.read_paths) | set(job.write_paths)
        included = {
            path for path in paths
            if path in identities and source_allowed(identities[path], self._policy_protected)
        }
        if not included or included != paths or not job.write_paths:
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        # Bounded workers never send frozen test bodies or policy files.
        if len(included) > 18:
            raise GenerationFailed(Failure.TOKEN_LIMIT)

        masks = _record_masks(records, included, self._masks)
        aliases, inputs, allowed = {}, [], {}
        for number, path in enumerate(sorted(included)):
            raw = workspace_sources.get(path)
            if raw is None or raw != self._approval.sources.get(path):
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            source = redact_source(identities[path], raw, frozenset(masks[path]))
            alias = f"source-{number}" + PurePosixPath(path).suffix.casefold()
            aliases[path] = alias
            writable = path in job.write_paths
            inputs.append({"alias": alias, "lines": source.masked_lines, "writable": writable})
            if writable:
                allowed[alias] = source

        targets = []
        for loc_id in finding.location_ids:
            loc = records[loc_id]
            if (
                not isinstance(loc, SourceLocation) or loc.resolution != "RESOLVED"
                or aliases.get(loc.path) not in allowed
            ):
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            targets.append({"alias": aliases[loc.path], "from": loc.start_line, "to": loc.end_line})
        if not targets:
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)

        # Registry rules are short IDs. Arbitrary rule text never goes to the provider.
        rule = finding.rule_id
        if not rule or not rule.isascii() or SENSITIVE.search(rule) or len(rule) > 96:
            rule = "approved-quality-refactoring"
        payload = {
            "rule": rule,
            "targets": targets,
            "files": inputs,
            "max_changed_lines": self._limits.changed_lines,
            "max_changed_files": self._limits.files,
        }
        if attempt is not None and attempt.previous is not None:
            payload["correction"] = {
                "previous_attempt": attempt.number - 1,
                **attempt.previous.for_provider(),
            }
        prompt = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        if len(prompt.encode("utf-8")) > self._egress.max_prompt_tokens:
            raise GenerationFailed(Failure.TOKEN_LIMIT)
        return prompt, allowed

    def _unit_request(self, job, sources, attempt):
        if not self._cloud_consent or self._provider.name != self._egress.provider:
            raise GenerationFailed(Failure.EGRESS_DENIED)
        location = job.unit
        if (not location or not job.masked_payload or location.path not in job.write_paths
                or job.finding_id != job.members[0]
                or not set(job.members) <= set(self._approval.selection.selected_finding_ids)):
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        path = location.path
        files = {item.path: item for item in self._approval.bundle.files}
        raw = sources.get(path)
        if raw is None or raw != self._approval.sources.get(path) or path not in files:
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        records = {r.id: r for r in self._approval.bundle.records}
        masks = _record_masks(records, {path}, self._masks)
        source = redact_source(files[path], raw, frozenset(masks[path]))
        code = unit_source(source, location, self._policy_protected)
        rules = []
        for identifier in job.members:
            target = records[identifier]
            if not isinstance(target, Finding) or target.classification != "QUALITY_REFACTOR":
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            for ref in target.location_ids:
                item = records[ref]
                if (item.resolution != "RESOLVED" or item.file_id != location.file_id
                        or (item.start_line, item.start_column)
                        < (location.start_line, location.start_column)
                        or (item.end_line, item.end_column)
                        > (location.end_line, location.end_column)):
                    raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            rule = target.rule_id
            rules.append(rule if rule and rule.isascii() and len(rule) <= 96
                         and not SENSITIVE.search(rule) else "approved-quality-refactoring")
        payload = {"unit": code, "rules": rules, "context": json.loads(job.masked_payload)}
        if attempt and attempt.previous:
            payload["correction"] = attempt.previous.for_provider()
        prompt = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        if len(prompt.encode()) > self._egress.max_prompt_tokens:
            raise GenerationFailed(Failure.TOKEN_LIMIT)
        return prompt, {"source-0" + PurePosixPath(path).suffix: source}

    def _expression_request(self, job, sources, attempt):
        import ast

        from .job_proposal import _file_expression

        if not self._cloud_consent or self._provider.name != self._egress.provider:
            raise GenerationFailed(Failure.EGRESS_DENIED)
        records = {r.id: r for r in self._approval.bundle.records}
        finding = records[job.finding_id]
        if (not job.masked_payload or job.members != (finding.id,)
                or finding.id not in self._approval.selection.selected_finding_ids
                or finding.classification != "QUALITY_REFACTOR" or finding.rule_id != "E712"
                or finding.tool.tool_id != "ruff" or len(finding.location_ids) != 1):
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        loc = records[finding.location_ids[0]]
        path = loc.path
        raw = sources.get(path)
        file = next((f for f in self._approval.bundle.files if f.id == loc.file_id), None)
        if (not raw or raw != self._approval.sources.get(path) or path not in job.write_paths
                or not file or file.path != path or not path.endswith(".py")
                or loc.start_line != loc.end_line or loc.resolution != "RESOLVED"
                or not source_allowed(file, self._policy_protected)):
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        masks = _record_masks(records, {path}, self._masks)
        source = redact_source(file, raw, frozenset(masks[path]))
        left, right = source_offsets(loc, raw)
        value = raw.decode()[left:right]
        if (source.lines[loc.start_line - 1] != source.masked_lines[loc.start_line - 1]
                or not value.isascii() or len(value) > 1024 or SENSITIVE.search(value)):
            raise GenerationFailed(Failure.EGRESS_DENIED)
        # Check the exact module assignment before dispatch. No calls, literals
        # containing strings, surrounding declarations or other lines may leave.
        _file_expression(raw, loc, "True")
        try:
            node = ast.parse(value, mode="eval").body
        except (SyntaxError, RecursionError):
            raise GenerationFailed(Failure.CONTEXT_REQUIRED) from None
        if not (isinstance(node, ast.Compare) and len(node.ops) == 1
                and isinstance(node.ops[0], (ast.Eq, ast.NotEq))
                and isinstance(node.left, (ast.Name, ast.Constant))
                and all(type(n.value) is bool for n in ast.walk(node)
                        if isinstance(n, ast.Constant))
                and isinstance(node.comparators[0], ast.Constant)
                and "#" not in value and chr(92) not in value):
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        payload = {"expression": value, "rules": ["E712"]}
        if attempt and attempt.previous:
            payload["correction"] = attempt.previous.for_provider()
        prompt = json.dumps(payload, separators=(",", ":"))
        if len(prompt.encode()) > self._egress.max_prompt_tokens:
            raise GenerationFailed(Failure.TOKEN_LIMIT)
        return prompt, {path: source}, loc.id

    def _multi_request(self, job, sources, attempt):
        from .context.graph import SymbolIndex

        if not self._cloud_consent or self._provider.name != self._egress.provider:
            raise GenerationFailed(Failure.EGRESS_DENIED)
        catalog = job.multi_catalog
        selection = self._approval.selection
        if (not job.masked_payload or catalog.scope != self._approval.bundle.scope
                or job.members != (job.finding_id,)
                or job.finding_id not in selection.selected_finding_ids):
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        records = {r.id: r for r in self._approval.bundle.records}
        finding = records[job.finding_id]
        if (finding.classification != "QUALITY_REFACTOR" or not finding.rule_id
                or not finding.rule_id.isascii() or SENSITIVE.search(finding.rule_id)):
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        index = SymbolIndex(catalog)
        files = {f.path: f for f in self._approval.bundle.files}
        masks = _record_masks(records, set(job.write_paths), self._masks)
        units, allowed = {}, {}
        for key in finding.location_ids:
            loc = records[key]
            path = loc.path
            if (path not in job.write_paths or path not in sources
                    or sources[path] != self._approval.sources.get(path)):
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            symbol = index.enclosing(loc, sources[path])
            if symbol is None:
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            source = redact_source(files[path], sources[path], frozenset(masks[path]))
            allowed[path] = source
            units[symbol.id] = unit_source(
                source, index.locations[symbol.location_id], self._policy_protected,
            )
        if not 2 <= len(units) <= 6 or len(allowed) > self._limits.files:
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        ids = sorted(units)
        # The focused contexts share a snapshot, evidence and dependency graph.
        # Send identical metadata once, retaining target-specific roles in order.
        contexts = json.loads(job.masked_payload)
        if len(contexts) != len(ids):
            raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        shared = {}
        for key in ("scope", "dependencies"):
            if all(c[key] == contexts[0][key] for c in contexts):
                shared[key] = contexts[0][key]
                for context in contexts:
                    del context[key]
        roles = [c["references"] for c in contexts]
        shared["references"] = {
            key: value for key, value in roles[0].items()
            if key != "target" and all(r.get(key) == value for r in roles)
        }
        for role in roles:
            for key in shared["references"]:
                del role[key]
        payload = {"units": [units[i] for i in ids], "rules": [finding.rule_id],
                   "shared_context": shared, "context": contexts}
        if attempt and attempt.previous:
            payload["correction"] = attempt.previous.for_provider()
        prompt = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        if len(prompt.encode()) > self._egress.max_prompt_tokens:
            raise GenerationFailed(Failure.TOKEN_LIMIT)
        return prompt, allowed, ids

    def _provenance(self):
        return ModelProvenance(
            provider=self._provider.name, model=self._provider.model, revision=None,
            revision_reason="Provider did not publish an exact model revision.",
            settings={
                "max_prompt_tokens": self._egress.max_prompt_tokens,
                "max_completion_tokens": self._egress.max_completion_tokens,
            },
            settings_reason=None,
        )

    async def generate(
        self, job: Job, workspace_sources: dict[str, bytes], *,
        attempt: GenerationAttempt | None = None,
        mark_dispatch: Callable[[], None] | None = None,
    ) -> PatchDraft:
        if job.tool_fix:
            from .job_proposal import tool_correction

            if job.members != (job.finding_id,):
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            receipt, diff, changes = tool_correction(self._approval, job.finding_id, self._masks)
            path = receipt.targets[0].path
            entry = next(f for f in self._approval.bundle.files if f.path == path)
            if (path not in job.write_paths or not source_allowed(entry, self._policy_protected)
                    or workspace_sources.get(path) != self._approval.sources[path]):
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            if mark_dispatch is not None:
                mark_dispatch()
            allowed = {path: redact_source(entry, workspace_sources[path], frozenset())}
            return self._draft(job, allowed, diff, changes, None, None, attempt, tool=receipt)
        if job.expression:
            prompt, allowed, location_id = self._expression_request(job, workspace_sources, attempt)
            generate = getattr(self._provider, "generate_expression", None)
            if generate is None:
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        elif job.multi_catalog:
            prompt, allowed, ids = self._multi_request(job, workspace_sources, attempt)
            generate = getattr(self._provider, "generate_units", None)
            if generate is None:
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        elif job.members:
            prompt, allowed = self._unit_request(job, workspace_sources, attempt)
            generate = getattr(self._provider, "generate_unit", None)
            if generate is None:
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
        else:
            prompt, allowed = self._prepare(job, workspace_sources, attempt)
            generate = self._provider.generate
        if mark_dispatch is not None:
            mark_dispatch()
        response = await generate(
            prompt,
            max_prompt_tokens=self._egress.max_prompt_tokens,
            max_completion_tokens=self._egress.max_completion_tokens,
        )
        if (
            type(response.prompt_tokens) is not int
            or not 0 < response.prompt_tokens <= self._egress.max_prompt_tokens
            or type(response.completion_tokens) is not int
            or not 0 < response.completion_tokens <= self._egress.max_completion_tokens
            or not isinstance(response.response_id, str) or not response.response_id
        ):
            raise GenerationFailed(Failure.INVALID_RESPONSE)
        try:
            schema = _Replacement if job.members else _Proposal
            if job.multi_catalog:
                schema = _MultiReplacement
            proposal = schema.model_validate_json(response.content)
            if (
                not proposal.explanation.strip() or SENSITIVE.search(proposal.explanation)
                or MASK in proposal.explanation
            ):
                raise ValueError
            proposal.explanation.encode("utf-8")
        except (ValidationError, ValueError):
            raise GenerationFailed(Failure.INVALID_RESPONSE) from None
        if job.expression:
            from .job_proposal import _build

            receipt, diff, changes = _build(
                self._approval, job.finding_id, negotiated=VERSION, masks=self._masks,
                model=self._provenance(), replacements={location_id: proposal.replacement},
                limits=self._limits,
            )
            return self._draft(job, allowed, diff, changes, proposal, response, attempt,
                               multi=receipt)
        if job.multi_catalog:
            from .job_proposal import _build

            if len(proposal.replacements) != len(ids):
                raise GenerationFailed(Failure.INVALID_PATCH)
            catalog = ApprovedSelection(
                job.multi_catalog, self._approval.selection, self._approval.sources,
            )
            receipt, diff, changes = _build(
                catalog, job.finding_id, negotiated=VERSION, masks=self._masks,
                model=self._provenance(), replacements=dict(zip(ids, proposal.replacements,
                                                                 strict=True)), limits=self._limits,
            )
            return self._draft(job, allowed, diff, changes, proposal, response, attempt,
                               multi=receipt)
        if job.members:
            diff, changes = unit_diff(
                next(iter(allowed.values())), job.unit, proposal.replacement,
                self._policy_protected, self._limits,
            )
        else:
            diff, changes = validate_diff(proposal.diff, allowed, self._limits)
        return self._draft(job, allowed, diff, changes, proposal, response, attempt)

    def _draft(self, job, allowed, diff, changes, proposal, response, slot, *,
               tool=None, multi=None) -> PatchDraft:
        bundle = self._approval.bundle
        nonce = uuid4().hex if slot is None else slot.id.removeprefix("attempt:")
        attempt = Attempt(
            id="attempt:" + nonce, job_id=job.id, number=1 if slot is None else slot.number,
            started=True,
            execution_status="COMPLETED", reason=None, failure_kind=None,
            evidence_ids=[], artifact_ids=["artifact:" + nonce],
        )
        artifact = Artifact(
            id="artifact:" + nonce, sha256=sha256(diff).hexdigest(),
            media_type="text/x-diff", redaction="MASKED",
        )
        allowed_paths = sorted(source.file.path for source in allowed.values())
        candidate_type = ToolCandidate if tool else PatchCandidate
        candidate = candidate_type(
            id="patch:" + nonce, kind="PatchCandidate",
            schema_version=VERSION if tool else "1.0.0",
            scope=bundle.scope, subject_sha256=bundle.scope.baseline_sha256, recorded_at=utc_now(),
            job_id=job.id, attempt_id=attempt.id, selection_id=self._approval.selection.id,
            target_finding_id=job.finding_id, technique="QUALITY_REFACTOR",
            diff_artifact_id=artifact.id, diff_sha256=artifact.sha256,
            output_snapshot_sha256=None, output_manifest_artifact_id=None,
            output_snapshot_reason="Candidate has not been materialized.",
            allowed_paths=allowed_paths, changed_files=changes,
            **({"proposal": tool} if tool else {}),
            model=None if tool else self._provenance(),
            validation_ids=[], security_finding_ids=[], security_status="NOT_RUN",
            behavior_status="UNVERIFIED", quality_outcome="NOT_COMPARABLE",
            applicability="UNVERIFIED", rejection_reasons=["Candidate validation is pending."],
            confidence={"value": None, "reason": "Candidate has not been independently validated."},
        )
        policy = PatchPolicy(
            bundle.scope, tuple(allowed_paths), tuple(bundle.files),
            tuple(bundle.test_suites), self._policy_protected,
        )
        validate_patch_bundle(bundle.model_copy(update={
            "records": [*bundle.records, candidate], "attempts": [*bundle.attempts, attempt],
            "artifacts": [*bundle.artifacts, artifact],
        }), patch_policy=policy)
        if tool:
            return PatchDraft(candidate, attempt, artifact, diff, "Remove unused import with Ruff.",
                              0, 0, artifact.sha256, job.members, tool)
        receipt = multi
        if job.members and multi is None:
            loc = job.unit
            if loc is None or not job.target_symbol_id:
                raise GenerationFailed(Failure.CONTEXT_REQUIRED)
            start, end = source_offsets(loc, self._approval.sources[loc.path])
            receipt = Proposal(
                schema_version=VERSION, scope=bundle.scope, selection_id=candidate.selection_id,
                job_id=job.id, finding_ids=sorted(job.members), diff_sha256=artifact.sha256,
                origin=Generated(kind="MODEL", model=candidate.model),
                targets=[Target(path=loc.path, file_sha256=loc.file_sha256, location_id=loc.id,
                                symbol_id=job.target_symbol_id, start=start, end=end)],
            )
        return PatchDraft(
            candidate, attempt, artifact, diff, proposal.explanation,
            response.prompt_tokens, response.completion_tokens,
            sha256(response.response_id.encode("utf-8")).hexdigest(),
            job.members, receipt,
        )
