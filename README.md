# GraphRAG-CodeAudit

Local-to-global GraphRAG for codebases and compliance audits.

The pipeline extracts typed entities, relationships, and risk claims from a
repository, builds an undirected weighted knowledge graph, partitions it into
hierarchical communities, and answers questions through two engines:

- **Local search** — entity neighbourhood fan-out with claim and source
  drill-through.
- **Global search** — map-reduce over community reports for repository-wide
  sensemaking.

A flat hashed-embedding RAG baseline is included so the global engine can be
compared under the same text units and citations.

Research basis: *From Local to Global: A Graph RAG Approach to Query-Focused
Summarization* (Microsoft Research, arXiv:2404.16130).

## Pipeline

```
repository
   │  AST + regex extraction
   ▼
entities / typed edges / claims / text units
   │
   ▼
weighted undirected graph
   │  Louvain (default) or Leiden (optional)
   ▼
hierarchical communities  ──▶  bottom-up community reports
   │                                   │
   ▼                                   ▼
local entity search          global map-reduce search
```

| Module | Responsibility |
|---|---|
| `extract.py` | Python AST and tree-sitter TS/JS/TSX entities/edges, risk claims, text units |
| `graph.py` | Undirected weighted graph + modularity |
| `communities.py` | Deterministic Louvain hierarchy; optional reference Leiden |
| `summarize.py` | Bottom-up reports with risks, dependencies, recommended actions |
| `query.py` | Local neighbourhood search and global report synthesis |
| `index.py` | Flat hashed-embedding vector RAG baseline |
| `judge.py` | Deterministic rubric judge (comprehensiveness/diversity/empowerment/directness) |
| `store.py` | SQLite persistence; Oracle schema in `sql/oracle_schema.sql` |

## Quick start

```bash
python -m pip install -e .
python scripts/evaluate_gold.py
python scripts/query.py "What security risks exist in auth.py?" --mode global
python scripts/query.py "password hashing risks" --mode local
```

Example:

```python
from graphrag_audit import (
    KnowledgeGraph, LeidenDetector, extract_repository, summarize_communities
)
from graphrag_audit.query import GraphRAG

corpus = extract_repository("data/sample_repo")
graph = KnowledgeGraph().from_corpus(corpus)
hierarchy = LeidenDetector().detect(graph)
reports = summarize_communities(hierarchy, corpus)
result = GraphRAG(corpus, graph, reports).query(
    "What security risks exist in auth.py?", mode="global"
)
print(result.answer)
print(result.citations)
```

If `igraph` and `leidenalg` are installed (`pip install -e ".[leiden]"`), the
detector uses the reference Leiden implementation for the first level. Otherwise
it falls back to the deterministic Louvain hierarchy and reports
`method="louvain-fallback"`.

## Measured evaluation

All numbers below come from the synthetic sample repository
(`data/sample_repo`: 5 files, 5 text units, 27 entities, 23 relationships, 7
risk claims). That fixture is deliberately vulnerable and the regex claim
detectors were written with it in view, so these are small, optimistic,
in-distribution results, not evidence about real codebases.

### Hand-labelled findings (independent ground truth)

`data/gold/sample_repo_gold.json` holds 12 questions and 11 findings written by
reading the five source files directly, not from extractor, graph or answer
output. Four of the findings are things the regex detectors do not look for (a
secret embedded in issued tokens, a non-constant-time password comparison, and
two API endpoints that reach the pickle and SQL sinks). An answer is credited
with a finding only when its body (the trailing `Sources:` list excluded)
contains the vulnerable source string or the function names involved.
The labels were drafted during a code review of this repo, so read the file
and correct anything you disagree with before citing the result.

```bash
python scripts/evaluate_gold.py
```

| System | Findings found | Finding recall | File recall | File precision |
|---|---:|---:|---:|---:|
| GraphRAG global (default `top_k=3`) | 15/23 | 0.681 | 0.958 | 0.333 |
| GraphRAG local | 13/23 | 0.556 | 0.708 | 0.500 |
| Flat vector RAG baseline | 2/23 | 0.125 | 1.000 | 0.217 |

Measured with the default install (`louvain-fallback`); with `.[leiden]`
installed, global search finds 16/23. Read these with care:

- No system found the secret-in-token or the timing-unsafe comparison, because
  neither is a regex pattern; GraphRAG's advantage here is that it quotes the
  regex claims, which the flat baseline does not.
- The flat baseline is weak by construction: it returns only source lines that
  share a word with the question.
- With five files every system cites most of the repository, so the file
  recall and precision columns separate little.
- 12 questions written by one labeller is a smoke test, not a benchmark.

### Rubric proxy (circular; kept for reference)

`python scripts/evaluate.py` runs the older harness: 100 questions generated
from the same graph by templates, scored by the deterministic rubric in
`judge.py`.

| Metric | GraphRAG | Flat vector RAG |
|---|---:|---:|
| Comprehensiveness | 8.58 | 8.58 |
| Diversity | 10.00 | 10.00 |
| Empowerment | 4.01 | 2.28 |
| Directness | 7.72 | 7.40 |
| **Average** | **7.58** | **7.07** |

GraphRAG scores higher on 64 of the 100 questions, but this does **not** show
that it answers better. The empowerment metric counts verbs such as "use",
"avoid", "replace" and "review", and GraphRAG's community-report template
inserts exactly those verbs as "recommended actions"; the baseline has no such
text. Comprehensiveness and diversity saturate at this corpus size and tie.
The questions come from the graph being evaluated. Use the hand-labelled table
above instead. Neither harness replicates the paper's LLM-as-a-judge study.
See [RESULTS.md](RESULTS.md) for details.

### Real repository audit

```bash
python scripts/audit_repo.py --repo ../HEROS-RL ../Reflexion-SWE .
```

The deterministic extractor was run on three real Python repositories on
2026-11-01. No model was called.

| Repository | Files | Entities | Edges | Claims | Communities | Modularity | Method |
|---|---:|---:|---:|---:|---:|---:|---|
| HEROS-RL | 22 | 129 | 304 | 1 | 30 | 0.6759 | louvain-fallback |
| Reflexion-SWE | 21 | 114 | 278 | 0 | 26 | 0.6545 | louvain-fallback |
| GraphRAG-CodeAudit (self) | 25 | 112 | 281 | 10 | 32 | 0.7001 | louvain-fallback |

The self-audit exposed a real false-positive class: the first run flagged the
extractor's own regex definitions and a comment containing `shell=True`. The
extractor now skips comment-only lines and `re.compile(...)` definitions, and
only flags SQL built from an f-string rather than every `execute(...)` call.
Parameterized SQL is no longer reported. Raw output:
`experiments/real_repo_audit.json`.

The table above is the 2026-11-01 snapshot. Re-running
`python scripts/audit_repo.py --repo .` on the current tree (which now includes
the TS/JS fixture and more tests) reports 35 files, 159 entities, 413 edges, 17
claims, 38 communities and modularity 0.7356. Most of those claims are the
intended fixture findings; at least three are false positives from string
literals inside test files (`shell=True` and `eval(...)` written as test input).

Boundary: Python AST plus tree-sitter TypeScript/JavaScript/TSX AST; risk
claims are regex patterns, not an LLM judge; the sample fixture repository is
intentionally vulnerable and its claims are expected.

## Language support

- **Python:** `ast`-based modules, classes, functions, imports, and inheritance.
- **TypeScript / TSX / JavaScript:** tree-sitter modules, classes, methods,
  functions, arrow-function constants, interfaces, ES imports, CommonJS
  `require`, and `extends` inheritance.
- Claims are scanned on non-comment lines with language-specific regexes; the
  TS/JS fixture in `data/sample_repo_ts` covers XSS sinks, interpolated shell
  commands, weak hashes, hardcoded passwords, and dynamic `eval`.
- No type resolution, call graph, or cross-file symbol binding is performed.

## Tests

```bash
python -m unittest discover -s tests -v
```

30 tests cover graph weights and modularity, hierarchical communities,
deterministic Louvain, Python and TypeScript/JavaScript extraction, provenance
for every claim, community reports, local/global queries, the flat baseline,
judge behaviour, both evaluation harnesses, and SQLite persistence. The six
TypeScript/JavaScript tests are skipped when the tree-sitter grammars are not
installed.

## Infrastructure status

- **Oracle Autonomous AI Database:** DDL is in `sql/oracle_schema.sql`; a live
  Oracle adapter requires database credentials and is not deployed here.
- **3D WebGL community explorer / Hugging Face Space:** not built; Hugging Face
  authentication and the Mobbin MCP were unavailable.
- **LLM-as-a-judge:** not implemented. `run_evaluation` always uses the
  deterministic `HeuristicJudge`; no hosted model is called anywhere. (Only
  `summarize_communities` accepts an optional `llm` callable for rewriting
  reports, and nothing in the repo passes one.)
- **Leiden:** real Leiden is optional; the committed result uses the honest
  Louvain fallback.

## License

MIT. Copyright (c) 2024-2026 Soumya Debnath.
