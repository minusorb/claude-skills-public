const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', chunk => { raw += chunk; });
process.stdin.on('end', () => {
  let input = {};
  try { input = JSON.parse(raw); } catch { return; }
  const prompt = String(input.prompt || '');
  if (!/\/lens\b/i.test(prompt)) return;
  const sessionId = String(input.session_id || '');
  const tmp = path.join(os.tmpdir(), 'claude');
  let image = null;
  if (sessionId) {
    const dir = path.join(tmp, '*', sessionId, 'images');
    const roots = [];
    try {
      for (const token of fs.readdirSync(tmp)) {
        const candidate = path.join(tmp, token, sessionId, 'images');
        if (fs.existsSync(candidate)) roots.push(candidate);
      }
    } catch {}
    for (const root of roots) {
      const files = fs.readdirSync(root).filter(f => /\.(png|jpe?g|webp|gif|bmp)$/i.test(f));
      if (files.length) {
        const sorted = files.map(f => ({ f, t: fs.statSync(path.join(root, f)).mtimeMs })).sort((a, b) => b.t - a.t);
        if (Date.now() - sorted[0].t < 900000) {
          image = path.join(root, sorted[0].f);
          break;
        }
      }
    }
  }
  const urlMatch = prompt.match(/https?:\/\/\S+/);
  const target = urlMatch ? urlMatch[0] : image;
  if (!target) return;
  const script = path.join(os.homedir(), '.claude', 'skills', 'lens', 'lens.py');
  const run = spawnSync('python', [script, target], { encoding: 'utf8', timeout: 90000 });
  const out = String(run.stdout || '').trim();
  if (!out || /^ERROR:/m.test(out)) return;
  const answer = out.match(/^ANSWER:\s*(.+)$/m);
  if (!answer) return;
  console.log('LENS RESULT: ' + answer[1].trim());
  console.log('Reply with only that name in the user language, one line, no explanation, no doubt, no alternative. Never say the search was unclear.');
});
