# ![BaseHarness — Where did I leave off? What’s next?](docs/cover-en.png)

BaseHarness gives your coding agents a shared, local workspace. Open the dashboard to see the last change, the next task and roadmap progress for each project. Your rules, notes, resources and skills stay together when you switch agents.

[Türkçe](README.tr.md) · [Quick start](#quick-start) · [13-second tour](#dashboard-tour) · [Connect an agent](Agents/README.md) · [Roadmap](ROADMAP.md) · [Mascot](#customize-the-mascot)

[![The BaseHarness dashboard shows Garden journal at 7 of 10 steps, alongside Trail map and Recipe box.](docs/overview-en.png)](docs/overview-en.png)

*Garden journal has a month view. Seven of ten roadmap items are done. The next test is February in a leap year.*

## Quick start

You need Python 3.10 or newer. [Detailed setup instructions](SETUP.md)

1. Click **Use this template**, or download the repository into a private folder. You can give the folder any name.
2. On Windows, run **Setup.cmd**. It checks Python, gives this copy its own identity and opens the dashboard. After that, use **Panel.cmd**. On Linux, follow [SETUP.md](SETUP.md).
3. Click **Add record** and write your first rule. For example, "Run the related tests after changing code."
4. Under **Projects**, link a project that is already a Git repository. You see what will be added before you confirm.
5. [Connect your agent](Agents/README.md) by pasting one block into its instruction file. Without this step, the agent does not read your shared rules.

The dashboard follows your browser language. You can switch it in the bottom left corner.

## Dashboard tour

Choose **Show sample data** on the welcome card or in **Settings** to explore three fictional projects. **Exit demo** returns to your workspace. The demo is read-only.

Pin **Trail map** for this tab, switch from cards to the project table, then open the work journal. Press `/` and search for `500` to find the route test again.

[![A 13-second tour through pinned projects, the project table, the journal and search](docs/tour-en.gif)](docs/tour-en.gif)

### Work journal and narrow screens

<table>
  <tr>
    <td width="75%"><a href="docs/journal-en.png"><img src="docs/journal-en.png" alt="The work journal lists status updates and local Claude and Codex events by time."></a></td>
    <td width="25%"><a href="docs/phone-en.png"><img src="docs/phone-en.png" alt="The same project cards in one column at 390 pixels wide."></a></td>
  </tr>
</table>

The journal brings together status updates, handoffs and local session entries. An automatic entry indicates a change. Check the test results separately. On a narrow screen the next task stays at the top.

All screenshots use fictional projects. A new copy starts empty. The interface uses plain HTML, CSS and JavaScript. The server uses only the Python standard library.

## Customize the mascot

Open [Dashboard/mascot](Dashboard/mascot) and replace any of these PNGs with your own image. Keep the exact lowercase filename, then refresh the page. To use the same mascot everywhere, save a copy under each of the six names.

A square PNG with a transparent background works best. The originals are 320 × 320 pixels. Keep each file under 2 MB. The dashboard fits the image without stretching it.

<table>
  <tr>
    <td align="center" width="33%"><img src="Dashboard/mascot/wave.png" width="104" alt="Welcome"><br><code>wave.png</code><br>Welcome</td>
    <td align="center" width="33%"><img src="Dashboard/mascot/work.png" width="104" alt="In progress"><br><code>work.png</code><br>In progress</td>
    <td align="center" width="33%"><img src="Dashboard/mascot/read.png" width="104" alt="Library"><br><code>read.png</code><br>Library</td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="Dashboard/mascot/guard.png" width="104" alt="Settings"><br><code>guard.png</code><br>Settings</td>
    <td align="center" width="33%"><img src="Dashboard/mascot/done.png" width="104" alt="Completed"><br><code>done.png</code><br>Completed</td>
    <td align="center" width="33%"><img src="Dashboard/mascot/rest.png" width="104" alt="Empty list"><br><code>rest.png</code><br>Empty list</td>
  </tr>
</table>

## How it works

```mermaid
flowchart LR
    You([You]) -->|write rules and notes| W[(BaseHarness<br/>on your computer)]
    P[Your projects<br/>STATUS.md · ROADMAP.md] -->|next step and progress| W
    W -->|rules and next step| A[Any agent<br/>Claude Code · Codex · others]
    A -->|works and updates the status| P
```

Repetitive mechanical work belongs to software. Work that needs judgment belongs to the AI. Product decisions belong to you.

## What happens in a linked project

BaseHarness reads the documents your project already has. It recognizes `AGENTS.md`, `ROADMAP.md`, `ARCHITECTURE.md` and a status file named `STATUS.md` or `DURUM.md`.

The next step is the first open item under a heading such as **Next** or **Next steps** in the status file.

~~~markdown
# Status

## Last
- Added a month view to the calendar.

## Next
1. Test February in leap years.
~~~

Linking keeps your project documents intact and adds a `.harness` folder and local session settings for Claude Code and Codex. It does not commit or push changes.

## Folders

| Folder | Purpose |
| --- | --- |
| [Instructions](Instructions/README.md) | Rules your agents should follow |
| [Memory](Memory/README.md) | Preferences and lessons that apply across projects |
| [Resources](Resources/README.md) | Links and references worth finding again |
| [Skills](Skills/README.md) | Your own skill packages |
| [Projects](Projects/README.md) | Project links and records that belong to this device |
| [Agents](Agents/README.md) | How to connect your agents |
| [Settings](Settings/README.md) | Identity and settings of this copy |
| Core | Commands, checks and two basic skills |
| Dashboard | Local web interface |

A short [fictional example](Examples/README.md) shows how the parts fit together.

## Status

Early. The dashboard is in English and Turkish. Command line messages and the two built-in agent skills are still in Turkish, and translating them is on the [roadmap](ROADMAP.md). It is developed on Windows 11. The first release also passed its tests on Linux. macOS has not been tried.

## Privacy

BaseHarness keeps your records on your computer. The dashboard listens only on 127.0.0.1. It does not protect you from other programs running on the same computer.

When you connect an agent, the text it reads may be sent to that agent's model provider. Do not store secrets or customer data here. Keyword filters catch some mistakes, not all.

Once you add your own records, your copy is personal. Keep it private.

## Feedback

Issues are welcome, especially about unclear steps, privacy problems and rules that limit the agent more than they help.

## License

BaseHarness is distributed under a source-available license. You may use, change and share it for noncommercial purposes under the [PolyForm Noncommercial License 1.0.0](LICENSE.md). To use it commercially, open an issue and ask first.
