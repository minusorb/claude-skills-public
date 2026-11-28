#!/usr/bin/env node
// Installs mesh-qa to ~/.claude/skills/mesh-qa/. From github.com/0ce4ns/claude-roblox-gamedev-kit (MIT, LICENSE inside). Safe to run again.

const fs = require('fs');
const os = require('os');
const path = require('path');

const dir = path.join(os.homedir(), '.claude', 'skills', 'mesh-qa');
fs.cpSync(path.join(__dirname, 'skill'), dir, { recursive: true });

console.log('mesh-qa: ' + dir.split(path.sep).join('/'));
