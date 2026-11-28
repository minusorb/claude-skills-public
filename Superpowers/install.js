#!/usr/bin/env node
// Installs Superpowers (lite) for the current user:
//   - copies skill/ to ~/.claude/skills/superpowers/ (loaded only when a task needs it)
//   - puts the short rules from core.md into ~/.claude/CLAUDE.md, so every chat starts with them
//   - installs route.js, a UserPromptSubmit hook that reads each message and quietly names the skill and section to load
//     (superpowers, advanced-design, watch, cli-anything, find-skills, graphify for Roblox), like graphify's memory hook
// Safe to run again; the CLAUDE.md section is replaced, never duplicated, and the hook is registered once.

const fs = require('fs');
const os = require('os');
const path = require('path');

const claudeDir = path.join(os.homedir(), '.claude');
const memoryFile = path.join(claudeDir, 'CLAUDE.md');
const START = '<!-- superpowers-lite:start -->';
const END = '<!-- superpowers-lite:end -->';

fs.cpSync(path.join(__dirname, 'skill'), path.join(claudeDir, 'skills', 'superpowers'), { recursive: true });

const core = fs.readFileSync(path.join(__dirname, 'core.md'), 'utf8').replace(/\r\n/g, '\n').trim();
const section = `${START}\n${core}\n${END}`;
const current = fs.existsSync(memoryFile) ? fs.readFileSync(memoryFile, 'utf8') : '';
const from = current.indexOf(START);
const to = current.indexOf(END);

let next;
if (from !== -1 && to > from) {
  next = current.slice(0, from) + section + current.slice(to + END.length);
} else {
  const body = current.replace(/\s+$/, '');
  next = `${body}${body ? '\n\n' : ''}${section}\n`;
}
if (next !== current) fs.writeFileSync(memoryFile, next);

console.log(next === current ? 'Superpowers rules already in CLAUDE.md.' : 'Superpowers rules written to CLAUDE.md.');
console.log('Skill: ~/.claude/skills/superpowers');

// The router hook.
const routeDir = path.join(claudeDir, 'superpowers');
fs.mkdirSync(routeDir, { recursive: true });
const routeFile = path.join(routeDir, 'route.js');
fs.copyFileSync(path.join(__dirname, 'route.js'), routeFile);
const settingsFile = path.join(claudeDir, 'settings.json');
const settings = fs.existsSync(settingsFile) ? JSON.parse(fs.readFileSync(settingsFile, 'utf8')) : {};
settings.hooks = settings.hooks || {};
const list = (settings.hooks.UserPromptSubmit = settings.hooks.UserPromptSubmit || []);
const command = `node "${routeFile.split(path.sep).join('/')}"`;
if (!list.some((g) => (g.hooks || []).some((h) => String(h.command || '').includes('superpowers/route.js')))) {
  list.push({ hooks: [{ type: 'command', command, timeout: 5 }] });
  fs.writeFileSync(settingsFile, JSON.stringify(settings, null, 2));
  console.log('Router hook registered.');
} else {
  console.log('Router hook already registered.');
}

// /edit: a short name for the edit router (sections/edit.md). Hidden from the model, so it costs nothing until typed.
const editDir = path.join(claudeDir, 'skills', 'edit');
fs.mkdirSync(editDir, { recursive: true });
const editMd = path.join(claudeDir, 'skills', 'superpowers', 'sections', 'edit.md').split(path.sep).join('/');
fs.writeFileSync(path.join(editDir, 'SKILL.md'), `---
name: edit
description: "Make a finished video edit: remake a reel, 3D film, motion graphics, footage cut, voice and sound."
disable-model-invocation: true
---

!\`cat "${editMd}"\`

If no text appears above, read ${editMd} and follow it. Load \`advanced-design\` for the look and \`/watch\` for any link.
`);
console.log('Command: /edit');

// Nested add-ons: each subfolder with its own install.js.
for (const name of fs.readdirSync(__dirname)) {
  const sub = path.join(__dirname, name);
  if (fs.existsSync(path.join(sub, 'install.js'))) require('child_process').execFileSync(process.execPath, ['install.js'], { cwd: sub, stdio: 'inherit' });
}
