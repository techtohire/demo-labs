#!/usr/bin/env bash
# Live LAN Client Traffic Verification Suite for OPNsense + ZedmOS NGFW
# Tests real internet traffic across Baseline Allow, Application Control,
# URL/Web Filtering, and AI-Based Traffic Control (OpenAI/Claude/Gemini/Perplexity).
set -euo pipefail

TIMEOUT="${TIMEOUT:-8}"

probe_endpoint() {
  local category="$1"
  local label="$2"
  local url="$3"
  local expected="$4"

  local status
  status=$(curl -sS -o /dev/null -w "%{http_code}" --max-time "${TIMEOUT}" --connect-timeout 4 "${url}" 2>/dev/null || echo "BLOCKED")
  local verdict="ALLOW"
  if [[ "${status}" == "BLOCKED" || "${status}" == "000" || "${status}" == "403" || "${status}" == "451" ]]; then
    verdict="BLOCK"
  fi
  printf "%-14s | %-22s | %-34s | HTTP=%-7s | %-7s (expect %s)\n" \
    "${category}" "${label}" "${url}" "${status}" "${verdict}" "${expected}"
}

echo "====================================================================================================="
echo " OPNsense + ZedmOS NGFW Live Internet Policy Verification (LAN Client -> WAN)"
echo "====================================================================================================="
probe_endpoint "BASELINE" "TechToHire Portal" "https://www.techtohire.com" "ALLOW"
probe_endpoint "BASELINE" "GitHub" "https://github.com" "ALLOW"
probe_endpoint "APP-CONTROL" "Reddit / Social" "https://www.reddit.com" "BLOCK"
probe_endpoint "APP-CONTROL" "TikTok / Social" "https://www.tiktok.com" "BLOCK"
probe_endpoint "URL-FILTER" "Blocked Domain 1" "https://example.org" "BLOCK"
probe_endpoint "URL-FILTER" "Blocked Domain 2" "https://httpbin.org" "BLOCK"
probe_endpoint "AI-CONTROL" "Google Gemini" "https://gemini.google.com" "ALLOW"
probe_endpoint "AI-CONTROL" "ChatGPT Web" "https://chatgpt.com" "BLOCK"
probe_endpoint "AI-CONTROL" "OpenAI API" "https://api.openai.com/v1/models" "BLOCK"
probe_endpoint "AI-CONTROL" "Claude Web" "https://claude.ai" "BLOCK"
probe_endpoint "AI-CONTROL" "Perplexity AI" "https://www.perplexity.ai" "BLOCK"
probe_endpoint "AI-CONTROL" "DeepSeek AI" "https://chat.deepseek.com" "BLOCK"
echo "====================================================================================================="
echo "Tip: Inspect ZedmOS Live Sessions & Policy Hits in OPNsense UI -> ZedmOS -> Live Traffic / Reports."
