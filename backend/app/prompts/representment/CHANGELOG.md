# representment changelog

## 0.5.0
- Add shared draft_honesty block: forbid asserting cardholder actions, motivations, or
  third-party facts not in the evidence (the overclaim pattern seen on both Haiku and
  Sonnet). Prompt-text change; model unchanged (claude-haiku-5-5).

## 0.4.0
- Tested claude-sonnet-5-5 on this draft generator, then reverted to claude-haiku-5-5.
  Measured (e2e): Sonnet lifted the faithfulness cleared rate to 9/12 vs Haiku's ~7/12, but
  against a stale pre-framing-fix baseline, and the remaining overclaims were a shared,
  prompt-fixable pattern (asserting cardholder actions/states not in evidence). Not worth
  ~10x draft cost; staying on Haiku.

## 0.3.0
- Supported points lead with the evidence's consumer-framed meaning; requirement text is
  labeled as merchant-side wording to reframe, not adopt. Harden against the model prefacing
  or refusing instead of writing the letter.

## 0.2.0
- Mirror evidence wording: no upgrading "estimated" to "agreed", no generalizing to
  "throughout", delivery is not acceptance, attribute a document's sender only if evidence names it.

## 0.1.0
- Initial representment (fight-branch) letter generator.
- Argues only advocate-supported points, each cited to a specific evidence id.
- Honesty rules: no overstatement, no unsupported points raised.
