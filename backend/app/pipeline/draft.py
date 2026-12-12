import re

from app.llm import LLMResult, call_text
from app.models import (
    AdvocateParty,
    Decision,
    DraftLetter,
    Evidence,
    RequirementChecklist,
    RequirementResult,
)
from app.models.outputs import DecisionOutcome
from app.pipeline.decision import side_of
from app.prompts._shared.loader import load_prompt


def _evidence_line(ev: Evidence) -> str:
    return f"{ev.evidence_id} [{ev.type}]: {ev.text}"


def _supported_points(
    advocate_for: AdvocateParty,
    checklist: RequirementChecklist,
    results: list[RequirementResult],
    evidence_by_id: dict[str, Evidence],
) -> str:
    by_id = {r.requirement_id: r for r in results}
    lines: list[str] = []
    for req in checklist.requirements:
        res = by_id.get(req.id)
        if res is None or side_of(res.status, advocate_for) != "advocate":
            continue
        cited = [evidence_by_id[e] for e in res.satisfied_by if e in evidence_by_id]
        ev_str = "; ".join(_evidence_line(e) for e in cited) or "(no evidence cited)"
        fact = res.reasoning or "The evidence below supports the represented party."
        lines.append(
            f"- For the represented party: {fact}\n"
            f"  (requirement {req.id}, merchant-side wording: {req.description})\n"
            f"  evidence: {ev_str}"
        )
    return "\n".join(lines) or "(none)"


def _missing_points(
    advocate_for: AdvocateParty,
    checklist: RequirementChecklist,
    results: list[RequirementResult],
) -> str:
    by_id = {r.requirement_id: r for r in results}
    req_by_id = {r.id: r for r in checklist.requirements}
    lines: list[str] = []
    for cid in checklist.critical_requirement_ids:
        res = by_id.get(cid)
        if res is not None and side_of(res.status, advocate_for) == "advocate":
            continue
        req = req_by_id[cid]
        status = res.status.value if res else "missing"
        accepted = ", ".join(t.value for t in req.accepted_evidence)
        lines.append(
            f"- {req.description}\n  current status: {status}\n"
            f"  evidence that would resolve it: {accepted}"
        )
    return "\n".join(lines) or "(none)"


def _decisive_points(
    advocate_for: AdvocateParty,
    checklist: RequirementChecklist,
    results: list[RequirementResult],
    evidence_by_id: dict[str, Evidence],
) -> str:
    by_id = {r.requirement_id: r for r in results}
    req_by_id = {r.id: r for r in checklist.requirements}
    lines: list[str] = []
    for cid in checklist.critical_requirement_ids:
        res = by_id.get(cid)
        if res is None or side_of(res.status, advocate_for) != "opponent":
            continue
        req = req_by_id[cid]
        cited = [evidence_by_id[e] for e in res.satisfied_by if e in evidence_by_id]
        ev_str = "; ".join(_evidence_line(e) for e in cited) or "(no evidence cited)"
        fact = res.reasoning or "The evidence below establishes this point for the other side."
        lines.append(
            f"- Established for the other side, against the represented party: {fact}\n"
            f"  (requirement {req.id}, merchant-side wording: {req.description})\n"
            f"  evidence: {ev_str}"
        )
    return "\n".join(lines) or "(none)"


_EVIDENCE_ID = re.compile(r"ev_\w+")


def _extract_cited(body: str, evidence_by_id: dict[str, Evidence]) -> list[str]:
    """Pull the evidence ids the draft actually references, in order, deduped."""
    seen: list[str] = []
    for match in _EVIDENCE_ID.findall(body):
        if match in evidence_by_id and match not in seen:
            seen.append(match)
    return seen


_BUNDLE_BY_DECISION = {
    Decision.FIGHT: "representment",
    Decision.INSUFFICIENT: "gaps_worksheet",
    Decision.ACCEPT: "accept_explanation",
}


def select_bundle(decision: Decision) -> str:
    """Map a decision to its draft bundle. Pure: the branch-routing point."""
    return _BUNDLE_BY_DECISION[decision]


def generate_draft(
    advocate_for: AdvocateParty,
    checklist: RequirementChecklist,
    results: list[RequirementResult],
    outcome: DecisionOutcome,
    claim_text: str,
    evidence: list[Evidence],
) -> LLMResult[DraftLetter]:
    """Generate the decision-appropriate draft.

    fight -> representment letter; insufficient -> gaps worksheet;
    accept -> plain explanation of why the charge is not winnable. Every branch
    is fed only advocate-supported points (plus, for the other branches, the
    unresolved or decisive points), never a point the evidence does not support.
    """
    evidence_by_id = {e.evidence_id: e for e in evidence}
    evidence_summary = "\n".join(_evidence_line(e) for e in evidence) or "(no evidence on file)"
    common = {
        "advocate_for": advocate_for.value,
        "code": checklist.code,
        "title": checklist.title,
        "deadline": str(checklist.response_deadline_days),
        "claim_text": claim_text,
    }

    bundle = select_bundle(outcome.decision)
    if outcome.decision is Decision.FIGHT:
        variables = {
            **common,
            "supported_points": _supported_points(advocate_for, checklist, results, evidence_by_id),
        }
    elif outcome.decision is Decision.INSUFFICIENT:
        variables = {
            **common,
            "evidence_summary": evidence_summary,
            "supported_points": _supported_points(advocate_for, checklist, results, evidence_by_id),
            "missing_points": _missing_points(advocate_for, checklist, results),
        }
    else:  # ACCEPT
        variables = {
            **common,
            "evidence_summary": evidence_summary,
            "decisive_points": _decisive_points(advocate_for, checklist, results, evidence_by_id),
        }

    prompt = load_prompt(bundle, variables)
    result = call_text(prompt)
    letter = DraftLetter(
        body=result.text,
        cited_evidence=_extract_cited(result.text, evidence_by_id),
    )
    return LLMResult(
        output=letter,
        model=result.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        stop_reason=result.stop_reason,
    )
