from app.models import (
    AdvocateParty,
    Decision,
    PointStatus,
    RequirementChecklist,
    RequirementResult,
)
from app.models.outputs import DecisionOutcome


def side_of(status: PointStatus, advocate_for: AdvocateParty) -> str:
    """Classify a status relative to the advocate.

    Returns 'advocate' (affirmatively for our side), 'opponent' (affirmatively
    for the other side), or 'unresolved' (contested, gap, or not_applicable).
    """
    if advocate_for is AdvocateParty.CONSUMER:
        ours, theirs = PointStatus.CONSUMER_SUPPORTED, PointStatus.MERCHANT_SUPPORTED
    else:
        ours, theirs = PointStatus.MERCHANT_SUPPORTED, PointStatus.CONSUMER_SUPPORTED
    if status is ours:
        return "advocate"
    if status is theirs:
        return "opponent"
    return "unresolved"


def decide_outcome(
    advocate_for: AdvocateParty,
    checklist: RequirementChecklist,
    results: list[RequirementResult],
) -> DecisionOutcome:
    """Turn the per-requirement assessment into a fight / insufficient / accept call.

    Deterministic. Only the critical requirements decide the outcome, read
    relative to the advocate. Precedence: a critical point affirmatively lost to
    the opponent -> accept; any critical point unresolved or missing -> insufficient;
    only when every critical point is affirmatively ours -> fight.
    """
    by_id = {r.requirement_id: r for r in results}

    findings: list[RequirementResult] = []
    sides: list[str] = []
    missing: list[str] = []
    for cid in checklist.critical_requirement_ids:
        res = by_id.get(cid)
        if res is None:
            missing.append(cid)
            continue
        findings.append(res)
        sides.append(side_of(res.status, advocate_for))

    ids = ", ".join(checklist.critical_requirement_ids) or "(none)"

    if not checklist.critical_requirement_ids:
        return DecisionOutcome(
            decision=Decision.INSUFFICIENT,
            rationale="No critical requirement is defined, so no winnable point can be confirmed.",
            critical_findings=findings,
        )
    if "opponent" in sides:
        decision = Decision.ACCEPT
        rationale = (
            f"A critical point ({ids}) is affirmatively established for the opponent, "
            "so the dispute is not winnable."
        )
    elif missing or "unresolved" in sides:
        decision = Decision.INSUFFICIENT
        reason = "missing an assessment" if missing else "contested, a gap, or not applicable"
        rationale = (
            f"A critical point ({ids}) is unresolved ({reason}); the case is not "
            "strong enough to submit without more evidence."
        )
    else:
        decision = Decision.FIGHT
        rationale = f"Every critical point ({ids}) is affirmatively supported for the advocate."

    return DecisionOutcome(decision=decision, rationale=rationale, critical_findings=findings)
