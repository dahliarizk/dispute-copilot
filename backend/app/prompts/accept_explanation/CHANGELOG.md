# accept_explanation changelog

## 0.4.0
- Add shared draft_honesty block: forbid asserting cardholder actions, motivations, or
  third-party facts not in the evidence (the overclaim pattern seen on both Haiku and
  Sonnet). Prompt-text change; model unchanged (claude-haiku-5-5).

## 0.3.0
- Tested claude-sonnet-5-5 on this draft generator, then reverted to claude-haiku-5-5.
  Measured (e2e): Sonnet lifted the faithfulness cleared rate to 9/12 vs Haiku's ~7/12, but
  against a stale pre-framing-fix baseline, and the remaining overclaims were a shared,
  prompt-fixable pattern (asserting cardholder actions/states not in evidence). Not worth
  ~10x draft cost; staying on Haiku.

## 0.2.0
- Receive the evidence on file; reference only listed evidence and never invent merchant records or rebuttals.

## 0.1.0
- Initial accept-branch explanation generator.
- Explains the decisive opponent-supported point honestly; no manufactured silver lining.
