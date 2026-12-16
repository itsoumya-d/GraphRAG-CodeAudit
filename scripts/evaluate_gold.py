#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Score GraphRAG and the flat baseline against hand-labelled findings."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from graphrag_audit.gold_eval import run_gold_evaluation  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=str(ROOT / "data" / "sample_repo"))
    parser.add_argument("--labels", default=str(ROOT / "data" / "gold" / "sample_repo_gold.json"))
    parser.add_argument("--out", default=str(ROOT / "experiments" / "gold_eval_results.json"))
    args = parser.parse_args()

    result = run_gold_evaluation(args.repo, args.labels)
    destination = Path(args.out)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    total = result["gold_findings_total"]
    print(f"{result['questions']} hand-labelled questions, {total} expected findings")
    print("| System | Findings found | Finding recall | File recall | File precision |")
    print("|---|---:|---:|---:|---:|")
    for name, s in result["systems"].items():
        print(
            f"| {name} | {s['findings_found']}/{total} | {s['finding_recall']:.3f} | "
            f"{s['file_recall']:.3f} | {s['file_precision']:.3f} |"
        )
    print(f"\nwrote {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
