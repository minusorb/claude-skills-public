#!/usr/bin/env node
// Graphify Auto
// Claude Code SessionStart hook: keeps graphify-out/ fresh in every code project,
// in the background, with the local AST extractor only (no LLM, no tokens).
//
//   node graphify-auto.js hook           read the hook payload on stdin, start the worker, return at once
//   node graphify-auto.js worker <dir>   build or update the graph for <dir>
//   node graphify-auto.js precompact     PreCompact hook: note what must survive compaction
//   node graphify-auto.js handoff-auto   Stop hook: keep this chat's handoff file current (prints nothing)
//   node graphify-auto.js handoff        write the handoff now and say how to use it (/graphify-handoff)
//   node graphify-auto.js resume         print the newest handoff into a new chat (/graphify-resume)
//   node graphify-auto.js enable|disable|status

const fs = require('fs');
const os = require('os');
const path = require('path');
const crypto = require('crypto');
const { spawn, spawnSync } = require('child_process');

const DIR = path.join(os.homedir(), '.claude', 'graphify-auto');
const OFF_FLAG = path.join(DIR, 'disabled');
const CONFIG = path.join(DIR, 'config.json');
const STAMPS = path.join(DIR, 'stamps');
const LOG = path.join(DIR, 'log.txt');
const LOG_LIMIT = 64 * 1024;

const MIN_INTERVAL_MS = 10 * 60 * 1000; // at most one run per project every 10 minutes
const RUN_TIMEOUT_MS = 5 * 60 * 1000;
const MIN_CODE_FILES = 3; // first build only: not worth a graph below this
const MAX_CODE_FILES = 4000; // first build only: too big to build unasked
const MAX_ENTRIES = 40000; // stop counting after this many directory entries

const CODE_EXT = new Set(
  '.py .js .jsx .ts .tsx .mjs .cjs .go .rs .java .kt .cs .c .h .cpp .hpp .cc .rb .php .swift .lua .luau .scala .dart'.split(' ')
);
const SKIP_DIRS = new Set(
  'node_modules .git graphify-out dist build out target bin obj .venv venv __pycache__ .next .idea .vscode vendor .gradle .cache'.split(' ')
);
const MARKERS =
  '.git package.json pyproject.toml requirements.txt setup.py Cargo.toml go.mod pom.xml build.gradle build.gradle.kts CMakeLists.txt Makefile composer.json Gemfile default.project.json'.split(' ');
const MARKER_EXT = new Set(['.sln', '.csproj']);
// Any of these in the environment could let graphify pick an LLM backend.
const LLM_ENV = /^(ANTHROPIC|OPENAI|GEMINI|GOOGLE|DEEPSEEK|KIMI|MOONSHOT|OLLAMA|GRAPHIFY_CLAUDE)/i;

const isOn = () => !fs.existsSync(OFF_FLAG);
const same = (a, b) => path.resolve(a).toLowerCase() === path.resolve(b).toLowerCase();
const inside = (child, parent) => {
  const rel = path.relative(path.resolve(parent), path.resolve(child));
  return rel === '' || (!rel.startsWith('..') && !path.isAbsolute(rel));
};

function log(line) {
  try {
    fs.mkdirSync(DIR, { recursive: true });
    if (fs.existsSync(LOG) && fs.statSync(LOG).size > LOG_LIMIT) fs.writeFileSync(LOG, '');
    fs.appendFileSync(LOG, `${new Date().toISOString()} ${line}\n`);
  } catch {}
}

// Returns a reason to leave this folder alone, or '' when it may be graphed.
function skipReason(dir) {
  const home = os.homedir();
  if (!fs.existsSync(dir) || !fs.statSync(dir).isDirectory()) return 'not-a-directory';
  if (path.parse(path.resolve(dir)).root.toLowerCase() === path.resolve(dir).toLowerCase()) return 'drive-root';
  if (inside(home, dir)) return 'home-or-above';
  if (inside(dir, os.tmpdir())) return 'temp';
  if (inside(dir, path.join(home, 'AppData'))) return 'appdata';
  if (inside(dir, path.join(home, '.claude'))) return 'claude-config';
  if (fs.existsSync(path.join(dir, '.graphify-skip'))) return 'graphify-skip';
  return '';
}

function looksLikeProject(dir) {
  if (MARKERS.some((name) => fs.existsSync(path.join(dir, name)))) return true;
  try {
    return fs.readdirSync(dir).some((name) => MARKER_EXT.has(path.extname(name).toLowerCase()));
  } catch {
    return false;
  }
}

// Counts code files, giving up early once the project is clearly too big.
function countCodeFiles(dir) {
  let files = 0;
  let entries = 0;
  const stack = [dir];
  while (stack.length) {
    let list;
    try {
      list = fs.readdirSync(stack.pop(), { withFileTypes: true });
    } catch {
      continue;
    }
    for (const entry of list) {
      if (++entries > MAX_ENTRIES) return Infinity;
      if (entry.isDirectory()) {
        if (!SKIP_DIRS.has(entry.name)) stack.push(path.join(entry.parentPath || entry.path, entry.name));
      } else if (CODE_EXT.has(path.extname(entry.name).toLowerCase())) {
        if (++files > MAX_CODE_FILES) return Infinity;
      }
    }
  }
  return files;
}

function graphifyExe() {
  try {
    const exe = JSON.parse(fs.readFileSync(CONFIG, 'utf8')).graphify;
    if (exe && fs.existsSync(exe)) return exe;
  } catch {}
  return 'graphify';
}

// Keeps graphify-out/ out of `git status` without touching tracked files.
function ignoreLocally(dir) {
  try {
    const gitDir = path.join(dir, '.git');
    if (!fs.statSync(gitDir).isDirectory()) return;
    const exclude = path.join(gitDir, 'info', 'exclude');
    const current = fs.existsSync(exclude) ? fs.readFileSync(exclude, 'utf8') : '';
    if (/^graphify-out\/?$/m.test(current)) return;
    fs.mkdirSync(path.dirname(exclude), { recursive: true });
    fs.appendFileSync(exclude, `${current && !current.endsWith('\n') ? '\n' : ''}graphify-out/\n`);
  } catch {}
}

function runWorker(dir) {
  dir = path.resolve(dir);
  const reason = skipReason(dir);
  if (reason) return log(`skip:${reason} ${dir}`);

  fs.mkdirSync(STAMPS, { recursive: true });
  const stamp = path.join(STAMPS, crypto.createHash('sha1').update(dir.toLowerCase()).digest('hex'));
  if (fs.existsSync(stamp) && Date.now() - fs.statSync(stamp).mtimeMs < MIN_INTERVAL_MS) return;
  fs.writeFileSync(stamp, dir);

  const hasGraph = fs.existsSync(path.join(dir, 'graphify-out', 'graph.json'));
  if (!hasGraph) {
    if (!looksLikeProject(dir)) return log(`skip:not-a-project ${dir}`);
    const count = countCodeFiles(dir);
    if (count < MIN_CODE_FILES) return log(`skip:too-few-files(${count}) ${dir}`);
    if (count > MAX_CODE_FILES) return log(`skip:too-big ${dir}`);
  }

  const env = {};
  for (const [key, value] of Object.entries(process.env)) if (!LLM_ENV.test(key)) env[key] = value;
  const args = hasGraph ? ['update', dir] : ['extract', dir, '--code-only', '--max-workers', '2'];
  const started = Date.now();
  const result = spawnSync(graphifyExe(), args, {
    cwd: dir,
    env,
    encoding: 'utf8',
    timeout: RUN_TIMEOUT_MS,
    windowsHide: true,
  });
  if (!hasGraph && result.status === 0) ignoreLocally(dir);
  const status = result.error ? `error:${result.error.code || result.error.message}` : `exit:${result.status}`;
  log(`${args[0]} ${status} ${Date.now() - started}ms ${dir}`);

  // Work memory: fold the saved question/answer outcomes into LESSONS.md so the
  // next chat can read what worked before. Deterministic, no LLM.
  if (fs.existsSync(path.join(dir, 'graphify-out', 'memory'))) {
    const reflected = spawnSync(graphifyExe(), ['reflect', '--if-stale'], {
      cwd: dir,
      env,
      encoding: 'utf8',
      timeout: 60 * 1000,
      windowsHide: true,
    });
    if (reflected.status !== 0) log(`reflect exit:${reflected.status} ${dir}`);
  }
}

// `graphify install` and pip upgrades put the full 51 KB skill back. When that
// happens, keep the new full version as a reference and restore the short one.
function healSkill() {
  try {
    const skill = path.join(os.homedir(), '.claude', 'skills', 'graphify', 'SKILL.md');
    const lite = path.join(DIR, 'SKILL.lite.md');
    if (!fs.existsSync(lite) || !fs.existsSync(skill)) return;
    if (fs.statSync(skill).size < 8000) return;
    const references = path.join(path.dirname(skill), 'references');
    fs.mkdirSync(references, { recursive: true });
    fs.copyFileSync(skill, path.join(references, 'full-pipeline.md'));
    fs.copyFileSync(lite, skill);
    log('heal:skill restored to lite');
  } catch {}
}

function runHook() {
  let raw = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', (chunk) => (raw += chunk));
  process.stdin.on('end', () => {
    let input = {};
    try {
      input = JSON.parse(raw);
    } catch {}
    // Output here is added to the chat context: only the compaction recall. The project memory is looked up on demand.
    if (!isOn()) return;
    healSkill();
    if (input.source === 'compact') return recall(input.session_id);
    if (input.source && !['startup', 'resume'].includes(input.source)) return;
    const dir = input.cwd || process.cwd();
    if (skipReason(dir)) return;
    spawn(process.execPath, [__filename, 'worker', dir], {
      detached: true,
      stdio: 'ignore',
      windowsHide: true,
    }).unref();
  });
}

// ---------- session memory across compaction (no model involved) ----------
const SESSIONS = path.join(DIR, 'sessions');

// Before the context is compacted: read the transcript and keep the few facts that are costly to
// rediscover - which files were edited, which were read most, and what the user last asked for.
function runPrecompact() {
  let raw = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', (chunk) => (raw += chunk));
  process.stdin.on('end', () => {
    let input = {};
    try {
      input = JSON.parse(raw);
    } catch {}
    if (!isOn() || !input.transcript_path || !input.session_id || !fs.existsSync(input.transcript_path)) return;
    const edited = new Map();
    const read = new Map();
    const asked = [];
    const bump = (map, key) => key && map.set(key, (map.get(key) || 0) + 1);
    for (const line of fs.readFileSync(input.transcript_path, 'utf8').split('\n')) {
      if (!line) continue;
      let entry;
      try {
        entry = JSON.parse(line);
      } catch {
        continue;
      }
      const content = entry.message && entry.message.content;
      if (entry.type === 'user' && !entry.isMeta) {
        const texts = typeof content === 'string' ? [content] : (content || []).filter((part) => part.type === 'text').map((part) => part.text);
        for (const text of texts) {
          const clean = String(text).replace(/<system-reminder>[\s\S]*?<\/system-reminder>/g, '').replace(/\s+/g, ' ').trim();
          if (clean && !clean.startsWith('<') && !clean.startsWith('Base directory for this skill')) asked.push(clean.slice(0, 170));
        }
      } else if (entry.type === 'assistant' && Array.isArray(content)) {
        for (const part of content) {
          if (part.type !== 'tool_use' || !part.input) continue;
          if (['Edit', 'Write', 'NotebookEdit'].includes(part.name)) bump(edited, part.input.file_path || part.input.notebook_path);
          else if (part.name === 'Read') bump(read, part.input.file_path);
        }
      }
    }
    const top = (map, count) => [...map.entries()].sort((a, b) => b[1] - a[1]).slice(0, count).map(([file, times]) => `${file.split(/[\\/]/).slice(-2).join('/')} (${times})`);   // folder/name: many files share a name
    const notes = { cwd: input.cwd || '', edited: top(edited, 14), read: top(read, 8), asked: asked.slice(-5) };
    try {
      fs.mkdirSync(SESSIONS, { recursive: true });
      fs.writeFileSync(path.join(SESSIONS, `${input.session_id}.json`), JSON.stringify(notes));
      const old = fs.readdirSync(SESSIONS).map((name) => ({ name, time: fs.statSync(path.join(SESSIONS, name)).mtimeMs })).sort((a, b) => b.time - a.time).slice(30);
      for (const file of old) fs.rmSync(path.join(SESSIONS, file.name), { force: true });
      log(`precompact saved edited=${edited.size} read=${read.size} asked=${asked.length}`);
    } catch {}
  });
}

// After compaction: hand those facts back as a short note. This is the only text this hook ever
// puts into the chat, and it is capped.
function recall(sessionId) {
  try {
    const notes = JSON.parse(fs.readFileSync(path.join(SESSIONS, `${sessionId}.json`), 'utf8'));
    const lines = ['[session memory, kept across compaction]'];
    if (notes.edited.length) lines.push(`Files edited so far: ${notes.edited.join(', ')}.`);
    if (notes.read.length) lines.push(`Most read: ${notes.read.join(', ')}.`);
    if (notes.asked.length) lines.push(`Last requests: ${notes.asked.map((text) => `"${text}"`).join(' | ')}`);
    lines.push('Query the code graph (graphify) before re-reading whole files.');
    process.stdout.write(lines.join('\n').slice(0, 1500));
  } catch {}
}

// ---------- project memory: a README of everything done, kept by itself (no model involved) ----------
// After every answer the Stop hook rewrites this chat's section in ~/.claude/notes/<project>.auto.md: what was asked,
// how the work ended, which files changed. Folder-less chats (the app's scratch folders) share ~/.claude/notes/_chats.auto.md.
// Nothing is shown at chat start: Claude greps these files when a request continues earlier work.
const NOTES = path.join(os.homedir(), '.claude', 'notes');
const MEMORY_SESSIONS = 400;                       // about a year of chats; grep keeps reading it cheap
const projectKey = (dir) => (/scratch-workspaces|[\\/]Temp[\\/]/i.test(dir) || !dir ? '_chats' : path.basename(path.resolve(dir)).replace(/[^\w.-]+/g, '-'));
const memoryFile = (dir) => path.join(NOTES, `${projectKey(dir)}.auto.md`);

function readSections(file) {
  try {
    return fs.readFileSync(file, 'utf8').split(/\n(?=<!-- session )/).filter((part) => part.startsWith('<!-- session '));
  } catch {
    return [];
  }
}

function writeMemory(made, sessionId, dir) {
  if (!made.asked.length) return;
  const one = (text, limit) => {
    const flat = String(text).replace(/\s+/g, ' ').trim();
    return flat.length > limit ? `${flat.slice(0, limit).trimEnd()} ...` : flat;
  };
  // Every request of the whole chat, also those before a compaction: a long chat's first subject must stay findable.
  const all = made.allAsked && made.allAsked.length ? made.allAsked : made.asked;
  const kept = all.length > 80 ? [...all.slice(0, 20), ...all.slice(-60)] : all;
  const day = made.day || new Date().toISOString().slice(0, 10);
  const lines = [`<!-- session ${sessionId} -->`, `## ${day} · ${one(all[0], 90)}`, `folder: ${dir}`];
  if (/scratch-workspaces/i.test(dir)) {
    try {
      const names = fs.readdirSync(dir).filter((name) => !name.startsWith('.')).slice(0, 40);
      if (names.length) lines.push(`made here: ${names.join(', ')}`);
    } catch {}
  }
  for (const summary of made.summaries || []) {
    const intent = (summary.match(/Primary Request and Intent:?\s*([\s\S]*?)(?:\n\s*2\.|$)/) || [])[1] || summary;
    lines.push(`earlier part (compacted): ${one(intent, 700)}`);
  }
  lines.push('', 'asked:');
  for (const text of kept) lines.push(`- ${one(text, 220)}`);
  if (made.last) lines.push('', 'how it ended:', one(made.last, 900));
  if (made.edited.length) lines.push('', `files: ${made.edited.slice(-20).map((file) => file.split(/[\\/]/).slice(-3).join('/')).join(', ')}`);
  const file = memoryFile(dir);
  const others = readSections(file).filter((part) => !part.startsWith(`<!-- session ${sessionId} -->`));
  const head = `# ${projectKey(dir)}: auto memory\nWritten by graphify after every answer, newest first. One section per chat. Grep it; do not read it whole.\n`;
  fs.mkdirSync(NOTES, { recursive: true });
  fs.writeFileSync(file, [head, lines.join('\n'), ...others.slice(0, MEMORY_SESSIONS - 1)].join('\n\n').replace(/\n{3,}/g, '\n\n') + '\n');
}

// Session start: the few lines a new chat needs to know what was done here before. Capped.
function showMemory(dir) {
  const out = [];
  const note = path.join(NOTES, `${projectKey(dir)}.md`);
  if (projectKey(dir) !== '_chats' && fs.existsSync(note)) {
    out.push(`[project note ${note.replace(/\\/g, '/')}: read its first 40 lines before working here]`);
  }
  const sections = readSections(memoryFile(dir)).slice(0, 8);
  if (sections.length) {
    out.push(`[earlier chats ${projectKey(dir) === '_chats' ? 'without a project folder' : 'in this project'}, newest first; details: grep ${memoryFile(dir).replace(/\\/g, '/')}]`);
    for (const part of sections) {
      const title = (part.match(/\n## (.+)/) || [])[1] || '';
      const plain = ((part.split('how it ended:\n')[1] || '').split('\n')[0] || '').replace(/[*`#]/g, '').replace(/\s+-\s+/g, ' ').trim();
      const head = plain.split(/(?<=[.!?])\s/)[0];
      const first = head.length < 40 ? plain : head;                // "Tamam." alone says nothing
      const ended = first.length > 140 ? `${first.slice(0, 140).trimEnd()} ...` : first;
      out.push(`- ${title}${ended ? ` -> ${ended}` : ''}`);
    }
  }
  if (out.length) process.stdout.write(out.join('\n').slice(0, 2400));
}

// ---------- recall on every message: the memory finds itself, no "eski" or "o chatte" needed ----------
// UserPromptSubmit: the user's words are matched against every earlier chat's section and the hand notes. When an earlier
// chat clearly shares the subject (a rare word like "deltarune", or several words), a hidden line points Claude at it.
// Nothing is printed when nothing matches, so ordinary messages cost nothing.
const STOP = new Set(('bunu şunu onu bunlar şunlar şimdi biraz daha falan mesela işte gibi için ama olsun direk hemen bana sana neden niye nasıl '
  + 'yapar yapmak yapın yapsın yaptım yapıyo yapıyor yapıyon olarak olan oldu olmuş olmaz olsa diye değil yani zaten tamam evet hayır lütfen '
  + 'şey şeyi şeyler herşey herşeyi hepsi bütün kendi kendisi sonra önce artık hala hayla gene yine bence sence böyle öyle şöyle '
  + 'that this with from have make just like what when where which there their then than into also only some more very please '
  + 'vardı vardır yaptığın yaptığı yaptığım yaptın atsana gönder hatırla hatırlıyon '
  + 'fixle düzelt ekle yap sil bak update updatele skill skilli merhaba selam naber nabersin teşekkürler sağol hello thanks').split(/\s+/));

function words(text) {
  return [...new Set(String(text).toLocaleLowerCase('tr').replace(/['’`]/g, ' ').split(/[^a-z0-9çğıöşüâîû_]+/i)
    .filter((w) => w.length >= 4 && !STOP.has(w) && !/^\d+$/.test(w)))];
}
const stem = (w) => (w.length >= 6 ? w.slice(0, 6) : w);

function memorySections() {
  const out = [];
  const add = (file, title, text, session) => out.push({ file, title, text, session, stems: new Set(words(text).map(stem)) });
  const addNote = (file, label, text) => {                 // a big note matches per section, so the words must meet in one place
    for (const part of String(text).replace(/\r\n/g, '\n').split(/\n(?=## )/)) {
      const head = (part.match(/^## (.+)/) || [])[1];
      add(file, head ? `${label} > ## ${head.trim().slice(0, 60)}` : `${label} (top)`, part);
    }
  };
  try {
    for (const name of fs.readdirSync(NOTES)) {
      const file = path.join(NOTES, name);
      if (name.endsWith('.auto.md')) {
        for (const part of readSections(file)) {
          const session = (part.match(/<!-- session (\S+) -->/) || [])[1];
          add(file, (part.match(/\n## (.+)/) || [])[1] || name, part, session);
        }
      } else if (name.endsWith('.md')) addNote(file, `note ${name}`, fs.readFileSync(file, 'utf8'));
    }
  } catch {}
  const places = path.join(os.homedir(), '.claude', 'roblox-places');
  try {
    for (const name of fs.readdirSync(places)) {
      if (name.endsWith('.md') && !name.endsWith('.history.md')) addNote(path.join(places, name), `roblox place ${name}`, fs.readFileSync(path.join(places, name), 'utf8'));
    }
  } catch {}
  return out;
}

function recallFor(prompt, sessionId) {
  const own = String(prompt).replace(/<([a-z_-]+)[^>]*>[\s\S]*?<\/\1>/gi, ' ').slice(0, 400);   // the user's words only, not pasted system text
  const asked = words(own).map(stem);
  if (!asked.length) return '';
  const sections = memorySections().filter((s) => s.session !== sessionId);
  if (!sections.length) return '';
  const df = new Map();
  for (const s of sections) for (const w of asked) if (s.stems.has(w)) df.set(w, (df.get(w) || 0) + 1);
  const scored = sections.map((s) => {
    let score = 0, hits = [], rare = 0;
    for (const w of new Set(asked)) {
      if (!s.stems.has(w)) continue;
      const share = df.get(w) / sections.length;
      if (share > 0.35) continue;                                          // a word half the chats share says nothing
      if (share < 0.08) rare++;
      score += share < 0.08 ? 2 : 1;
      hits.push(w);
    }
    if (!s.session && hits.length >= 2) score += 2;                    // a hand note matching on two words is the best source
    return { ...s, score, hits: hits.slice(0, 4), rare };
  }).filter((s) => s.score >= 3 && s.rare > 0).sort((a, b) => b.score - a.score).slice(0, 2);
  if (!scored.length) return '';
  const lines = ['[memory: earlier work matching this request; grep the file for these words and read only those lines; do not mention this note]'];
  for (const s of scored) {
    const ended = ((s.text.split('how it ended:\n')[1] || '').split('\n')[0] || '').replace(/[*`#]/g, '').slice(0, 100);
    lines.push(`- ${s.title} | ${s.file.replace(/\\/g, '/')} | grep: ${s.hits.join(', ')}${ended ? ` | ended: ${ended}` : ''}`);
  }
  return lines.join('\n').slice(0, 700);
}

function runRecallPrompt() {
  let raw = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', (chunk) => (raw += chunk));
  process.stdin.on('end', () => {
    try {
      const input = JSON.parse(raw);
      if (!isOn() || !input.prompt || /^\s*(\[SYSTEM|<task-notification|<side-sessions-event|<ci-monitor-event)/.test(input.prompt)) return;
      // a long chat already holds its own context: recall on its first message, or when a message reaches back to older work
      const seen = path.join(STAMPS, `chat-${String(input.session_id || 'none').replace(/[^\w-]/g, '')}`);
      const first = !fs.existsSync(seen);
      if (first) { fs.mkdirSync(STAMPS, { recursive: true }); fs.writeFileSync(seen, ''); }
      const back = /(önceki|onceki|geçen|gecen|eski|dünkü|dunku|daha önce|daha once|önce yaptı|once yapti|hatırl|hatirl|kaldığ|kaldig|devam et|previous|earlier|last time|before|remember)/i.test(input.prompt);
      if (!first && !back) return;
      const text = recallFor(input.prompt, input.session_id);
      if (text) process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: 'UserPromptSubmit', additionalContext: text }, suppressOutput: true }));
    } catch {}
  });
}

// ---------- chat handoff: carry a chat into a new one (another model, a fresh context) for a few thousand tokens ----------
// Switching model inside a long chat makes the new model read the whole history again at full price. A new chat that
// loads a handoff reads only this file. It is built from the transcript alone, no model involved: the last compaction
// summary (already a full account, written earlier at no extra cost), every request since, the closing note of the
// last turns, and the files that were changed.
const HANDOFFS = path.join(DIR, 'handoffs');
const HANDOFF_LIMIT = 14000;                             // characters, about 3,500 tokens
const encoded = (dir) => path.resolve(dir).replace(/[^a-zA-Z0-9]/g, '-');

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

function transcriptFor(dir) {
  const folder = path.join(os.homedir(), '.claude', 'projects', encoded(dir));
  try {
    const files = fs.readdirSync(folder).filter((name) => name.endsWith('.jsonl')).map((name) => ({ file: path.join(folder, name), time: fs.statSync(path.join(folder, name)).mtimeMs }));
    files.sort((a, b) => b.time - a.time);
    return files.length ? files[0].file : '';
  } catch {
    return '';
  }
}

function buildHandoff(transcript, dir) {
  const clean = (text) => String(text).replace(/<system-reminder>[\s\S]*?<\/system-reminder>/g, '').replace(/[ \t]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim();
  const cut = (text, limit) => (text.length > limit ? `${text.slice(0, limit).trimEnd()} ...` : text);
  const edited = new Map();
  let summary = '', asked = [], notes = [], closing = '', day = '';
  const everAsked = [], summaries = [];
  eachLine(transcript, (line) => {
    if (!line.includes('"type":"user"') && !line.includes('"type":"assistant"') && !line.includes('"queued_command"')) return;
    let row;
    try {
      row = JSON.parse(line);
    } catch {
      return;
    }
    if (row.isSidechain) return;
    if (!day && row.timestamp) day = String(row.timestamp).slice(0, 10);
    if (row.type === 'attachment') {                     // a message the user sent while a turn was still running
      const queued = row.attachment || {};
      const text = queued.type === 'queued_command' && queued.commandMode === 'prompt' && typeof queued.prompt === 'string' ? clean(queued.prompt) : '';
      if (text && !text.startsWith('<')) { asked.push(text); everAsked.push(text); }
      return;
    }
    const content = row.message && row.message.content;
    const texts = typeof content === 'string' ? [content] : (content || []).filter((part) => part.type === 'text').map((part) => part.text);
    if (row.type === 'user') {
      if (row.isCompactSummary) {                        // everything before this point is covered by the summary
        summary = clean(texts.join('\n'));
        summaries.push(summary);
        asked = [];
        notes = [];
        closing = '';
        return;
      }
      if (row.isMeta || !row.promptId || (Array.isArray(content) && content.some((part) => part.type === 'tool_result'))) return;
      const text = clean(texts.join(' '));
      if (!text || text.startsWith('<') || text.startsWith('Base directory for this skill')) return;
      if (closing) notes.push(closing);                  // the turn before this request has ended: keep how it closed
      closing = '';
      asked.push(text);
      everAsked.push(text);
    } else if (Array.isArray(content)) {
      const said = clean(texts.join('\n'));
      if (said) closing = said;
      for (const part of content) {
        if (part.type === 'tool_use' && part.input && ['Edit', 'Write', 'NotebookEdit'].includes(part.name)) {
          const file = part.input.file_path || part.input.notebook_path;
          if (file) edited.set(file, (edited.get(file) || 0) + 1);
        }
      }
    }
  });
  if (closing) notes.push(closing);
  const out = [`# chat handoff`, `folder: ${dir}`, `written: ${new Date().toISOString().slice(0, 16).replace('T', ' ')} UTC`, ''];
  if (summary) {
    // The summary's first part (what was asked, the standing rules) stays true; its "pending" and "current work"
    // parts go stale as the chat moves on, so they are kept only while little has happened since.
    const pending = summary.search(/\n\s*7\. Pending Tasks/);
    const head = cut(pending > 0 ? summary.slice(0, pending) : summary, 3400);
    out.push('## the earlier part of the chat (its own summary)', pending > 0 && notes.length < 3 ? `${head}\n\n${cut(summary.slice(pending), 2600)}` : head, '');
  }
  if (asked.length) {
    out.push(`## what the user asked${summary ? ' since then' : ''}, in order`);
    for (const text of asked.slice(-30)) out.push(`- ${cut(text.replace(/\n/g, ' '), 260)}`);
    out.push('');
  }
  if (notes.length) {
    out.push('## how the last turns ended (the assistant\'s own closing notes, newest last)');
    const real = notes.filter((text, index) => text.length > 200 || index === notes.length - 1);      // one-line progress notes say nothing
    const last = real.slice(-7);
    last.forEach((text, index) => out.push(cut(text, index >= last.length - 2 ? 1900 : 800), '---'));
    out.push('');
  }
  if (edited.size) {
    const top = [...edited.entries()].sort((a, b) => b[1] - a[1]).slice(0, 24).map(([file, times]) => `${file.split(/[\\/]/).slice(-3).join('/')} (${times})`);
    out.push('## files changed in this chat (times)', top.join(', '), '');
  }
  return { text: out.join('\n').slice(0, HANDOFF_LIMIT), title: cut((asked[asked.length - 1] || 'chat').replace(/\s+/g, ' '), 70),
           asked, allAsked: everAsked, summaries, day, last: [...notes].reverse().find((text) => text.length > 12 && !/^(Time: .*Token|This answer:)|hit your .*limit/i.test(text)) || '', edited: [...edited.keys()] };
}

function writeHandoff(transcript, sessionId, dir) {
  const made = buildHandoff(transcript, dir);
  fs.mkdirSync(HANDOFFS, { recursive: true });
  const file = path.join(HANDOFFS, `${sessionId}.md`);
  fs.writeFileSync(file, made.text);
  const index = path.join(HANDOFFS, 'index.json');
  let list = [];
  try {
    list = JSON.parse(fs.readFileSync(index, 'utf8'));
  } catch {}
  list = [{ session: sessionId, dir, time: Date.now(), title: made.title }, ...list.filter((item) => item.session !== sessionId)];
  for (const item of list.slice(20)) fs.rmSync(path.join(HANDOFFS, `${item.session}.md`), { force: true });
  fs.writeFileSync(index, JSON.stringify(list.slice(0, 20)));
  try {
    writeMemory(made, sessionId, dir);
  } catch (error) {
    log(`memory failed: ${error.message}`);
  }
  return { file, size: made.text.length };
}

// Stop hook: keep the handoff of the chat current after every answer. Prints nothing.
function runHandoffAuto() {
  let raw = '';
  process.stdin.setEncoding('utf8');
  process.stdin.on('data', (chunk) => (raw += chunk));
  process.stdin.on('end', () => {
    try {
      const input = JSON.parse(raw);
      if (isOn() && input.transcript_path && input.session_id && fs.existsSync(input.transcript_path)) writeHandoff(input.transcript_path, input.session_id, input.cwd || process.cwd());
    } catch {}
  });
}

// /graphify-handoff: write it now for the chat in this folder and say how to use it.
function runHandoff() {
  const dir = process.cwd();
  const transcript = transcriptFor(dir);
  if (!transcript) return console.log('Graphify: bu klasor icin sohbet kaydi bulunamadi.');
  const made = writeHandoff(transcript, path.basename(transcript, '.jsonl'), dir);
  console.log(`Graphify: sohbet ozeti kaydedildi (${made.size} karakter, yaklasik ${Math.round(made.size / 4)} token).`);
  console.log('Yeni bir sohbet ac, modeli sec ve /graphify-resume yaz: yeni model butun gecmisi degil sadece bu ozeti okur.');
}

// /graphify-resume: print the newest handoff (this folder's if it has one) into the new chat.
function runResume() {
  let list = [];
  try {
    list = JSON.parse(fs.readFileSync(path.join(HANDOFFS, 'index.json'), 'utf8'));
  } catch {}
  const own = transcriptFor(process.cwd());                // never hand a chat its own handoff back
  list = list.filter((item) => !own || item.session !== path.basename(own, '.jsonl') || list.length === 1);
  const number = parseInt(process.argv[3], 10);            // /graphify-resume 2 picks the second newest
  const pick = number > 0 ? list[number - 1] : list.find((item) => same(item.dir, process.cwd())) || list[0];
  if (!pick) return console.log('Graphify: kayitli sohbet ozeti yok. Eski sohbette /graphify-handoff yaz.');
  try {
    console.log(fs.readFileSync(path.join(HANDOFFS, `${pick.session}.md`), 'utf8'));
  } catch {
    return console.log('Graphify: ozet dosyasi okunamadi.');
  }
  const others = list.map((item, index) => ({ item, index })).filter((entry) => entry.item !== pick).slice(0, 3);
  if (others.length) console.log(`
[other recent chats: ${others.map((entry) => `${entry.index + 1}) ${entry.item.title}`).join(' | ')} - /graphify-resume <number> loads one]`);
}

const command = process.argv[2];
if (command === 'hook') {
  runHook();
} else if (command === 'handoff-auto') {
  runHandoffAuto();
} else if (command === 'handoff') {
  runHandoff();
} else if (command === 'resume') {
  runResume();
} else if (command === 'recall-prompt') {
  runRecallPrompt();
} else if (command === 'backfill') {
  const sections = [];
  for (const name of fs.readdirSync(NOTES).filter((n) => n.endsWith('.auto.md'))) {
    for (const part of readSections(path.join(NOTES, name))) {
      const session = (part.match(/<!-- session (\S+) -->/) || [])[1];
      const dir = ((part.match(/\nfolder: (.+)/) || [])[1] || '').trim();
      if (session && dir) sections.push({ session, dir });
    }
  }
  let done = 0;
  for (const { session, dir } of sections.reverse()) {
    const transcript = path.join(os.homedir(), '.claude', 'projects', encoded(dir), `${session}.jsonl`);
    if (!fs.existsSync(transcript)) continue;
    try { writeMemory(buildHandoff(transcript, dir), session, dir); done++; } catch (error) { log(`backfill ${session}: ${error.message}`); }
  }
  console.log(`rebuilt ${done} of ${sections.length} chats`);
} else if (command === 'read') {
  const known = new Set();
  try {
    for (const name of fs.readdirSync(NOTES).filter((n) => n.endsWith('.auto.md'))) {
      for (const part of readSections(path.join(NOTES, name))) {
        const session = (part.match(/<!-- session (\S+) -->/) || [])[1];
        if (session) known.add(session);
      }
    }
  } catch {}
  const want = (process.argv[3] || '').trim();
  const root = path.join(os.homedir(), '.claude', 'projects');
  const files = [];
  for (const d of fs.existsSync(root) ? fs.readdirSync(root) : []) {
    const full = path.join(root, d);
    try { for (const f of fs.readdirSync(full)) if (f.endsWith('.jsonl')) files.push(path.join(full, f)); } catch {}
  }
  let done = 0, skipped = 0;
  for (const file of files.sort((a, b) => fs.statSync(a).mtimeMs - fs.statSync(b).mtimeMs)) {
    const session = path.basename(file, '.jsonl');
    if (want && want !== 'all' && !session.startsWith(want)) continue;
    if (!want && known.has(session)) { skipped++; continue; }
    let dir = null;
    try {
      const fd = fs.openSync(file, 'r'), buf = Buffer.alloc(256 * 1024), n = fs.readSync(fd, buf, 0, buf.length, 0);
      fs.closeSync(fd);
      for (const line of buf.toString('utf8', 0, n).split('\n')) {
        if (!line.includes('"cwd"')) continue;
        try { const r = JSON.parse(line); if (typeof r.cwd === 'string') { dir = r.cwd; break; } } catch {}
      }
    } catch {}
    if (!dir) continue;
    try { writeMemory(buildHandoff(file, dir), session, dir); done++; } catch (error) { log(`read ${session}: ${error.message}`); }
  }
  console.log(`Graphify: ${done} eski sohbet hafizaya eklendi${skipped ? `, ${skipped} zaten vardi` : ''}. Artik her mesajda bunlar da hatirlanir.`);
} else if (command === 'precompact') {
  runPrecompact();
} else if (command === 'worker') {
  runWorker(process.argv[3] || process.cwd());
} else if (command === 'enable') {
  fs.rmSync(OFF_FLAG, { force: true });
  console.log('Graphify Auto: ACIK');
} else if (command === 'disable') {
  fs.mkdirSync(DIR, { recursive: true });
  fs.writeFileSync(OFF_FLAG, '');
  console.log('Graphify Auto: KAPALI');
} else if (command === 'status') {
  console.log(`Graphify Auto: ${isOn() ? 'ACIK' : 'KAPALI'}`);
} else {
  console.error('usage: node graphify-auto.js hook|worker <dir>|handoff|resume|enable|disable|status');
  process.exit(1);
}
