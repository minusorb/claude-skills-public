#!/usr/bin/env node
// Installs minusclaude for the current user:
//   - sets effortLevel "high" in ~/.claude/settings.json (new chats start at high effort)
//   - installs the mod as a plugin from this repo's marketplace (Matrix look, code-rain backdrop, /usage, /matrix on|off)
// Bypass permissions as the default for new chats is a security setting: turn it on yourself in Settings -> Claude Code.
// Safe to run again.

const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');

const settingsFile = path.join(os.homedir(), '.claude', 'settings.json');
const settings = fs.existsSync(settingsFile) ? JSON.parse(fs.readFileSync(settingsFile, 'utf8')) : {};
if (settings.effortLevel !== 'high') {
  settings.effortLevel = 'high';
  fs.writeFileSync(settingsFile, JSON.stringify(settings, null, 2));
}
console.log('effortLevel: high');

const run = (args) => execFileSync('claude', args, { stdio: 'inherit', shell: process.platform === 'win32' });
let source = 'minusorb/claude-skills';
const manifest = path.join(__dirname, '..', '.claude-plugin', 'marketplace.json');
if (fs.existsSync(manifest)) {
  const dest = path.join(os.homedir(), '.claude', 'minusclaude-marketplace');
  fs.rmSync(dest, { recursive: true, force: true });
  fs.mkdirSync(path.join(dest, '.claude-plugin'), { recursive: true });
  fs.copyFileSync(manifest, path.join(dest, '.claude-plugin', 'marketplace.json'));
  fs.cpSync(__dirname, path.join(dest, 'Minusclaude'), { recursive: true });
  source = dest;
}
try {
  run(['plugin', 'marketplace', 'add', source]);
} catch {
  try { run(['plugin', 'marketplace', 'update', 'minusorb']); } catch {}
}
try {
  run(['plugin', 'install', 'minusclaude@minusorb']);
  console.log('minusclaude installed; it loads in new chats.');
} catch {
  console.log('Install it at the prompt instead: /plugin install minusclaude@minusorb');
}
