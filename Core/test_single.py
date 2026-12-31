"""One self-contained folder, with a different name and no other installation."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE=Path(__file__).resolve().parent


class Standalone(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.outer=Path(tmp.name).resolve()
        self.root=self.outer/"Deniz Çalışma"
        self.core=self.root/"Core"
        self.core.mkdir(parents=True)
        for code in BASE.glob("*.py"):
            if not code.name.startswith("test_"):
                shutil.copyfile(code,self.core/code.name)
        shutil.copytree(BASE/"skills",self.core/"skills")
        shutil.copytree(BASE.parent/"Dashboard",self.root/"Dashboard")
        self.env={k:v for k,v in os.environ.items() if k not in ("HARNESS_WORKSPACE_DIR","HARNESS_DEVICE_DIR")}
        self.env.update(LOCALAPPDATA=str(self.outer/"Unused"),USERPROFILE=str(self.outer/"TestUser"),
                        HOME=str(self.outer/"TestUser"),CODEX_HOME=str(self.outer/"TestUser/.codex"),
                        CLAUDE_CONFIG_DIR=str(self.outer/"TestUser/.claude"))

    def cli(self,*args,status=0):
        result=subprocess.run([sys.executable,"-B","-I","-X","utf8",str(self.core/"harness.py"),*args,"--json"],
                              env=self.env,cwd=self.outer,capture_output=True,encoding="utf8",timeout=30)
        self.assertEqual(result.returncode,status,result.stderr)
        if not status:
            return json.loads(result.stdout)

    def test_no_sibling_dependency(self):
        self.assertTrue(self.cli("memory","init")["onizleme"])
        self.assertFalse((self.root/"Settings").exists())
        self.cli("memory","init","--confirm")
        self.assertTrue((self.root/"Settings/harness.json").is_file())
        self.cli("instructions","add","Deniz","--note","Kısa","--category","Ortak","--confirm")
        self.assertEqual(len(list((self.root/"Instructions").glob("*.json"))),1)
        self.assertEqual(self.cli("memory","list")["toplam"],0)
        self.assertEqual(self.cli("instructions","list")["toplam"],1)
        self.assertEqual(Path(self.cli("doctor")["merkez"]),self.root)
        self.assertTrue((self.root/"Projects/.local/registry.sqlite3").is_file())
        self.assertTrue(Path(self.cli("dashboard")["panel"]).is_relative_to(self.root))
        self.assertEqual(set(self.outer.iterdir()), {self.root})
        self.assertFalse((self.outer/"Unused/HarnessCore").exists())

    def test_missing_identity_never_overwrites_records(self):
        (self.root/"Memory").mkdir()
        data=self.root/"Memory/old.json"
        data.write_text("{}")
        self.cli("memory","init","--confirm",status=2)
        self.assertEqual(data.read_text(),"{}")
        self.assertFalse((self.root/"Settings/harness.json").exists())

    def test_fresh_dashboard(self):
        s="import sys;sys.path.insert(0,sys.argv[1]);import harness as h,desk,personal as p,json;p.init(h,p.location(h),True);print(json.dumps(desk.snapshot(h)))"
        data=json.loads(subprocess.check_output([sys.executable,"-I","-B","-X","utf8","-c",s,str(self.core)],
                                                env=self.env,cwd=self.outer,timeout=30))
        self.assertEqual(data["workspace"],self.root.name)
        self.assertEqual(data["rows"],[])
        self.assertEqual(data["projects"],[])
        self.assertFalse(data["learning"])
        self.assertFalse(data["activity"])
        self.assertEqual(data["errors"],[])
        self.assertEqual(data["inventory"]["groups"],{"Harness":2})
