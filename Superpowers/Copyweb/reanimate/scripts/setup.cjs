const { spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const here = __dirname;
const npm = process.platform === 'win32' ? 'npm.cmd' : 'npm';
const run = (cmd, args) => spawnSync(cmd, args, { cwd: here, stdio: 'inherit', shell: process.platform === 'win32' });
if (parseInt(process.versions.node, 10) < 22) { console.error('Node 22.6 or newer is required'); process.exit(1); }
if (!fs.existsSync(path.join(here, 'node_modules', 'playwright'))) {
  if (run(npm, ['install', '--no-audit', '--no-fund', '--silent']).status !== 0) process.exit(1);
}
const probe = spawnSync(process.execPath, ['-e', 'require("playwright").chromium.launch().then(b=>b.close()).then(()=>console.log("chromium ok"))'], { cwd: here, encoding: 'utf8' });
if (!/chromium ok/.test(probe.stdout || '')) {
  console.log('installing Chromium for Playwright (about 150 MB, once)...');
  if (run(npm.replace('npm', 'npx'), ['playwright', 'install', 'chromium']).status !== 0) process.exit(1);
}
console.log('ready: ' + here);
