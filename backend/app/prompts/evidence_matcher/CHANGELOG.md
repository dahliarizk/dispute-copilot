# evidence_matcher changelog

## 0.2.0
- Sharpen gap vs contested: dueling unsupported assertions are a gap (shared absence of proof), not a contest.
- Define "affirmative proof"; a party's own say-so (cardholder claim, generic merchant denial) is not evidence.
- Harden not_applicable: a conditional point whose precondition never occurred is not_applicable, never gap.
- Add ordered decision discipline and a "prefer the weaker status when unproven" rule to curb overclaiming.
- Tighten citation: cite only evidence that directly drives the status; gap/not_applicable cite nothing.

## 0.1.0
- Initial evidence-to-requirement matcher.
- Per-requirement status (consumer_supported / merchant_supported / contested / gap / not_applicable) with evidence-id citations.
- Neutral-read honesty guardrail: willing to return advocate-unfavorable statuses.
- Fresh few-shot examples (not drawn from the seed eval cases).
