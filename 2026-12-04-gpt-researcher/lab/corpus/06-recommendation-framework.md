# Recommendation Framework (SYNTHETIC lab note)

SYNTHETIC (self-written for the lab):

This note does NOT pre-decide the answer; it frames how to weigh the requirements.

Weighting guidance:
- If operational familiarity (R5) and minimizing near-term risk dominate, OSPF is the
  pragmatic choice: the NOC knows it, runbooks exist, and it meets R1-R4 and R7.
- If long-term scalability (R2), clean dual-stack (R3), and extensibility (R6) dominate,
  IS-IS is the stronger long-term choice, at the cost of a retraining period.

A balanced recommendation should state the trade-off explicitly, pick one protocol,
and justify it against the numbered requirements rather than on preference. Whichever
is chosen, enable BFD for convergence (R1) and cryptographic authentication (R7) on all
core adjacencies.
