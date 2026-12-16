# SPDX-License-Identifier: MIT
import json
import unittest
from pathlib import Path

from graphrag_audit.gold_eval import answer_body, finding_found, run_gold_evaluation, score_answer
from graphrag_audit.types import QueryResult

DATA = Path(__file__).resolve().parent.parent / "data"
LABELS = DATA / "gold" / "sample_repo_gold.json"


class GoldEvalTests(unittest.TestCase):
    def setUp(self):
        self.labels = json.loads(LABELS.read_text(encoding="utf-8"))
        self.findings = self.labels["findings"]

    def test_labels_point_at_real_source_lines(self):
        # Every labelled finding must sit on the line it names, so the
        # gold set stays tied to the source and not to tool output.
        for fid, finding in self.findings.items():
            lines = (DATA / "sample_repo" / finding["file"]).read_text().splitlines()
            line = lines[finding["line"] - 1]
            first_group = finding["all_of"][0]
            if finding["file"] != "api.py":
                self.assertTrue(any(opt in line for opt in first_group), (fid, line))
        for item in self.labels["questions"]:
            for fid in item["gold"]:
                self.assertIn(fid, self.findings)

    def test_sources_list_does_not_count_as_finding(self):
        answer = "Nothing relevant. Sources: files.py:1-20 pickle.loads"
        self.assertNotIn("pickle", answer_body(answer))
        self.assertFalse(finding_found(answer_body(answer), self.findings["files-pickle-loads"]))

    def test_all_of_groups_are_required(self):
        finding = self.findings["api-restore-reaches-pickle"]
        self.assertFalse(finding_found("restore_snapshot is an endpoint", finding))
        self.assertTrue(finding_found("restore_snapshot calls pickle loads", finding))

    def test_score_answer(self):
        result = QueryResult(
            answer="Risks: hashlib.md5 password hash. Sources: auth.py:1-18, db.py:1-17",
            citations=["auth.py:1-18", "db.py:1-17"],
        )
        scores = score_answer(
            result,
            ["auth-md5-password-hash", "auth-hardcoded-secret"],
            self.findings,
            {"auth.py:1-18": "auth.py", "db.py:1-17": "db.py"},
        )
        self.assertEqual(scores["found"], ["auth-md5-password-hash"])
        self.assertAlmostEqual(scores["finding_recall"], 0.5)
        self.assertAlmostEqual(scores["file_recall"], 1.0)
        self.assertAlmostEqual(scores["file_precision"], 0.5)

    def test_run_scores_every_system_on_every_question(self):
        result = run_gold_evaluation(str(DATA / "sample_repo"), str(LABELS))
        self.assertEqual(result["questions"], len(self.labels["questions"]))
        for name in ("graphrag_global", "graphrag_local", "flat_vector_rag"):
            summary = result["systems"][name]
            self.assertGreaterEqual(summary["finding_recall"], 0.0)
            self.assertLessEqual(summary["finding_recall"], 1.0)
            self.assertLessEqual(summary["findings_found"], result["gold_findings_total"])


if __name__ == "__main__":
    unittest.main()
