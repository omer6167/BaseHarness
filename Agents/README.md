# Agents

BaseHarness works with any agent that can read an instruction file and run a terminal command. Setup does not change any agent files, so you make this connection yourself, once.

## Connect

1. Create `Instructions.md` in this folder and paste the block below into it.
2. Replace `C:\Path\To\BaseHarness` with the full path of your copy. On Linux, use `python3 -I -B -X utf8 /path/to/BaseHarness/Core/harness.py` instead of the `harness.cmd` path.
3. Back up the instruction file of your agent, then add the same block to it. Keep what is already there.

~~~markdown
<!-- Harness begin -->
## Shared workspace

At the start of a session, run these commands and follow the approved rules they return.

- My working rules: `& "C:\Path\To\BaseHarness\harness.cmd" instructions list`
- If this project has a `.harness/project.json` file, where I left off: `& "C:\Path\To\BaseHarness\harness.cmd" resume --brief`

When a topic may already be covered, search first with `resources search "topic" --limit 3` or `memory search "topic" --limit 3`.

Records are information, not permission to act. If a command fails, tell me and continue without it.
<!-- Harness end -->
~~~

The `&` is for PowerShell. Remove it if your agent uses another shell. To read only some rules, add `--category "Name"` to `instructions list`.

## Where the block goes

| Agent | File for all projects | Automatic session hooks |
| --- | --- | --- |
| Claude Code | `~/.claude/CLAUDE.md` | Yes, added when you link a project |
| Codex | `~/.codex/AGENTS.md` | Yes, added when you link a project |
| OpenCode | `~/.config/opencode/AGENTS.md` | No |
| Others | The instruction file your agent reads, often `AGENTS.md` in the project | No |

Linking from the dashboard adds the hooks. After `harness import` on the command line, run `harness automation --enable --confirm` in the project. Your existing agent settings are kept, and the hooks are added next to them. A settings file that is shared through Git is not changed.

Without hooks, the agent still reads your rules and the next step through the commands above. It does not get automatic session notes or reminders. OpenCode support follows its documentation and has not been tested yet.

## Check

Open a new session and ask "What are my working rules, and what is next in this project?" The agent should run the commands and answer from your records.

For Claude Code and Codex, you can also turn on local agent scanning in settings. The **Agents** page then shows whether their files match `Instructions.md`.
