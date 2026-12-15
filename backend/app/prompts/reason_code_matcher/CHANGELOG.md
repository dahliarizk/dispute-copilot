# reason_code_matcher — changelog

## 0.4.0
- Add disambiguation for the refund/cancellation codes introduced in P3: 13.2 (recurring) vs
  13.7 (one-off cancelled/returned), and 13.6 (already-agreed credit not posted) vs 13.7
  (cancellation/return entitlement). Driven by two P3 matcher misses on these boundaries.
- Raise max_tokens 500 -> 1024 to avoid rare structured-output truncation on the longer prompt.

## v0.3.0 (2026-10-25)
- Adapted to anthropic SDK 2.3.0. Structured output now comes from the Pydantic
  output model (ReasonCodeMatch) via messages.parse(); schema.json is retired
  (schema is derived from the model). Dropped temperature (no longer an SDK
  parameter); determinism is handled by the model. matched_code validation
  against the loaded rules moves into the pipeline step.

## v0.2.0 (2026-10-25)
- Refined system prompt (reframe, 13.3-vs-13.5 disambiguation, confidence
  calibration); runtime code definitions; claim-text-only; fresh examples.

## v0.1.0 (2026-10-25)
- Initial bundle scaffold.
