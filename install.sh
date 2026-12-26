#!/usr/bin/env sh
# Install fbridge CLI, global /fbridge slash commands, skills, and MCP servers.
# Requires Freebuff (installed and signed in), tmux, and Python 3.9+.
#
#   ./install.sh              install CLI + global /fbridge slash commands & skills + MCP (auto-detects claude/agy)
#   ./install.sh --cli-only   install CLI only (skip slash commands, skills, and MCP)
#   ./install.sh --claude     force Claude Code slash command, skill, and MCP setup
#   ./install.sh --agy        force Antigravity (agy) skill and MCP setup
#   ./install.sh --bin-dir D  install CLI symlink into directory D instead of ~/.local/bin
#   ./install.sh --uninstall  remove all installed fbridge symlinks
set -eu

REPO_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
BIN_DIR="$HOME/.local/bin"
CLI_ONLY=0
FORCE_CLAUDE=0
FORCE_AGY=0
UNINSTALL=0

usage() {
  sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    --cli-only|--no-agents) CLI_ONLY=1; shift ;;
    --claude) FORCE_CLAUDE=1; shift ;;
    --agy) FORCE_AGY=1; shift ;;
    --all) shift ;; # default behavior; kept for backwards compatibility
    --bin-dir)
      [ $# -ge 2 ] || { echo "install.sh: --bin-dir needs a directory" >&2; exit 1; }
      BIN_DIR="$2"; shift 2 ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "install.sh: unknown option: $1" >&2; usage >&2; exit 1 ;;
  esac
done

if [ "$UNINSTALL" -eq 1 ]; then
  rm -f "$BIN_DIR/fbridge" \
        "$HOME/.claude/commands/fbridge.md" \
        "$HOME/.claude/skills/fbridge/SKILL.md" \
        "$HOME/.agents/commands/fbridge.md" \
        "$HOME/.agents/skills/fbridge/SKILL.md" \
        "$HOME/.gemini/commands/fbridge.toml" \
        "$HOME/.gemini/config/skills/fbridge/SKILL.md"
  rmdir "$HOME/.claude/skills/fbridge" 2>/dev/null || true
  rmdir "$HOME/.agents/skills/fbridge" 2>/dev/null || true
  rmdir "$HOME/.gemini/config/skills/fbridge" 2>/dev/null || true
  echo "Removed fbridge CLI, slash commands, and skill symlinks."
  echo "If you registered MCP servers, remove them with:"
  echo "  claude mcp remove fbridge -s user"
  echo "  agy mcp remove fbridge"
  exit 0
fi

# 1. Check required dependencies (Freebuff is required).
MISSING=0
if ! command -v freebuff >/dev/null 2>&1; then
  echo "error: freebuff is required and was not found on PATH." >&2
  echo "  Install Freebuff first:  npm i -g freebuff" >&2
  echo "  Then sign in once:       freebuff" >&2
  MISSING=1
fi
if ! command -v tmux >/dev/null 2>&1; then
  echo "error: tmux is required and was not found on PATH." >&2
  echo "  macOS:  brew install tmux" >&2
  echo "  Linux:  sudo apt install tmux" >&2
  MISSING=1
fi
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
  echo "error: Python 3.9+ is required." >&2
  MISSING=1
fi
[ "$MISSING" -eq 0 ] || exit 1

# 2. Link the fbridge CLI.
chmod +x "$REPO_DIR/fbridge"
mkdir -p "$BIN_DIR"
ln -sf "$REPO_DIR/fbridge" "$BIN_DIR/fbridge"
echo "Installed CLI: $BIN_DIR/fbridge -> $REPO_DIR/fbridge"

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    echo "note: $BIN_DIR is not on your PATH. Add this to your shell profile (~/.zshrc or ~/.bashrc):"
    echo "  export PATH=\"$BIN_DIR:\$PATH\""
    ;;
esac

# 3. Install global /fbridge slash commands, skills, and MCP servers by default.
if [ "$CLI_ONLY" -eq 0 ]; then
  # Shared ~/.agents (Antigravity / Codex / OpenCode)
  mkdir -p "$HOME/.agents/commands" "$HOME/.agents/skills/fbridge"
  ln -sf "$REPO_DIR/commands/fbridge.md" "$HOME/.agents/commands/fbridge.md"
  ln -sf "$REPO_DIR/skill/SKILL.md" "$HOME/.agents/skills/fbridge/SKILL.md"
  echo "Installed global /fbridge command and skill in ~/.agents/"

  # Claude Code (~/.claude)
  if [ "$FORCE_CLAUDE" -eq 1 ] || [ -d "$HOME/.claude" ] || command -v claude >/dev/null 2>&1; then
    mkdir -p "$HOME/.claude/commands" "$HOME/.claude/skills/fbridge"
    ln -sf "$REPO_DIR/commands/fbridge.md" "$HOME/.claude/commands/fbridge.md"
    ln -sf "$REPO_DIR/skill/SKILL.md" "$HOME/.claude/skills/fbridge/SKILL.md"
    echo "Installed Claude Code /fbridge slash command and skill in ~/.claude/"
    if command -v claude >/dev/null 2>&1; then
      claude mcp add --scope user fbridge -- "$BIN_DIR/fbridge" mcp 2>/dev/null || \
        echo "note: Claude Code MCP server 'fbridge' already configured (or run: claude mcp add --scope user fbridge -- $BIN_DIR/fbridge mcp)"
    fi
  fi

  # Antigravity (agy) & Gemini CLI (~/.gemini)
  if [ "$FORCE_AGY" -eq 1 ] || [ -d "$HOME/.gemini" ] || command -v agy >/dev/null 2>&1 || command -v gemini >/dev/null 2>&1; then
    mkdir -p "$HOME/.gemini/commands"
    ln -sf "$REPO_DIR/commands/fbridge.toml" "$HOME/.gemini/commands/fbridge.toml"
    echo "Installed Gemini /fbridge slash command in ~/.gemini/commands/"
    if [ -d "$HOME/.gemini/config" ] || [ "$FORCE_AGY" -eq 1 ] || command -v agy >/dev/null 2>&1; then
      mkdir -p "$HOME/.gemini/config/skills/fbridge"
      ln -sf "$REPO_DIR/skill/SKILL.md" "$HOME/.gemini/config/skills/fbridge/SKILL.md"
      echo "Installed Antigravity global /fbridge skill in ~/.gemini/config/skills/"
    fi
    if command -v agy >/dev/null 2>&1; then
      agy mcp add fbridge -- "$BIN_DIR/fbridge" mcp
    fi
  fi
fi

echo ""
echo "Done. Verify with:"
echo "  $BIN_DIR/fbridge --version"
echo "  $BIN_DIR/fbridge ask --isolated \"Reply with just OK\""
echo "Or invoke /fbridge from Claude Code, Antigravity (agy), or Gemini CLI."
echo "Make sure you have signed in to Freebuff at least once by running 'freebuff'."
