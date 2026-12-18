#!/bin/bash
# Claude Code statusLine
#   line 1: current dir (white) + git branch (blue) ... model · ctx (right)
#   then:   the agent's sprite, as colour glyph text from the patched font
#
# The sprite is chosen by the AGENT — the folder right above the project dir
# (agentic-workspace/<agent>/<project>). build.py emits a manifest
# mapping each theme's agentNames to a glyph-text file; this script looks the
# agent up there and cats the matching file (plain PUA text that survives the
# statusline escape filter). Needs the ClaudeStatusLineStickers font installed and
# ligatures ON. Outside agentic-workspace, no sprite is shown.
#
# Toggle: set "hideStickers": true in any settings.json (project .claude/,
# .claude/settings.local.json, or ~/.claude/) to hide the sprite.

CACHE="$HOME/.claude/claude-statusline-stickers"
MANIFEST="$CACHE/manifest.json"

# Read JSON from stdin
input=$(cat)
cwd=$(echo "$input" | jq -r '.cwd // empty' 2>/dev/null)
[ -z "$cwd" ] && cwd="$PWD"
proj=$(echo "$input" | jq -r '.workspace.project_dir // empty' 2>/dev/null)
[ -z "$proj" ] && proj="$cwd"
dir="${cwd/#$HOME/~}"

# Model + context-window usage (graceful: any missing field just drops its segment)
model=$(echo "$input" | jq -r '.model.display_name // empty' 2>/dev/null)
ctx_pct=$(echo "$input" | jq -r '.context_window.used_percentage // empty' 2>/dev/null)
ctx_in=$(echo "$input"  | jq -r '.context_window.total_input_tokens // empty' 2>/dev/null)
ctx_max=$(echo "$input" | jq -r '.context_window.context_window_size // empty' 2>/dev/null)

# Compact token formatter: 1234567->1.2M, 84000->84k, 512->512
fmt_k() {
  local n=$1
  if   [ "$n" -ge 1000000 ]; then awk -v x="$n" 'BEGIN{printf "%.1fM", x/1000000}'
  elif [ "$n" -ge 1000 ];    then echo "$(( (n + 500) / 1000 ))k"
  else echo "$n"
  fi
}

# Draw a <width>-column progress bar for an integer percentage with full braille
# cells, rounded to the nearest cell; the empty part is the same cell, dimmed.
# No partial cell: its unlit dots cannot be dimmed and would leave a visible gap.
bar() {
  local pct=$1 width=$2
  [ "$pct" -gt 100 ] && pct=100
  [ "$pct" -lt 0 ] && pct=0
  local full=$(( (pct * width + 50) / 100 ))
  local out="" i

  for (( i = 0; i < full; i++ )); do out+="⣿"; done

  out+="\033[90m"
  for (( i = full; i < width; i++ )); do out+="⣿"; done
  printf '%s\033[39m' "$out"
}

# hideStickers toggle — first settings file that defines it wins (local > project > global)
hide=false
for f in "$proj/.claude/settings.local.json" "$proj/.claude/settings.json" "$HOME/.claude/settings.json"; do
  if [ -f "$f" ]; then
    v=$(jq -r '.hideStickers // empty' "$f" 2>/dev/null)
    [ "$v" = "true" ] && { hide=true; break; }
    [ "$v" = "false" ] && break
  fi
done

# Agent name can come from the project dir itself OR the folder right above it
# (agentic-workspace/<agent>/<project>, or a project named after the agent). The
# current dir is tried first, so on conflict it wins over the parent.
agent_cur=$(basename "$proj")
agent_parent=$(basename "$(dirname "$proj")")

# Git branch, full — read from the JSON cwd, not the process PWD
git_branch=$(GIT_OPTIONAL_LOCKS=0 git -C "$cwd" branch 2>/dev/null | sed -e '/^[^*]/d' -e 's/* \(.*\)/\1/')

# Resolve the agent to a sprite via the build manifest, then cat its glyph text
# (plain PUA chars the font renders). The current dir is tried first so it wins
# on conflict; then the parent dir. Unknown agents inside agentic-workspace fall
# back to the pokéball; outside agentic-workspace, no sprite.
sprite=""
if [ "$hide" != "true" ] && [ -s "$MANIFEST" ]; then
  txt=$(jq -r --arg a "$agent_cur" '.agents[$a].txt // empty' "$MANIFEST" 2>/dev/null)
  [ -z "$txt" ] && txt=$(jq -r --arg a "$agent_parent" '.agents[$a].txt // empty' "$MANIFEST" 2>/dev/null)
  if [ -z "$txt" ] && printf '%s' "$proj" | grep -q '/agentic-workspace/'; then
    txt=$(jq -r '.agents.pokeball.txt // empty' "$MANIFEST" 2>/dev/null)
  fi
  [ -n "$txt" ] && [ -s "$CACHE/$txt" ] && sprite=$(cat "$CACHE/$txt")
fi

# Terminal width — needed to right-align the model and context segments on line 1
cols=${COLUMNS:-0}
[ "$cols" -le 0 ] && cols=$(tput cols 2>/dev/null || echo 80)

# Strip ANSI for visible-length measurement
visible_len() { printf '%b' "$1" | sed $'s/\x1b\\[[0-9;]*m//g' | LC_ALL=en_US.UTF-8 wc -m | tr -d ' '; }

# --- Rex layout: info rows on the left, the sprite as a real image on the right.
# Rex shrinks an oversized glyph to one cell, so it gets kitty Unicode placeholders:
# https://sw.kovidgoyal.net/kitty/graphics-protocol/#unicode-placeholders

# Succeed when Rex hosts the session. A background session carries only REX_BLOCK.
in_rex() {
  [ "$TERM_PROGRAM" = "rex" ] || { [ -z "$TERM_PROGRAM" ] && [ -n "$REX_BLOCK" ]; }
}

# Print "<pid> <tty>" of every Claude client drawn in Rex. A background session
# cannot tell which of them shows it, so each one receives the image.
rex_clients() {
  ps eww -axo pid=,tty=,command= | awk '
    $2 ~ /^ttys/ && $3 ~ /claude$/ && index($0, "TERM_PROGRAM=rex") { print $1, "/dev/" $2 }'
}

# Send a PNG to a tty as a virtual placement of IMG_COLS by IMG_ROWS cells.
send_image() {
  local b64 chunk more out="" head="f=100,a=T,U=1,i=$IMG_ID,c=$IMG_COLS,r=$IMG_ROWS,q=2,"
  b64=$(base64 < "$1" | tr -d '\n')

  while [ -n "$b64" ]; do
    chunk=${b64:0:4096}; b64=${b64:4096}
    more=0; [ -n "$b64" ] && more=1
    out+=$'\033_G'"${head}m=${more};${chunk}"$'\033\\'
    head='q=2,'
  done
  printf '%s' "$out" > "$2"
}

# Print one row of image placeholders; the foreground colour carries the image id
# and the two diacritics carry the row and the column.
image_row() {
  local d=($'\xCC\x85' $'\xCC\x8D' $'\xCC\x8E' $'\xCC\x90' $'\xCC\x92' $'\xCC\xBD' $'\xCC\xBE' $'\xCC\xBF' $'\xCD\x86' $'\xCD\x8A' $'\xCD\x8B' $'\xCD\x8C' $'\xCD\x90' $'\xCD\x91' $'\xCD\x92' $'\xCD\x97')
  local c out=""
  for (( c = 0; c < IMG_COLS; c++ )); do out+=$'\xF4\x8E\xBB\xAE'"${d[$1]}${d[$c]}"; done
  printf '\033[38;5;%sm%s\033[0m' "$IMG_ID" "$out"
}

# Print a "<label> <bar> <n>%" row, or nothing when the percentage is missing.
# Green below 50, yellow from 50, red from 80.
usage_row() {
  [ -n "$2" ] || return 0
  local pct c=32
  pct=$(LC_ALL=C printf '%.0f' "$2")
  if   [ "$pct" -ge 80 ]; then c=31
  elif [ "$pct" -ge 50 ]; then c=33
  fi
  printf '%s' "\033[1;${c}m$1 $(bar "$pct" 10)\033[${c}m ${pct}%\033[0m"
}

if [ -n "$sprite" ] && in_rex; then
  key=${txt#font_}; key=${key%.txt}
  png="$CACHE/image_$key.png"

  if [ -s "$png" ]; then
    # Size the box from the trimmed art (PNG header bytes 16-23), at 16 px per
    # column; a Rex cell is about 2.4 times as tall as it is wide.
    read -r _ _ w1 w0 _ _ h1 h0 < <(od -An -tu1 -j16 -N8 "$png")
    IMG_COLS=$(( (w1 * 256 + w0 + 15) / 16 ))
    IMG_ROWS=$(( ((h1 * 256 + h0) * 10 + 383) / 384 ))

    # One id per sprite, so sessions that share a terminal never swap images.
    IMG_ID=$(jq -r --arg t "$txt" '[.agents[].txt] | unique | index($t) + 1' "$MANIFEST")

    # Send again after 10 minutes, so a terminal reset does not lose the image.
    while read -r pid tty; do
      mark="${TMPDIR:-/tmp}/stickers-kitty-$pid-$key-$IMG_ID-${IMG_COLS}x${IMG_ROWS}"
      [ "$mark" -nt "$png" ] && [ -n "$(find "$mark" -mmin -10)" ] && continue
      send_image "$png" "$tty" && : > "$mark"
    done < <(rex_clients)

    week=$(echo "$input" | jq -r '.rate_limits.seven_day.used_percentage // empty' 2>/dev/null)
    head="\033[37m${dir}\033[0m${git_branch:+  \033[34m$git_branch\033[0m}"
    rows=()

    # The image starts beside the directory; a long path keeps its own line.
    if [ $(( cols - $(visible_len "$head") - IMG_COLS - 4 )) -ge 2 ]; then
      rows+=("$head")
    else
      printf '%b\n' "$head"
    fi

    for row in "$(usage_row ctx "$ctx_pct")" "$(usage_row wek "$week")" \
      "${ctx_in:+${ctx_max:+\033[90m$(fmt_k "${ctx_in:-0}")/$(fmt_k "${ctx_max:-0}")\033[0m}}" \
      "${model:+\033[36m$model\033[0m}"; do
      [ -n "$row" ] && rows+=("$row")
    done

    for (( r = 0; r < IMG_ROWS || r < ${#rows[@]}; r++ )); do
      # A blank braille cell opens empty rows: plain leading spaces get trimmed.
      left=${rows[$r]:-⠀}
      pad=$(( cols - $(visible_len "$left") - IMG_COLS - 4 ))
      [ "$pad" -lt 2 ] && pad=2
      [ "$r" -gt 0 ] && printf '\n'
      printf '%b%*s%s' "$left" "$pad" "" "$([ "$r" -lt "$IMG_ROWS" ] && image_row "$r")"
    done
    exit 0
  fi
fi

# --- Line 1 LEFT: directory (white) + branch (blue) --------------------------
left="\033[37m${dir}\033[0m"
[ -n "$git_branch" ] && left="$left  \033[34m${git_branch}\033[0m"

# --- Line 1 RIGHT: model · ctx % tokens ------------------------------------
right=""
[ -n "$model" ] && right="\033[36m${model}\033[0m"

if [ -n "$ctx_pct" ]; then
  seg=$(usage_row ctx "$ctx_pct")
  if [ -n "$ctx_in" ] && [ "$ctx_in" -gt 0 ] && [ -n "$ctx_max" ] && [ "$ctx_max" -gt 0 ]; then
    seg="$seg \033[90m$(fmt_k "$ctx_in")/$(fmt_k "$ctx_max")\033[0m"
  fi
  [ -n "$right" ] && right="$right \033[90m·\033[0m $seg" || right="$seg"
fi

# Render line 1: left, padding, then right pinned to terminal edge.
# If the right block is wider than the terminal, fall back to a newline so
# nothing is truncated by the renderer.
if [ -n "$right" ]; then
  lvis=$(visible_len "$left")
  rvis=$(visible_len "$right")
  # Claude Code indents the statusline and truncates with "…" near the edge;
  # keep a few columns free so the right block is never cut.
  pad=$(( cols - lvis - rvis - 4 ))
  if [ "$pad" -ge 2 ]; then
    printf '%b%*s%b' "$left" "$pad" "" "$right"
  else
    printf '%b\n%b' "$left" "$right"
  fi
else
  printf '%b' "$left"
fi

# --- Then: the agent's sprite (left-aligned, last; no trailing blank line) ----
[ -n "$sprite" ] && printf '\n%s' "$sprite"
exit 0
