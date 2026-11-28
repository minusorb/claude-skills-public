#!/usr/bin/env node
// Advanced Design history: remembers the last designs so the next one is different.
//   node history.js recent [n]                                   print the last n designs (default 8)
//   node history.js add "<subject>" "<faces>" "<palette>" "<idea>"   record one

const fs = require('fs');
const os = require('os');
const path = require('path');

const FILE = path.join(os.homedir(), '.claude', 'advanced-design', 'history.jsonl');
const KEEP = 60;

function read() {
  if (!fs.existsSync(FILE)) return [];
  return fs
    .readFileSync(FILE, 'utf8')
    .split('\n')
    .filter(Boolean)
    .map((line) => {
      try {
        return JSON.parse(line);
      } catch {
        return null;
      }
    })
    .filter(Boolean);
}

const [command, ...args] = process.argv.slice(2);
if (command === 'recent') {
  const entries = read().slice(-(Number(args[0]) || 8));
  if (!entries.length) console.log('no designs recorded yet');
  for (const e of entries) console.log(`${e.date} | ${e.subject} | faces: ${e.faces} | palette: ${e.palette} | idea: ${e.idea}`);
} else if (command === 'add' && args.length >= 4) {
  const [subject, faces, palette, idea] = args;
  const entries = [...read(), { date: new Date().toISOString().slice(0, 10), subject, faces, palette, idea }].slice(-KEEP);
  fs.mkdirSync(path.dirname(FILE), { recursive: true });
  fs.writeFileSync(FILE, entries.map((e) => JSON.stringify(e)).join('\n') + '\n');
  console.log(`recorded (${entries.length} designs kept)`);
} else {
  console.error('usage: node history.js recent [n] | add "<subject>" "<faces>" "<palette>" "<idea>"');
  process.exit(1);
}
