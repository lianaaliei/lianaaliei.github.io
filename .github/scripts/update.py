"""Keeps data/projects.json in sync with the GitHub account.

New public repositories are detected, sorted into the right section and given
a picture. Runs daily from .github/workflows/update.yml.
"""
import base64, io, json, os, re, subprocess, sys, urllib.request, datetime

USER = "lianaaliei"
PG = f"https://{USER}.github.io/"
DATA = "data/projects.json"
TOKEN = os.environ.get("GH_TOKEN", "")
SYSTEM_LANGS = {"Rust", "C", "C++", "Go", "Zig", "Haskell", "Java", "C#", "Kotlin", "Swift", "WGSL", "Assembly"}
IMG_EXT = (".png", ".gif", ".jpg", ".jpeg", ".webp")
BAD_WORDS = re.compile(r"\b(AI|A\.I\.)\b")


def api(path):
    req = urllib.request.Request("https://api.github.com" + path, headers={"Accept": "application/vnd.github+json", **({"Authorization": "Bearer " + TOKEN} if TOKEN else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def raw(repo, branch, path):
    url = f"https://raw.githubusercontent.com/{USER}/{repo}/{branch}/{urllib.request.quote(path)}"
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def title_of(name):
    t = re.sub(r"[-_]+", " ", name).strip()
    return t.title() if name.isupper() else t


def clean(text, limit=150):
    text = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", text or "")
    text = re.sub(r"<[^>]+>|!\[[^\]]*\]\([^)]*\)|\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = text.replace("**", "").replace("`", "").replace(" — ", ", ").replace("—", ", ")
    text = BAD_WORDS.sub("smart", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return text


def readme_blurb(repo, branch, files):
    for f in files:
        if re.fullmatch(r"(?i)readme(\.md)?|[\w-]*_readme\.md", f):
            try:
                txt = raw(repo, branch, f).decode("utf-8", "ignore")
            except Exception:
                continue
            for line in txt.splitlines():
                s = line.strip()
                if s and not s.startswith(("#", "<", "!", "|", "```", "-", "*", ">")) and len(s) > 30:
                    return clean(s)
    return ""


def shoot(url, out):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        pg.goto(url, timeout=60000, wait_until="domcontentloaded")
        pg.wait_for_timeout(12000)
        pg.screenshot(path="/tmp/shot.png")
        b.close()
    from PIL import Image
    Image.open("/tmp/shot.png").convert("RGB").resize((1000, 625)).save(out, "WEBP", quality=78)


def thumb(data, out):
    from PIL import Image, ImageSequence
    im = Image.open(io.BytesIO(data))
    frames = [f.copy() for f in ImageSequence.Iterator(im)]
    fr = frames[len(frames) * 2 // 3] if len(frames) > 1 else frames[0]
    fr = fr.convert("RGB")
    fr.thumbnail((900, 900))
    fr.save(out, "WEBP", quality=80)


def main():
    refresh = "--refresh" in sys.argv or datetime.date.today().weekday() == 0
    d = json.load(open(DATA))
    known = set(d.get("exclude", []))
    for sec in ("labs", "systems", "sims", "games"):
        known |= {x["repo"] for x in d[sec]}
    repos = api(f"/users/{USER}/repos?per_page=100&type=owner")
    repos = [r for r in repos if not r["fork"] and not r["archived"] and not r["private"]]
    by = {r["name"]: r for r in repos}
    changed = False

    # drop entries whose repository was deleted or made private
    for sec in ("labs", "systems", "sims", "games"):
        keep = [x for x in d[sec] if x["repo"] in by]
        if len(keep) != len(d[sec]):
            d[sec] = keep; changed = True

    for r in sorted(repos, key=lambda r: r["created_at"]):
        name = r["name"]
        if name in known:
            continue
        br = r["default_branch"]
        try:
            files = [t["path"] for t in api(f"/repos/{USER}/{name}/git/trees/{br}?recursive=1")["tree"] if t["type"] == "blob"]
        except Exception:
            continue
        if not files:
            continue
        root = [f for f in files if "/" not in f]
        lang = r["language"] or "Code"
        desc = clean(r["description"] or "") or readme_blurb(name, br, root) or f"{title_of(name)}, a new {lang} project."
        tag = (r["topics"][0].replace("-", " ").title() if r["topics"] else lang)
        htmls = [f for f in root if f.lower().endswith(".html")]
        imgs = [f for f in files if f.lower().endswith(IMG_EXT) and not re.search(r"(?i)icon|logo|favicon|avatar|node_modules", f)]
        item = {"repo": name, "title": title_of(name), "new": True}
        try:
            if "index.html" in [h.lower() for h in htmls] and r["has_pages"]:
                os.makedirs("shots", exist_ok=True)
                shoot(PG + name + "/", f"shots/{name}.webp")
                item.update(tag=tag, desc=desc, img=f"shots/{name}.webp")
                d["labs"].insert(0, item)
            elif htmls and (lang in ("HTML", "JavaScript", "CSS") or not imgs):
                item.update(desc=desc, file=htmls[0] if r["has_pages"] else None)
                if not item["file"]:
                    item.pop("file")
                d["games"].insert(0, item)
            elif imgs and lang not in SYSTEM_LANGS:
                os.makedirs("img", exist_ok=True)
                pick = sorted(imgs, key=lambda f: (not f.lower().endswith(".gif"), "/" in f))[0]
                slug = re.sub(r"[^a-z0-9]+", "-", name.lower())
                thumb(raw(name, br, pick), f"img/{slug}.webp")
                item.update(lang=lang, desc=desc, img=f"img/{slug}.webp")
                d["sims"].insert(0, item)
            else:
                item.update(lang=lang, desc=desc)
                d["systems"].insert(0, item)
            changed = True
            print("added", name)
        except Exception as e:
            print("skip", name, e)

    if refresh:
        for x in d["labs"]:
            try:
                shoot(x.get("url") or PG + x["repo"] + "/", x["img"]); changed = True
            except Exception as e:
                print("refresh failed", x["repo"], e)

    langs = {r["language"] for r in repos if r["language"] and r["language"] not in ("HTML", "CSS")}
    stats = {"repos": len(repos), "live": len(d["labs"]) + sum(1 for g in d["games"] if g.get("file")), "langs": len(langs)}
    if stats != d.get("stats"):
        d["stats"] = stats; changed = True
    if changed:
        json.dump(d, open(DATA, "w"), indent=1, ensure_ascii=False)
    print("changed" if changed else "no changes")


if __name__ == "__main__":
    main()
