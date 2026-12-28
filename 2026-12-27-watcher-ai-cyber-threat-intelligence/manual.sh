#!/bin/bash
# Prevent unattended per-topic generation in this disposable lab.
set -eu
docker compose -p watcher-v2-demo exec -T watcher python - <<'PY'
from pathlib import Path
import re
p=Path("threats_watcher/core.py")
s,n=re.subn(r"(?m)^( +)generate_(breaking_news|trendy_word_summary)\([a-z_]+\)$",r"\1pass  # lab: manual summaries only",p.read_text())
assert n==3 or s.count("# lab: manual summaries only")==3
p.write_text(s)
p=Path("threats_watcher/models.py")
s=p.read_text()
assert 'def auto_generate_trendy_word_summary(' in s
if '# lab: request summaries manually' not in s:
 s=re.sub(r'(?m)^(def auto_generate_trendy_word_summary.*:)$',r'\1\n    return  # lab: request summaries manually',s)
 assert '# lab: request summaries manually' in s
 p.write_text(s)
PY
bash "$(dirname "$0")/timeouts.sh"
