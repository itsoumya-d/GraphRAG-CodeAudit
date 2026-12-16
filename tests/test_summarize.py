# SPDX-License-Identifier: MIT
import unittest
from pathlib import Path

from graphrag_audit.communities import LouvainDetector
from graphrag_audit.extract import extract_repository
from graphrag_audit.graph import KnowledgeGraph
from graphrag_audit.summarize import summarize_communities

ROOT = Path(__file__).resolve().parent.parent / "data" / "sample_repo"


class SummarizeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        corpus = extract_repository(ROOT)
        graph = KnowledgeGraph().from_corpus(corpus)
        cls.reports = summarize_communities(LouvainDetector().detect(graph), corpus)

    def test_reports_without_claims_have_no_placeholder_or_invented_action(self):
        empty = [r for r in self.reports.values() if not r.risks]
        self.assertTrue(empty, "fixture should contain a community without claims")
        for report in empty:
            own = report.summary.split(". ")
            self.assertNotIn("no high-signal risks extracted", report.summary)
            self.assertFalse(
                any(s.startswith("Recommended action") for s in own[:3]),
                report.summary,
            )
            self.assertIn("No risk claims extracted", report.summary)

    def test_reports_with_claims_keep_recommendations(self):
        risky = [r for r in self.reports.values() if r.risks]
        self.assertTrue(risky)
        for report in risky:
            self.assertIn("Recommended action:", report.summary)


if __name__ == "__main__":
    unittest.main()
