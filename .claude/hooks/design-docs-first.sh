#!/bin/bash
# PreToolUse hook: blocks edits to src/ or tests/ unless design docs
# (CONTRACTS.md, tasks.md, or lld.md) were already read in this session.
#
# How it works:
# - Reads the tool input from stdin (JSON)
# - If the file being edited is NOT in src/ or tests/, allows it
# - If it IS in src/ or tests/, checks git status for recent design doc reads
#   by looking at the session transcript
# - Blocks with a reason if design docs weren't touched

INPUT=$(cat)
TOOL_NAME=$(echo "$INPUT" | jq -r '.tool_name // empty')
FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty')

# Only check Edit and Write tools
if [[ "$TOOL_NAME" != "Edit" && "$TOOL_NAME" != "Write" ]]; then
  exit 0
fi

# Only guard src/ and tests/ files
if [[ ! "$FILE_PATH" =~ (src/|tests/) ]]; then
  exit 0
fi

# Allow edits to __init__.py (trivial files)
if [[ "$FILE_PATH" =~ __init__\.py$ ]]; then
  exit 0
fi

# Check if any design doc was read in this session by looking for a marker file
# The marker is created by a companion PostToolUse hook when design docs are read
MARKER="/tmp/claude-design-docs-read-$$"

# Simpler approach: check if the marker exists (set by the session)
# Since we can't reliably track session state with file markers across
# process boundaries, use a project-level marker with session ID
SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // empty')
MARKER="/tmp/claude-design-reviewed-${SESSION_ID}"

if [[ -f "$MARKER" ]]; then
  exit 0  # Design docs were reviewed this session
fi

# Block the edit
echo "BLOCKED: You must read design docs before editing source files. Read at least one of: CONTRACTS.md, docs/tasks.md, or docs/design/lld.md first. This is enforced by the design-docs-first hook." >&2
exit 2
