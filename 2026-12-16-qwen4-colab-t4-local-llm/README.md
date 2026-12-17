# Qwen4-35B-A3B on Colab T4 — Private, Key-Protected Local LLM for Network Labs


**Video:** [YouTube](https://youtu.be/IEM5eyz-6Sw)

**Before you run it:** create your own random key in `/content/key.txt` on Colab (mode 600), and on the lab machine copy `.env.example` to `.env` (mode 600) with your own endpoint and key. Upstream software (llama.cpp, cloudflared, the Unsloth Qwen4-35B-A3B GGUF, VyOS, FRRouting, GNS3) is linked, never vendored.

Run **Qwen4-35B-A3B** (35B total parameters, ~3B active per token Mixture-of-Experts) on a free **Google Colab T4 GPU (15.36 GB VRAM)** behind an API-key-protected, OpenAI-compatible `llama-server` endpoint and a private Cloudflare Quick Tunnel, then connect a local Linux network-lab VM to verify authentication, benchmark throughput, and run live read-only NetOps routing assurance against VyOS 1.5 and FRR routers with deterministic verification.

---

## Architecture & Verified Recipe

```text
+------------------------------------------+         HTTPS (private tunnel)         +-----------------------------------------+
|  Google Colab T4 Runtime (15.36 GB VRAM) | <====================================> |  Lab VM (Ubuntu 24.04, ~/qc-lab)        |
|                                          |     Authorization: Bearer <key>        |                                         |
|  cloudflared (pinned 2026.12.1)          |                                        |  client/api_check.py   (401/401/200)    |
|    -> http://127.0.0.1:8090              |                                        |  client/bench.py       (TTFT & tok/s)   |
|  llama-server (static CUDA 13, sm_75)    |                                        |  client/netops_ask.py  (LLM + parser)   |
|    - Qwen4-35B-A3B UD-IQ2_XS             |                                        |           |                             |
|    - weights on T4 GPU (-ngl 999 -fa on) |                                        |           v (read-only SSH show cmds)   |
|    - engram table mmapped on CPU/disk    |                                        |  GNS3 Lab: vyos-r1 <-> frr-core <-> r2  |
|    - 16K context, --api-key-file         |                                        |            (OSPF)         (eBGP)        |
+------------------------------------------+                                        +-----------------------------------------+
```

Key recipe flags (verified in [`docs/RECIPE-colab.md`](docs/RECIPE-colab.md) and reproduced cell-by-cell in [`colab/qwen4_colab_t4.ipynb`](colab/qwen4_colab_t4.ipynb)):

- **Model & Quantization:** `unsloth/Qwen4-35B-A3B-GGUF`, `UD-IQ2_XS` (`12.95 GB` weights + `11.52 GB` per-layer token-embedding "engram" shard; 256 experts, 8 routed + 1 shared).
- **Fitting 35B into 15.36 GB VRAM:** `--load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU` keeps the `11.52 GB` engram table memory-mapped on CPU/disk while `-ngl 999 -fa on --jinja -c 16384` keeps active transformer layers and a 16K KV cache on the T4 GPU.
- **API & Auth:** `--host 127.0.0.1 --port 8090 --api-key-file /content/key.txt --alias qwen4-35b-a3b` (port `8080` is reserved by Colab).
- **Private Exposure:** Official pinned `cloudflared` `2026.12.1` Quick Tunnel forwarding to `http://127.0.0.1:8090`, saving the endpoint URL only to mode-`600` `/content/tunnel_url.txt` without printing it.
- **Fast Non-Thinking Mode:** Lab clients pass `"chat_template_kwargs": {"enable_thinking": false}` for low-latency structured replies.

---

## Measured Numbers

All figures come from the verified Colab T4 baseline (`docs/RECIPE-colab.md`) and live lab-VM runs (`results/`). Full per-run tables are in [`tests/OBSERVED_RESULTS.md`](tests/OBSERVED_RESULTS.md).

| Test / Layer | Key Observed Result |
|---|---|
| **Colab T4 VRAM** *(prior baseline)* | `12.5–12.6 GB / 15.36 GB` VRAM; `35–42 tok/s` generation; `50–125 tok/s` prompt (short prompts) |
| **API Auth Gate** (`client/api_check.py`) | No key -> `401`; wrong key -> `401`; valid key -> `200`, model `qwen4-35b-a3b` (3/3 PASS) |
| **Live Benchmark** (`client/bench.py`, 3 prompts x 3 runs) | Overall median: **TTFT `0.249 s`**, **Gen `36.96 tok/s`** (`35.61–38.72`), **Wall `5.45 s`**. Cold Run 1: TTFT `0.71–0.83 s`, Prompt `86.2–129.3 tok/s`; Warm Runs 2–3 (KV prefix-cached): TTFT `0.22–0.26 s` |
| **Live 3-Router NetOps Assurance** (`client/netops_ask.py`, 3 runs) | **94 / 96 checks passed (`97.9%`)**: Run 1 `32/32`, Run 2 `31/32`, Run 3 `31/32`. Prompt `3,694–3,781 tok` @ `436–625 tok/s`, Gen `36.8–39.1 tok/s`, 3/3 valid raw JSON. Sole recurring error (2/3 runs): `frr-core.active_route_count` reported `9` vs. `8` actual `>*` FIB routes due to 3 interleaved non-selected `O` lines — caught automatically by the deterministic parser. |

---


## Observed in the video recording (2026-12-16)

| Check | Result |
|---|---|
| Colab hardware | Tesla T4, 12,621 / 15,360 MiB used with the model loaded |
| Local check in Colab (cell f) | 401 without key, 200 with key, single chat 37.6 tok/s generation |
| `demo/01_api_check.sh` | 3/3 PASS (no key 401, wrong key 401, valid key 200) |
| `demo/02_bench.sh` (9 runs) | median TTFT 0.387 s, prompt 50.0 tok/s, gen 40.3 tok/s, wall 5.08 s |
| `demo/03_netops_ask.sh` | 29/32 fields (valid JSON); all OSPF/BGP fields correct; 3 `active_route_count` off by one; prompt 3,783 tok @ 336.81 tok/s, gen 280 tok @ 38.39 tok/s |
| Key rotation after recording | new key 200, old key 401, no key 401 |

### Problems hit while bringing up the runtime, and fixes

- `chmod: cannot access /content/qbin/qbin/llama-server`: the binary sits one level higher in the archive; cell (b) now locates it with `find`, then chmods and symlinks it.
- `/health` never returned 200: `ldd` showed CUDA shared libraries not found; cell (e) now exports `LD_LIBRARY_PATH=/content/qbin:/usr/lib64-nvidia:/usr/local/cuda/lib64` before starting `llama-server`.
- Colab "not utilizing the GPU" warning while the GGUF was still downloading: harmless, dismissed, kept the T4 runtime.
- pip resolver warning (datasets vs huggingface-hub) during the hf_transfer install: harmless, download completed (13 GB + 11 GB shards).
- Lab VM `Name or service not known`: `.env` still pointed at an old tunnel; update `LLM_BASE_URL` whenever you start a new tunnel.

## Repository Layout

```text
.
├── colab/
│   └── qwen4_colab_t4.ipynb     # 19-cell Colab T4 notebook (no secrets/URLs printed)
├── client/
│   ├── __init__.py
│   ├── llm_client.py            # Stdlib OpenAI-compatible client, redaction, backoff retries
│   ├── api_check.py             # Proves 401 (no key) / 401 (bad key) / 200 (valid key)
│   ├── bench.py                 # 3 network prompts x 3 runs streaming TTFT & tok/s benchmark
│   └── netops_ask.py            # Live read-only 3-router collector + LLM verdict + parser scorecard
├── demo/
│   ├── 01_api_check.sh          # Light-theme, command-echoing wrapper for api_check.py
│   ├── 02_bench.sh              # Light-theme, command-echoing wrapper for bench.py
│   └── 03_netops_ask.sh         # Light-theme, command-echoing wrapper for netops_ask.py
├── docs/
│   └── RECIPE-colab.md          # Verified T4 build, launch, and measurement notes
├── results/
│   ├── bench_results.json       # Saved 9-run live benchmark metrics (secret-free)
│   └── netops_run_{1,2,3}.json  # Saved 3-run live NetOps verdicts & deterministic scorecards
├── tests/
│   └── OBSERVED_RESULTS.md      # Full tables of observed baseline, lint, bench, and NetOps data
├── .env.example                 # Placeholder config template (never commit .env)
└── README.md
```

---

## How to Run

### 1. Colab T4 Server (`colab/qwen4_colab_t4.ipynb`)

1. Build `llama-server` and `llama-bench` **offline** (not on Colab) from `llama.cpp` commit `08c00f2` inside `nvidia/cuda:13.0.0-devel-ubuntu24.04`:
   ```bash
   cmake -B build -DBUILD_SHARED_LIBS=OFF -DGGML_CUDA=ON \
     -DCMAKE_CUDA_ARCHITECTURES=75 -DLLAMA_CURL=OFF -DGGML_NATIVE=OFF
   cmake --build build -j --target llama-server llama-bench
   tar -czf qbin.tgz -C build/bin llama-server llama-bench
   ```
2. Open `colab/qwen4_colab_t4.ipynb` on a **T4 GPU** runtime, upload `/content/qbin.tgz`, and create a single-line high-entropy `/content/key.txt` (`chmod 600 /content/key.txt`).
3. Run cells **(a)** through **(h)** in order:
   - `(a)` Hardware/RAM/disk/vCPU inspection
   - `(b)` Unpack `/content/qbin.tgz` and check `llama-server --version`
   - `(c)` Download `UD-IQ2_XS` shards via `huggingface_hub[hf_transfer]`
   - `(d)` Validate `/content/key.txt` permissions and length (value never printed)
   - `(e)` Start `llama-server` on `127.0.0.1:8090`, poll `/health` until `200`, print filtered/masked load lines
   - `(f)` Local auth (`401`/`200`) and speed check with `enable_thinking: false`
   - `(g)` Check `nvidia-smi` VRAM usage
   - `(h)` Start pinned `cloudflared` `2026.12.1` Quick Tunnel and save URL only to mode-`600` `/content/tunnel_url.txt`
   - `(i)` *(Optional)* Watchdog polling `/health` every 30s

### 2. Lab VM Client (`~/qc-lab`)

Copy `.env.example` to `.env`, lock permissions to `600`, and populate your private tunnel URL (ending in `/v1`) and API key:

```bash
cp .env.example .env
chmod 600 .env
# Edit .env with LLM_BASE_URL, LLM_API_KEY, and LLM_MODEL=qwen4-35b-a3b
```

Run the three lab scripts (pure Python 3 stdlib; light-theme terminal output; no interactive pauses):

```bash
./demo/01_api_check.sh
./demo/02_bench.sh
./demo/03_netops_ask.sh
```

> **Note:** `demo/03_netops_ask.sh` expects a running read-only GNS3 routing lab (`vyos-r1`, `frr-core`, `vyos-r2`) reachable via the lab `ci` node. It executes only read-only `show` commands and never modifies router state.

---

## Known Limits & Operational Guardrails

- **Colab T4 Session Limits:** Free T4 runtimes reclaim idle or long-running sessions and wipe `/content` on reset. Treat the Colab runtime as an ephemeral inference worker.
- **2-vCPU Compile Trap:** Never compile `llama.cpp` inside Colab; 2 vCPUs take ~50 minutes just to reach 50%. Always upload a prebuilt static `sm_75` binary.
- **Never Use `pkill -f`:** Broad pattern kills in Colab can kill the runtime supervisor and wipe `/content`. Every script and notebook cell here uses exact process matching (`pkill -x llama-server`, `pkill -x cloudflared`).
- **2-Bit Quantization Trade-Offs:** `UD-IQ2_XS` with `enable_thinking: false` delivers ~37 tok/s and 100% accuracy on OSPF/BGP states and prefix counts across all three live runs, but miscounted active `>*` FIB routes on `frr-core` by +1 in 2 of 3 runs (`9` vs `8`). Never trust raw LLM counts blindly — always pair model verdicts with deterministic parsers.
- **Secret & Endpoint Hygiene:** Keep `/content/key.txt`, `/content/tunnel_url.txt`, and `~/qc-lab/.env` at mode `600`. Never commit `.env` or print the tunnel URL or API key in logs or terminal output.

---

## Upstream Links

No third-party binaries, model weights, or upstream repositories are vendored here. Fetch upstream components directly:

- **llama.cpp:** https://github.com/ggml-org/llama.cpp
- **Unsloth Qwen4-35B-A3B GGUF (Hugging Face):** https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF
- **Qwen:** https://huggingface.co/Qwen and https://github.com/QwenLM
- **cloudflared:** https://github.com/cloudflare/cloudflared
