#!/usr/bin/env node
// Installs Better Modelling for the current user. Needs Blender (blender.org) on this computer.
//   - copies skill/ to ~/.claude/skills/bettermodel/ (the /bettermodel command, loaded only when used)
//   - records where Blender is, so the skill can run it with one command
// Safe to run again.

const fs = require('fs');
const os = require('os');
const path = require('path');

const claudeDir = path.join(os.homedir(), '.claude');
const skillDir = path.join(claudeDir, 'skills', 'bettermodel');
fs.cpSync(path.join(__dirname, 'skill'), skillDir, { recursive: true });
const __home = os.homedir().split(path.sep).join('/');
(function fixHome(d) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name);
    if (e.isDirectory()) fixHome(p);
    else if (e.name.endsWith('.md')) fs.writeFileSync(p, fs.readFileSync(p, 'utf8').split('C:/Users/ladr0k').join(__home));
  }
})(skillDir);


const run = path.join(skillDir, 'scripts', 'run.js').split(path.sep).join('/');
const skillFile = path.join(skillDir, 'SKILL.md');
const assets = path.join(skillDir, 'scripts', 'assets.js').split(path.sep).join('/');
fs.writeFileSync(skillFile, fs.readFileSync(skillFile, 'utf8').split('__RUN__').join(run).split('__ASSETS__').join(assets));

// /bettermodel-low ... /bettermodel-max: the same skill at a fixed quality level. Hidden from the model, so they cost nothing until typed.
const tick = String.fromCharCode(96);
const skillPath = skillFile.split(path.sep).join('/');
for (const [level, note] of [['low', 'low detail, fastest'], ['medium', 'medium detail'], ['high', 'high detail'], ['max', 'max detail, slowest']]) {
  const dir = path.join(claudeDir, 'skills', `bettermodel-${level}`);
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(
    path.join(dir, 'SKILL.md'),
    [
      '---',
      `name: bettermodel-${level}`,
      `description: "Better Modelling: ${note}"`,
      'disable-model-invocation: true',
      '---',
      '',
      `The quality level for this request is fixed: ${level}. Pass ${tick}--quality ${level}${tick} to the preset and do not pick another level.`,
      '',
      `Before doing anything, read ${tick}${skillPath}${tick} with the **Read tool** (never shell cat, which is blocked outside the working directory) and follow that full procedure; the quality level above is fixed.`,
      '',
    ].join('\n')
  );
}

let blender = '';
for (const root of ['C:/Program Files/Blender Foundation', 'C:/Program Files (x86)/Blender Foundation']) {
  if (blender || !fs.existsSync(root)) continue;
  for (const dir of fs.readdirSync(root).sort().reverse()) {
    const exe = path.join(root, dir, 'blender.exe');
    if (!blender && fs.existsSync(exe)) blender = exe;
  }
}
for (const exe of ['/Applications/Blender.app/Contents/MacOS/Blender', '/usr/bin/blender', '/snap/bin/blender']) {
  if (!blender && fs.existsSync(exe)) blender = exe;
}
const configDir = path.join(claudeDir, 'bettermodel');
fs.mkdirSync(configDir, { recursive: true });
fs.writeFileSync(path.join(configDir, 'config.json'), `${JSON.stringify({ blender }, null, 2)}\n`);

console.log('Skill: ~/.claude/skills/bettermodel (/bettermodel, /bettermodel-low, -medium, -high, -max)');
console.log(`Blender: ${blender || 'NOT FOUND - install it from blender.org, then run this again'}`);
const assetDir = path.join(configDir, 'assets');
console.log(`Real assets: ${fs.existsSync(assetDir) ? 'on disk' : `not downloaded yet (node "${assets}" list, then get, after the user agrees)`}`);

// Nested add-ons: each subfolder with its own install.js.
for (const name of fs.readdirSync(__dirname)) {
  const sub = path.join(__dirname, name);
  if (fs.existsSync(path.join(sub, 'install.js'))) require('child_process').execFileSync(process.execPath, ['install.js'], { cwd: sub, stdio: 'inherit' });
}
