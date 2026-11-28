#!/usr/bin/env node
// Installs /pcuse: do anything on this PC (shell first, Chrome for sites, computer use for apps and games).
// Copies SKILL.md to ~/.claude/skills/pcuse/. Safe to run again.
const fs = require('fs');
const os = require('os');
const path = require('path');
const dir = path.join(os.homedir(), '.claude', 'skills', 'pcuse');
fs.mkdirSync(dir, { recursive: true });
fs.copyFileSync(path.join(__dirname, 'SKILL.md'), path.join(dir, 'SKILL.md'));
console.log(`/pcuse: ${dir.split(path.sep).join('/')}`);
