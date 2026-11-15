from pydantic import BaseModel, Field

from app.models.enums import Decision, PointStatus
from app.models.rules import Requirement


class ReasonCodeMatch(BaseModel):
    matched_code: str
    confidence: float
    reasoning: str | None = None


class RequirementChecklist(BaseModel):
    """The deterministic set of requirements to satisfy for a matched code.

    Produced by looking the matched reason code up in the rules; the code
    fully determines which network requirements apply, so this is a plain
    lookup with no model call.
    """

    code: str
    title: str
    response_deadline_days: int
    requirements: list[Requirement]

    @property
    def critical_requirement_ids(self) -> list[str]:
        return [r.id for r in self.requirements if r.critical]


class RequirementResult(BaseModel):
    requirement_id: str
    status: PointStatus
    satisfied_by: list[str] = Field(default_factory=list)
    reasoning: str | None = None


class EvidenceAssessment(BaseModel):
    """One RequirementResult per requirement on the checklist."""

    results: list[RequirementResult] = Field(default_factory=list)


class DecisionOutcome(BaseModel):
    """The deterministic fight / insufficient / accept call, with its rationale."""

    decision: Decision
    rationale: str
    critical_findings: list[RequirementResult] = Field(default_factory=list)


class DraftLetter(BaseModel):
    """A generated draft (representment, gaps worksheet, or accept explanation)."""

    body: str
    cited_evidence: list[str] = Field(default_factory=list)


class FaithfulnessResult(BaseModel):
    passed: bool
    unsupported_claims: list[str] = Field(default_factory=list)


class Representment(BaseModel):
    reason_code: str
    confidence: float
    recommendation: Decision
    requirement_results: list[RequirementResult]
    draft: str
    unsupported_claims: list[str] = Field(default_factory=list)


class PipelineResult(BaseModel):
    """The full end-to-end output of the dispute pipeline, with its trace."""

    reason_code: str
    confidence: float
    decision: Decision
    rationale: str
    requirement_results: list[RequirementResult]
    draft: str
    cleared: bool
    unsupported_claims: list[str] = Field(default_factory=list)
    draft_attempts: int = 1
    input_tokens: int = 0
    output_tokens: int = 0
