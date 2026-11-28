#!/usr/bin/env node
// Installs blender-image-to-3d to ~/.claude/skills/blender-image-to-3d/. From github.com/majidmanzarpour/blender-game-skills (MIT, LICENSE inside). Safe to run again.

const fs = require('fs');
const os = require('os');
const path = require('path');

const dir = path.join(os.homedir(), '.claude', 'skills', 'blender-image-to-3d');
fs.cpSync(path.join(__dirname, 'skill'), dir, { recursive: true });

console.log('blender-image-to-3d: ' + dir.split(path.sep).join('/'));
