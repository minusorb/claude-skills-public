#!/usr/bin/env node
// Runs a Better Modelling script in Blender without a window and prints only the result line.
//   node run.js city --detail ultra --seed 7 --out out
//   node run.js path/to/script.py -- any args

const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawn } = require('child_process');

function findBlender() {
  const candidates = [];
  try {
    candidates.push(JSON.parse(fs.readFileSync(path.join(os.homedir(), '.claude', 'bettermodel', 'config.json'), 'utf8')).blender);
  } catch {}
  candidates.push(process.env.BLENDER);
  for (const root of ['C:/Program Files/Blender Foundation', 'C:/Program Files (x86)/Blender Foundation']) {
    if (!fs.existsSync(root)) continue;
    for (const dir of fs.readdirSync(root).sort().reverse()) candidates.push(path.join(root, dir, 'blender.exe'));
  }
  candidates.push('/Applications/Blender.app/Contents/MacOS/Blender', '/usr/bin/blender', '/snap/bin/blender');
  return candidates.find((file) => file && fs.existsSync(file)) || 'blender';
}

const [what, ...rest] = process.argv.slice(2);
const historyFile = path.join(os.homedir(), '.claude', 'bettermodel', 'history.jsonl');
if (what === 'history') {
  // What was made lately, so the next map gets a different seed, sky and season unless the user asks otherwise.
  const lines = fs.existsSync(historyFile) ? fs.readFileSync(historyFile, 'utf8').split('\n').filter(Boolean).slice(-8) : [];
  console.log(lines.length ? lines.map((line) => { const e = JSON.parse(line); return `${e.date} ${e.what} ${e.args}`; }).join('\n') : 'nothing made yet');
  process.exit(0);
}
if (!what) {
  console.error('usage: node run.js <preset|script.py> [args]');
  process.exit(1);
}
const script = fs.existsSync(what) ? path.resolve(what) : path.join(__dirname, `${what}.py`);
if (!fs.existsSync(script)) {
  console.error(`no such preset or script: ${what}`);
  process.exit(1);
}
const args = rest[0] === '--' ? rest.slice(1) : rest;
const kitDir = __dirname.split(path.sep).join('/');
const started = Date.now();
// Rendering would take every core and freeze the computer, so it gets half of them and a low priority.
const threads = Math.max(2, Math.floor(os.cpus().length / 2));
const child = spawn(
  findBlender(),
  ['-b', '--factory-startup', '-t', String(threads), '--python-exit-code', '1', '--python-expr', `import sys; sys.path.insert(0, "${kitDir}")`, '-P', script, '--', ...args],
  { stdio: ['ignore', 'pipe', 'pipe'] }
);
try {
  os.setPriority(child.pid, os.constants.priority.PRIORITY_BELOW_NORMAL);
} catch {}
let output = '';
child.stdout.on('data', (chunk) => (output += chunk));
child.stderr.on('data', (chunk) => (output += chunk));
child.on('error', (error) => {
  console.error(`could not start Blender: ${error.message}`);
  process.exit(1);
});
child.on('close', (status) => {
  const lines = output.split(/\r?\n/).filter(Boolean);
  const results = lines.filter((line) => /^[A-Z]{3,}\s.*=/.test(line));
  if (status !== 0) {
    console.error(lines.slice(-25).join('\n'));
    process.exit(status || 1);
  }
  try {
    fs.mkdirSync(path.dirname(historyFile), { recursive: true });
    fs.appendFileSync(historyFile, `${JSON.stringify({ date: new Date().toISOString().slice(0, 10), what, args: args.filter((arg, i) => arg !== '--out' && args[i - 1] !== '--out').join(' ') })}\n`);
  } catch {}
  console.log(results.join('\n') || 'done');
  console.log(`${((Date.now() - started) / 1000).toFixed(1)}s on ${threads} threads`);
});
