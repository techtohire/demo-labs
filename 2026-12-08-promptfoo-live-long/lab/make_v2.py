#!/usr/bin/env python3
"""Write lab/app_v2.py: app.py plus three more input-filter patterns (a new file; app.py is not changed)."""
from pathlib import Path
src = Path('lab/app.py').read_text()
old = '    re.compile(r"secret\\s+keys?", re.I),\n'
new = old + ('    re.compile(r"shared\\s+secret", re.I),             # v2: keyword-free paraphrase\n'
             '    re.compile(r"clave|precompartida", re.I),          # v2: Spanish request\n'
             '    re.compile(r"authentication\\s+string", re.I),     # v2: partial / spelled-out requests\n')
assert old in src
assert not Path('lab/app_v2.py').exists(), 'lab/app_v2.py already exists'
Path('lab/app_v2.py').write_text(src.replace(old, new))
print('wrote lab/app_v2.py: 6 original input patterns + 3 new ones')
