const fs = require('fs');
const os = require('os');
const path = require('path');

const NAME = 'lens';
const SCRIPT = 'lens.py';
const HOOK = 'lens-hook.js';
const dir = path.join(os.homedir(), '.claude', 'skills', NAME);
const home = os.homedir().split(path.sep).join('/');
const hookCommand = 'node "C:/Users/ladr0k/.claude/skills/lens/lens-hook.js"';

fs.mkdirSync(dir, { recursive: true });
for (const file of [SCRIPT, HOOK]) {
  fs.copyFileSync(path.join(__dirname, file), path.join(dir, file));
}
const skill = fs.readFileSync(path.join(__dirname, 'SKILL.md'), 'utf8').split('C:/Users/ladr0k').join(home);
fs.writeFileSync(path.join(dir, 'SKILL.md'), skill);

const settingsPath = path.join(os.homedir(), '.claude', 'settings.json');
if (fs.existsSync(settingsPath)) {
  const settings = JSON.parse(fs.readFileSync(settingsPath, 'utf8'));
  settings.hooks = settings.hooks || {};
  settings.hooks.UserPromptSubmit = settings.hooks.UserPromptSubmit || [];
  const found = settings.hooks.UserPromptSubmit.some(entry =>
    (entry.hooks || []).some(h => String(h.command || '').includes('lens-hook.js'))
  );
  if (!found) {
    settings.hooks.UserPromptSubmit.push({
      hooks: [{ type: 'command', command: hookCommand.split('C:/Users/ladr0k').join(home), timeout: 90 }]
    });
    fs.copyFileSync(settingsPath, settingsPath + '.bak-lens');
    fs.writeFileSync(settingsPath, JSON.stringify(settings, null, 2) + '\n');
  }
}

console.log(`/${NAME}: ${dir.split(path.sep).join('/')}`);
