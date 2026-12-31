import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import harness as h
import desk
import personal as p
import project_view as v


class ProjectView(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        for patcher in (patch.object(os, "environ", dict(os.environ,HARNESS_WORKSPACE_DIR=str(self.base/"My"),HARNESS_DEVICE_DIR=str(self.base/"Device"))),
                        patch.object(Path,"home",return_value=self.base)):
            patcher.start()
            self.addCleanup(patcher.stop)
        p.run(h,h.parser().parse_args(["memory","init","--confirm"]))
        self.one=self.make("Oyun")
        self.two=self.make("Site")

    def make(self,name):
        root=self.base/"Projeler"/name
        (root/".git/info").mkdir(parents=True)
        (root/".git/HEAD").write_text("a"*40)
        (root/"DURUM.md").write_text("# Durum\n\n## Sıradaki\n\n- **İlk** iş\n- İkinci\n",encoding="utf8")
        (root/"ROADMAP.md").write_text("- [x] Biten\n- [ ] Kalan\n  - [X] Alt\n",encoding="utf8")
        return root

    def call(self,route,**data):
        return desk.projects(h,route,data)

    def test_link_from_the_panel_shows_documents(self):
        before={f:f.read_bytes() for f in self.one.rglob("*.md")}
        preview=self.call("/link",path=str(self.one))
        self.assertEqual(preview["docs"],{"durum":"DURUM.md","plan":"ROADMAP.md"})
        self.assertFalse((self.one/".harness").exists())
        self.assertEqual(self.call("/link",path=str(self.one),name="Oyunum",confirm=True),{"name":"Oyunum","uyari":""})
        self.assertTrue((self.one/".claude/settings.local.json").is_file())
        self.assertEqual(before,{f:f.read_bytes() for f in before})
        [item]=desk.snapshot(h)["projects"]
        self.assertEqual((item["name"],item["brief"]["done"],item["brief"]["total"]),("Oyunum",2,3))
        self.assertEqual(item["brief"]["next"],"İlk iş")
        self.assertEqual(item["brief"]["now"],["İkinci"])
        (self.one/"DURUM.md").write_text("# Durum\n\n## Sıradaki oturum\n- **Yer:** A\n- **Sıradaki iş:** B\n",encoding="utf8")
        brief=desk.snapshot(h)["projects"][0]["brief"]
        self.assertEqual((brief["next"],brief["now"]),("B",["**Yer:** A"]))
        self.assertIn("Kalan",self.call("/doc",project="Oyunum",key="plan")["text"])
        self.assertEqual([c["name"] for c in self.call("/candidates")["items"]],["Site"])

    def test_workspace_is_not_listed_as_a_project(self):
        self.call("/link",path=str(self.one),confirm=True)
        self.call("/link",path=str(self.two),confirm=True)
        with patch.object(h,"WORKSPACE",self.two):
            self.assertEqual([x["name"] for x in desk.snapshot(h)["projects"]],["Oyun"])

    def test_display_name_does_not_depend_on_the_folder(self):
        self.assertEqual(desk.snapshot(h)["workspace"],"My")
        file=self.base/"My/harness.json"
        file.write_text(json.dumps(dict(json.loads(file.read_text(encoding="utf8")),name="Demo")),encoding="utf8")
        self.assertEqual(desk.snapshot(h)["workspace"],"Demo")

    def test_skill_labels_are_optional(self):
        self.assertEqual(desk.snapshot(h)["skillNotes"],{})
        file=self.base/"My/Skills/labels.json"
        file.write_text(json.dumps({"demo":{"title":"Deneme","text":"Kısa"},"bozuk":3}),encoding="utf8")
        self.assertEqual(desk.snapshot(h)["skillNotes"],{"demo":{"title":"Deneme","text":"Kısa"}})
        file.write_text("[",encoding="utf8")
        self.assertIn("Beceri açıklamaları okunamadı.",desk.snapshot(h)["errors"])

    def test_only_mapped_documents_open(self):
        self.call("/link",path=str(self.one),confirm=True)
        (self.one/".env").write_text("gizli")
        for key in (".env","../Site/DURUM.md","mimari"):
            with self.assertRaises(ValueError):
                self.call("/doc",project="Oyun",key=key)

    def test_existing_agent_settings_are_kept(self):
        file=self.two/".claude/settings.local.json"
        file.parent.mkdir()
        file.write_text('{"permissions":{"allow":["Bash(ls:*)"]}}')
        # Without a working repository, Git cannot tell whether the file is shared.
        self.assertIn("Git kontrolü yapılamadı",self.call("/link",path=str(self.two),confirm=True)["uyari"])
        self.assertNotIn("hooks",json.loads(file.read_text()))
        (self.two/".git/HEAD").unlink()
        subprocess.run(["git","init","-q",str(self.two)],check=True)
        self.assertEqual(self.call("/link",path=str(self.two),confirm=True)["uyari"],"")
        data=json.loads(file.read_text())
        self.assertEqual(data["permissions"],{"allow":["Bash(ls:*)"]})
        self.assertIn("SessionStart",data["hooks"])

    def test_worktree_and_plain_folder_are_refused(self):
        self.call("/link",path=str(self.one),confirm=True)
        copy=self.base/"Projeler/Kopya"
        copy.mkdir()
        (copy/".git").write_text("gitdir: x")
        self.assertNotIn("Kopya",[c["name"] for c in self.call("/candidates")["items"]])
        for bad in (str(copy),str(self.base),"goreli",""):
            with self.assertRaises(ValueError):
                self.call("/link",path=bad,confirm=True)


if __name__=="__main__":
    unittest.main()
