# Evaluation evidence

Measured on 28 November 2026, 13:50 IST, using Python 3.13 on macOS ARM64, SQLite, and a real locally running FastAPI server for the MCP transport check. The official participant workbook was imported from the supplied pack. No jury answer key was used.

| Check | Observed result |
|---|---:|
| Pytest, including actual MCP transport | 66 passed, 1 skipped, 0 failed |
| Public practice cases | 14/14 correct |
| Exact evidence IDs for selected decisions | 12/12 accessible cases |
| Rationale matches | 12/12 accessible cases |
| Expected access refusals | 2/2 |
| Restricted disclosures in those cases | 0 |
| Independent historical cases | 4/4 |
| Synthetic conflict scenarios | 3/3; scenario precision 1.0, recall 1.0 |
| Real MCP calls | 3/3, covering all three tools |
| In-process resolver latency, mean | 2.458 ms |
| In-process resolver latency, nearest-rank p95 | 10.793 ms |

The skipped local test requires live PostgreSQL and Neo4j. Docker Desktop was not running locally, and permission to start it was declined. The complete Compose stack was subsequently built and tested in [GitHub Actions run 46125499683](https://github.com/alokkumardalei-wq/Lore/actions/runs/46125499683) at commit `1377e5c3f83ed502e8f703e47ceed8f8b0b9f03d`. Both jobs passed: Python checks and the Docker build/start, PostgreSQL/pgvector + Neo4j round-trip, and real MCP transport tests. That run used the fictional demo in the container; the released participant workbook is included in the subsequent packaging revision so CI also exercises the official practice cases.

These are small, synthetic development evaluations. Latencies cover 14 in-process resolver calls, including the first cold query; they exclude HTTP transport, authentication, model loading, and Neo4j. They are not production throughput or jury benchmark results. Conflict precision/recall are scenario classifications on three constructed cases, not pair-level metrics over a labelled enterprise corpus.

The suite also tests graph information leakage, current versus historical validity, record ACL changes, unknown and inactive identities, unapproved suggestions, authorized approvers, explicit revocation, cyclic supersession, out-of-order records, idempotency, bounded context packets, ownership reassignment, graph sync failures, and generation races.

Raw measurements: [evaluation.json](evaluation.json). Public practice labels: [practice_labels.json](../backend/tests/fixtures/practice_labels.json).

Reproduce with the participant workbook mounted and the API running:

```bash
cd backend
CONTEXT_LIVE_URL=http://127.0.0.1:8000 ../.venv/bin/pytest -q --junitxml=reports/tests.xml
../.venv/bin/python -m scripts.evaluate --mcp-url http://127.0.0.1:8000
```

The released synthetic participant workbook is included. If it is removed, the official-data tests are explicitly skipped. Optional semantic-model behavior and the with/without real-agent recommendation comparison were not measured.
