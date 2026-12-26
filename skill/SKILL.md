---
name: fbridge
description: >-
  Hand coding, research, or review tasks directly to Freebuff (DeepSeek Flash, free usage) through
  fbridge so Freebuff runs as its own autonomous coding agent. Use when the user invokes /fbridge,
  asks to run a task on Freebuff / fbridge, or wants multi-turn follow-ups on free usage.
---

# fbridge

`fbridge` is a standalone coding agent CLI for Freebuff (DeepSeek Flash, free usage) that also exposes MCP tools (`fbridge mcp`). When invoked from Claude Code, Antigravity (`agy`), or another agent, act as a thin relay: hand the task straight to `fbridge` without spending extra outer-agent tokens exploring or redoing the work yourself, print Freebuff's reply verbatim on screen, and relay follow-up replies to the same session.

Users can also run `fbridge` directly in any terminal with no Claude Code or other agent at all (`fbridge` for interactive chat, `fbridge "<task>"` for one-off tasks).

## Prefer MCP tools if available, else CLI

- **MCP tools** (registered as the `fbridge` MCP server in Claude Code and Antigravity):
  - `fbridge_ask(prompt, dir?, name?, isolated?, timeout?, interrupt?, new?, close?)`
  - `fbridge_list()`
  - `fbridge_status(name, dir?)`
  - `fbridge_interrupt(name, dir?)`
  - `fbridge_close(name, dir?)`
- **CLI** (`fbridge` on `PATH` at `~/.local/bin/fbridge`):
  - Standalone interactive agent: `fbridge` (or `fbridge --isolated`, `fbridge -n <name>`)
  - Direct one-off task: `fbridge "<prompt>"` (or `fbridge --isolated --json -d <dir> "<prompt>"`)
  - Named multi-turn session: `fbridge -n <name> "<prompt>"` -> follow-ups -> `fbridge close -n <name>`

## Rules

- **Pass `--isolated` / `isolated=true`** when the user asks for isolation or read-only/untrusted exploration (runs in a clean `git archive HEAD` copy with no `.env` access). Otherwise let Freebuff act directly in the workspace as its own coding agent.
- **Never run `fbridge close --all`.** Other agents or scheduled jobs may be running their own Freebuff sessions. Close only named sessions you created.
- **Print Freebuff's reply on screen** and let the user reply back and forth on named sessions.
- **Stop on usage limit (`status: "limit"`, exit `3`)** — never retry in a loop or switch accounts.
- Caches, temporary reply files, isolated copies, and orphaned ephemeral sessions are cleared automatically on every run.
