# fbridge — standalone coding agent CLI & agent bridge for Freebuff (DeepSeek Flash)

Freebuff has no headless mode, so `fbridge` drives its normal TUI inside a detached tmux session.
Use `fbridge` **directly on its own as a standalone coding agent** (no Claude Code, Antigravity, or other agent required), or call it from another agent via CLI or MCP.

> **Security warning:** By default, Freebuff runs directly in your working directory with full file-edit and shell-execution access (no confirmation prompts). It can read `.env` and other secret files in that directory and send project context to a remote service that may use data for ads and model training. Use `--isolated` for read-only or untrusted tasks to run inside a throwaway `git archive HEAD` copy (untracked files and `.env` are excluded, and your working tree stays untouched).

## Install

### 1. Prerequisites (**Freebuff required**)

`fbridge` drives the real [Freebuff](https://freebuff.com) CLI inside `tmux` — it does not bundle Freebuff. Install and sign in to Freebuff first:

- **macOS or Linux**
- **Python 3.9+** (standard library only; no `pip` packages)
- **`tmux`**: `brew install tmux` (macOS) or `sudo apt install tmux` (Debian/Ubuntu)
- **[Freebuff](https://freebuff.com)** (required):
  ```sh
  npm i -g freebuff
  freebuff            # run once interactively to sign in, then exit
  ```

### 2. Install `fbridge` (CLI + global `/fbridge` slash command + MCP)

```sh
git clone https://github.com/robertsolves/fbridge.git
cd fbridge
./install.sh
```

`./install.sh` checks that `freebuff`, `tmux`, and Python 3.9+ are installed, links `~/.local/bin/fbridge`, installs the global `/fbridge` slash command and skill (`~/.agents/`, `~/.claude/`, `~/.gemini/`), and registers the stdio MCP server in Claude Code and Antigravity (`agy`) if installed. Pass `--cli-only` if you only want the CLI binary.

If `~/.local/bin` is not yet on your `PATH`, add `export PATH="$HOME/.local/bin:$PATH"` to your `~/.zshrc` or `~/.bashrc`.

### 3. Verify

```sh
fbridge --version
fbridge ask --isolated "Reply with just OK"
```

Or use `/fbridge <task>` directly inside Claude Code, Antigravity (`agy`), or Gemini CLI.

To remove all installed symlinks later, run `./install.sh --uninstall`.

Unofficial: not made or endorsed by Freebuff.

## Use (standalone — no Claude or other agent needed)

```sh
fbridge                                         # interactive multi-turn coding agent (like claude/codex)
fbridge --isolated                              # interactive agent in a clean git HEAD copy (no .env / edits)
fbridge "Write tests for src/foo.py"            # one-off task, reply on stdout, session closed after
fbridge --isolated "Review src/auth.py"         # one-off task in a throwaway git HEAD copy
echo "long task..." | fbridge                   # prompt from stdin, reply on stdout
fbridge -n work                                 # interactive named session (persists across runs)
fbridge -n work "Now add docstrings"            # follow-up in the same session (works from any dir)
fbridge ask -n work --interrupt "New task"      # interrupt a busy session with Escape before asking
fbridge ask -n work --new "..."                 # close the named session first, start fresh
fbridge ask --reply-file out.md "..."           # write raw Markdown answer to out.md (kept on disk)
fbridge ask --no-reply-file "..."               # scrape screen only (do not wrap prompt for reply file)
fbridge interrupt -n work                       # send Escape to a busy session
fbridge close -n work                           # end it (interrupt, /end-session, kill tmux)
fbridge list | status | screen | send | keys    # inspect / poke a session
fbridge ask --json ...                          # structured JSON output
fbridge mcp                                     # stdio MCP server for Claude Code & Antigravity
fbridge --version                               # print version
```

Inside interactive mode (`fbridge`), type a task and press Enter (use `"""` on its own line or trailing `\` for multi-line prompts). Built-in commands: `/new`, `/status`, `/screen`, `/interrupt`, `/help`, `/quit`.

## Use from Claude Code & Antigravity (`agy`)

`fbridge` speaks stdio MCP directly (`fbridge mcp`, stdlib only) and ships a global `/fbridge` slash command (`commands/fbridge.md`, `commands/fbridge.toml`) and skill (`skill/SKILL.md`). `./install.sh` installs and registers all of these automatically, or run manually:

```sh
# Claude Code (MCP + skill + /fbridge slash command)
claude mcp add --scope user fbridge -- ~/.local/bin/fbridge mcp
mkdir -p ~/.claude/skills/fbridge ~/.claude/commands
ln -sf "$PWD/skill/SKILL.md" ~/.claude/skills/fbridge/SKILL.md
ln -sf "$PWD/commands/fbridge.md" ~/.claude/commands/fbridge.md

# Antigravity (agy MCP + /fbridge skill & command)
agy mcp add fbridge -- ~/.local/bin/fbridge mcp
mkdir -p ~/.agents/skills/fbridge ~/.agents/commands ~/.gemini/config/skills/fbridge
ln -sf "$PWD/skill/SKILL.md" ~/.agents/skills/fbridge/SKILL.md
ln -sf "$PWD/commands/fbridge.md" ~/.agents/commands/fbridge.md
ln -sf "$PWD/skill/SKILL.md" ~/.gemini/config/skills/fbridge/SKILL.md
```

Exit codes:
- `0` ok
- `1` error
- `2` timeout (partial output returned if available)
- `3` free-usage limit (reported, never auto-restarted)
- `4` hung
- `5` busy (another `fbridge` process holds the lock, or the named session is currently working)
- `6` picker (Freebuff opened its folder picker)
- `7` exited (Freebuff exited unexpectedly)
- `8` no_reply (no reply file written and prompt scrolled off screen)

## What it does for you
- **File-based replies by default:** asks Freebuff to write its complete plain-Markdown answer to a temporary `.fbridge-reply-*.md` file (deleted after reading) so long replies, collapsed tool output, thinking notes, and Markdown formatting are preserved cleanly; falls back to screen scraping when needed, and never exits `0` with an unlocated reply.
- **Isolation & warnings:** `--isolated` runs in a clean `git archive HEAD` copy (deleted on close). Without `--isolated`, `fbridge` warns on stderr (and in `--json`) when secret-like files (`.env`, `*.pem`, `*.key`, etc.) exist in the directory, or when `$HOME` / `/` redirects to `~/.fbridge/workspace`.
- **Direct or agent use:** prints replies straight to stdout for agents and scripts, supports named multi-turn sessions (`ask -n work`), and provides an interactive `fbridge chat` loop so you can converse directly like any coding agent.
- **Automatic cache & orphan cleanup:** automatically prunes old/excess snapshots (0600, max 20, max 7 days), stale lock files, leftover `.fbridge-reply-*.md` files, orphaned isolated copies, and orphaned ephemeral tmux sessions from crashed runs.
- **Tests:** run `python3 -m unittest discover -s tests` (uses sanitized screen fixtures, zero Freebuff usage).

## Caveats
- In your home folder or `/`, Freebuff opens a folder picker instead of taking a prompt, so `fbridge` warns and runs in `~/.fbridge/workspace`. Pass `-d DIR` to work on a project.
- `--max-restarts` defaults to `0` because restarting replays the whole task and can apply edits or shell commands twice. Pass `--max-restarts 1` (ideally with `--isolated`) if you want retries on exit/hang.
- Limit-screen text patterns are still heuristic until real limit screens are observed; matches are saved (0600, max 20) to `~/.fbridge/snapshots/` and reported (exit `3`) rather than auto-restarted.
- Ads still render in the TUI. This only automates the keyboard; check Freebuff's terms before heavy unattended use.
- Long silent commands (> `--stuck-after`, default 90s) get Enter pressed; raise `--stuck-after` if needed.
