"""Public-practice labels and independent behavioral cases; never a jury answer key."""
import argparse
import asyncio
import json
from pathlib import Path
from statistics import mean
from time import perf_counter
from app.config import get_settings
from app.database import make_engine, session_factory
from app.models import EvaluationResult, User
from app.schemas import Query
from app.services.resolver import resolve
from app.timeutils import iso, utcnow
from scripts.test_mcp_client import probe


def evaluate(db):
    cases = json.loads((Path(__file__).parents[1] / "tests/fixtures/practice_labels.json").read_text())
    rows, times = [], []
    for case in cases:
        start = perf_counter()
        r = resolve(db, db.get(User, "demo.external" if case.get("denied") else "demo.staff"),
                    Query(question=case["question"], project_id=case["project_id"], as_of=case["as_of"]))
        ms = (perf_counter() - start)*1000
        times.append(ms)
        expected_denied = bool(case.get("denied"))
        if expected_denied:
            correct = r.resolution_status == "ACCESS_DENIED" and not r.evidence and not r.relevant_decisions
            evidence_correct, rationale_correct = not r.evidence, not r.rationale
        else:
            correct = [d.selected_value for d in r.relevant_decisions] == [case["value"]]
            evidence_correct = len(r.relevant_decisions) == 1 and set(r.relevant_decisions[0].source_ids) == set(case["source_ids"])
            rationale_correct = case["rationale"] in r.answer
        rows.append({"query_id": case["id"], "answer_correct": correct, "evidence_exact": evidence_correct,
                     "rationale_correct": rationale_correct, "expected_denial": expected_denied,
                     "status": r.resolution_status.value, "latency_ms": round(ms, 3)})
    history = []
    for pid, date, value in [("P001", "2026-08-06 12:00:00", "Friday 18:00"),
                             ("P002", "2026-08-09 12:00:00", "30 days"),
                             ("P014", "2026-09-14 12:00:00", "2 retries"),
                             ("P019", "2026-09-29 12:00:00", "West region")]:
        r = resolve(db, db.get(User, "demo.staff"), Query(question="What was approved?", project_id=pid, as_of=date))
        history.append(bool(r.relevant_decisions and r.relevant_decisions[0].selected_value == value))
    internal = [r for r in rows if not r["expected_denial"]]
    denied = [r for r in rows if r["expected_denial"]]
    return {"measured_at": iso(utcnow()), "dataset": "Public synthetic INNOVEDAM PS01 participant workbook",
            "label_source": "Manually reviewed public-source labels in tests/fixtures; not jury ground truth",
            "practice_cases": len(rows), "answer_accuracy": mean(r["answer_correct"] for r in rows),
            "evidence_id_exact_accuracy": mean(r["evidence_exact"] for r in internal),
            "rationale_accuracy": mean(r["rationale_correct"] for r in internal),
            "authorization_cases": len(denied), "authorization_pass_rate": mean(r["answer_correct"] for r in denied),
            "restricted_disclosures": sum(not r["evidence_exact"] for r in denied),
            "historical_cases": len(history), "historical_accuracy": mean(history),
            "conflict_precision": None, "conflict_recall": None,
            "conflict_metric_note": "The public workbook has no independently labelled conflict-pair ground truth; see synthetic conflict tests.",
            "latency_ms": {"mean": round(mean(times), 3), "p95": round(sorted(times)[int((len(times)-1)*0.95)], 3)},
            "rows": rows, "database": db.bind.dialect.name,
            "mcp": {"status": "not_run", "reason": "Pass --mcp-url to measure a real tool call"}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="reports/evaluation.json")
    parser.add_argument("--mcp-url")
    args = parser.parse_args()
    with session_factory(make_engine(get_settings().database_url))() as db:
        report = evaluate(db)
        if args.mcp_url:
            measured = asyncio.run(probe(args.mcp_url))
            report["mcp"] = {k: v for k, v in measured.items() if k != "context"}
        db.add(EvaluationResult(metrics=report))
        db.commit()
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
