"""Check frozen public records independently of access to the private code."""

import hashlib
import json
import re
import unittest
from pathlib import Path
from analyze import summarize


def read(p):
    return json.loads(Path(p).read_text(encoding="utf8"))


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class Records(unittest.TestCase):
    def test_evidence(self):
        plan = read("metrics/f15-protocol.json")
        freeze = read("metrics/f15-freeze.json")["sha256"]
        self.assertEqual(freeze, digest("metrics/f15-protocol.json"))
        self.assertEqual(plan["runner"], digest("experiments/f15/study.py"))
        root = Path("results/f15")
        runs = [read(root / (name + ".json")) for name in plan["order"]]
        summary = summarize(plan["tasks"], runs, freeze)
        self.assertEqual(read(root / "summary.json"), summary)
        self.assertEqual(summary["planned"], 108)
        coverage = read(root / "coverage-recheck.json")
        checked = {(x["run"], x["task"]): x for x in coverage}
        self.assertEqual(len(coverage), 126)
        self.assertEqual(len(checked), 126)
        timings = read(root / "timings.json")
        times = {(x["run"], x["task"]): x for x in timings}
        self.assertEqual(len(timings), 108)
        for t in plan["tasks"]:
            base = checked["V0", t["name"]]
            self.assertEqual(
                (t["source"], t["rules"]), (base["source"], base["observations"])
            )
            self.assertTrue(base["passed"] and base["covered"] == base["lines"] > 0)
        for run in runs:
            events = []
            for r in run["rows"]:
                k = (run["run"], r["task"])
                trace = checked[k]
                self.assertEqual(trace["source"], r["candidate"])
                self.assertEqual(trace["observations"], r["rules"])
                self.assertTrue(
                    trace["passed"] and trace["covered"] == trace["lines"] > 0
                )
                clock = times[k]
                self.assertTrue(
                    0
                    <= clock["queued"]
                    <= clock["start"]
                    < clock["end"]
                    <= run["seconds"] + 0.001
                )
                events.extend([(clock["start"], 1), (clock["end"], -1)])
                self.assertLessEqual(
                    clock["provider"] + clock["validation"], r["seconds"] + 0.001
                )
            active = peak = 0
            for _, delta in sorted(events):
                active += delta
                peak = max(peak, active)
            self.assertEqual(peak, 1 if run["run"].startswith("SEQ") else 2)
        for path in list(root.glob("*.json")) + list(
            Path("metrics").glob("f15-*.json")
        ):
            self.assertIsNone(
                re.search(
                    r'(?i)"(code|response|messages|credential|authorization|raw)"\s*:|sk-[a-z]+-',
                    path.read_text(),
                )
            )
