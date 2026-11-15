# faithfulness_checker changelog

## 0.2.0
- Permit sound inferences: a conclusion that follows directly from cited evidence is supported,
  not an unsupported claim. Flag only new facts, misattributions, or overstatements.

## 0.1.0
- Initial faithfulness auditor: flags draft claims the evidence does not support.
- Checks substantive factual claims; ignores requests, framing, and (in worksheets)
  statements about missing evidence. Cardholder assertions are not evidence.
