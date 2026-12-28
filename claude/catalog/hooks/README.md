# Available Hooks

These hooks are NOT installed globally. Add them to a project's `.claude/settings.json` when needed.

## Web/Application Development

| Hook | Trigger | Use when |
|------|---------|----------|
| `typecheck.sh` | PostToolUse/Edit | TypeScript projects - runs tsc after each .ts/.tsx edit |
| `post-edit-format.sh` | PostToolUse/Edit | JS/TS/Python projects with Biome, Prettier, or Ruff |
| `console-log-check.sh` | Stop | JS/TS projects - warns about console.log before commit |
| `tmux-reminder.sh` | PreToolUse/Bash | Long-running commands outside tmux |

## Installation

Copy the needed hook scripts into your project's `.claude/hooks/` directory (or reference `<agent-config>/claude/catalog/hooks/...`) and wire them in `.claude/settings.json`:

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit",
        "hooks": [
          {
            "type": "command",
            "command": "<agent-config>/claude/catalog/hooks/post-edit-format.sh"
          },
          {
            "type": "command",
            "command": "<agent-config>/claude/catalog/hooks/typecheck.sh"
          }
        ]
      }
    ]
  }
}
```
