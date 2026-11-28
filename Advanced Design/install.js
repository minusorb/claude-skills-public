#!/usr/bin/env node
// Installs Advanced Design for the current user:
//   - copies skill/ to ~/.claude/skills/advanced-design/ (loaded only when something is being designed)
//   - copies history.js to ~/.claude/advanced-design/ and points the skill at it
//   - our own kits film3d (Three.js films, no Blender) and textures (15 live backgrounds) ship inside skill/kits/
//   - fetches three open-source kits from upstream into ~/.claude/skills/advanced-design/kits/ (needs git):
//     taste (Leonxlnx/taste-skill, MIT), unslop (heydamir/unslop, CC BY 4.0), motionmaxxing (Tejashmakwana/motionmaxxing, Apache-2.0)
// Safe to run again; the design history is never overwritten.

const fs = require('fs');
const os = require('os');
const path = require('path');

const claudeDir = path.join(os.homedir(), '.claude');
const skillDir = path.join(claudeDir, 'skills', 'advanced-design');
const toolDir = path.join(claudeDir, 'advanced-design');
const history = path.join(toolDir, 'history.js');

fs.cpSync(path.join(__dirname, 'skill'), skillDir, { recursive: true });
const __home = os.homedir().split(path.sep).join('/');
(function fixHome(d) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name);
    if (e.isDirectory()) fixHome(p);
    else if (e.name.endsWith('.md')) fs.writeFileSync(p, fs.readFileSync(p, 'utf8').split('C:/Users/ladr0k').join(__home));
  }
})(skillDir);

fs.mkdirSync(toolDir, { recursive: true });
fs.copyFileSync(path.join(__dirname, 'history.js'), history);

const skillFile = path.join(skillDir, 'SKILL.md');
fs.writeFileSync(skillFile, fs.readFileSync(skillFile, 'utf8').split('__HISTORY__').join(history.replace(/\\/g, '/')));

// /advd: a short name for the same skill. It is hidden from the model, so it costs nothing until typed.
const aliasDir = path.join(claudeDir, 'skills', 'advd');
const skillPath = skillFile.split(path.sep).join('/');
const tick = String.fromCharCode(96);
fs.mkdirSync(aliasDir, { recursive: true });
fs.writeFileSync(
  path.join(aliasDir, 'SKILL.md'),
  [
    '---',
    'name: advd',
    'description: "Advanced Design"',
    'disable-model-invocation: true',
    '---',
    '',
    `!${tick}cat "${skillPath}"${tick}`,
    '',
    `If no skill text appears above, read ${skillPath} and follow it.`,
    '',
  ].join(String.fromCharCode(10))
);

console.log('Skill: ~/.claude/skills/advanced-design (also /advd)');
console.log(`History: ${history.replace(/\\/g, '/')}`);

// Kits: whole websites with a browser gate, AI-looking UI to designed, motion-graphics films. Nested in the skill, so
// they are not separate skills; SKILL.md routes to them.
const { execFileSync } = require('child_process');
const KITS = [
  { repo: 'Leonxlnx/taste-skill', from: 'skills/taste-skill', to: 'taste' },
  { repo: 'heydamir/unslop', from: 'skills/unslop', to: 'unslop' },
  { repo: 'Tejashmakwana/motionmaxxing', from: '.', to: 'motionmaxxing', skip: ['docs', '.git'] },
];
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'advd-kits-'));
for (const kit of KITS) {
  const src = path.join(tmp, kit.to);
  try {
    execFileSync('git', ['clone', '-q', '--depth', '1', `https://github.com/${kit.repo}`, src], { stdio: 'inherit' });
  } catch {
    console.log(`kit ${kit.to}: clone failed, skipped`);
    continue;
  }
  const dest = path.join(skillDir, 'kits', kit.to);
  fs.rmSync(dest, { recursive: true, force: true });
  const root = path.join(src, kit.from);
  fs.cpSync(root, dest, { recursive: true, filter: (p) => !(kit.skip || ['.git']).includes(path.relative(root, p).split(path.sep)[0]) });
  for (const lic of ['LICENSE', 'NOTICE']) if (fs.existsSync(path.join(src, lic))) fs.copyFileSync(path.join(src, lic), path.join(dest, lic));
  console.log(`kit ${kit.to}: ${dest.split(path.sep).join('/')}`);
}
fs.rmSync(tmp, { recursive: true, force: true });

// The renderer must find Chrome on Windows and load ES modules from file:// (film3d, textures): patch motionmaxxing's CDP helper.
const cdp = path.join(skillDir, 'kits', 'motionmaxxing', 'scripts', '_cdp.mjs');
if (fs.existsSync(cdp)) {
  let c = fs.readFileSync(cdp, 'utf8');
  if (!c.includes('Chrome/Application/chrome.exe')) c = c.replace("'/usr/bin/chromium-browser'];", `'/usr/bin/chromium-browser',
    'C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
    path.join(os.homedir(), 'AppData/Local/Google/Chrome/Application/chrome.exe'), path.join(os.homedir(), 'AppData/Local/Thorium/Application/thorium.exe')];`);
  if (!c.includes('--allow-file-access-from-files')) c = c.replace("'--disable-popup-blocking', ...args", "'--disable-popup-blocking', '--allow-file-access-from-files', ...args");
  fs.writeFileSync(cdp, c);
  console.log('motionmaxxing renderer: Windows Chrome + file:// modules');
}
