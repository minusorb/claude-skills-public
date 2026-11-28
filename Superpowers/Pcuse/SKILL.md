---
name: pcuse
description: "Do anything on this PC: apps, games, windows, settings"
argument-hint: "<what to do>"
---

Do `$ARGUMENTS` on this computer, start to finish, without handing steps back to the user.

Pick the fastest route that works, in this order:
1. **Shell first** (PowerShell / Bash): open apps (`start "" "<path or app>"`), move/resize/restore windows (user32 `ShowWindow` / `SetForegroundWindow` on the process's `MainWindowHandle`), files, downloads you were asked for, system info, audio volume, processes. No screenshots needed for these.
2. **Websites** (open, click, read, one-click sign-in steps like OAuth `Authorize` / `Copy Code`): the Claude extension, in the background, never the mouse or the user's screen. Load in one ToolSearch call: `select:mcp__claude-in-chrome__list_connected_browsers,mcp__claude-in-chrome__tabs_context_mcp,mcp__claude-in-chrome__tabs_create_mcp,mcp__claude-in-chrome__navigate,mcp__claude-in-chrome__computer,mcp__claude-in-chrome__find,mcp__claude-in-chrome__read_page,mcp__claude-in-chrome__get_page_text`; work in a new tab. The extension lives in the user's default browser (read it: `HKCU\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice` ProgId) with their sign-ins; open links with `Start-Process` (the default handler), never a hard-coded Chrome.
   `list_connected_browsers` empty: fix it yourself. Missing from that browser profile's `Extensions/fcoeoabgfenejglbffodgkkbkcdhcgfn` -> open `https://chromewebstore.google.com/detail/fcoeoabgfenejglbffodgkkbkcdhcgfn` in it and add it. Installed -> run `<browser exe> chrome-extension://fcoeoabgfenejglbffodgkkbkcdhcgfn/options.html`; a Log in screen means its session expired: click Log in (claude.ai stays signed in), then list again. Never use the built-in browser pane for anything that needs the user's sign-ins.
3. **Desktop apps and games**: computer use. Load it (`ToolSearch "computer-use"`, max 30), then one `request_access` with every app the task needs. A window owned by a helper process (Discord Canary -> `discordcanary.exe`, Steam -> `steamwebhelper.exe`) needs that exact basename too; the screenshot note names it. The taskbar and desktop need "File Explorer"; restoring a minimized window from PowerShell avoids that grant.
   The user approves each app once per session in the Claude app's own dialog; no hook or setting can skip it.
   Open apps (Roblox Studio, Blender, games) from the shell, not by clicking. When a task will need the screen, ask for every app in ONE `request_access` at the start (the user may go AFK), then never again that session.
   **uiclick** (real mouse, no app consent) only where the extension cannot reach: browser UI, extension pages, OS dialogs, while Auto Allow is on (`node ~/.claude/autoallow/autoallow.js status`). Screenshot (`python -c "from PIL import ImageGrab;ImageGrab.grab().save(r'<scratchpad>\s.png')"`), `python ~/.claude/autoallow/uiclick.py click <x> <y> "<browser name>"` (match by app name: the title follows the active tab), screenshot again. It glides and rests 1.2 s before clicking because consent buttons reject instant clicks ("Too soon"); still shown -> wait, click once more. Read the clipboard in the same script right after `Copy Code`, never with a watcher. A page that needs a password: say that one step is theirs and stop there.
4. Batch predictable steps in `computer_batch`, screenshot at the end of each batch, zoom to read small text.

Rules:
- Never say you cannot or have no permission before a tool call was actually refused; then name the tool and its reason and try the next route.
- A message, post or email goes only where the user said; if they named no recipient, use the chat that is already open only when it is clearly theirs for this (their own results channel or DM), else ask once.
- Never type passwords or payment details, buy anything, move money or solve CAPTCHAs: say which one it is.
- Shutting down, restarting or signing out: use a delay (`shutdown /s /t 120`) and tell the user `shutdown /a` cancels it.
- Finish with a screenshot (or the command output) that shows it is done.
