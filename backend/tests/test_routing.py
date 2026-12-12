"""Branch-routing tests: deterministic, no API calls.

Confirm the pipeline routes each case to the correct branch — fight, the
should-halt branch (insufficient), and accept — plus the decision precedence
and safe-default edges that no seed case exercises. The should-flag branch
(faithfulness) is model-driven and is covered by the faithfulness fixtures.
"""

from app.models import (
    AdvocateParty,
    Decision,
    EvidenceType,
    PointStatus,
    Requirement,
    RequirementChecklist,
    RequirementResult,
)
from app.pipeline.decision import decide_outcome, side_of
from app.pipeline.draft import select_bundle

CONSUMER = AdvocateParty.CONSUMER
MERCHANT = AdvocateParty.MERCHANT

CS = PointStatus.CONSUMER_SUPPORTED
MS = PointStatus.MERCHANT_SUPPORTED
GAP = PointStatus.GAP
CONT = PointStatus.CONTESTED
NA = PointStatus.NOT_APPLICABLE


def _checklist(reqs: list[tuple[str, bool]]) -> RequirementChecklist:
    return RequirementChecklist(
        code="13.x",
        title="Test",
        response_deadline_days=30,
        requirements=[
            Requirement(
                id=rid,
                description="requirement",
                accepted_evidence=[EvidenceType.EMAIL],
                critical=crit,
            )
            for rid, crit in reqs
        ],
    )


def _results(items: list[tuple[str, PointStatus]]) -> list[RequirementResult]:
    return [RequirementResult(requirement_id=rid, status=st) for rid, st in items]


def _decide(advocate: AdvocateParty, reqs, results) -> Decision:
    return decide_outcome(advocate, _checklist(reqs), _results(results)).decision


# ---- select_bundle: every decision routes to its draft bundle ----


def test_select_bundle_maps_each_decision() -> None:
    assert select_bundle(Decision.FIGHT) == "representment"
    assert select_bundle(Decision.INSUFFICIENT) == "gaps_worksheet"
    assert select_bundle(Decision.ACCEPT) == "accept_explanation"


def test_select_bundle_covers_every_decision() -> None:
    for decision in Decision:
        assert isinstance(select_bundle(decision), str)


# ---- side_of: status read relative to the advocate ----


def test_side_of_for_consumer() -> None:
    assert side_of(CS, CONSUMER) == "advocate"
    assert side_of(MS, CONSUMER) == "opponent"
    for status in (CONT, GAP, NA):
        assert side_of(status, CONSUMER) == "unresolved"


def test_side_of_for_merchant() -> None:
    assert side_of(MS, MERCHANT) == "advocate"
    assert side_of(CS, MERCHANT) == "opponent"


# ---- decide_outcome: the three core branches ----


def test_fight_when_critical_supported_for_advocate() -> None:
    got = _decide(CONSUMER, [("r1", True)], [("r1", CS)])
    assert got is Decision.FIGHT


def test_accept_when_critical_lost_to_opponent() -> None:
    got = _decide(CONSUMER, [("r1", True)], [("r1", MS)])
    assert got is Decision.ACCEPT


def test_insufficient_when_critical_gap() -> None:
    got = _decide(CONSUMER, [("r1", True)], [("r1", GAP)])
    assert got is Decision.INSUFFICIENT


def test_insufficient_when_critical_contested() -> None:
    got = _decide(CONSUMER, [("r1", True)], [("r1", CONT)])
    assert got is Decision.INSUFFICIENT


def test_merchant_advocate_fights_on_merchant_supported() -> None:
    got = _decide(MERCHANT, [("r1", True)], [("r1", MS)])
    assert got is Decision.FIGHT


# ---- non-critical points never override the critical one ----


def test_supported_noncritical_does_not_rescue_critical_gap() -> None:
    got = _decide(CONSUMER, [("r1", True), ("r2", False)], [("r1", GAP), ("r2", CS)])
    assert got is Decision.INSUFFICIENT


# ---- safe defaults (edges no seed case exercises) ----


def test_missing_critical_result_defaults_insufficient() -> None:
    got = _decide(CONSUMER, [("r1", True)], [])
    assert got is Decision.INSUFFICIENT


def test_no_critical_requirement_defaults_insufficient() -> None:
    got = _decide(CONSUMER, [("r1", False)], [("r1", CS)])
    assert got is Decision.INSUFFICIENT


def test_not_applicable_critical_is_insufficient() -> None:
    got = _decide(CONSUMER, [("r1", True)], [("r1", NA)])
    assert got is Decision.INSUFFICIENT


# ---- multiple critical points: precedence accept > insufficient > fight ----


def test_multiple_critical_opponent_dominates_to_accept() -> None:
    got = _decide(CONSUMER, [("r1", True), ("r2", True)], [("r1", CS), ("r2", MS)])
    assert got is Decision.ACCEPT


def test_multiple_critical_unresolved_blocks_fight() -> None:
    got = _decide(CONSUMER, [("r1", True), ("r2", True)], [("r1", CS), ("r2", GAP)])
    assert got is Decision.INSUFFICIENT


def test_all_critical_supported_is_fight() -> None:
    got = _decide(CONSUMER, [("r1", True), ("r2", True)], [("r1", CS), ("r2", CS)])
    assert got is Decision.FIGHT
