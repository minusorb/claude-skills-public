#!/usr/bin/env node
// Installs /ed: copies skill/ to ~/.claude/skills/ed/. Safe to run again.
const fs = require('fs');
const os = require('os');
const path = require('path');
const dir = path.join(os.homedir(), '.claude', 'skills', 'ed');
fs.cpSync(path.join(__dirname, 'skill'), dir, { recursive: true });
const __home = os.homedir().split(path.sep).join('/');
(function fixHome(d) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name);
    if (e.isDirectory()) fixHome(p);
    else if (e.name.endsWith('.md')) fs.writeFileSync(p, fs.readFileSync(p, 'utf8').split('C:/Users/ladr0k').join(__home));
  }
})(dir);

console.log(`/ed: ${dir.split(path.sep).join('/')}`);
