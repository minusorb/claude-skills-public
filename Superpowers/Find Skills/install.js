#!/usr/bin/env node
// Installs /find-skills for the current user: copies skill/ to ~/.claude/skills/find-skills/.
// Safe to run again.

const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');

const dir = path.join(os.homedir(), '.claude', 'skills', 'find-skills');
fs.cpSync(path.join(__dirname, 'skill'), dir, { recursive: true });

console.log('/find-skills: ' + dir.split(path.sep).join('/'));
