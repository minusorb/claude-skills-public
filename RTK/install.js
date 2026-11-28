// RTK (rtk-ai/rtk, Apache-2.0 "oss" build): condenses shell command output before it reaches Claude.
// Downloads the latest release, checks its sha256, puts rtk in ~/.local/bin, registers the Bash hook.
// Safe to run again.
const fs = require('fs');
const os = require('os');
const path = require('path');
const crypto = require('crypto');
const { spawnSync } = require('child_process');

const home = os.homedir();
const bin = path.join(home, '.local', 'bin');
const win = process.platform === 'win32';
const exe = path.join(bin, win ? 'rtk.exe' : 'rtk');
const targets = { win32: 'x86_64-pc-windows-msvc.zip', darwin: (process.arch === 'arm64' ? 'aarch64' : 'x86_64') + '-apple-darwin.tar.gz', linux: 'x86_64-unknown-linux-musl.tar.gz' };

async function get(url) {
  const r = await fetch(url, { headers: { 'User-Agent': 'claude-skills-installer' } });
  if (!r.ok) throw new Error(url + ' -> ' + r.status);
  return r;
}

async function download() {
  const rel = await (await get('https://api.github.com/repos/rtk-ai/rtk/releases/latest')).json();
  const name = 'rtk-oss-' + targets[process.platform];
  const asset = rel.assets.find(a => a.name === name);
  const sums = rel.assets.find(a => a.name === 'checksums.txt');
  if (!asset || !sums) throw new Error('no ' + name + ' in ' + rel.tag_name);
  const data = Buffer.from(await (await get(asset.browser_download_url)).arrayBuffer());
  const want = (await (await get(sums.browser_download_url)).text()).split('\n').find(l => l.includes(name));
  const have = crypto.createHash('sha256').update(data).digest('hex');
  if (!want || !want.startsWith(have)) throw new Error('checksum mismatch for ' + name);
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'rtk-'));
  const archive = path.join(tmp, name);
  fs.writeFileSync(archive, data);
  const r = win
    ? spawnSync('powershell', ['-NoProfile', '-Command', `Expand-Archive -Force '${archive}' '${tmp}'`], { stdio: 'inherit' })
    : spawnSync('tar', ['-xzf', archive, '-C', tmp], { stdio: 'inherit' });
  if (r.status !== 0) throw new Error('could not unpack ' + name);
  fs.mkdirSync(bin, { recursive: true });
  fs.copyFileSync(path.join(tmp, win ? 'rtk.exe' : 'rtk'), exe);
  if (!win) fs.chmodSync(exe, 0o755);
  console.log('rtk ' + rel.tag_name + ' -> ' + exe);
}

(async () => {
  if (!fs.existsSync(exe)) await download();
  // instructions file (@RTK.md in CLAUDE.md), no settings patch: the hook is added below with the full path
  spawnSync(exe, ['init', '-g', '--no-patch'], { stdio: 'ignore' });
  const file = path.join(home, '.claude', 'settings.json');
  let s = {};
  try { s = JSON.parse(fs.readFileSync(file, 'utf8')); } catch {}
  s.hooks = s.hooks || {};
  s.hooks.PreToolUse = s.hooks.PreToolUse || [];
  if (!JSON.stringify(s.hooks.PreToolUse).includes('hook claude')) {
    s.hooks.PreToolUse.push({ matcher: 'Bash', hooks: [{ type: 'command', command: '"' + exe.split(path.sep).join('/') + '" hook claude' }] });
    fs.writeFileSync(file, JSON.stringify(s, null, 2));
  }
  console.log('RTK hook registered. Restart Claude Code; `rtk gain` shows the savings.');
})().catch(e => { console.error('RTK install failed: ' + e.message); process.exit(1); });
