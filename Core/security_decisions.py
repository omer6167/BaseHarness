"""Project security decisions. Technical evidence never implies a user's approval."""
from datetime import datetime
from hashlib import sha256
import json
import re
import uuid

import tracking

DIRECTORY = ".harness/project/security-decisions"
CHOICES = {"accept": "Kabul edildi", "accept-risk": "Risk kabul edildi",
           "request-fix": "Düzeltme istendi", "reject": "Reddedildi"}
POLICY = {"optional": "İsteğe bağlı", "required": "Zorunlu"}
VERIFIED = "Hedefler doğrulandı"
TECHNICAL = (VERIFIED, "İncelenmedi", "Eksik kanıt", "Başarısız", "Çelişki", "Sürüm bilinmiyor")


def options(q):
    q.add_argument("project", nargs="?", help="Kayıtlı proje")
    group = q.add_mutually_exclusive_group()
    group.add_argument("--set", choices=CHOICES, help="Kullanıcının açıkça bildirdiği karar")
    group.add_argument("--second", choices=POLICY, help="Projede ikinci görüş tercihi")
    group.add_argument("--history", action="store_true", help="Önceki kararları ve tercihleri göster")
    q.add_argument("--reason", help="Bu cihazda saklanacak kısa gerekçe. Risk kabulünde zorunlu")
    q.add_argument("--confirm", action="store_true", help="Yalnız açık kullanıcı talimatıyla kaydet")


def digest(h, value):
    return sha256(h.encode(value).encode("utf8")).hexdigest()


def history(h, root, project):
    # A fork gets a different project ID and cannot inherit the original approval.
    folder = f"{DIRECTORY}/{project}"
    directory = h.local_path(root, folder)
    h.require(not directory.exists() or directory.is_dir(), "Karar dizini geçersiz.")
    records = []
    for path in sorted(directory.glob("*.json")):
        entry = json.loads(h.read(h.local_path(root, folder + "/" + path.name)))
        h.require(isinstance(entry, dict) and entry.get("format") == 1 and
                  entry.get("proje") == project, "Geçersiz güvenlik kararı.")
        ref, stamp = h.field(entry, "kayit"), h.field(entry, "zaman")
        h.require(re.fullmatch("[a-f0-9]{32}", ref) and
                  datetime.fromisoformat(stamp).isoformat(timespec="microseconds") == stamp
                  and stamp.endswith("+00:00") and path.name == filename(entry),
                  "Geçersiz karar kimliği veya zamanı.")
        h.require(h.field(entry, "ikinciGorus") in POLICY, "İkinci görüş tercihi geçersiz.")
        if entry.get("tur") == "karar":
            ids = entry.get("kapsam")
            h.require(isinstance(ids, list) and ids and all(isinstance(x, str) and tracking.ID.fullmatch(x)
                      for x in ids) and h.field(entry, "karar") in CHOICES and
                      h.field(entry, "teknik") in TECHNICAL and tracking.HEAD.fullmatch(h.field(entry,"surum"))
                      and all(re.fullmatch("[a-f0-9]{64}", h.field(entry, key))
                              for key in ("kriter", "dayanak"))
                      and type(entry.get("ciftGorus")) is int and 0 <= entry["ciftGorus"] <= len(ids),
                      "Güvenlik kararı eksik veya geçersiz.")
        else:
            h.require(entry.get("tur") == "tercih", "Geçersiz karar türü.")
        records.append(entry)
    return records


def filename(entry):
    return entry["zaman"][:26].replace(":", "") + "-" + entry["kayit"] + ".json"


def review_scope(item, views, evidence, retired):
    """Count distinct review reports with evidence, never the number of observations."""
    linked = {(e["rapor"], e["ortam"]) for e in evidence if e["asama"] == "inceleme"}
    active = {(e["rapor"], e["ortam"]) for e in evidence
              if e["asama"] == "inceleme" and e["kayit"] not in retired}
    valid = [v for v in views if v["soruDayanagi"] in (None, item["dayanak"])]
    reviewed = {v["kayit"] for v in valid if (v["kayit"], v["ortam"]) in active}
    # For a mandatory pair, both reports must establish the question and environment.
    pairs = {}
    for view in valid:
        if view["kayit"] in reviewed and view["soruDayanagi"] == item["dayanak"]:
            pairs.setdefault(view["ortam"], set()).add(view["gorus"])
    return {"raporSayisi": len(reviewed),
            "ikinciGorus": any({"ilk", "bagimsiz"} <= kinds for kinds in pairs.values()),
            "baglanmamis": len({(v["kayit"], v["ortam"]) for v in valid} - linked)}


def assess(h, root, obj, head, items, events, criteria):
    records = history(h, root, obj["id"])
    policy = next((r for r in reversed(records) if r["tur"] == "tercih"), None)
    mode = policy["ikinciGorus"] if policy else "optional"
    last = next((r for r in reversed(records) if r["tur"] == "karar"), None)
    scope = sorted(criteria)
    selected = [items[code] for code in scope]
    pairs = [i["id"] for i in selected if i["incelemeOzeti"]["ikinciGorus"]]
    reviewed = [i for i in selected if i["incelemeOzeti"]["raporSayisi"]]
    missing = [i["id"] for i in selected if i["eksik"] or i.get("kararBekliyor")
               or not i["incelemeOzeti"]["raporSayisi"] or i["incelemeOzeti"]["baglanmamis"]]
    if not head:
        tech = "Sürüm bilinmiyor"
    elif any(i["celiski"] for i in selected):
        tech = "Çelişki"
    elif any(s["durum"] == "Başarısız" for i in selected for s in i["asamalar"].values()):
        tech = "Başarısız"
    elif not reviewed:
        tech = "İncelenmedi"
    else:
        tech = "Eksik kanıt" if missing else VERIFIED

    # Only opaque fingerprints and aggregate facts are portable. Never export proofs.
    relevant = [e for e in events if e["id"] in criteria and e["surum"] == head
                and e["dayanak"] == criteria[e["id"]][0]]
    views = [[v for v in i["gorusler"] if v["surum"] == head] for i in selected]
    basis = digest(h, [relevant, views])
    target = digest(h, [[code, criteria[code]] for code in scope])
    requires_second = mode == "required" and len(pairs) < len(scope)
    reason = None
    if last:
        if last["surum"] != head:
            reason = "Sürüm değişti veya bilinmiyor"
        elif target != last["kriter"]:
            reason = "İnceleme kapsamı değişti"
        elif last["ikinciGorus"] != mode or (policy and policy["zaman"] > last["zaman"]):
            reason = "İkinci görüş tercihi değişti"
        elif last["karar"] in ("accept", "accept-risk") and (not reviewed or requires_second):
            reason = "Gerekli yerel görüş yok" if relevant else "Yerel kanıt yok"
        elif last["dayanak"] != basis or last["teknik"] != tech:
            reason = "Yerel kanıt yok" if not relevant else "Rapor veya kanıt değişti"
    if reason:
        state = "Yeniden değerlendirme gerekli"
    elif last:
        state = CHOICES[last["karar"]]
    elif not scope:
        state = "İnceleme hedefi yok"
    elif not reviewed:
        state = "İnceleme bekleniyor"
    elif requires_second:
        state = "İkinci görüş bekleniyor"
    else:
        state = "Kullanıcı kararı bekleniyor"
    public = {"teknik": tech, "durum": state, "kapsam": scope, "eksik": missing,
              "gorusler": {i["id"]: i["incelemeOzeti"] for i in selected},
              "ikinciGorus": mode, "ciftGorus": pairs, "incelenen": len(reviewed),
              "sonKarar": last, "yenilemeNedeni": reason,
              "tamamlandi": state in (CHOICES["accept"], CHOICES["accept-risk"]),
              "kararBekliyor": bool(reason or (reviewed and not last and not requires_second))}
    return public, target, basis, records


def local_reasons(db, project):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='decision_reasons'").fetchone():
        return {}
    return dict(db.execute("SELECT ref,reason FROM decision_reasons WHERE project=?", (project,)))


def run(h, db, row, args):
    db.execute("BEGIN IMMEDIATE")
    root, obj = h.checked(row)
    head = h.revision(root)
    _, (status, target, basis, records) = tracking.evaluate(h, db, row, root, obj, head)
    result = {"proje": row["name"], "head": head, **status}
    h.require(args.reason is None or args.set, "--reason için --set gerekli.")
    if not (args.set or args.second):
        h.require(not args.confirm, "Onaylanacak işlem yok.")
        if args.history:
            reasons = local_reasons(db, obj["id"])
            result["gecmis"] = [dict(r, yerelGerekce=reasons.get(r["kayit"])) for r in records]
        return result

    mode = args.second or status["ikinciGorus"]
    entry = {"format": 1, "tur": "karar" if args.set else "tercih", "proje": obj["id"],
             "kayit": uuid.uuid4().hex, "zaman": tracking.stamp(), "ikinciGorus": mode}
    reason = tracking.clean(h, args.reason) if args.reason is not None else None
    if args.set:
        h.require(head and status["kapsam"], "Sürüm ve inceleme hedefi gerekli.")
        if args.set in ("accept", "accept-risk"):
            h.require(status["incelenen"], "Önce güncel raporu inceleme kanıtına bağlayın.")
            h.require(mode == "optional" or len(status["ciftGorus"]) == len(status["kapsam"]),
                      "Her konu için ikinci görüş gerekli.")
        if args.set == "accept":
            h.require(status["teknik"] == VERIFIED, "Açık teknik sonuç var. Normal kabul yapılamaz.")
        if args.set == "accept-risk":
            h.require(reason, "Risk kabulü için --reason ile gerekçe gerekli.")
        entry.update(karar=args.set, surum=head, kapsam=status["kapsam"], teknik=status["teknik"],
                     ciftGorus=len(status["ciftGorus"]), kriter=target, dayanak=basis)
    else:
        h.require(mode != status["ikinciGorus"], "Bu tercih zaten etkin.")
    result.update(onizleme=not args.confirm, islem=entry)
    if not args.confirm:
        return result
    h.require(not records or entry["zaman"] > records[-1]["zaman"], "Karar sırası belirsiz. Saati denetleyin.")
    h.require(h.revision(root) == head, "İşlem sırasında sürüm değişti.")
    if reason:
        db.execute("CREATE TABLE IF NOT EXISTS decision_reasons(project TEXT,ref TEXT,reason TEXT,"
                   "PRIMARY KEY(project,ref))")
        db.execute("INSERT INTO decision_reasons VALUES (?,?,?)", (obj["id"],entry["kayit"],reason))
    h.create(h.local_path(root, f"{DIRECTORY}/{obj['id']}/{filename(entry)}"), h.encode(entry))
    result.update(tracking.summary(h, db, row, root, obj, head)["guvenlikKarari"])
    return result


def line(status):
    return f"Güvenlik · {status['teknik']} · {status['durum']} · İkinci görüş · {POLICY[status['ikinciGorus']]}"


def show(result):
    print(result["proje"], "·", result["head"] or "Sürüm bilinmiyor")
    print("Teknik sonuç ·", result["teknik"])
    print("Kapsam ·", ", ".join(result["kapsam"]) or "İnceleme hedefi yok")
    if result["eksik"]:
        print("Açık konular ·", ", ".join(result["eksik"]))
    for code, stats in result["gorusler"].items():
        print(f"  {code} · {stats['raporSayisi']} etkin rapor · {stats['baglanmamis']} kanıt bağlantısı bekliyor")
    print("İkinci görüş ·", POLICY[result["ikinciGorus"]])
    print("İki görüş bulunan konu sayısı ·", f"{len(result['ciftGorus'])}/{len(result['kapsam'])}")
    print("Karar durumu ·", result["durum"])
    if result["yenilemeNedeni"]:
        last = result["sonKarar"]
        print("Önceki karar ·", CHOICES[last["karar"]], last["surum"][:12], "·", result["yenilemeNedeni"])
    for entry in result.get("gecmis", []):
        label = CHOICES[entry["karar"]] if entry["tur"] == "karar" else POLICY[entry["ikinciGorus"]]
        print(entry["zaman"], "·", label, "·", entry.get("surum", "")[:12], entry.get("teknik", ""))
        if entry.get("yerelGerekce"):
            print("  Yerel gerekçe ·", entry["yerelGerekce"])
    if "islem" in result:
        action = result["islem"]
        print("Önizleme · kaydedilmedi" if result["onizleme"] else "Kaydedildi", "·",
              CHOICES.get(action.get("karar"), POLICY[action["ikinciGorus"]]))
