# Qwen4-35B-A3B on a Colab T4 behind an OpenAI-compatible API (verified 2026-12-15)

Model: unsloth/Qwen4-35B-A3B-GGUF, quant UD-IQ2_XS (12.95 GB weights + 11.52 GB per-layer token-embedding ("engram") file, mmapped from disk). 35B total parameters, about 3B active per token (MoE, 256 experts, 8 routed + 1 shared).
Runtime: Colab T4 (15360 MiB VRAM, about 12.7 GB RAM, 2 vCPU, CUDA 13.0, Ubuntu 24.04, glibc 2.39).

1. Do not build llama.cpp on Colab (2 vCPU: about 50 min to 50%). Use a prebuilt static binary (llama.cpp 08c00f2, sm_75, CUDA 13) built elsewhere with the nvidia/cuda:13.0.0-devel-ubuntu24.04 image:
   cmake -B build -DBUILD_SHARED_LIBS=OFF -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=75 -DLLAMA_CURL=OFF -DGGML_NATIVE=OFF ; cmake --build build -j --target llama-server llama-bench
   Pack llama-server + llama-bench as qbin.tgz and upload it to /content.
2. hf download unsloth/Qwen4-35B-A3B-GGUF --include "UD-IQ2_XS/*" --local-dir /content/q4   (HF_HUB_ENABLE_HF_TRANSFER=1, about 5 min)
3. export LD_LIBRARY_PATH=/usr/local/cuda/lib64:$LD_LIBRARY_PATH
   llama-server -m /content/q4/UD-IQ2_XS/Qwen4-35B-A3B-UD-IQ2_XS-00001-of-00002.gguf --load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU \
     -ngl 999 -fa on --jinja -c 16384 --host 127.0.0.1 --port 8090 --api-key-file /content/key.txt --alias qwen4-35b-a3b --temp 0.7 --top-p 0.8 --top-k 20 --min-p 0.0
   Port 8080 is used by Colab itself; use 8090.
4. cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8090  -> https://<random>.trycloudflare.com (keep it private)
5. Lab side: .env (never committed) LLM_BASE_URL / LLM_API_KEY / LLM_MODEL=qwen4-35b-a3b ; send chat_template_kwargs {"enable_thinking": false} for fast answers.
Never run broad "pkill -f" in the Colab terminal (it reset the runtime and wiped /content once).

Measured earlier: VRAM 12.5-12.6 GB / 15.36 GB; generation 35-42 tok/s; prompt 50-125 tok/s (short prompts); request without key -> 401.
