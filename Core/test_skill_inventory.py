import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import harness as h
import personal
import skill_inventory as inv


class InventoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name).resolve()
        self.pilot=self.home/"Pilot"
        self.mine=self.home/"Vault"
        fake=patch.object(Path,"home",return_value=self.home)
        fake.start()
        self.addCleanup(fake.stop)
        env=patch.object(os, "environ", dict(os.environ,HARNESS_DEVICE_DIR=str(self.home/"Device"),HARNESS_WORKSPACE_DIR=str(self.mine),
                       CODEX_HOME=str(self.home/".codex"),CLAUDE_CONFIG_DIR=str(self.home/".claude")))
        env.start()
        self.addCleanup(env.stop)
        personal.init(h,self.mine,True)
        h.home().mkdir()

    def skill(self,rel,desc="Deneme"):
        folder=self.home/rel
        folder.mkdir(parents=True)
        file=folder/"SKILL.md"
        file.write_text("---\nname: demo\ndescription: "+desc+"\n---\nDemo text",encoding="utf8")
        return file

    def test_shared_and_personal(self):
        self.skill(".agents/skills/demo")
        self.skill(".claude/skills/demo")
        self.skill("Vault/Skills/demo")
        data=inv.inventory(h)
        items=[r for r in data["items"] if r["name"]=="demo"]
        self.assertEqual(len(items),1)
        self.assertEqual(data["common"],1)
        self.assertEqual(items[0]["states"],{"Codex":"Güncel","Claude":"Güncel"})
        (self.home/".claude/skills/demo/note.md").write_text("edit")
        self.assertEqual(inv.inventory(h)["items"][-1]["states"]["Claude"],"Farklı")

    def test_system_user_and_trash(self):
        self.skill(".codex/skills/.system/one")
        self.skill(".codex/skills/two")
        self.skill(".claude/skills/.trash/hidden")
        self.skill(".agents/skills/three")
        self.skill(".claude/skills/three")
        data=inv.inventory(h)
        self.assertEqual(data["groups"],{"Harness":2,"Sistem":1,"Kullanıcı":2})
        self.assertEqual(data["totals"],{"Codex":3,"Claude":1})
        self.assertEqual(data["common"],1)

    def test_versions_and_registry(self):
        self.skill(".codex/plugins/cache/v/demo/1/skills/one")
        self.skill(".codex/plugins/cache/v/demo/2/skills/one")
        f=self.skill(".claude/plugins/cache/x/demo/2/skills/one")
        config=self.home/".claude/plugins/installed_plugins.json"
        config.write_text(json.dumps({"plugins":{"demo@x":[{"installPath":str(f.parents[2])}]}}))
        data=inv.inventory(h)
        self.assertEqual(data["groups"]["Eklenti"],1)
        s=data["items"][-1]
        self.assertEqual(len(s["copies"]),3)
        self.assertEqual(s["states"],{"Codex":"Önbellek","Claude":"Kurulum kayıtlı"})

    def test_project_scoped(self):
        self.skill("Pilot/.agents/skills/game")
        self.skill(".agents/skills/game")
        self.assertNotIn("Proje",inv.inventory(h)["groups"])
        (h.home()/"skill-projects.json").write_text(json.dumps([str(self.pilot)]))
        self.assertEqual(inv.inventory(h)["groups"]["Proje"],1)

    def test_no_arbitrary_file_or_stale_source(self):
        f=self.skill(".agents/skills/demo","<img onerror=example>")
        data=inv.inventory(h)
        token=data["items"][-1]["copies"][0]["id"]
        self.assertNotIn("Demo text",str(data))
        self.assertIn("Demo text",inv.inventory(h,token)["text"])
        f.write_text("changed")
        for key in ("../other",str(f),"a"*64,token):
            with self.assertRaises(ValueError):
                inv.inventory(h,key)

    def test_no_hardlink(self):
        f=self.skill(".agents/skills/demo")
        os.link(f,self.home/"different.md")
        data=inv.inventory(h)
        self.assertNotIn("Kullanıcı",data["groups"])
        self.assertTrue(data["warnings"])

    def test_block_description(self):
        self.assertEqual(inv.description("---\ndescription: >-\n  one\n  two\nname: example\n---\nstep"),"one two")
