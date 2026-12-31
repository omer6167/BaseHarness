"""Integration checks. No network, real project or user registry is required."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parent
EXAMPLE = BASE / "skills/harness-security/references/example.json"


class TestHarness(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.project = self.base / "Kırtasiye örnek"
        self.project.mkdir()
        self.home = self.base / "center"

    def cli(self, *args, expected=0, cwd=None, home=None):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(BASE / "harness.py"), *args, "--json"]
        p = subprocess.run(cmd, cwd=cwd or self.project, capture_output=True,
                           encoding="utf-8", timeout=20,
                           env=dict(os.environ, HARNESS_DEVICE_DIR=str(home or self.home)))
        self.assertEqual(p.returncode, expected, p.stderr + p.stdout)
        if expected == 2:
            self.assertNotIn("Traceback", p.stderr)
            return p.stderr
        return json.loads(p.stdout)

    def report(self, **overrides):
        obj = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        obj.update(proje=self.project.name)
        obj.update(overrides)
        path = self.base / "input.json"
        path.write_text(json.dumps(obj), encoding="utf-8")
        return str(path)

    def snapshot(self):
        return {p.relative_to(self.project).as_posix(): p.read_bytes() if p.is_file() else None
                for p in self.project.rglob("*")}

    def test_unity_library_does_not_hide_source_changes(self):
        sys.path.insert(0, str(BASE))
        self.addCleanup(sys.path.remove, str(BASE))
        import automation
        code = self.project / "Assets/Player.cs"
        cache = self.project / "Library/Cache.cs"
        for file in (code, cache):
            file.parent.mkdir()
            file.write_text("1")
        plain = automation.source_stamp(self.project)
        cache.write_text("changed")
        self.assertNotEqual(plain, automation.source_stamp(self.project))
        (self.project / "ProjectSettings").mkdir()
        unity = automation.source_stamp(self.project)
        cache.write_text("changed again")
        self.assertEqual(unity, automation.source_stamp(self.project))
        code.write_text("changed")
        self.assertNotEqual(unity, automation.source_stamp(self.project))

    def auto_project(self):
        self.cli("init")
        git = self.project / ".git"
        (git / "info").mkdir(parents=True)
        (git / "info/exclude").write_bytes(b"# original\r\n")
        (git / "HEAD").write_text("a" * 40)

    def enable(self):
        self.assertTrue(self.cli("automation","--enable","--confirm")["etkin"])
        raw = (self.project/".codex/hooks.json").read_text(encoding="utf8")
        cmd = json.loads(raw)["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        self.binding = cmd.split()[-1]

    def event(self, kind, agent="codex", cwd=None, probe=False, **extra):
        root = cwd or self.project
        payload = {"hook_event_name":kind,"cwd":str(root.resolve()),"session_id":"private-session",
                   "transcript_path":"PRIVATE-TRANSCRIPT", "last_assistant_message":"DO-NOT-COPY", **extra}
        p = subprocess.run([sys.executable,"-I","-B","-X","utf8",str(BASE/"harness.py"),
                            "hook",agent,self.binding],cwd=root,encoding="utf8",timeout=10,
            capture_output=True,input=json.dumps(payload),
            env=dict(os.environ,HARNESS_DEVICE_DIR=str(self.home),HARNESS_HOOK_PROBE="1" if probe else "0"))
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertFalse(p.stderr)
        return json.loads(p.stdout)

    def unmap_status(self):
        file = self.project/".harness/project.json"
        obj = json.loads(file.read_text(encoding="utf8"))
        del obj["documents"]["durum"]
        file.write_text(json.dumps(obj), encoding="utf8")

    def test_reminder_asks_for_stale_status_document(self):
        self.auto_project()
        self.enable()
        self.cli("automation","--reminder","on","--confirm")
        status = self.project/".harness/project/DURUM.md"
        code = self.project/"PRIVATE.py"
        def start(sid):
            return self.event("SessionStart",session_id=sid)["hookSpecificOutput"]["additionalContext"]
        start("one")
        self.assertEqual(self.event("Stop",session_id="one"),{})
        code.write_text("first")
        result = self.event("Stop",session_id="one")
        self.assertEqual(result["decision"],"block")
        self.assertIn("DURUM.md",result["reason"])
        self.assertNotIn("PRIVATE",result["reason"])
        self.assertLess(len(result["reason"]),450)
        # Within the hour the session is not interrupted again, but the next one is told.
        code.write_text("second edit")
        self.assertEqual(self.event("Stop",session_id="one"),{})
        self.assertIn("DURUM.md son işten eski",start("two"))
        status.write_text("# Durum\n## Sıradaki iş\nYeni",encoding="utf8")
        self.assertEqual(self.event("Stop",session_id="two"),{})
        self.assertNotIn("DURUM.md son işten eski",start("three"))
        # Work and document updated together, then only a commit.
        code.write_text("third, longer edit")
        status.write_text("# Durum\n## Sıradaki iş\nDaha yeni",encoding="utf8")
        self.assertEqual(self.event("Stop",session_id="three"),{})
        (self.project/".git/HEAD").write_text("b"*40)
        self.assertEqual(self.event("Stop",session_id="three"),{})
        # After an hour a long session may be asked once more.
        code.write_text("fourth, even longer edit")
        old = "2020-01-01T00:00:00+00:00"
        with sqlite3.connect(next(self.home.rglob("registry.sqlite3"))) as db:
            for key,body in db.execute("SELECT rowid,before FROM active_sessions").fetchall():
                db.execute("UPDATE active_sessions SET before=? WHERE rowid=?",
                           (json.dumps(dict(json.loads(body),durumHatirlatma=old)),key))
        db.close()
        self.assertEqual(self.event("Stop",session_id="three")["decision"],"block")

    def test_reminder_control_preview_and_disable(self):
        self.auto_project()
        self.cli("automation","--reminder","on","--confirm",expected=2)
        self.enable()
        before = self.snapshot()
        plan = self.cli("automation","--reminder","on")
        self.assertTrue(plan["onizleme"] and plan["yeniOzetHatirlatma"])
        self.assertFalse(self.cli("automation")["ozetHatirlatma"])
        self.cli("automation","--reminder","on","--confirm")
        self.assertTrue(self.cli("automation")["ozetHatirlatma"])
        self.event("SessionStart")
        self.cli("automation","--reminder","off","--confirm")
        self.assertEqual(before,self.snapshot())
        (self.project/"note.py").write_text("new")
        self.assertEqual(self.event("Stop"),{})
        self.assertEqual(self.cli("sessions")["yerelNotlar"][0]["tur"], "otomatik")

    def test_reminder_once_until_summary_both_clients(self):
        self.auto_project()
        self.unmap_status()
        self.enable()
        self.cli("automation","--reminder","on","--confirm")
        for agent in ("claude","codex"):
            self.event("SessionStart",agent)
            self.assertEqual(self.event("Stop",agent),{})
            path = self.project/(agent+"-PRIVATE.py")
            path.write_text("PRIVATE-CODE")
            self.assertEqual(self.event("Stop",agent,probe=True),{})
            first = self.event("Stop",agent,stop_hook_active=False)
            self.assertEqual(first["decision"], "block")
            self.assertIn("harness checkpoint", first["reason"])
            for secret in ("PRIVATE","DO-NOT-COPY",str(self.project),"private-session"):
                self.assertNotIn(secret, first["reason"])
            self.assertEqual(self.event("Stop",agent),{})
            path.write_text("second edit")
            self.assertEqual(self.event("Stop",agent,stop_hook_active=True),{})
            path.write_text("third")
            self.assertEqual(self.event("Stop",agent),{})
            self.cli("checkpoint","--done",agent,"--next","Next","--verified","Test edilmedi")
            self.assertEqual(self.event("Stop",agent,stop_hook_active=True),{})
            self.assertEqual(self.cli("resume","--brief")["sonIs"],agent)
            self.assertTrue(self.cli("automation")["araclar"][agent]["sonOzetHatirlatma"])
            path.write_text("new change")
            self.assertEqual(self.event("Stop",agent),first)
            self.assertEqual(self.event("SessionEnd",agent),{})

    def test_reminder_skips_written_summaries(self):
        self.auto_project()
        self.unmap_status()
        self.enable()
        self.cli("automation","--reminder","on","--confirm")
        self.event("SessionStart")
        for cmd in ("checkpoint","handoff"):
            (self.project/(cmd+".md")).write_text("note")
            self.cli(cmd,"--done",cmd,"--next","Next","--verified","Test edilmedi")
            self.assertEqual(self.event("Stop"),{})
        self.assertEqual([n["tur"] for n in self.cli("sessions")["yerelNotlar"]],["ozet"])
        self.assertNotIn("sonOzetHatirlatma", self.cli("automation")["araclar"]["codex"])

    def test_reminder_silent_on_end_plan_and_active_hook(self):
        self.auto_project()
        self.enable()
        self.cli("automation","--reminder","on","--confirm")
        self.event("SessionStart")
        for index,kwargs in enumerate((dict(permission_mode="plan"),dict(stop_hook_active=True),
                                       dict(permission_mode="read-only"))):
            (self.project/f"item{index}.md").write_text("changed")
            self.assertEqual(self.event("Stop",**kwargs),{})
        (self.project/"last.md").write_text("changed")
        self.assertEqual(self.event("SessionEnd"),{})
        self.assertEqual(self.event("Stop"),{})
        self.assertEqual(self.cli("sessions")["yerelNotlar"][0]["olay"],"SessionEnd")

    def test_automation_setup_reversible(self):
        self.auto_project()
        original = self.snapshot()
        self.assertTrue(self.cli("automation","--enable")["onizleme"])
        self.assertEqual(original,self.snapshot())
        self.enable()
        first = self.snapshot()
        self.enable()
        self.assertEqual(first,self.snapshot())
        for path in (".codex/hooks.json",".claude/settings.local.json"):
            self.assertEqual(set(json.loads(first[path])["hooks"]), {"SessionStart","Stop","SessionEnd"})
        self.cli("automation","--disable","--confirm")
        self.assertEqual(original,self.snapshot())
        self.assertEqual(self.event("SessionStart"),{})

    def test_automation_conflict_and_user_edits(self):
        self.auto_project()
        config = self.project / ".claude/settings.local.json"
        config.parent.mkdir()
        config.write_text("{}")
        before = self.snapshot()
        self.cli("automation","--enable","--confirm",expected=2)
        self.assertEqual(before,self.snapshot())
        config.unlink()
        self.enable()
        config.write_text('{"custom":true}')
        self.assertFalse(self.cli("automation")["etkin"])
        self.assertEqual(self.event("SessionStart","claude"),{})
        self.assertTrue(self.cli("automation","--disable","--confirm")["korunan"])
        self.assertEqual(config.read_text(),'{"custom":true}')

    def test_automation_session_privacy_and_dedup(self):
        self.auto_project()
        self.enable()
        self.cli("handoff","--done","NO-INJECTION","--next","Next","--verified","Unknown")
        self.cli("security","--add",self.report(serbestNot="NOT-FOR-START"))
        start = self.event("SessionStart")
        self.assertIn("harness resume",start["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("NO-INJECTION",str(start))
        self.assertNotIn("NOT-FOR-START",str(start))
        self.event("Stop")
        self.assertFalse(self.cli("sessions")["yerelNotlar"])
        (self.project/"note.py").write_text("do-not-copy-source")
        self.event("SessionStart",source="compact")
        self.event("Stop")
        self.event("Stop")
        self.event("SessionEnd")
        self.event("SessionEnd")
        entries = self.cli("sessions")["yerelNotlar"]
        self.assertEqual(len(entries),1)
        self.assertIn("Kaynak dosya bilgileri",entries[0]["degisen"])
        self.assertEqual(self.cli("resume")["yerelOturum"]["tur"],"otomatik")
        self.assertEqual(len(self.cli("history")),1)
        raw = (self.home/"registry.sqlite3").read_bytes()
        for fragment in (b"DO-NOT-COPY",b"PRIVATE-TRANSCRIPT",b"private-session",b"do-not-copy-source",b"note.py"):
            self.assertNotIn(fragment,raw)

    def test_automation_explicit_checkpoint_and_stale(self):
        self.auto_project()
        self.enable()
        self.event("SessionStart","claude")
        (self.project/".git/HEAD").write_text("b"*40)
        before = self.snapshot()
        args = ("checkpoint","--done","Yerel özet","--next","İkinci deneme","--verified","Cihaz bekliyor")
        self.cli(*args)
        self.cli(*args)
        self.cli(*args,"--done","token=sample",expected=2)
        self.event("Stop","claude")
        self.event("SessionEnd","claude")
        self.assertEqual(before,self.snapshot())
        self.assertEqual(len(self.cli("sessions")["yerelNotlar"]),1)
        self.assertEqual(self.cli("resume")["yerelOturum"]["done"],"Yerel özet")
        (self.project/".git/HEAD").write_text("c"*40)
        self.assertFalse(self.cli("resume")["yerelOturum"]["surumUyumlu"])
        self.assertIn("Sürüm değişti",str(self.event("SessionStart")))

    def test_automation_scope_and_probe(self):
        self.auto_project()
        self.enable()
        other = self.base/"other"
        shutil.copytree(self.project,other)
        database = self.home/"registry.sqlite3"
        before = database.read_bytes()
        self.assertIn("hookSpecificOutput",self.event("SessionStart",probe=True))
        self.assertEqual(self.event("SessionStart",cwd=other),{})
        self.assertEqual(self.event("SessionStart",agent_id="child"),{})
        self.assertEqual(self.event("SessionStart",session_id=""),{})
        self.assertEqual(self.event("Stop"),{})
        self.assertEqual(database.read_bytes(),before)
        self.assertFalse(self.cli("automation")["araclar"]["codex"]["sonOlay"])
        self.cli("fork",".","--name","Copy",cwd=other)
        self.assertEqual(self.event("SessionStart",cwd=other),{})
        self.assertFalse(self.cli("automation",cwd=other)["etkin"])

    def test_automation_sessionend_and_subfolder(self):
        self.auto_project()
        self.enable()
        child = self.project / "src"
        child.mkdir()
        self.assertIn("hookSpecificOutput",self.event("SessionStart","claude",cwd=child))
        (self.project/".harness/project/DURUM.md").write_text("new")
        self.event("SessionEnd","claude",cwd=child)
        log = self.cli("sessions")["yerelNotlar"]
        self.assertEqual(len(log),1)
        self.assertEqual(log[0]["olay"],"SessionEnd")
        self.assertIn("Proje belgeleri",log[0]["degisen"])
        self.assertEqual(self.cli("automation")["araclar"]["claude"]["sonOlay"]["olay"],"SessionEnd")

    def test_context_minimal_start(self):
        self.auto_project()
        self.enable()
        self.cli("track","--id","R7","--title","ONLY-IN-TARGET","--needs","cihaz","--decision","DECISION-TEXT")
        self.cli("handoff","--done","SECRET-PROSE","--next","NEXT-TEXT","--verified","CHECK-TEXT")
        start = self.event("SessionStart",probe=True)["hookSpecificOutput"]["additionalContext"]
        self.assertLess(len(start),400)
        self.assertNotIn("gereksinim", start)
        self.assertIn("Karar bekliyor",start)
        self.assertIn("--brief",start)
        for phrase in ("--json","SECRET-PROSE","ONLY-IN-TARGET","DECISION-TEXT","NEXT-TEXT"):
            self.assertNotIn(phrase,start)
        self.assertEqual(self.cli("tokens")["acilis"]["karakter"],len(start))

    def test_context_bounded_brief_and_legacy(self):
        self.auto_project()
        (self.project/".harness/project/DURUM.md").write_text("DETAIL-ONLY"*400, encoding="utf8")
        self.cli("handoff","--done","A"*600,"--next","B"*600,"--verified","C"*600,"--security","SECURITY-DETAIL")
        self.cli("security","--add",self.report(serbestNot="PRIVATE-DETAIL"))
        before = self.snapshot()
        short = self.cli("resume","--brief")
        full = self.cli("resume")
        self.assertIn("DETAIL-ONLY",full["durumMetni"])
        self.assertEqual(full["sonDevir"]["done"],"A"*600)
        self.assertLessEqual(len(short["sirada"]),250)
        self.assertTrue(short["sonIs"].endswith("…"))
        for word in ("DETAIL-ONLY","PRIVATE-DETAIL","SECURITY-DETAIL","ornek-03","yerelRaporlar"):
            self.assertNotIn(word,str(short))
        sizes = self.cli("tokens")
        self.assertLess(sizes["kisa"]["bayt"],sizes["tamJson"]["bayt"])
        self.assertEqual(before,self.snapshot())

    def test_context_latest_explicit_even_after_automatic_change(self):
        self.auto_project()
        self.enable()
        self.cli("handoff","--done","First","--next","Next","--verified","Test")
        self.cli("checkpoint","--done","Second","--next","Later","--verified","Unverified")
        self.event("SessionStart")
        (self.project/".git/HEAD").write_text("c"*40)
        self.event("Stop")
        short = self.cli("resume","--brief")
        self.assertEqual(short["sonIs"],"Second")
        self.assertIn("Sonradan değişiklik gözlendi",short["notlar"])
        self.assertIn("Özetin sürümü doğrulanmadı",short["notlar"])
        self.cli("handoff","--done","Third","--next","Next","--verified","Test")
        self.assertEqual(self.cli("resume","--brief")["sonIs"],"Third")

    def test_context_next_step_follows_newer_status_document(self):
        self.auto_project()
        self.cli("checkpoint","--done","Done","--next","NOTE-NEXT","--verified","Test")
        status = self.project/".harness/project/DURUM.md"
        for text, expected in (
                ("# Durum\n## Sıradaki iş\n1. DOC-NEXT\n## Kararlar\nOTHER", "DOC-NEXT"),
                ("# Durum\n## Sıradaki oturum\n- **Kaldığımız yer:** OLD\n- **Sıradaki iş:** DOC-NEXT\n",
                 "DOC-NEXT"),
                ("# Status\n## Next\n- [x] OLD\n- [ ] DOC-NEXT\n", "DOC-NEXT"),
                ("# Durum\n## Son durum\nOTHER", "NOTE-NEXT")):
            status.write_text(text, encoding="utf8")
            short = self.cli("resume","--brief")
            self.assertEqual(short["sirada"], expected)
            self.assertNotIn("Durum belgesi son özetten eski. Güncelle", short.get("notlar",[]))
        status.write_text("# Durum\n## Sıradaki iş\nDOC-NEXT", encoding="utf8")
        old = status.stat().st_mtime - 7200
        os.utime(status, (old, old))
        short = self.cli("resume","--brief")
        self.assertEqual(short["sirada"], "NOTE-NEXT")
        self.assertIn("Durum belgesi son özetten eski. Güncelle", short["notlar"])
        new = old + 14400
        os.utime(status, (new, new))
        short = self.cli("resume","--brief")
        self.assertEqual(short["sirada"], "DOC-NEXT")
        self.assertIn("Son iş özeti durum belgesinden eski", short["notlar"])

    def test_context_focus_and_conflicts(self):
        self.setup_requirement("cihaz")
        self.cli("track","--id","G1","--title","Unrelated scope","--needs","kod")
        self.observation("cihaz")
        self.observation("cihaz","fail")
        focus = self.cli("resume","--id","r7")
        self.assertEqual(focus["durum"],"Çelişki")
        self.assertNotIn("Unrelated scope",str(focus))
        self.assertNotIn("TEST-PRIVATE-123",str(focus))
        self.assertIn("Çelişki var",self.cli("resume","--brief")["notlar"])
        self.cli("resume","--id","G999",expected=2)

    def test_context_heading_and_offset(self):
        self.auto_project()
        text = "# Top\n## Bir\nFIRST-ONLY\n## İkinci\n~~~\n## fake\n~~~\n### Alt\n" + "A"*1600 + "\n## Son\nLAST-ONLY"
        (self.project/".harness/project/DURUM.md").write_text(text,encoding="utf8")
        cmd = ("resume","--doc","durum","--heading","ikinci")
        start = self.cli(*cmd)
        end = self.cli(*cmd,"--offset",str(start["sonrakiOffset"]))
        self.assertEqual(start["metin"]+end["metin"],text[text.index("## İkinci"):text.index("## Son")])
        self.assertNotIn("sonrakiOffset",end)
        self.cli(*cmd,"--offset","-1",expected=2)
        self.cli("resume","--heading","Bir",expected=2)
        self.cli("resume","--doc","mimari",expected=2)
        self.cli("resume","--doc","durum","--heading","fake",expected=2)
        self.cli("resume","--doc","durum","--heading","i",expected=2)

    def test_context_no_summary_unregistered_copy(self):
        self.auto_project()
        self.assertIn("Özet yok",self.cli("resume","--brief")["notlar"])
        other=self.base/"other"
        shutil.copytree(self.project,other)
        for args in [("resume","--brief"),("resume","--doc","durum"),("tokens",)]:
            self.cli(*args,cwd=other,expected=2)

    def test_docs_preview_no_registry(self):
        (self.project / "DURUM.md").write_bytes(b"old")
        before = self.snapshot()
        info = self.cli("docs")
        self.assertEqual(info["tasima"]["DURUM.md"], ".harness/project/DURUM.md")
        self.assertIn("durum", info["eslenmemis"])
        self.cli("docs", "--apply", expected=2)
        self.cli("docs", "--apply", "--confirm", expected=2)
        self.assertFalse(self.home.exists())
        self.assertEqual(before, self.snapshot())

    def test_docs_root_and_undo(self):
        for key in ("AGENTS.md", "README.md", "CLAUDE.md", "GEMINI.md"):
            (self.project / key).write_bytes(b"[Durum](./DURUM.md#top) and \x60DURUM.md\x60\r\n")
        (self.project / "DURUM.md").write_bytes(
            b"\xef\xbb\xbf[Home](README.md)\r\n[plan](ROADMAP.md#next) [web](https://example.org)\r\n")
        (self.project / "ROADMAP.md").write_bytes(b"[Top](#here)")
        self.cli("import")
        start = self.snapshot()
        before = (self.home / "registry.sqlite3").read_bytes()
        plan = self.cli("docs")
        self.assertEqual(plan["baglantiSayisi"], 6)
        self.assertEqual(start, self.snapshot())
        self.assertEqual(before, (self.home / "registry.sqlite3").read_bytes())
        self.cli("docs", "--apply", "--confirm")
        files = self.snapshot()
        self.assertNotIn("DURUM.md", files)
        for name in plan["girisler"]:
            self.assertEqual(files[name], b"[Durum](.harness/project/DURUM.md#top) and \x60.harness/project/DURUM.md\x60\r\n")
        self.assertEqual(files[".harness/project/DURUM.md"],
                         b"\xef\xbb\xbf[Home](../../README.md)\r\n[plan](ROADMAP.md#next) [web](https://example.org)\r\n")
        self.assertEqual(self.cli("check")[0]["uyarilar"], [])
        self.assertEqual(self.cli("docs", "--apply", "--confirm")["degisecek"], [])
        self.cli("docs", "--undo")
        self.assertEqual(files, self.snapshot())
        self.cli("docs", "--undo", "--confirm")
        self.assertEqual(start, self.snapshot())
        self.cli("docs", "--undo", expected=2)

    def test_docs_subfolder_and_architecture(self):
        docs = self.project / "docs"
        docs.mkdir()
        (docs/"not 1.png").write_bytes(b"pic")
        (docs/"DURUM.md").write_bytes(b"![image](not%201.png) [web](https://example.org/d) [ref][x]\n[x]: ../README.md\n")
        (docs/"ARCHITECTURE.md").write_bytes(b"[durum](DURUM.md?q=1#top)")
        (self.project/"README.md").write_bytes(b"[DURUM.md](docs/DURUM.md)")
        self.cli("import")
        before = self.snapshot()
        self.cli("docs", "--apply", "--confirm")
        files = self.snapshot()
        self.assertEqual(files[".harness/architecture/ARCHITECTURE.md"], b"[durum](../project/DURUM.md?q=1#top)")
        self.assertIn(b"../../docs/not%201.png", files[".harness/project/DURUM.md"])
        self.assertIn(b"[x]: ../../README.md", files[".harness/project/DURUM.md"])
        self.assertEqual(files["README.md"], b"[DURUM.md](.harness/project/DURUM.md)")
        self.cli("docs", "--undo", "--confirm")
        self.assertEqual(before, self.snapshot())

    def test_docs_keep_and_later_edits(self):
        self.cli("import")
        (self.project / "DURUM.md").write_bytes(b"status")
        self.assertEqual(self.cli("docs", "--keep")["tasima"], {})
        self.cli("docs", "--keep", "--apply", "--confirm")
        self.assertEqual(self.cli("resume")["durumMetni"], "status")
        self.cli("docs", "--apply", "--confirm")
        moved = self.project / ".harness/project/DURUM.md"
        moved.write_bytes(b"updated")
        start = self.snapshot()
        self.cli("docs", "--undo", "--confirm", expected=1)
        self.assertEqual(self.snapshot(), start)
        moved.write_bytes(b"status")
        self.cli("docs", "--undo", "--confirm")
        self.assertEqual(self.cli("resume")["durumMetni"], "status")
        self.cli("docs", "--undo", "--confirm")
        self.assertNotIn("durum", self.cli("docs")["kayitliBelgeler"])

    def test_docs_conflicts_and_scripts(self):
        (self.project / "DURUM.md").write_bytes(b"status")
        self.cli("import")
        for rel, data in [("docs/DURUM.md", b"duplicate"), ("build.ps1", b"Get-Content DURUM.md"),
                          ("CLAUDE.md", b"Open DURUM.md now"), (".harness/project/DURUM.md", b"conflict")]:
            file = self.project / rel
            file.parent.mkdir(exist_ok=True)
            file.write_bytes(data)
            before = self.snapshot()
            self.assertTrue(self.cli("docs", "--apply", "--confirm", expected=1)["engeller"])
            self.assertEqual(before, self.snapshot())
            file.unlink()
        (self.project / "DURUM.md").write_bytes(b"[x](missing.md)")
        self.cli("docs", expected=1)
        self.assertFalse((self.home / "changes").exists())

    def test_docs_copied_project_denied(self):
        (self.project / "DURUM.md").write_bytes(b"status")
        self.cli("import")
        other = self.base / "copy"
        shutil.copytree(self.project, other)
        self.cli("docs", "--apply", "--confirm", expected=2, cwd=other)
        self.cli("docs", "--apply", "--confirm")
        self.cli("docs", "--undo", "--confirm", expected=2, cwd=other)
        self.assertEqual((other/"DURUM.md").read_bytes(), b"status")

    def test_docs_failure_before_manifest(self):
        with patch.object(sys, "path", [str(BASE), *sys.path]):
            import harness
            import maintenance
        (self.project / "DURUM.md").write_bytes(b"status")
        (self.project / "README.md").write_bytes(b"[DURUM.md](DURUM.md)")
        self.cli("import")
        original = self.snapshot()
        put = maintenance.put
        def interrupted(h, root, rel, *args):
            if rel == maintenance.META:
                raise OSError("Simulated disk error")
            return put(h, root, rel, *args)
        args = harness.parser().parse_args(["docs", str(self.project), "--apply", "--confirm"])
        with patch.object(os, "environ", dict(os.environ, HARNESS_DEVICE_DIR=str(self.home))), patch.object(maintenance, "put", interrupted):
            with self.assertRaisesRegex(OSError, "Simulated disk error"):
                maintenance.documents(harness, args)
        self.assertEqual(original, self.snapshot())
        self.assertFalse(list(self.home.rglob("*.pending")))

    def test_docs_interrupted_recovery(self):
        (self.project / "DURUM.md").write_bytes(b"status")
        self.cli("import")
        original = self.snapshot()
        self.cli("docs", "--apply", "--confirm")
        backup = next((self.home / "changes").rglob("*.json"))
        backup.rename(backup.with_suffix(".pending"))
        (self.project / ".harness/project.json").write_bytes(original[".harness/project.json"])
        self.cli("docs", "--apply", "--confirm", expected=2)
        self.cli("docs", "--undo", "--confirm")
        self.assertEqual(self.snapshot(), original)

    def test_skills_all_files_and_no_writes(self):
        codex = self.base/"codex"
        claude = self.base/"claude"
        shutil.copytree(BASE/"skills", codex)
        shutil.copytree(BASE/"skills", claude)
        cmd = ("skills", "--codex", str(codex), "--claude", str(claude))
        self.assertEqual(len(self.cli(*cmd)["karsilastirma"]), 4)
        (codex/"harness-project/SKILL.md").write_bytes(b"custom")
        (codex/"harness-project/my-local-file").write_bytes(b"extra")
        (claude/"harness-security/references/example.json").unlink()
        shutil.rmtree(claude/"harness-project")
        items = self.cli(*cmd, expected=1)["karsilastirma"]
        self.assertEqual(items[0]["degisen"], ["SKILL.md"])
        self.assertEqual(items[0]["fazla"], ["my-local-file"])
        self.assertEqual(items[1]["durum"], "Eksik")
        self.assertEqual(items[3]["eksik"], ["references/example.json"])
        self.assertEqual((codex/"harness-project/SKILL.md").read_bytes(), b"custom")
        self.assertFalse(self.home.exists())

    def setup_requirement(self, needs="kod,yerel,cihaz,canli"):
        self.cli("init")
        folder = self.project / ".git"
        folder.mkdir()
        self.head = folder / "HEAD"
        self.head.write_text("a"*40)
        self.cli("track", "--id", "R7", "--title", "Not eşitleme", "--needs", needs)

    def observation(self, stage, result="pass", *options, expected=0):
        return self.cli("evidence", "--id", "R7", "--stage", stage, "--result", result,
                        "--by", "Örnek A", "--env", "Örnek cihaz", "--proof", "TEST-PRIVATE-123",
                        *options, expected=expected)

    def test_requirement_stages_and_stale_head(self):
        self.setup_requirement()
        for stage in ("kod","yerel","cihaz"):
            self.observation(stage)
        req = self.cli("resume")["takip"]["gereksinimler"][0]
        self.assertEqual(req["eksik"], ["Canlı ortam · Kanıt yok"])
        self.observation("canli")
        self.assertFalse(self.cli("track")["eksikKanit"])
        self.head.write_text("b"*40)
        self.assertTrue(self.cli("track")["eksikKanit"])
        self.assertIsNone(self.cli("track")["sonDogrulama"])
        self.head.unlink()
        self.assertEqual(self.cli("track")["gereksinimler"][0]["durum"], "Açık")
        self.observation("canli", expected=2)
        self.assertEqual(len(self.cli("evidence")["kanitlar"]), 4)

    def test_requirement_conflict_and_resolution(self):
        self.setup_requirement("cihaz")
        a = self.observation("cihaz")
        b = self.observation("cihaz", "fail", "--by", "Örnek B")
        self.observation("cihaz")
        self.assertTrue(self.cli("track")["gereksinimler"][0]["celiski"])
        self.observation("cihaz", "pass", "--replaces", b["kayit"], "--proof", "İkinci cihazda yeniden denendi")
        self.assertFalse(self.cli("track")["eksikKanit"])
        self.observation("cihaz", "pass", "--replaces", b["kayit"], expected=2)
        log = self.cli("evidence", "--id","R7")["kanitlar"]
        self.assertEqual(len(log), 4)
        self.assertEqual(log[:2], [a,b])

    def test_requirement_reports_and_second_profile(self):
        self.setup_requirement("inceleme")
        self.observation("inceleme", "pass", "--report", "eksik", expected=2)
        obs = {"konu":"R7","ifade":"Test sonucu","durum":"dogrulandi","kanit":["Test 1"]}
        file = self.report(kayit="gor1", surum="a"*40, ortam="Örnek cihaz", gorus="bagimsiz", gozlemler=[obs])
        self.cli("security", "--add", file)
        self.assertTrue(self.cli("track")["eksikKanit"])
        self.observation("inceleme", "pass", "--report", "gor1")
        self.assertFalse(self.cli("track")["eksikKanit"])
        obs.update(durum="celiski",kanit=["A","B"],eksikKanit="Yeni test")
        self.cli("security", "--add", self.report(kayit="gor2",surum="a"*40,ortam="Örnek cihaz",gozlemler=[obs]))
        self.assertTrue(self.cli("track")["gereksinimler"][0]["celiski"])
        self.observation("inceleme", "pass", "--report", "gor2", expected=2)
        other = self.base/"second"
        shutil.copytree(self.project, other)
        cfg = dict(cwd=other,home=self.base/"device2")
        self.cli("import", **cfg)
        r = self.cli("resume", **cfg)["takip"]
        self.assertFalse(r["raporVar"])
        self.assertEqual(r["gereksinimler"][0]["eksik"], ["İnceleme · Yerel rapor yok"])
        self.assertEqual(self.cli("evidence", **cfg)["kanitlar"], [])
        self.assertNotIn("TEST-PRIVATE-123", str(self.snapshot()))

    def test_requirement_document_decisions(self):
        self.cli("init")
        path = self.project / ".harness/project/GEREKSINIM.md"
        path.write_text("### G5 · Cihaz kurulumu\n| G5 | Cihaz | Geçti |\n| G8 | Liste | Geçti |",encoding="utf8")
        before = self.snapshot()
        panel = self.cli("track")
        self.assertEqual(len(panel["gereksinimler"]), 2)
        self.assertTrue(panel["eksikKanit"])
        self.assertEqual(before, self.snapshot())
        args = ["track","--id","G5"]
        pending = self.cli(*args,"--needs","cihaz","--decision","Hangi model?")
        self.assertTrue(pending["bekleyenKarar"])
        self.assertEqual(pending["gereksinimler"][0]["baslik"], "Cihaz kurulumu")
        self.assertFalse(self.cli(*args,"--resolve","İki farklı model")["bekleyenKarar"])
        self.cli(*args,"--resolve","Başka karar",expected=2)
        self.cli(*args,"--needs","cihaz,cihaz",expected=2)

    def test_requirement_new_criteria_and_privacy(self):
        self.setup_requirement("yerel")
        self.observation("yerel", "pass", "--proof", "token=123", expected=2)
        self.observation("yerel", "pass", "--revision", "a"*7, expected=2)
        self.observation("yerel")
        (self.project/".harness/project/GEREKSINIM.md").write_text("New scope")
        self.assertTrue(self.cli("track")["eksikKanit"])
        self.cli("track","--id","R7","--decision","<script>alert(0)</script>")
        self.cli("track","--id","A2","--title","<svg/onload=alert(1)>","--needs","kod")
        html = Path(self.cli("dashboard")["panel"]).read_text(encoding="utf8")
        self.assertNotIn("TEST-PRIVATE-123",html)
        self.assertNotIn("<svg",html)
        self.assertNotIn("<script",html)
        self.assertIn('class="decision missing"',html)
        self.assertIn("default-src 'none'",html)
        self.assertIn("&lt;svg",html)
        self.assertNotIn("TEST-PRIVATE-123", str(self.cli("resume")))
        self.assertNotIn("TEST-PRIVATE-123", str(self.snapshot()))

    def test_requirement_project_separation(self):
        self.setup_requirement("yerel")
        a = self.observation("yerel")
        other = self.base/"copy"
        shutil.copytree(self.project, other)
        self.cli("track", cwd=other, expected=2)
        self.cli("fork",".","--name","Yeni",cwd=other)
        self.assertTrue(self.cli("track",cwd=other)["eksikKanit"])
        self.assertFalse(self.cli("track")["eksikKanit"])
        self.cli("evidence","--id","R7","--stage","yerel","--result","pass",
                 "--env","Lab","--by","B","--proof","Test","--replaces",a["kayit"],cwd=other,expected=2)

    def test_import_preserves_existing(self):
        docs = self.project / "docs"
        docs.mkdir()
        (docs / "GEREKSINIM.md").write_text("G1", encoding="utf8")
        for name in ("DURUM.md", "AGENTS.md", "CLAUDE.md", ".gitignore"):
            (self.project / name).write_bytes(b"old\r\n")
        before = {p:p.read_bytes() for p in self.project.rglob("*") if p.is_file()}
        self.assertEqual(self.cli("import")["belgeler"]["gereksinim"], "docs/GEREKSINIM.md")
        first = {p:p.read_bytes() for p in self.project.rglob("*") if p.is_file()}
        self.assertTrue(all(first[p] == value for p,value in before.items()))
        self.assertTrue(all(p.is_relative_to(self.project/".harness") for p in first.keys()-before.keys()))
        self.cli("init")
        self.assertEqual(first, {p:p.read_bytes() for p in self.project.rglob("*") if p.is_file()})

    def test_init_resume_and_history(self):
        self.cli("init")
        self.assertEqual(self.cli("check")[0]["uyarilar"], [])
        for n in range(2):
            self.cli("handoff", "--done", f"Not {n}", "--next", "Devam", "--verified", "Test yok")
        self.assertEqual(self.cli("resume")["sonDevir"]["done"], "Not 1")
        self.assertEqual(len(self.cli("history")), 2)
        self.assertEqual(len(self.cli("status", "kirtasiye örnek")), 1)

    def test_roundtrip_separate_devices(self):
        self.cli("init")
        self.cli("handoff", "--done", "Özet", "--next", "Takip", "--verified", "Yalnız yerel")
        self.cli("security", "--add", self.report())
        new = self.base / "other"
        shutil.copytree(self.project, new)
        cfg = dict(cwd=new, home=self.base / "second")
        self.cli("import", **cfg)
        second = self.cli("resume", **cfg)
        self.assertEqual(second["sonDevir"]["next"], "Takip")
        self.assertEqual(second["yerelRaporlar"], [])
        self.assertEqual(len(self.cli("security")["yerelRaporlar"]), 1)

    def test_move_and_missing_source(self):
        self.cli("init")
        self.cli("security", "--add", self.report())
        moved = self.project.rename(self.base / "moved")
        db = self.home / "registry.sqlite3"
        cfg = moved / ".harness/project.json"
        before = (db.read_bytes(), cfg.read_bytes())
        self.cli("import", cwd=moved, expected=2)
        self.cli("init", cwd=moved, expected=2)
        self.cli("security", cwd=moved, expected=2)
        self.cli("relocate", self.project.name, ".", cwd=moved, expected=2)
        self.assertNotIn("yerelRaporlar", self.cli("check", cwd=moved, expected=1)[0])
        self.assertEqual(before, (db.read_bytes(), cfg.read_bytes()))
        other = self.base / "unrelated"
        other.mkdir()
        self.cli("init", cwd=other, home=self.base / "separate")
        self.cli("relocate", self.project.name, ".", "--confirm", cwd=other, expected=2)
        self.cli("relocate", self.project.name, ".", "--confirm", cwd=moved)
        self.cli("import", cwd=moved)
        self.assertEqual(self.cli("security", "--show", "ornek-03", cwd=moved)["kayit"], "ornek-03")

    def test_fork_is_independent(self):
        self.cli("init")
        self.cli("security", "--add", self.report())
        copy = self.base / "copy"
        shutil.copytree(self.project, copy)
        manifest = ".harness/project.json"
        old = (self.project / manifest).read_bytes()
        self.cli("import", cwd=copy, expected=2)
        self.cli("fork", ".", "--name", "Yeni", expected=2)
        self.cli("fork", ".", "--name", "kirtasiye örnek", cwd=copy, expected=2)
        self.cli("relocate", self.project.name, ".", "--confirm", cwd=copy, expected=2)
        self.assertEqual(old, (copy / manifest).read_bytes())
        self.cli("fork", ".", "--name", "Yeni", cwd=copy)
        self.assertEqual(old, (self.project / manifest).read_bytes())
        self.assertNotEqual(json.loads(old)["id"], json.loads((copy / manifest).read_bytes())["id"])
        self.assertEqual(self.cli("security", cwd=copy)["yerelRaporlar"], [])
        self.assertEqual(len(self.cli("security")["yerelRaporlar"]), 1)
        self.cli("import", cwd=copy)
        self.assertEqual(len(self.cli("check")), 2)

    def test_replaced_folder_and_nested_copy(self):
        self.cli("init")
        self.cli("security", "--add", self.report())
        archived = self.project.rename(self.base / "archived")
        shutil.copytree(archived, self.project)
        self.cli("import", expected=2)
        self.cli("security", "--show", "ornek-03", expected=2)
        self.cli("relocate", self.project.name, ".", "--confirm")
        nested = self.project / "subproject"
        shutil.copytree(archived, nested)
        self.cli("security", cwd=nested, expected=2)
        self.assertEqual(len(self.cli("security")["yerelRaporlar"]), 1)

    def test_legacy_profile_requires_binding(self):
        self.cli("init")
        self.cli("security", "--add", self.report())
        db = sqlite3.connect(self.home / "registry.sqlite3")
        with db:
            db.executescript("""ALTER TABLE projects RENAME TO newer;
                CREATE TABLE projects(id TEXT PRIMARY KEY, name TEXT NOT NULL, slug TEXT UNIQUE, root TEXT UNIQUE);
                INSERT INTO projects SELECT id,name,slug,root FROM newer;
                DROP TABLE newer;""")
        db.close()
        self.cli("security", expected=2)
        self.cli("import", expected=2)
        self.cli("relocate", self.project.name, ".", "--confirm")
        self.assertEqual(len(self.cli("security")["yerelRaporlar"]), 1)

    def test_missing_and_foreign_paths(self):
        self.cli("init")
        (self.project/".harness/project/DURUM.md").rename(self.project/"moved.md")
        self.assertTrue(self.cli("check", expected=1)[0]["uyarilar"])
        path = self.project/".harness/project.json"
        data = json.loads(path.read_text(encoding="utf8"))
        for invalid in ("../private.md", "/x.md", "C:/private.md", ".env", "DURUM.md:alt.md"):
            data["documents"]["durum"] = invalid
            path.write_text(json.dumps(data), encoding="utf8")
            self.cli("resume", expected=1)

    def test_unknown_manifest_left_alone(self):
        directory = self.project / ".harness"
        directory.mkdir()
        (directory/"original").write_bytes(b"data")
        self.cli("import",expected=2)
        self.assertEqual([p.name for p in directory.iterdir()], ["original"])

    def test_local_records_and_duplicates(self):
        self.cli("init")
        file = self.report()
        self.cli("security", "--add", file)
        self.cli("security", "--add", file, expected=2)
        self.assertEqual(self.cli("security", "--show", "ornek-03")["kayit"], "ornek-03")
        self.cli("security", "--add", self.report(proje="Başka proje"), expected=2)

    def test_evidence(self):
        self.cli("init")
        item = {"konu":"Örnek","ifade":"Gözlem","durum":"dogrulandi"}
        self.cli("security","--add",self.report(gozlemler=[item]),expected=2)
        item.update(durum="celiski",kanit=["A","A"],eksikKanit="İkinci kayıt")
        self.cli("security","--add",self.report(gozlemler=[item]),expected=2)
        item.update(durum="belirsiz",engel="Gözlem eksik")
        self.cli("security","--add",self.report(gozlemler=[item]),expected=2)

    def test_private_text(self):
        self.cli("init")
        self.cli("handoff","--done","API_KEY=test","--next","Bak","--verified","Yok",expected=2)
        self.cli("security","--add",self.report(serbestNot="user@example.com"),expected=2)
        self.assertEqual(self.cli("history"), [])

    def test_stale_revision(self):
        folder = self.project/".git/refs/heads"
        folder.mkdir(parents=True)
        (self.project/".git/HEAD").write_text("ref: refs/heads/main")
        ref = folder / "main"
        ref.write_text("a"*40)
        self.cli("import")
        result = self.cli("security","--add",self.report(surum="a"*40))
        self.assertEqual(result["yerelRaporlar"][0]["eslesme"], "HEAD ile eşleşiyor")
        ref.write_text("b"*40)
        self.assertEqual(self.cli("security")["yerelRaporlar"][0]["eslesme"], "Yeniden doğrulama gerekli")

    def test_html_is_passive(self):
        self.cli("init")
        self.cli("handoff","--done","<script>alert(1)</script>","--next","A","--verified","B")
        self.cli("security","--add",self.report(serbestNot="PRIVATE-CONTENT"))
        html = Path(self.cli("dashboard")["panel"]).read_text(encoding="utf8")
        self.assertNotIn("<script>",html)
        self.assertIn("&lt;script&gt;",html)
        self.assertNotIn("PRIVATE-CONTENT",html)
        self.assertIn("default-src 'none'",html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
