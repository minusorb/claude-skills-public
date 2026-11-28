---
name: find-skills
description: "Find and install the best skill or plugin for a job"
argument-hint: "<what you want Claude to be able to do>"
---

Find the best existing skill, plugin or MCP for `$ARGUMENTS` (or for the task at hand when Claude lacks a capability), check it is good, install it.

Look where they live, in this order, and stop once a strong match is found:
1. Already here: the skills list in this session, `~/.claude/skills/`, the user's repo `minusorb/Claude-Skills` (README lists each folder). Use what exists before adding anything.
2. skills.sh (Vercel's open directory): `npx -y skills find "<2-4 keywords>"` (prints `owner/repo@skill`, installs, link). Try two or three wordings. The leaderboard at https://skills.sh/ for the domain's best-known ones.
3. Claude Code plugin marketplaces: SearchPlugins (the user's org catalog), then the web: `"<task>" claude code plugin marketplace github`.
4. MCP servers: `mcp__mcp-registry__search_mcp_registry` for a service with an API.
5. No skill exists and the app has no API: `/cli-anything <app or repo>` builds a CLI for it.

Vet before installing (read it, do not trust the listing):
- Installs (1K+ good, under 100 doubtful), GitHub stars, author (anthropics, vercel-labs, microsoft, the tool's own maker beat strangers), last commit date.
- Read its SKILL.md / hooks / scripts. Refuse anything that sends data out, asks for keys it does not need, runs `curl | sh` from unknown hosts, or rewrites settings beyond its job. Say why in one line.
- Overlap: if it duplicates superpowers, advanced-design, watch, copyweb, graphify or another installed skill, merge its good rules into that skill instead of installing a second one.

Install:
- skills.sh: `npx -y skills add <owner/repo> --skill <name> -g -y --copy -a claude-code` (global, Claude Code only, copied: symlinks fail on Windows). Check it landed in `~/.claude/skills/<name>/SKILL.md`.
- Plugin: tell the user the two lines to type, `/plugin marketplace add <owner/repo>` then `/plugin install <name>@<marketplace>` (Claude cannot type slash commands for them), or copy its skill folder into `~/.claude/skills/` when it is just a skill.
- Then add it to `minusorb/Claude-Skills` the way the other folders are (adapted copy + install.js + README line + licence credit) and push, unasked.

Answer: what was installed (name, link, one line on what it does, why it beat the others), or the top 2-3 options when the choice is the user's. Never invent a skill name or link; search output and the repo page are the evidence.

Based on find-skills by Vercel (MIT), https://github.com/vercel-labs/skills
