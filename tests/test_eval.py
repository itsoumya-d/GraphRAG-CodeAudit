# SPDX-License-Identifier: MIT
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from graphrag_audit.eval import run_evaluation
from graphrag_audit.extract import extract_repository
from graphrag_audit.index import tokenize
from graphrag_audit.judge import HeuristicJudge
from graphrag_audit.types import QueryResult

PROJECT = Path(__file__).resolve().parent.parent
ROOT = PROJECT / "data" / "sample_repo"


class EvalTests(unittest.TestCase):
    def test_judge_prefers_richer_answer(self):
        judge = HeuristicJudge(extract_repository(ROOT))
        query = "security risks in auth.py"
        weak = judge.evaluate(query, QueryResult(answer="unknown", citations=[]))
        strong = judge.evaluate(
            query,
            QueryResult(
                answer=(
                    "Security risks in auth.py: hardcoded secret and MD5 password hashing. "
                    "Fix by moving the secret to a secret manager, replacing MD5 with a "
                    "password KDF, and validating the login path. Sources: auth.py:1-18"
                ),
                citations=["auth.py:1-18"],
            ),
        )
        self.assertGreater(judge.average(strong), judge.average(weak))

    def test_full_evaluation_runs(self):
        result = run_evaluation(str(ROOT), n=20)
        self.assertEqual(result["questions"], 20)
        self.assertIn("comprehensiveness", result["graph"])
        self.assertIn("directness", result["flat"])
        self.assertGreaterEqual(result["win_rate"], 0.0)
        self.assertLessEqual(result["win_rate"], 1.0)
        self.assertEqual(len(result["details"]), 20)

    def test_evaluating_another_repo_keeps_committed_questions(self):
        questions = PROJECT / "data" / "questions_100.jsonl"
        before = questions.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            (repo / "only.py").write_text("def only():\n    return 1\n")
            subprocess.run(
                [
                    sys.executable,
                    str(PROJECT / "scripts" / "evaluate.py"),
                    "--repo", str(repo),
                    "--questions", "5",
                    "--out", str(Path(tmp) / "out.json"),
                ],
                check=True,
                capture_output=True,
            )
            self.assertEqual(questions.read_bytes(), before)
            self.assertTrue((Path(tmp) / "questions.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
