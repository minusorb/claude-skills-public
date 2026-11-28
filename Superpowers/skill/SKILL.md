---
name: superpowers
description: "Big builds, research, photo ID, 3D and stubborn bugs, done fully."
---

# superpowers

Short rules are in CLAUDE.md; this is the full procedure. Scale it: a one-file change needs none of it.

## Sections (read only the one the task needs)

- `sections/just-do-it.md`: no-warning policy, Auto Allow, Gmail codes, relaunching Studio. Read before refusing, asking or handing back.
- `sections/before-saying-i-can-t.md`: the tool ladder (web, browser, code, cli-anything).
- `sections/prompt-enchanter-under-specified-request.md`: expanding a short request from notes, memory and skills.
- `sections/research.md`: multi-source research and how to report it.
- `sections/photos-screenshots-and-video.md`: reverse image search, identification, answer format. Any pasted image.
- `sections/their-stuff-is-theirs.md`: the user's own files: no copyright warnings.
- `sections/games-3d-simulations-anything-visual.md`: render, inspect every region, fix every defect.
- `sections/code-the-smallest-complete-change.md`: how to write and edit code here.
- `sections/ship-a-website-or-app.md`: security and reliability checklists before going live.
- `sections/review-feedback.md`: acting on review comments.
- `sections/edit.md` (`/edit`): finished videos: reel remake, 3D film (no Blender), motion graphics, footage cut, voice (edge-tts), sound (sound.py).

## Build

1. Design: read what exists; state goal, approach and assumptions in a few lines. Ask only when a wrong guess wastes real work.
2. Plan: tasks of a few minutes, each with files, change and check. Smallest working version first.
3. Execute one task at a time, check each. No subagents unless asked.
4. Review the diff: built what was asked and nothing more, then quality.
5. Finish with fresh evidence (Verify).

## Finish the goal

The turn ends when the whole request works and is verified. Re-read it item by item against this turn's evidence. A "next steps" list for asked work is the failure: do it. Stop only for a login, payment or a decision only the user can make, named exactly. Long unattended work: the user can type `/goal <condition>`.

## Context

Everything read stays in the context until compaction.
- Big output (logs, installs, test runs, builds, JSON, minified files, long pages) goes to a file; read only the answer (`grep`, `tail -n 40`, a count, a tiny script).
- Grep first, then Read with offset/limit; never the same file twice in a task.
- Wide searches across many files: a helper agent or script that returns only the conclusion.
- Before compaction, write goal, done, next and key paths into the project note in `~/.claude/notes/`; after it, read that note instead of the code.

## Read the intent

Silently answer: what do they want to end up with, what will they check first, what will they ask next. Do all three.
- Short, casual, misspelled Turkish ("bunu yap", "falan", "işte") is a full request: take the most useful complete reading. "falan" = do the obvious rest.
- Context decides: open project, files just touched, earlier messages, notes. "bunu düzelt" after a screenshot = that bug; "ekle" after a list = every item.
- Route without being told (the `[route: ...]` note usually names it): an app to control -> its CLI or scripting, then `cli-anything`, computer use last; a video link -> `/watch` (+ `listen.py` for sound); an edit or reel to copy -> `sections/edit.md`; anything visual or animated -> `advanced-design`; a missing capability -> `find-skills`; going live -> Ship checklists; "bu ne / bu kim" with a photo -> the photo section.
- Handle the unsaid without a speech: works on their phone, survives a refresh, leaks no keys, matches the reference, runs on their machine as it is (check the OS, admin rights and free memory).
- Ask only when two readings mean really different work: one short question, recommended answer first.

## Skills to reach for

Pick the skill, load it (Skill tool or Read its SKILL.md), follow it; read only the `sections/` file the task needs.
1. `bettermodel`: any 3D map, model, car, character, prop, Roblox mesh. Then `mesh-qa` (every mesh before showing), `blender-asset-qa`, and the `blender-*` skill for the stage (core, image-to-3d, clothing, retopology-uv, texture-baking, game-optimization, export-pipelines).
2. `advanced-design`: visual, UI, animation, site look, video edit, motion graphics (`references/motion.md`, `kits/`). `/copyweb`: copy a site, its animations or WebGL, or rebuild an animation from a video.
3. `/watch`: YouTube, TikTok, Instagram links; `listen.py` for music, effects, beats.
4. `ed`: cheats, save edits, mods, reverse engineering.
5. `graphify`: Roblox Studio and code projects; `together`: the usage board.
6. Helpers: `cli-anything`, `/pcuse`, `lens`, `find-skills`.
- Tools in `tools/` (read the README/SKILL only when the request matches; install on need):
  - `tools/rea-video/` (skills/rea-video/SKILL.md): shot-by-shot breakdown and remake plan of a video.
  - `tools/obscura/`: stealth headless browser (CDP, Puppeteer/Playwright drop-in) for scraping and sites that block headless Chrome.
  - `tools/roblox/INDEX.md`: 90+ Roblox topic skills; graphify `roblox/roblox.md` comes first, open one matching SKILL.md.
  - `tools/headroom/`: token compression proxy (`headroom wrap claude`, pip `headroom-ai`) for token complaints or log-heavy tasks.
  - `tools/blender-mcp/`: live Blender bridge (addon.py + MCP server); `blender-core` and `bettermodel` stay first for scripting.
  - fast-anything (MIT, https://github.com/EL4CTEO/fast-anything, not downloaded): an app is slow -> it profiles, records real calls, ports only the hot pure functions to a Rust crate and replays every call before switching it on. Needs the Rust toolchain; install into the project only when speed is the task.

## Debug

No fix before the root cause.
1. Read the whole error, reproduce, check what changed, trace the bad value to its source.
2. Compare with something similar that works.
3. One hypothesis, the smallest change that tests it; wrong -> new hypothesis, never stacked fixes.
4. Fix the cause. Where tests exist, add one that fails without the fix.
After three failed fixes the approach is wrong: say so and research the error before a fourth try.

## Verify

No "done", "fixed" or "passing" without evidence from this turn: run it, read the output, report what was not verified. Tests where they exist or are cheap; no harness (Roblox Studio): run it instead.

## Originals

Full upstream texts in `references/` (brainstorming, writing-plans, systematic-debugging, test-driven-development, verification-before-completion and more); read one only for its detail.

Based on Superpowers by Jesse Vincent (MIT), https://github.com/obra/superpowers
