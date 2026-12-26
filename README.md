# fbridge — hand work to Freebuff (DeepSeek Flash) from any agent

Freebuff has no headless mode, so `fbridge` drives its normal TUI inside a detached tmux session.
Run it from any directory: Freebuff starts in the current directory (or `-d DIR`) and can edit files there.

## Install

Needs macOS or Linux, Python 3.9+, `tmux`, and [Freebuff](https://freebuff.com) installed and signed in (`npm i -g freebuff`, then run `freebuff` once).

```sh
git clone https://github.com/robertsolves/fbridge.git
mkdir -p ~/.local/bin && ln -s "$PWD/fbridge/fbridge" ~/.local/bin/fbridge   # any folder on your PATH works
```

Unofficial: not made or endorsed by Freebuff.

## Use

```sh
fbridge ask "Write tests for src/foo.py"        # one-off: new session, reply on stdout, session closed
echo "long task..." | fbridge ask -               # prompt from stdin
fbridge ask -n work "Refactor bar.py"             # named session stays open (keeps context)
fbridge ask -n work "Now add docstrings"          # follow-up in the same session
fbridge ask -n work --new "..."                   # close the named session first, start fresh
fbridge close -n work                             # end it (sends /end-session, then kills tmux)
fbridge close --all                               # end every fbridge session
fbridge list | status | screen | send | keys      # inspect / poke a session
fbridge ask --json ...                            # {status, reply, session, enters_pressed, restarts, ...}
```

Exit codes: 0 ok · 1 error · 2 timeout · 3 free-usage limit (after retries) · 4 hung (after retries).

## What it does for you
- Waits for the idle prompt ("Enter a coding task…"), pastes the prompt (multi-line safe), checks it was accepted (presses Enter again if not).
- No progress for `--stuck-after` seconds (default 90) while working → presses Enter up to 3 times.
- Session ended / limit text / freebuff exited / still hung → closes it and starts a new session, resends the task (`--max-restarts`, default 2). It never switches accounts; if the limit persists it exits 3.
- Ctrl-C or kill during `ask` closes the session it started. `close` ends the Freebuff session first so free hours stop counting.

## Caveats
- In your home folder or `/`, Freebuff asks you to pick a project instead of taking a prompt, so `fbridge` runs in `~/.fbridge/workspace` there. Use `-d DIR` to work on files.
- The reply is read from the screen (Freebuff uses the alternate screen, no scrollback; the tmux window is 300 rows tall). Very long replies can be cut: ask Freebuff to write big output to a file.
- Limit/stuck text patterns are guesses until real ones are seen. Matches and stuck screens are saved to `~/.fbridge/snapshots/` — tune `LIMIT_RE` in the script from those.
- A restart replays the task from scratch; files Freebuff already changed stay changed.
- Ads still render in the TUI. This only automates the keyboard; check Freebuff's terms before heavy unattended use.
- Long silent commands (> `--stuck-after`) get Enter pressed; harmless, or raise `--stuck-after`.
