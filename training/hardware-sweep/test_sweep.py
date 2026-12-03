"""Check no-fit scoring and the participant sampling unit used for hardware decisions."""

import json
import unittest
from pathlib import Path
from dataclasses import asdict

import numpy as np

import publish
import sweep


class HardwareEvaluationTest(unittest.TestCase):
    def test_no_fit_preserves_every_mapped_and_negative_query(self):
        rows = {
            "participant": "000001", "time": np.arange(5), "hand": np.zeros(5, dtype=int),
            "finger": np.ones(5, dtype=int), "label": np.array([0, 0, -1, 0, -1]),
            "early": np.array([1, 0, 0, 0, 0], bool), "later": np.array([0, 1, 1, 1, 1], bool),
            "valid": np.array([0, 0, 0, 1, 1], bool),
        }
        result = sweep.score(None, [dict(rows, mount=m) for m in (0, 1)], [])
        self.assertEqual(result["all"], {"mapped": 4, "valid": 2, "eligible": 0, "exact": 0,
                                         "abstain": 4, "wrong": 0, "negatives": 4, "negativeEmits": 0})
        self.assertEqual(result["distinctMappedPresses"], 2)
        self.assertEqual(result["sameFingerSubstitutions"], {})

    def test_published_tables_match_all_six_seed_cells(self):
        folder = Path(__file__).resolve().parent
        report = json.loads((folder / "results.json").read_text())
        markdown = (folder / "ranking.md").read_text()
        primary = [{**v, "config": k} for k, v in report["configurations"].items()]
        balanced = report["balancedSeedAverages"]
        self.assertEqual(len(primary), 72)
        self.assertEqual(len(balanced["seedCells"]), 6)
        for row in primary:
            self.assertEqual(set(row["seeds"]), set(balanced["seedCells"]))
        complete = publish.fmt_seed_averages(primary, balanced)
        self.assertEqual(complete.count("\n| "), 73)
        self.assertTrue(markdown.endswith(complete))
        first_table = markdown[: -len(complete)]
        self.assertEqual(first_table.count("\n| "), 73)
        incomplete = {**balanced, "seedCells": balanced["seedCells"][:-1]}
        self.assertEqual(publish.fmt_seed_averages(primary, incomplete), "")

    def test_paired_participant_draw_cancel_common_subject_effect(self):
        def make_result(config, increment):
            people = {}
            for i in range(6):
                mapped = 20 * (i + 1)
                correct = 2 * i * (i + 1) + increment * mapped // 10
                people[str(i)] = dict(mapped=mapped, valid=mapped, eligible=mapped, exact=correct,
                                      wrong=2, abstain=mapped - correct - 2, negatives=10, negativeEmits=2)
            counts = {k: sum(p[k] for p in people.values()) for k in people['0']}
            group = {"all": counts, "participant": people, "distinctMappedPresses": counts["mapped"] // 2}
            return {"config": asdict(config), "renderSeed": 3109, "modelSeed": 1703,
                    "splits": {"val": group, "test": group}}

        rows = sweep.summaries([make_result(sweep.BASE, 0), make_result(sweep.Config(placement="distal"), 1)])
        self.assertEqual(rows[0]["placement"], "distal")
        self.assertEqual(rows[0]["valRank"], 1)
        self.assertGreater(rows[0]["exact95Percent"][1] - rows[0]["exact95Percent"][0], 1)
        np.testing.assert_allclose(rows[0]["exactDelta95Pp"], [10, 10])
        self.assertEqual(rows[1]["exactDelta95Pp"], [0, 0])


if __name__ == "__main__":
    unittest.main()
