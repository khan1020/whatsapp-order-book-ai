#!/bin/sh
set -eu

ollama serve &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true' EXIT INT TERM

attempt=0
until ollama list >/dev/null 2>&1; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 60 ]; then
    echo "Private model service did not start in time." >&2
    exit 1
  fi
  sleep 1
done

ollama pull "${PRIVATE_LLM_MODEL:-qwen2.5:3b}"
wait "$server_pid"
