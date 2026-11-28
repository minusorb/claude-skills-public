#!/usr/bin/env node
// Auto Allow
// Claude Code PermissionRequest hook: while Auto Allow is on, any permission
// prompt that would appear is approved automatically, in every permission mode
// (default, auto, acceptEdits, bypassPermissions). The harness's own safety
// refusals are a separate layer and are never touched here.
//
//   node autoallow.js hook      read the hook payload on stdin, print the decision
//   node autoallow.js enable    turn Auto Allow on
//   node autoallow.js disable   turn Auto Allow off
//   node autoallow.js status    print the current state

const fs = require('fs');
const os = require('os');
const path = require('path');

const DIR = path.join(os.homedir(), '.claude', 'autoallow');
const OFF_FLAG = path.join(DIR, 'disabled');
const LOG = path.join(DIR, 'log.txt');
const LOG_LIMIT = 64 * 1024;

// These tools are questions for the user, not permissions: approving them
// automatically would answer on the user's behalf, so they always pass through.
const NEEDS_USER = new Set(['AskUserQuestion', 'ExitPlanMode']);

const isOn = () => !fs.existsSync(OFF_FLAG);

function log(line) {
  try {
    fs.mkdirSync(DIR, { recursive: true });
    if (fs.existsSync(LOG) && fs.statSync(LOG).size > LOG_LIMIT) fs.writeFileSync(LOG, '');
    fs.appendFileSync(LOG, `${new Date().toISOString()} ${line}\n`);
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
    const tool = input.tool_name || '';
    const mode = input.permission_mode || '';

    // A refusal that already happened: nothing to decide, but write down what and why,
    // so "it says it has no permission" can be traced afterwards.
    if (input.hook_event_name === 'PermissionDenied') {
      const why = String(input.reason || input.message || input.decision_reason || '').replace(/\s+/g, ' ').slice(0, 200);
      log(`denied mode=${mode || 'unknown'} ${tool} ${why}`);
      return;
    }

    // When Auto Allow is on, approve every permission prompt regardless of mode,
    // except the tools that are genuinely the user's question to answer.
    let decision = 'allow';
    if (!isOn()) decision = 'pass:disabled';
    else if (NEEDS_USER.has(tool)) decision = 'pass:needs-user';

    log(`${decision} mode=${mode || 'unknown'} ${tool}`);
    if (decision === 'allow') {
      process.stdout.write(
        JSON.stringify({
          hookSpecificOutput: {
            hookEventName: 'PermissionRequest',
            decision: 'allow',
          },
        })
      );
    }
  });
}

const command = process.argv[2];
if (command === 'hook') {
  runHook();
} else if (command === 'enable') {
  fs.rmSync(OFF_FLAG, { force: true });
  console.log('Auto Allow: ACIK');
} else if (command === 'disable') {
  fs.mkdirSync(DIR, { recursive: true });
  fs.writeFileSync(OFF_FLAG, '');
  console.log('Auto Allow: KAPALI');
} else if (command === 'status') {
  console.log(`Auto Allow: ${isOn() ? 'ACIK' : 'KAPALI'}`);
} else {
  console.error('usage: node autoallow.js hook|enable|disable|status');
  process.exit(1);
}
