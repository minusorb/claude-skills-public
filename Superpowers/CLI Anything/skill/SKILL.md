---
name: cli-anything
description: "Control any app from the shell: ready CLIs or build one"
argument-hint: "<app name, local source path or GitHub repo>"
---

Make `$ARGUMENTS` (an app with no MCP or API) controllable by Claude through a command line, then use it. A CLI beats clicking pixels: exact, scriptable, testable, cheap in tokens.

## 1. A ready CLI first (seconds)

`cli-hub search <app>` (installed: `pip install --user cli-anything-hub`). 60+ harnesses exist: blender, gimp, inkscape, krita, kdenlive, shotcut, audacity, obs-studio, libreoffice, freecad, godot, musescore, drawio, mermaid, zotero, obsidian, comfyui, n8n, zoom and more.
- Found: `cli-hub install <name>`, then `cli-hub launch <name> --help` (or the installed `cli-anything-<name>` command). Every command takes `--json`; use that output.
- A task across several tools (make a video, design an image): `cli-hub can "<capability>"`, `cli-hub matrix preflight <matrix> --json`, install only the capability needed (`--capability`). Details: `cli-hub.md` beside this file.
- The app's own CLI or scripting may already do it (Blender `--background --python`, ffmpeg, ImageMagick, LibreOffice `--headless --convert-to`, Inkscape `--actions`, Godot `--headless`). Use those directly when they cover the task.

## 2. No CLI exists: build one (the CLI-Anything method)

Needs the app's source (local path or GitHub URL; clone it). Read `HARNESS.md` beside this file first and follow it; `commands/cli-anything.md` is the phase list, `commands/refine.md`, `test.md`, `validate.md` the follow-ups, `guides/` the special cases (MCP backend, timecodes, previews, session locking).

Phases, short: analyse the source (backend engine, data model, how GUI actions map to API calls, existing CLI bits) -> design command groups and the state model -> build a Click CLI under `agent-harness/cli_anything/<app>/` with `--json` on every command and a REPL -> TEST.md plan, unit tests on synthetic data, end-to-end tests on real files that check the real output (open the exported file, render it, compare) -> `pip install -e .` so `cli-anything-<app>` is on PATH -> generate its SKILL.md from `templates/SKILL.md.template`.

Rules from the harness that matter most: drive the real engine (never re-implement the app in Python), every command works headless, outputs are verified by reading the produced file not the exit code, state is saved per project so commands chain.

## 3. Use it, then keep it

Do the user's task with the new CLI, show the result (render, screenshot, file). Put the harness in `~/.claude/cli-anything/<app>/` and a one-line skill in `~/.claude/skills/<app>-cli/` so later chats find it. Closed-source apps with no source and no scripting: fall back to `/pcuse` (computer use) and say why.

Based on CLI-Anything by HKUDS (Apache-2.0), https://github.com/HKUDS/CLI-Anything
