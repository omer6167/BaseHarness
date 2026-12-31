import http.client
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
import harness as h
import desk
import personal as p
import skill_manager as sm


class LocalPilot(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.root=self.base/"BaseHarness"
        (self.root/"Core").mkdir(parents=True)
        (self.root/"Core/harness.py").touch()
        workspace=patch.multiple(h,WORKSPACE=self.root,ROOT=self.root/"Core")
        workspace.start()
        self.addCleanup(workspace.stop)
        env=patch.object(os, "environ", dict(os.environ,HARNESS_WORKSPACE_DIR="",HARNESS_DEVICE_DIR=""))
        env.start()
        self.addCleanup(env.stop)
        home=patch.object(Path,"home",return_value=self.base)
        home.start()
        self.addCleanup(home.stop)
        self.cli("memory","init","--confirm")
        self.item={"domain":"memory","action":"add","title":"Tercih","category":"Yazılım","note":"Sade görünüm"}

    def cli(self,*args):
        return p.run(h,h.parser().parse_args(args))

    def test_learning(self):
        args=("memory","learn","Bilgi","--category","Deneyim","--note","Kısa metin","--reason","Tercih","--confirm")
        with self.assertRaises(ValueError):
            self.cli(*args)
        desk.change(h,dict(action="settings",key="learning",value=True))
        self.assertEqual(self.cli(*args)["kayit"]["koken"],"agent")
        self.assertEqual(self.cli("instructions","list")["toplam"],0)
        self.cli("instructions","add","Kural","--note","Önce kontrol et","--category","Oyun","--confirm")
        self.assertEqual(self.cli("memory","list")["toplam"],1)
        self.assertEqual(self.cli("instructions","list","--category","Oyun")["toplam"],1)

    def test_sensitive(self):
        for note in ["Müşteri adı","TC kimlik","musteri verisi","a@b.co","token=123"]:
            with self.assertRaises(ValueError):
                desk.change(h,dict(self.item,note=note))
        self.assertEqual(self.cli("memory","list")["toplam"],0)

    def test_resources(self):
        for typ in ("onenote","word","pdf","folder"):
            desk.change(h,dict(self.item,domain="resources",type=typ,reference="Kılavuz"))
        desk.change(h,dict(self.item,domain="resources",url="https://example.com"))
        self.assertEqual(self.cli("resources","search","kilavuz")["toplam"],4)
        self.assertEqual(self.cli("resources","list")["toplam"],5)

    def test_review(self):
        item=self.cli("instructions","propose","Öneri","--category","Oyun","--note","Test","--confirm")["kayit"]
        self.assertEqual(self.cli("instructions","list")["toplam"],0)
        desk.change(h,dict(domain="instructions",id=item["id"],version=item["zaman"],action="approve"))
        self.assertEqual(self.cli("instructions","list")["toplam"],1)

    def test_edit_archive_and_delete(self):
        row=desk.change(h,self.item)["kayit"]
        data=dict(self.item,id=row["id"],version=row["zaman"],action="edit",title="Yeni")
        desk.change(h,data)
        with self.assertRaises(ValueError):
            desk.change(h,data)
        def update(action):
            row=self.cli("memory","show",data["id"])["kayit"]
            desk.change(h,dict(data,version=row["guncelleme"],action=action,verify="Yeni"))
        with self.assertRaises(ValueError):
            update("delete")
        update("archive")
        update("restore")
        update("archive")
        update("delete")
        self.assertFalse(list((self.root/"Memory").glob("*.json")))

    def test_activity(self):
        desk.change(h,dict(action="settings",key="activity",value=True))
        desk.change(h,self.item)
        self.cli("memory","search","Sade")
        view=desk.snapshot(h)
        self.assertFalse(view["errors"])
        self.assertEqual(len(view["events"]),2)
        self.assertNotIn("Sade",str(view["events"]))
        self.assertEqual(view["events"][0]["ids"],[view["rows"][0]["id"]])
        self.assertTrue(all(not i["personal"] for i in view["skills"]))

    def test_session_summaries(self):
        notes = [
            {"tur":"otomatik", "zaman":"2026-01-02", "arac":"codex",
             "degisen":["Kaynak"], "taban":"unused", "olay":"Stop"},
            {"tur":"ozet", "zaman":"2026-01-01", "done":"Bitti", "next":"Test", "verified":"not displayed"},
            {"tur":"invalid"}, {"tur":"otomatik", "zaman":"2026-01-01", "degisen":42}, None,
        ]
        with patch.object(h.automation, "notes", return_value=notes) as read:
            self.assertEqual(desk.session_summaries(h, None, {"id":1}), [
                {"time":"2026-01-02", "agent":"codex", "changes":["Kaynak"]},
                {"time":"2026-01-01", "done":"Bitti", "next":"Test"},
            ])
            read.assert_called_once_with(None, {"id":1}, 8)

    def test_skills(self):
        src=self.root/"Skills/demo"
        src.mkdir()
        file=src/"SKILL.md"
        file.write_text("v1")
        dst=self.base/".agents/skills/demo/SKILL.md"
        def skill(*more):
            return sm.run(h,h.parser().parse_args(["skills","--personal","--install","demo","--agent","codex",*more]))
        self.assertEqual(skill()["eklenecek"],["SKILL.md"])
        self.assertFalse(dst.exists())
        skill("--confirm")
        self.assertEqual(dst.read_text(),"v1")
        file.write_text("v2")
        skill("--confirm")
        self.assertEqual(dst.read_text(),"v2")
        skill("--rollback","--confirm")
        self.assertEqual(dst.read_text(),"v1")
        dst.write_text("edited")
        self.assertTrue(skill()["cakisma"])
        with self.assertRaises(ValueError):
            skill("--confirm")
        self.assertEqual(dst.read_text(),"edited")

    def test_local_http(self):
        with desk.Local(h) as server:
            def call(path,**headers):
                t=Thread(target=server.handle_request)
                t.start()
                c=http.client.HTTPConnection(server.host,timeout=12)
                c.request("POST",path,"{}",{"Content-Type":"application/json",**headers})
                r=c.getresponse()
                body=r.read()
                c.close()
                t.join(10)
                return r.status,body
            headers={"Origin":"http://"+server.host,"X-Harness":server.key}
            self.assertEqual(call("/read")[0],403)
            self.assertEqual(call("/read",**dict(headers,Origin="https://example.com"))[0],403)
            self.assertEqual(call("/read",**dict(headers,Host="example.com"))[0],403)
            self.assertEqual(call("/read",**headers)[0],200)
            self.assertEqual(call("/change",**headers)[0],400)
