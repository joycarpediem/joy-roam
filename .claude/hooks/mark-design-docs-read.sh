#!/bin/bash
# PostToolUse hook: marks that design docs were read in this session.
# Creates a temp marker file so the PreToolUse hook knows to allow src/ edits.

INPUT=$(cat)
TOOL_NAME=$(echo "$INPUT" | jq -r '.tool_name // empty')
FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty')

# Only track Read tool
if [[ "$TOOL_NAME" != "Read" ]]; then
  exit 0
fi

# Check if the file read is a design doc
if [[ "$FILE_PATH" =~ (CONTRACTS\.md|tasks\.md|lld\.md) ]]; then
  SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // empty')
  touch "/tmp/claude-design-reviewed-${SESSION_ID}"
fi

exit 0
