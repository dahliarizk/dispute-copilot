from app.models import DisputeInput, PipelineResult, ReasonCodeRule
from app.pipeline.decision import decide_outcome
from app.pipeline.draft import generate_draft
from app.pipeline.evidence import match_evidence_to_requirements
from app.pipeline.faithfulness import check_faithfulness
from app.pipeline.reason_code import match_reason_code
from app.pipeline.requirements import build_requirement_checklist


def run_pipeline(dispute_input: DisputeInput, rules: list[ReasonCodeRule]) -> PipelineResult:
    """Run the full dispute pipeline end to end.

    match reason code -> look up requirements -> assess evidence -> decide ->
    generate the branch draft -> faithfulness gate. If the draft fails the
    faithfulness check, it is regenerated once; if it fails again it is returned
    marked ``cleared=False`` with the unsupported claims attached. An overclaiming
    draft is never returned as cleared.
    """
    claim = dispute_input.dispute.claim_text
    advocate = dispute_input.advocate_for
    evidence = dispute_input.evidence

    in_tokens = 0
    out_tokens = 0

    match = match_reason_code(claim, rules)
    in_tokens += match.input_tokens
    out_tokens += match.output_tokens

    checklist = build_requirement_checklist(match.output.matched_code, rules)

    assessment = match_evidence_to_requirements(checklist, evidence, advocate, claim)
    in_tokens += assessment.input_tokens
    out_tokens += assessment.output_tokens
    results = assessment.output.results

    outcome = decide_outcome(advocate, checklist, results)

    draft = generate_draft(advocate, checklist, results, outcome, claim, evidence)
    in_tokens += draft.input_tokens
    out_tokens += draft.output_tokens

    faith = check_faithfulness(draft.output.body, evidence)
    in_tokens += faith.input_tokens
    out_tokens += faith.output_tokens

    attempts = 1
    if not faith.output.passed:
        # Regenerate once: a one-off overclaim rarely recurs on a fresh sample.
        draft = generate_draft(advocate, checklist, results, outcome, claim, evidence)
        in_tokens += draft.input_tokens
        out_tokens += draft.output_tokens
        faith = check_faithfulness(draft.output.body, evidence)
        in_tokens += faith.input_tokens
        out_tokens += faith.output_tokens
        attempts = 2

    cleared = faith.output.passed
    return PipelineResult(
        reason_code=match.output.matched_code,
        confidence=match.output.confidence,
        decision=outcome.decision,
        rationale=outcome.rationale,
        requirement_results=results,
        draft=draft.output.body,
        cleared=cleared,
        unsupported_claims=[] if cleared else faith.output.unsupported_claims,
        draft_attempts=attempts,
        input_tokens=in_tokens,
        output_tokens=out_tokens,
    )
