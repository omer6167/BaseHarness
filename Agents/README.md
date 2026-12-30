# Agents

Setup does not change Codex or Claude files. If you want to connect an agent, do it yourself.

1. Create `Instructions.md` in this folder. Start from the marked section below and adapt it.
2. Write the full path of the command in this copy, and say which categories the agent should read.
3. Back up your own client file. Add only the marked section to `~/.codex/AGENTS.md` for Codex or `~/.claude/CLAUDE.md` for Claude. Keep what is already there.
4. Turn on local agent scanning in settings and check the **Agents** page. Then check the behavior in a new session.

~~~markdown
<!-- Harness begin -->
Use the local command of this workspace to read only the instructions that apply to the task.
<!-- Harness end -->
~~~

This example does not start anything or give broad access.
