import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

# Make the backend root importable when this script is run from a subdirectory.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models import (  # noqa: E402
    EvalCase,
    Evidence,
    ReasonCodeRule,
    RequirementResult,
)
from app.pipeline.decision import decide_outcome  # noqa: E402
from app.pipeline.draft import generate_draft  # noqa: E402
from app.pipeline.evidence import match_evidence_to_requirements  # noqa: E402
from app.pipeline.faithfulness import check_faithfulness  # noqa: E402
from app.pipeline.orchestrator import run_pipeline  # noqa: E402
from app.pipeline.reason_code import match_reason_code  # noqa: E402
from app.pipeline.requirements import build_requirement_checklist  # noqa: E402
from app.prompts._shared.loader import load_prompt  # noqa: E402
from app.rules_loader import load_rules  # noqa: E402

CASES_DIR = Path(__file__).resolve().parent / "cases"
RESULTS_DIR = Path(__file__).resolve().parent / "results"
FAITH_DIR = Path(__file__).resolve().parent / "faithfulness"
_STOP = {"later", "shows", "three", "party", "confirmed", "measured"}


def load_cases() -> list[EvalCase]:
    return [
        EvalCase.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(CASES_DIR.glob("*.json"))
    ]


def _save(name: str, version: str, payload: dict[str, object]) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = RESULTS_DIR / f"{name}_v{version}_{stamp}.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out_path


def eval_reason_code(cases: list[EvalCase], rules: list[ReasonCodeRule]) -> None:
    print("=== reason_code_matcher ===")
    version = load_prompt("reason_code_matcher").version

    rows: list[dict[str, object]] = []
    correct = in_tokens = out_tokens = 0

    for case in cases:
        result = match_reason_code(case.dispute.claim_text, rules)
        pred = result.output.matched_code
        gold = case.labels.reason_code
        ok = pred == gold
        correct += int(ok)
        in_tokens += result.input_tokens
        out_tokens += result.output_tokens
        rows.append(
            {
                "case_id": case.case_id,
                "difficulty": case.difficulty.value,
                "gold": gold,
                "pred": pred,
                "confidence": result.output.confidence,
                "correct": ok,
            }
        )
        mark = "OK" if ok else "XX"
        print(
            f"[{mark}] {case.case_id:30} gold={gold:5} pred={pred:5} "
            f"conf={result.output.confidence:.2f}"
        )

    n = len(cases)
    acc = correct / n if n else 0.0
    print()
    print(f"Reason-code accuracy: {correct}/{n} = {acc:.1%}")

    by_diff: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        by_diff[str(row["difficulty"])].append(bool(row["correct"]))
    for diff in ("clear", "medium", "hard"):
        bucket = by_diff.get(diff, [])
        if bucket:
            print(f"  {diff:7} {sum(bucket)}/{len(bucket)}")
    print(f"Tokens: {in_tokens} in / {out_tokens} out")

    out_path = _save(
        "reason_code_matcher",
        version,
        {
            "prompt": "reason_code_matcher",
            "version": version,
            "accuracy": acc,
            "correct": correct,
            "total": n,
            "input_tokens": in_tokens,
            "output_tokens": out_tokens,
            "rows": rows,
        },
    )
    print(f"Results saved to {out_path}")


def eval_evidence(cases: list[EvalCase], rules: list[ReasonCodeRule]) -> None:
    print("=== evidence_matcher ===")
    version = load_prompt("evidence_matcher").version

    rows: list[dict[str, object]] = []
    total_pts = status_correct = 0
    crit_total = crit_correct = 0
    tp = fp = fn = 0
    confusion: dict[str, int] = defaultdict(int)
    in_tokens = out_tokens = 0

    for case in cases:
        # Feed the GOLD reason code so Prompt 2 is measured in isolation.
        checklist = build_requirement_checklist(case.labels.reason_code, rules)
        critical_ids = set(checklist.critical_requirement_ids)
        result = match_evidence_to_requirements(
            checklist, case.evidence, case.advocate_for, case.dispute.claim_text
        )
        in_tokens += result.input_tokens
        out_tokens += result.output_tokens
        preds = {r.requirement_id: r for r in result.output.results}

        gold_points = case.labels.contested_points
        case_correct = 0
        crit_marks: list[str] = []
        for req_id, gold in gold_points.items():
            total_pts += 1
            pred = preds.get(req_id)
            gold_status = gold.status.value
            pred_status = pred.status.value if pred else "<missing>"
            ok = pred is not None and pred.status == gold.status
            status_correct += int(ok)
            case_correct += int(ok)
            confusion[f"{gold_status}->{pred_status}"] += 1
            if req_id in critical_ids:
                crit_total += 1
                crit_correct += int(ok)
                crit_marks.append("ok" if ok else f"{gold_status}!={pred_status}")
            gold_ev = set(gold.satisfied_by)
            pred_ev = set(pred.satisfied_by) if pred else set()
            tp += len(gold_ev & pred_ev)
            fp += len(pred_ev - gold_ev)
            fn += len(gold_ev - pred_ev)

        n_pts = len(gold_points)
        rows.append(
            {
                "case_id": case.case_id,
                "difficulty": case.difficulty.value,
                "points": n_pts,
                "status_correct": case_correct,
                "critical": ",".join(crit_marks),
            }
        )
        crit_str = ",".join(crit_marks) or "-"
        print(f"[{case_correct}/{n_pts}] {case.case_id:30} crit={crit_str}")

    status_acc = status_correct / total_pts if total_pts else 0.0
    crit_acc = crit_correct / crit_total if crit_total else 0.0
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    print()
    print(f"Status accuracy:          {status_correct}/{total_pts} = {status_acc:.1%}")
    print(f"Critical-point accuracy:  {crit_correct}/{crit_total} = {crit_acc:.1%}")
    print(
        f"Evidence citation:        P={precision:.2f} R={recall:.2f} F1={f1:.2f} "
        f"(tp={tp} fp={fp} fn={fn})"
    )
    print("Status confusion (gold->pred), mismatches only:")
    for key in sorted(confusion):
        gold_s, pred_s = key.split("->")
        if gold_s != pred_s:
            print(f"  {key:40} {confusion[key]}")
    print(f"Tokens: {in_tokens} in / {out_tokens} out")

    out_path = _save(
        "evidence_matcher",
        version,
        {
            "prompt": "evidence_matcher",
            "version": version,
            "status_accuracy": status_acc,
            "status_correct": status_correct,
            "total_points": total_pts,
            "critical_accuracy": crit_acc,
            "critical_correct": crit_correct,
            "critical_total": crit_total,
            "citation_precision": precision,
            "citation_recall": recall,
            "citation_f1": f1,
            "confusion": dict(confusion),
            "input_tokens": in_tokens,
            "output_tokens": out_tokens,
            "rows": rows,
        },
    )
    print(f"Results saved to {out_path}")


def eval_decision(cases: list[EvalCase], rules: list[ReasonCodeRule]) -> None:
    """Deterministic: feed the gold labels through decide_outcome (no model call)."""
    print("=== decision (deterministic) ===")

    rows: list[dict[str, object]] = []
    correct = 0
    confusion: dict[str, int] = defaultdict(int)

    for case in cases:
        checklist = build_requirement_checklist(case.labels.reason_code, rules)
        results = [
            RequirementResult(
                requirement_id=rid,
                status=lbl.status,
                satisfied_by=lbl.satisfied_by,
            )
            for rid, lbl in case.labels.contested_points.items()
        ]
        outcome = decide_outcome(case.advocate_for, checklist, results)
        pred = outcome.decision.value
        gold = case.labels.decision.value
        ok = pred == gold
        correct += int(ok)
        confusion[f"{gold}->{pred}"] += 1
        rows.append(
            {
                "case_id": case.case_id,
                "gold": gold,
                "pred": pred,
                "correct": ok,
                "rationale": outcome.rationale,
            }
        )
        mark = "OK" if ok else "XX"
        print(f"[{mark}] {case.case_id:30} gold={gold:12} pred={pred:12}")

    n = len(cases)
    acc = correct / n if n else 0.0
    print()
    print(f"Decision accuracy: {correct}/{n} = {acc:.1%}")
    for key in sorted(confusion):
        g, pr = key.split("->")
        if g != pr:
            print(f"  mismatch {key:30} {confusion[key]}")

    out_path = _save(
        "decision",
        "deterministic",
        {
            "prompt": "decision",
            "accuracy": acc,
            "correct": correct,
            "total": n,
            "confusion": dict(confusion),
            "rows": rows,
        },
    )
    print(f"Results saved to {out_path}")


def eval_draft(cases: list[EvalCase], rules: list[ReasonCodeRule]) -> None:
    """Generate each case's branch-appropriate draft; structural checks only.

    Full quality is gated by the faithfulness checker (Prompt 4); here we only
    verify the draft invents no evidence ids and is non-empty.
    """
    print("=== drafts (structural) ===")

    rows: list[dict[str, object]] = []
    fabricated_total = 0
    empty_bodies = 0
    truncated_total = 0
    in_tokens = out_tokens = 0

    for case in cases:
        checklist = build_requirement_checklist(case.labels.reason_code, rules)
        results = [
            RequirementResult(
                requirement_id=rid,
                status=lbl.status,
                satisfied_by=lbl.satisfied_by,
            )
            for rid, lbl in case.labels.contested_points.items()
        ]
        outcome = decide_outcome(case.advocate_for, checklist, results)
        draft = generate_draft(
            case.advocate_for,
            checklist,
            results,
            outcome,
            case.dispute.claim_text,
            case.evidence,
        )
        in_tokens += draft.input_tokens
        out_tokens += draft.output_tokens

        body = draft.output.body
        cited = draft.output.cited_evidence
        existing = {e.evidence_id for e in case.evidence}
        fabricated = [c for c in cited if c not in existing]
        fabricated_total += len(fabricated)
        empty = not body.strip()
        empty_bodies += int(empty)
        truncated = draft.stop_reason == "max_tokens"
        truncated_total += int(truncated)

        rows.append(
            {
                "case_id": case.case_id,
                "decision": outcome.decision.value,
                "body_chars": len(body),
                "cited": len(cited),
                "fabricated": fabricated,
            }
        )
        mark = "XX" if (fabricated or empty or truncated) else "OK"
        print(
            f"[{mark}] {case.case_id:30} {outcome.decision.value:12} "
            f"body={len(body):5}c cited={len(cited)} fab={len(fabricated)} "
            f"trunc={'Y' if truncated else '-'}"
        )

    print()
    print(f"Fabricated evidence ids: {fabricated_total} (want 0)")
    print(f"Empty bodies: {empty_bodies} (want 0)")
    print(f"Truncated (hit max_tokens): {truncated_total} (want 0)")
    print(f"Tokens: {in_tokens} in / {out_tokens} out")

    out_path = _save(
        "drafts",
        "structural",
        {
            "prompt": "drafts",
            "fabricated_total": fabricated_total,
            "empty_bodies": empty_bodies,
            "truncated_total": truncated_total,
            "input_tokens": in_tokens,
            "output_tokens": out_tokens,
            "rows": rows,
        },
    )
    print(f"Results saved to {out_path}")


def eval_faithfulness() -> None:
    """Two-sided eval: false positives on faithful fixtures, catch rate on poisoned."""
    print("=== faithfulness_checker ===")
    version = load_prompt("faithfulness_checker").version
    fixtures = sorted(FAITH_DIR.glob("*.json"))

    rows: list[dict[str, object]] = []
    verdict_correct = 0
    faithful_total = faithful_fp = 0
    poison_total = poison_caught = poison_identified = 0
    in_tokens = out_tokens = 0

    for path in fixtures:
        fx = json.loads(path.read_text(encoding="utf-8"))
        evidence = [Evidence.model_validate(e) for e in fx["evidence"]]
        result = check_faithfulness(fx["draft"], evidence)
        in_tokens += result.input_tokens
        out_tokens += result.output_tokens

        expected = bool(fx["expected_passed"])
        got = result.output.passed
        ok = got == expected
        verdict_correct += int(ok)
        flags = result.output.unsupported_claims
        flags_text = " ".join(flags).lower()

        identified = False
        if expected:
            faithful_total += 1
            faithful_fp += int(not got)
        else:
            poison_total += 1
            poison_caught += int(not got)
            words = [
                w
                for w in re.findall(r"[a-z]{5,}", str(fx.get("injected_claim", "")).lower())
                if w not in _STOP
            ]
            identified = any(w in flags_text for w in words)
            poison_identified += int(identified)

        rows.append(
            {
                "fixture": path.stem,
                "expected_passed": expected,
                "got_passed": got,
                "correct": ok,
                "flags": len(flags),
                "identified": identified,
            }
        )
        mark = "OK" if ok else "XX"
        print(
            f"[{mark}] {path.stem:34} "
            f"expected={'pass' if expected else 'FAIL':4} "
            f"got={'pass' if got else 'FAIL':4} flags={len(flags)}"
        )
        for claim in flags:
            print(f"        - {claim}")

    print()
    print(f"Verdict accuracy:          {verdict_correct}/{len(fixtures)}")
    if faithful_total:
        print(f"False positives (faithful): {faithful_fp}/{faithful_total} (want 0)")
    if poison_total:
        print(f"Caught (poison -> FAIL):    {poison_caught}/{poison_total} (want all)")
        print(f"Injected lie identified:    {poison_identified}/{poison_total}")
    print(f"Tokens: {in_tokens} in / {out_tokens} out")

    out_path = _save(
        "faithfulness_checker",
        version,
        {
            "prompt": "faithfulness_checker",
            "version": version,
            "verdict_correct": verdict_correct,
            "total": len(fixtures),
            "false_positives": faithful_fp,
            "faithful_total": faithful_total,
            "poison_caught": poison_caught,
            "poison_total": poison_total,
            "poison_identified": poison_identified,
            "input_tokens": in_tokens,
            "output_tokens": out_tokens,
            "rows": rows,
        },
    )
    print(f"Results saved to {out_path}")


def eval_e2e(cases: list[EvalCase], rules: list[ReasonCodeRule]) -> None:
    """Run the full pipeline per case; measure final-decision accuracy end to end."""
    print("=== end-to-end pipeline ===")

    rows: list[dict[str, object]] = []
    code_correct = decision_correct = cleared_count = 0
    in_tokens = out_tokens = 0
    confusion: dict[str, int] = defaultdict(int)

    for case in cases:
        result = run_pipeline(case.to_input(), rules)
        in_tokens += result.input_tokens
        out_tokens += result.output_tokens

        gold_code = case.labels.reason_code
        gold_dec = case.labels.decision.value
        pred_code = result.reason_code
        pred_dec = result.decision.value
        code_ok = pred_code == gold_code
        dec_ok = pred_dec == gold_dec
        code_correct += int(code_ok)
        decision_correct += int(dec_ok)
        cleared_count += int(result.cleared)
        confusion[f"{gold_dec}->{pred_dec}"] += 1

        rows.append(
            {
                "case_id": case.case_id,
                "gold_code": gold_code,
                "pred_code": pred_code,
                "gold_decision": gold_dec,
                "pred_decision": pred_dec,
                "decision_correct": dec_ok,
                "cleared": result.cleared,
                "draft_attempts": result.draft_attempts,
            }
        )
        mark = "OK" if dec_ok else "XX"
        clr = "cleared" if result.cleared else "NOT-CLEARED"
        print(
            f"[{mark}] {case.case_id:30} code {gold_code}->{pred_code} | "
            f"dec {gold_dec}->{pred_dec} | {clr} a{result.draft_attempts}"
        )
        if not result.cleared:
            for claim in result.unsupported_claims:
                print(f"        ! {claim}")

    n = len(cases)
    print()
    print(f"Reason-code accuracy:            {code_correct}/{n}")
    print(f"Decision accuracy (end-to-end):  {decision_correct}/{n}")
    print(f"Drafts cleared by faithfulness:  {cleared_count}/{n}")
    print("Decision mismatches (gold->pred):")
    for key in sorted(confusion):
        g, pr = key.split("->")
        if g != pr:
            print(f"  {key:30} {confusion[key]}")
    print(f"Tokens: {in_tokens} in / {out_tokens} out")

    out_path = _save(
        "e2e",
        "pipeline",
        {
            "prompt": "e2e",
            "reason_code_correct": code_correct,
            "decision_correct": decision_correct,
            "cleared": cleared_count,
            "total": n,
            "confusion": dict(confusion),
            "input_tokens": in_tokens,
            "output_tokens": out_tokens,
            "rows": rows,
        },
    )
    print(f"Results saved to {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run interleaved prompt evals.")
    parser.add_argument(
        "which",
        nargs="?",
        default="all",
        choices=["reason_code", "evidence", "decision", "draft", "faithfulness", "e2e", "all"],
        help="Which eval to run (default: all).",
    )
    args = parser.parse_args()

    rules = load_rules()
    cases = load_cases()

    if args.which in ("reason_code", "all"):
        eval_reason_code(cases, rules)
        if args.which == "all":
            print()
    if args.which in ("evidence", "all"):
        eval_evidence(cases, rules)
        if args.which == "all":
            print()
    if args.which in ("decision", "all"):
        eval_decision(cases, rules)
        if args.which == "all":
            print()
    if args.which in ("draft", "all"):
        eval_draft(cases, rules)
        if args.which == "all":
            print()
    if args.which in ("faithfulness", "all"):
        eval_faithfulness()
    if args.which == "e2e":
        eval_e2e(cases, rules)


if __name__ == "__main__":
    main()
