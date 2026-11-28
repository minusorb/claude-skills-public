---
name: graphify
description: "Code graph for projects, and all Roblox Studio work: scripts, moves, VFX, UI, bugs."
---

# graphify (lite)

**Roblox, Roblox Studio, Luau or the user's game** (any request, even a short Turkish "ekle", "düzelt", "bozuk", "yap"): read `roblox/roblox.md` in this skill's folder and follow it. It auto-connects to Studio through the Studio MCP and loads only the slice of the game the task needs. Place notes stay in `~/.claude/roblox-places/<placeId>.md`. The code-graph part below is for projects on disk.

`graphify-out/graph.json` is built and refreshed automatically at session start (local AST, no LLM). Do not rebuild it by hand.

Run these from the project root. Output is already capped, so prefer them over reading files:

- `graphify query "<question>" --budget 800` - nodes and edges relevant to a question
- `graphify explain "<name>"` - one symbol or file and its neighbours
- `graphify path "<A>" "<B>"` - how two things connect
- `graphify affected "<name>"` - what is impacted if this changes
- `graphify god-nodes --top 10` - the architectural hubs

Exit code 3 means the name is ambiguous (candidates are listed), 4 means nothing matched: retry with the project's own words, or `--seed <file or symbol>`.

## Memory

- Everything done in every chat is recorded by itself: after each answer a hook rewrites that chat's section in `~/.claude/notes/<project>.auto.md` (folder-less chats: `_chats.auto.md`): what was asked, how it ended, files changed. Nothing is shown at chat start. Every message is matched against it by a hook; when earlier work matches, a hidden `[memory: ...]` line names the section: read it first and work from it without mentioning it. Also on the first request of a chat, and when the user refers to or continues earlier work ("o chatte", "geçen sefer", "yapıyorduk ya"), grep that file for their words and read only the matching section.
- Before the first query in a chat, read `graphify-out/reflections/LESSONS.md` if it exists. It is refreshed automatically and lists preferred sources (start there), known dead ends (skip them) and past corrections.
- After answering from the graph, record it in one line: `graphify save-result --question "<the user's question>" --answer "<one or two sentences>" --type query --nodes <labels you cited> --outcome useful|dead_end|corrected`. With `corrected`, add `--correction "<the right answer>"`.

If `graphify-out/graph.json` is missing, run `graphify extract . --code-only` (seconds, no API key), then query.

Only when the user explicitly asks for the full pipeline (`/graphify <path or URL>`, docs, papers, images, video, exports, `--update`, watch): read `references/full-pipeline.md` and follow it.

Based on graphify (Apache-2.0), https://graphify.com
