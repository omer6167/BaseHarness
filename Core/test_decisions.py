"""Project-level user decisions using isolated, fictional projects only."""
import json
import shutil
import unittest

import test_harness


class DecisionTests(unittest.TestCase):
    setUp = test_harness.TestHarness.setUp
    cli = test_harness.TestHarness.cli
    report = test_harness.TestHarness.report
    setup_requirement = test_harness.TestHarness.setup_requirement
    observation = test_harness.TestHarness.observation
    snapshot = test_harness.TestHarness.snapshot
    event = test_harness.TestHarness.event
    enable = test_harness.TestHarness.enable

    def test_neutral_start_does_not_reveal_review_or_decision(self):
        self.setup_requirement("inceleme")
        plan = self.cli("automation", "--enable", "--neutral")
        self.assertTrue(plan["tarafsizBaslangic"])
        self.assertFalse(self.cli("automation")["etkin"])
        self.cli("automation", "--enable", "--neutral", "--confirm")
        config = json.loads((self.project/".claude/settings.local.json").read_text(encoding="utf8"))
        self.binding = config["hooks"]["SessionStart"][0]["hooks"][0]["command"].split()[-1]
        start = self.event("SessionStart", "claude", probe=True)
        text = start["hookSpecificOutput"]["additionalContext"]
        self.assertIn("harness resume --brief", text)
        self.assertIn("harness security --question", text)
        self.assertNotIn("R7", text)
        self.assertLess(len(text), 400)
        self.review()
        self.cli("decision", "--set", "accept", "--confirm")
        self.cli("checkpoint","--done","ÖZEL-İŞ","--next","Sonraki","--verified","Doğrulandı")
        for agent in ("codex", "claude"):
            self.assertEqual(start, self.event("SessionStart", agent, probe=True))
        self.assertEqual(len(text), self.cli("tokens")["acilis"]["karakter"])
        self.assertNotIn("guvenlik", self.cli("resume", "--brief"))
        self.assertEqual("Kabul edildi", self.cli("decision")["durum"])
        self.review("iki", "bagimsiz", "fail")
        self.assertEqual("Çelişki", self.cli("decision")["teknik"])
        self.assertEqual(start, self.event("SessionStart", "claude"))
        self.assertEqual(self.event("SessionEnd", "claude"), {})

    def test_neutral_setup_is_explicit_and_reversible(self):
        self.setup_requirement("inceleme")
        original = self.snapshot()
        self.cli("automation", "--neutral", expected=2)
        self.enable()
        self.cli("automation", "--enable", "--neutral", "--confirm", expected=2)
        self.assertFalse(self.cli("automation")["tarafsizBaslangic"])
        self.cli("automation", "--disable", "--confirm")
        self.cli("automation", "--enable", "--neutral", "--confirm")
        self.assertTrue(self.cli("automation", "--enable", "--confirm")["tarafsizBaslangic"])
        self.cli("automation", "--disable", "--confirm")
        self.assertEqual(self.snapshot(), original)

    def review(self, ref="bir", kind="ilk", outcome="pass", env="Örnek cihaz", conflict=False):
        basis = self.cli("security", "--question", "R7", "--env", env)["soruDayanagi"]
        note = dict(konu="R7", ifade="ÖZEL-RAPOR", durum="dogrulandi", kanit=["ÖZEL-KANIT"],
                    soruDayanagi=basis)
        if conflict:
            note.update(durum="celiski", kanit=["bir","iki"], eksikKanit="Yeni kayıt")
        file = self.report(kayit=ref, gorus=kind, oncekiKayitlar=[], surum="a"*40, ortam=env,
                           gozlemler=[note], arac="ÖZEL-ARAÇ")
        self.cli("security", "--add", file)
        if outcome:
            return self.observation("inceleme", outcome, "--env", env, "--report", ref)

    def test_optional_preview_and_single_review(self):
        self.setup_requirement("inceleme")
        self.assertEqual(self.cli("decision")["ikinciGorus"], "optional")
        self.cli("decision", "--set", "accept", "--confirm", expected=2)
        self.review()
        before = self.snapshot()
        state = self.cli("decision", "--set", "accept")
        self.assertTrue(state["onizleme"])
        self.assertIsNone(state["sonKarar"])
        self.assertEqual(state["durum"], "Kullanıcı kararı bekleniyor")
        self.assertEqual(before, self.snapshot())
        self.assertTrue(self.cli("track")["bekleyenKarar"])
        decision = self.cli("decision", "--set", "accept", "--confirm")
        self.assertTrue(decision["tamamlandi"])
        self.assertEqual(decision["ciftGorus"], [])
        self.assertFalse(self.cli("track")["bekleyenKarar"])
        # A settled decision stays in its own command. It does not enter every session.
        self.assertNotIn("guvenlik", self.cli("resume","--brief"))
        self.assertEqual(self.cli("decision","--history")["gecmis"][0]["kapsam"], ["R7"])
        self.assertEqual(len(self.cli("evidence")["kanitlar"]), 1)

    def test_second_policy_and_independent_pair(self):
        self.setup_requirement("inceleme")
        self.assertTrue(self.cli("decision","--second","required")["onizleme"])
        self.assertEqual(self.cli("decision")["ikinciGorus"],"optional")
        self.cli("decision","--second","required","--confirm")
        self.review()
        self.review("baska","bagimsiz",env="Ayrı ortam")
        self.assertEqual(self.cli("decision")["durum"],"İkinci görüş bekleniyor")
        self.cli("decision","--set","accept","--confirm",expected=2)
        self.cli("decision","--set","accept-risk","--reason","Risk","--confirm",expected=2)
        self.review("iki","bagimsiz")
        self.assertEqual(self.cli("decision")["ciftGorus"],["R7"])
        self.assertTrue(self.cli("decision","--set","accept","--confirm")["tamamlandi"])
        self.cli("decision","--second","optional","--confirm")
        self.assertFalse(self.cli("decision")["tamamlandi"])

    def test_user_risk_is_not_technical_success(self):
        self.setup_requirement("inceleme")
        self.review(outcome="unknown", conflict=True)
        self.cli("decision","--set","accept","--confirm",expected=2)
        for reason in ([],["--reason"," "],["--reason","user@example.com"]):
            self.cli("decision","--set","accept-risk","--confirm",*reason,expected=2)
        reason = "YEREL-GEREKÇE"
        data = self.cli("decision","--set","accept-risk","--confirm","--reason",reason)
        self.assertTrue(data["tamamlandi"])
        self.assertEqual(data["durum"],"Risk kabul edildi")
        self.assertEqual(data["teknik"],"Çelişki")
        summary = self.cli("track")
        self.assertTrue(summary["eksikKanit"])
        self.assertTrue(summary["gereksinimler"][0]["celiski"])
        self.assertIsNone(summary["sonDogrulama"])
        self.assertEqual(self.cli("decision","--history")["gecmis"][0]["yerelGerekce"], reason)
        self.cli("dashboard")
        html = (self.home/"panel.html").read_text(encoding="utf8")
        self.assertIn("Risk kabul edildi",html)
        self.assertIn("Teknik sonuç · Çelişki",html)
        files = b"".join(v for v in self.snapshot().values() if v)
        for secret in (reason,"ÖZEL-RAPOR","ÖZEL-KANIT","ÖZEL-ARAÇ","TEST-PRIVATE-123"):
            self.assertNotIn(secret.encode(),files)
        self.assertNotIn(reason, html + str(self.cli("resume")))

    def test_superseded_review_cannot_complete_required_pair(self):
        self.setup_requirement("inceleme")
        self.cli("decision","--second","required","--confirm")
        self.review()
        second = self.review("iki","bagimsiz")
        self.observation("inceleme","pass","--report","bir","--replaces",second["kayit"])
        state = self.cli("decision")
        self.assertEqual(state["gorusler"]["R7"]["raporSayisi"],1)
        self.assertEqual(state["durum"],"İkinci görüş bekleniyor")
        self.cli("decision","--set","accept","--confirm",expected=2)

    def test_later_review_and_history(self):
        self.setup_requirement("inceleme")
        self.review()
        first = self.cli("decision","--set","accept","--confirm")["sonKarar"]
        self.review("ikinci","bagimsiz",None)
        stale = self.cli("decision")
        self.assertFalse(stale["tamamlandi"])
        self.assertEqual(stale["durum"],"Yeniden değerlendirme gerekli")
        self.cli("decision","--set","accept","--confirm",expected=2)
        self.observation("inceleme","fail","--report","ikinci")
        self.assertEqual(self.cli("decision")["teknik"],"Çelişki")
        for choice in ("request-fix","reject"):
            self.assertFalse(self.cli("decision","--set",choice,"--confirm")["tamamlandi"])
        entries = self.cli("decision","--history")["gecmis"]
        self.assertEqual([s["karar"] for s in entries],["accept","request-fix","reject"])
        self.assertEqual(entries[0]["kayit"],first["kayit"])

    def test_scope_revision_and_new_evidence(self):
        self.setup_requirement("inceleme,yerel")
        self.review()
        self.cli("decision","--set","accept","--confirm",expected=2)
        self.observation("yerel")
        self.cli("decision","--set","accept","--confirm")
        self.observation("yerel")
        self.assertFalse(self.cli("decision")["tamamlandi"])
        self.cli("decision","--set","accept","--confirm")
        self.head.write_text("b"*40)
        self.assertFalse(self.cli("decision")["tamamlandi"])
        self.head.write_text("a"*40)
        self.cli("track","--id","G2","--title","İkinci konu","--needs","inceleme")
        self.assertFalse(self.cli("decision")["tamamlandi"])
        self.cli("decision","--set","accept","--confirm",expected=2)

    def test_second_device_and_fork(self):
        self.setup_requirement("inceleme")
        self.review()
        self.cli("decision","--set","accept","--confirm","--reason","yerel not")
        other = self.base/"other"
        shutil.copytree(self.project,other)
        opts = dict(cwd=other,home=self.base/"device2")
        self.cli("import",**opts)
        state = self.cli("decision","--history",**opts)
        self.assertEqual(state["sonKarar"]["karar"],"accept")
        self.assertIsNone(state["gecmis"][0]["yerelGerekce"])
        self.assertFalse(state["tamamlandi"])
        self.assertEqual(state["yenilemeNedeni"],"Yerel kanıt yok")
        self.cli("fork",".","--name","Bağımsız proje",cwd=other)
        self.assertIsNone(self.cli("decision",cwd=other)["sonKarar"])

    def test_no_scope_or_revision_and_hook_privacy(self):
        self.setup_requirement("kod")
        self.cli("decision","--set","reject","--confirm",expected=2)
        self.cli("track","--id","R7","--needs","inceleme")
        self.review(outcome="fail")
        self.assertEqual(self.cli("decision")["teknik"],"Başarısız")
        self.enable()
        def start():
            return self.event("SessionStart",probe=True)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Güvenlik testi başarısız",start())
        self.cli("decision","--set","accept-risk","--reason","PRIVATE-REASON","--confirm")
        text = start()
        self.assertNotIn("Güvenlik",text)
        self.assertNotIn("Karar bekliyor",text)
        self.assertNotIn("PRIVATE-REASON",text)
        self.assertNotIn("ÖZEL-RAPOR",text)
        self.head.unlink()
        self.cli("decision","--set","accept-risk","--confirm","--reason","Risk",expected=2)
        self.assertFalse(self.cli("decision")["tamamlandi"])
