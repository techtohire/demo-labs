#!/bin/bash
set -eu
docker compose -p watcher-v2-demo exec -T watcher python - <<'PY'
from pathlib import Path
for filename,a,b in [('llm_gateway/router.py','kwargs.get("timeout", 120)','kwargs.get("timeout", 720)'),('connectors/contrib/common_llm.py','"timeout": 10,','"timeout": 720,')]:
 p=Path(filename)
 s=p.read_text()
 assert a in s or b in s,filename
 p.write_text(s.replace(a,b))
 print(filename,b)
PY
docker compose -p watcher-v2-demo restart watcher
