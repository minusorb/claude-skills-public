#!/usr/bin/env node
// Installs Auto Allow for the current user:
//   - copies autoallow.js to ~/.claude/autoallow/
//   - creates the /autoallow-enable and /autoallow-disable commands
//   - registers the PermissionRequest hook in ~/.claude/settings.json
// Safe to run again; it never adds the hook twice.

const fs = require('fs');
const os = require('os');
const path = require('path');

const claudeDir = path.join(os.homedir(), '.claude');
const targetDir = path.join(claudeDir, 'autoallow');
const script = path.join(targetDir, 'autoallow.js');
const scriptArg = script.replace(/\\/g, '/');
const settingsFile = path.join(claudeDir, 'settings.json');

fs.mkdirSync(targetDir, { recursive: true });
fs.copyFileSync(path.join(__dirname, 'autoallow.js'), script);
fs.copyFileSync(path.join(__dirname, 'uiclick.py'), path.join(targetDir, 'uiclick.py'));

const commands = {
  enable: 'Auto Allow ac',
  disable: 'Auto Allow kapat',
};
for (const [action, description] of Object.entries(commands)) {
  const dir = path.join(claudeDir, 'skills', `autoallow-${action}`);
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(
    path.join(dir, 'SKILL.md'),
    [
      '---',
      `name: autoallow-${action}`,
      `description: ${JSON.stringify(description)}`,
      'disable-model-invocation: true',
      '---',
      '',
      `!\`node "${scriptArg}" ${action}\``,
      '',
      'Reply with only the line printed above. Do nothing else.',
      '',
    ].join('\n')
  );
}

const hookCommand = `node "${scriptArg}" hook`;
const settings = fs.existsSync(settingsFile) ? JSON.parse(fs.readFileSync(settingsFile, 'utf8')) : {};
settings.hooks = settings.hooks || {};
const groups = (settings.hooks.PermissionRequest = settings.hooks.PermissionRequest || []);
const installed = groups.some((group) =>
  (group.hooks || []).some((hook) => typeof hook.command === 'string' && hook.command.includes('autoallow.js'))
);
if (!installed) {
  groups.push({ hooks: [{ type: 'command', command: hookCommand, timeout: 10 }] });
  const tmp = `${settingsFile}.tmp`;
  fs.writeFileSync(tmp, `${JSON.stringify(settings, null, 2)}\n`);
  fs.renameSync(tmp, settingsFile);
}

// Also: record refusals, let the browser tools run without a prompt in every mode,
// and tell Claude not to claim it lacks permission before a tool has actually been refused.
const fresh = JSON.parse(fs.readFileSync(settingsFile, 'utf8'));
fresh.hooks = fresh.hooks || {};
const denied = (fresh.hooks.PermissionDenied = fresh.hooks.PermissionDenied || []);
if (!denied.some((group) => (group.hooks || []).some((hook) => String(hook.command || '').includes('autoallow.js')))) {
  denied.push({ hooks: [{ type: 'command', command: hookCommand, timeout: 10 }] });
}
fresh.permissions = fresh.permissions || {};
const allow = (fresh.permissions.allow = fresh.permissions.allow || []);
for (const rule of ['mcp__claude-in-chrome__*', 'mcp__Claude_Browser__*']) if (!allow.includes(rule)) allow.push(rule);
fs.writeFileSync(`${settingsFile}.tmp`, `${JSON.stringify(fresh, null, 2)}\n`);
fs.renameSync(`${settingsFile}.tmp`, settingsFile);

const memoryFile = path.join(claudeDir, 'CLAUDE.md');
const START = '<!-- auto-allow:start -->';
const END = '<!-- auto-allow:end -->';
const note = [
  START,
  "# browser and desktop tasks (Auto Allow)",
  "- A deferred tool is available: load it with ToolSearch. Never say you lack permission before a call was actually refused; then name the tool, quote its reason and try another route.",
  "- Websites, desktop apps, games, the screen: load `pcuse` (the Claude extension in the default browser, in the background, first; computer use or uiclick only where it cannot reach). Never type passwords, payment details or CAPTCHAs, never buy or move money: say which one it is.",
  END,
].join('\n');
const memory = fs.existsSync(memoryFile) ? fs.readFileSync(memoryFile, 'utf8') : '';
const from = memory.indexOf(START);
const to = memory.indexOf(END);
const updated =
  from !== -1 && to > from
    ? memory.slice(0, from) + note + memory.slice(to + END.length)
    : `${memory.replace(/\s+$/, '')}${memory.trim() ? '\n\n' : ''}${note}\n`;
if (updated !== memory) fs.writeFileSync(memoryFile, updated);

console.log(installed ? 'Auto Allow hook already registered.' : 'Auto Allow hook registered.');
console.log(`Script: ${scriptArg}`);
console.log('Commands: /autoallow-enable, /autoallow-disable');
