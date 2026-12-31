import unittest
from analyze import summarize


class Pairs(unittest.TestCase):
    def setUp(self):
        self.tasks = [
            dict(name=str(i), context=str(i), rules=["D103"], status="INCLUDED")
            for i in range(12)
        ]
        self.runs = [
            dict(
                run=k,
                manifest="a",
                seconds=2,
                rows=[
                    dict(
                        task=t["name"],
                        run=k,
                        context=t["context"],
                        before=1,
                        after=None,
                        outcome="ERROR",
                        success=False,
                        kept=True,
                        input=None,
                        output=None,
                    )
                    for t in self.tasks
                ],
            )
            for k in ("SEQ1", "PAR1", "PAR2", "SEQ2", "SEQ3", "PAR3")
        ]
        self.row = self.runs[0]["rows"][0]

    def summary(self):
        return summarize(self.tasks, self.runs, "a")

    def test_failures(self):
        s = self.summary()
        self.assertEqual(
            (s["planned"], s["started"], s["completed"], s["successes"]), (72, 72, 0, 0)
        )
        self.assertIsNone(s["reduction"])

    def test_duplicate_attempt(self):
        self.runs[1]["rows"][1] = self.runs[1]["rows"][0]
        self.assertRaises(ValueError, self.summary)

    def test_missing_repeat(self):
        self.runs.pop()
        self.assertRaises(ValueError, self.summary)

    def test_pairing(self):
        self.row["context"] = "different"
        self.assertRaises(ValueError, self.summary)

    def test_redaction(self):
        self.row["response"] = "private"
        self.assertRaises(ValueError, self.summary)

    def test_false_credit(self):
        self.row.update(success=True)
        self.assertRaises(ValueError, self.summary)

    def test_rejection_keeps_original(self):
        self.row.update(outcome="REJECTED", after=0, passed=False)
        self.assertEqual(self.summary()["reduction"], 0)
