---
human_revised: false
name: statusline
summary: Render the agent's sprite (resolved via the build manifest) into the Claude Code statusline
depends-on: []
relates: [font-build]
targets: [statusline]
---

# Statusline

## Overview

`statusline/stickers-command.sh` is the consumer end. It composes the Claude Code statusline — current directory + git branch, then model + context-window usage — and below that the **agent's sprite**. The agent is the folder right above the project dir (`agentic-workspace/<agent>/<project>`); the script resolves it against `~/.claude/claude-statusline-stickers/manifest.json` (via `jq`) and `cat`s the matching `font_<theme>_<key>.txt`, which is plain Private-Use-Area glyph text and so survives the statusline's escape filter. The glyph font is fallback-only, so macOS resolves it for those PUA codepoints without changing the terminal's primary font.

Rex is the exception: it shrinks an oversized glyph to one cell. There the script sends `image_<theme>_<key>.png` to the terminal and prints kitty Unicode placeholders, with the info rows on the left and the image on the right.

Because every theme ships in one font (see [font-build](../font-build/)), the manifest covers all agents at once: switching agent switches the sprite with no reinstall.

## Requirements (EARS)

- WHEN rendering THE SYSTEM SHALL print the cwd and git branch, the model with context-window usage, then the agent's sprite — dropping any segment whose input field is missing.
- WHEN resolving the sprite THE SYSTEM SHALL look up an agent name from both the project dir itself and the folder above it in `manifest.json` — the current dir winning on conflict — then cat that sprite's txt.
- WHEN the agent is absent from the manifest but the project sits under `agentic-workspace/` THE SYSTEM SHALL fall back to the pokéball; outside `agentic-workspace` it SHALL draw no sprite.
- WHERE the terminal is Rex THE SYSTEM SHALL print one row each for directory and branch, context usage, weekly limit, tokens, and model, with the sprite image right-aligned beside them; a row with a missing input field is dropped.
- WHERE the terminal is not Rex, or the sprite has no exported image, THE SYSTEM SHALL print the font glyph layout.
- THE SYSTEM SHALL detect Rex by `TERM_PROGRAM=rex`, or by `REX_BLOCK` when `TERM_PROGRAM` is unset.
- WHILE in Rex THE SYSTEM SHALL send each image to every Claude client open in Rex, under one image id per sprite, and send it again after 10 minutes or when the file changes.
- WHEN `hideStickers` is true in any consulted `settings.json` THE SYSTEM SHALL omit the sprite.

## Decisions

- 2026-12-18: Rex uses kitty Unicode placeholders. The escape filter strips the image data, so the script writes that to the terminal's tty; the placeholders are text and pass the filter. Verified on screen in Rex 1.0.1; other terminals that support placeholders were not tested, so they stay on the glyph.
- 2026-12-18: Images go to every Rex client because a background Claude session owns an internal tty and cannot tell which terminal shows it. One id per sprite keeps sessions from swapping images.
- 2026-12-18: The image box assumes a cell 2.4 times as tall as wide, measured from a Rex screenshot. Another ratio leaves spare space but does not distort the art.
- Real image protocols (iTerm2 OSC 1337, kitty, sixel, DECDHL) are stripped by Claude Code's escape filter; font glyphs are text, so they pass — this is why the whole font approach exists.
- Rendering requires ligatures ON in Warp and cell geometry matching the build (Anonymous Pro 20, line height 2.2).
- 2026-06-17: The statusline is theme-aware via the manifest (plan `maintenance-all-themes-one-font`) — replaced the hardcoded agent→dex table and the per-theme image/symbols modes.
- 2026-06-17: Renamed `statusline-command.sh` → `stickers-command.sh`, installed by `stickers install` to `~/.claude/`; the hide toggle is `hideStickers` (plan `maintenance-cli-and-brew`).
- 2026-06-18: Agent name resolves from the project dir itself first, then its parent dir — the current dir wins on conflict (was: parent dir only).

## Files

- `claude_statusline_stickers/statusline/stickers-command.sh` — resolves the agent via `manifest.json` and cats the sprite's glyph text, or draws its image in Rex. Installed to `~/.claude/stickers-command.sh`.
