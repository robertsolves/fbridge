---
description: Send a task to Freebuff (DeepSeek Flash, free usage) via fbridge, show its reply, and support follow-ups.
argument-hint: "[--isolated] [-n <session>] <task>"
---

# /fbridge

Hand `$ARGUMENTS` to Freebuff (DeepSeek Flash, free usage) through `fbridge` (prefer the `fbridge_ask` MCP tool if connected, otherwise run `fbridge ask`).

## Steps

1. If `$ARGUMENTS` is empty, ask the user what task to send to Freebuff and whether they want `--isolated` (recommended for read-only/research tasks) or working-tree access.
2. Choose isolation:
   - For read-only questions, code review, or audits: pass `isolated=true` (`--isolated`) so Freebuff runs in a clean `git archive HEAD` copy with no `.env` access and cannot edit the working tree.
   - Only omit `--isolated` when the user explicitly wants Freebuff to edit files in the current workspace.
3. Run the task via `fbridge_ask` (MCP) or `fbridge ask --json` (CLI), passing `dir` = current working directory and `name` if the user wants a multi-turn conversation.
4. Print Freebuff's reply clearly for the user. If a named session was left open, tell the user they can reply to continue it or close it with `fbridge close -n <name>`.
5. Never run `fbridge close --all`, and stop immediately if `status == "limit"` (exit `3`).
