---
name: playwright-skill-v2
description: Browser automation for web projects using playwright-cli. Use when testing web apps, automating browser tasks, form filling, screenshot capturing, responsive design checks, UX validation, or complex login flow automation.
version: 2.0.0
allowed-tools: Bash(playwright-cli:*), Bash(bin/open), Bash(bin/close), Bash(bin/click-css), Bash(bin/fill-css), Bash(bin/upload), Bash(bin/auth-save), Bash(bin/auth-load), Bash(bin/context), Bash(bin/inject-capture), Bash(bin/cache-query)
---

# Playwright Skill v2
Browser automation using `playwright-cli` (Microsoft's official Playwright CLI). No daemon management required — the browser starts and stops automatically.

## 1. Session Startup & Isolation
Always start with `bin/open` (not bare `playwright-cli open`):
```bash
bin/open --headed
playwright-cli goto <url>
```

Session isolation: When CLAUDE_SESSION_ID is set, each agent gets its own session. Parallel agents never interfere.

Before opening, check if you already have one:
```bash
playwright-cli list    # see all open sessions
```

At the end of a task, clean up with:
```bash
bin/close
```

## 2. Reading Snapshots
After every command, stdout contains a link to the current accessibility tree snapshot. Always read the snapshot file to see what's on the page:
```
Read .playwright-cli/page-<timestamp>.yml
```

The snapshot contains all interactive elements with [ref=eN] identifiers used for clicking, filling, and hovering.

## 3. Core Commands
### Navigation
```bash
playwright-cli goto <url>          # navigate to URL
playwright-cli go-back             # browser back
playwright-cli go-forward          # browser forward
playwright-cli reload              # reload page
```

### Interacting with Elements (use ref from snapshot)
```bash
playwright-cli click <ref>         # click element
playwright-cli fill <ref> <value>  # fill input (clears first)
playwright-cli type <text>         # type text (appends)
playwright-cli press <key>         # press key: Enter, Tab, Escape, Control+A
playwright-cli hover <ref>         # hover to reveal menus/tooltips
playwright-cli select <ref> <val>  # select dropdown option
```

### Observation
```bash
playwright-cli snapshot            # capture accessibility tree
playwright-cli screenshot          # take screenshot
```

### Dialogs
```bash
playwright-cli dialog-accept       # accept alert/confirm/prompt
playwright-cli dialog-dismiss      # dismiss dialog
```

## 4. Recovery
| Problem | Solution |
|---------|----------|
| Browser stuck / daemon hung | playwright-cli kill-all then bin/open --headed |
| No session open | bin/open --headed |
| Auth expired | bin/auth-load <profile> then reload |
| Element ref not found | playwright-cli snapshot then read new snapshot |
