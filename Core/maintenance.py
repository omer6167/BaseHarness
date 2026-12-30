"""Read-only discovery, conservative Markdown migration and local skill comparison."""
import base64
import hashlib
import json
import os
from pathlib import Path
import posixpath as pp
import re
import sqlite3
import stat
from urllib.parse import quote, unquote
import uuid

META = ".harness/project.json"
ENTRIES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "README.md")
IGNORE = {".git", ".hg", ".svn", "node_modules", "dist", "build", "coverage", "vendor",
          "venv", ".venv", "__pycache__", ".next", ".nuxt", ".cache", "target", ".gradle"}
CODE = set(".bat .cmd .ps1 .psm1 .sh .bash .zsh .py .js .jsx .ts .tsx .cjs .mjs .cs .go .rs .java "
           ".json .yaml .yml .toml .ini .xml .html .php .rb .mdx .txt .vue .svelte .config .props".split())
LINK = re.compile(r'(?P<lead>\]\([ \t]*|^[ \t]{0,3}\[[^\]\r\n]+\]:[ \t]*)(?P<url><[^>\r\n]+>|[^\s()<>]+)(?=[ \t)]|$|\r)', re.M)
LIMIT = 2_000_000


def digest(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def redirected(path):
    return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)


def walk(root, skills=False):
    def fail(error):
        raise error
    for directory, dirs, files in os.walk(root, onerror=fail):
        parent = Path(directory)
        rel = parent.relative_to(root).as_posix()
        for d in list(dirs):
            child = parent / d
            if d in ({"__pycache__", ".git"} if skills else IGNORE) or (
                    not skills and rel == ".harness" and d not in ("project", "architecture")) or (
                    not skills and rel == ".harness/project" and d == "history"):
                dirs.remove(d)
            elif redirected(child):
                raise ValueError("Yönlendirilmiş klasör incelenemedi: " + child.relative_to(root).as_posix())
            elif not skills and ((child / ".git").exists() or (child / META).exists()):
                raise ValueError("İç içe proje bulundu: " + child.relative_to(root).as_posix())
        for name in sorted(files):
            file = parent / name
            if not skills and file.suffix.lower() not in CODE | {".md", ".markdown"} and (
                    name.lower() not in {"makefile", "dockerfile", "justfile", ".gitignore", ".gitattributes"}):
                continue
            if file == root / META:
                continue
            relative = file.relative_to(root).as_posix()
            if redirected(file) or not file.is_file():
                raise ValueError("Özel veya yönlendirilmiş dosya: " + relative)
            yield relative, file


def bundle(folder, *, compare=False):
    if not folder.exists():
        return {}, None
    if not folder.is_dir() or redirected(folder):
        raise ValueError("Skill klasörü yönlendirilmiş veya geçersiz.")
    files = {}
    for rel, path in walk(folder, skills=True):
        size = path.stat().st_size
        if size <= LIMIT:
            files[rel] = digest(path.read_bytes())
            continue
        # Large supporting archives are compared as opaque bytes, never extracted or installed.
        if not compare or path.suffix.lower() != ".zip":
            raise ValueError("Skill dosyası 2 MB sınırını aşıyor.")
        if size > 32_000_000:
            raise ValueError("Karşılaştırma için ZIP dosyası 32 MB sınırını aşıyor.")
        checksum = hashlib.sha256()
        with path.open("rb") as stream:
            remaining = size
            while remaining:
                block = stream.read(min(262144, remaining))
                if not block:
                    raise ValueError("Karşılaştırma sırasında dosya değişti.")
                checksum.update(block)
                remaining -= len(block)
            if stream.read(1):
                raise ValueError("Karşılaştırma sırasında dosya değişti.")
        files[rel] = checksum.hexdigest()
    mark = digest(json.dumps(files, sort_keys=True).encode())[:12]
    return files, mark


def skills(h, args):
    user = Path.home()
    locations = {"Codex": Path(args.codex).expanduser() if args.codex else user / ".agents/skills",
                 "Claude": Path(args.claude).expanduser() if args.claude else user / ".claude/skills"}
    private = Path(os.getenv("CODEX_HOME", str(user / ".codex"))) / "skills"
    items = []
    center = h.ROOT / "skills"
    names = ["harness-project", "harness-security"]
    if args.personal:
        import personal
        root = personal.location(h)
        personal.identity(h, root)
        center = h.local_path(root, "Skills")
        names = []
        for entry in sorted(center.iterdir()) if center.exists() else []:
            if entry.name.startswith(".") or not entry.is_dir():
                continue
            h.require(not redirected(entry) and re.fullmatch(r"[A-Za-z0-9_-]+", entry.name),
                      "Geçersiz kişisel beceri dizini.")
            names.append(entry.name)
    for name in names:
        source, version = bundle(center / name, compare=True)
        h.require("SKILL.md" in source, "Merkezde Skill eksik: " + name)
        roots = dict(locations)
        if not args.codex and (private / name).exists() and private.resolve() != locations["Codex"].resolve():
            roots["Codex (özel)"] = private
        for agent, path in roots.items():
            item = {"ajan": agent, "skill": name, "merkez": version}
            try:
                installed, mark = bundle(path / name, compare=True)
                item.update(yuklu=mark, durum="Eksik" if not mark else "Aynı" if source == installed else "Farklı",
                            eksik=sorted(source.keys() - installed.keys()),
                            fazla=sorted(installed.keys() - source.keys()),
                            degisen=sorted(k for k in source.keys() & installed.keys() if source[k] != installed[k]))
            except (OSError, ValueError):
                item.update(durum="Okunamadı", yuklu=None)
            items.append(item)
    return {"surum": h.VERSION, "karsilastirma": items}, int(any(i["durum"] != "Aynı" for i in items))


def layout(h, root, obj, keep):
    mapped = obj["documents"]
    plan = dict(mapped)
    issues, moves, found, missing = [], {}, {}, []
    for key, name in h.DOCUMENTS.items():
        paths = [prefix + name for prefix in ("", "docs/", ".harness/project/", ".harness/architecture/")]
        current = mapped.get(key)
        if current:
            paths.insert(0, current)
        candidates = {}
        for rel in paths:
            path = h.local_path(root, rel)
            if path.is_file():
                candidates.setdefault(path, rel)
        found[key] = list(candidates.values())
        if not current:
            missing.append(key)
        if len(candidates) > 1:
            issues.append(name + " birden fazla konumda. Tek kaynak seçin.")
            continue
        if current and not h.local_path(root, current).is_file():
            issues.append("Kayıtlı belge bulunamadı: " + current)
            continue
        if not candidates:
            continue
        rel = found[key][0]
        plan[key] = rel
        if not keep and key != "kurallar" and rel in (name, "docs/" + name):
            dest = (".harness/architecture/" if key == "mimari" else ".harness/project/") + name
            if h.local_path(root, dest).exists():
                issues.append("Hedef dolu: " + dest)
            else:
                moves[rel] = plan[key] = dest
    if len({h.local_path(root, r) for r in plan.values()}) != len(plan):
        issues.append("Birden çok belge aynı yola bağlı.")
    info = {"proje": obj["name"], "kayitliBelgeler": mapped, "adaylar": found, "eslenmemis": missing,
            "girisler": [p for p in ENTRIES if h.local_path(root, p).is_file()],
            "hedef": plan, "tasima": moves, "engeller": issues, "baglantiSayisi": 0}
    return info


def rewrite(h, root, src, text, info):
    moves, issues = info["tasima"], info["engeller"]
    dst = moves.get(src, src)
    names = {pp.basename(k).lower() for k in moves}

    def link(m):
        token = m["url"]
        angled = token.startswith("<")
        url = token[1:-1] if angled else token
        if url.startswith(("#", "?", "//")) or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url):
            return m[0]
        bare = re.split("[?#]", url, maxsplit=1)[0]
        raw = unquote(bare).replace("\\", "/")
        absolute = raw.startswith("/")
        local = pp.normpath(raw.lstrip("/") if absolute else pp.join(pp.dirname(src), raw))
        if local == ".." or local.startswith("../"):
            if src != dst:
                issues.append(src + " proje dışına bağlantı içeriyor.")
            return m[0]
        if src == dst and local not in moves:
            if pp.basename(local).lower() in names and local.lower() in (k.lower() for k in moves):
                issues.append(src + " yolun harf büyüklüğünü kontrol edin.")
            return m[0]
        if local != "." and not h.local_path(root, local).exists():
            issues.append(src + " içinde eksik bağlantı: " + local)
            return m[0]
        final = moves.get(local, local)
        new = "/" + final if absolute else pp.relpath(final, pp.dirname(dst) or ".")
        if bare.endswith("/") and not new.endswith("/"):
            new += "/"
        encoded = quote(new, safe="/-._~") + url[len(bare):]
        info["baglantiSayisi"] += 1
        return m["lead"] + ("<" + encoded + ">" if angled else encoded)

    # Leave ambiguous syntax to the author instead of silently breaking paths.
    if src != dst and re.search(r'\]\([ \t]*(?!<)[^)\r\n]*\(|\b(?:src|href)\s*=|\[\[', text, re.I):
        issues.append(src + " karmaşık bağlantı içeriyor. Elle kontrol edin.")
    pieces = []
    cursor = 0
    def literal(chunk, label=False):
        def replace(m):
            value = m[1]
            key = value.removeprefix("./")
            if key in moves:
                return chr(96) + moves[key] + chr(96)
            if src in moves and key in {pp.basename(k) for k in moves} and pp.join(pp.dirname(src), key) in moves:
                return chr(96) + moves[pp.join(pp.dirname(src), key)] + chr(96)
            return m[0]
        result = re.sub(r'\x60([^\x60\r\n]+)\x60', replace, chunk)
        for old, target in moves.items():
            without_new = result.replace(target, "")
            if label:
                without_new = re.sub(r"\[[^\[\]\r\n]*$", "", without_new)
            if re.search(r"(?<![\w.-])" + re.escape(pp.basename(old)) + r"(?![\w.-])", without_new, re.I):
                issues.append(src + " içinde elle kontrol gereken atıf: " + pp.basename(old))
        return result
    for match in LINK.finditer(text):
        pieces.extend((literal(text[cursor:match.start()], match["lead"].startswith("]")), link(match)))
        cursor = match.end()
    pieces.append(literal(text[cursor:]))
    return "".join(pieces)


def plan(h, root, obj, keep, existing):
    info = layout(h, root, obj, keep)
    moves, issues = info["tasima"], info["engeller"]
    before, after = {}, {}
    if moves and not issues:
        needles = [pp.basename(k).lower() for k in moves]
        try:
            for rel, file in walk(root):
                if file.stat().st_size > LIMIT:
                    issues.append("2 MB üzerinde, elle inceleyin: " + rel)
                    continue
                raw = file.read_bytes()
                try:
                    text = raw.decode("utf-8")
                    if "\0" in text:
                        raise UnicodeError()
                except UnicodeError:
                    issues.append("UTF-8 olarak incelenemedi: " + rel)
                    continue
                if rel not in moves and not any(k in unquote(text).lower() for k in needles):
                    continue
                if file.suffix.lower() not in (".md", ".markdown"):
                    issues.append("Betik veya ayar dosyasında atıf: " + rel)
                    continue
                updated = rewrite(h, root, rel, text, info).encode("utf-8")
                if rel in moves or updated != raw:
                    before[rel] = raw
                    if rel in moves:
                        before[moves[rel]] = None
                        after[rel] = None
                    after[moves.get(rel, rel)] = updated
        except (OSError, ValueError) as error:
            issues.append(str(error) if isinstance(error, ValueError) else "Proje taraması tamamlanamadı.")
        if not issues and not moves.keys() <= before.keys():
            issues.append("Kaynak belge taramada bulunamadı.")
    if existing and obj["documents"] != info["hedef"]:
        before[META] = h.local_path(root, META).read_bytes()
        after[META] = h.encode(dict(obj, documents=info["hedef"])).encode()
    for rel in after:
        path = h.local_path(root, rel)
        if path.exists() and (path.stat().st_nlink > 1 or not path.stat().st_mode & stat.S_IWUSR):
            issues.append("Salt okunur veya birden çok bağlantısı var: " + rel)
    info["engeller"] = sorted(set(issues))
    info["degisecek"] = sorted(after)
    info["tanimVar"] = existing
    return info, before, after


def current(h, root, rel):
    path = h.local_path(root, rel)
    if not path.exists():
        return None
    h.require(path.is_file() and path.stat().st_size <= LIMIT and path.stat().st_nlink == 1,
              "Dosya türü, bağlantısı veya boyutu değişmiş: " + rel)
    return path.read_bytes()


def put(h, root, rel, old, new, mode):
    target = h.local_path(root, rel)
    h.require(current(h, root, rel) == old, "Dosya işlem sırasında değişmiş: " + rel)
    if new is None:
        target.unlink()
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(".harness-" + uuid.uuid4().hex + ".tmp")
    out = tmp.open("xb")
    try:
        with out:
            out.write(new)
            out.flush()
            os.fsync(out.fileno())
        tmp.chmod(mode)
        h.require(current(h, root, rel) == old, "Dosya işlem sırasında değişmiş: " + rel)
        if old is None:
            # Exclusive creation prevents overwriting a destination added after preview.
            os.link(tmp, target)
        else:
            tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)


def write_set(h, root, before, after, modes):
    for rel in before:
        h.require(current(h, root, rel) == before[rel], "Önizlemeden sonra değişiklik var: " + rel)
    written = []
    try:
        order = sorted(after, key=lambda k: (k == META, after[k] is None, before[k] is not None))
        for rel in order:
            if before[rel] != after[rel]:
                put(h, root, rel, before[rel], after[rel], modes[rel])
                written.append(rel)
        for rel in after:
            h.require(current(h, root, rel) == after[rel], "Yazma doğrulanamadı: " + rel)
        h.manifest(root)
    except BaseException:
        for rel in reversed(written):
            put(h, root, rel, after[rel], before[rel], modes[rel])
        raise


def apply(h, root, info, before, after, folder):
    if not after:
        info["islem"] = "Değişiklik gerekmiyor"
        return
    h.require(all(data is None or len(data) <= LIMIT for data in after.values()), "Sonuç 2 MB sınırını aşıyor.")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    modes = {k: stat.S_IMODE(h.local_path(root, k).stat().st_mode) & 0o777
             for k in before if before[k] is not None}
    for old, new in info["tasima"].items():
        modes[new] = modes[old]
    made = sorted({d.relative_to(root).as_posix() for k in after for d in (root/k).parents
                   if d.is_relative_to(root) and not d.exists()})
    record = {"identity": h.identity(root), "modes": modes, "dirs": made,
              "before": {k: None if v is None else base64.b64encode(v).decode() for k, v in before.items()},
              "after": {k: digest(v) for k, v in after.items()}}
    from datetime import datetime, timezone
    name = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f") + "-" + uuid.uuid4().hex
    pending = folder / (name + ".pending")
    stage = folder / (name + ".tmp")
    h.create(stage, h.encode(record))
    stage.replace(pending)
    try:
        write_set(h, root, before, after, modes)
    except (OSError, ValueError):
        if all(current(h, root, k) == v for k, v in before.items()):
            pending.unlink()
            clean_dirs(h, root, made)
        raise
    pending.replace(folder / (name + ".json"))
    info.update(islem="Uygulandı", yedek=name)


def clean_dirs(h, root, made):
    for rel in sorted(made, key=len, reverse=True):
        if rel in (".harness/project", ".harness/architecture"):
            try:
                h.local_path(root, rel).rmdir()
            except OSError:
                pass  # Preserve unrelated files added to the directory.


def undo(h, root, folder, confirm):
    records = sorted(p for p in folder.glob("*") if p.suffix in (".pending", ".json"))
    h.require(records, "Bu proje için geri alınabilecek işlem yok.")
    file = records[-1]
    h.require(not redirected(file) and file.is_file(), "Yedek geçersiz.")
    record = json.loads(file.read_text(encoding="utf8"))
    try:
        h.require(record["identity"] == h.identity(root), "Yedek farklı bir klasöre ait.")
        before = {k: None if v is None else base64.b64decode(v, validate=True)
                  for k, v in record["before"].items()}
        h.require(before.keys() == record["after"].keys() == record["modes"].keys() and META in before,
                  "Yedek dosya listesi geçersiz.")
        h.require(all(k == META or k.lower().endswith((".md", ".markdown")) for k in before),
                  "Beklenmeyen dosya türü.")
        now = {k: current(h, root, k) for k in before}
        conflicts = [k for k, v in now.items() if digest(v) != record["after"][k]
                     and not (file.suffix == ".pending" and v == before[k])]
        info = {"islem": "Geri alma önizlemesi", "yedek": file.stem, "degisecek": sorted(before),
                "engeller": ["Sonradan değişti: " + k for k in conflicts]}
        if confirm and not conflicts:
            write_set(h, root, now, before, record["modes"])
            clean_dirs(h, root, record["dirs"])
            file.replace(file.with_suffix(".undone"))
            info["islem"] = "Geri alındı"
        return info, int(bool(conflicts))
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("Yerel yedek geçersiz.") from error


def documents(h, args):
    h.require(not args.confirm or args.apply or args.undo, "--confirm ile --apply veya --undo kullanın.")
    h.require(not args.keep or not args.undo, "--keep ve --undo birlikte kullanılamaz.")
    h.require(not args.apply or args.confirm, "Önizlemeyi inceleyip --apply --confirm kullanın.")
    root = h.project_root(args.path)
    exists = h.local_path(root, META).is_file()
    if not (args.apply or args.undo):
        obj = h.manifest(root) if exists else {"name": root.name, "documents": {}}
        info, _, _ = plan(h, root, obj, args.keep, exists)
        info["islem"] = "Yerinde eşleme önizlemesi" if args.keep else "Taşıma önizlemesi"
        return info, int(bool(info["engeller"]))
    h.require(exists, "Önce harness import ile projeyi kaydedin.")
    registry = h.local_path(h.home(), "registry.sqlite3")
    h.require(registry.is_file(), "Yerel kayıt bulunamadı. Önce harness import kullanın.")
    db = sqlite3.connect(registry.as_uri() + ("?mode=rw" if args.confirm else "?mode=ro"), uri=True)
    db.row_factory = sqlite3.Row
    try:
        if args.confirm:
            db.execute("BEGIN IMMEDIATE")
        row = next((r for r in db.execute("SELECT * FROM projects") if Path(r["root"]) == root), None)
        h.require(row and "identity" in row.keys(), "Kayıtlı ve doğrulanmış bir proje gerekli.")
        _, obj = h.checked(row)
        folder = h.local_path(h.home(), "changes/" + obj["id"])
        if args.undo:
            return undo(h, root, folder, args.confirm)
        h.require(not any(folder.glob("*.pending")), "Yarım işlem var. Önce docs --undo ile kontrol edin.")
        info, before, after = plan(h, root, obj, args.keep, True)
        if info["engeller"]:
            info["islem"] = "Uygulanmadı"
            return info, 1
        apply(h, root, info, before, after, folder)
        return info, 0
    finally:
        db.close()


def run(h, args):
    return skills(h, args) if args.command == "skills" else documents(h, args)


def show(data):
    if "karsilastirma" in data:
        if not data["karsilastirma"]:
            print("Karşılaştırılacak kişisel beceri yok.")
        for row in data["karsilastirma"]:
            print(f"{row['ajan']} · {row['skill']} · {row['durum']} · {row['merkez']} / {row['yuklu'] or '—'}")
            for k in ("eksik", "fazla", "degisen"):
                for file in row.get(k, []):
                    print(f"  {k} · {file}")
        return
    print(data.get("proje", "Belgeler"), "·", data["islem"])
    if data.get("tanimVar") is False:
        print("  Proje tanımı yok. Uygulamadan önce harness import kullanın.")
    for key, paths in data.get("adaylar", {}).items():
        target = data["hedef"].get(key)
        label = " → " + target if target and target not in paths else ""
        print(f"  {key} · {', '.join(paths) or 'bulunamadı'}{label}")
    for key, label in (("eslenmemis", "Eşlenmemiş"), ("girisler", "Giriş"), ("degisecek", "İşlem kapsamı")):
        if data.get(key):
            print("  " + label + " · " + ", ".join(data[key]))
    for issue in data["engeller"]:
        print("  !", issue)
