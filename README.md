# BaseHarness

A small, local workspace that helps AI coding agents pick up a project where you left off. It keeps your working rules, notes, resources and skills in one folder, so you can move between chats and tools such as Claude Code and Codex without explaining everything again.

[Türkçe](README.tr.md)

**Status: early.** This is the empty skeleton of the private workspace I am moving my own projects to, and both are still changing. The dashboard is in English and Turkish. Command line messages and the two built-in agent skills are still in Turkish, and translating them is on the [roadmap](ROADMAP.md). It is developed on Windows 11. The test suite also passes on Linux. macOS has not been tried.

## The idea

- Repetitive mechanical work belongs to software.
- Work that needs judgment belongs to the AI.
- Product decisions belong to you.

Tell the agent what to protect. Let it choose how to solve the problem.

## Quick start

You need Python 3.10 or newer. There is nothing else to install.

1. Click **Use this template**, or download the repository into a private folder. You can give the folder any name.
2. On Windows, run **Setup.cmd**. It checks Python, gives this copy its own identity and opens the dashboard. After that, use **Panel.cmd**. The dashboard follows your browser language, and you can switch it in the bottom left corner.
3. Under **Projects**, link a project that is already a Git repository. You see what will be added before you confirm.
4. Click **Add record** and write your first rule. For example, "Run the related tests after changing code."

See [SETUP.md](SETUP.md) for the command line, Linux and agent connection.

## What happens in a linked project

BaseHarness reads the documents your project already has. It recognizes `AGENTS.md`, `ROADMAP.md`, `ARCHITECTURE.md` and a status file named `STATUS.md` or `DURUM.md`. The dashboard shows the next step and roadmap progress from those files. Your existing files are not changed, and nothing is committed or pushed.

Linking adds a `.harness` folder and, for Claude Code and Codex, local session settings that Git ignores.

## Folders

| Folder | Purpose |
| --- | --- |
| [Instructions](Instructions/README.md) | Rules your agents should follow |
| [Memory](Memory/README.md) | Preferences and lessons that apply across projects |
| [Resources](Resources/README.md) | Links and references worth finding again |
| [Skills](Skills/README.md) | Your own skill packages |
| [Projects](Projects/README.md) | Project links and records that belong to this device |
| [Agents](Agents/README.md) | Optional connection for Codex and Claude |
| [Settings](Settings/README.md) | Identity and settings of this copy |
| Core | Commands, checks and two basic skills |
| Dashboard | Local web interface |

A short [fictional example](Examples/README.md) shows how the parts fit together.

## Privacy

Everything stays in plain text or SQLite files on your computer. The dashboard listens only on 127.0.0.1. It does not protect you from other programs running on the same computer.

When you connect an agent, the text it reads may be sent to that agent's model provider. Do not store secrets or customer data here. Keyword filters catch some mistakes, not all.

Once you add your own records, your copy is personal. Keep it private.

## Feedback

Issues are welcome, especially about unclear steps, privacy problems and rules that limit the agent more than they help.

## License

BaseHarness is source available, not open source. You may use, change and share it for noncommercial purposes under the [PolyForm Noncommercial License 1.0.0](LICENSE.md). To use it commercially, open an issue and ask first.
