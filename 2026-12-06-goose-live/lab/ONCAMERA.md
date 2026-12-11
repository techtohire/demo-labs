# On-Camera Runbook: Goose CLI + Local Ollama `qwen3:8b` NetOps Demo

Run every command below inside a fresh terminal on the Ubuntu 24.04 lab vee em (light theme, `demo@demo-lab`). All traffic stays on `127.0.0.1` and all test data uses RFC 5737 documentation subnets only.

## 1. Prepare workspace and verify local Ollama (~15s)

```bash
mkdir -p ~/goose-lab/testdata && cd ~/goose-lab
lsb_release -ds && python3 --version && ollama --version && ollama list
curl -s http://127.0.0.1:11434/api/tags | grep -o '"name":"[^"]*"'
```

Expected: Ubuntu 24.04.5 LTS, Python 3.12.3, Ollama 0.40.21, and `qwen3:8b` already pulled locally.

## 2. Install prerequisite `bzip2` and official Goose CLI (~25s)

Ubuntu 24.04 minimal desktop does not ship `bzip2`, which the Goose `.tar.bz2` installer needs.

```bash
sudo apt-get update -qq && sudo apt-get install -y -qq bzip2
curl -fsSL https://github.com/aaif-goose/goose/releases/download/stable/download_cli.sh | CONFIGURE=false GOOSE_VERSION=v1.61.1 bash
export PATH="$HOME/.local/bin:$PATH"
goose --version
```

Expected: `1.61.1`.

## 3. Configure Goose for local Ollama (`goose configure`) (~30s)

```bash
goose configure
```

Interactive menu selections:
1. Share anonymous usage data? -> **No**
2. How would you like to set up your provider? -> **Manual Configuration**
3. Which model provider should we use? -> **Search all providers...** -> type `ollama` -> **Ollama**
4. `OLLAMA_HOST` -> `http://127.0.0.1:11434`
5. Configure advanced settings? -> **No**
6. Select a model -> **qwen3:8b**
7. Goose mode -> **Auto Mode**

Verify the written config:

```bash
cat ~/.config/goose/config.yaml
```

## 4. Stage RFC 5737 NetOps JSON fixtures (~10s)

Copy `testdata/inventory_clean.json` and `testdata/inventory_risky.json` into `~/goose-lab/testdata/` and preview `inventory_clean.json`:

```bash
ls -la ~/goose-lab/testdata/
head -n 20 ~/goose-lab/testdata/inventory_clean.json
```

## 5. Speed tip for CPU-only `qwen3:8b`: disable thinking (~20s demo)

On CPU-only Ollama, default `qwen3:8b` thinking took **197.19s** for a 2-turn smoke write. Setting `GOOSE_THINKING_EFFORT=none` (which passes `reasoning_effort: "none"` to Ollama) cuts the same smoke test to **17.97s** (~11x faster), and `--no-profile --with-builtin developer` avoids loading unused extensions.

```bash
export GOOSE_THINKING_EFFORT=none
```

## 6. Headless Goose build: generate `subnet_auditor.py` (~3.5 min on CPU-only 8B)

Observed duration in lab: **219.50s**.

```bash
goose run \
  --no-profile \
  --with-builtin developer \
  --no-session \
  --max-turns 5 \
  --stats \
  -t 'Create subnet_auditor.py using only Python 3 standard library (json, ipaddress, sys). It takes one CLI arg: path to a JSON file with key "subnets" containing objects with keys: id, site, vlan, role, cidr, gateway, device. Check for overlapping IPv4 CIDRs and duplicate (site, vlan) entries. Print a concise plain-text report listing each finding and a summary count. Exit 0 if clean, exit 1 if any issues are found. Write subnet_auditor.py and reply DONE.'
```

## 7. Test V1 on clean and risky inventories (~5s)

```bash
python3 subnet_auditor.py testdata/inventory_clean.json; echo "EXIT=$?"
python3 subnet_auditor.py testdata/inventory_risky.json; echo "EXIT=$?"
```

Observed V1 results:
- Clean inventory: passes (`EXIT=0`).
- Risky inventory: prints only `Invalid CIDR: 192.0.2.999/24` and aborts early (`EXIT=1`), missing all 4 overlapping pairs, the duplicate `(site, vlan)` pair, and silently normalizing host-bits-set `rsk-005` (`198.51.100.5/25`) because it parsed directly with `strict=False`.

## 8. Headless Goose repair + 8B caveats (~2-4.5 min on CPU-only 8B)

Observed 8B lesson: asking `qwen3:8b` to `edit` a file blindly without reading it causes failed match retries; instructing a full-file `write` (or quoting exact target lines for surgical `edit` with `--max-tool-repetitions 2`) succeeds reliably.

```bash
goose run \
  --no-profile \
  --with-builtin developer \
  --no-session \
  --max-turns 4 \
  --max-tool-repetitions 2 \
  --stats \
  -t 'Testing subnet_auditor.py on testdata/inventory_risky.json printed only "Invalid CIDR: 192.0.2.999/24" and exited early, missing all overlaps, duplicates, and host-bits-set CIDRs. Overwrite subnet_auditor.py completely using the write tool (do not use edit). Keep Python 3 standard library only (json, ipaddress, sys). Read the JSON path from sys.argv[1] (key "subnets", entries with id, site, vlan, role, cidr, gateway, device). Implement: (1) Try ipaddress.IPv4Network(cidr, strict=True); if ValueError, try ipaddress.IPv4Network(cidr, strict=False) — if that succeeds, record a host-bits-set finding (id, original cidr, normalized str(net)) and still include (id, net) in overlap checks; if strict=False also raises ValueError, record an invalid CIDR finding (id, cidr) and continue without exiting early. (2) Track seen_site_vlan = set() and duplicate_site_vlan = set() for duplicate (site, vlan) pairs. (3) Check all pairwise overlaps with net1.overlaps(net2). (4) Print counts and details for Invalid CIDRs, Host bits set CIDRs, Duplicate (site, vlan) pairs, and Overlapping CIDRs. Exit 0 if all four counts are 0, else exit 1. Write subnet_auditor.py and reply DONE.'
```

## 9. Re-test repaired `subnet_auditor.py` (~5s)

```bash
python3 subnet_auditor.py testdata/inventory_clean.json; echo "EXIT=$?"
python3 subnet_auditor.py testdata/inventory_risky.json; echo "EXIT=$?"
```

Expected final results:
- `inventory_clean.json`: all 4 counts `0`, `EXIT=0`.
- `inventory_risky.json`: `EXIT=1`, reporting `1` invalid CIDR (`rsk-007`), `1` host-bits-set CIDR (`rsk-005` -> `198.51.100.0/25`), `1` duplicate `(site, vlan)` (`branch-north`, `210`), and `4` overlapping CIDR pairs (`rsk-001`/`rsk-002`, `rsk-003`/`rsk-004`, `rsk-005`/`rsk-006`, `rsk-008`/`rsk-009`).
