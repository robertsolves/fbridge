#!/usr/bin/env sh
# Install fbridge (requires Freebuff, tmux, and Python 3.9+).
#
#   ./install.sh              install CLI to ~/.local/bin/fbridge
#   ./install.sh --claude     also wire up Claude Code (MCP + skill + /fbridge command)
#   ./install.sh --agy        also wire up Antigravity / agy (MCP + skill)
#   ./install.sh --all        install CLI + whichever of Claude Code / agy are installed
#   ./install.sh --bin-dir D  install CLI symlink into directory D instead of ~/.local/bin
#   ./install.sh --uninstall  remove installed fbridge symlinks
set -eu

REPO_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
BIN_DIR="$HOME/.local/bin"
WITH_CLAUDE=0
WITH_AGY=0
WITH_ALL=0
UNINSTALL=0

usage() {
  sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    --claude) WITH_CLAUDE=1; shift ;;
    --agy) WITH_AGY=1; shift ;;
    --all) WITH_ALL=1; shift ;;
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
        "$HOME/.claude/skills/fbridge/SKILL.md" \
        "$HOME/.claude/commands/fbridge.md" \
        "$HOME/.agents/skills/fbridge/SKILL.md"
  rmdir "$HOME/.claude/skills/fbridge" 2>/dev/null || true
  rmdir "$HOME/.agents/skills/fbridge" 2>/dev/null || true
  echo "Removed fbridge symlinks."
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

# 3. Optional agent integrations.
if [ "$WITH_ALL" -eq 1 ]; then
  command -v claude >/dev/null 2>&1 && WITH_CLAUDE=1 || true
  command -v agy >/dev/null 2>&1 && WITH_AGY=1 || true
fi

if [ "$WITH_CLAUDE" -eq 1 ]; then
  mkdir -p "$HOME/.claude/skills/fbridge" "$HOME/.claude/commands"
  ln -sf "$REPO_DIR/skill/SKILL.md" "$HOME/.claude/skills/fbridge/SKILL.md"
  ln -sf "$REPO_DIR/commands/fbridge.md" "$HOME/.claude/commands/fbridge.md"
  echo "Installed Claude Code skill and /fbridge command."
  if command -v claude >/dev/null 2>&1; then
    claude mcp add --scope user fbridge -- "$BIN_DIR/fbridge" mcp
  else
    echo "note: 'claude' CLI not found on PATH; register MCP later with:"
    echo "  claude mcp add --scope user fbridge -- $BIN_DIR/fbridge mcp"
  fi
fi

if [ "$WITH_AGY" -eq 1 ]; then
  mkdir -p "$HOME/.agents/skills/fbridge"
  ln -sf "$REPO_DIR/skill/SKILL.md" "$HOME/.agents/skills/fbridge/SKILL.md"
  echo "Installed Antigravity (agy) skill."
  if command -v agy >/dev/null 2>&1; then
    agy mcp add fbridge -- "$BIN_DIR/fbridge" mcp
  else
    echo "note: 'agy' CLI not found on PATH; register MCP later with:"
    echo "  agy mcp add fbridge -- $BIN_DIR/fbridge mcp"
  fi
fi

echo ""
echo "Done. Verify with:"
echo "  $BIN_DIR/fbridge --version"
echo "  $BIN_DIR/fbridge ask --isolated \"Reply with just OK\""
echo "Make sure you have signed in to Freebuff at least once by running 'freebuff'."
