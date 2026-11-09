from app.llm import LLMResult, call
from app.models import AdvocateParty, Evidence, RequirementChecklist
from app.models.outputs import EvidenceAssessment
from app.prompts._shared.loader import load_prompt


def _format_requirements(checklist: RequirementChecklist) -> str:
    return "\n".join(f"{r.id}: {r.description}" for r in checklist.requirements)


def _format_evidence(evidence: list[Evidence]) -> str:
    if not evidence:
        return "(no evidence provided)"
    return "\n".join(
        f"{e.evidence_id} [{e.type}, {e.source}, {e.timestamp:%Y-%m-%d}]: {e.text}"
        for e in evidence
    )


def match_evidence_to_requirements(
    checklist: RequirementChecklist,
    evidence: list[Evidence],
    advocate_for: AdvocateParty,
    claim_text: str,
) -> LLMResult[EvidenceAssessment]:
    """Assess each requirement against the evidence, citing what drives each call.

    Reads the evidence neutrally: the advocate party is context only and never
    biases the status toward the side being helped.
    """
    prompt = load_prompt(
        "evidence_matcher",
        {
            "advocate_for": advocate_for.value,
            "claim_text": claim_text,
            "requirements": _format_requirements(checklist),
            "evidence": _format_evidence(evidence),
        },
    )
    return call(prompt, EvidenceAssessment)
