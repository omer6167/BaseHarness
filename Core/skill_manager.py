"""One reviewed skill at a time. No downloads, no code execution, no automatic installation."""
import json
from pathlib import Path
import re
import uuid

import maintenance as m
import personal as p


def run(h,a):
    name=a.install
    h.require(a.agent in ("codex","claude") and re.fullmatch(r"[A-Za-z0-9_-]{1,80}",name),
              "Geçerli bir beceri adı ve --agent codex veya claude seçin.")
    h.require(not a.codex and not a.claude,"Kurulumda özel hedef yolu verilmez.")
    user=Path.home().resolve()
    root=h.local_path(user,(".agents" if a.agent=="codex" else ".claude")+"/skills")
    if a.personal:
        vault=p.location(h)
        uid=p.identity(h,vault)
        center=h.local_path(vault,"Skills")
    else:
        uid="core"
        h.require(name in ("harness-security","harness-project"),"Ortak beceri bulunamadı.")
        center=h.local_path(h.ROOT,"skills")
    dest=h.local_path(root,name)
    history=h.local_path(h.home(),f"skill-history/{uid}/{a.agent}/{name}")
    state=h.local_path(history,"state.json")
    old=json.loads(h.read(state)) if state.exists() else None
    def inspect(folder):
        files,_=m.bundle(folder)
        h.require(not folder.exists() or "SKILL.md" in files,"Hedef veya kaynak geçerli bir beceri değil.")
        for rel in files:
            h.require(h.local_path(folder,rel).stat().st_nlink==1,"Sabit bağlantı kabul edilmez.")
        if folder.exists():
            h.require(not any(x.name in (".git","__pycache__") for x in folder.rglob("*")),
                      "Önce beceri dışındaki klasörleri ayırın.")
        return files
    current=inspect(dest)
    if a.rollback:
        h.require(old and old.get("previous") is not None,"Geri alınacak sürüm yok.")
        ref=old["previous"]
        h.require(re.fullmatch("[a-f0-9]{32}",ref),"Sürüm kimliği geçersiz.")
        src=h.local_path(history,ref)
        new=inspect(src)
        h.require(new==old["prior"],"Önceki sürüm değişmiş.")
    else:
        src=h.local_path(center,name)
        new=inspect(src)
        h.require(new,"Beceri bulunamadı.")
    conflict=bool((old and current!=old["files"]) or (not old and current and current!=new))
    result={"beceri":name,"ajan":a.agent,"onizleme":not a.confirm,"cakisma":conflict,
            "eklenecek":sorted(new.keys()-current.keys()),"kalkacak":sorted(current.keys()-new.keys()),
            "degisecek":sorted(k for k in new.keys() & current.keys() if new[k]!=current[k])}
    if not a.confirm or current==new:
        return result
    h.require(not conflict,"Hedefte yerel farklar var. Dosyalar korundu.")
    history.mkdir(exist_ok=True,parents=True)
    root.mkdir(exist_ok=True,parents=True)
    ref=uuid.uuid4().hex
    backup=history/ref
    stage=history/(ref+".new")
    plan=history/(ref+".tmp")
    # Stage only reviewed regular files. Rename on the same filesystem or fail closed.
    for rel,digest in new.items():
        data=h.local_path(src,rel).read_bytes()
        h.require(m.digest(data)==digest,"Kaynak değişti.")
        out=h.local_path(stage,rel)
        out.parent.mkdir(exist_ok=True,parents=True)
        with out.open("xb") as file:
            file.write(data)
    h.require(inspect(stage)==new and inspect(dest)==current,"İçerik değişti.")
    h.create(plan,h.encode({"files":new,"prior":current,"previous":ref}))
    if current:
        dest.rename(backup)
    try:
        if new:
            stage.rename(dest)
        try:
            plan.replace(state)
        except OSError:
            if new:
                dest.rename(stage)
            raise
    except OSError:
        if current:
            backup.rename(dest)
        raise
    result["yedek"]=ref
    return result
