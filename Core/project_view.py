"""Project cards, mapped documents and one-step linking for the local dashboard."""
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS

import context_view
import maintenance as m
import skill_inventory

STATUS = ("STATUS.md", "DURUM.md")
SIGNS = (*STATUS, "AGENTS.md", "ROADMAP.md", "CLAUDE.md")
TASK = re.compile(r"^\s*[-*] \[([ xX])\] ", re.M)


def card(h, row):
    """Short view of the mapped status and plan. Full text is read only on request."""
    out = {"now": [], "next": None, "done": 0, "total": 0, "updated": None}
    root, obj = h.checked(row)
    docs = obj["documents"]
    status = h.local_path(root, docs["durum"]) if "durum" in docs else None
    if status and status.is_file():
        text = h.read(status)
        out["updated"] = status.stat().st_mtime * 1000
        out["next"] = context_view.status_next(h, text)
        sections = re.split(r"^## ", text, flags=re.M)
        lines = [x for part in sections[1:] or sections for x in part.splitlines() if re.match(r"[-*] ", x)]
        lines = [x[2:].strip()[:400] for x in lines]
        out["now"] = [x for x in lines if context_view.step(x) != out["next"]][:3]
    plan = h.local_path(root, docs["plan"]) if "plan" in docs else None
    if plan and plan.is_file():
        marks = TASK.findall(h.read(plan))
        out["total"], out["done"] = len(marks), sum(x != " " for x in marks)
    return out


def document(h, db, data):
    """Only documents mapped in the project's own manifest can be opened."""
    h.require(isinstance(data, dict) and all(isinstance(data.get(k), str) for k in ("project", "key")),
              "Belge seçilmedi.")
    root, obj = h.checked(h.select(db, data["project"]))
    h.require(data["key"] in obj["documents"], "Belge eşlenmemiş.")
    rel = obj["documents"][data["key"]]
    return {"path": rel, "text": h.read(h.local_path(root, rel))}


def is_project(folder):
    # A linked worktree has a .git file. It shares the identity of its main checkout.
    return (folder / ".git").is_dir()


def candidates(h, db):
    """Git folders beside already linked projects, at most two levels deep. Names only."""
    known = {Path(row["root"]) for row in db.execute("SELECT root FROM projects")}
    parents = {r.parent for r in known if r.parent != r.parent.parent and r.parent != Path.home()}
    found, visits = {}, 0
    todo = [(p, 0) for p in sorted(parents)]
    while todo:
        folder, depth = todo.pop(0)
        try:
            children = sorted((c for c in folder.iterdir() if c.is_dir()), key=lambda c: c.name.casefold())
        except OSError:
            continue
        for child in children:
            visits += 1
            if visits > 600:
                todo = []
                break
            try:
                if child.name.startswith(".") or child.name.lower() in m.IGNORE or child in known or m.redirected(child):
                    continue
                if is_project(child):
                    found[child] = [n for n in SIGNS if (child / n).is_file()]
                elif depth == 0 and not (child / ".git").exists():
                    todo.append((child, 1))
            except OSError:
                continue
    rows = [{"path": str(k), "name": k.name, "docs": v} for k, v in found.items()]
    return sorted(rows, key=lambda r: (not set(STATUS) & set(r["docs"]), -len(r["docs"]), r["name"].casefold()))


def link(h, db, data):
    """Preview first. Existing files are never overwritten and nothing is committed."""
    h.require(isinstance(data, dict) and isinstance(data.get("path"), str) and data["path"].strip(),
              "Proje klasörünü yazın.")
    name = data.get("name") or ""
    h.require(isinstance(name, str), "Proje adı geçersiz.")
    root = h.project_root(skill_inventory.safe_root(data["path"].strip().strip('"')))
    h.require(is_project(root), "Bu klasörde bir Git deposu yok.")
    config = h.local_path(root, ".harness/project.json")
    hooks = [rel for rel in h.automation.FILES.values() if h.local_path(root, rel).exists()]
    if data.get("confirm") is not True:
        existing = h.manifest(root) if config.exists() else None
        return {"path": str(root), "name": existing["name"] if existing else name.strip() or root.name,
                "fixed": bool(existing), "docs": existing["documents"] if existing else h.discover(root),
                "hooks": hooks}
    args = NS(command="import", path=str(root), name=None if config.exists() else name.strip() or None)
    with db:
        result, _ = h.run(db, args)
    warning = ""
    if hooks:
        warning = "Proje bağlandı. Mevcut ajan ayarları korunduğu için oturum bağlantısı kurulmadı: " + ", ".join(hooks)
    else:
        try:
            with db:
                h.run(db, NS(command="automation", project=result["proje"], enable=True, disable=False,
                             reminder=None, neutral=False, confirm=True))
        except (ValueError, OSError) as error:
            warning = "Proje bağlandı, oturum bağlantısı kurulamadı. " + (str(error) if isinstance(error, ValueError) else "")
    return {"name": result["proje"], "uyari": warning.strip()}
