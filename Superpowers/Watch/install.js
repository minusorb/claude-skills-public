#!/usr/bin/env node
// Installs this skill for the current user:
//   - copies SKILL.md and the script to ~/.claude/skills/watch/ (paths in SKILL.md point at this user's home)
//   - installs the Python packages it needs when they are missing (yt-dlp, opencv-python, imageio-ffmpeg, numpy, faster-whisper)
// Safe to run again. Needs Python 3 on PATH.

const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');

const NAME = 'watch';
const SCRIPTS = ["watch.py", "listen.py"];
const PACKAGES = [["yt-dlp","yt_dlp"],["opencv-python","cv2"],["imageio-ffmpeg","imageio_ffmpeg"],["numpy","numpy"],["faster-whisper","faster_whisper"]];                      // [pip name, import name]

const dir = path.join(os.homedir(), '.claude', 'skills', NAME);
const home = os.homedir().split(path.sep).join('/');
fs.mkdirSync(dir, { recursive: true });
for (const s of SCRIPTS) fs.copyFileSync(path.join(__dirname, s), path.join(dir, s));
const skill = fs.readFileSync(path.join(__dirname, 'SKILL.md'), 'utf8').split('C:/Users/ladr0k').join(home);
fs.writeFileSync(path.join(dir, 'SKILL.md'), skill);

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
