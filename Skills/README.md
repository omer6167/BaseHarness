# Skills

Give each skill its own folder. For example, `Skills/demo/SKILL.md` is the entry point of a skill. This README is not a skill.

The **Skills** page shows your own skills first. **Show others** lists the two basic skills in `Core/skills`. If you turn on local agent scanning in settings, it also compares the copies installed for Codex and Claude.

To show a short name and description in the dashboard, add an optional `Skills/labels.json` file.

~~~json
{"demo": {"title": "Demo", "text": "What this skill does, in one sentence."}}
~~~

Before you add a skill from someone else, check its source, files and license.
