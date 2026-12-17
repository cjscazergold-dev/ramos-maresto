#!/usr/bin/env python3
"""AbRam Cinema Claude-suz versiyası (GitHub Pages, TV brauzerləri).
İstifadə: python3 build_tv.py OUT_DIR ESBUILD_BIN [state.json]"""
import json, os, re, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
out, esb = sys.argv[1], sys.argv[2]
state = sys.argv[3] if len(sys.argv) > 3 else None
html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()


def tr(m):
    r = subprocess.run([esb, "--target=chrome61", "--loader=js"], input=m.group(2).encode(), capture_output=True, check=True)
    return m.group(1) + r.stdout.decode() + "</script>"


html = re.sub(r'(<script(?: type="module")?>)(.*?)</script>', tr, html, flags=re.S)


def inset(m):
    v = m.group(1).split()
    t, r, b, l = {1: lambda: v * 4, 2: lambda: [v[0], v[1], v[0], v[1]], 3: lambda: [v[0], v[1], v[2], v[1]]}.get(len(v), lambda: v[:4])()
    return f"top:{t};right:{r};bottom:{b};left:{l}"


html = re.sub(r"(?<![\w-])inset:([^;}]+)", inset, html)
html = html.replace("</style>", "@supports not (aspect-ratio:1){.cd .im,.hero .pst,.dtop .pst,.askp,.ri .mini{height:0;padding-top:150%}.cd .im>img,.hero .pst img,.dtop .pst img{position:absolute;top:0;left:0}.vwrap{height:0;padding-top:56.25%}.vwrap video{position:absolute;top:0;left:0}}\n</style>", 1)
html = html.replace("<head>", "<head>\n<script>window.TVBUILD=1</script>", 1)
if os.path.exists(out):
    for f in os.listdir(out):
        if f in ("index.html", "data"):
            p = os.path.join(out, f)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
os.makedirs(os.path.join(out, "data", "posters"), exist_ok=True)
open(os.path.join(out, "index.html"), "w", encoding="utf-8").write(html)
for f in ["films.json", "upcoming.json"]:
    shutil.copy(os.path.join(ROOT, "data", f), os.path.join(out, "data", f))
for f in os.listdir(os.path.join(ROOT, "data", "posters")):
    shutil.copy(os.path.join(ROOT, "data", "posters", f), os.path.join(out, "data", "posters", f))
st = json.load(open(state)) if state else {"state": {}, "added": {}}
json.dump(st, open(os.path.join(out, "data", "state.json"), "w"), ensure_ascii=False)
open(os.path.join(out, ".nojekyll"), "w").close()
print("hazır:", out)
