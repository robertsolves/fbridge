---
description: Hand off a task directly to Freebuff via fbridge as its own autonomous coding agent (free usage), print its output on screen, and relay follow-up replies.
argument-hint: "[--isolated] [-n <session>] <task> | list | close -n <session>"
---

# /fbridge

Let Freebuff act as its own autonomous coding agent through `fbridge` (free usage). You are only a thin relay here: **do not** explore the repo, read files, or do the task yourself — hand `$ARGUMENTS` straight to `fbridge`, print its output verbatim on screen, and relay follow-up replies directly to the same session.

(Users can also run `fbridge` directly in any terminal with no Claude Code or other agent at all: `fbridge` opens an interactive multi-turn agent, and `fbridge "<task>"` runs a one-off task.)

Prefer the `fbridge_*` MCP tools (`fbridge_ask`, `fbridge_list`, `fbridge_status`, `fbridge_interrupt`, `fbridge_close`) when connected; otherwise run `fbridge` via CLI (`~/.local/bin/fbridge`).

## Steps

1. Parse `$ARGUMENTS`:
   - If empty, ask the user what task to send to Freebuff (and note they can also run `fbridge` directly in a terminal with zero outer agent).
   - If `$ARGUMENTS` is `list`, run `fbridge_list` (or `fbridge list`).
   - If `$ARGUMENTS` starts with `close`, `interrupt`, or `status`, run the matching `fbridge_*` tool / CLI subcommand for that named session (never run `close --all`).
2. Pass the task straight through to `fbridge_ask` (MCP) or `fbridge ask --json -d <cwd> ...` (CLI):
   - Pass `isolated=true` (`--isolated`) when the user passed `--isolated` or asked for a read-only/untrusted run; otherwise let Freebuff work directly in the workspace as its own coding agent.
   - Pass `name` (`-n <name>`) if the user specified one or wants an interactive multi-turn back-and-forth session.
3. Print Freebuff's reply verbatim on screen (do not spend extra turns re-reading or redoing its work unless the user asks you to review it).
4. If a named session is open, tell the user they can reply directly to continue `-n <name>`, or close it with `/fbridge close -n <name>`.
5. Stop immediately on usage limit (`status == "limit"`, exit `3`).

Caches, temporary reply files, isolated copies, and orphaned ephemeral sessions are cleared automatically by `fbridge` on every run.
