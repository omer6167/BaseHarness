"""Read-only skill discovery. Never import skills or execute their contents."""
from collections import Counter
import json
import os
from pathlib import Path
from types import SimpleNamespace

import maintenance as m
import personal

CLIENTS = ("Codex", "Claude")
GROUPS = ("Harness", "Personal", "Kullanıcı", "Proje", "Sistem", "Eklenti")
FAIL = (OSError, ValueError, RecursionError)


def children(root, warnings):
    try:
        if not root.exists():
            return
        if m.redirected(root) or not root.is_dir():
            warnings.append("Dizin atlandı · "+root.name)
            return
        for child in sorted(root.iterdir(), key=lambda f:f.name.casefold()):
            if child.name.startswith(".") or not child.is_dir():
                continue
            if m.redirected(child):
                warnings.append("Yönlendirme atlandı · "+child.name)
                continue
            yield child
    except FAIL:
        warnings.append("Dizin okunamadı · "+root.name)


def safe_root(path):
    path=Path(path).expanduser()
    if not path.is_absolute() or ".." in path.parts or str(path).startswith(("\\\\","//")):
        raise ValueError("Yerel dizin gerekli.")
    for part in (*reversed(path.parents),path):
        if part.exists() and m.redirected(part):
            raise ValueError("Yönlendirilmiş dizin.")
    return path.resolve()


def read_regular(path, limit=2_000_000):
    st=path.stat()
    if not path.is_file() or m.redirected(path) or st.st_nlink!=1 or st.st_size>limit:
        raise ValueError("Normal, tek bağlantılı bir dosya gerekli.")
    return path.read_bytes()


def description(text):
    lines=text.splitlines()
    if not lines or lines[0].strip()!="---":
        return ""
    for i,line in enumerate(lines[1:80],1):
        if line.strip()=="---":
            break
        if line.startswith("description:"):
            value=line.partition(":")[2].strip()
            if value in ("|",">","|-",">-","|+",">+",""):
                chunks=[]
                for more in lines[i+1:i+20]:
                    if more and not more[0].isspace():
                        break
                    chunks.append(more.strip())
                value=" ".join(chunks)
            return value.strip("'\" ")[:1000]
    return ""


def project_roots(h, db, warnings):
    roots={}
    if db is not None:
        for row in db.execute("SELECT * FROM projects ORDER BY slug"):
            try:
                root,_=h.checked(row)
                roots[safe_root(root)]=row["name"]
            except FAIL:
                warnings.append("Proje doğrulanamadı · "+row["name"])
    try:
        extra=h.local_path(h.home(),"skill-projects.json")
        if extra.exists():
            paths=json.loads(read_regular(extra,65536))
            h.require(isinstance(paths,list) and len(paths)<=100,"Geçersiz proje listesi.")
            for value in paths:
                h.require(isinstance(value,str),"Proje dizini geçersiz.")
                folder=safe_root(value)
                h.require(folder.is_dir() and folder.parent!=folder,"Proje yolu geçersiz.")
                roots.setdefault(folder,folder.name)
    except FAIL:
        warnings.append("Ek proje dizinleri kontrol edilemedi.")
    return roots


def scan(h, db=None, *, want=None, external=True):
    warnings=[]
    home=Path.home().resolve()
    rows={}
    docs={}
    comparisons=[]
    roots=project_roots(h,db,warnings) if external else {}

    def group(scope,name,owner="",namespace=""):
        key=(namespace,name.casefold())
        if key not in rows:
            rows[key]={"name":name,"group":scope,"owner":owner,"copies":[],"compare":[]}
        return rows[key]

    def add(folder,scope,agent,owner="",namespace="",version="",state="Bulundu"):
        try:
            path=folder/"SKILL.md"
            if not path.is_file():
                return
            raw=read_regular(path)
            text=raw.decode("utf-8-sig")
            digest=m.digest(raw)
            token=m.digest((str(path)+"\0"+digest).encode("utf-8"))
            if token==want:
                docs[token]=text
            rec=group(scope,folder.name,owner,namespace)
            rec["copies"].append({"agent":agent,"path":str(path),"hash":digest[:12],
                "version":version,"status":state,"id":token,"description":description(text)})
        except FAIL:
            warnings.append("SKILL.md okunamadı · "+folder.name)

    # The central bundle comparison includes supporting files. Other hashes cover SKILL.md only.
    for private in (False, True):
        try:
            if private:
                vault=personal.location(h)
                if not personal.metadata(h,vault).is_file():
                    continue
                center=h.local_path(vault,"Skills")
            else:
                center=h.ROOT/"skills"
            if not external:
                scope="Personal" if private else "Harness"
                for folder in children(center,warnings):
                    add(folder,scope,scope,state="Merkez")
                continue
            args=SimpleNamespace(personal=private,codex=None,claude=None)
            matches=m.skills(h,args)[0]["karsilastirma"]
            for info in matches:
                comparisons.append(dict(info,personal=private))
                name=info["skill"]
                scope="Personal" if private else "Harness"
                if private and ("",name.casefold()) in rows and rows["",name.casefold()]["group"]=="Harness":
                    warnings.append("İki merkezde aynı ad · "+name)
                rec=group(scope,name)
                rec["compare"].append(dict(info,personal=private))
                if not any(c["agent"]==scope for c in rec["copies"]):
                    add(h.local_path(center,name),scope,scope,state="Merkez")
        except FAIL:
            warnings.append("Beceri merkezi karşılaştırılamadı · "+("Personal" if private else "Harness"))

    for client,env,default in (("Codex","CODEX_HOME",".codex"),("Claude","CLAUDE_CONFIG_DIR",".claude")):
        try:
            if not external:
                break
            config=safe_root(os.getenv(env) or home/default)
            locations=[h.local_path(config,"skills")]
            if client=="Codex":
                locations.append(h.local_path(home,".agents/skills"))
            for loc in dict.fromkeys(locations):
                for folder in children(loc,warnings):
                    add(folder,"Kullanıcı",client)
            if client=="Codex":
                for folder in children(h.local_path(config,"skills/.system"),warnings):
                    add(folder,"Sistem",client,namespace="system",state="Sistem")
            installed=set()
            if client=="Claude":
                file=h.local_path(config,"plugins/installed_plugins.json")
                if file.exists():
                    try:
                        plugins=json.loads(read_regular(file)).get("plugins",{})
                        for entries in plugins.values():
                            for item in entries:
                                if isinstance(item,dict) and isinstance(item.get("installPath"),str):
                                    installed.add(Path(item["installPath"]))
                    except (*FAIL,TypeError,AttributeError):
                        warnings.append("Claude eklenti kaydı okunamadı.")
            cache=h.local_path(config,"plugins/cache")
            for vendor in children(cache,warnings):
                for plugin in children(vendor,warnings):
                    for version in children(plugin,warnings):
                        state="Kurulum kayıtlı" if version in installed else "Önbellek"
                        for folder in children(version/"skills",warnings):
                            add(folder,"Eklenti",client,plugin.name,"plugin:"+plugin.name.casefold(),version.name,state)
        except FAIL:
            warnings.append(client+" dizinlerinin bir bölümü okunamadı.")

    for root,label in roots.items():
        for agent,loc in (("Codex",".agents/skills"),("Codex",".codex/skills"),("Claude",".claude/skills")):
            try:
                for folder in children(h.local_path(root,loc),warnings):
                    add(folder,"Proje",agent,label,"project:"+str(root),state="Projede")
            except FAIL:
                warnings.append("Proje becerileri atlandı · "+label)
    if want is not None:
        h.require(isinstance(want,str) and want in docs,"Beceri değişti veya bulunamadı. Yenileyin.")
        return {"text":docs[want]}

    items=sorted(rows.values(),key=lambda r:(GROUPS.index(r["group"]),r["owner"].lower(),r["name"].lower()))
    for item in items:
        item["states"]={}
        for agent in CLIENTS:
            copies=[c for c in item["copies"] if c["agent"]==agent]
            checks=[c for c in item["compare"] if c["ajan"].split(" ")[0]==agent]
            if checks:
                states={c["durum"] for c in checks}
                if len({c["personal"] for c in checks})>1:
                    status="Ad çakışması"
                elif "Okunamadı" in states or (not copies and "Aynı" in states):
                    status="Kontrol et"
                elif "Farklı" in states:
                    status="Farklı"
                elif "Aynı" in states:
                    status="Güncel"
                else:
                    status="Yönetim dışı" if copies else "Kurulmadı"
            else:
                status=copies[0]["status"] if copies else "—"
            item["states"][agent]=status
    totals={agent:sum(any(c["agent"]==agent for c in row["copies"]) for row in items) for agent in CLIENTS}
    common=sum(all(any(c["agent"]==agent for c in row["copies"]) for agent in CLIENTS) for row in items)
    return {"items":items,"totals":totals,"common":common,"groups":dict(Counter(r["group"] for r in items)),
            "warnings":warnings,"projects":list(roots.values()),"comparisons":comparisons}


def inventory(h, want=None, *, external=True):
    import sqlite3
    filename=h.local_path(h.home(),"registry.sqlite3")
    db=None
    try:
        if filename.is_file():
            db=sqlite3.connect(filename.as_uri()+"?mode=ro",uri=True)
            db.row_factory=sqlite3.Row
        return scan(h,db,want=want,external=external)
    finally:
        if db is not None:
            db.close()


def show(data):
    print("Beceri",len(data["items"]),"· Codex",data["totals"]["Codex"],"· Claude",data["totals"]["Claude"],"· Ortak",data["common"])
    for s in data["items"]:
        print(s["group"],s["owner"],s["name"],"· Codex",s["states"]["Codex"],"· Claude",s["states"]["Claude"])
    for msg in data["warnings"]:
        print("!",msg)
