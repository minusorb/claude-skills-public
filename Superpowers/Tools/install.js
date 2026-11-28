#!/usr/bin/env node
// Downloads and sets up the third-party tools the Superpowers skill routes to (rea-video, Obscura, Headroom, blender-mcp).
// Repos are shallow-cloned into ~/.claude/skills/superpowers/tools/. Every step is skipped when already done or when its prerequisite is missing.
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const win = process.platform === 'win32';
const dest = path.join(os.homedir(), '.claude', 'skills', 'superpowers', 'tools');
fs.mkdirSync(dest, { recursive: true });
const sh = (cmd, cwd) => spawnSync(cmd, { shell: true, stdio: 'inherit', cwd }).status === 0;
const has = (cmd) => spawnSync(win ? 'where' : 'which', [cmd], { stdio: 'ignore' }).status === 0;
const ok = [], skipped = [];

const repos = [['headroomlabs-ai/headroom', 'headroom'], ['h4ckf0r0day/obscura', 'obscura'], ['JuneYaooo/rea-video', 'rea-video'], ['ahujasid/mcp-for-blender', 'blender-mcp']];
for (const [repo, name] of repos) {
  const dir = path.join(dest, name);
  if (fs.existsSync(dir)) { ok.push(`${name} (already there)`); continue; }
  const cloned = (has('gh') && sh(`gh repo clone ${repo} "${dir}" -- --depth 1 -q`)) || (has('git') && sh(`git clone --depth 1 -q https://github.com/${repo}.git "${dir}"`));
  if (cloned) { fs.rmSync(path.join(dir, '.git'), { recursive: true, force: true }); ok.push(name); } else skipped.push(`${name} clone failed (need gh or git)`);
}

const rb = path.join(dest, 'roblox');
fs.mkdirSync(rb, { recursive: true });
for (const [repo, name] of [['nonlooped/roblox-suite', 'roblox-suite'], ['TabooHarmony/roblox-brain', 'roblox-brain'], ['brockmartin/roblox-game-skill', 'roblox-game-skill']]) {
  const dir = path.join(rb, name);
  if (fs.existsSync(dir)) continue;
  if ((has('gh') && sh(`gh repo clone ${repo} "${dir}" -- --depth 1 -q`)) || (has('git') && sh(`git clone --depth 1 -q https://github.com/${repo}.git "${dir}"`))) { fs.rmSync(path.join(dir, '.git'), { recursive: true, force: true }); ok.push(name); } else skipped.push(`${name} clone failed`);
}
const gd = path.join(rb, 'gamedev-roblox');
if (!fs.existsSync(gd)) {
  const tmp = path.join(rb, '_g');
  if ((has('gh') && sh(`gh repo clone gamedev-skills/awesome-gamedev-agent-skills "${tmp}" -- --depth 1 -q`)) || (has('git') && sh(`git clone --depth 1 -q https://github.com/gamedev-skills/awesome-gamedev-agent-skills.git "${tmp}"`))) {
    fs.mkdirSync(gd, { recursive: true });
    const base = path.join(tmp, 'skills', 'other-engines');
    for (const d of fs.readdirSync(base)) if (d.startsWith('roblox-')) fs.cpSync(path.join(base, d), path.join(gd, d), { recursive: true });
    fs.rmSync(tmp, { recursive: true, force: true });
    ok.push('gamedev-roblox');
  } else skipped.push('gamedev-roblox clone failed');
}
fs.copyFileSync(path.join(__dirname, 'roblox-INDEX.md'), path.join(rb, 'INDEX.md'));

const py = has('python') ? 'python' : has('python3') ? 'python3' : '';
if (py && fs.existsSync(path.join(dest, 'rea-video'))) {
  sh(`${py} -m pip install --quiet "${path.join(dest, 'rea-video')}"`) ? ok.push('rea-video cli') : skipped.push('rea-video pip install failed (needs ffmpeg and Python 3.10+ too)');
}

if (has('headroom')) ok.push('headroom cli (already there)');
else if (has('uv')) sh('uv tool install --python 3.13 "headroom-ai[all]"') ? ok.push('headroom cli') : skipped.push('headroom install failed');
else if (py) sh(`${py} -m pip install --quiet "headroom-ai[all]"`) ? ok.push('headroom cli') : skipped.push('headroom install failed');
else skipped.push('headroom needs uv or python');

const bin = path.join(dest, 'obscura', 'bin');
if (win && !fs.existsSync(path.join(bin, 'obscura.exe'))) {
  fs.mkdirSync(bin, { recursive: true });
  const zip = 'obscura-x86_64-windows-stealth.zip';
  const got = (has('gh') && sh(`gh release download -R h4ckf0r0day/obscura -p ${zip} --clobber`, bin)) || sh(`powershell -NoProfile -Command "Invoke-WebRequest -UseBasicParsing -Uri https://github.com/h4ckf0r0day/obscura/releases/latest/download/${zip} -OutFile ${zip}"`, bin);
  if (got && sh(`powershell -NoProfile -Command "Expand-Archive -Force '${zip}' '.'; Remove-Item '${zip}'"`, bin)) ok.push('obscura binary'); else skipped.push('obscura binary download failed');
} else if (!win) skipped.push('obscura: download the matching release from github.com/h4ckf0r0day/obscura/releases');

if (has('uvx') && has('claude')) {
  if (spawnSync('claude mcp get blender', { shell: true, stdio: 'ignore' }).status !== 0) sh('claude mcp add blender -s user -- uvx blender-mcp') ? ok.push('blender mcp server') : skipped.push('blender mcp registration failed');
  else ok.push('blender mcp server (already there)');
} else skipped.push('blender mcp needs uv and the claude cli');

if (win) {
  const root = path.join(process.env.APPDATA || '', 'Blender Foundation', 'Blender');
  const vers = fs.existsSync(root) ? fs.readdirSync(root).filter((v) => /^\d+\.\d+$/.test(v)).sort() : [];
  const addon = path.join(dest, 'blender-mcp', 'addon.py');
  if (vers.length && fs.existsSync(addon)) {
    const addons = path.join(root, vers[vers.length - 1], 'scripts', 'addons');
    fs.mkdirSync(addons, { recursive: true });
    fs.copyFileSync(addon, path.join(addons, 'blender_mcp_addon.py'));
    ok.push(`blender addon copied to Blender ${vers[vers.length - 1]} (enable "Interface: Blender MCP" in Preferences > Add-ons, then Connect in the N panel)`);
  } else skipped.push('blender addon: open Blender once, then run this again');
}

console.log(`tools ok: ${ok.join('; ')}`);
if (skipped.length) console.log(`tools skipped: ${skipped.join('; ')}`);
