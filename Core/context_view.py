"""Bounded text views for agents. The complete resume contract remains available."""
from datetime import datetime, timedelta, timezone
import json
import re

NEXT = re.compile(r"^ {0,3}#{1,6}[ \t]+(next(?: steps?| tasks?| up| session)?:?|(?:.*[ \t])?sıradaki\b.*?)[ \t]*#*[ \t]*$",
                  re.I | re.M)
NAMED = re.compile(r"\W*(?:(?:sıradaki|sonraki) iş|next step)\b[^:]*:[\s*_]*(.+)", re.I)
ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s+(?:\[([ xX])\]\s+)?(.+)")


def options(q, keys):
    mode = q.add_mutually_exclusive_group()
    mode.add_argument("--brief", action="store_true", help="Yalnız son çalışma ve açık konular")
    mode.add_argument("--id", metavar="KOD", help="Tek gereksinimin doğrulama durumu")
    mode.add_argument("--doc", choices=keys, help="Eşlenmiş belgenin bir bölümünü göster")
    q.add_argument("--heading", help="Başlığın tamamı veya benzersiz bir parçası")
    q.add_argument("--offset", type=int, help="Bölüm içindeki ilk karakter konumu")


def clip(value, size):
    text = " ".join(value.split())
    if len(text) <= size:
        return text
    return text[:size-1].rstrip() + "…"


def timestamp(record):
    try:
        ts = datetime.fromisoformat(record["zaman"].replace("Z", "+00:00"))
        return ts.astimezone(timezone.utc) if ts.tzinfo else datetime.min.replace(tzinfo=timezone.utc)
    except (ValueError, AttributeError, KeyError, OverflowError):
        return datetime.min.replace(tzinfo=timezone.utc)


def next_section(h, text):
    """The part of a status document under a heading such as Next or Sıradaki iş."""
    for match in NEXT.finditer(text):
        try:
            return section(h, text, match[1])
        except ValueError:
            continue
    return ""


def step(line):
    """Plain text of a status line, without its Sıradaki iş label."""
    named = NAMED.match(line)
    return clip((named[1] if named else line).replace("**", ""), 250)


def status_next(h, text):
    """The current step: a line labelled Sıradaki iş, else the first open list item or the first line."""
    lines = [x for x in next_section(h, text).splitlines()[1:] if x.strip() and not x.lstrip().startswith("#")]
    items = [ITEM.match(x) for x in lines]
    named = next(filter(NAMED.match, lines), None)
    if named:
        found = named
    elif lines and not items[0]:
        found = lines[0]
    else:
        found = next((m[2] for m in items if m and (m[1] or " ") == " "), None)
    return step(found) if found else None


def brief(h, db, row, root, obj, head, state):
    shared = h.history(root, limit=1)
    local = h.automation.notes(db, row, 1)
    # An automatic file-change marker is not a replacement for a human-readable summary.
    if local and local[0]["tur"] == "otomatik":
        entries = db.execute("SELECT body FROM checkpoints WHERE project=? ORDER BY rowid DESC", (row["id"],))
        previous = next((n for n in (json.loads(r[0]) for r in entries) if n["tur"] == "ozet"), None)
        private = [previous] if previous else []
    else:
        private = local
    chosen = max(shared + private, key=timestamp, default=None)
    items = state["gereksinimler"]
    flags = []
    info = {"proje": clip(row["name"], 80), "head": head[:12] if head else None}
    if not head:
        flags.append("HEAD bilinmiyor")
    if chosen:
        info["kaynak"] = ("yerel" if chosen in private else "devir") + " " + clip(chosen["zaman"], 10)
        if not head or chosen.get("taban") != head:
            flags.append("Özetin sürümü doğrulanmadı")
        for src, label, size in (("done","sonIs",200),("next","sirada",250),("verified","kanit",180)):
            info[label] = clip(chosen[src], size)
    else:
        flags.append("Özet yok")
    if local and local[0]["tur"] == "otomatik" and (not chosen or timestamp(local[0]) > timestamp(chosen)):
        flags.append("Sonradan değişiklik gözlendi")
    if state["bekleyenKarar"]:
        flags.append("Karar bekliyor")
    if security := state.get("guvenlikKarari"):
        info["guvenlik"] = h.security_decisions.line(security)
    if not state["raporVar"]:
        flags.append("Yerel rapor yok")
    if any(i["celiski"] for i in items):
        flags.append("Çelişki var")
    if not items:
        flags.append("Takip hedefi yok")
    else:
        info["eksikHedefVeyaKanit"] = sum(bool(i["eksik"]) for i in items)
    durum = obj["documents"].get("durum")
    path = h.local_path(root, durum) if durum else None
    if not path or not path.is_file():
        flags.append("Durum belgesi eksik")
    else:
        written = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        # The summary normally follows the document by a few minutes in the same session.
        if chosen and timestamp(chosen) > written + timedelta(hours=1):
            flags.append("Durum belgesi son özetten eski. Güncelle")
        elif following := status_next(h, h.read(path)):
            info["sirada"] = following
            info["siradaKaynagi"] = durum
            if chosen and written > timestamp(chosen) + timedelta(hours=1):
                flags.append("Son iş özeti durum belgesinden eski")
    if flags:
        info["notlar"] = flags
    return info


def single(h, state, value):
    code = h.tracking.key(h, value)
    item = next((i for i in state["gereksinimler"] if i["id"] == code), None)
    h.require(item, "Gereksinim bulunamadı.")
    info = {"id": code, "baslik": item["baslik"], "durum": item["durum"],
            "asamalar": {h.tracking.STAGES[k]: s["durum"] for k,s in item["asamalar"].items()},
            "gozlemSayisi": len(item["gorusler"])}
    if "raporCeliskileri" in item:
        info["raporCeliskileri"] = item["raporCeliskileri"]
    if "incelemeOzeti" in item:
        info["guvenlik"] = h.security_decisions.line(state["guvenlikKarari"])
    if not item["hedef"]:
        info["notlar"] = ["Doğrulama hedefi seçilmedi"]
    if item.get("kararBekliyor"):
        info["kararBekliyor"] = clip(item["kararBekliyor"], 240)
    if not state["raporVar"]:
        info.setdefault("notlar", []).append("Yerel rapor yok")
    return info


def section(h, text, heading):
    if heading is None:
        return text
    def norm(value):
        return h.slug(value).strip()
    query = norm(heading)
    h.require(query, "Boş başlık.")
    headers = []
    fence = None
    for match in re.finditer(r"^ {0,3}(#{1,6}[ \t]+|[\x60]{3,}|~{3,})(.*)$", text, re.M):
        token = match[1].strip()
        if token[0] != "#":
            if not fence:
                fence = token
            elif token.startswith(fence) and not match[2].strip():
                fence = None
        elif not fence:
            headers.append((match.start(),len(token),norm(match[2].rstrip("#"))))
    matches = [i for i,r in enumerate(headers) if query == r[2]]
    if not matches:
        matches = [i for i,r in enumerate(headers) if query in r[2]]
    h.require(len(matches)==1, "Başlık bulunamadı veya birden fazla sonuç var. Daha belirgin bir ad kullanın.")
    pos = matches[0]
    start, level, _ = headers[pos]
    end = next((offset for offset,depth,_ in headers[pos+1:] if depth <= level), len(text))
    return text[start:end]


def document(h, root, obj, args):
    path = obj["documents"].get(args.doc)
    h.require(path, "Belge eşlenmemiş.")
    text = section(h, h.read(h.local_path(root, path)), args.heading)
    start = args.offset or 0
    h.require(0 <= start <= len(text), "Geçersiz başlangıç konumu.")
    result = {"belge": args.doc, "metin": text[start:start+1200]}
    if start+1200 < len(text):
        result["sonrakiOffset"] = start+1200
    return result


def plain(data):
    if "metin" in data:
        suffix = "\nDevam · --offset " + str(data["sonrakiOffset"]) if "sonrakiOffset" in data else ""
        return data["metin"] + suffix
    if "id" in data:
        lines = [data["id"] + " · " + data["baslik"] + " · " + data["durum"]]
        lines.extend(f"{k} · {v}" for k,v in data["asamalar"].items())
        if data.get("kararBekliyor"):
            lines.append(data["kararBekliyor"])
        lines.append(f"{data['gozlemSayisi']} inceleme gözlemi")
        if counts := data.get("raporCeliskileri"):
            lines.append(f"Rapor çelişkileri · {counts['cozulen']} çözüldü · {counts['acik']} açık")
    else:
        lines = [" · ".join(x for x in (data["proje"], data["head"], data.get("kaynak")) if x)]
        for k,label in (("sonIs","Son iş"),("sirada","Sırada"),("kanit","Kanıt"),
                        ("eksikHedefVeyaKanit","Eksik hedef/kanıt")):
            if k in data:
                source = f" ({data['siradaKaynagi']})" if k == "sirada" and "siradaKaynagi" in data else ""
                lines.append(f"{label}{source} · {data[k]}")
    if data.get("guvenlik"):
        lines.append(data["guvenlik"])
    if data.get("notlar"):
        lines.append("! " + " · ".join(data["notlar"]))
    return "\n".join(lines)


def sizes(h, db, row, root, obj, head, short):
    start = h.automation.context(h, db, row, root, obj, {"head":head})
    full = h.overview(db, row, True)
    def count(text):
        chars, size = len(text), len(text.encode("utf8"))
        return {"karakter": chars, "bayt": size, "yaklasikToken": (size+2)//3}
    return {"acilis": count(start["hookSpecificOutput"]["additionalContext"]),
            "kisa": count(plain(short)+"\n"),
            "tamJson": count(h.encode(full)),
            "not": "UTF-8 baytı / 3 ile kaba tahmin. Model kullanımı ve ücret ölçülmez."}


def run(h, db, row, args):
    root, obj = h.checked(row)
    if args.command == "resume" and args.doc:
        return document(h, root, obj, args)
    head = h.revision(root)
    state = h.tracking.summary(h, db, row, root, obj, head)
    if args.command == "resume" and args.id is not None:
        return single(h, state, args.id)
    short = brief(h, db, row, root, obj, head, state)
    if args.command == "tokens":
        return sizes(h, db, row, root, obj, head, short)
    return short
