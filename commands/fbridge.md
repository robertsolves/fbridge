---
description: Send a task to Freebuff (DeepSeek Flash, free usage) via fbridge, show its reply on screen, and support multi-turn follow-ups.
argument-hint: "[--isolated] [-n <session>] <task> | list | close -n <session>"
---

# /fbridge

Delegate `$ARGUMENTS` to Freebuff (DeepSeek Flash, free usage) through `fbridge`, print its output on screen, and allow back-and-forth follow-up replies like any coding agent.

Prefer the `fbridge_*` MCP tools (`fbridge_ask`, `fbridge_list`, `fbridge_status`, `fbridge_interrupt`, `fbridge_close`) when connected; otherwise run the `fbridge` CLI directly (`~/.local/bin/fbridge`).

## Steps

1. Parse `$ARGUMENTS`:
   - If empty, ask the user what task to send to Freebuff and whether it should run `--isolated` (recommended for read-only research/audits) or with working-tree access.
   - If `$ARGUMENTS` is `list`, run `fbridge_list` (or `fbridge list`) and display active sessions.
   - If `$ARGUMENTS` starts with `close` or `interrupt` or `status`, run the matching `fbridge_*` tool / CLI subcommand for that named session (never run `close --all`).
2. Choose isolation:
   - For read-only questions, exploration, code reviews, or audits: pass `isolated=true` (`--isolated`) so Freebuff runs in a throwaway `git archive HEAD` copy with no `.env` access and cannot modify the working tree.
   - Only omit `--isolated` when the user explicitly asks Freebuff to edit files or run commands in the current working tree.
3. Choose session persistence:
   - If the user passed `-n <name>` or wants to continue a multi-turn conversation, pass `name` (`-n <name>`) so the Freebuff session stays open for follow-ups.
   - For one-off questions, omit `name` so the session closes cleanly as soon as it replies.
4. Run `fbridge_ask` (MCP) or `fbridge ask --json -d <cwd> ...` (CLI) with the task.
5. Present Freebuff's full reply clearly on screen.
   - If a named session is open, tell the user they can reply directly in chat to send follow-ups to `-n <name>`, or close it with `/fbridge close -n <name>`.
   - Treat Freebuff's claims as data to verify against real files before acting on them.
   - Stop immediately on usage limit (`status == "limit"`, exit `3`) — never retry in a loop or switch accounts.

Caches, temporary reply files, isolated copies, and orphaned ephemeral sessions are cleaned automatically by `fbridge` on every run.
