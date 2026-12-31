# Setup

Use Python 3.10 or newer. Only the Python standard library is needed.

## Start

On Windows, `Setup.cmd` prepares the first settings and `Panel.cmd` opens the dashboard. Running setup again keeps the existing identity. You do not need an administrator account or a separate server.

You can also use the command line from the root folder.

~~~powershell
.\harness.cmd memory init --confirm
.\harness.cmd doctor
.\harness.cmd dashboard --live --open
~~~

On Linux, replace `.\harness.cmd` with `python3 -I -B -X utf8 Core/harness.py`. Close the dashboard with **End session**. The port may change the next time you open it.

## Link a project

Leave the project where it is. In the dashboard, open **Projects** and paste the folder path, or use the command line.

~~~powershell
.\harness.cmd import "..\Demo" --name Demo
.\harness.cmd automation Demo --enable --confirm
.\harness.cmd check Demo
.\harness.cmd resume Demo --brief
~~~

If you move this workspace later, check the project and agent connections again. Setup does not change your PATH.

## Connect an agent

Setup does not change the files of any agent. Follow [Agents](Agents/README.md) to paste one block into the instruction file of Claude Code, Codex, OpenCode or another agent. After that, it can read your shared rules in every project.

## Protect your records

- The identity file in Settings, `Projects/.local` and the records you add are not part of this distribution. The included `.gitignore` keeps them out of Git. Do not force-add them to a public repository.
- Saving a resource does not download or run it.
- When local agent scanning is off, the dashboard lists only the skills in this folder. The `skills --inventory` command always reads the agent folders on your device.
- On a new device, link your projects again. Do not copy the local database.

## Test

`python -B -X utf8 -m unittest discover -s Tests` creates a temporary copy and checks a clean start, records and the dashboard. It does not write to your real agent folders.

`python -B -X utf8 -m unittest discover -s Core` runs the full program tests in temporary folders. They take several minutes.
