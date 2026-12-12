# evidence_matcher changelog

## 0.4.0
- Revert to claude-haiku-5-5. Measured: Sonnet gave identical accuracy (88.2% status,
  91.7% critical) and slightly worse evidence citations (F1 0.74 vs 0.82, more over-citing),
  and case_006 missed the same way. The hard case is a prompt/label issue, not model-bound,
  so the premium model is not worth its cost here.

## 0.3.0
- Route to claude-sonnet-5-5 (was claude-haiku-5-5). Config/model change, prompt text
  unchanged. Experiment: lift critical-point accuracy on the hard case (case_006).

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
