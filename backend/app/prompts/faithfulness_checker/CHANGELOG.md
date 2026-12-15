# faithfulness_checker changelog

## 0.4.0
- Extend the tool-supplied-metadata exemption to dispute-record facts (disputed amount and
  currency, transaction and dispute-filing dates). Surfaced in P3: good drafts were flagged for
  stating the disputed amount, which lives in the dispute record, not an evidence item.

## 0.3.0
- Exempt tool-supplied procedural metadata (response deadline, reason code, filing party,
  requirement framing) from faithfulness checks; these are not evidentiary claims.

## 0.2.0
- Permit sound inferences: a conclusion that follows directly from cited evidence is supported,
  not an unsupported claim. Flag only new facts, misattributions, or overstatements.

## 0.1.0
- Initial faithfulness auditor: flags draft claims the evidence does not support.
- Checks substantive factual claims; ignores requests, framing, and (in worksheets)
  statements about missing evidence. Cardholder assertions are not evidence.
