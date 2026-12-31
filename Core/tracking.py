"""Portable requirement targets and append-only, device-local observations."""
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
import re
import uuid

STAGES = {"kod": "Kod", "yerel": "Yerel test", "cihaz": "Gerçek cihaz",
          "canli": "Canlı ortam", "inceleme": "İnceleme"}
RESULT = {"pass": "Doğrulandı", "fail": "Başarısız", "unknown": "Belirsiz"}
TRACK = ".harness/project/tracking"
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}")
HEAD = re.compile(r"[a-f0-9]{40}(?:[a-f0-9]{24})?")


def options(q, cmd):
    q.add_argument("project", nargs="?", help="Kayıtlı proje")
    q.add_argument("--id", help="Gereksinim kimliği")
    if cmd == "track":
        q.add_argument("--title", help="Paylaşılabilir başlık")
        q.add_argument("--needs", help="Virgülle ayırın: " + ", ".join(STAGES))
        group = q.add_mutually_exclusive_group()
        group.add_argument("--decision", help="Bekleyen karar sorusu")
        group.add_argument("--resolve", help="Alınan kararın paylaşılabilir özeti")
    else:
        q.add_argument("--stage", choices=STAGES)
        q.add_argument("--result", choices=RESULT)
        q.add_argument("--proof", help="Kısa gözlem ve test adı")
        q.add_argument("--env", help="Test ortamı")
        q.add_argument("--by", help="İnceleyen veya araç")
        q.add_argument("--revision", help="Tam Git kimliği. Varsayılan HEAD")
        q.add_argument("--report", help="İnceleme aşaması için yerel güvenlik kaydı")
        q.add_argument("--replaces", action="append", help="Yerine geçen kanıt için eski kayıt numarası")
        resolution = q.add_mutually_exclusive_group()
        resolution.add_argument("--resolves", action="append", metavar="RAPOR",
                                help="Konuda tek çelişkisi olan raporu çöz")
        resolution.add_argument("--resolve-note", action="append", nargs=3,
                                metavar=("RAPOR", "ESKİ_NO", "YENİ_NO"),
                                help="Eski çelişkiyi yeni rapordaki gözleme bağla. Numaralar 1'den başlar.")


def clean(h, value, size=500):
    h.require(isinstance(value, str) and value.strip() and len(value) <= size
              and len(value.splitlines()) == 1 and "\n" not in value and "\r" not in value,
              "Boş, uzun veya çok satırlı alan.")
    return h.safe_text(value.strip())


def key(h, value):
    h.require(isinstance(value, str) and ID.fullmatch(value), "Geçerli bir --id gerekli.")
    return value.upper()


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def check_item(h, item):
    h.require(isinstance(item, dict) and item.get("format") == 1, "Geçersiz takip kaydı.")
    code = key(h, item.get("id"))
    clean(h, item.get("baslik"), 160)
    needs = item.get("hedef")
    h.require(isinstance(needs, list) and needs and all(isinstance(n, str) and n in STAGES for n in needs)
              and len(needs) == len(set(needs)), "Geçersiz veya yinelenen aşama.")
    for field in ("kararBekliyor", "karar"):
        if item.get(field) is not None:
            clean(h, item[field])
    return code


def catalog(h, root, obj):
    items = {}
    docs = obj["documents"]
    text = ""
    if "gereksinim" in docs:
        path = h.local_path(root, docs["gereksinim"])
        if path.is_file():
            text = h.read(path)
    # Recognize explicit G1 / REQ-1 rows only. Never infer a test outcome from prose.
    for line in text.splitlines():
        match = re.match(r"^(?:#{1,6}\s+|\|\s*)([A-Za-z]+-?\d+)\s*(?:[·:|—-])\s*([^|]+)", line)
        if match:
            code = key(h, match[1])
            if code not in items:
                try:
                    title = clean(h, match[2], 160)
                except ValueError:
                    title = code
                items[code] = {"id": code, "baslik": title, "hedef": [], "kaynak": "belge"}
    directory = h.local_path(root, TRACK)
    if directory.exists():
        h.require(directory.is_dir(), "Takip dizini geçersiz.")
        for file in sorted(directory.glob("*.json")):
            event = json.loads(h.read(h.local_path(root, TRACK + "/" + file.name)))
            code = check_item(h, event)
            items[code] = {k: event.get(k) for k in ("baslik", "hedef", "kararBekliyor", "karar")}
            items[code].update(id=code, kaynak="takip")
    # A changed requirement document makes earlier conclusions conservative.
    for item in items.values():
        basis = [item["id"], item["baslik"], item["hedef"], item.get("karar"), text]
        item["dayanak"] = sha256(h.encode(basis).encode()).hexdigest()
    return items


def define(h, root, items, args):
    code = key(h, args.id)
    previous = items.get(code, {})
    needs = [x.strip() for x in args.needs.split(",")] if args.needs is not None else previous.get("hedef")
    if args.resolve is not None:
        h.require(previous.get("kararBekliyor"), "Bekleyen karar yok.")
    event = {"format": 1, "id": code, "zaman": stamp(),
             "baslik": previous.get("baslik") if args.title is None else clean(h, args.title, 160),
             "hedef": needs,
             "kararBekliyor": None if args.resolve is not None else (
                 args.decision if args.decision is not None else previous.get("kararBekliyor")),
             "karar": args.resolve if args.resolve is not None else previous.get("karar")}
    check_item(h, event)
    name = event["zaman"][:26].replace(":", "") + "-" + uuid.uuid4().hex + ".json"
    h.create(h.local_path(root, TRACK + "/" + name), h.encode(event))


def observations(db, row):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='evidence'").fetchone():
        return []
    return [json.loads(r[0]) for r in db.execute(
        "SELECT body FROM evidence WHERE project=? ORDER BY rowid", (row["id"],))]


def compare_reviews(h, root, obj, topic, reports):
    """Show the two sources without inferring agreement from observation labels."""
    code = key(h, topic)
    item = catalog(h, root, obj).get(code)
    head = h.revision(root)
    sources = []
    for report in reports:
        notes = [n for n in report["gozlemler"] if n["konu"].upper() == code]
        h.require(notes, "Her iki raporda da aynı konu bulunmalı.")
        source = {k: report.get(k) for k in ("kayit", "tarih", "gorus", "arac", "model",
                                            "surum", "ortam", "kapsam", "sinirlar")}
        source["gozlemler"] = notes
        source["headUyumlu"] = None if not head else report["surum"] == head
        bases = [n.get("soruDayanagi") for n in notes]
        source["soruUyumlu"] = None
        if item:
            if any(basis not in (None, item["dayanak"]) for basis in bases):
                source["soruUyumlu"] = False
            elif None not in bases:
                source["soruUyumlu"] = True
        sources.append(source)
    left, right = sources
    return {"proje": obj["name"], "konu": code, "head": head,
            "guncelBaslik": item["baslik"] if item else None,
            "ayniSurum": left["surum"] == right["surum"],
            "ayniOrtam": left["ortam"] == right["ortam"],
            "kaynaklar": sources,
            "not": "Yalnız kayıtlar karşılaştırıldı. Kapsamı ve iddiaları ayrı değerlendirin."}


def reviews(db, row):
    out = {}
    for r in db.execute("SELECT body FROM reports WHERE project=? ORDER BY rowid", (row["id"],)):
        report = json.loads(r[0])
        for number, note in enumerate(report["gozlemler"], 1):
            code = note["konu"].upper()
            out.setdefault(code, []).append(dict(kayit=report["kayit"], surum=report["surum"],
                ortam=report["ortam"], arac=report["arac"], tarih=report["tarih"],
                gorus=report["gorus"], durum=note["durum"], gozlemNo=number,
                soruDayanagi=note.get("soruDayanagi")))
    return out


def check_resolution(h, db, row, item, event, old, refs, pairs):
    """Only an explicit follow-up can settle a report, independently of evidence replacement."""
    h.require(event["asama"] == "inceleme" and event["sonuc"] == "pass",
              "Çözüm için doğrulanmış inceleme kanıtı gerekli.")
    h.require(len(set(refs)) == len(refs), "Aynı çelişki iki kez belirtildi.")
    selected = {}
    for ref, before, after in pairs:
        h.require(all(re.fullmatch("[1-9][0-9]{0,8}", n) for n in (before, after)),
                  "Gözlem numaraları 1'den başlayan tam sayılar olmalı.")
        mapping = selected.setdefault(ref, {})
        h.require(int(before) not in mapping, "Aynı çelişki iki kez belirtildi.")
        mapping[int(before)] = int(after)
    current = h.local_report(db, row, event["rapor"])
    h.require(current["gorus"] in ("devam", "karsilastirma"),
              "Çözüm için devam veya karşılaştırma raporu gerekli.")

    def topic(report):
        # Immutable report order keeps references stable, even with other topics interleaved.
        notes = {i: n for i, n in enumerate(report["gozlemler"], 1) if n["konu"].upper() == item["id"]}
        h.require(notes and all(n.get("soruDayanagi") == item["dayanak"] for n in notes.values()),
                  "İki raporda da aynı konu ve güncel soru dayanağı gerekli.")
        return notes

    def proofs(notes):
        return {p.strip() for note in notes for p in note.get("kanit", [])}

    follow_up = topic(current)
    replaced = [e for e in old if e["kayit"] in event["yerine"]]
    h.require(all(e["ortam"] == event["ortam"] for e in replaced),
              "Çözüm başka ortamın kanıtını değiştiremez.")
    # Report IDs are project-local. Insertion order also disallows forward references.
    order = dict(db.execute("SELECT ref,rowid FROM reports WHERE project=?", (row["id"],)))
    previous = set()
    links = []
    for ref in (refs or selected):
        h.require(ref in current.get("oncekiKayitlar", []) and ref in order
                  and order[ref] < order[current["kayit"]], "Önceki yerel rapora atıf gerekli.")
        source = h.local_report(db, row, ref)
        h.require(source["surum"] == event["surum"] and source["ortam"] == event["ortam"]
                  and source["tarih"] <= current["tarih"], "Sürüm, ortam veya tarih uyuşmuyor.")
        notes = topic(source)
        disputes = {i for i, n in notes.items() if n["durum"] == "celiski"}
        h.require(disputes, "Bu konuda rapor çelişkisi yok.")
        h.require(selected or len(disputes) == 1,
                  "Birden çok çelişki var. Her biri için --resolve-note RAPOR ESKİ_NO YENİ_NO kullanın.")
        previous.update(proofs(notes.values()))
        for source_no, target_no in selected.get(ref, {}).items():
            h.require(source_no in disputes, "Eski gözlem bu konuda bir çelişki olmalı.")
            h.require(target_no in follow_up, "Yeni gözlem bu konuda bulunamadı.")
            links.append(dict(rapor=ref, gozlemNo=source_no, cozenGozlem=target_no))
    if links:
        for link in links:
            note = follow_up[link["cozenGozlem"]]
            h.require(proofs([note]) - previous, "Seçilen gözlem için yeni kanıt gerekli.")
        event["cozulenGozlemler"] = links
    else:
        h.require(proofs(follow_up.values()) - previous, "Eski gözlemlerden farklı bir kanıt gerekli.")
        event["cozulenRaporlar"] = refs


def record(h, db, row, head, items, args):
    code = key(h, args.id)
    h.require(code in items and items[code]["hedef"], "Önce track ile doğrulama hedeflerini tanımlayın.")
    item = items[code]
    stage = args.stage
    h.require(stage in item["hedef"] and args.result in RESULT, "Hedefteki bir aşama ve sonuç gerekli.")
    revision = head if args.revision is None else args.revision
    h.require(revision and HEAD.fullmatch(revision), "Tam Git kimliği gerekli. --revision kullanın.")
    environment = clean(h, args.env, 150)
    h.require((stage == "inceleme") == (args.report is not None), "Yalnız inceleme aşaması için --report gerekli.")
    if args.report is not None:
        linked = [r for r in reviews(db, row).get(code, [])
                  if r["kayit"] == args.report and r["surum"] == revision]
        h.require(linked, "Aynı gereksinim ve tam sürüm için yerel rapor yok.")
        h.require(all(r["ortam"] == environment for r in linked), "Rapor ve kanıt ortamları farklı.")
        h.require(all(r["soruDayanagi"] in (None, item["dayanak"]) for r in linked),
                  "Raporun soru dayanağı değişti. Yeni inceleme gerekli.")
        if args.result == "pass":
            h.require(all(r["durum"] == "dogrulandi" for r in linked),
                      "Rapor tüm ilgili gözlemleri doğrulamıyor.")
    old = observations(db, row)
    retired = {v for e in old for v in e["yerine"]}
    allowed = {e["kayit"] for e in old if e["id"] == code and e["asama"] == stage
               and e["surum"] == revision and e["dayanak"] == item["dayanak"]} - retired
    replaces = args.replaces or []
    h.require(len(set(replaces)) == len(replaces) and set(replaces) <= allowed,
              "Yalnız aynı aşama, gereksinim ve sürümün etkin kaydı değiştirilebilir.")
    event = {"kayit": uuid.uuid4().hex, "id": code, "zaman": stamp(), "surum": revision,
             "asama": stage, "sonuc": args.result, "ortam": environment,
             "arac": clean(h, args.by, 100), "kanit": clean(h, args.proof),
             "rapor": args.report, "yerine": replaces, "dayanak": item["dayanak"]}
    if args.resolves or args.resolve_note:
        check_resolution(h, db, row, item, event, old, args.resolves or [], args.resolve_note or [])
    db.execute("CREATE TABLE IF NOT EXISTS evidence(project TEXT, ref TEXT, body TEXT, PRIMARY KEY(project,ref))")
    db.execute("INSERT INTO evidence VALUES(?,?,?)", (row["id"], event["kayit"], h.encode(event)))
    return event


def attention(state):
    """What the user must know now. Session summaries leave the rest to track, decision and evidence."""
    security = state.get("guvenlikKarari") or {}
    out = []
    # A new commit makes every earlier security decision outdated. That alone is not news.
    if state["acikKarar"] or (security.get("kararBekliyor") and not security["yenilemeNedeni"]):
        out.append("Karar bekliyor")
    if any(i["celiski"] for i in state["gereksinimler"]):
        out.append("Çelişki var")
    if security.get("teknik") == "Başarısız" and not security["tamamlandi"]:
        out.append("Güvenlik testi başarısız, harness decision ile bak")
    return out


def summary(h, db, row, root, obj, head):
    return evaluate(h, db, row, root, obj, head)[0]


def evaluate(h, db, row, root, obj, head):
    items = catalog(h, root, obj)
    events, opinions = observations(db, row), reviews(db, row)
    retired = {v for e in events for v in e["yerine"]}
    last = None
    criteria = {}
    for code, item in items.items():
        own = [e for e in events if e["id"] == code and e["kayit"] not in retired]
        views = opinions.get(code, [])
        same = [v for v in views if head and v["surum"] == head]
        if "inceleme" in item["hedef"]:
            criteria[code] = (item["dayanak"], item.get("kararBekliyor"))
            evidence = [e for e in events if head and e["id"] == code and e["surum"] == head
                        and e["dayanak"] == item["dayanak"]]
            item["incelemeOzeti"] = h.security_decisions.review_scope(item, same, evidence, retired)
        resolved, individual = {}, {}
        for e in own:
            refs = e.get("cozulenRaporlar")
            links = e.get("cozulenGozlemler", [])
            if not (refs or links) or not head or e["surum"] != head or e["dayanak"] != item["dayanak"]:
                continue
            if (e["asama"] == "inceleme" and e["sonuc"] == "pass"
                    and any(v["kayit"] == e["rapor"] and v["ortam"] == e["ortam"] for v in same)):
                resolved.update(dict.fromkeys(refs or [], e["rapor"]))
                for link in links:
                    individual[link["rapor"], link["gozlemNo"]] = (e["rapor"], link["cozenGozlem"])
        disputes = [v for v in same if v["durum"] == "celiski"]
        for view in disputes:
            key_pair = (view["kayit"], view["gozlemNo"])
            if key_pair in individual:
                view["cozenRapor"], view["cozenGozlem"] = individual[key_pair]
            elif view["kayit"] in resolved:
                view["cozenRapor"] = resolved[view["kayit"]]
        remaining = sum("cozenRapor" not in v for v in disputes)
        if disputes:
            item["raporCeliskileri"] = {"acik": remaining, "cozulen": len(disputes) - remaining}
        open_conflict = remaining > 0
        conflict = open_conflict
        missing, stages = [], {}
        if not item["hedef"]:
            missing.append("Doğrulama hedefi seçilmedi")
        for stage in item["hedef"]:
            rows = [e for e in own if e["asama"] == stage]
            active = [e for e in rows if head and e["surum"] == head and e["dayanak"] == item["dayanak"]]
            missing_report = stage == "inceleme" and (not same or any(
                not any(v["kayit"] == e["rapor"] for v in same) for e in active))
            mismatch = stage == "inceleme" and any(
                v["ortam"] != e["ortam"] or v["soruDayanagi"] not in (None, item["dayanak"])
                for e in active for v in same if v["kayit"] == e["rapor"])
            states = {e["sonuc"] for e in active}
            if missing_report:
                status = "Yerel rapor yok"
            elif len(states) > 1:
                status = "Çelişki"
                conflict = True
            elif mismatch:
                status = "Rapor ortamı veya soru dayanağı farklı"
            elif not active:
                status = "Yeniden doğrula" if rows else "Kanıt yok"
            elif stage == "inceleme" and open_conflict:
                status = "Çelişki"
            else:
                status = RESULT[active[-1]["sonuc"]]
            if status != RESULT["pass"]:
                missing.append(STAGES[stage] + " · " + status)
            else:
                moment = active[-1]["zaman"]
                if last is None or moment > last["zaman"]:
                    last = {"id": code, "asama": stage, "zaman": moment}
            stages[stage] = {"durum": status, "adet": len(active), "eski": len(rows) - len(active)}
            if active:
                stages[stage]["sonKayit"] = active[-1]["zaman"]
        if conflict and not any("Çelişki" in m for m in missing):
            missing.append("İnceleme · Çelişki")
        item.update(asamalar=stages, eksik=missing, celiski=conflict, gorusler=views,
                    durum="Çelişki" if conflict else "Karar bekliyor" if item.get("kararBekliyor")
                    else "Açık" if missing else "Hedefler doğrulandı")
        del item["dayanak"]
    decisions = any(x.get("kararBekliyor") for x in items.values())
    path = obj["documents"].get("durum")
    if path and h.local_path(root, path).is_file():
        decisions |= bool(re.search(r"(?im)^\s*(?:[-*]\s*)?\**karar bekliyor\s*[:·—-]",
                                    h.read(h.local_path(root, path))))
    assessment = h.security_decisions.assess(h, root, obj, head, items, events, criteria)
    security = assessment[0]
    result = {"gereksinimler": list(items.values()), "bekleyenKarar": decisions, "acikKarar": decisions, "sonDogrulama": last,
            "eksikKanit": not items or any(x["eksik"] for x in items.values()),
            "raporVar": bool(db.execute("SELECT 1 FROM reports WHERE project=?", (row["id"],)).fetchone())}
    if criteria or assessment[3]:
        result["guvenlikKarari"] = security
        result["bekleyenKarar"] |= security["kararBekliyor"]
    return result, assessment


def run(h, db, row, args):
    db.execute("BEGIN IMMEDIATE")
    root, obj = h.checked(row)
    head = h.revision(root)
    code = key(h, args.id) if args.id is not None else None
    items = catalog(h, root, obj)
    if args.command == "track":
        if any(v is not None for v in (args.title, args.needs, args.decision, args.resolve)):
            define(h, root, items, args)
        result = summary(h, db, row, root, obj, head)
        if code:
            result["gereksinimler"] = [r for r in result["gereksinimler"] if r["id"] == code]
            h.require(result["gereksinimler"], "Gereksinim bulunamadı.")
        return {"proje": row["name"], "head": head, **result}, 0
    if any(v is not None for v in (args.stage, args.result, args.proof, args.env, args.by,
                                    args.revision, args.report, args.replaces, args.resolves, args.resolve_note)):
        return record(h, db, row, head, items, args), 0
    return {"proje": row["name"], "head": head,
            "kanitlar": [e for e in observations(db, row) if not code or e["id"] == code]}, 0


def describe(data):
    if security := data.get("guvenlikKarari"):
        from security_decisions import line
        print("  " + line(security))
    if data.get("bekleyenKarar"):
        if security and security["kararBekliyor"]:
            print("  Güvenlik kararı için harness decision komutuyla kapsamı inceleyin.")
        else:
            print("  Karar bekliyor · Durum belgesini veya gereksinim kaydını kontrol edin.")
    if not data["raporVar"]:
        print("  Bu cihazda özel rapor yok.")
    if not data["gereksinimler"]:
        print("  İzlenen gereksinim yok.")
    for item in data["gereksinimler"]:
        print(f"  {item['id']} · {item['baslik']} — {item['durum']}")
        if item.get("kararBekliyor"):
            print("    " + item["kararBekliyor"])
        if not item["hedef"]:
            print("    Doğrulama hedefi seçilmedi.")
        for stage, state in item["asamalar"].items():
            print(f"    {STAGES[stage]} · {state['durum']}")
        if item["gorusler"]:
            print(f"    {len(item['gorusler'])} inceleme gözlemi · ayrıntılar için harness security")
        if counts := item.get("raporCeliskileri"):
            print(f"    Rapor çelişkileri · {counts['cozulen']} çözüldü · {counts['acik']} açık")


def card(data):
    entries = data.get("gereksinimler", [])
    last = data.get("sonDogrulama")
    flags = []
    notices = []
    if data.get("bekleyenKarar"):
        flags.append("decision")
        notices.append("Karar bekliyor")
    if data.get("eksikKanit", True):
        flags.append("missing")
        notices.append("Eksik kanıt" if entries else "Hedef tanımlanmadı")
    if any(item["celiski"] for item in entries):
        flags.append("conflict")
        notices.append("Çelişki")
    if last:
        flags.extend(("verified", "last-" + last["asama"]))
    if not data.get("raporVar"):
        notices.append("Yerel rapor yok")
    badges = "".join('<span>' + note + '</span>' for note in notices)
    when = ("Son doğrulama · " + escape(last["id"]) + " / " + STAGES[last["asama"]] +
            " · " + escape(last["zaman"][:10])) if last else "Bu sürümde doğrulama kaydı yok"
    decision_card = ""
    if security := data.get("guvenlikKarari"):
        from security_decisions import POLICY, CHOICES
        decision_card = ('<div class="req"><b>Güvenlik değerlendirmesi</b>'
                 f'<small>Teknik sonuç · {escape(security["teknik"])}</small>'
                 f'<small>Karar · {escape(security["durum"])}</small>'
                 f'<small>İkinci görüş · {POLICY[security["ikinciGorus"]]} '
                 f'· İki görüş bulunan konu sayısı {len(security["ciftGorus"])}/{len(security["kapsam"])}</small>')
        if security["yenilemeNedeni"]:
            decision_card += (f'<small>Önceki karar · {CHOICES[security["sonKarar"]["karar"]]}</small>'
                     f'<small>{escape(security["yenilemeNedeni"])}</small>')
        decision_card += '</div>'
    parts = []
    for item in entries:
        line = "".join(f'<li class="{"passed" if v["durum"] == RESULT["pass"] else "open"}">'
                       f'{STAGES[k]} · {escape(v["durum"])}</li>' for k,v in item["asamalar"].items())
        if not line:
            line = '<li>Doğrulama hedefi seçilmedi</li>'
        if item["gorusler"]:
            line += f'<li>{len(item["gorusler"])} inceleme gözlemi</li>'
        if counts := item.get("raporCeliskileri"):
            line += f'<li>Rapor çelişkileri · {counts["cozulen"]} çözüldü · {counts["acik"]} açık</li>'
        parts.append(f'<div class="req"><b>{escape(item["id"])} · {escape(item["baslik"])}</b>'
                     f'<small>{escape(item["durum"])}</small><ul>{line}</ul></div>')
    done = sum(e["durum"] == "Hedefler doğrulandı" for e in entries)
    block = f'<div class="tags">{badges}</div><small class="last">{when}</small>' + decision_card
    if entries:
        block += (f'<details class="targets"><summary>Gereksinimler · {done}/{len(entries)} doğrulandı</summary>'
                  + "".join(parts) + "</details>")
    return " ".join(flags), block
