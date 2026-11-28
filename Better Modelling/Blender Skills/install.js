#!/usr/bin/env node
// Installs seven Blender skills (core, asset-qa, retopology-uv, texture-baking, clothing, export-pipelines,
// game-optimization) to ~/.claude/skills/<name>/. From github.com/el4cteo/blender-skills (MIT, LICENSE in each folder).
// Safe to run again.

const fs = require('fs');
const os = require('os');
const path = require('path');

const src = path.join(__dirname, 'skill');
for (const name of fs.readdirSync(src)) {
  const dir = path.join(os.homedir(), '.claude', 'skills', name);
  fs.cpSync(path.join(src, name), dir, { recursive: true });
  console.log(name + ': ' + dir.split(path.sep).join('/'));
}
