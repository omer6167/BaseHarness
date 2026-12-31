"""Fictional review handoff. No reviewer service or real project is contacted."""
import json
import sqlite3
import unittest

import test_harness


class SecurityPilot(unittest.TestCase):
    setUp = test_harness.TestHarness.setUp
    cli = test_harness.TestHarness.cli
    report = test_harness.TestHarness.report
    snapshot = test_harness.TestHarness.snapshot
    setup_requirement = test_harness.TestHarness.setup_requirement
    observation = test_harness.TestHarness.observation

    def question(self):
        return self.cli("security", "--question", "r7", "--env", "Örnek cihaz")

    def add(self, ref, note, **changes):
        data = dict(kayit=ref, surum="a"*40, ortam="Örnek cihaz",
                    gorus="ilk", arac="Kurgusal A", oncekiKayitlar=[],
                    kapsam="Kurgusal şube testi", sinirlar=["Canlı ortam denenmedi."],
                    serbestNot="ÖZEL-NOT", gozlemler=[note, dict(konu="R8", ifade="DİĞER-KONU",
                                                            durum="incelenmedi")])
        data.update(changes)
        self.cli("security", "--add", self.report(**data))

    def test_independent_question_then_compare(self):
        self.setup_requirement("inceleme")
        title = "Kasiyer hangi şubelerin gün sonu özetini görebiliyor?"
        self.cli("track", "--id", "R7", "--title", title)
        before = self.snapshot()
        q = self.question()
        self.assertEqual(set(q), {"proje", "konu", "soru", "surum", "ortam", "soruDayanagi"})
        self.assertEqual((q["soru"], q["konu"], q["surum"]), (title, "R7", "a"*40))
        first = dict(konu="R7", soruDayanagi=q["soruDayanagi"], durum="dogrulandi",
                     ifade="Menüde yalnız kendi şubesi görüldü.", kanit=["Ekran 1"])
        self.add("ilk", first)
        self.observation("inceleme", "unknown", "--report", "ilk")
        self.assertEqual(self.question(), q)
        second = dict(first, ifade="Test kaydında iki şube var.", kanit=["Kayıt 2"],
                      eksikKanit="Hesabın ek rolleri", durum="belirsiz")
        self.add("ikinci", second, gorus="bagimsiz", arac="Kurgusal B")
        result = self.cli("security", "--compare", "R7", "ilk", "ikinci")
        self.assertTrue(result["ayniSurum"] and result["ayniOrtam"])
        a, b = result["kaynaklar"]
        self.assertTrue(a["headUyumlu"] and b["soruUyumlu"])
        self.assertEqual((a["gozlemler"], b["gozlemler"]), ([first], [second]))
        self.assertEqual((a["arac"], b["gorus"]), ("Kurgusal A", "bagimsiz"))
        self.assertNotIn("ÖZEL-NOT", str(result))
        self.observation("inceleme", "pass", "--report", "ikinci", expected=2)
        self.assertEqual(len(self.cli("security")["yerelRaporlar"]), 2)
        self.assertEqual(len(self.cli("evidence")["kanitlar"]), 1)
        self.assertTrue(self.cli("track")["eksikKanit"])
        self.assertEqual(before, self.snapshot())

    def test_different_context_and_missing_sources(self):
        self.setup_requirement("inceleme")
        note = dict(konu="R7", durum="dogrulandi", ifade="Özet göründü.", kanit=["Yerel 1"])
        self.add("A", note, ortam="Emülatör")
        self.add("B", note, surum="b"*40)
        for ref in ("A", "B"):
            self.observation("inceleme", "pass", "--report", ref, expected=2)
        self.assertEqual(self.cli("evidence")["kanitlar"], [])
        data = self.cli("security", "--compare", "R7", "A", "B")
        self.assertFalse(data["ayniSurum"] or data["ayniOrtam"])
        self.assertIsNone(data["kaynaklar"][0]["soruUyumlu"])
        self.assertFalse(data["kaynaklar"][1]["headUyumlu"])
        for pair in (("R7", "A", "A"), ("R7", "A", "yok"), ("R9", "A", "B")):
            self.cli("security", "--compare", *pair, expected=2)
        self.head.unlink()
        self.assertIsNone(self.question()["surum"])
        self.assertIsNone(self.cli("security", "--compare", "R7", "A", "B")["kaynaklar"][0]["headUyumlu"])
        self.cli("security", "--question", "R7", expected=2)
        self.cli("security", "--question", "R7", "--env", "user@example.com", expected=2)
        self.cli("security", "--question", "R9", "--env", "Yerel", expected=2)

    def test_question_changed_on_same_revision(self):
        self.setup_requirement("inceleme")
        note = dict(konu="R7", durum="dogrulandi", ifade="Özet görüldü.", kanit=["Örnek 1"],
                    soruDayanagi=self.question()["soruDayanagi"])
        self.add("A", note)
        self.observation("inceleme", "pass", "--report", "A")
        self.assertFalse(self.cli("track")["eksikKanit"])
        self.cli("track", "--id", "R7", "--title", "Hangi roller özet alabilir?")
        self.observation("inceleme", "pass", "--report", "A", expected=2)
        self.add("B", dict(note, soruDayanagi=self.question()["soruDayanagi"]))
        a, b = self.cli("security", "--compare", "R7", "A", "B")["kaynaklar"]
        self.assertIs(a["soruUyumlu"], False)
        self.assertIs(b["soruUyumlu"], True)
        self.cli("security", "--add", self.report(gozlemler=[dict(note, soruDayanagi="x")]), expected=2)

    def test_legacy_environment_mismatch_is_preserved_but_open(self):
        self.setup_requirement("inceleme")
        self.add("A", dict(konu="R7", durum="dogrulandi", ifade="Özet görüldü.", kanit=["Örnek 1"]))
        event = self.observation("inceleme", "pass", "--report", "A")
        # Simulate a pre-pilot ledger that allowed a different environment.
        event["ortam"] = "Başka ortam"
        db = sqlite3.connect(self.home / "registry.sqlite3")
        try:
            with db:
                db.execute("UPDATE evidence SET body=?", (json.dumps(event),))
        finally:
            db.close()
        summary = self.cli("track")
        self.assertTrue(summary["eksikKanit"])
        self.assertIsNone(summary["sonDogrulama"])
        self.assertEqual(self.cli("evidence")["kanitlar"], [event])
        self.observation("inceleme", "fail", "--report", "A")
        self.assertTrue(self.cli("track")["gereksinimler"][0]["celiski"])

    def resolution_fixture(self):
        self.setup_requirement("inceleme")
        common = dict(konu="R7", soruDayanagi=self.question()["soruDayanagi"])
        dispute = dict(common, durum="celiski", ifade="Şube listeleri farklı.",
                       kanit=["Menü A", "Liste A ve B"], eksikKanit="Özet erişimi")
        result = dict(common, durum="dogrulandi", ifade="A açıldı, B reddedildi.",
                      kanit=["Yalnız kasiyer rolüyle A içeriği görüldü, B reddedildi."])
        self.add("D", dispute, gorus="bagimsiz")
        return dispute, result

    def partial_fixture(self):
        self.setup_requirement("inceleme")
        common = dict(konu="R7", soruDayanagi=self.question()["soruDayanagi"])
        conflicts = [dict(common, durum="celiski", ifade=f"{branch} özetine erişim belirsiz.",
                          kanit=[f"{branch} açıldı", f"{branch} reddedildi"], eksikKanit="Aynı oturum")
                     for branch in "ABC"]
        verified = [dict(common, durum="dogrulandi", ifade=f"{branch} özeti {outcome}.",
                         kanit=[f"K oturumunda {branch} özeti {outcome}."])
                    for branch, outcome in (("B", "reddedildi"), ("A", "açıldı"), ("C", "reddedildi"))]
        self.add("uc", conflicts[0], gozlemler=conflicts)
        self.add("iki", verified[0], gozlemler=verified[:2], gorus="devam", oncekiKayitlar=["uc"])
        return conflicts, verified

    def test_partial_closure_tracks_each_conflict_and_reopens_only_retired_links(self):
        conflicts, verified = self.partial_fixture()
        before = self.cli("security", "--show", "uc")
        old = self.observation("inceleme", "unknown", "--report", "uc")
        first = self.observation("inceleme", "pass", "--report", "iki", "--replaces", old["kayit"],
                                 "--resolve-note", "uc", "1", "2", "--resolve-note", "uc", "2", "1")
        summary = self.cli("track")
        row = summary["gereksinimler"][0]
        counts = {"cozulen": 2, "acik": 1}
        self.assertEqual(row["raporCeliskileri"], counts)
        self.assertEqual(self.cli("resume", "--id", "R7")["raporCeliskileri"], counts)
        self.assertIn("Çelişki var", self.cli("resume", "--brief")["notlar"])
        self.assertEqual(row["durum"], "Çelişki")
        self.assertTrue(summary["eksikKanit"])
        self.assertIsNone(summary["sonDogrulama"])
        self.assertEqual([n.get("cozenGozlem") for n in row["gorusler"][:3]], [2, 1, None])
        self.assertEqual(self.cli("security", "--show", "uc"), before)
        self.assertEqual(self.cli("evidence")["kanitlar"], [old, first])
        self.add("son", verified[2], gorus="devam", oncekiKayitlar=["uc"])
        self.observation("inceleme", "pass", "--report", "son", "--resolve-note", "uc", "3", "1")
        self.assertFalse(self.cli("track")["eksikKanit"])
        self.observation("inceleme", "pass", "--report", "iki", "--replaces", first["kayit"])
        row = self.cli("track")["gereksinimler"][0]
        self.assertEqual(row["raporCeliskileri"], {"cozulen": 1, "acik": 2})
        self.assertEqual([n.get("cozenRapor") for n in row["gorusler"][:3]], [None, None, "son"])

    def test_partial_invalid_links_are_atomic(self):
        conflicts, verified = self.partial_fixture()
        self.add("copy", verified[0], gorus="devam", oncekiKayitlar=["uc"],
                 gozlemler=[verified[0], dict(verified[1], kanit=["A açıldı"])])
        args = ("inceleme", "pass", "--report", "iki")
        self.observation(*args, "--resolves", "uc", expected=2)
        link = ("--resolve-note", "uc", "1", "2")
        for source, target in (("0","1"), ("1","1"), ("x","1"), ("4","1"), ("2","3")):
            with self.subTest(source=source, target=target):
                self.observation(*args, *link, "--resolve-note", "uc", source, target, expected=2)
        self.observation("inceleme","pass","--report","copy",*link,expected=2)
        self.observation(*args, *link, "--resolves", "uc", expected=2)
        self.assertEqual(self.cli("evidence")["kanitlar"], [])
        row = self.cli("track")["gereksinimler"][0]
        self.assertEqual(row["raporCeliskileri"], {"cozulen": 0, "acik": 3})

    def test_note_numbers_use_full_report_order(self):
        conflicts, verified = self.partial_fixture()
        other = dict(verified[0], konu="R8")
        self.add("src", conflicts[1], gozlemler=[other, verified[1], conflicts[1]])
        self.add("dst", verified[0], gozlemler=[other, verified[0]], gorus="devam", oncekiKayitlar=["src"])
        args = ("inceleme", "pass", "--report", "dst", "--resolve-note", "src")
        for pair in (("1","2"), ("2","2"), ("3","1")):
            self.observation(*args, *pair, expected=2)
        self.observation(*args, "3", "2")
        row = self.cli("track")["gereksinimler"][0]
        note = next(v for v in row["gorusler"] if v["kayit"]=="src" and v["durum"]=="celiski")
        self.assertEqual((note["gozlemNo"], note["cozenGozlem"]), (3,2))
        self.assertEqual(row["raporCeliskileri"], {"cozulen": 1, "acik": 3})

    def test_explicit_resolution_preserves_history_and_can_reopen(self):
        dispute, result = self.resolution_fixture()
        original = self.cli("security", "--show", "D")
        old = self.observation("inceleme", "unknown", "--report", "D")
        self.add("Y", result, gorus="devam", oncekiKayitlar=["D"])
        bare = self.observation("inceleme", "pass", "--report", "Y", "--replaces", old["kayit"])
        self.assertIn("Çelişki var", self.cli("resume", "--brief")["notlar"])
        solved = self.observation("inceleme", "pass", "--report", "Y", "--resolves", "D",
                                  "--replaces", bare["kayit"])
        row = self.cli("track")["gereksinimler"][0]
        self.assertEqual(row["durum"], "Hedefler doğrulandı")
        self.assertEqual(row["gorusler"][0]["cozenRapor"], "Y")
        self.assertFalse(row["celiski"])
        self.assertNotIn("Çelişki var", self.cli("resume", "--brief")["notlar"])
        self.assertEqual(self.cli("security", "--show", "D"), original)
        self.assertEqual(self.cli("evidence")["kanitlar"], [old, bare, solved])
        self.observation("inceleme", "unknown", "--report", "Y", "--replaces", solved["kayit"])
        self.assertTrue(self.cli("track")["gereksinimler"][0]["celiski"])

    def test_resolution_is_limited_to_named_report_and_question(self):
        dispute, result = self.resolution_fixture()
        self.add("D2", dispute)
        self.add("Y", result, gorus="devam", oncekiKayitlar=["D","D2"])
        first = self.observation("inceleme", "pass", "--report", "Y", "--resolves", "D")
        self.assertTrue(self.cli("track")["gereksinimler"][0]["celiski"])
        self.observation("inceleme", "pass", "--report", "Y", "--resolves", "D",
                         "--resolves", "D2", "--replaces", first["kayit"])
        self.assertFalse(self.cli("track")["eksikKanit"])
        self.head.write_text("b"*40)
        self.assertTrue(self.cli("track")["eksikKanit"])
        self.head.write_text("a"*40)
        self.cli("track","--id","R7","--title","Yeni soru")
        self.assertTrue(self.cli("track")["gereksinimler"][0]["celiski"])

    def test_resolution_rejects_unsupported_claims_without_writes(self):
        dispute, result = self.resolution_fixture()
        self.add("env", dispute, ortam="Emülatör")
        self.add("version", dispute, surum="b"*40)
        self.add("basis", dict(dispute, soruDayanagi="0"*64))
        self.add("other", dict(dispute, konu="R9"))
        self.add("plain", result)
        refs = ["D","env","version","basis","other","plain","missing","future"]
        self.add("Y", result, gorus="devam", oncekiKayitlar=refs)
        self.add("future", dispute)
        self.add("copy", dict(result, kanit=["Menü A"]), gorus="devam", oncekiKayitlar=["D"])
        self.add("unlinked", result, gorus="devam")
        for ref in refs[1:]:
            with self.subTest(source=ref):
                self.observation("inceleme","pass","--report","Y","--resolves",ref,expected=2)
        for target in ("copy","unlinked","plain"):
            self.observation("inceleme","pass","--report",target,"--resolves","D",expected=2)
        self.observation("inceleme","unknown","--report","Y","--resolves","D",expected=2)
        self.observation("inceleme","pass","--report","Y","--resolves","D","--resolves","D",expected=2)
        self.assertEqual(self.cli("evidence")["kanitlar"], [])
        self.assertTrue(self.cli("track")["gereksinimler"][0]["celiski"])
