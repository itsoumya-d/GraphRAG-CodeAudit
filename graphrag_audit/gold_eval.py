# SPDX-License-Identifier: MIT
"""Evaluation against hand-labelled findings.

The rubric judge in ``judge.py`` scores answers by counting words such as
"use" or "avoid", which the community-report template inserts, and its
questions are generated from the same graph. This module is the independent
check: questions and expected findings are written by reading the source
files, not from tool output (see ``data/gold/``), and an answer is scored only
on whether it points at those findings and cites the files that hold them.
The labels were drafted during a code review; the maintainer should read them
before citing the result.
"""

from __future__ import annotations

import json
from pathlib import Path

from .communities import LeidenDetector
from .extract import extract_repository
from .graph import KnowledgeGraph
from .index import FlatVectorRAG
from .query import GlobalSearch, LocalSearch
from .summarize import summarize_communities
from .types import QueryResult


def answer_body(answer: str) -> str:
    """Return the answer without its trailing ``Sources:`` list."""
    cut = answer.rfind("Sources:")
    return answer[:cut] if cut != -1 else answer


def finding_found(body: str, finding: dict) -> bool:
    text = body.lower()
    return all(
        any(option.lower() in text for option in group) for group in finding["all_of"]
    )


def score_answer(
    result: QueryResult,
    gold_ids: list[str],
    findings: dict[str, dict],
    unit_paths: dict[str, str],
) -> dict[str, float]:
    body = answer_body(result.answer or "")
    found = [fid for fid in gold_ids if finding_found(body, findings[fid])]
    gold_files = {findings[fid]["file"] for fid in gold_ids}
    cited_files = {unit_paths.get(c, c.split(":")[0]) for c in result.citations}
    hit_files = gold_files & cited_files
    return {
        "finding_recall": len(found) / len(gold_ids) if gold_ids else 0.0,
        "file_recall": len(hit_files) / len(gold_files) if gold_files else 0.0,
        "file_precision": len(hit_files) / len(cited_files) if cited_files else 0.0,
        "found": found,
    }


def run_gold_evaluation(repo_path: str, labels_path: str) -> dict:
    labels = json.loads(Path(labels_path).read_text(encoding="utf-8"))
    corpus = extract_repository(repo_path)
    graph = KnowledgeGraph().from_corpus(corpus)
    hierarchy = LeidenDetector().detect(graph, resolution=1.0, max_levels=4)
    reports = summarize_communities(hierarchy, corpus)
    unit_paths = {unit.id: unit.path for unit in corpus.text_units}
    findings = labels["findings"]

    flat = FlatVectorRAG(corpus.text_units)

    def flat_query(question: str) -> QueryResult:
        answer = flat.answer(question)
        return QueryResult(answer=answer["answer"], citations=answer["citations"])

    systems = {
        "graphrag_global": GlobalSearch(reports).query,
        "graphrag_local": LocalSearch(corpus, graph).query,
        "flat_vector_rag": flat_query,
    }
    metrics = ("finding_recall", "file_recall", "file_precision")
    totals = {name: {m: 0.0 for m in metrics} for name in systems}
    found_total = {name: 0 for name in systems}
    gold_total = 0
    details = []
    for item in labels["questions"]:
        gold_total += len(item["gold"])
        row = {"id": item["id"], "question": item["question"], "gold": item["gold"]}
        for name, ask in systems.items():
            scores = score_answer(ask(item["question"]), item["gold"], findings, unit_paths)
            for metric in metrics:
                totals[name][metric] += scores[metric]
            found_total[name] += len(scores["found"])
            row[name] = {
                "found": scores["found"],
                **{m: round(scores[m], 3) for m in metrics},
            }
        details.append(row)

    count = len(labels["questions"]) or 1
    summary = {
        name: {
            **{m: round(v / count, 3) for m, v in totals[name].items()},
            "findings_found": found_total[name],
        }
        for name in systems
    }
    return {
        "repo": labels.get("repo", repo_path),
        "questions": len(labels["questions"]),
        "gold_findings_total": gold_total,
        "distinct_findings": len(findings),
        "community_method": hierarchy.method,
        "systems": summary,
        "details": details,
        "note": (
            "Hand-labelled questions and findings written from the source files; "
            "string-match scoring of answer text and file-level citations. Small "
            "synthetic corpus whose regex detectors were written for it."
        ),
    }
