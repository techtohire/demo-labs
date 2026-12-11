#!/usr/bin/env bash
# run aider in ~/aider-lab/repo on the local Ollama qwen3:8b with this lab's standard flags, and time it
# usage: ai.sh [more aider args...]   (for example: --read FILE --message-file PROMPT)
cd "$HOME/aider-lab/repo" || exit 1
export OLLAMA_API_BASE=http://127.0.0.1:11434
S=$(date +%s)
"$HOME/aider-lab/.venv/bin/aider" --model ollama_chat/qwen3:8b \
  --model-settings-file "$HOME/aider-lab/.aider.model.settings.yml" \
  --edit-format whole --map-tokens 0 --timeout 900 \
  --yes-always --auto-commits --no-show-model-warnings --no-check-update --no-show-release-notes --no-analytics --no-pretty \
  "$@" < /dev/null
RC=$?
echo "[ai.sh] aider exit=$RC after $(( $(date +%s) - S )) s"
