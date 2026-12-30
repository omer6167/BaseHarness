"""Opt-in Git synchronization and local, advisory work planning."""
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

MESSAGES = {
    "deferred": "İşe başlamadan harness sync --apply çalıştır. Sürüm değişirse bağlamı yenile.",
    "current": "Güncel.",
    "updated": "Güncellendi. Değişen kuralları kontrol et.",
    "dirty": "Yerel değişiklik var. Korundu.",
    "blocked": "Uzakta yenilik ve yerel değişiklik var. Birleştirilmedi.",
    "ahead": "Gönderilmemiş commit var.",
    "behind": "Güncelleme var. harness sync --apply çalıştır.",
    "diverged": "Dallar ayrıştı. Birleştirilmedi.",
    "busy": "Git işlemi sürüyor. Bekle.",
    "review": "Dal, Git ayarı veya korunan dosya değişti. Elle kontrol et.",
    "offline": "Uzak durum belirsiz. İşe başlamadan harness sync --apply ile bir kez dene.",
    "failed": "Git kontrolü tamamlanamadı. Yerel durumu kontrol et.",
    "disabled": "Otomatik eşitleme kapalı.",
}


def budget(h, root, obj):
    name = obj["documents"].get("durum")
    path = h.local_path(root, name) if name else None
    if not path or not path.is_file():
        return {"durum": "eksik", "uyari": True}
    text = h.read(path)
    lines = len(text.splitlines())
    estimate = round(len(text.encode("utf8")) / 3.3)
    return {"satir": lines, "yaklasikToken": estimate, "hedefSatir": 40, "hedefToken": 750,
            "uyari": lines > 40 or estimate > 750, "yontem": "UTF-8 bayt / 3,3"}


def plan(paths, publish=False):
    # No code or scripts from the project are executed.
    paths = {p.replace("\\", "/").lower() for p in paths}
    docs = {p for p in paths if p.endswith((".md", ".rst")) or
            (p.startswith(".harness/project/") and p.endswith(".json"))}
    app = paths - docs
    if not paths:
        level, checks = "soru", []
    elif not app:
        level, checks = "belge", ["Bağlantılar, içerik ve özel veri kontrolü"]
    elif publish or len(app) >= 5 or any(
            re.search(r"(^|/)(package(-lock)?\.json|.*\.config\..*|tsconfig.*|.*\.sql|\.github/.*|"
                      r"auth[./-].*|migrations/.*|.*\.rules|.*\.lock|.*lock\.yaml)$", p)
            for p in app):
        level, checks = "tam", ["npm run typecheck", "npm test", "npm run build"]
    elif all(p.endswith((".css", ".scss", ".svg", ".png", ".webp", ".jpg")) for p in app):
        level, checks = "görsel", ["İlgili ekran ve cihaz boyutlarını kontrol et"]
    else:
        level, checks = "hedefli", ["Etkilenen davranışın testlerini çalıştır"]
    return {"duzey": level, "dosya": len(paths), "oneri": checks, "calistirildi": False}


def git(root, exe, *args, timeout=10):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GIT_OPTIONAL_LOCKS="0",
               GIT_ALLOW_PROTOCOL="https:file", GIT_NO_REPLACE_OBJECTS="1")
    result = subprocess.run([exe, "-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false",
                             "-c", "submodule.recurse=false", "-c", "maintenance.auto=false",
                             "-c", "fetch.writeCommitGraph=false", "-c", "credential.interactive=false", *args],
                            cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=timeout, check=True)
    return result.stdout.decode("utf8", errors="replace").rstrip("\n")


def config_hash(h, root):
    data = sha256()
    for name in (".git/config", ".git/config.worktree"):
        f = h.local_path(root, name)
        data.update(sha256(f.read_bytes() if f.exists() else b"").digest())
    return data.hexdigest()


def pin(h, root):
    binary = shutil.which("git")
    h.require(binary and not Path(binary).resolve().is_relative_to(root), "Sistem Git kurulumu gerekli.")
    exe = str(Path(binary).resolve())
    branch = git(root, exe, "symbolic-ref", "--short", "HEAD")
    h.require(re.fullmatch(r"[a-zA-Z0-9][\w./-]*", branch), "Geçersiz dal.")
    upstream = git(root, exe, "rev-parse", "--abbrev-ref", "@{u}")
    h.require(upstream == "origin/" + branch, "Aynı adlı origin takip dalı gerekli.")
    url = git(root, exe, "remote", "get-url", "origin")
    local = Path(url).is_absolute() and not url.startswith(("//", "\\\\")) and Path(url).is_dir()
    h.require(local or re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::\d+)?/[\w./-]+", url),
              "Kimlik bilgisi içermeyen HTTPS adresi veya yerel depo gerekli.")
    h.require(h.local_path(root, ".git").is_dir(), "Standart Git kökü gerekli.")
    return {"exe": exe, "branch": branch, "origin": url, "config": config_hash(h, root)}


def outcome(state, **meta):
    return {"durum": state, "mesaj": MESSAGES[state], **meta}


def inspect(h, root, binding, apply=False, deadline=None):
    if not binding:
        return outcome("disabled")
    exe, branch = binding["exe"], binding["branch"]
    def run(*args):
        return git(root, exe, *args)
    def valid():
        return (config_hash(h, root) == binding["config"]
                and h.read(h.local_path(root, ".git/HEAD")).strip() == "ref: refs/heads/" + branch
                and run("remote", "get-url", "origin") == binding["origin"])
    def busy():
        return any((root / ".git" / name).exists() for name in (
            "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply",
            "BISECT_LOG", "sequencer", "index.lock"))
    try:
        if not valid():
            return outcome("review")
        if busy():
            return outcome("busy")
        ref = "refs/remotes/origin/" + branch
        remaining = deadline - time.monotonic() if deadline else 30
        if remaining < .1:
            return outcome("offline")
        try:
            git(root, exe, "fetch", "--no-tags", "--no-recurse-submodules", "--no-write-fetch-head",
                "--no-auto-maintenance", "origin", "refs/heads/" + branch + ":" + ref, timeout=remaining)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return outcome("offline")
        head = h.revision(root)
        target = run("rev-parse", "--verify", ref + "^{commit}")
        if not head or not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", target):
            return outcome("review")
        ahead, behind = (0, 0) if head == target else map(int, run(
            "rev-list", "--left-right", "--count", head + "..." + target).split())
        dirty = bool(run("status", "--porcelain=v1", "-z", "--untracked-files=normal",
                         "--ignore-submodules=none"))
        meta = {"ileri": ahead, "geri": behind, "yerelDegisiklik": dirty}
        if ahead:
            return outcome("diverged" if behind else "ahead", **meta)
        if not behind:
            return outcome("dirty" if dirty else "current", **meta)
        if dirty:
            return outcome("blocked", **meta)
        if not apply or (deadline and time.monotonic() > deadline - .25):
            return outcome("behind", **meta)
        paths = run("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", head, target).split("\0")
        if any(p.lower().startswith((".claude/", ".codex/", ".gitmodules", ".harness/project.json",
                                      ".gitattributes")) for p in paths):
            return outcome("review", **meta)
        if not valid() or busy() or h.revision(root) != head or run("status", "--porcelain", "-z"):
            return outcome("review", **meta)
        run("merge", "--ff-only", "--no-autostash", "--no-overwrite-ignore", "--no-edit", target)
        if h.revision(root) != target:
            return outcome("failed")
        return outcome("updated", alinan=behind)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return outcome("failed")


def options(q, cmd):
    if cmd == "verify-plan":
        q.add_argument("paths", nargs="*")
        q.add_argument("--publish", action="store_true", help="Yayına gidecek değişiklikler")
        return
    q.add_argument("project", nargs="?")
    if cmd == "sync":
        mode = q.add_mutually_exclusive_group()
        for flag in ("enable", "disable", "apply", "status"):
            mode.add_argument("--" + flag, action="store_true")
        q.add_argument("--confirm", action="store_true")


def run(h, db, row, args):
    root, obj = h.checked(row)
    if args.command == "budget":
        return budget(h, root, obj), 0
    if args.enable or args.disable:
        db.execute("BEGIN IMMEDIATE")
    config = h.automation.settings(db, row)
    if args.enable or args.disable:
        h.require(config, "Önce yerel otomasyonu etkinleştirin.")
        if args.enable:
            h.require(h.automation.status(h, db, row, root)["etkin"], "Olay ayarlarını kontrol edin.")
            try:
                config["sync"] = pin(h, root)
            except (OSError, subprocess.SubprocessError):
                raise ValueError("Git deposu, origin ve takip dalını kontrol edin.") from None
        else:
            config.pop("sync", None)
        config.pop("lastSync", None)
        if args.confirm:
            db.execute("UPDATE automation SET settings=? WHERE project=?", (h.encode(config), row["id"]))
    else:
        h.require(not args.confirm, "--confirm yalnız ayar değişikliğinde kullanılır.")
    binding = (config or {}).get("sync")
    if args.status or args.enable or args.disable:
        return {"etkin": bool(binding), "dal": binding and binding["branch"],
                "origin": binding and binding["origin"], "onizleme": not args.status and not args.confirm,
                "sonKontrol": (config or {}).get("lastSync") if args.status else None}, 0
    h.require(not binding or (config["root"] == str(root) and config["identity"] == h.identity(root)),
              "Git bağlantısı taşınmış. Otomasyonu yeniden kurun.")
    result = inspect(h, root, binding, args.apply)
    if binding:
        db.execute("BEGIN IMMEDIATE")
        fresh = h.automation.settings(db, row)
        if fresh and fresh.get("sync") == binding:
            fresh["lastSync"] = {"zaman": h.automation.now(), **result}
            db.execute("UPDATE automation SET settings=? WHERE project=?", (h.encode(fresh), row["id"]))
    return result, int(result["durum"] in ("offline", "failed", "review", "busy", "diverged", "blocked"))
