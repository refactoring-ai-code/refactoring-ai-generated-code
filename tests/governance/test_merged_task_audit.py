"""Regression tests for a read-only audit of an already merged task."""

import base64
import copy
import json
import unittest

from test_gate import API, PLAN
from gate import Rejected, evaluate, historical_json, verify_merged_revision


BASE, HEAD, MERGE, MAIN = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)


class MergedTaskAPI(API):
    repo = PLAN["repository"]

    def __init__(self):
        super().__init__()
        self.pr.update(state="closed", merge_commit_sha=MERGE)
        self.pr["base"]["sha"] = BASE
        self.pr["head"]["sha"] = HEAD
        self.issue = {"state": "open"}
        self.files.extend([
            {"filename": "report.md"},
            {"filename": "docs/F00-PLAN.md"},
        ])
        self.pr["changed_files"] = len(self.files)
        self.parents = [BASE, HEAD]
        self.signature = {"verified": True, "reason": "valid"}
        self.head_tree = "1" * 40
        self.ancestry = {"status": "ahead", "merge_base_commit": {"sha": BASE}}
        self.comparison = {"status": "ahead", "merge_base_commit": {"sha": MERGE}}
        self.checks.append({
            "name": "pilot-checks", "status": "completed", "conclusion": "success",
            "app": {"slug": "github-actions"},
        })
        self.checked_revisions = []

    def call(self, path, **kwargs):
        if path == f"/git/commits/{MERGE}":
            return {"parents": [{"sha": sha} for sha in self.parents],
                    "tree": {"sha": "1" * 40}, "verification": self.signature}
        if path == f"/git/commits/{HEAD}":
            return {"tree": {"sha": self.head_tree}}
        if path == f"/compare/{BASE}...{HEAD}":
            return self.ancestry
        if path == f"/compare/{MERGE}...{MAIN}":
            return self.comparison
        if path == f"/contents/.github/task-plan.json?ref={BASE}":
            data = base64.encodebytes(json.dumps(PLAN).encode()).decode()
            return {"encoding": "base64", "content": data}
        return super().call(path, **kwargs)

    def pages(self, path, key=None):
        if "/check-runs" in path:
            self.checked_revisions.append(path.split("/")[2])
        return super().pages(path, key)


class MergedTaskAuditTests(unittest.TestCase):
    def setUp(self):
        self.api = MergedTaskAPI()

    def verify_merge(self, head=HEAD, merge=MERGE):
        return verify_merged_revision(self.api.pr, head, merge, MAIN, self.api)

    def test_exact_merge_uses_original_base_with_main_ahead(self):
        self.assertEqual(BASE, self.verify_merge())
        self.assertEqual(PLAN, historical_json(self.api, ".github/task-plan.json", BASE))
        self.assertIn("all 0", evaluate(self.api.pr, PLAN, {}, self.api, merged_ci=True))
        self.assertEqual([HEAD, MERGE], self.api.checked_revisions)

    def test_signed_squash_requires_exact_tree_and_current_main_history(self):
        self.api.parents = [BASE]
        self.assertEqual(BASE, self.verify_merge())
        self.api.comparison["status"] = "diverged"
        with self.assertRaisesRegex(Rejected, "outside current main"):
            self.verify_merge()

    def test_squash_rejects_wrong_base_signature_tree_or_ancestry(self):
        for field, value, reason in (
            ("parents", [HEAD], "parents"),
            ("signature", {}, "signature"),
            ("signature", {"verified": False, "reason": "valid"}, "signature"),
            ("head_tree", "2" * 40, "tested tree"),
            ("ancestry", {"status": "diverged"}, "descend"),
            ("ancestry", {"status": "ahead", "merge_base_commit": {"sha": MAIN}}, "descend"),
        ):
            with self.subTest(field=field, value=value):
                self.api = MergedTaskAPI()
                self.api.parents = [BASE]
                setattr(self.api, field, value)
                with self.assertRaisesRegex(Rejected, reason):
                    self.verify_merge()

    def test_open_or_unmerged_pr_cannot_claim_recovery(self):
        self.api.pr["state"] = "open"
        with self.assertRaisesRegex(Rejected, "not merged"):
            self.verify_merge()
        self.api.pr.update(state="closed", merged_at=None)
        with self.assertRaisesRegex(Rejected, "not merged"):
            self.verify_merge()

    def test_rejects_wrong_head_or_merge(self):
        with self.assertRaisesRegex(Rejected, "head moved"):
            self.verify_merge(head="e" * 40)
        with self.assertRaisesRegex(Rejected, "not merged"):
            self.verify_merge(merge="f" * 40)

    def test_rejects_wrong_parent_or_off_main_merge(self):
        self.api.parents.reverse()
        with self.assertRaisesRegex(Rejected, "parents"):
            self.verify_merge()
        self.api.parents.reverse()
        self.api.comparison["merge_base_commit"]["sha"] = BASE
        with self.assertRaisesRegex(Rejected, "outside current main"):
            self.verify_merge()

    def test_missing_ci_or_delivery_report_blocks_recovery(self):
        self.api.checks.pop()
        with self.assertRaisesRegex(Rejected, "pilot-checks"):
            evaluate(self.api.pr, PLAN, {}, self.api, merged_ci=True)
        self.api.files.pop()
        self.api.pr["changed_files"] -= 1
        with self.assertRaisesRegex(Rejected, "Missing task delivery report"):
            evaluate(self.api.pr, PLAN, {}, self.api, merged_ci=True)

    def test_maintenance_pr_cannot_claim_product_recovery(self):
        pr = copy.deepcopy(self.api.pr)
        pr["head"]["ref"] = "chore/1-workflow-maintenance"
        with self.assertRaisesRegex(Rejected, "registered product task"):
            evaluate(pr, PLAN, {}, self.api, merged_ci=True)
