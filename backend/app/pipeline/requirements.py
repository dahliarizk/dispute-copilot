from app.models import ReasonCodeRule
from app.models.outputs import RequirementChecklist


def _find_rule(code: str, rules: list[ReasonCodeRule]) -> ReasonCodeRule:
    for rule in rules:
        if rule.code == code:
            return rule
    available = ", ".join(r.code for r in rules)
    raise ValueError(f"No rule found for code {code!r}; available codes: {available}")


def build_requirement_checklist(code: str, rules: list[ReasonCodeRule]) -> RequirementChecklist:
    """Select the fixed requirements checklist for a matched reason code.

    Deterministic step: the reason code maps to one set of network
    requirements. No model call, so the downstream pipeline reasons over a
    trustworthy checklist rather than a model's guess at the rules.
    """
    rule = _find_rule(code, rules)
    return RequirementChecklist(
        code=rule.code,
        title=rule.title,
        response_deadline_days=rule.response_deadline_days,
        requirements=list(rule.requirements),
    )
