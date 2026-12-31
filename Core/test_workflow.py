"""Integration tests using an isolated registry and two clones of a temporary local origin."""
from pathlib import Path
import json
import os
import subprocess
import unittest
import test_harness
import workflow


class Workflow(unittest.TestCase):
    setUp = test_harness.TestHarness.setUp
    cli = test_harness.TestHarness.cli
    event = test_harness.TestHarness.event
    enable = test_harness.TestHarness.enable

    def git(self, folder, *args):
        env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.org",
                   GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.org")
        return subprocess.check_output(["git", "-c", "core.hooksPath=" + os.devnull, *args],
                                       cwd=folder, stderr=subprocess.PIPE, env=env).strip()

    def fixture(self):
        self.other = self.base / "B"
        self.remote = self.base / "remote.git"
        self.git(self.base, "init", "--bare", "-b", "main", str(self.remote))
        self.git(self.project, "init", "-b", "main")
        self.cli("init")
        self.git(self.project, "remote", "add", "origin", self.remote.as_posix())
        self.git(self.project, "add", ".")
        self.git(self.project, "commit", "-m", "init")
        self.git(self.project, "push", "-u", "origin", "main")
        self.git(self.base, "clone", self.remote.as_posix(), str(self.other))
        self.enable()
        self.assertTrue(self.cli("sync", "--enable")["onizleme"])
        self.assertFalse(self.cli("sync", "--status")["etkin"])
        self.assertTrue(self.cli("sync", "--enable", "--confirm")["etkin"])

    def commit(self, root, name):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("example", encoding="utf8")
        self.git(root, "add", "-f", name)
        self.git(root, "commit", "-m", "test")
        if root == self.other:
            self.git(root, "push", "origin", "main")

    def test_two_clones(self):
        self.fixture()
        self.assertEqual(self.cli("sync")["durum"], "current")
        self.commit(self.other, "new.md")
        self.assertEqual(self.cli("sync")["durum"], "behind")
        self.assertFalse((self.project / "new.md").exists())
        self.assertEqual(self.cli("sync","--apply")["durum"], "updated")
        self.assertEqual(self.git(self.project,"rev-parse","HEAD"),self.git(self.other,"rev-parse","HEAD"))
        self.assertFalse(self.cli("sync", "--disable", "--confirm")["etkin"])
        self.assertEqual(self.cli("sync","--apply")["durum"], "disabled")

    def test_ignored_file(self):
        self.fixture()
        excluded = self.project / ".git/info/exclude"
        with excluded.open("a") as stream:
            stream.write("\nkeep.txt\n")
        self.commit(self.other,"keep.txt")
        local = self.project / "keep.txt"
        local.write_text("private")
        self.assertEqual(self.cli("sync","--apply",expected=1)["durum"],"failed")
        self.assertEqual(local.read_text(),"private")

    def test_legacy_three_seconds(self):
        from hashlib import sha256
        import sqlite3
        self.fixture()
        config = self.project / ".codex/hooks.json"
        value = json.loads(config.read_bytes())
        value["hooks"]["SessionStart"][0]["hooks"][0]["timeout"] = 3
        config.write_bytes(json.dumps(value).encode())
        db = sqlite3.connect(self.home / "registry.sqlite3")
        with db:
            settings = json.loads(db.execute("SELECT settings FROM automation").fetchone()[0])
            settings["hashes"]["codex"] = sha256(config.read_bytes()).hexdigest()
            db.execute("UPDATE automation SET settings=?", (json.dumps(settings),))
        db.close()
        self.commit(self.other,"new.md")
        response = self.event("SessionStart")
        self.assertIn("harness sync --apply", str(response))
        self.assertFalse((self.project / "new.md").exists())
        self.assertEqual(self.cli("sync", "--status")["sonKontrol"]["durum"],"deferred")
        self.assertEqual(self.cli("sync", "--apply")["durum"], "updated")
        self.assertEqual(self.cli("sync", "--status")["sonKontrol"]["durum"],"updated")

    def test_busy_does_not_move_head(self):
        self.fixture()
        self.commit(self.other,"new.md")
        (self.project / ".git/MERGE_HEAD").write_bytes(self.git(self.project,"rev-parse","HEAD"))
        self.assertEqual(self.cli("sync","--apply",expected=1)["durum"],"busy")
        self.assertFalse((self.project/"new.md").exists())

    def test_start(self):
        self.fixture()
        self.commit(self.other, "new.md")
        for options in [dict(probe=True), dict(source="compact"), dict(source="clear"), dict(agent_id="child")]:
            self.event("SessionStart", **options)
            self.assertFalse((self.project / "new.md").exists())
        response = self.event("SessionStart", source="startup")
        self.assertNotIn("remote.git", str(response))
        self.assertIn("Güncellendi", str(response))
        self.assertTrue((self.project / "new.md").exists())
        self.event("Stop")
        self.assertFalse(self.cli("sessions")["yerelNotlar"])

    def test_dirty_and_diverged(self):
        self.fixture()
        self.commit(self.other,"remote.md")
        local = self.project / "local.md"
        local.write_text("private")
        self.assertEqual(self.cli("sync","--apply",expected=1)["durum"], "blocked")
        self.assertEqual(local.read_text(), "private")
        self.commit(self.project,"local.md")
        self.assertEqual(self.cli("sync","--apply",expected=1)["durum"], "diverged")
        self.assertFalse((self.project / "remote.md").exists())

    def test_ahead_offline_branch(self):
        self.fixture()
        self.commit(self.project,"local.md")
        self.assertEqual(self.cli("sync","--apply")["durum"], "ahead")
        self.remote.rename(self.base / "unavailable.git")
        self.assertEqual(self.cli("sync","--apply",expected=1)["durum"], "offline")
        self.git(self.project,"checkout","-b","work")
        self.assertEqual(self.cli("sync","--apply",expected=1)["durum"], "review")

    def test_changes_to_hooks_or_git_config(self):
        self.fixture()
        self.commit(self.other, ".codex/hooks.json")
        self.assertEqual(self.cli("sync","--apply",expected=1)["durum"], "review")
        self.assertTrue(self.cli("automation")["etkin"])
        self.git(self.project, "config", "user.name", "Another")
        self.assertEqual(self.cli("sync","--apply",expected=1)["durum"], "review")

    def test_budget_and_decision(self):
        self.cli("init")
        path = self.project / ".harness/project/DURUM.md"
        for value in ("abc\n"*41, "a"*3000):
            path.write_text(value,encoding="utf8")
            self.assertTrue(self.cli("budget")["uyari"])
            self.assertEqual(path.read_text(),value)
        path.write_text("- **Karar bekliyor:** E-fatura",encoding="utf8")
        self.assertFalse(self.cli("budget")["uyari"])
        self.assertTrue(self.cli("track")["bekleyenKarar"])

    def test_repeat_summary(self):
        self.cli("init")
        fields = ("--done","One","--next","Two","--verified","Unknown")
        self.cli("handoff",*fields)
        self.cli("handoff",*fields)
        self.cli("checkpoint",*fields)
        self.assertEqual(len(self.cli("history")),1)
        self.assertEqual(self.cli("sessions")["yerelNotlar"],[])

    def test_nested_worktree(self):
        self.cli("init")
        other = self.project / "worktree"
        other.mkdir()
        (other / ".git").write_text("gitdir: ../other")
        self.cli("resume",cwd=other,expected=2)

    def test_plan(self):
        for paths, expected in [([], "soru"), (["AGENTS.md"],"belge"), (["a.png"],"görsel"),
                                (["src/lib/a.ts"],"hedefli"), (["package.json"],"tam"),
                                (["db/x.sql"],"tam"), (["src/auth.ts"],"tam")]:
            self.assertEqual(workflow.plan(paths)["duzey"],expected)
        self.assertEqual(workflow.plan(["a.css"], True)["duzey"], "tam")
        self.assertEqual(workflow.plan(["README.md"],True)["duzey"], "belge")
        self.assertFalse(self.cli("verify-plan","--publish","file.ts")["calistirildi"])
