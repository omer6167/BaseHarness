"""Local, on-demand Harness interface. The static dashboard stays project-only."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
import time
from types import SimpleNamespace as NS
import uuid
import webbrowser

import project_view
import skill_inventory
import personal as p


def scope(h):
    root=p.location(h)
    return root,p.identity(h,root)


def skill_notes(h,root,errors):
    """Optional short labels for people. Skill files and agents do not depend on them."""
    try:
        file=h.local_path(root,"Skills/labels.json")
        if not file.is_file():
            return {}
        data=json.loads(h.read(file))
        h.require(isinstance(data,dict),"Geçersiz açıklama dosyası.")
        return {str(k):{"title":str(v.get("title",""))[:80],"text":str(v.get("text",""))[:300]}
                for k,v in data.items() if isinstance(v,dict)}
    except (ValueError,OSError):
        errors.append("Beceri açıklamaları okunamadı.")
        return {}


def language(h):
    """Saved dashboard language, or empty to follow the browser."""
    try:
        value=json.loads(h.read(p.metadata(h,p.location(h)))).get("language")
        return value if value in ("tr","en") else ""
    except (ValueError,OSError,AttributeError):
        return ""


def session_summaries(h, db, row):
    """Use only display fields, never raw hook payloads or session identifiers."""
    result = []
    for note in h.automation.notes(db, row, 8):
        if not isinstance(note, dict) or not isinstance(note.get("zaman"), str):
            continue
        item = {"time": note["zaman"]}
        if note.get("tur") == "ozet" and all(isinstance(note.get(k), str) for k in ("done", "next")):
            item.update(done=note.get("done", ""), next=note.get("next", ""))
        elif note.get("tur") == "otomatik" and isinstance(note.get("degisen"), list):
            item.update(agent=note.get("arac") if note.get("arac") in ("codex","claude") else None,
                        changes=[s for s in note["degisen"] if isinstance(s, str)])
        else:
            continue
        result.append(item)
    return result


def snapshot(h):
    root,uid=scope(h)
    meta=json.loads(h.read(p.metadata(h,root)))
    view={"learning":p.learning(h,root),"activity":meta.get("activity") is True,
          "rows":[],"skills":[],"events":[],"projects":[],"errors":[],"plan":""}
    view["workspace"]=root.name
    view["localInventory"]=meta.get("localInventory") is True
    if isinstance(meta.get("name"),str) and meta["name"].strip():
        view["workspace"]=p.clean(h,meta["name"],40)
    view["agents"]=[]
    common=h.local_path(root,"Agents/Instructions.md")
    if common.is_file() and view["localInventory"]:
        text=h.read(common).strip()
        view["agentText"]=text
        for client,relative in (("Codex",".codex/AGENTS.md"),("Claude",".claude/CLAUDE.md")):
            status="Bulunamadı"
            try:
                path=h.local_path(Path.home().resolve(),relative)
                if path.is_file():
                    body=h.read(path)
                    status="Eşleşiyor" if text and text in body else "Farklı"
            except (OSError,ValueError):
                status="Okunamadı"
            view["agents"].append({"name":client,"status":status,"file":"~/"+relative})
    for domain,directory in p.FOLDERS.items():
        for pending,base,path in [(False,root,directory),(True,h.home(),f"pending/{uid}/{domain}")]:
            try:
                folder=h.local_path(base,path)
                for file in folder.glob("*.json"):
                    try:
                        row=p.load(h,h.local_path(folder,file.name),domain)
                        if domain=="memory" and row["tur"]=="instruction":
                            view["errors"].append("Memory içinde eski bir talimat var. Ayrıştırmayı kontrol edin.")
                        view["rows"].append(dict(row,pending=pending))
                    except (ValueError,OSError,RecursionError):
                        view["errors"].append(directory+" içinde okunamayan kayıt var.")
            except (ValueError,OSError):
                view["errors"].append(directory+" erişilemiyor.")
    view["rows"].sort(key=lambda r:r.get("guncelleme") or r["zaman"],reverse=True)
    try:
        view["events"]=p.events(h,uid)[::-1]
        roadmap=h.local_path(root,"ROADMAP.md")
        if roadmap.is_file():
            view["plan"]=h.read(roadmap)
    except (ValueError,OSError):
        view["errors"].append("Etkinlik veya yol haritası okunamadı.")
    view["skillNotes"]=skill_notes(h,root,view["errors"])
    try:
        info=skill_inventory.inventory(h,external=view["localInventory"])
        view["skills"]=info.pop("comparisons")
        view["inventory"]=info
        view["errors"].extend(info["warnings"])
    except (OSError,ValueError,sqlite3.Error):
        view["errors"].append("Beceri envanteri alınamadı.")
    try:
        db=h.connect()
        try:
            with db:
                cards,_=h.run(db,NS(command="status",project=None))
            for card in cards:
                # The workspace tracks itself too. It has its own roadmap page.
                row=h.select(db,card["proje"])
                if Path(row["root"])==h.WORKSPACE:
                    continue
                recent=card.get("yerelOturum")
                try:
                    brief=project_view.card(h,row)
                except (ValueError,OSError,RecursionError):
                    brief={"now":[],"done":0,"total":0,"updated":None}
                sessions=[]
                if recent:
                    try:
                        sessions=session_summaries(h,db,row)
                    except (ValueError,sqlite3.Error,RecursionError):
                        view["errors"].append("Oturum geçmişi okunamadı.")
                view["projects"].append({"name":card["proje"],"warnings":card["uyarilar"],
                    "sessions":sessions,
                    "head":(card.get("head") or "")[:10],"docs":card.get("belgeler",{}),
                    "latest":h.automation.describe(recent) if recent else "","brief":brief,
                    "note":{key:card.get("sonDevir",{}).get(key,"") for key in ("done","next","verified","zaman")}})
        finally:
            db.close()
    except (ValueError,OSError,sqlite3.Error):
        view["errors"].append("Proje listesi okunamadı.")
    return view


def replace(h,path,data):
    tmp=path.with_name(uuid.uuid4().hex+".tmp")
    try:
        h.create(tmp,h.encode(data))
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def change(h,data):
    root,uid=scope(h)
    h.require(isinstance(data,dict),"Geçersiz istek.")
    op=data.get("action")
    if op=="settings":
        key=data.get("key")
        h.require(key in ("learning","activity","localInventory") and type(data.get("value")) is bool or
                  key=="language" and data.get("value") in ("tr","en"),"Ayar geçersiz.")
        path=p.metadata(h,root)
        meta=json.loads(h.read(path))
        meta[key]=data["value"]
        replace(h,path,meta)
        return
    domain=data.get("domain")
    h.require(domain in p.FOLDERS and op in ("add","edit","approve","reject","archive","restore","delete"),
              "İşlem desteklenmiyor.")
    def value(k,default=""):
        v=data.get(k,default)
        h.require(isinstance(v,str),"Geçersiz değer.")
        return v
    args=NS(command=domain,action=op,confirm=True,id=value("id"),title=value("title"),
            category=value("category"),note=value("note"),tags=value("tags"),
            type=value("type","web"),reference=value("reference"),url=value("url"),
            license=value("license","Bilinmiyor"),kind="instruction" if domain=="instructions" else value("kind","experience"))
    if op=="add":
        return p.run(h,args)
    h.require(p.ID.fullmatch(args.id),"Kayıt kimliği geçersiz.")
    store=h.local_path(root,p.FOLDERS[domain])
    pending=h.local_path(h.home(),f"pending/{uid}/{domain}")
    folder=pending if op in ("approve","reject") else store
    path=h.local_path(folder,args.id+".json")
    row=p.load(h,path,domain)
    h.require(value("version")==row.get("guncelleme",row["zaman"]),"Kayıt değişti. Yenileyip tekrar inceleyin.")
    if op=="delete":
        h.require(row["durum"]=="archived" and value("verify")==row["baslik"],"Önce arşivleyin ve başlığı doğrulayın.")
        path.unlink()
    elif op=="edit":
        h.require(row["durum"]!="archived","Önce arşivden çıkarın.")
        new=p.make(h,args)
        p.guard(h,new)
        if domain=="resources":
            if (row.get("url"),row.get("referans"),row.get("kaynakTuru","web"))!=(new.get("url"),new.get("referans"),new["kaynakTuru"]):
                row["durum"]="saved"
                for key in ("degerlendirme","ortam"):
                    row.pop(key,None)
            for key in ("url","referans"):
                row.pop(key,None)
        row.update({k:v for k,v in new.items() if k not in ("id","zaman","durum")})
        row["guncelleme"]=p.time_now()
        p.unique(h,store,row)
        p.unique(h,pending,row)
        replace(h,path,row)
    else:
        return p.run(h,args)
    if json.loads(h.read(p.metadata(h,root))).get("activity") is True:
        try:
            p.log(h,uid,domain,op,{"kayit":row})
        except (OSError,ValueError):
            return {"uyari":"İşlem tamamlandı, etkinlik yazılamadı."}


def projects(h,route,data):
    db=h.connect()
    try:
        if route=="/link":
            return project_view.link(h,db,data)
        return project_view.document(h,db,data) if route=="/doc" else {"items":project_view.candidates(h,db)}
    finally:
        db.close()


MASCOT_PATHS = frozenset(f"/mascot/{name}.png" for name in ("work", "wave", "read", "guard", "done", "rest"))


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,status,body="",mime="application/json"):
        if isinstance(body,str):
            body=body.encode("utf-8")
            mime+="; charset=utf-8"
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def valid(self):
        return self.headers.get_all("Host")==[self.server.host] and self.headers.get("Sec-Fetch-Site","none") in ("same-origin","none")

    def do_GET(self):
        if not self.valid() and not (self.path=="/" and self.headers.get("Host")==self.server.host and self.headers.get("Sec-Fetch-Mode")=="navigate"):
            return self.send(403)
        if self.path in MASCOT_PATHS:
            h=self.server.h
            try:
                path=h.local_path(h.DASHBOARD,self.path[1:])
                if path.is_file() and path.stat().st_size<=2_000_000:
                    body=path.read_bytes()
                    if body.startswith(b"\x89PNG\r\n\x1a\n"):
                        return self.send(200,body,"image/png")
            except (OSError,ValueError):
                pass
            return self.send(404)
        assets={"/":("desk.html","text/html"),"/desk.js":("desk.js","text/javascript"),"/en.js":("en.js","text/javascript"),"/desk.css":("desk.css","text/css")}
        if self.path not in assets:
            return self.send(404)
        name,mime=assets[self.path]
        h=self.server.h
        body=h.read(h.local_path(h.DASHBOARD,name))
        if name=="desk.html":
            body=body.replace("@KEY@",self.server.key).replace("@LANG@",language(h))
        self.send(200,body,mime)

    def do_POST(self):
        if (not self.valid() or self.headers.get("Origin")!="http://"+self.server.host or
            self.headers.get("X-Harness")!=self.server.key or self.headers.get_content_type()!="application/json"):
            return self.send(403)
        if self.path not in ("/read","/change","/stop","/skill","/doc","/candidates","/link"):
            return self.send(404)
        h=self.server.h
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=16384:
                return self.send(413)
            data=json.loads(self.rfile.read(size).decode("utf-8"))
            self.server.last=time.monotonic()
            if self.path=="/stop":
                self.server.running=False
                return self.send(200,"{}")
            if self.path=="/skill":
                h.require(isinstance(data,dict) and isinstance(data.get("id"),str) and len(data["id"])==64,
                          "Beceri kimliği gerekli.")
                root,_=scope(h)
                enabled=json.loads(h.read(p.metadata(h,root))).get("localInventory") is True
                return self.send(200,h.encode(skill_inventory.inventory(h,data["id"],external=enabled)))
            if self.path in ("/doc","/candidates","/link"):
                return self.send(200,h.encode(projects(h,self.path,data)))
            if self.path=="/read":
                return self.send(200,h.encode(snapshot(h)))
            result=change(h,data) or {}
            self.send(200,h.encode({"uyari":result.get("uyari")}))
        except (ValueError,KeyError,OSError,TypeError,RecursionError,sqlite3.Error) as error:
            msg=str(error) if type(error) is ValueError else "Kayıt okunamadı veya işlem tamamlanamadı."
            self.send(400,h.encode({"error":msg}))


class Local(HTTPServer):
    def __init__(self,h,port=0):
        super().__init__(("127.0.0.1",port),Handler)
        self.h=h
        self.key=secrets.token_urlsafe(32)
        self.host="127.0.0.1:"+str(self.server_port)
        self.running=True
        self.last=time.monotonic()
        self.timeout=2

    def get_request(self):
        sock,addr=super().get_request()
        sock.settimeout(5)
        return sock,addr


def serve(h,launch,port=0):
    h.require(port==0 or 1024<=port<=65535, "Yerel port 1024 ile 65535 arasında olmalı.")
    root=p.location(h)
    if not p.metadata(h,root).exists():
        h.require(root==h.WORKSPACE,"Kişisel dizin hazır değil.")
        p.init(h,root,True)
    scope(h)
    with Local(h,port) as server:
        address="http://"+server.host+"/"
        print(address,flush=True)
        if launch:
            webbrowser.open(address)
        try:
            while server.running and time.monotonic()-server.last<3600:
                server.handle_request()
        except KeyboardInterrupt:
            pass
    return 0
