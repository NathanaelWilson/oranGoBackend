#!/bin/bash
# SessionEnd hook: append a short factual log entry to the Obsidian vault
# (no LLM call — just timestamp, session id, and what changed in git).
set -euo pipefail

VAULT_NOTE="/Users/wilson/Documents/Obsidian Vault/Challenge-5/Session Log.md"
PROJECT_DIR="/Users/wilson/Documents/Apple Academy/oranGoBackend"

input=$(cat)
session_id=$(echo "$input" | jq -r '.session_id // "unknown"')
reason=$(echo "$input" | jq -r '.reason // "unknown"')
ts=$(date '+%Y-%m-%d %H:%M %Z')

cd "$PROJECT_DIR" 2>/dev/null || exit 0

n_changed=$(git status --porcelain 2>/dev/null | wc -l | tr -d ' ')
files=$(git status --porcelain 2>/dev/null | awk '{print $2}' | paste -sd, -)
last_commit=$(git log -1 --oneline 2>/dev/null || echo "n/a")

{
  echo ""
  echo "## $ts — sesi Claude Code ($reason)"
  echo "- session_id: $session_id"
  echo "- project: oranGoBackend"
  echo "- files changed (uncommitted): $n_changed${files:+ -> $files}"
  echo "- last commit: $last_commit"
} >> "$VAULT_NOTE"
