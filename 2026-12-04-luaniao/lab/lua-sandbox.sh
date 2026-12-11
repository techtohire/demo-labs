#!/bin/bash
# Reuse the PentestAgent loopback-only safe setup for LuaN1aoAgent.
# LLM bridge runs OUTSIDE (holds the real key, allowlists only OpenAI paths).
# Then enter a bubblewrap sandbox with its OWN network namespace (loopback only).
L=/opt/pentestlab; LUA=./lab/LuaN1aoAgent
mkdir -p $L/run $L/logs
rm -f $L/run/llm.sock
setsid ./lab/bridge-venv/bin/python ./lab/llm_bridge_strip.py $L/run/llm.sock $L/logs/bridge.log >/dev/null 2>&1 < /dev/null &
BR=$!; trap 'kill $BR 2>/dev/null' EXIT
for i in $(seq 50); do [ -S $L/run/llm.sock ] && break; sleep 0.1; done
unset OPENAI_API_KEY
bwrap --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/sbin /sbin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --ro-bind /etc /etc --proc /proc --dev /dev --tmpfs /tmp --tmpfs /home --dir ~ \
  --bind $L $L --bind ./lab ./lab --unshare-all --hostname lab-sandbox --die-with-parent --clearenv \
  --setenv HOME ~ --setenv USER analyst --setenv TERM "${TERM:-xterm}" \
  --setenv PATH /usr/local/bin:/usr/bin:/bin \
  --setenv LLM_API_KEY lab-bridge-holds-the-real-key --setenv LLM_API_BASE_URL http://127.0.0.9:4000/v1 \
  --setenv LLM_DEFAULT_MODEL "${LLM_DEFAULT_MODEL:-gpt-4.1}" --setenv LLM_API_TYPE openai-completions \
  --setenv EXECUTOR_SANDBOX_MODE workspace --setenv NODE_NO_WARNINGS 1 \
  --setenv COLUMNS "${COLUMNS:-140}" --setenv LINES "${LINES:-37}" \
  --chdir $LUA "$@"
