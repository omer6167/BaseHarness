"""Project-independent personal notes and references. No Git, network or registry access."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit
import uuid

import tracking

FOLDERS = {"instructions": "Instructions", "memory": "Memory", "resources": "Resources"}
STATES = {"saved": "Kaydedildi", "reviewed": "İncelendi", "tried": "Denendi",
          "verified": "Doğrulandı", "avoid": "Önerilmiyor", "archived": "Arşivlendi"}
KINDS = ("preference", "experience", "instruction", "decision")
ID = re.compile(r"[0-9a-f]{16}")
META = "harness.json"
REFERENCES = ("web","onenote","pdf","word","folder")


def options(q, cmd):
    sub = q.add_subparsers(dest="action", metavar="işlem")

    def action(name, help_text, *, write=False, key=False):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        if key:
            p.add_argument("id", help="Kayıt kimliği")
        if write:
            p.add_argument("--confirm", action="store_true", help="Önizlenen işlemi uygula")
        return p

    if cmd == "memory":
        action("init", "Ayrı kişisel klasörü hazırla", write=True)
    action("status", "Konumu ve sayıları göster")
    for name in ("list", "search", "pending"):
        p = action(name, {"list":"Kayıtları listele", "search":"Konu veya etiket ara",
                          "pending":"Bu cihazdaki önerilere bak"}[name])
        if name == "search":
            p.add_argument("query")
        p.add_argument("--category")
        # A rule that is left out silently is a rule the agent breaks. List them all by default.
        p.add_argument("--limit", type=int, default=None if (cmd, name) == ("instructions", "list") else 10)
        p.add_argument("--offset", type=int, default=0)
        if name != "pending":
            p.add_argument("--state", choices=STATES if cmd=="resources" else ("saved","archived"))
    operations = ["add","propose"]
    if cmd == "memory":
        operations.append("learn")
    for name in operations:
        p = action(name, {"add":"Açık kullanıcı talebi","learn":"İzinli kişisel öğrenme","propose":"Yerel onay kuyruğuna öner"}[name], write=True)
        p.add_argument("title")
        p.add_argument("--category", required=True)
        p.add_argument("--note", required=True, help="Bilgi veya kullanım amacı")
        p.add_argument("--tags", default="", help="Virgülle ayrılmış etiketler")
        if cmd == "memory":
            p.add_argument("--kind", choices=["preference","experience"], default="experience")
            if name=="learn":
                p.add_argument("--reason", required=True, help="Genel gerekçe")
        elif cmd=="instructions":
            p.set_defaults(kind="instruction")
        else:
            p.add_argument("--url", default="")
            p.add_argument("--type", choices=REFERENCES, default="web")
            p.add_argument("--reference", default="", help="Defter, belge veya klasör adı")
            p.add_argument("--license", default="Bilinmiyor")
    for name, desc in (("show","Tek kayıt"),("approve","Öneriyi kabul et"),
                       ("reject","Bekleyen öneriyi kaldır"),("archive","Arşivle"),
                       ("restore","Arşivden geri al")):
        action(name, desc, write=name!="show", key=True)
    if cmd == "resources":
        p = action("rate", "Kaynağın değerlendirmesini güncelle", key=True, write=True)
        p.add_argument("state", choices=[s for s in STATES if s!="archived"])
        p.add_argument("--note", required=True, help="Gözlem veya gerekçe")
        p.add_argument("--env", help="Deneme ortamı")


def metadata(h,root):
    return h.local_path(root,"Settings/"+META if root==h.WORKSPACE else META)


def location(h):
    raw = Path(os.environ.get("HARNESS_WORKSPACE_DIR") or h.WORKSPACE).expanduser()
    # An 8.3 spelling of a Windows user directory may expand during resolve().
    # Check redirection before canonicalizing legitimate aliases.
    h.require(raw.is_absolute() and ".." not in raw.parts and raw.parent != raw,
              "Harness için ayrı, mutlak ve yönlendirilmemiş bir dizin seçin.")
    for entry in (raw, *raw.parents):
        h.require(not entry.is_symlink() and not (entry.exists() and
                  getattr(entry.lstat(),"st_file_attributes",0) & 0x400),
                  "Harness yönlendirilmiş bir dizinde olamaz.")
    raw = raw.resolve()
    if raw==h.WORKSPACE:
        h.require(h.ROOT==raw/"Core" and (raw/"Core/harness.py").is_file(),
                  "Çalışma alanı doğrulanamadı.")
        device=h.home()
        h.require(device==raw/"Projects/.local" or not (device.is_relative_to(raw) or raw.is_relative_to(device)),
                  "Özel cihaz dizini çalışma alanının dışında olmalı.")
        return raw
    for other in (h.WORKSPACE, h.home()):
        h.require(not (raw.is_relative_to(other) or other.is_relative_to(raw)),
                  "Harness, program ve cihaz verisi ayrı dizinlerde olmalı.")
    for parent in raw.parents:
        h.require(not (parent/".git").exists() and not (parent/".harness/project.json").exists(),
                  "Harness başka bir projenin veya Git deposunun içinde olamaz.")
    h.require(not (raw/".harness/project.json").exists(), "Mevcut proje kişisel depo olamaz.")
    return raw


def identity(h, root):
    data = json.loads(h.read(metadata(h,root)))
    h.require(isinstance(data,dict) and data.get("format")==1 and
              re.fullmatch("[0-9a-f]{32}", h.field(data,"id")), "Harness kimliği geçersiz.")
    return data["id"]


def init(h, root, confirm):
    if metadata(h,root).exists():
        identity(h, root)
        return {"islem":"Harness zaten hazır", "konum":str(root)}
    if root==h.WORKSPACE:
        for folder in FOLDERS.values():
            h.require(not any(h.local_path(root,folder).glob("*.json")),
                      "Kayıtlar var, ayar kimliği eksik. Önce ayar yedeğini geri alın.")
        if confirm:
            for folder in [*FOLDERS.values(),"Skills","Agents","Projects","Settings"]:
                h.local_path(root,folder).mkdir(parents=True,exist_ok=True)
            h.create(metadata(h,root),h.encode({"format":1,"id":uuid.uuid4().hex,"learning":False,"activity":False}))
        return {"islem":"Çalışma alanını hazırla","konum":str(root),"onizleme":not confirm}
    h.require(not root.exists() or (root.is_dir() and not any(root.iterdir())),
              "Boş bir dizin veya mevcut Harness seçin. Dosyalar korunuyor.")
    files = {
        ".gitignore": ("*\n!/.gitignore\n!/README.md\n!/harness.json\n"
                       "!/ROADMAP.md\n!/Instructions/\n!/Instructions/*.json\n!/Memory/\n!/Memory/*.json\n!/Resources/\n!/Resources/*.json\n"
                       "!/Skills/\n!/Skills/README.md\n*.sqlite3*\n.env*\n"),
        "README.md": ("# Harness\n\nKişisel alandır. Yalnızca özel depoya taşı. "
                      "Git'e eklemeden önce içeriği kontrol et.\n\n"
                      "Kurallar Instructions, kişisel deneyimler Memory, kaynaklar Resources altında. "
                      "Arşiv kayıtları dosyada kalır. Öneriler ve ham incelemeler cihazda kalır. "
                      "Sır, parola ve kişisel veri ekleme. Kayıtlar talimat veya izin vermez.\n"),
        "Skills/README.md": ("# Kişisel beceriler\n\nHer beceri için ayrı bir klasör ve SKILL.md kullan. "
                             "Karşılaştırma için `harness skills --personal`. "
                             "İçerik ve lisansı kontrol edilene kadar kişisel beceriler Git dışında tutulur.\n"),
        META: h.encode({"format":1, "id":uuid.uuid4().hex}),
    }
    if confirm:
        for directory in FOLDERS.values():
            h.local_path(root,directory).mkdir(parents=True,exist_ok=True)
        for path, content in files.items():
            h.create(h.local_path(root,path),content)
    return {"islem":"Harness hazırla", "konum":str(root), "onizleme":not confirm,
            "klasorler":[*FOLDERS.values(),"Skills"]}


def fold(text):
    text = unicodedata.normalize("NFKD", text.casefold().replace("ı","i"))
    return "".join(c for c in text if not unicodedata.combining(c))


def clean(h, text, length=120):
    text = tracking.clean(h,text,length)
    h.require(not any(unicodedata.category(c) in ("Cc","Cf") for c in text),
              "Kontrol karakteri kullanılamaz.")
    return text


def link(h, url):
    # Validate the scheme first. The shared drive-letter guard sees "s:/" in https://.
    h.require(isinstance(url,str) and url.startswith("https://") and len(url)<=500,
              "HTTPS bağlantısı gerekli.")
    clean(h,url[len("https://"):],500)
    parsed = urlsplit(url)
    h.require(parsed.scheme=="https" and parsed.hostname and not parsed.username
              and not parsed.password and not parsed.query and not parsed.fragment
              and re.fullmatch(r"[a-z0-9.-]+",parsed.hostname)
              and parsed.netloc.lower()==parsed.hostname and ".." not in parsed.hostname
              and not re.search(r"[\s\\?#@%]",url) and parsed.port is None,
              "Kimlik bilgisi veya sorgu içermeyen sade bir HTTPS bağlantısı kullanın.")
    return "https://"+parsed.hostname+parsed.path.rstrip("/")


def time_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def make(h, args):
    row = {"format":1, "id":uuid.uuid4().hex[:16], "zaman":time_now(), "alan":args.command,
           "baslik":clean(h,args.title), "kategori":clean(h,args.category,60),
           "not":clean(h,args.note,700), "durum":"saved",
           "etiketler":list(dict.fromkeys(clean(h,t,40) for t in args.tags.split(",") if t.strip()))}
    h.require(len(row["etiketler"])<=12, "En çok 12 etiket.")
    if args.command=="resources":
        kind = getattr(args,"type","web")
        h.require(kind in REFERENCES, "Bilinmeyen kaynak türü.")
        row.update(kaynakTuru=kind, lisans=clean(h,args.license,80))
        if kind=="web":
            h.require(not getattr(args,"reference",""), "Web için yalnız bağlantı girin.")
            row["url"]=link(h,args.url)
        else:
            h.require(not args.url, "Belge için yalnız tanım girin.")
            row["referans"]=clean(h,args.reference,240)
    else:
        h.require(args.kind in (("instruction",) if args.command=="instructions" else ("preference","experience")),
                  "Çalışma kurallarını Instructions alanına ekleyin.")
        row["tur"]=args.kind
        if args.action=="learn":
            row.update(koken="agent", gerekce=clean(h,args.reason,200))
    return row


def load(h, file, domain):
    h.require(file.is_file() and file.stat().st_nlink==1 and file.stat().st_size<=65536,
              "Geçersiz veya büyük kişisel kayıt.")
    data = json.loads(h.read(file))
    h.require(isinstance(data,dict) and data.get("format")==1 and data.get("alan")==domain and
              ID.fullmatch(file.stem) and data.get("id")==file.stem and
              isinstance(data.get("durum"),str) and data.get("durum") in STATES and
              isinstance(data.get("etiketler"),list) and len(data["etiketler"])<=12,
              "Kişisel kayıt geçersiz.")
    allowed = {"format","id","zaman","alan","baslik","kategori","not","durum","etiketler",
               "onayZamani","guncelleme","oncekiDurum"}
    allowed.update(("url","lisans","ortam","degerlendirme","kaynakTuru","referans") if domain=="resources" else (("tur","koken","gerekce") if domain=="memory" else ("tur",)))
    h.require(data.keys()<=allowed,"Kişisel kayıtta bilinmeyen alan.")
    for key in ("onayZamani","guncelleme","ortam","degerlendirme"):
        if data.get(key) is not None:
            clean(h,data[key],500)
    if "oncekiDurum" in data:
        h.require(isinstance(data["oncekiDurum"],str) and data["oncekiDurum"] in STATES,
                  "Geçersiz arşiv durumu.")
    for key in ("baslik","kategori","not","zaman"):
        clean(h,h.field(data,key),700)
    for tag in data["etiketler"]:
        clean(h,tag,40)
    if domain=="resources":
        kind=data.get("kaynakTuru","web")
        h.require(kind in REFERENCES, "Geçersiz kaynak türü.")
        if kind=="web":
            h.require("referans" not in data, "Fazla kaynak alanı.")
            link(h,h.field(data,"url"))
        else:
            h.require("url" not in data, "Fazla kaynak alanı.")
            clean(h,h.field(data,"referans"),240)
        clean(h,h.field(data,"lisans"),80)
    else:
        if "koken" in data or "gerekce" in data:
            h.require(data.get("koken")=="agent" and data.get("tur") in ("preference","experience"),"Geçersiz öğrenme.")
            clean(h,h.field(data,"gerekce"),200)
        h.require(data.get("tur") in (("instruction",) if domain=="instructions" else KINDS), "Kayıt türü geçersiz.")
    return data


def records(h, directory, domain, skipped=None):
    """One unreadable file must not hide the others. Callers that list records report it."""
    for file in directory.glob("*.json"):
        try:
            yield load(h,h.local_path(directory,file.name),domain)
        except (ValueError,OSError,RecursionError) as error:
            if skipped is not None:
                skipped.append({"dosya":FOLDERS[domain]+"/"+file.name,
                                "neden":str(error) if type(error) is ValueError else "Dosya bozuk veya okunamıyor."})


def listing(h, args, directory):
    h.require((args.limit is None or 1<=args.limit<=50) and args.offset>=0, "Sınır 1–50 arasında, başlangıç sıfır veya üstü olmalı.")
    terms = fold(clean(h,args.query)).split() if args.action=="search" else []
    matches, skipped = [], []
    for row in records(h,directory,args.command,skipped):
        state = getattr(args,"state",None)
        if state and row["durum"]!=state:
            continue
        if not state and row["durum"]=="archived":
            continue
        if args.category and fold(row["kategori"])!=fold(args.category):
            continue
        text = fold(" ".join([row["baslik"],row["kategori"],row["not"],row.get("url",""),row.get("referans",""),*row["etiketler"]]))
        if all(term in text for term in terms):
            matches.append(row)
    matches.sort(key=lambda r:r["zaman"],reverse=True)
    end = None if args.limit is None else args.offset+args.limit
    result = {"islem":args.action, "toplam":len(matches), "kayitlar":matches[args.offset:end]}
    if skipped:
        result["okunamayan"] = skipped
    return result


def unique(h, folder, data):
    for other in records(h,folder,data["alan"]):
        if data["id"]==other["id"]:
            continue
        if data.get("referans"):
            same = data["kaynakTuru"]==other.get("kaynakTuru") and fold(data["referans"])==fold(other["referans"])
        elif data.get("url"):
            same = other.get("url")==data["url"]
        else:
            same = all(fold(other[k])==fold(data[k]) for k in ("baslik","kategori","not","tur"))
        h.require(not same, "Bu kayıt zaten var. Kimlik " + other["id"])


def learning(h,root):
    return json.loads(h.read(metadata(h,root))).get("learning") is True


def guard(h,row):
    # Additional warning only. The caller must exclude private work before passing any text.
    values = [row.get(k) or "" for k in ("baslik","kategori","not","gerekce","referans","url","lisans","ortam","degerlendirme")]
    text = fold(" ".join([*values,*row["etiketler"]]))
    h.require(not re.search(r"\b(?:musteri\w*|customer\w*|tc[ -]?kimlik|iban|client[ -]?id|vergi[ -]?no)\b|(?:\d[ -]?){10,}", text),
              "Özel bilgi riski. Kişisel alana kaydedilmedi.")


def activity_path(h,uid):
    return h.local_path(h.home(),f"activity/{uid}.json")


def events(h,uid):
    path=activity_path(h,uid)
    if not path.exists():
        return []
    raw=json.loads(h.read(path))
    h.require(isinstance(raw,list),"Etkinlik listesi geçersiz.")
    return raw[-80:]


def log(h,uid,domain,op,result):
    path=activity_path(h,uid)
    entry={"zaman":time_now(),"alan":domain,"islem":op,"adet":result.get("toplam",1),
           "ids":[r["id"] for r in result.get("kayitlar",[result["kayit"]] if "kayit" in result else [])][:10]}
    rows=events(h,uid)
    tmp=path.with_name(uuid.uuid4().hex+".tmp")
    try:
        h.create(tmp,h.encode(rows[-79:]+[entry]))
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def run(h,args):
    data=operate(h,args)
    if args.action in ("list","search","show") or (data.get("onizleme") is False and args.action!="init"):
        try:
            root=location(h)
            if json.loads(h.read(metadata(h,root))).get("activity") is True:
                log(h,identity(h,root),args.command,args.action,data)
        except (ValueError,OSError,RecursionError):
            data["uyari"]="İşlem tamamlandı, etkinlik kaydı yazılamadı."
    return data


def operate(h, args):
    root = location(h)
    op, domain = args.action or "status", args.command
    if op=="init":
        return init(h,root,args.confirm)
    if not metadata(h,root).is_file():
        h.require(op=="status","Harness bulunamadı. Önce harness memory init ile önizleyin.")
        return {"islem":"Kurulmadı", "konum":str(root)}
    uid = identity(h,root)
    store = h.local_path(root,FOLDERS[domain])
    if op in ("list","search"):
        return listing(h,args,store)
    queue = h.local_path(h.home(),f"pending/{uid}/{domain}")
    if op=="status":
        return {"islem":"Harness", "konum":str(root), "alan":domain,"ogrenme":learning(h,root),
                "toplam":sum(1 for _ in store.glob("*.json")),
                "bekleyen":sum(1 for _ in queue.glob("*.json"))}
    if op=="pending":
        return listing(h,args,queue)
    if op in ("add","propose","learn"):
        if op=="learn":
            h.require(domain=="memory" and learning(h,root), "Kişisel öğrenme kapalı.")
        row = make(h,args)
        guard(h,row)
        unique(h,store,row)
        unique(h,queue,row)
        if args.confirm:
            directory = queue if op=="propose" else store
            h.create(h.local_path(directory,row["id"]+".json"),h.encode(row))
    else:
        h.require(ID.fullmatch(args.id), "Geçersiz kayıt kimliği.")
        pending = op in ("approve","reject")
        path = h.local_path(queue if pending else store,args.id+".json")
        row = load(h,path,domain)
        if op=="show":
            return {"islem":op,"kayit":row}
        if pending:
            if op=="approve":
                guard(h,row)
                unique(h,store,row)
                row["onayZamani"]=time_now()
                if args.confirm:
                    h.create(h.local_path(store,path.name),h.encode(row))
            if args.confirm:
                path.unlink()
        else:
            archived = row["durum"]=="archived"
            h.require(archived==(op=="restore"),"Arşiv durumu bu işleme uygun değil.")
            if op=="archive":
                row["oncekiDurum"],row["durum"]=row["durum"],"archived"
            elif op=="restore":
                row["durum"]=row.pop("oncekiDurum","saved")
            elif op=="rate":
                h.require(args.state not in ("verified","tried") or args.env, "Deneme ortamı gerekli.")
                row["durum"]=args.state
                row["degerlendirme"]=clean(h,args.note,500)
                row["ortam"]=clean(h,args.env) if args.env else None
                guard(h,row)
            row["guncelleme"]=time_now()
            if args.confirm:
                temp = path.with_name(uuid.uuid4().hex+".tmp")
                h.create(temp,h.encode(row))
                try:
                    temp.replace(path)
                finally:
                    temp.unlink(missing_ok=True)
    return {"islem":op,"onizleme":not args.confirm,"kayit":row}


def show(data):
    print("Önizleme · " if data.get("onizleme") else "",data["islem"],sep="")
    if data.get("uyari"):
        print(data["uyari"])
    if "konum" in data:
        print(data["konum"])
    if data.get("alan")=="memory" and "ogrenme" in data:
        print("Kişisel öğrenme", "açık" if data["ogrenme"] else "kapalı")
    if "bekleyen" in data:
        print("Kayıt",data["toplam"],"· Bekleyen",data["bekleyen"])
    elif "toplam" in data:
        print("Eşleşme",data["toplam"])
        if len(data["kayitlar"])<data["toplam"]:
            print("! Gösterilen",len(data["kayitlar"]),"· Tümü için --limit veya --offset kullanın.")
    for item in data.get("okunamayan",[]):
        print("! Okunamayan kayıt atlandı ·",item["dosya"],"·",item["neden"])
    for row in data.get("kayitlar",[data["kayit"]] if "kayit" in data else []):
        state = "Öneri" if data["islem"] in ("pending","propose") else STATES[row["durum"]]
        print(row["id"], "·", row["kategori"], "·", row["baslik"], "·", state)
        print(" ",row["not"])
        if row["etiketler"]:
            print("  Etiketler ·", ", ".join(row["etiketler"]))
        if row.get("referans"):
            print(" ",row["kaynakTuru"],"·",row["referans"])
        if row.get("gerekce"):
            print("  Öğrenme gerekçesi ·",row["gerekce"])
        if "url" in row:
            print(" ",row["url"], "· Lisans", row["lisans"])
        if row.get("degerlendirme"):
            print(" ",row["degerlendirme"],row.get("ortam") or "")

