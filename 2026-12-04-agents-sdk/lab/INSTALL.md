# Install & run (as used in the full-length remake, 2026-12-05)

No Docker. One virtualenv, one pip install, key from the environment.

```
python3 -m venv venv && . venv/bin/activate
pip install openai-agents          # resolved: openai-agents 0.26.2, openai 3.65.0, pydantic 2.14.4 (Python 3.12.16)
export OPENAI_API_KEY=sk-REPLACE_WITH_YOUR_OWN_KEY
export OPENAI_AGENTS_DISABLE_TRACING=1   # optional: quiet trace export in a locked-down lab
```

## Scenarios (lab/agent/run_scenario.py)
Three real runs of the 4-agent change board (Intake, Config, Review, Approver), synthetic BR-EDGE-1 baseline, doc IPs:
- `s1` basic  (CR-1001: disable Telnet + SSHv2)         -> clean pass, 3 handoffs, ~$0.008
- `s2` realistic (CR-2048: restrict SSH to NOC + deny-log) -> genuine reviewer SEND_BACK then fix, 5 handoffs, ~$0.018
- `s3` advanced (CR-3090: SSH ACL + SSHv2 + SNMPv3 + syslog) -> 5 handoffs, ~$0.023
Run:  `./venv/bin/python lab/agent/run_scenario.py s2`   (or s1 / s3)

Gotcha: an agent that must route the work needs `ModelSettings(tool_choice="required")` +
`reset_tool_choice=False`, or it will answer in plain text and the handoff chain stalls.
