---
name: together
description: "Shared claude usage board (kimclaudesikiyor): who uses most, token stats."
---

# together

every stop hook sends this pc's claude code stats to kimclaudesikiyor.vercel.app/api/push, at most every 10 minutes. the server checks every push (invite code, per-device token, consistency and growth limits); rejected pushes are logged in `log.txt`. counting starts when the skill was installed (`~/.claude/together/start`).

- send now: `node ~/.claude/together/together.js push -v`
- site link with the key: `node ~/.claude/together/together.js link` (only prints it, never opens a browser; open it yourself once, the browser keeps the key, everyone else sees a black page)
- raw numbers: `node ~/.claude/together/together.js stats`
- first time: a one-time invite code from the board owner, then `node ~/.claude/together/together.js join <code>` (or `node install.js <code>`); no github account needed; failures go to `~/.claude/together/log.txt`
- name comes from the windows account full name, else the user name
