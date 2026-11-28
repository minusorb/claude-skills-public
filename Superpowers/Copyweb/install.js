#!/usr/bin/env node
// Installs this skill for the current user:
//   - copies SKILL.md, the script and reanimate/ (animation + 3D measuring, MIT, run once with node reanimate/scripts/setup.cjs) to ~/.claude/skills/copyweb/ (paths in SKILL.md point at this user's home)
//   - installs the Python packages it needs when they are missing (playwright, opencv-python, numpy)
// Safe to run again. Needs Python 3 on PATH.

const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');

const NAME = 'copyweb';
const SCRIPT = 'copyweb.py';
const PACKAGES = [["playwright","playwright"],["opencv-python","cv2"],["numpy","numpy"]];                      // [pip name, import name]

const dir = path.join(os.homedir(), '.claude', 'skills', NAME);
const home = os.homedir().split(path.sep).join('/');
fs.mkdirSync(dir, { recursive: true });
fs.copyFileSync(path.join(__dirname, SCRIPT), path.join(dir, SCRIPT));
const skill = fs.readFileSync(path.join(__dirname, 'SKILL.md'), 'utf8').split('C:/Users/ladr0k').join(home);
fs.writeFileSync(path.join(dir, 'SKILL.md'), skill);
fs.cpSync(path.join(__dirname, 'reanimate'), path.join(dir, 'reanimate'), { recursive: true, filter: (f) => !f.includes('node_modules') });
const rean = path.join(dir, 'reanimate', 'REANIMATE.md');
fs.writeFileSync(rean, fs.readFileSync(rean, 'utf8').split('C:/Users/ladr0k').join(home));

const python = process.platform === 'win32' ? 'python' : 'python3';
const missing = PACKAGES.filter(([, mod]) => {
  try {
    execFileSync(python, ['-c', `import ${mod}`], { stdio: 'ignore' });
    return false;
  } catch {
    return true;
  }
}).map(([pkg]) => pkg);
if (missing.length) {
  console.log(`Installing: ${missing.join(' ')}`);
  execFileSync(python, ['-m', 'pip', 'install', '--user', '--quiet', ...missing], { stdio: 'inherit' });
}

console.log(`/${NAME}: ${dir.split(path.sep).join('/')}`);
