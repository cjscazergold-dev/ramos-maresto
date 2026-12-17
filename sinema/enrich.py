#!/usr/bin/env python3
"""Abram Sinema: titles.txt -> data/films.json + data/posters/NN.json

Hər başlığı IMDb axtarışı ilə tapır, Cinemeta-dan reytinq/janr/təsvir/treyler,
JustWatch-dan (Türkiyə) harada izləmək olar məlumatını götürür, posteri
kiçik webp-yə çevirib data URI kimi saxlayır. GitHub Actions-da işləyir.
"""
import base64, difflib, io, json, os, re, sys, time, unicodedata, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.8"}
CHUNK = 50


def get(url, data=None, headers=None, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read()
        except Exception as e:  # noqa
            err = e
            time.sleep(2 * (i + 1))
    print("  !", url[:90], err, file=sys.stderr)
    return None


def jget(url, **kw):
    b = get(url, **kw)
    try:
        return json.loads(b) if b else None
    except Exception:
        return None


def norm(s):
    s = unicodedata.normalize("NFKD", (s or "").lower().replace("ı", "i"))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def parse():
    out = []
    for line in open(os.path.join(ROOT, "titles.txt"), encoding="utf-8"):
        line = line.rstrip("\n")
        if not line.strip() or line.startswith("#"):
            continue
        q, y, k, reg, fl, note, tt = (line.split("|") + [""] * 7)[:7]
        out.append({"q": q.strip(), "y": int(y) if y.strip() else None, "k": k.strip() or "m",
                    "reg": reg.strip(), "fl": fl.strip(), "note": note.strip(),
                    "tt": tt.strip() if re.fullmatch(r"tt\d+", tt.strip()) else ""})
    return out


SERIES_Q = {"tvSeries", "tvMiniSeries"}
FILM_Q = {"movie", "tvMovie", "video"}


def score(item, e):
    t = norm(item.get("l"))
    q = norm(e["q"])
    if not t:
        return -9
    s = 3 if t == q else 2 if (q in t or t in q) else difflib.SequenceMatcher(None, t, q).ratio() * 2 - 0.4
    y = item.get("y")
    if e["y"] and y:
        d = abs(int(y) - e["y"])
        s += 2 if d == 0 else 1 if d == 1 else -2
    qid = item.get("qid", "")
    if (e["k"] == "s" and qid in SERIES_Q) or (e["k"] == "m" and qid in FILM_Q):
        s += 1
    elif qid not in SERIES_Q | FILM_Q:
        s -= 3
    return s + min(item.get("rank", 99999), 99999) * -0.000002


def imdb_search(e):
    if e.get("tt"):
        r = jget(f"https://v3.sg.media-imdb.com/suggestion/t/{e['tt']}.json")
        for it in (r or {}).get("d", []):
            if it.get("id") == e["tt"]:
                return it
        return {"id": e["tt"], "l": e["q"], "y": e["y"], "qid": "tvSeries" if e["k"] == "s" else "movie"}
    best = None
    for q in [e["q"], f'{e["q"]} {e["y"]}' if e["y"] else None]:
        if not q:
            continue
        r = jget("https://v3.sg.media-imdb.com/suggestion/x/" + urllib.parse.quote(q.lower()) + ".json")
        for it in (r or {}).get("d", []):
            if not str(it.get("id", "")).startswith("tt"):
                continue
            sc = score(it, e)
            if not best or sc > best[0]:
                best = (sc, it)
        if best and best[0] >= 4:
            break
        time.sleep(0.3)
    if best and best[0] >= 2.2:
        return best[1]
    return None


def cinemeta(tt, kind):
    for t in (["series", "movie"] if kind == "s" else ["movie", "series"]):
        r = jget(f"https://v3-cinemeta.strem.io/meta/{t}/{tt}.json")
        m = (r or {}).get("meta")
        if m and m.get("name"):
            m["_type"] = t
            return m
    return None


JW_Q = """query S($country: Country!, $language: Language!, $first: Int!, $filter: TitleFilter) {
 popularTitles(country: $country, first: $first, filter: $filter) { edges { node {
  ... on MovieOrShow { content(country: $country, language: $language) { title originalReleaseYear externalIds { imdbId } }
   offers(country: $country, platform: WEB) { monetizationType standardWebURL package { clearName technicalName } } } } } } }"""


def justwatch(title, tt):
    body = json.dumps({"query": JW_Q, "variables": {"country": "TR", "language": "tr", "first": 5,
                                                   "filter": {"searchQuery": title}}}).encode()
    r = jget("https://apis.justwatch.com/graphql", data=body, headers={"Content-Type": "application/json"}, tries=2)
    try:
        for ed in r["data"]["popularTitles"]["edges"]:
            n = ed["node"]
            if (n.get("content") or {}).get("externalIds", {}).get("imdbId") != tt:
                continue
            seen, offers = set(), []
            for o in n.get("offers") or []:
                name = o["package"]["clearName"]
                if name in seen or o["monetizationType"] not in ("FLATRATE", "FREE", "ADS", "RENT", "BUY"):
                    continue
                seen.add(name)
                offers.append({"n": name, "t": o["monetizationType"].lower(), "u": o["standardWebURL"]})
            return offers
    except Exception:
        pass
    return None


def poster(url):
    if not url:
        return None
    if "._V1_" in url:
        url = url.split("._V1_")[0] + "._V1_QL75_UX320_.jpg"
    b = get(url)
    if not b:
        return None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(b)).convert("RGB")
        im.thumbnail((240, 360))
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=58, method=6)
        return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception as ex:
        print("  ! poster", ex, file=sys.stderr)
        return None


def main():
    entries = parse()
    os.makedirs(os.path.join(DATA, "posters"), exist_ok=True)
    cache_p = os.path.join(DATA, "cache.json")
    cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    old_posters = {}
    pdir = os.path.join(DATA, "posters")
    for f in sorted(os.listdir(pdir)):
        if re.fullmatch(r"\d+\.json", f):
            old_posters.update(json.load(open(os.path.join(pdir, f))))
    films, posters, seen = [], {}, {}
    refresh = os.environ.get("REFRESH") == "1"
    for i, e in enumerate(entries):
        key = f'{e["q"]}|{e["y"]}|{e["k"]}' + (f'|{e["tt"]}' if e["tt"] else "") + ("|x" if "x" in e["fl"] else "")
        c = None if refresh else cache.get(key)
        if c is None:
            print(f"[{i+1}/{len(entries)}] {e['q']}", flush=True)
            it = None if "x" in e["fl"] else imdb_search(e)
            c = {"imdb": None}
            if it:
                tt = it["id"]
                m = cinemeta(tt, e["k"]) or {}
                trailer = None
                for t in (m.get("trailers") or []):
                    if t.get("source"):
                        trailer = t["source"]; break
                c = {"imdb": tt, "title": m.get("name") or it.get("l"),
                     "year": it.get("y") or m.get("year"), "years": it.get("yr") or m.get("releaseInfo"),
                     "kind": "s" if (it.get("qid") in SERIES_Q or m.get("_type") == "series") else "m",
                     "rating": m.get("imdbRating"), "genres": m.get("genres") or m.get("genre") or [],
                     "plot": m.get("description"), "runtime": m.get("runtime"),
                     "cast": (m.get("cast") or [])[:4] or [x.strip() for x in (it.get("s") or "").split(",") if x.strip()][:4],
                     "director": (m.get("director") or [])[:2], "country": m.get("country"),
                     "trailer": trailer, "img": (it.get("i") or {}).get("imageUrl") or m.get("poster")}
                c["where"] = justwatch(c["title"], tt)
            cache[key] = c
            time.sleep(0.4)
        tt = c.get("imdb")
        if tt and tt in seen:  # eyni film ikinci dəfə yazılıbsa qeydləri birləşdir
            f = films[seen[tt]]
            f["note"] = "; ".join(x for x in [f["note"], e["note"]] if x)
            f["urgent"] = f["urgent"] or "u" in e["fl"]
            continue
        fid = tt or "x" + re.sub(r"[^a-z0-9]", "", norm(e["q"]))[:20]
        f = {"id": fid, "q": e["q"], "reg": e["reg"], "urgent": "u" in e["fl"], "guess": "g" in e["fl"],
             "note": e["note"], "found": bool(tt), **{k: v for k, v in c.items() if k not in ("img",)}}
        if not tt:
            f.update(title=e["q"], year=e["y"], kind=e["k"])
        else:
            p = old_posters.get(fid) if not refresh else None
            p = p or poster(c.get("img"))
            if p:
                posters[fid] = p
                f["poster"] = True
        seen[fid] = len(films)
        films.append(f)
    json.dump(cache, open(cache_p, "w"), ensure_ascii=False, indent=0)
    for fn in os.listdir(pdir):
        if re.fullmatch(r"\d+\.json", fn):
            os.remove(os.path.join(pdir, fn))
    ids = [f["id"] for f in films if f["id"] in posters]
    for n in range(0, len(ids), CHUNK):
        part = {k: posters[k] for k in ids[n:n + CHUNK]}
        json.dump(part, open(os.path.join(pdir, f"{n // CHUNK:02d}.json"), "w"), separators=(",", ":"))
    for f in films:
        if f.get("poster"):
            f["pc"] = ids.index(f["id"]) // CHUNK
    meta = {"updated": time.strftime("%Y-%m-%d"), "chunks": (len(ids) + CHUNK - 1) // CHUNK, "films": films}
    json.dump(meta, open(os.path.join(DATA, "films.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    print(f"OK: {len(films)} başlıq, {sum(f['found'] for f in films)} tapıldı, {len(posters)} poster,"
          f" {sum(1 for f in films if f.get('where'))} JustWatch")


if __name__ == "__main__":
    main()
