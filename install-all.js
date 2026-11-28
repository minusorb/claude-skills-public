const fs = require('fs');
const os = require('os');
const path = require('path');
const { execSync, spawnSync } = require('child_process');

const root = __dirname;
const home = os.homedir();
const claude = path.join(home, '.claude');
const win = process.platform === 'win32';
const has = (cmd) => spawnSync(win ? 'where' : 'which', [cmd], { stdio: 'ignore' }).status === 0;
const run = (cmd) => { try { execSync(cmd, { stdio: 'inherit' }); return true; } catch { return false; } };
const done = [], failed = [];

const tools = [['git', 'Git.Git'], ['gh', 'GitHub.cli'], ['python', 'Python.Python.3.12']];
for (const [cmd, id] of tools) {
  if (has(cmd)) continue;
  if (win && has('winget')) run(`winget install -e --id ${id} --silent --accept-package-agreements --accept-source-agreements`);
  (has(cmd) ? done : failed).push(`${cmd} ${has(cmd) ? 'installed' : 'missing, install it and run again'}`);
}
if (has('python')) run('python -m pip install --quiet --upgrade graphifyy');
if (has('gh')) run('gh auth setup-git');
let login = '';
try { login = execSync('gh api user --jq .login', { encoding: 'utf8' }).trim(); } catch {}

const order = ['Auto Allow', 'Graphify', 'Superpowers', 'Advanced Design', 'Better Modelling', 'Shower', 'Together', 'Minusclaude', 'RTK'];
for (const name of order) {
  const file = path.join(root, name, 'install.js');
  if (!fs.existsSync(file)) continue;
  const r = spawnSync(process.execPath, [file], { cwd: path.dirname(file), stdio: 'inherit' });
  (r.status === 0 ? done : failed).push(name);
}

const mem = path.join(root, 'Memory');
if (fs.existsSync(mem) && login === 'minusorb') {
  const key = home.replace(/[:\\/.\s_]/g, '-');
  const target = path.join(claude, 'projects', key, 'memory');
  fs.mkdirSync(target, { recursive: true });
  for (const f of fs.readdirSync(mem)) {
    if (f === 'CLAUDE.md') continue;
    fs.copyFileSync(path.join(mem, f), path.join(target, f));
  }
  const md = path.join(mem, 'CLAUDE.md');
  if (fs.existsSync(md)) {
    const dest = path.join(claude, 'CLAUDE.md');
    if (fs.existsSync(dest)) fs.copyFileSync(dest, dest + '.bak');
    fs.writeFileSync(dest, fs.readFileSync(md, 'utf8').split('C:/Users/ladr0k').join(home.split(path.sep).join('/')).split('C:\\Users\\ladr0k').join(home));
  }
  done.push('memory + CLAUDE.md');
}

console.log(`\nok: ${done.join(', ')}`);
if (failed.length) console.log(`failed: ${failed.join(', ')}`);
console.log('open a new chat to use them. bypass as the default mode is set by hand in Settings -> Claude Code.');
