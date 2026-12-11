# Install & run (as used in the full-length remake, 2026-12-05)

No Docker. SuzieQ pins Python < 3.12, so pin a standalone 3.11 with uv.

```
uv python install 3.11
uv venv --python 3.11 venv && . venv/bin/activate
uv pip install suzieq openai     # resolved: suzieq 0.25.0, pandas 1.5.3, pyarrow 14.0.2,
                                 #           fastapi 0.133.1, uvicorn 0.35.0, openai 3.65.0 (Python 3.11.18)
export OPENAI_API_KEY=sk-REPLACE_WITH_YOUR_OWN_KEY
```

Sample data: SuzieQ's own synthetic multi-vendor fabric (sparse clone of netenglabs/suzieq tests/data/parquet, ~46 MB).
Config (suzieq-cfg.yml) serves the REST API read-only on loopback; the default port may be taken on a shared box, so pick a free high port.

Start the API, then run the agent:
```
./venv/bin/sq-rest-server -c cfg/suzieq-cfg.yml &
export SQ_BASE=http://127.0.0.1:<port>/api/v2 SQ_KEY=<key> SQ_NS=ospf-ibgp
./venv/bin/python lab/agent/suzieq_scenario.py s2     # or s1 / s3
```

## Scenarios (lab/agent/suzieq_scenario.py)
Three real READ-ONLY audits over the ospf-ibgp sample fabric (the agent never changes anything):
- `s1` overview     -> inventory + bgp/ospf assert; catches a down session + AF mismatch (3 queries, ~$0.01)
- `s2` root-cause   -> isolates a down BGP session: a MISSING neighbor on spine02, with interface/LLDP evidence (20 queries, ~$0.18)
- `s3` path trace   -> end-to-end path server101 to server104; proves reachability holds + fault is off-path (11 queries, ~$0.05)

Troubleshooting: an HTTP 401 means a missing API key; a 422 means an illegal table+verb (the body lists valid verbs);
an empty [] result is not an error - it can be the finding (the missing BGP neighbor WAS the root cause).
