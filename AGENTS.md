# BaseHarness

A local workspace that keeps working rules, notes, resources, skills and project status in one place for any coding agent. Python 3.10+, standard library only.

- Explaining the project: start with [README.md](README.md). For setup, read [SETUP.md](SETUP.md). For connecting an agent, read [Agents/README.md](Agents/README.md).
- Commands: `harness.cmd --help` on Windows, `python3 -I -B -X utf8 Core/harness.py --help` elsewhere. Messages are in Turkish for now.
- `Core` has the program, `Dashboard` the local web interface, `Tests` the clean start tests. The other folders hold the user's own records.
- `Projects/.local` and the identity file in `Settings` belong to one device. Do not edit them by hand or commit them.
- `.gitignore` excludes everything and allows files one by one. Add a line there for each new distribution file.
- Dashboard text is Turkish in the source and translated in `Dashboard/en.js`. Update both.
- After a change, run `python -B -X utf8 -m unittest discover -s Tests` and the related `Core/test_*.py` file.
