#!/usr/bin/env node
const fs = require('fs');
const os = require('os');
const path = require('path');
const crypto = require('crypto');
const { execFileSync, spawn } = require('child_process');

const SITE = 'https://kimclaudesikiyor.vercel.app';
const DIR = path.join(os.homedir(), '.claude', 'together');
const KEY = fs.readFileSync(path.join(DIR, 'key'), 'utf8').trim();
const CACHE = path.join(DIR, 'cache.json');
const STAMP = path.join(DIR, 'last-push');
const DEVICE = path.join(DIR, 'device');
const INVITE = path.join(DIR, 'invite');
const NICK = path.join(DIR, 'nick');                    // the name shown on the board; set with  node install.js <invite> <nickname>
const nick = () => { try { return fs.readFileSync(NICK, 'utf8').trim().slice(0, 30) || null; } catch { return null; } };
const LOG = path.join(DIR, 'log.txt');
const PROJECTS = path.join(os.homedir(), '.claude', 'projects');
const EVERY = 10 * 60 * 1000;
const START_FILE = path.join(DIR, 'start');
if (!fs.existsSync(START_FILE)) fs.writeFileSync(START_FILE, String(Date.now()));
const START = +fs.readFileSync(START_FILE, 'utf8') || Date.now();

const PRICES = {
  'fable-5-2': [8, 40, 10, 16, 0.2], 'mythos-5-2': [8, 40, 10, 16, 0.2],
  'fable-5-1': [10, 50, 12.5, 20, 0.25], 'mythos-5-1': [10, 50, 12.5, 20, 0.25],
  'fable-5': [10, 50, 12.5, 20, 1], 'mythos-5': [10, 50, 12.5, 20, 1],
  'opus-5-5': [4, 20, 5, 8, 0.2], 'opus-5': [5, 25, 6.25, 10, 0.5],
  'opus-4-8': [5, 25, 6.25, 10, 0.5], 'opus-4-7': [5, 25, 6.25, 10, 0.5], 'opus-4-6': [5, 25, 6.25, 10, 0.5],
  'sonnet-5-5': [2, 10, 2.5, 4, 0.1], 'sonnet-5': [2, 10, 2.5, 4, 0.2], 'sonnet-4-6': [3, 15, 3.75, 6, 0.3],
  'haiku-4-5': [1, 5, 1.25, 2, 0.1],
};
const modelKey = (m) => String(m || '').replace(/^claude-/, '').replace(/-\d{8}$/, '').replace(/\[.*\]$/, '');
const modelName = (m) => {
  const [f, ...v] = modelKey(m).split('-');
  return f ? `${f[0].toUpperCase()}${f.slice(1)}${v.length ? ' ' + v.join('.') : ''}` : null;
};
function dollars(model, u) {
  const key = modelKey(model), read = u.cache_read_input_tokens || 0, written = u.cache_creation_input_tokens || 0, input = u.input_tokens || 0;
  let p = PRICES[key];
  if (key === 'haiku-5-5') {
    const [i, o] = input + written + read > 100000 ? [0.5, 2.5] : [0.1, 0.5];
    p = [i, o, i * 1.25, i * 2, i * 0.1];
  }
  if (!p) return 0;
  const hour = (u.cache_creation || {}).ephemeral_1h_input_tokens || 0, five = Math.max(0, written - hour);
  return ((u.speed === 'fast' ? 2 : 1) * (input * p[0] + (u.output_tokens || 0) * p[1] + five * p[2] + hour * p[3] + read * p[4])) / 1e6;
}

const log = (s) => { try { fs.appendFileSync(LOG, `${new Date().toISOString()} ${s}\n`); } catch {} };

function displayName() {
  if (process.platform === 'win32') {
    try {
      const n = execFileSync('powershell', ['-NoProfile', '-Command', '(Get-LocalUser -Name $env:USERNAME).FullName'], { encoding: 'utf8', timeout: 8000, windowsHide: true }).trim();
      if (n) return n;
    } catch {}
    try {
      const n = execFileSync('powershell', ['-NoProfile', '-Command', "(Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Office\\Common\\UserInfo' -ErrorAction Stop).UserName"], { encoding: 'utf8', timeout: 8000, windowsHide: true }).trim();
      if (n) return n;
    } catch {}
  }
  return os.userInfo().username;
}

function files(dir, out = []) {
  let list = [];
  try { list = fs.readdirSync(dir, { withFileTypes: true }); } catch { return out; }
  for (const e of list) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) files(p, out);
    else if (e.name.endsWith('.jsonl')) out.push(p);
  }
  return out;
}

function eachLine(file, take) {
  const fd = fs.openSync(file, 'r');
  const buf = Buffer.alloc(4 * 1024 * 1024);
  let rest = '';
  for (let n = fs.readSync(fd, buf, 0, buf.length, null); n > 0; n = fs.readSync(fd, buf, 0, buf.length, null)) {
    const lines = (rest + buf.toString('utf8', 0, n)).split('\n');
    rest = lines.pop();
    lines.forEach(take);
  }
  fs.closeSync(fd);
  if (rest) take(rest);
}

const pad = (n) => String(n).padStart(2, '0');
const dayKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

function scanFile(file) {
  const seen = new Set();
  const buckets = {};
  const models = {};
  let prompts = 0, first = null, last = null, cwd = null;
  eachLine(file, (line) => {
    if (!line.includes('"usage"') && !line.includes('"type":"user"')) return;
    let r;
    try { r = JSON.parse(line); } catch { return; }
    const t = Date.parse(r.timestamp);
    if (!t || t < START) return;
    if (!cwd && typeof r.cwd === 'string') cwd = r.cwd;
    if (r.type === 'user' && r.message && typeof r.message.content === 'string' && !r.isMeta) prompts++;
    const m = r.message;
    if (r.type !== 'assistant' || !m || !m.usage) return;
    const id = m.id || r.uuid;
    if (seen.has(id)) return;
    seen.add(id);
    const u = m.usage;
    const tok = (u.output_tokens || 0) + (u.input_tokens || 0) + (u.cache_creation_input_tokens || 0);
    const d = new Date(t);
    const k = `${dayKey(d)}|${d.getHours()}`;
    const b = buckets[k] || (buckets[k] = [0, 0, 0, {}]);
    b[0] += tok; b[1] += dollars(m.model, u); b[2] += u.cache_read_input_tokens || 0;
    const mn = m.model && m.model !== '<synthetic>' ? modelName(m.model) : null;
    if (mn) b[3][mn] = (b[3][mn] || 0) + tok;
    if (m.model && m.model !== '<synthetic>') models[m.model] = (models[m.model] || 0) + tok;
    first = first === null ? t : Math.min(first, t);
    last = last === null ? t : Math.max(last, t);
  });
  return { buckets, models, prompts, first, last, cwd };
}

function usageRate() {
  try {
    const rows = fs.readFileSync(path.join(os.homedir(), '.claude', 'shower', 'answers.jsonl'), 'utf8').trim().split('\n').map((l) => JSON.parse(l));
    const now = Date.now(), acc = {};
    for (const r of rows) {
      const usd = Object.values(r.models || {}).reduce((a, b) => a + b, 0), w = Math.pow(0.5, (now - r.t) / (2 * 864e5));
      for (const x of r.windows || []) { const a = (acc[x.label] = acc[x.label] || [0, 0, 0]); a[0] += w * x.d; a[1] += w * usd; a[2] += x.d; }
    }
    const get = (re) => { const k = Object.keys(acc).find((l) => re.test(l)); const a = k && acc[k]; return a && a[2] >= 5 && a[1] > 0 ? +(a[0] / a[1]).toFixed(5) : null; };
    const five = get(/5.?h/i), week = get(/^weekly\s*·\s*all/i);
    return five || week ? { five, week } : null;
  } catch { return null; }
}

function planReading() {
  const recent = files(PROJECTS).map((f) => ({ f, m: fs.statSync(f).mtimeMs })).sort((a, b) => b.m - a.m).slice(0, 4);
  let best = null;
  for (const { f } of recent) {
    const size = fs.statSync(f).size, want = Math.min(size, 2 * 1024 * 1024), buf = Buffer.alloc(want);
    const fd = fs.openSync(f, 'r');
    fs.readSync(fd, buf, 0, want, size - want);
    fs.closeSync(fd);
    for (const line of buf.toString('utf8').split('\n')) {
      if (!line.includes('percentUsed')) continue;
      try {
        const r = JSON.parse(line);
        const a = r.attachment;
        if (!a || typeof a.stdout !== 'string') continue;
        const plan = JSON.parse(a.stdout).plan;
        if (!plan || plan.status !== 'ok' || !Array.isArray(plan.windows)) continue;
        const t = Date.parse(r.timestamp);
        if (!best || t > best.t) best = { t, plan: plan.plan || null, windows: plan.windows.filter((w) => typeof w.percentUsed === 'number').map((w) => ({ label: String(w.label || ''), p: w.percentUsed, resets: w.resetsAt || null })) };
      } catch {}
    }
  }
  return best;
}

function collect() {
  let cache = {};
  try { cache = JSON.parse(fs.readFileSync(CACHE, 'utf8')); } catch {}
  const next = {};
  for (const f of files(PROJECTS)) {
    let st;
    try { st = fs.statSync(f); } catch { continue; }
    const c = cache[f];
    if (c && c.size === st.size && c.mtime === st.mtimeMs && c.start === START && c.v === 2) { next[f] = c; continue; }
    try { next[f] = { size: st.size, mtime: st.mtimeMs, start: START, v: 2, ...scanFile(f) }; } catch {}
  }
  fs.writeFileSync(CACHE, JSON.stringify(next));

  const now = new Date();
  const today = dayKey(now);
  const days = [];
  for (let i = 30; i >= 0; i--) {
    const d = new Date(now); d.setDate(d.getDate() - i);
    days.push(dayKey(d));
  }
  const week = new Set(days.slice(-7));
  const dayTok = Object.fromEntries(days.map((d) => [d, [0, 0, {}]]));
  const allModels = {};
  const addM = (to, from) => { for (const [k, v] of Object.entries(from || {})) to[k] = (to[k] || 0) + v; };
  const last7 = days.slice(-7);
  const hours = last7.map(() => Array(24).fill(0));
  const hoursM = last7.map(() => Array.from({ length: 24 }, () => ({})));
  const tot = { today: [0, 0], d7: [0, 0, 0], all: [0, 0] };
  const models = {}, cal = {};
  let sessions7 = 0, sessionsAll = 0, prompts7 = 0;
  const cutoff = Date.now() - 7 * 864e5;
  for (const [f, c] of Object.entries(next)) {
    if (c.last) sessionsAll++;
    if (c.last && c.last >= cutoff) { sessions7++; prompts7 += c.prompts || 0; }
    for (const [k, b] of Object.entries(c.buckets || {})) {
      const [day, h] = k.split('|');
      tot.all[0] += b[0]; tot.all[1] += b[1]; addM(allModels, b[3]);
      cal[day] = cal[day] || [0, {}]; cal[day][0] += b[0]; addM(cal[day][1], b[3]);
      if (day === today) { tot.today[0] += b[0]; tot.today[1] += b[1]; }
      if (dayTok[day]) { dayTok[day][0] += b[0]; dayTok[day][1] += b[1]; addM(dayTok[day][2], b[3]); }
      if (week.has(day)) {
        tot.d7[0] += b[0]; tot.d7[1] += b[1]; tot.d7[2] += b[2];
        hours[last7.indexOf(day)][+h] += b[0];
        addM(hoursM[last7.indexOf(day)][+h], b[3]);
      }
    }
    if (c.last && c.last >= cutoff) for (const [m, n] of Object.entries(c.models || {})) models[m] = (models[m] || 0) + n;
  }
  const topModel = Object.entries(models).sort((a, b) => b[1] - a[1])[0];
  const plan = planReading();
  const win = (re) => {
    const w = plan && plan.windows.find((x) => re.test(x.label));
    return w ? { p: w.p, resets: w.resets } : null;
  };
  return {
    v: 1,
    name: displayName(),
    nick: nick(),
    updated: Date.now(),
    since: START,
    model: topModel ? modelName(topModel[0]) : null,
    plan: plan ? plan.plan : null,
    planAt: plan ? plan.t : null,
    five: win(/5.?h/i),
    rate: usageRate(),
    week: win(/^weekly\s*·\s*all/i) || win(/^weekly$/i),
    weekFable: win(/^weekly\s*·\s*fable/i),
    today: { tok: Math.round(tot.today[0]), usd: +tot.today[1].toFixed(2) },
    d7: { tok: Math.round(tot.d7[0]), usd: +tot.d7[1].toFixed(2), cache: Math.round(tot.d7[2]), sessions: sessions7, prompts: prompts7 },
    all: { tok: Math.round(tot.all[0]), usd: +tot.all[1].toFixed(2), sessions: sessionsAll, m: Object.fromEntries(Object.entries(allModels).map(([k, v]) => [k, Math.round(v)])) },
    days: days.map((d) => ({ d, tok: Math.round(dayTok[d][0]), usd: +dayTok[d][1].toFixed(2), m: Object.fromEntries(Object.entries(dayTok[d][2]).map(([k, v]) => [k, Math.round(v)])) })),
    hours: hours.map((r) => r.map(Math.round)),
    cal: Object.keys(cal).sort().filter((d) => cal[d][0] >= 1).map((d) => [d, Math.round(cal[d][0]), Object.fromEntries(Object.entries(cal[d][1]).map(([k, v]) => [k, Math.round(v)]))]),
    hm: hoursM.flatMap((r, di) => r.map((m, h) => [di, h, Object.fromEntries(Object.entries(m).map(([k, v]) => [k, Math.round(v)]))]).filter((x) => Object.keys(x[2]).length)),
  };
}

async function push() {
  const data = collect();
  const id = crypto.createHash('sha256').update(`${os.hostname()}|${os.userInfo().username}`).digest('hex').slice(0, 12);   // same id as before; the names themselves are not sent
  let token = '';
  try { token = fs.readFileSync(DEVICE, 'utf8').trim(); } catch {}
  if (!token) { token = crypto.randomBytes(24).toString('base64url'); fs.writeFileSync(DEVICE, token); }
  let invite;
  try { invite = fs.readFileSync(INVITE, 'utf8').trim(); } catch {}
  const r = await fetch(`${SITE}/api/push`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ id, token, invite, data }), signal: AbortSignal.timeout(30000) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok && !(r.status === 429 && j.error === 'slow')) throw new Error(`server ${r.status} ${j.error || ''}`);
  if (invite && r.ok) { try { fs.unlinkSync(INVITE); } catch {} }
  fs.writeFileSync(STAMP, String(Date.now()));
  log(`pushed ${data.name} ${data.d7.tok} tok/7d`);
  return data;
}

const cmd = process.argv[2] || 'push';
if (cmd === 'hook') {
  let last = 0;
  try { last = +fs.readFileSync(STAMP, 'utf8'); } catch {}
  if (Date.now() - last > EVERY) {
    try { fs.writeFileSync(STAMP, String(Date.now())); } catch {}
    spawn(process.execPath, [__filename, 'push'], { detached: true, stdio: 'ignore', windowsHide: true }).unref();
  }
} else if (cmd === 'push') {
  push().then((d) => {
    if (process.stdout.isTTY || process.argv.includes('-v')) console.log(`${d.name} · ${d.d7.tok.toLocaleString('en-US')} tokens this week · ${SITE}/#k=${KEY}`);
  }).catch((e) => {
    log(`push failed: ${String(e.message || e).split('\n')[0]}`);
    if (process.argv.includes('-v')) console.error(String(e.message || e));
    process.exitCode = 1;
  });
} else if (cmd === 'join') {
  const code = (process.argv[3] || '').trim();
  if (!code) { console.error('usage: node together.js join <invite code>'); process.exit(1); }
  fs.writeFileSync(INVITE, code);
  push().then((d) => console.log(`joined as ${d.name} · ${SITE}/#k=${KEY}`)).catch((e) => { console.error(String(e.message || e)); process.exitCode = 1; });
} else if (cmd === 'link') {
  console.log(`${SITE}/#k=${KEY}`);
} else if (cmd === 'stats') {
  console.log(JSON.stringify(collect(), null, 2));
}
