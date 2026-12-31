"""Offline CLI tests. Every test owns both its device and its personal store."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parent


class PersonalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.root = self.base / "Kişisel Arşiv"
        self.local = self.base / "device"

    def cli(self, *args, status=0):
        env = dict(os.environ, HARNESS_DEVICE_DIR=str(self.local), HARNESS_WORKSPACE_DIR=str(self.root))
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(BASE/"harness.py"),
                               *args, "--json"], cwd=self.base, env=env, capture_output=True,
                              encoding="utf8", timeout=20)
        self.assertEqual(proc.returncode, status, proc.stderr+proc.stdout)
        self.assertNotIn("Traceback", proc.stderr)
        if status!=2:
            return json.loads(proc.stdout)

    def init(self):
        self.cli("memory","init","--confirm")

    def note(self, op, title="Işık", *extras, status=0):
        return self.cli("memory",op,title,"--category","Oyun","--note","Sahnede ölç",
                        "--tags","Unity,kamera",*extras,status=status)

    def resource(self, action, url="https://example.org/library", status=0):
        return self.cli("resources",action,"Örnek","--note","Yalıtılmış test",
                        "--category","Yazılım","--url",url,"--confirm",status=status)

    def test_portable_only_after_explicit_approval(self):
        self.assertTrue(self.cli("memory","init")["onizleme"])
        self.assertFalse(self.root.exists())
        self.init()
        self.assertTrue(self.note("add")["onizleme"])
        a = self.note("propose","Öneri A","--confirm")["kayit"]["id"]
        b = self.note("propose","Öneri B","--confirm")["kayit"]["id"]
        self.assertEqual(self.cli("memory","pending")["toplam"],2)
        self.cli("memory","approve",a)
        self.assertFalse(list((self.root/"Memory").glob("*.json")))
        self.assertEqual(self.cli("memory","search","Unity")["toplam"],0)
        self.cli("memory","approve",a,"--confirm")
        self.cli("memory","approve",a,"--confirm",status=2)
        first = self.local
        copy = self.base / "copy"
        shutil.copytree(self.root,copy)
        self.root, self.local = copy, self.base/"device2"
        self.assertEqual(self.cli("memory","pending")["toplam"],0)
        self.assertEqual(self.cli("memory","list")["kayitlar"][0]["id"],a)
        self.assertFalse(self.local.exists())
        self.local = first
        self.cli("memory","reject",b,"--confirm")
        self.assertEqual(self.cli("memory","pending")["toplam"],0)
        self.assertFalse((self.local/"registry.sqlite3").exists())

    def test_direct_search_archive_and_restore(self):
        self.init()
        item = self.note("add","Işık","--kind","preference","--confirm")["kayit"]
        self.note("add","Işık","--kind","preference","--confirm",status=2)
        self.assertEqual(self.cli("memory","search","ISIK olc","--category","oyun")["toplam"],1)
        self.assertEqual(self.cli("memory","search","KAMERA","--limit","1")["toplam"],1)
        self.cli("memory","archive",item["id"],"--confirm")
        self.assertEqual(self.cli("memory","list")["toplam"],0)
        self.assertEqual(self.cli("memory","list","--state","archived")["toplam"],1)
        self.cli("memory","restore",item["id"],"--confirm")
        self.assertEqual(self.cli("memory","show",item["id"])["kayit"]["tur"],"preference")
        self.assertFalse(self.local.exists())

    def test_resources_offline_and_scope(self):
        self.init()
        r = self.resource("propose")["kayit"]["id"]
        self.cli("memory","approve",r,"--confirm",status=2)
        self.cli("resources","approve",r,"--confirm")
        self.resource("add","https://EXAMPLE.org/library/",status=2)
        args = ("resources","rate",r,"verified","--note","Örnek geçti","--confirm")
        self.cli(*args,status=2)
        self.cli(*args,"--env","Yerel test")
        self.cli("resources","archive",r,"--confirm")
        self.cli("resources","restore",r,"--confirm")
        result = self.cli("resources","search","yalitilmis","--state","verified")
        self.assertEqual(result["kayitlar"][0]["ortam"],"Yerel test")
        self.assertEqual(self.cli("memory","list")["toplam"],0)

    def test_direct_resource_and_private_boundary(self):
        self.init()
        obj = self.resource("add","https://github.com/example/demo")["kayit"]
        self.assertEqual(obj["durum"],"saved")
        self.assertEqual(self.cli("resources","list","--category","yazilim")["toplam"],1)
        self.assertFalse(self.local.exists())
        self.init()
        self.assertEqual(self.cli("resources","show",obj["id"])["kayit"],obj)
        if shutil.which("git"):
            subprocess.run(["git","init","--quiet"],cwd=self.root,check=True)
            for rel in ["registry.sqlite3","logs/file.txt","Skills/demo/SECRET","Memory/foo.txt"]:
                self.assertEqual(subprocess.run(["git","check-ignore","-q",rel],cwd=self.root).returncode,0)
            for rel in ["harness.json","Resources/"+obj["id"]+".json","Memory/test.json"]:
                self.assertEqual(subprocess.run(["git","check-ignore","-q",rel],cwd=self.root).returncode,1)

    def test_invalid_input(self):
        self.init()
        for url in ("file:///home/private","https://user:pass@example.org/",
                    "https://example.org/?key=x","https://example.org/#fragment"):
            self.resource("add",url,status=2)
        self.note("add","token=example","--confirm",status=2)
        self.cli("memory","show","../outside",status=2)
        self.cli("memory","list","--limit","100",status=2)

    def test_keep_existing_files_and_separate_roots(self):
        self.root.mkdir()
        (self.root/"note.txt").write_text("keep")
        self.cli("memory","init","--confirm",status=2)
        self.assertEqual((self.root/"note.txt").read_text(),"keep")
        self.root=self.local/"sub"
        self.cli("memory","init",status=2)
        self.root=BASE/"private"
        self.cli("memory","init",status=2)
        (self.base/".git").mkdir()
        self.root=self.base/"nested"
        self.cli("memory","init",status=2)

    def test_personal_skill_comparison_never_installs(self):
        self.init()
        src=self.root/"Skills"/"demo"
        src.mkdir()
        (src/"SKILL.md").write_text("hello")
        dest=self.base/"tools"
        other=self.base/"empty"
        shutil.copytree(src,dest/"demo")
        args=("skills","--personal","--codex",str(dest),"--claude",str(other))
        result=self.cli(*args,status=1)["karsilastirma"]
        self.assertEqual([i["durum"] for i in result],["Aynı","Eksik"])
        self.assertFalse(other.exists())
