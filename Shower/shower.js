#!/usr/bin/env node
// Shower: after every answer, show how long it took, the tokens it used and where the plan stands.
// Everything is read from records, nothing is estimated by a model:
//   time and tokens  - from this session's own transcript (exact)
//   plan percentages - from the limits Claude Code reports to its status line (account-wide)
// When a number cannot be read, the line says so instead of guessing.
//
//   node shower.js stop | prompt | statusline     (hooks)
//   node shower.js enable | disable | status

const fs = require('fs');
const os = require('os');
const path = require('path');

const DIR = path.join(os.homedir(), '.claude', 'shower');
const OFF = path.join(DIR, 'disabled');
const LIMITS = path.join(DIR, 'limits.json');
const TURNS = path.join(DIR, 'turns');
const FRESH_MS = 3 * 60 * 1000;                       // a plan reading older than this is not shown as current

const isOn = () => !fs.existsSync(OFF);
const num = (n) => Math.round(n).toLocaleString('en-US');
const pct = (n) => `${Math.round(n * 10) / 10}%`;

function stdin(then) {
  let raw = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', (chunk) => (raw += chunk));
  process.stdin.on('end', () => {
    let input = {};
    try {
      input = JSON.parse(raw);
    } catch {}
    then(input);
  });
}

function windowPercent(w) {
  if (!w || typeof w !== 'object') return null;
  for (const key of ['used_percentage', 'percent_used', 'percentUsed']) if (typeof w[key] === 'number') return w[key];
  if (typeof w.utilization === 'number') return w.utilization <= 1 ? w.utilization * 100 : w.utilization;
  return null;
}

function readLimits(maxAge) {
  try {
    const data = JSON.parse(fs.readFileSync(LIMITS, 'utf8'));
    return Date.now() - data.time <= maxAge ? data : null;
  } catch {
    return null;
  }
}

function span(ms) {
  const total = Math.max(0, Math.round(ms / 1000));
  const h = Math.floor(total / 3600), m = Math.floor((total % 3600) / 60), s = total % 60;
  return [h && `${h}h`, m && `${m}m`, (s || (!h && !m)) && `${s}s`].filter(Boolean).join(' ');
}

// Every line of a transcript, read in pieces so a large file never has to fit in memory at once.
function eachLine(file, take) {
  const fd = fs.openSync(file, 'r');
  const buffer = Buffer.alloc(4 * 1024 * 1024);
  let rest = '';
  for (let read = fs.readSync(fd, buffer, 0, buffer.length, null); read > 0; read = fs.readSync(fd, buffer, 0, buffer.length, null)) {
    const lines = (rest + buffer.toString('utf8', 0, read)).split('\n');
    rest = lines.pop();
    lines.forEach(take);
  }
  fs.closeSync(fd);
  if (rest) take(rest);
}

// API list prices, $ per million tokens: input, output, 5-minute cache write, 1-hour cache write, cache read.
// An estimate of what the same use would cost on the API; a subscription is not billed this way.
// Source: Anthropic pricing as of 2026-11 (claude-api skill). A model missing here is shown with "?".
const PRICES = {
  'fable-5-2': [8, 40, 10, 16, 0.2],
  'mythos-5-2': [8, 40, 10, 16, 0.2],
  'fable-5-1': [10, 50, 12.5, 20, 0.25],
  'mythos-5-1': [10, 50, 12.5, 20, 0.25],
  'fable-5': [10, 50, 12.5, 20, 1],
  'mythos-5': [10, 50, 12.5, 20, 1],
  'opus-5-6': [4, 20, 5, 8, 0.2],
  'opus-5-5': [4, 20, 5, 8, 0.2],
  'opus-5': [5, 25, 6.25, 10, 0.5],
  'opus-4-8': [5, 25, 6.25, 10, 0.5],
  'opus-4-7': [5, 25, 6.25, 10, 0.5],
  'opus-4-6': [5, 25, 6.25, 10, 0.5],
  'sonnet-5-6': [2, 10, 2.5, 4, 0.1],
  'sonnet-5-5': [2, 10, 2.5, 4, 0.1],
  'sonnet-5': [2, 10, 2.5, 4, 0.2],
  'sonnet-4-6': [3, 15, 3.75, 6, 0.3],
  'haiku-4-5': [1, 5, 1.25, 2, 0.1],
};

// "claude-opus-4-5-20251101" -> "opus-4-5"
const modelKey = (model) => String(model || '').replace(/^claude-/, '').replace(/-\d{8}$/, '').replace(/\[.*\]$/, '');
// "opus-5-5" -> "Opus 5.5"
const modelName = (model) => {
  const [family, ...version] = modelKey(model).split('-');
  return family ? `${family[0].toUpperCase()}${family.slice(1)}${version.length ? ' ' + version.join('.') : ''}` : '?';
};

function dollars(model, usage) {
  const key = modelKey(model), read = usage.cache_read_input_tokens || 0, written = usage.cache_creation_input_tokens || 0, input = usage.input_tokens || 0;
  let p = PRICES[key];
  if (key === 'haiku-5-5') {                          // two rate cards, picked by prompt length
    const [i, o] = input + written + read > 100000 ? [0.5, 2.5] : [0.1, 0.5];
    p = [i, o, i * 1.25, i * 2, i * 0.1];
  }
  if (!p) return null;
  const split = usage.cache_creation || {};
  const hour = split.ephemeral_1h_input_tokens || 0, five = Math.max(0, written - hour);
  const speed = usage.speed === 'fast' ? 2 : 1;       // fast mode costs twice the standard rate
  return (speed * (input * p[0] + (usage.output_tokens || 0) * p[1] + five * p[2] + hour * p[3] + read * p[4])) / 1e6;
}

// What the weekly meter takes for an answer, in percent of an Ultra week. Measured on this account: the four weights below
// explain 166 steps of the real meter, and weights fitted on two earlier limit periods foretold the third within 2 points.
// The board (kimclaudesikiyor) uses the same table. Holiday use counts half until the end of PROMO.
const METER = { input: 0.26, output: 1.3, write: 0.26, read: 0.0046 };
const HEAVY = [[/^(Fable|Mythos) 5\.2/, 2.9], [/^(Fable|Mythos)/, 4.5], [/^Opus 5\.[56]/, 1], [/^Opus/, 1.25], [/^Sonnet 5/, 0.6], [/^Sonnet/, 1], [/^Haiku 5/, 0.05], [/^Haiku/, 0.45]];
const PROMO = [Date.parse('2026-12-22T00:00:00Z'), Date.parse('2027-01-04T00:00:00Z')];
const FABLE_CAP = 2;
function weekly(model, usage, time) {
  const heavy = (HEAVY.find(([name]) => name.test(modelName(model))) || [0, 0])[1], of = (v, w) => (v || 0) * w;
  const weight = of(usage.input_tokens, METER.input) + of(usage.output_tokens, METER.output) + of(usage.cache_creation_input_tokens, METER.write) + of(usage.cache_read_input_tokens, METER.read);
  return (heavy * weight * (time >= PROMO[0] && time < PROMO[1] ? 0.5 : 1)) / 1e6;
}
const isWeekly = (label, plan) => /^weekly/i.test(label) && /ultra/i.test(plan || '');
const share = (label, calls) => calls.reduce((n, c) => n + (counts(label, c.model) ? c.week * (scopeOf(label) ? FABLE_CAP : 1) : 0), 0);

const blank = () => ({ output: 0, fresh: 0, cached: 0, calls: 0, cost: 0, unpriced: false, models: new Map(), last: null });
const amounts = (u) => [u.output_tokens || 0, (u.input_tokens || 0) + (u.cache_creation_input_tokens || 0), u.cache_read_input_tokens || 0];
function tally(sum, name, cost, [output, fresh, cached]) {
  sum.output += output;
  sum.fresh += fresh;
  sum.cached += cached;
  sum.calls += 1;
  if (!output && !fresh && !cached) return;            // e.g. the "<synthetic>" rows Claude Code writes itself
  const seen = sum.models.get(name) || { cost: 0, unpriced: false };
  if (cost === null) sum.unpriced = seen.unpriced = true;
  else sum.cost += cost, seen.cost += cost;
  sum.models.set(name, seen);
  sum.last = name;
}
const add = (sum, usage, model) => tally(sum, modelName(model), dollars(model, usage), amounts(usage));

const money = (n, unpriced) => unpriced && !n ? '$?' : `~$${n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${unpriced ? '+?' : ''}`;

// One pass over the whole chat, subagents included.
//   turn  - from the user's latest message to the end
//   total - everything this chat has used so far, also in the files it went on from: a rewind, a resume or a cleared
//           chat starts a new file, whose "derived-from" rows name the older ones
// Each API response is counted once (a response is written in several pieces with the same usage).
const DERIVED = '{"type":"derived-from"';
function olderFiles(file, ids) {
  const here = path.dirname(file), root = path.dirname(here);
  const at = (dir, id) => { const f = path.join(dir, `${id}.jsonl`); return fs.existsSync(f) ? f : null; };
  return [...ids].flatMap((id) => at(here, id) || fs.readdirSync(root).map((d) => at(path.join(root, d), id)).find(Boolean) || []);
}
const agentFiles = (file) => under(path.join(path.dirname(file), path.basename(file, '.jsonl'), 'subagents'));

function scan(file) {
  const main = new Map();                              // response id -> { usage, at: row number of its first piece }
  const readings = [];                                 // plan readings the get_usage hook left in the transcript
  let row = 0, from = -1, started = NaN, first = NaN;
  let effort = '';                                      // how hard the model thinks, as Claude Code notes it with each answer
  const prompts = [], older = new Set();                // when each message of the chat was sent; the chats it went on from
  eachLine(file, (line) => {
    row += 1;
    if (line.startsWith(DERIVED)) {
      try {
        for (const s of JSON.parse(line).sessions) if (/^[0-9a-f-]{36}$/.test(s.id) && s.id !== path.basename(file, '.jsonl')) older.add(s.id);
      } catch {}
      return;
    }
    const usageRow = line.includes('"usage"'), promptRow = line.includes('"promptId"'), planRow = line.includes('percentUsed');
    if (!usageRow && !promptRow && !planRow) return;
    let r;
    try {
      r = JSON.parse(line);
    } catch {
      return;
    }
    const reading = planRow && planReading(r);
    if (reading) return readings.push(reading);
    const content = r.message && r.message.content;
    const typed = typeof content === 'string' || (Array.isArray(content) && content.some((part) => part.type === 'text') && !content.some((part) => part.type === 'tool_result'));
    if (r.type === 'user' && !r.isMeta && r.promptId && typed) {
      from = row;
      started = Date.parse(r.timestamp);
      if (Number.isNaN(first)) first = started;
      prompts.push(started);
      return;
    }
    const usage = r.type === 'assistant' && !r.isSidechain && r.message && r.message.usage;
    if (!usage) return;
    if (typeof r.effort === 'string') effort = r.effort;
    const id = r.message.id || r.uuid, seen = main.get(id);
    main.set(id, { usage, model: r.message.model, at: seen ? seen.at : row, time: seen ? seen.time : Date.parse(r.timestamp) });
  });
  if (from < 0) return null;
  const turn = blank(), total = blank(), calls = [];      // calls: when each response came and what it cost, for the plan shares
  const note = (usage, model, time) => {
    const cost = dollars(model, usage);
    if (cost) calls.push({ time, model: modelName(model), cost, week: weekly(model, usage, time) });
  };
  for (const { usage, model, at, time } of main.values()) {
    add(total, usage, model);
    note(usage, model, time);
    if (at > from) add(turn, usage, model);
  }
  // What agents used after the last answer had ended and before this message: no answer line ever showed it.
  const rested = [...main.values()].reduce((end, { time }) => (time < started ? Math.max(end, time) : end), 0), between = blank();
  // Subagents write their own transcripts next to the chat: <chat>/subagents/agent-*.jsonl, workflows one level deeper
  // Their files can be gigabytes: only what was added since the last answer is read, the rest comes from the cache.
  const cache = openCache(), once = new Set(main.keys());
  for (const agent of agentFiles(file)) {
    for (const [id, [time, name, cost, week, ...used]] of cache.get(agent, fs.statSync(agent), true).calls) {
      once.add(id);
      tally(total, name, cost, used);
      if (cost) calls.push({ time, model: name, cost, week });
      if (time >= started) tally(turn, name, cost, used);
      else if (rested && time > rested) tally(between, name, cost, used);
    }
  }
  const before = [];                                    // the same for the older files; an answer copied into this one counts once
  for (const old of olderFiles(file, older)) {
    for (const part of [old, ...agentFiles(old)]) {
      for (const [id, [time, name, cost, week, ...used]] of cache.get(part, fs.statSync(part), part !== old).calls) {
        if (once.has(id)) continue;
        once.add(id);
        tally(total, name, cost, used);
        if (cost) before.push({ time, model: name, cost, week });
      }
    }
  }
  cache.save(true);
  return { effort, started, first, prompts, turn, between, total, readings, calls, whole: calls.concat(before) };
}

// Plan limits. The desktop app gives a script no way to ask for them, but an "mcp_tool" hook can call the app's own
// get_usage tool, and Claude Code writes that answer into the transcript, where this script reads it back.
// These are the account's numbers, so use from other chats and other devices is in them too.
const under = (folder) => {
  try {
    return fs.readdirSync(folder, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? under(path.join(folder, e.name)) : e.name.endsWith('.jsonl') ? [path.join(folder, e.name)] : []));
  } catch {
    return [];
  }
};
function planReading(r) {
  const a = r.type === 'attachment' && r.attachment;
  if (!a || a.type !== 'hook_success' || typeof a.stdout !== 'string' || !a.stdout.includes('percentUsed')) return null;
  try {
    const plan = JSON.parse(a.stdout).plan;
    if (!plan || plan.status !== 'ok' || !Array.isArray(plan.windows)) return null;
    const windows = plan.windows.filter((w) => typeof w.percentUsed === 'number').map((w) => ({ label: String(w.label || ''), percent: w.percentUsed, resets: w.resetsAt || null }));
    return windows.length ? { time: Date.parse(r.timestamp), event: a.hookEvent || null, plan: plan.plan, windows } : null;
  } catch {
    return null;
  }
}

// The readings in the last part of the transcript, for the one the Stop hook is writing while this script runs.
function tailReadings(file) {
  const size = fs.statSync(file).size, want = Math.min(size, 1024 * 1024), buffer = Buffer.alloc(want);
  const fd = fs.openSync(file, 'r');
  fs.readSync(fd, buffer, 0, want, size - want);
  fs.closeSync(fd);
  const found = [];
  for (const line of buffer.toString('utf8').split('\n')) {
    if (!line.includes('percentUsed')) continue;
    try {
      const reading = planReading(JSON.parse(line));
      if (reading) found.push(reading);
    } catch {}
  }
  return found;
}

const pause = (ms) => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);

// "5-hour limit" -> "5h", "Weekly · all models" -> "Week", "Weekly · Fable" -> "Week Fable"
function windowName(label) {
  if (/5.?h/i.test(label)) return '5-hour';
  const weekly = /^weekly\s*·\s*(.+)$/i.exec(label);
  if (weekly) return /^all models$/i.test(weekly[1].trim()) ? 'Weekly' : `Weekly ${weekly[1].trim()}`;
  return label;
}

// ---- How much of the plan this chat used ----
// No server reports usage per chat, and the plan meters move with every device on the account. So Shower measures
// the meters only while this chat is answering: a reading at the start of each answer (its first tool call, through
// a PreToolUse hook) and one when it ends (Stop hook), both from the app's get_usage tool, both written into this transcript.
// What other devices use between answers is left out; only use running at the very same time can slip in.
//   Total - the sum of the meters' change over every answer of this chat
// The app gives whole percents, so an answer that did not move a meter shows "<%1". Answers that could not be
// measured (sent long after the previous reading with no tool call, or from before these hooks) are left out.
const sameWindow = (a, b) => !a.resets || !b.resets || Math.abs(Date.parse(a.resets) - Date.parse(b.resets)) < 10 * 60 * 1000;

// One answer's change on one meter, or null when it cannot be measured.
function answerChange(start, end, label) {
  const was = start && start.windows.find((w) => w.label === label), now = end && end.windows.find((w) => w.label === label);
  if (!was || !now) return null;
  if (!sameWindow(was, now)) return { n: now.percent, full: false };         // the window restarted at 0 during the answer
  return { n: Math.max(0, now.percent - was.percent), full: was.percent >= 100 };
}

// Finer than whole percents: every measured answer (from any chat on this computer) is kept in answers.jsonl with
// what it cost per model and how far each meter moved during it. Measured only inside answers, so what other devices
// use between answers is not in it. From those, Shower fits how many percent one dollar of each model moves each
// meter (non-negative least squares; one rate for all models when the data cannot tell them apart). Once a meter
// has moved enough in that record, "Total" becomes that rate times this chat's own dollars ("≈%1,4"), which also
// covers answers that could not be measured themselves. Until then it is the measured whole-percent sum.
const ANSWERS = path.join(DIR, 'answers.jsonl');
const LEARN_POINTS = 5;                                 // percent a meter must have moved in the record before its rate is used

function readAnswers() {
  try {
    return fs.readFileSync(ANSWERS, 'utf8').split('\n').filter(Boolean).map((l) => {
      try {
        return JSON.parse(l);
      } catch {
        return null;
      }
    }).filter(Boolean);
  } catch {
    return [];
  }
}

function keepAnswers(records) {
  if (!records.length) return;
  try {
    fs.mkdirSync(DIR, { recursive: true });
    if (fs.existsSync(ANSWERS) && fs.statSync(ANSWERS).size > 2 * 1024 * 1024) {   // keep the newest part
      const rest = readAnswers().slice(-5000);
      fs.writeFileSync(ANSWERS, rest.map((r) => JSON.stringify(r)).join('\n') + '\n');
    }
    fs.appendFileSync(ANSWERS, records.map((r) => JSON.stringify(r)).join('\n') + '\n');
  } catch {}
}

const scopeOf = (label) => {                            // "Weekly · Fable" counts Fable only
  const m = /^weekly\s*·\s*(.+)$/i.exec(label);
  return m && !/^all models$/i.test(m[1].trim()) ? m[1].trim().toLowerCase() : null;
};
const counts = (label, model) => {
  const only = scopeOf(label);
  return !only || model.toLowerCase().startsWith(only);
};

// Percent per dollar for one meter, per model where the record tells them apart.
function learnRate(records, label) {
  const rows = [];
  for (const r of records) {
    const w = r.windows.find((x) => x.label === label);
    if (!w) continue;
    const by = {};
    for (const [m, c] of Object.entries(r.models)) if (counts(label, m) && c > 0) by[m] = c;
    // newer answers count more: plans and prices change, so a week-old rate is a weak guide (half-life 2 days)
    const weight = Math.pow(0.5, Math.max(0, Date.now() - (r.t || 0)) / (2 * 24 * 3600 * 1000));
    for (const m of Object.keys(by)) by[m] *= weight;
    if (Object.keys(by).length) rows.push({ dp: w.d * weight, by });
  }
  const raw = records.reduce((n, r) => n + ((r.windows.find((x) => x.label === label) || {}).d || 0), 0);
  const moved = rows.reduce((n, r) => n + r.dp, 0), spent = rows.reduce((n, r) => n + Object.values(r.by).reduce((x, y) => x + y, 0), 0);
  if (raw < LEARN_POINTS || moved <= 0 || spent <= 0) return null;
  const pooled = moved / spent, rate = {};
  const models = [...new Set(rows.flatMap((r) => Object.keys(r.by)))];
  const each = Object.fromEntries(models.map((m) => [m, rows.reduce((n, r) => n + (r.by[m] || 0), 0)]));
  if (models.length > 1 && models.every((m) => each[m] >= 2)) {
    for (const m of models) rate[m] = pooled;
    for (let pass = 0; pass < 300; pass++) {
      for (const m of models) {
        let top = 0, bottom = 0;
        for (const r of rows) {
          const x = r.by[m] || 0;
          if (!x) continue;
          const rest = models.reduce((n, k) => n + (k === m ? 0 : rate[k] * (r.by[k] || 0)), 0);
          top += x * (r.dp - rest);
          bottom += x * x;
        }
        rate[m] = bottom ? Math.max(0, top / bottom) : pooled;
      }
    }
    // whole-percent readings are noisy: keep the per-model rates only when they explain the data clearly better
    const miss = (f) => rows.reduce((n, r) => n + (r.dp - Object.entries(r.by).reduce((x, [m, c]) => x + c * f(m), 0)) ** 2, 0);
    if (miss((m) => rate[m]) > 0.7 * miss(() => pooled)) for (const m of models) delete rate[m];
  }
  return (model) => (rate[model] !== undefined ? rate[model] : pooled);
}

const LEAST = 0.01;
const about = (n) => (n > 0 && n < LEAST ? `<${LEAST}%` : `≈${decimal(n)}`);
const decimal = (n) => `${n.toLocaleString('en-US', { maximumFractionDigits: n >= 10 ? 0 : n >= 1 ? 1 : 2 })}%`;

function planLines(chat, file, begun) {
  let end = chat.readings.filter((x) => x.time >= begun - 3000).pop();
  for (let waited = 0; !end && waited < 6000; waited += 250) {   // the Stop hook's reading may still be on its way
    pause(250);
    try {
      end = tailReadings(file).filter((x) => x.time >= begun - 3000).pop();
    } catch {}
  }
  // no fresh reading (the app's usage reader can answer "unavailable" for a minute): estimate from the chat's last
  // good one rather than dropping the lines; this answer is then simply not measured
  if (!end) end = chat.readings.filter((x) => x.windows && x.windows.length).pop();
  if (!end) return [];
  const readings = chat.readings.filter((r) => r.time !== end.time).concat([{ ...end, event: 'Stop' }]).sort((a, b) => a.time - b.time);
  // each answer: from its message to the next one, with what it cost per model
  const answers = chat.prompts.map((from, i) => {
    const to = i + 1 < chat.prompts.length ? chat.prompts[i + 1] : Infinity;
    const inside = readings.filter((r) => r.time >= from - 60 * 1000 && r.time < to);
    // where the answer starts: the previous answer's end reading if the message came within 5 minutes of it (a longer
    // gap would count what others used meanwhile), else the reading at the answer's first tool call (the app allows
    // no usage call when a message is sent, so that is the earliest one inside an answer)
    let start = readings.filter((r) => r.time < from && from - r.time <= 5 * 60 * 1000).pop();
    if (!start) start = inside.find((r) => r.event !== 'Stop' && r.time >= from);
    const stop = inside.filter((r) => r.event === 'Stop' && r.time >= from).pop();
    const by = {};
    for (const c of chat.calls) if (c.time >= from && c.time < to) by[c.model] = (by[c.model] || 0) + c.cost;
    return { from, start, stop, by, models: Object.keys(by) };
  }).filter((a) => a.models.length);

  // Add this chat's measured answers to the shared record (each once, keyed by its end reading).
  const known = new Set(readAnswers().map((r) => r.t));
  const fresh = [];
  for (const a of answers) {
    if (!a.start || !a.stop || known.has(a.stop.time)) continue;
    const windows = [];
    for (const w of a.stop.windows) {
      const c = answerChange(a.start, a.stop, w.label);
      if (c && !c.full) windows.push({ label: w.label, d: c.n });
    }
    if (windows.length) fresh.push({ t: a.stop.time, models: Object.fromEntries(Object.entries(a.by).map(([m, c]) => [m, Math.round(c * 1e4) / 1e4])), windows });
  }
  keepAnswers(fresh);
  const records = readAnswers();

  const lastFrom = chat.prompts.length ? chat.prompts[chat.prompts.length - 1] : 0;
  const costBy = (since) => {
    const by = {};
    for (const c of since ? chat.calls : chat.whole) if (c.time >= since) by[c.model] = (by[c.model] || 0) + c.cost;
    return by;
  };
  const chatBy = costBy(0), answerBy = costBy(lastFrom);
  // a limit of one model family is told only in a chat that used it
  const used = (w) => !scopeOf(w.label) || chat.whole.some((c) => counts(w.label, c.model));
  const lines = end.windows.filter(used).map((w) => {
    const label = /5.?h/i.test(w.label) ? '5-hour limit' : w.label;
    if (isWeekly(w.label, end.plan)) return `${label}: ${exactWeek(w)}this answer ${about(share(w.label, chat.calls.filter((c) => c.time >= lastFrom)))} · this chat ${about(share(w.label, chat.whole))}`;
    const rate = learnRate(records, w.label);
    if (rate) {
      const est = (by) => Object.entries(by).reduce((n, [m, c]) => n + (counts(w.label, m) ? rate(m) * c : 0), 0);
      return `${label}: this answer ≈${decimal(est(answerBy))} · this chat ≈${decimal(est(chatBy))}`;
    }
    const moved = (a) => {
      const c = a.start && a.stop ? answerChange(a.start, a.stop, w.label) : null;
      return c && !c.full ? c.n : 0;
    };
    const last = answers.find((a) => a.from === lastFrom);
    return `${label}: this answer ${last ? moved(last) : 0}% · this chat ${answers.reduce((n, a) => n + moved(a), 0)}%`;
  });
  chat.planName = end.plan || null;                    // shown on the bottom line
  return lines;
}

// The weekly meter with the board's decimals (everybody on the account counted), when the board's client is here and fresh.
const BOARD_FRESH = 30 * 6e4;
function boardWeek(w) {
  if (!/all models/i.test(w.label)) return null;
  try {
    const b = JSON.parse(fs.readFileSync(path.join(DIR, '..', 'together', 'week.json'), 'utf8'));
    return Date.now() - b.t < BOARD_FRESH && Math.abs(Date.parse(b.resets) - Date.parse(w.resets)) < 36e5 && b.d >= w.percent ? b.d : null;
  } catch { return null; }
}
const exactWeek = (w) => { const d = boardWeek(w); return d === null ? '' : `${d.toFixed(2)}% used · `; };

// "1,2M cache" style: what was re-read from the prompt cache, kept apart because it is cheap but not free.
function short(n) {
  if (n >= 1e6) return `${Math.round(n / 1e5) / 10}M`;
  if (n >= 1e3) return `${Math.round(n / 1e3)}k`;
  return String(n);
}

function onStop(input) {
  // stop_hook_active: Claude is finishing the short reply this hook asked for; let it end.
  if (!isOn() || input.stop_hook_active || !input.transcript_path || !fs.existsSync(input.transcript_path)) return;
  const begun = Date.now();
  let chat = null;
  for (let waited = 0; waited <= 5000; waited += 250) {  // a short answer may reach the file after this hook starts
    try {
      chat = scan(input.transcript_path);
    } catch {}
    if (chat && chat.turn.calls) break;
    pause(250);
  }
  if (!chat || !chat.turn.calls) return;
  const { turn, total } = chat;
  // One short line. Token = output + new input (incl. cache writes); the cache re-reads follow in brackets.
  let line = `This answer: ${span(Date.now() - chat.started)} · ${num(turn.output + turn.fresh)} tokens (+${short(turn.cached)} cache) · ${money(turn.cost, turn.unpriced)}`;
  if (chat.between.calls) line += `\nAgents since the last answer: ${num(chat.between.output + chat.between.fresh)} tokens (+${short(chat.between.cached)} cache) · ${money(chat.between.cost, chat.between.unpriced)} · together ${money(turn.cost + chat.between.cost, turn.unpriced || chat.between.unpriced)}`;
  line += `\nThis chat: ${num(total.output + total.fresh)} tokens (+${short(total.cached)} cache) · ${money(total.cost, total.unpriced)}`;
  let plan = null;
  try {
    plan = planLines(chat, input.transcript_path, begun).join('\n') || null;
  } catch {}
  if (!plan) {                                         // a terminal session: Claude Code hands the limits to the status line
    const now = readLimits(FRESH_MS);
    if (now && (now.five !== null || now.week !== null)) {
      const parts = [];
      if (now.five !== null) parts.push(`5-hour: account ${pct(now.five)}`);
      if (now.week !== null) parts.push(`Weekly: account ${pct(now.week)}`);
      plan = parts.join('\n');
    }
  }
  if (plan) line += `\n${plan}`;
  // Bottom line: the model that answered, then what each model in this chat has cost.
  const each = [...total.models].map(([name, m]) => `${name} ${money(m.cost, m.unpriced)}`).join(' · ');
  line += `\nModel: ${turn.last || '?'}${chat.effort ? ` ${chat.effort}` : ''}${total.models.size > 1 ? ` (${each})` : ''}`;
  if (chat.planName) line += `\nPlan: ${chat.planName}`;
  // A hook cannot edit the answer, so it asks Claude to end the chat with the line (one tiny extra reply).
  // With the "notice" flag file it shows as an app notice instead. A systemMessage is not saved in the chat file,
  // so it is gone after the app restarts; stopReason (continue: false) is saved in the stop_hook_summary row.
  // Both: stopReason is saved with the chat, systemMessage is the live notice the app draws even when the answer
  // ends with a next-step box (there the stopReason row was not shown).
  // With open items in this chat's ledger the ledger decides whether the chat may stop: "continue: false" would overrule it.
  let open = 0;
  try {
    open = require('../minuspowers/ledger.js').openCount(input.session_id);
  } catch {}
  if (open) return process.stdout.write(JSON.stringify({ systemMessage: line }));
  if (fs.existsSync(path.join(DIR, 'notice'))) return process.stdout.write(JSON.stringify({ continue: false, stopReason: line, systemMessage: line }));
  process.stdout.write(JSON.stringify({
    decision: 'block',
    reason: `Shower: reply with only this line, nothing else:\n${line}`,
    suppressOutput: true,
  }));
}

function onPrompt(input) {                             // remember where the plan stood when the turn began; prints nothing
  if (!isOn() || !input.session_id) return;
  try {
    fs.mkdirSync(TURNS, { recursive: true });
    fs.writeFileSync(path.join(TURNS, `${input.session_id}.json`), JSON.stringify({ start: Date.now(), limits: readLimits(FRESH_MS) }));
    for (const name of fs.readdirSync(TURNS)) {
      const file = path.join(TURNS, name);
      if (Date.now() - fs.statSync(file).mtimeMs > 7 * 24 * 3600 * 1000) fs.rmSync(file, { force: true });
    }
  } catch {}
}

function onStatusLine(input) {                         // Claude Code hands the plan limits to its status line: keep the latest
  const source = input.rate_limits && (input.rate_limits.limits || input.rate_limits);
  if (!source) return;
  const five = windowPercent(source.five_hour), week = windowPercent(source.seven_day);
  try {
    fs.mkdirSync(DIR, { recursive: true });
    fs.writeFileSync(LIMITS, JSON.stringify({ time: Date.now(), five, week }));
  } catch {}
  const parts = [];
  if (five !== null) parts.push(`5 sa ${pct(five)}`);
  if (week !== null) parts.push(`hafta ${pct(week)}`);
  process.stdout.write(parts.join(' · '));
}

// ---- Reading for "now" ----
// It needs only the plan readings and the priced calls of each transcript. Two things keep that quick: rows are found
// by searching the raw bytes, so only the few that matter are decoded and parsed; and what was found is kept in
// data/now-cache.json, so a later run reads only what was appended since. Deleting that file is always safe.
const NOW_CACHE = path.join(__dirname, 'data', 'now-cache.json');
const EDGE = 256;                                       // bytes compared at both ends to see that a file only grew
const USAGE = Buffer.from('"usage"'), PROMPT = Buffer.from('"promptId"'), PLAN = Buffer.from('percentUsed');

// Calls take(line) for each row between two byte offsets that contains one of the needles (needles() may shrink on the
// way). Returns the offset after the last complete row; an unfinished last row goes to last(line).
function readRows(fd, from, size, needles, take, last) {
  let buffer = Buffer.allocUnsafe(1024 * 1024), held = 0, at = from;
  while (at < size) {
    if (held === buffer.length) buffer = Buffer.concat([buffer], buffer.length * 2);     // a row longer than the buffer
    const read = fs.readSync(fd, buffer, held, Math.min(buffer.length - held, size - at), at);
    if (!read) break;
    at += read;
    const filled = held + read, newline = buffer.subarray(held, filled).lastIndexOf(10);
    if (newline < 0) {
      held = filled;
      continue;
    }
    const end = held + newline + 1, rows = buffer.subarray(0, end), next = new Map();
    for (let pos = 0; pos < end;) {
      let hit = end;
      for (const needle of needles()) {
        let found = next.get(needle);
        if (found === undefined || found < pos) {
          found = rows.indexOf(needle, pos);
          if (found < 0) found = end;
          next.set(needle, found);
        }
        if (found < hit) hit = found;
      }
      if (hit === end) break;
      const start = rows.lastIndexOf(10, hit) + 1, stop = rows.indexOf(10, hit);
      take(rows.toString('utf8', start, stop));
      pos = stop + 1;
    }
    buffer.copy(buffer, 0, end, filled);
    held = filled - end;
  }
  if (held) last(buffer.toString('utf8', 0, held));
  return at - held;
}

// One row of a transcript, by the same rules as scan(). found: { prompt, readings, calls: id -> [time, model, cost] }
function takeRow(found, line, agent) {
  let r;
  try {
    r = JSON.parse(line);
  } catch {
    return;
  }
  if (!agent) {
    const reading = line.includes('percentUsed') && planReading(r);
    if (reading) {
      found.readings.push(reading);
      return;
    }
    if (!found.prompt && r.type === 'user' && !r.isMeta && r.promptId) {
      const content = r.message && r.message.content;
      found.prompt = typeof content === 'string' || (Array.isArray(content) && content.some((part) => part.type === 'text') && !content.some((part) => part.type === 'tool_result'));
    }
  }
  const usage = r.type === 'assistant' && (agent || !r.isSidechain) && r.message && r.message.usage;
  if (!usage) return;
  const id = String(r.message.id || r.uuid), seen = !agent && found.calls.get(id);
  const time = seen ? seen[0] : Date.parse(r.timestamp);
  found.calls.set(id, [time, modelName(r.message.model), dollars(r.message.model, usage), weekly(r.message.model, usage, time), ...amounts(usage)]);
}

function openCache() {
  const key = `1 ${JSON.stringify(PRICES)} ${JSON.stringify([METER, HEAVY.map(String), PROMO])} ${[modelKey, modelName, dollars, weekly, amounts, planReading, readRows, takeRow]}`;   // other prices or rules: start over
  let files = {};
  try {
    const saved = JSON.parse(fs.readFileSync(NOW_CACHE, 'utf8'));
    if (saved.key === key) files = saved.files;
  } catch {}
  const kept = {};
  let changed = false;
  return {
    // { prompt, readings, calls: [[id, [time, model, cost]], ...] } of one transcript
    get(file, stat, agent) {
      const old = files[file];
      if (old && old.size === stat.size && old.mtime === stat.mtimeMs) return kept[file] = old;
      changed = true;
      const fd = fs.openSync(file, 'r');
      try {
        const edge = (at) => {                          // the bytes just before an offset
          const bytes = Buffer.alloc(EDGE), want = Math.min(EDGE, at);
          return bytes.toString('base64', 0, fs.readSync(fd, bytes, 0, want, at - want));
        };
        const grew = old && old.end && stat.size > old.size && old.head === edge(Math.min(EDGE, old.end)) && old.tail === edge(old.end);
        const found = grew ? { prompt: old.prompt, readings: old.readings, calls: new Map(old.calls) } : { prompt: false, readings: [], calls: new Map() };
        const all = [USAGE, PLAN, PROMPT], later = [USAGE, PLAN], only = [USAGE];         // one prompt is enough to know it is a chat
        let rest = null;
        const end = readRows(fd, grew ? old.end : 0, stat.size, () => (agent ? only : found.prompt ? later : all), (line) => takeRow(found, line, agent), (line) => (rest = line));
        const pack = () => ({ prompt: found.prompt, readings: found.readings.slice(), calls: [...found.calls] });
        kept[file] = { size: stat.size, mtime: stat.mtimeMs, end, head: edge(Math.min(EDGE, end)), tail: edge(end), ...pack() };
        if (rest === null) return kept[file];
        // the last row has no line end yet: use it if it is whole, but do not keep it, it is read again next time
        kept[file].size = end;
        takeRow(found, rest, agent);
        return pack();
      } finally {
        fs.closeSync(fd);
      }
    },
    save(part) {                                        // part: only some files were looked at, the others stay as they are
      if (!changed && (part || Object.keys(files).length === Object.keys(kept).length)) return;
      const temp = `${NOW_CACHE}.${process.pid}`;
      try {
        fs.mkdirSync(path.dirname(NOW_CACHE), { recursive: true });
        fs.writeFileSync(temp, JSON.stringify({ key, files: part ? { ...files, ...kept } : kept }));
        fs.renameSync(temp, NOW_CACHE);                 // whole or not at all, also with two runs at once
      } catch {
        try {
          fs.rmSync(temp, { force: true });
        } catch {}
      }
    },
  };
}

// The readings and priced calls of a chat, subagents included; null when it holds no message of the user.
function scanNow(file, stat, cache) {
  const main = cache.get(file, stat, false);
  if (!main.prompt) return null;
  const parts = [main], dir = path.join(path.dirname(file), path.basename(file, '.jsonl'), 'subagents');
  for (const agent of under(dir)) parts.push(cache.get(agent, fs.statSync(agent), true));
  const calls = [];
  for (const part of parts) for (const [id, [time, model, cost, week]] of part.calls) if (cost) calls.push({ id, time, model, cost, week });
  return { readings: main.readings, calls };
}

// The plan meters to two decimals. The server only says whole percents, so: find the moment each meter last stepped
// up (from any chat on this computer), assume it stood at the step's threshold then, and add what every local call
// since then cost times the learned percent-per-dollar. Use on other devices since that step is not seen, so the
// figure is a floor. The threshold (where a reading of p starts: p-1, p-0.5 or p) is measured from the first step
// after each window reset: rate x dollars from the reset to the step.
const WINDOW_MS = (label) => (/5.?h/i.test(label) ? 5 * 3600 * 1000 : 7 * 24 * 3600 * 1000);
function onNow(calibrate) {
  const root = path.join(os.homedir(), '.claude', 'projects');
  const since = Date.now() - 7 * 24 * 3600 * 1000 - 3600 * 1000;
  const cache = openCache();
  let readings = [], calls = [];
  for (const dir of fs.readdirSync(root)) {
    let names = [];
    try {
      names = fs.readdirSync(path.join(root, dir)).filter((n) => n.endsWith('.jsonl'));
    } catch {}
    for (const n of names) {
      const file = path.join(root, dir, n);
      const stat = fs.statSync(file);
      if (stat.mtimeMs < since) continue;
      const s = scanNow(file, stat, cache);
      if (!s) continue;
      readings = readings.concat(s.readings);
      calls = calls.concat(s.calls.filter((c) => c.time >= since));
    }
  }
  cache.save();
  readings = readings.filter((r) => Number.isFinite(r.time)).sort((a, b) => a.time - b.time);   // one NaN time scrambles the order
  const once = new Map();                              // a forked chat holds copies of older answers: the fuller one counts
  for (const c of calls) if (Number.isFinite(c.time) && !(once.has(c.id) && once.get(c.id).cost >= c.cost)) once.set(c.id, c);
  calls = [...once.values()];
  const latest = readings.filter((r) => r.windows.length).pop();
  if (!latest) return console.log('No plan reading on this computer in the last week.');
  const records = readAnswers();
  const meters = latest.windows.map((w) => {
    const known = isWeekly(w.label, latest.plan), rate = known || learnRate(records, w.label);
    if (!rate) return { w };
    const spent = (from, to) => { const mine = calls.filter((c) => c.time > from && c.time <= to); return known ? share(w.label, mine) : mine.reduce((n, c) => n + (counts(w.label, c.model) ? rate(c.model) * c.cost : 0), 0); };
    // this meter's readings and the moments it stepped up by one
    const mine = readings.map((r) => ({ time: r.time, x: r.windows.find((v) => v.label === w.label) })).filter((r) => r.x);
    const steps = [];
    for (let i = 1; i < mine.length; i++) {
      const a = mine[i - 1], b = mine[i];
      if (sameWindow(a.x, b.x) && b.x.percent > a.x.percent) steps.push({ time: b.time, to: b.x.percent, from: a.x.percent, resets: b.x.resets });
    }
    // where the first step 0 -> 1 came, for windows whose start is inside our records
    const firsts = steps.filter((s) => s.to === 1 && s.from === 0 && s.resets && Date.parse(s.resets) - WINDOW_MS(w.label) >= since)
      .map((s) => spent(Date.parse(s.resets) - WINDOW_MS(w.label), s.time));
    return { w, spent, mine, steps, firsts };
  });
  // one server rounds every meter the same way, so the samples are pooled
  const firsts = meters.flatMap((m) => m.firsts || []).sort((a, b) => a - b);
  const shift = 1;                                     // the reading is floored: 99 is anything from 99.00 to 99.99
  const lines = [];
  if (calibrate) lines.push(`calibration (first step after a reset, in percent): ${firsts.map((v) => v.toFixed(2)).join(', ') || 'none yet, assuming rounding'} -> a reading of p starts at p-${(1 - shift).toFixed(1)}`);
  for (const { w, spent, mine, steps } of meters) {
    const name = /5.?h/i.test(w.label) ? '5-hour limit' : w.label;
    if (!spent) { lines.push(`${name}: ${w.percent}% (not enough history for decimals yet)`); continue; }
    const last = steps.filter((s) => s.to === w.percent && sameWindow(s, w)).pop();
    const start = w.resets ? Date.parse(w.resets) - WINDOW_MS(w.label) : null;
    let est, sure = true;
    if (last) est = w.percent - 1 + shift + spent(last.time, Date.now());
    else if (w.percent === 0 && start) est = spent(start, Date.now());
    else { est = w.percent - 1 + shift + spent(mine.filter((r) => sameWindow(r.x, w))[0].time, Date.now()); sure = false; }
    const top = w.percent + shift - 0.01;              // the server still says p, so the true value is below the next step
    est = Math.min(Math.max(est, w.percent - 1 + shift), top);
    const resetIn = w.resets ? span(Date.parse(w.resets) - Date.now()) : '?', board = boardWeek(w);
    if (board !== null) { lines.push(`${name}: ≈${board.toFixed(2)}%  (server: ${w.percent}%, resets in ${resetIn})`); continue; }
    // readings lag and the rate is learned from them, so the decimal is good to about half a percent, no better
    lines.push(`${name}: ${sure ? '≈' : '≥'}${est.toFixed(process.env.USAGE_DIGITS === '2' ? 2 : 1)}% ±0.5  (server: ${w.percent}%, resets in ${resetIn})`);
  }
  console.log(lines.join('\n'));
  console.log(`From local transcripts and ${records.length} measured answers; use on other devices since the last step is not counted.`);
}

const command = process.argv[2];
if (command === 'now') onNow(process.argv.includes('--calibrate'));
else if (command === 'stop') stdin(onStop);
else if (command === 'prompt') stdin(onPrompt);
else if (command === 'statusline') stdin(onStatusLine);
else if (command === 'enable') {
  fs.rmSync(OFF, { force: true });
  console.log('Shower: ACIK');
} else if (command === 'disable') {
  fs.mkdirSync(DIR, { recursive: true });
  fs.writeFileSync(OFF, '');
  console.log('Shower: KAPALI');
} else if (command === 'status') console.log(`Shower: ${isOn() ? 'ACIK' : 'KAPALI'}`);
else {
  console.error('usage: node shower.js stop|prompt|statusline|enable|disable|status');
  process.exit(1);
}
