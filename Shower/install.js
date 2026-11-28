#!/usr/bin/env node
// Installs Shower for the current user:
//   - copies shower.js to ~/.claude/shower/
//   - registers its hooks (after each answer, at each prompt) and, if no status line is set, its status line
//   - creates /shower-enable and /shower-disable
// Safe to run again.

const fs = require('fs');
const os = require('os');
const path = require('path');

const claudeDir = path.join(os.homedir(), '.claude');
const dir = path.join(claudeDir, 'shower');
const script = path.join(dir, 'shower.js');
const scriptArg = script.split(path.sep).join('/');
const settingsFile = path.join(claudeDir, 'settings.json');

fs.mkdirSync(dir, { recursive: true });
fs.copyFileSync(path.join(__dirname, 'shower.js'), script);

const tick = String.fromCharCode(96);
for (const [action, description] of [['enable', 'Shower ac'], ['disable', 'Shower kapat']]) {
  const skillDir = path.join(claudeDir, 'skills', `shower-${action}`);
  fs.mkdirSync(skillDir, { recursive: true });
  fs.writeFileSync(
    path.join(skillDir, 'SKILL.md'),
    ['---', `name: shower-${action}`, `description: "${description}"`, 'disable-model-invocation: true', '---', '', `!${tick}node "${scriptArg}" ${action}${tick}`, '', 'Reply with only the line printed above. Do nothing else.', ''].join('\n')
  );
}
// /usage-now: the plan meters with one decimal, estimated (shower.js now)
fs.mkdirSync(path.join(claudeDir, 'skills', 'usage-now'), { recursive: true });
fs.writeFileSync(
  path.join(claudeDir, 'skills', 'usage-now', 'SKILL.md'),
  ['---', 'name: usage-now', 'description: "Plan limits with one decimal (estimate)"', 'disable-model-invocation: true', '---', '', `!${tick}node "${scriptArg}" now${tick}`, '', "Reply with the lines printed above as they are, then one line in the user's language: the server only gives whole percents, so these are estimates from local use.", ''].join('\n')
);

const settings = fs.existsSync(settingsFile) ? JSON.parse(fs.readFileSync(settingsFile, 'utf8')) : {};
settings.hooks = settings.hooks || {};
for (const [event, mode] of [['Stop', 'stop'], ['UserPromptSubmit', 'prompt']]) {
  const groups = (settings.hooks[event] = settings.hooks[event] || []);
  if (!groups.some((group) => (group.hooks || []).some((hook) => String(hook.command || '').includes('shower.js')))) {
    groups.push({ hooks: [{ type: 'command', command: `node "${scriptArg}" ${mode}`, timeout: 15 }] });
  }
}
// Plan limits: scripts get no usage source in the desktop app, but an mcp_tool hook can call the app's own get_usage
// tool and Claude Code writes the answer into the transcript, where shower.js reads it. Taken when an answer ends
// (Stop) and at the turn's first plan update (PreToolUse on update_plan; the app refuses mcp_tool hooks when a message is sent,
// and a reading before every tool call made every step wait on the app).
const usageHook = { type: 'mcp_tool', server: 'ccd_session_mgmt', tool: 'get_usage', input: { session_id: 'self' }, timeout: 10 };
const planTool = 'mcp__ccd_turn__update_plan';
for (const group of settings.hooks.PreToolUse || []) if (group.matcher === '*' && (group.hooks || []).some((hook) => hook.type === 'mcp_tool' && hook.tool === 'get_usage')) group.matcher = planTool;
for (const [event, matcher] of [['Stop', null], ['PreToolUse', planTool]]) {
  const groups = (settings.hooks[event] = settings.hooks[event] || []);
  if (!groups.some((group) => (group.hooks || []).some((hook) => hook.type === 'mcp_tool' && hook.tool === 'get_usage'))) {
    groups.unshift(matcher ? { matcher, hooks: [usageHook] } : { hooks: [usageHook] });
  }
}
if (!settings.statusLine) settings.statusLine = { type: 'command', command: `node "${scriptArg}" statusline` };
// Show the lines as an app notice, not as an extra reply (that would re-read the whole chat every answer).
fs.writeFileSync(path.join(dir, 'notice'), '');
fs.writeFileSync(`${settingsFile}.tmp`, `${JSON.stringify(settings, null, 2)}\n`);
fs.renameSync(`${settingsFile}.tmp`, settingsFile);

console.log(`Shower: ${scriptArg}`);
console.log("Commands: /shower-enable, /shower-disable, /usage-now");
