from app.llm import LLMResult, call
from app.models import Evidence, FaithfulnessResult
from app.prompts._shared.loader import load_prompt


def _format_evidence(evidence: list[Evidence]) -> str:
    if not evidence:
        return "(no evidence on file)"
    return "\n".join(
        f"{e.evidence_id} [{e.type}, {e.source}, {e.timestamp:%Y-%m-%d}]: {e.text}"
        for e in evidence
    )


def check_faithfulness(draft_body: str, evidence: list[Evidence]) -> LLMResult[FaithfulnessResult]:
    """Audit a draft against the evidence, flagging any unsupported claim.

    The release gate: sees only the draft and the evidence (not the pipeline's
    own findings), so it is an independent check that every claim traces to proof.
    """
    prompt = load_prompt(
        "faithfulness_checker",
        {"draft": draft_body, "evidence": _format_evidence(evidence)},
    )
    return call(prompt, FaithfulnessResult)
