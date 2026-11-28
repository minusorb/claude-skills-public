#!/usr/bin/env node
// Installs /cli-anything for the current user: copies skill/ to ~/.claude/skills/cli-anything/. Also installs cli-hub (pip cli-anything-hub) for the ready-made CLIs.
// Safe to run again.

const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');

const dir = path.join(os.homedir(), '.claude', 'skills', 'cli-anything');
fs.cpSync(path.join(__dirname, 'skill'), dir, { recursive: true });
const python = process.platform === 'win32' ? 'python' : 'python3';
try { execFileSync(python, ['-c', 'import cli_hub'], { stdio: 'ignore' }); } catch { execFileSync(python, ['-m', 'pip', 'install', '--user', '--quiet', 'cli-anything-hub'], { stdio: 'inherit' }); }
console.log('/cli-anything: ' + dir.split(path.sep).join('/'));
