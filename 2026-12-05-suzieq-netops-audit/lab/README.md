# SuzieQ read-only agent audit — lab sources (small, kept)
Heavy artifacts (standalone py3.11 venv, 46M parquet sample store, video frames/intermediates)
were on ./lab (vdc, ephemeral) and are gone after the task — rebuild as needed.

Rebuild:
- Sample data: sparse shallow clone netenglabs/suzieq -> tests/data/parquet (synthetic sample fabric).
- Env: uv python 3.11; `uv pip install suzieq openai`.
- Serve read-only: `sq-rest-server -c suzieq-cfg.yml` (point data-directory at the parquet store; loopback; pick a free port; set a fresh API_KEY).
- Run: `SQ_BASE=http://127.0.0.1:<port>/api/v2 SQ_KEY=<key> SQ_NS=ospf-ibgp AGENT_MODEL=gpt-4.1 python suzieq_agent.py "<task>"`
agent_run.log is the REAL captured run used in the video (read-only; nothing changed).
