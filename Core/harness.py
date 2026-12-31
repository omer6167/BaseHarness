"""Local project handoff and verification ledger. Python 3.10+, standard library."""
import argparse
from datetime import date, datetime, timezone
from html import escape
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import uuid

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent
DASHBOARD = WORKSPACE / "Dashboard"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
import tracking
import security_decisions
import automation
import context_view
import workflow
DOCUMENTS = {
    "kurallar": "AGENTS.md", "durum": "DURUM.md", "gereksinim": "GEREKSINIM.md",
    "plan": "ROADMAP.md", "mimari": "ARCHITECTURE.md", "kararlar": "KARARLAR.md",
}
# English names recognized when linking an existing project.
ALIASES = {"durum": ("STATUS.md",), "gereksinim": ("REQUIREMENTS.md",), "kararlar": ("DECISIONS.md",)}
LABEL = {"kurallar": "Kurallar", "durum": "Durum", "gereksinim": "Gereksinimler",
         "plan": "Yol haritası", "mimari": "Mimari", "kararlar": "Kararlar"}
STATES = {"dogrulandi": "Doğrulandı", "belirsiz": "Belirsiz", "incelenmedi": "İncelenmedi",
          "celiski": "Çelişki", "varsayim": "Varsayım"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def home():
    # Named for development and tests, so that a copy never inherits another workspace by accident.
    if os.getenv("HARNESS_DEVICE_DIR"):
        return Path(os.environ["HARNESS_DEVICE_DIR"]).expanduser().resolve()
    return local_path(WORKSPACE, "Projects/.local")


def local_path(root, relative):
    """Reject escapes, Windows streams and redirected files, including junctions."""
    require(isinstance(relative, str) and relative and not relative.startswith(("/", "\\"))
            and ":" not in relative and "\\" not in relative, "Geçersiz göreli yol.")
    target = root
    for part in relative.split("/"):
        require(part and part not in (".", "..") and part == part.rstrip(" ."),
                "Güvenli olmayan yol bileşeni.")
        target = target / part
        require(not target.is_symlink() and not getattr(target, "is_junction", lambda: False)()
                and target.resolve() == target, "Yönlendirilmiş yol kabul edilmiyor.")
    return target


def read(path):
    require(path.is_file() and path.stat().st_size <= 2_000_000, "Dosya eksik veya 2 MB sınırını aşıyor.")
    with path.open(encoding="utf-8-sig") as f:
        data = f.read(2_000_001)
    require(len(data) <= 2_000_000, "Dosya çok büyük.")
    return data


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def create(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(content)


def field(record, key):
    val = record.get(key)
    require(isinstance(val, str) and val.strip(), f"Eksik veya boş alan: {key}")
    return val


def safe_text(text):
    require(not re.search(r"(?i)(?:\b(?:password|parola|token|api[_-]?key|secret|şifre)\s*[:=]\s*\S+|"
                          r"\bbearer\s+\S+|-----BEGIN [A-Z ]*PRIVATE KEY|\bgh[pousr]_[A-Za-z0-9]{16,}|"
                          r"\bsk-[a-zA-Z0-9_-]{16,}|[\w.+-]+@[\w.-]+\.\w+|[A-Za-z]:[\\/]|/(?:home|Users)/)", text),
            "Olası sır, e-posta veya kişisel yol. Bilgiyi çıkarıp tekrar deneyin.")
    require(not any(ord(c) < 32 and c not in "\t\n\r" for c in text), "Kontrol karakteri geçersiz.")
    return text


def discover(root):
    paths = {}
    for key, name in DOCUMENTS.items():
        for prefix in ("", "docs/", ".harness/project/", ".harness/architecture/"):
            found = [prefix + n for n in (name, *ALIASES.get(key, ())) if local_path(root, prefix + n).is_file()]
            if found:
                paths[key] = found[0]
                break
    return paths


def manifest(root):
    obj = json.loads(read(local_path(root, ".harness/project.json")))
    require(isinstance(obj, dict) and obj.get("format") == 1, "Proje biçimi tanınmıyor.")
    require(str(uuid.UUID(field(obj, "id"))) == obj["id"], "Geçersiz proje kimliği.")
    safe_text(field(obj, "name"))
    files = obj.get("documents")
    require(isinstance(files, dict) and files.keys() <= DOCUMENTS.keys(), "Belge eşlemesi geçersiz.")
    for name in files.values():
        require(isinstance(name, str) and name.lower().endswith(".md"), "Yalnızca Markdown belgeleri.")
        local_path(root, name)
    return obj


def connect():
    base = home()
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(local_path(base, "registry.sqlite3"))
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS projects(
          id TEXT PRIMARY KEY, name TEXT NOT NULL, slug TEXT UNIQUE, root TEXT UNIQUE, identity TEXT);
        CREATE TABLE IF NOT EXISTS reports(
          project TEXT, ref TEXT, body TEXT, PRIMARY KEY(project,ref));
    """)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if "identity" not in {c["name"] for c in db.execute("PRAGMA table_info(projects)")}:
            # Existing bindings need an explicit local decision, even at the same path.
            db.execute("ALTER TABLE projects ADD COLUMN identity TEXT")
    return db


def slug(value):
    return value.strip().casefold().replace("ı", "i").replace("\u0307", "")


def project_root(path):
    root = Path(path).expanduser().resolve(strict=True)
    require(root.is_dir() and root != root.parent, "Bir proje klasörü seçin.")
    require((root == WORKSPACE and home() == WORKSPACE/"Projects/.local") or
            (not home().is_relative_to(root) and not root.is_relative_to(home())),
            "Merkezi kayıt alanı proje klasöründen ayrı olmalı.")
    return root


def identity(root):
    stat = root.stat()
    require(stat.st_ino != 0, "Dosya sistemi kalıcı klasör kimliği sağlamıyor.")
    return f"{stat.st_dev}/{stat.st_ino}"


def relocate(db, name, path, confirm):
    row = select(db, name)
    root = project_root(path)
    obj = manifest(root)
    require((obj["id"], obj["name"]) == (row["id"], row["name"]),
            "Hedefte aynı proje kimliği ve adı bulunamadı.")
    old = Path(row["root"])
    if old != root:
        try:
            old.lstat()
        except FileNotFoundError:
            pass
        else:
            raise ValueError("Eski konum hâlâ mevcut. Bağımsız kopya için fork kullanın.")
    require(all(Path(r["root"]) != root for r in db.execute(
        "SELECT root FROM projects WHERE id<>?", (row["id"],))), "Hedef başka bir projeye bağlı.")
    require(confirm, "Özel kayıtların bu klasöre bağlanması için hedefi kontrol edip --confirm kullanın.")
    db.execute("UPDATE projects SET root=?, identity=? WHERE id=?",
               (str(root), identity(root), row["id"]))
    return {"proje": row["name"], "islem": "Yerel kayıt bağlantısı onaylandı"}


def register(db, path, name, new, fork=False):
    root = project_root(path)
    config = local_path(root, ".harness/project.json")
    existing = config.exists()
    if fork:
        original = manifest(root)
        obj = dict(original, id=str(uuid.uuid4()), name=safe_text(name.strip()))
        require(slug(obj["name"]) != slug(original["name"]), "Bağımsız kopya için farklı bir ad seçin.")
    elif existing:
        obj = manifest(root)
        require(not name or name == obj["name"], "Proje adı mevcut kayıtla uyuşmuyor.")
    else:
        obj = {"format": 1, "id": str(uuid.uuid4()), "name": safe_text((name or root.name).strip()),
               "documents": discover(root)}
    key = slug(field(obj, "name"))
    require("\n" not in key and "\r" not in key and len(key) <= 100, "Proje adı geçersiz.")
    for row in db.execute("SELECT * FROM projects"):
        if row["id"] == obj["id"]:
            require(Path(row["root"]) == root,
                    "Kimlik başka konuma bağlı. Taşımada relocate, bağımsız kopyada fork kullanın.")
            checked(row)
            return {"proje": obj["name"], "islem": "Kayıt doğrulandı", "belgeler": obj["documents"]}
        else:
            require(key != row["slug"] and Path(row["root"]) != root,
                    "Bu ad veya konum zaten başka projede kayıtlı.")
    db.execute("INSERT INTO projects(id,name,slug,root,identity) VALUES(?,?,?,?,?)",
               (obj["id"], obj["name"], key, str(root), identity(root)))
    if fork:
        temp = config.with_name(uuid.uuid4().hex + ".tmp")
        create(temp, encode(obj))
        try:
            require(manifest(root) == original, "İşlem sırasında proje tanımı değişti.")
            temp.replace(config)
        finally:
            temp.unlink(missing_ok=True)
    elif not existing:
        require(not config.parent.exists() or not any(config.parent.iterdir()),
                "Mevcut .harness klasörü tanınmıyor. Üzerine yazılmadı.")
        if new:
            for k in ("durum", "gereksinim", "plan"):
                if k not in obj["documents"]:
                    obj["documents"][k] = ".harness/project/" + DOCUMENTS[k]
                    create(local_path(root, obj["documents"][k]), "# " + LABEL[k] + "\n")
        create(local_path(root, ".harness/security/README.md"),
               "# Güvenlik takibi\n\nAyrıntılı incelemeler bu klasöre konmaz. "
               "Yerel kayıtları proje kökünde `harness security` ile görüntüleyin. "
               "Paylaşılabilir sonuçlar için `harness handoff` özetine yalnızca anonim durum yazın. "
               "Bir cihazda rapor bulunmaması güvenlik onayı anlamına gelmez.\n")
        create(config, encode(obj))
    return {"proje": obj["name"], "islem": "Bağımsız kopya oluşturuldu" if fork else "Bağlandı",
            "belgeler": obj["documents"]}


def select(db, name=None):
    if name:
        row = db.execute("SELECT * FROM projects WHERE slug=?", (slug(name),)).fetchone()
        require(row, "Proje bulunamadı. Kayıtlar için harness status kullanın.")
        return row
    current = Path.cwd().resolve()
    by_path = {Path(row["root"]): row for row in db.execute("SELECT * FROM projects")}
    for path in [current, *current.parents]:
        if path in by_path:
            return by_path[path]
        require(not (path / ".harness/project.json").exists() and not (path / ".git").exists(),
                "Bu çalışma kopyası kayıtlı değil.")
    raise ValueError("Kayıtlı bir proje içinde çalışın veya proje adını belirtin.")


def checked(row):
    root = Path(row["root"])
    require(root.resolve() == root, "Proje konumu değişmiş.")
    require(row["identity"] and row["identity"] == identity(root),
            "Klasör kimliği doğrulanamadı. Konumu kontrol edip relocate ile onaylayın.")
    obj = manifest(root)
    require((obj["id"], obj["name"]) == (row["id"], row["name"]),
            "Proje kimliği değişti. Kayıt kontrol edilmeli.")
    return root, obj


def revision(root):
    # Never execute a repository hook or invoke Git with project-controlled config.
    head = local_path(root, ".git/HEAD")
    if not head.is_file():
        return None
    value = read(head).strip()
    if value.startswith("ref: refs/heads/"):
        ref = value[5:]
        file = local_path(root, ".git/" + ref)
        packed = local_path(root, ".git/packed-refs")
        if file.is_file():
            value = read(file).strip()
        elif packed.is_file():
            value = next((s.split()[0] for s in read(packed).splitlines() if s.endswith(" " + ref)), "")
    return value if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value) else None


def handoff(row, args):
    root, _ = checked(row)
    data = {"zaman": datetime.now(timezone.utc).isoformat(timespec="microseconds"),
            "taban": revision(root)}
    for k in ("done", "next", "verified", "security"):
        value = getattr(args, k)
        if value is not None:
            require(value.strip() and len(value) <= 600 and len(value.splitlines()) == 1,
                    "Özet alanları tek satır ve en fazla 600 karakter olmalı.")
            data[k] = safe_text(value.strip())
    last = history(root, limit=1)
    if last and all(last[0].get(k) == data.get(k) for k in ("taban","done","next","verified","security")):
        return {"proje": row["name"], "islem": "Aynı devir zaten kayıtlı"}
    filename = data["zaman"][:26].replace(":", "") + "-" + uuid.uuid4().hex[:8] + ".json"
    create(local_path(root, ".harness/project/history/" + filename), encode(data))
    return {"proje": row["name"], "islem": "Devir kaydedildi", "dosya": filename}


def history(root, limit=None):
    directory = local_path(root, ".harness/project/history")
    if not directory.exists():
        return []
    require(directory.is_dir(), "Geçersiz oturum dizini.")
    out = []
    for path in sorted(directory.glob("*.json"), reverse=True)[:limit]:
        item = json.loads(read(local_path(root, ".harness/project/history/" + path.name)))
        require(isinstance(item, dict), "Bozuk devir kaydı.")
        for k in ("zaman", "done", "next", "verified"):
            safe_text(field(item, k))
        if "security" in item:
            safe_text(field(item, "security"))
        out.append(item)
    return out


def check_report(data, name):
    require(isinstance(data, dict) and data.get("bicim") == "0.1", "Rapor biçimi 0.1 olmalı.")
    for key in ("kayit", "tarih", "proje", "surum", "ortam", "arac", "kapsam", "gorus"):
        field(data, key)
    require(data["proje"] == name, "Rapordaki proje adı farklı.")
    require(date.fromisoformat(data["tarih"]).isoformat() == data["tarih"], "Geçersiz tarih.")
    require(data["gorus"] in ("ilk", "bagimsiz", "devam", "karsilastirma"), "Görüş biçimi geçersiz.")
    require(data.get("model") is None or isinstance(data["model"], str), "Geçersiz model.")
    require(isinstance(data.get("serbestNot", ""), str), "Geçersiz not.")

    def strings(items):
        require(isinstance(items, list) and all(isinstance(i, str) and i.strip() for i in items),
                "Metin listesi bekleniyor.")
        return {i.strip() for i in items}

    strings(data.get("sinirlar"))
    prev = data.get("oncekiKayitlar", [])
    refs = strings(prev)
    require(len(refs) == len(prev) and data["kayit"] not in refs, "Geçersiz önceki kayıtlar.")
    if data["gorus"] == "karsilastirma":
        require(len(refs) >= 2, "Karşılaştırma için iki farklı kayıt gerekli.")
    require(isinstance(data.get("gozlemler"), list), "Gözlem listesi eksik.")
    for item in data["gozlemler"]:
        require(isinstance(item, dict), "Gözlem nesne olmalı.")
        field(item, "konu")
        field(item, "ifade")
        if "soruDayanagi" in item:
            require(re.fullmatch("[a-f0-9]{64}", field(item, "soruDayanagi")),
                    "Geçersiz soru dayanağı.")
        state = field(item, "durum")
        require(state in STATES, "Geçersiz gözlem durumu.")
        evidence = strings(item.get("kanit", []))
        if state == "dogrulandi":
            require(evidence, "Doğrulama için kanıt gerekli.")
        if state == "celiski":
            require(len(evidence) >= 2 and len(evidence) == len(item["kanit"]),
                    "Çelişki için en az iki farklı dayanak gerekli.")
            field(item, "eksikKanit")
        for key in ("engel", "devirSorusu", "eksikKanit"):
            if key in item:
                field(item, key)
        if "engel" in item:
            field(item, "devirSorusu")
            field(item, "eksikKanit")
    def inspect(obj):
        if isinstance(obj, str):
            safe_text(obj)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                require(not re.fullmatch("password|token|api[_-]?key|secret|parola|şifre", k, re.I),
                        "Hassas alan adı.")
                safe_text(k)
                inspect(v)
        elif isinstance(obj, list):
            for v in obj:
                inspect(v)
    inspect(data)


def reports(db, row, head):
    results = []
    saved = db.execute("SELECT body FROM reports WHERE project=? ORDER BY rowid DESC", (row["id"],))
    for entry in saved:
        data = json.loads(entry[0])
        version = data["surum"]
        match = "Sürüm eşleşmesi bilinmiyor"
        if head and re.fullmatch("[a-f0-9]{7,64}", version):
            match = "HEAD ile eşleşiyor" if head.startswith(version) else "Yeniden doğrulama gerekli"
        results.append({"kayit": data["kayit"], "tarih": data["tarih"], "ortam": data["ortam"],
                        "surum": version, "eslesme": match, "arac": data["arac"],
                        "gozlemler": [STATES[o["durum"]] for o in data["gozlemler"]]})
    return results


def local_report(db, row, ref):
    saved = db.execute("SELECT body FROM reports WHERE project=? AND ref=?",
                       (row["id"], ref)).fetchone()
    require(saved, "Bu cihazda kayıt bulunamadı.")
    return json.loads(saved[0])


def security(db, row, args):
    root, obj = checked(row)
    require(args.env is None or args.question is not None, "--env yalnız --question ile kullanılır.")
    if args.question is not None:
        # Read only the shared requirement. No summaries, earlier verdicts or local evidence.
        require(args.env is not None, "İncelenecek ortamı --env ile belirtin.")
        h = sys.modules[__name__]
        code = tracking.key(h, args.question)
        item = tracking.catalog(h, root, obj).get(code)
        require(item, "Gereksinim bulunamadı.")
        return {"proje": row["name"], "konu": code, "soru": item["baslik"],
                "soruDayanagi": item["dayanak"], "surum": revision(root),
                "ortam": tracking.clean(h, args.env, 150)}
    if args.compare:
        topic, first, second = args.compare
        require(first != second, "Karşılaştırma için iki farklı kayıt gerekli.")
        return tracking.compare_reviews(sys.modules[__name__], root, obj, topic,
                                        [local_report(db, row, ref) for ref in (first, second)])
    if args.add:
        report = json.loads(read(Path(args.add)))
        check_report(report, row["name"])
        try:
            db.execute("INSERT INTO reports VALUES (?,?,?)",
                       (row["id"], report["kayit"], encode(report)))
        except sqlite3.IntegrityError:
            raise ValueError("Bu rapor kimliği kayıtlı. Geçmiş kaydın üzerine yazılmadı.") from None
    if args.show is not None:
        return local_report(db, row, args.show)
    return {"proje": row["name"], "yerelRaporlar": reports(db, row, revision(root)),
            "not": "Yalnızca kayıtlar gösteriliyor. Canlı sistem kontrol edilmedi."}


def overview(db, row, full=False):
    result = {"proje": row["name"], "uyarilar": []}
    try:
        root, obj = checked(row)
        docs = obj["documents"]
        result["belgeler"] = docs
        for key, path in docs.items():
            if not local_path(root, path).is_file():
                result["uyarilar"].append(f"{LABEL[key]} belgesi bulunamadı.")
        if "durum" not in docs:
            result["uyarilar"].append("Durum belgesi tanımlı değil.")
        head = revision(root)
        result["head"] = head
        result["yerelRaporlar"] = reports(db, row, head)
        result["takip"] = tracking.summary(sys.modules[__name__], db, row, root, obj, head)
        result["yerelOturum"] = automation.recent(db, row, head)
        if automation.settings(db, row) and not automation.status(sys.modules[__name__], db, row, root)["etkin"]:
            result["uyarilar"].append("Oturum bağlantısı çalışmıyor. harness automation komutunu önce "
                                      "--disable --confirm, sonra --enable --confirm ile çalıştırın.")
        log = history(root)
        result["devirSayisi"] = len(log)
        if log:
            result["sonDevir"] = log[0]
            if log[0].get("taban") and log[0]["taban"] != head:
                result["uyarilar"].append("Devir kaydından sonra HEAD değişmiş. Durumu karşılaştırın.")
        if full and "durum" in docs:
            result["durumMetni"] = read(local_path(root, docs["durum"]))[:6000]
    except (ValueError, OSError, RecursionError) as error:
        result["uyarilar"].append(str(error) if isinstance(error, ValueError) else "Kayıt okunamadı.")
    return result


def panel(cards, target):
    def e(val):
        return escape(str(val))
    blocks = []
    for card in cards:
        note = card.get("sonDevir", {})
        docs = card.get("belgeler", {})
        warnings = card["uyarilar"]
        reports_here = card.get("yerelRaporlar", [])
        badge = "Kayıt kontrolü" if warnings else "Bağlı"
        label = ("warn" if warnings else "ok")
        body = "".join(f'<dt>{title}</dt><dd>{e(note[k])}</dd>'
                       for k, title in (("done", "Son çalışma"), ("next", "Sıradaki iş"),
                                        ("verified", "Doğrulama"), ("security", "Güvenlik"))
                       if k in note)
        doc_items = "".join(f"<li>{LABEL[k]} <code>{e(v)}</code></li>" for k, v in docs.items())
        issues = "".join(f'<p class="issue">{e(w)}</p>' for w in warnings)
        entries = "".join(f'<li>{e(r["tarih"])} · {e(r["ortam"])} · {e(r["eslesme"])}'
                          f'<small>{e(", ".join(r["gozlemler"]))}</small></li>' for r in reports_here)
        hs = (card.get("head") or "")[:8] or "—"
        flags, targets = tracking.card(card.get("takip", {}))
        recent = card.get("yerelOturum")
        if recent:
            age = "" if recent["surumUyumlu"] else " · Sürümü kontrol et"
            targets += (f'<details><summary>Yerel oturum · {e(recent["zaman"][:10])}{age}</summary>'
                        f'<p>{e(automation.describe(recent))}</p></details>')
        blocks.append(f"""<article class="{flags}">
          <header><span class="{label}">{badge}</span><code>{e(hs)}</code></header>
          <h2>{e(card['proje'])}</h2>{issues}
          <small>Paylaşılan devir sayısı · {card.get('devirSayisi',0)}{(' · ' + e(note['zaman'][:10])) if note.get('zaman') else ''}</small>
          {targets}
          <dl>{body or '<dd>Henüz paylaşılan devir yok.</dd>'}</dl>
          <details><summary>{len(docs)} proje belgesi</summary><ul>{doc_items}</ul></details>
          <details><summary>{len(reports_here)} yerel güvenlik raporu</summary>
          <ul>{entries or '<li>Bu cihazda rapor yok. Güvenlik durumu bilinmiyor.</li>'}</ul></details>
          </article>""")
    template = read(local_path(DASHBOARD, "panel.html"))
    html = template.replace("@STAMP@", datetime.now().strftime("%d.%m.%Y · %H:%M")).replace("@VERSION@", VERSION)
    html = html.replace("@COUNT@", str(len(cards))).replace("@WARN@", str(sum(bool(c["uyarilar"]) for c in cards)))
    html = html.replace("@CARDS@", "".join(blocks) or "<p>İlk proje için harness import kullanın.</p>")
    if target is None:
        return html
    temp = target.with_name(uuid.uuid4().hex + ".tmp")
    create(temp, html)
    temp.replace(target)


def parser():
    p = argparse.ArgumentParser(prog="harness", description="Yerel proje hafızası ve güvenlik kayıtları")
    p.add_argument("--version", action="version", version=VERSION)
    commands = p.add_subparsers(dest="command", required=True)
    for cmd, desc in [
        ("init", "Yeni projeyi hazırla"), ("import", "Mevcut belgeleri yerinde tanı"),
        ("docs", "Belge düzenini önizle, uygula veya geri al"),
        ("skills", "Merkezdeki ve yüklü Skill dosyalarını karşılaştır"),
        ("instructions", "Harness çalışma kuralları"),
        ("memory", "Harness genel tercihleri, deneyimleri ve yerel öneriler"),
        ("resources", "Harness kaynaklarını çevrimdışı ara ve değerlendir"),
        ("track", "Gereksinimleri, hedefleri ve kararları takip et"),
        ("automation", "Bu projenin yerel Codex ve Claude Code ayarlarını yönet"),
        ("sessions", "Son 20 yerel oturum notu"),
        ("checkpoint", "Yerel çalışma özetini kaydet"),
        ("hook", "İstemciden yerel oturum olayı al"),
        ("evidence", "Bu cihazdaki kanıtları listele veya bir gözlem ekle"),
        ("decision", "Projenin güvenlik kararını, ikinci görüş tercihini ve geçmişini yönet"),
        ("fork", "Bağımsız yerel kopyaya yeni kimlik ver"), ("relocate", "Taşınan projenin konumunu doğrula"),
        ("status", "Kayıtlı projeleri göster"), ("check", "Proje bağlantılarını kontrol et"),
        ("resume", "Son devir, kısa özet veya seçilen bölüm"), ("history", "Oturum geçmişi"),
        ("tokens", "Açılış, kısa özet ve tam JSON boyutları"),
        ("budget", "DURUM satır ve yaklaşık token bütçesi"),
        ("sync", "İsteğe bağlı Git kontrolü ve ileri sarma"),
        ("verify-plan", "Belirtilen dosyalar için doğrulama önerisi"),
        ("handoff", "Paylaşılabilir özet ekle"), ("security", "Özel güvenlik kayıtları"),
        ("dashboard", "Yerel HTML panelini yenile"), ("doctor", "Kurulum konumları")]:
        q = commands.add_parser(cmd, help=desc)
        q.add_argument("--json", action="store_true", help="JSON çıktısı")
        if cmd in ("instructions", "memory", "resources"):
            import personal
            personal.options(q, cmd)
        elif cmd in ("sync", "budget", "verify-plan"):
            workflow.options(q, cmd)
        elif cmd in ("automation", "checkpoint", "sessions", "hook"):
            automation.options(q, cmd)
        elif cmd in ("track", "evidence"):
            tracking.options(q, cmd)
        elif cmd == "decision":
            security_decisions.options(q)
        elif cmd == "docs":
            q.add_argument("path", nargs="?", default=".", help="Proje kök klasörü")
            q.add_argument("--keep", action="store_true", help="Belgeleri yerinde eşle")
            group = q.add_mutually_exclusive_group()
            group.add_argument("--apply", action="store_true", help="Önerilen düzeni uygula")
            group.add_argument("--undo", action="store_true", help="Son belge işlemini geri almayı önizle")
            q.add_argument("--confirm", action="store_true", help="Uygulamayı veya geri almayı onayla")
        elif cmd == "skills":
            q.add_argument("--inventory", action="store_true", help="Yerel Codex ve Claude beceri envanterini listele")
            q.add_argument("--install", metavar="BECERİ", help="Tek bir becerinin kurulmasını önizle")
            q.add_argument("--agent", choices=["codex","claude"])
            q.add_argument("--rollback", action="store_true", help="Son kurulum öncesine dön")
            q.add_argument("--confirm", action="store_true")
            q.add_argument("--personal", action="store_true", help="Yalnızca Harness içindeki kişisel becerileri karşılaştır")
            q.add_argument("--codex", help="Codex Skill dizini")
            q.add_argument("--claude", help="Claude Skill dizini")
        elif cmd in ("init", "import"):
            q.add_argument("path", nargs="?", default=".")
            q.add_argument("--name", help="Görünen ad")
        elif cmd == "fork":
            q.add_argument("path")
            q.add_argument("--name", required=True)
        elif cmd == "relocate":
            q.add_argument("project")
            q.add_argument("path")
            q.add_argument("--confirm", action="store_true", help="Özel kayıtların bağlantısını onayla")
        elif cmd == "dashboard":
            q.add_argument("--port", type=int, default=0, help="Yerel canlı panelin isteğe bağlı bağlantı noktası")
            q.add_argument("--live", action="store_true", help="Yerel Harness yönetimini başlat")
            q.add_argument("--open", action="store_true", help="Varsayılan tarayıcıda aç")
        elif cmd != "doctor":
            q.add_argument("project", nargs="?", help="Proje adı")
        if cmd == "resume":
            context_view.options(q, list(DOCUMENTS))
        if cmd == "handoff":
            for key in ("done", "next", "verified", "security"):
                q.add_argument("--" + key, required=key != "security")
        if cmd == "security":
            group = q.add_mutually_exclusive_group()
            group.add_argument("--add", metavar="RAPOR.json")
            group.add_argument("--show", metavar="KAYIT")
            group.add_argument("--question", metavar="KONU",
                               help="Önceki görüşleri okumadan takip başlığını ve sürümü göster")
            q.add_argument("--env", metavar="ORTAM", help="Sorunun inceleme ortamı")
            group.add_argument("--compare", nargs=3, metavar=("KONU", "İLK", "İKİNCİ"),
                               help="Bir konuda iki yerel kaydın dayanaklarını yan yana getir")
    return p


def run(db, args):
    cmd = args.command
    if cmd == "doctor":
        return {"sürüm": VERSION, "merkez": str(WORKSPACE), "kod":str(ROOT), "yerelVeri": str(home()),
                "python": sys.version.split()[0]}, 0
    if cmd in ("init", "import", "fork", "relocate"):
        db.execute("BEGIN IMMEDIATE")
        if cmd == "relocate":
            return relocate(db, args.project, args.path, args.confirm), 0
        return register(db, args.path, args.name, cmd == "init", cmd == "fork"), 0
    if cmd in ("status", "dashboard", "check"):
        if getattr(args, "project", None):
            rows = [select(db, args.project)]
        else:
            rows = db.execute("SELECT * FROM projects ORDER BY slug").fetchall()
        cards = [overview(db, row) for row in rows]
        if cmd == "dashboard":
            target = local_path(home(), "panel.html")
            panel(cards, target)
            if args.open:
                import webbrowser
                webbrowser.open(target.as_uri())
            return {"panel": str(target)}, 0
        return cards, int(cmd == "check" and any(c["uyarilar"] for c in cards))
    row = select(db, args.project)
    if cmd in ("sync", "budget"):
        return workflow.run(sys.modules[__name__], db, row, args)
    if cmd in ("automation", "sessions", "checkpoint"):
        return automation.run(sys.modules[__name__], db, row, args)
    if cmd in ("track", "evidence"):
        return tracking.run(sys.modules[__name__], db, row, args)
    if cmd == "decision":
        return security_decisions.run(sys.modules[__name__], db, row, args), 0
    if cmd == "tokens":
        return context_view.run(sys.modules[__name__], db, row, args), 0
    if cmd == "resume":
        require(args.doc or (args.heading is None and args.offset is None), "--heading ve --offset için --doc gerekli.")
        if args.brief or args.id is not None or args.doc:
            return context_view.run(sys.modules[__name__], db, row, args), 0
        card = overview(db, row, True)
        return card, int(bool(card["uyarilar"]))
    if cmd == "history":
        return history(checked(row)[0]), 0
    if cmd == "handoff":
        db.execute("BEGIN IMMEDIATE")
        return handoff(row, args), 0
    return security(db, row, args), 0


def show(data):
    if isinstance(data, list):
        if not data:
            print("Kayıt yok.")
        for item in data:
            show(item)
        return
    if "gereksinimler" in data:
        print(data["proje"], "·", data["head"] or "Sürüm bilinmiyor")
        tracking.describe(data)
        return
    if "uyarilar" not in data:
        print(encode(data).rstrip())
        return
    print(f"\n{data['proje']}  ·  {(data.get('head') or '—')[:10]}")
    print(f"  {len(data.get('belgeler',{}))} belge   {data.get('devirSayisi',0)} devir   "
          f"{len(data.get('yerelRaporlar',[]))} yerel güvenlik raporu")
    note = data.get("sonDevir", {})
    for k, title in (("done","Son iş"), ("next","Sırada"), ("verified","Kanıt"), ("security","Güvenlik")):
        if k in note:
            print(f"  {title} · {note[k]}")
    for issue in data["uyarilar"]:
        print("  !", issue)
    if data.get("yerelOturum"):
        recent = data["yerelOturum"]
        print("  Yerel oturum ·", recent["zaman"][:10], "·", automation.describe(recent))
        if not recent["surumUyumlu"]:
            print("  ! Yerel oturumun sürümü güncel HEAD ile doğrulanamadı.")
    if "takip" in data:
        tracking.describe(data["takip"])
    if "durumMetni" in data:
        print("\n" + data["durumMetni"])


def main():
    args = parser().parse_args()
    if args.command in ("instructions", "memory", "resources"):
        import personal
        data = personal.run(sys.modules[__name__], args)
        if args.json:
            print(encode(data).rstrip())
        else:
            personal.show(data)
        return 0
    if args.command == "dashboard" and args.live:
        import desk
        return desk.serve(sys.modules[__name__], args.open,args.port)
    if args.command == "verify-plan":
        data = workflow.plan(args.paths, args.publish)
        print(encode(data).rstrip() if args.json else data["duzey"] + " · " + (", ".join(data["oneri"]) or "Kontrol gerekmiyor"))
        return 0
    if args.command == "hook":
        print(json.dumps(automation.hook(sys.modules[__name__], args), ensure_ascii=True))
        return 0
    if args.command == "skills" and args.inventory:
        import skill_inventory
        require(not any((args.install,args.confirm,args.rollback,args.agent,args.codex,args.claude,args.personal)),
                "Envanter bağımsız ve salt okunur bir işlemdir.")
        data=skill_inventory.inventory(sys.modules[__name__])
        if args.json:
            print(encode(data).rstrip())
        else:
            skill_inventory.show(data)
        return int(bool(data["warnings"]))
    if args.command == "skills" and args.install:
        import skill_manager
        data = skill_manager.run(sys.modules[__name__], args)
        print(encode(data).rstrip())
        return 0
    if args.command in ("docs", "skills"):
        import maintenance
        data, result = maintenance.run(sys.modules[__name__], args)
        if args.json:
            print(encode(data).rstrip())
        else:
            maintenance.show(data)
        return result
    db = connect()
    try:
        with db:
            data, result = run(db, args)
        if args.command == "decision" and not args.json:
            security_decisions.show(data)
        elif args.command in ("sync","budget") and not args.json:
            if args.command == "sync":
                print(data.get("mesaj") or encode(data).rstrip())
            elif "satir" in data:
                print(f"{data['satir']}/40 satır · ~{data['yaklasikToken']}/750 token" +
                      (" · Kapanmış ayrıntıları arşivlemeyi değerlendir." if data["uyari"] else ""))
            else:
                print("DURUM belgesi eksik.")
        elif args.command == "resume" and (args.brief or args.id is not None or args.doc):
            print(json.dumps(data, ensure_ascii=False, separators=(",",":")) if args.json else context_view.plain(data))
        elif args.command == "tokens" and not args.json:
            for k,label in (("acilis","Açılış"),("kisa","Kısa devir"),("tamJson","Tam JSON")):
                print(f"{label} · {data[k]['karakter']} karakter · ~{data[k]['yaklasikToken']} token")
            print(data["not"])
        else:
            print(encode(data).rstrip()) if args.json else show(data)
        return result
    finally:
        db.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, sqlite3.Error, RecursionError) as error:
        print(f"Harness · {error}", file=sys.stderr)
        sys.exit(2)
