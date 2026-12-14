#!/usr/bin/env python3
"""
Ramo's Maresto: Bakı restoranları (Wolt-un açıq məlumatı) -> data/

  data/restaurants.json   bütün restoranlar: ad, ünvan, koordinat, reytinq, teqlər,
                          nömrə, sayt, iş saatları, loqo açarı, menyu faylı
  data/menus/NN.json      menyular (ad, qiymət, köhnə qiymət), 32 fayla bölünüb
  data/logos/NN.json      loqolar (48px WebP, data: URI), 24 fayla bölünüb

Siyahı və reytinqlər hər gün yenilənir. Nömrə/saat/menyu hər restoran üçün
7 gündən bir yenilənir (yeni restoranlar dərhal).
"""
import base64, io, json, os, re, sys, time, zlib, datetime, pathlib, urllib.request, urllib.parse, urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
D = ROOT / "data"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "az,en;q=0.8"}
MAX_DETAIL = int(os.environ.get("MAX_DETAIL", "3500"))
MAX_AGE = 7
NM, NL = 32, 24
TODAY = datetime.datetime.now(datetime.timezone.utc).date()


def get(url, tries=4, raw=False, lang="az", data=None):
    for i in range(tries):
        try:
            h = dict(UA, **{"Accept-Language": lang})
            with urllib.request.urlopen(urllib.request.Request(url, headers=h, data=data), timeout=180) as r:
                b = r.read()
                return b if raw else b.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return None
            if i == tries - 1:
                raise
            if e.code == 429:
                time.sleep(30 * (i + 1)); continue
        except Exception:
            if i == tries - 1:
                raise
        time.sleep(2 + 4 * i)


def chunk(key, n):
    return f"{zlib.crc32(key.encode()) % n:02d}"


def load(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


# ---------- 1. Siyahı: Bakını şəbəkə ilə gəzirik ----------
def venue_list():
    found = {}
    for lat, lon in ((40.3777, 49.8920), (40.4093, 49.8671), (40.42, 49.74), (40.38, 50.04), (40.50, 49.86), (40.34, 49.80), (40.47, 50.10), (40.43, 49.95)):
            try:
                j = json.loads(get(f"https://restaurant-api.wolt.com/v1/pages/restaurants?lat={lat}&lon={lon}", lang="en"))
            except Exception as e:
                print(f"! siyahı {lat},{lon}: {e}", file=sys.stderr); continue
            for s in j.get("sections", []):
                for it in s.get("items", []) or []:
                    v = it.get("venue")
                    if v and v.get("product_line", "restaurant") == "restaurant" and v.get("slug"):
                        found[v["slug"]] = v
            print(f"  {lat},{lon}: cəmi {len(found)}")
            time.sleep(8)
    return found


DAYS = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6}


def details(slug):
    t = get(f"https://consumer-api.wolt.com/order-xp/web/v1/pages/venue/slug/{slug}/static")
    if not t:
        return None
    v = json.loads(t).get("venue", {})
    hours = [""] * 7
    for d in v.get("opening_times_schedule") or []:
        if d.get("day") in DAYS:
            hours[DAYS[d["day"]]] = (d.get("formatted_times") or "").replace("Closed", "Bağlı").replace("All day", "00:00–24:00")
    raw = json.loads(t).get("venue_raw", {})
    return {
        "ph": v.get("phone") or "",
        "w": v.get("website") or "",
        "h": hours,
        "c": [c.get("name") for c in raw.get("categories") or [] if c.get("name")],
        "ft": raw.get("food_tags") or [],
        "brand": v.get("brand_name") or "",
        "logo": v.get("brand_logo_image_url") or "",
        "d": (v.get("description") or "")[:200],
    }


def menu(slug):
    t = get(f"https://consumer-api.wolt.com/consumer-api/consumer-assortment/v1/venues/slug/{slug}/assortment?language=az")
    if not t:
        return None
    j = json.loads(t)
    items = {i["id"]: i for i in j.get("items", [])}
    out = []

    def walk(cs):
        for c in cs:
            rows = []
            for iid in c.get("item_ids", []):
                i = items.get(iid)
                if not i or not i.get("price") or i.get("disabled_info"):
                    continue
                p, o = round(i["price"] / 100, 2), round((i.get("original_price") or 0) / 100, 2)
                rows.append([re.sub(r"\s+", " ", i["name"]).strip()[:70], p] + ([o] if o > p else []))
            if rows:
                out.append([c.get("name", "")[:50], rows[:80]])
            walk(c.get("subcategories") or [])

    walk(j.get("categories", []))
    if not out and j.get("loading_strategy") == "partial":
        return None
    return out[:40]


def logo(url):
    from PIL import Image
    b = get(url + ("&" if "?" in url else "?") + "w=96", raw=True)
    if not b:
        return None
    im = Image.open(io.BytesIO(b)).convert("RGBA")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    im = bg.convert("RGB")
    im.thumbnail((48, 48))
    sq = Image.new("RGB", (48, 48), (255, 255, 255))
    sq.paste(im, ((48 - im.width) // 2, (48 - im.height) // 2))
    buf = io.BytesIO()
    sq.save(buf, "WEBP", quality=55, method=6)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


# ---------- 2. Wolt-da olmayanlar: OpenStreetMap ----------
OVERPASS = "https://overpass-api.de/api/interpreter"
CUISINE = {"burger": "burger", "pizza": "pizza", "sushi": "sushi", "japanese": "japanese", "fish": "fish", "seafood": "seafood",
           "kebab": "kebab", "grill": "grill", "barbecue": "bbq", "steak_house": "steak", "chicken": "chicken", "doner": "doner",
           "shawarma": "shawarma", "azerbaijani": "azerbaijan", "regional": "local", "turkish": "turkish", "chinese": "chinese",
           "asian": "asian", "indian": "indian", "italian": "italian", "pasta": "pasta", "georgian": "georgian", "coffee_shop": "coffee",
           "tea": "tea", "cake": "cake", "dessert": "dessert", "ice_cream": "ice cream", "bakery": "bakery", "breakfast": "breakfast",
           "sandwich": "sandwich", "salad": "salad", "vegan": "vegan", "vegetarian": "vegetarian", "soup": "soup", "american": "american",
           "european": "european", "international": "International", "russian": "european", "uzbek": "local", "lebanese": "shawarma",
           "arab": "shawarma", "mexican": "taco", "korean": "asian", "thai": "asian", "vietnamese": "asian", "french": "european"}


def osm():
    q = """[out:json][timeout:120];
(nwr["amenity"~"^(restaurant|cafe|fast_food|food_court|bar|pub)$"]["name"](40.25,49.55,40.65,50.40););
out center tags;"""
    j = None
    hosts = (OVERPASS, "https://overpass.private.coffee/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
             "https://maps.mail.ru/osm/tools/overpass/api/interpreter")
    for host in hosts * 2:  # serverlər tez-tez 502/504 verir: iki dövrə cəhd
        if j is not None:
            break
        req = urllib.request.Request(host, data=urllib.parse.urlencode({"data": q}).encode(),
                                     headers={"User-Agent": "RamosMaresto/1.0 (daily restaurant list refresh)",
                                              "Content-Type": "application/x-www-form-urlencoded", "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                j = json.loads(r.read().decode("utf-8")); break
        except Exception as e:
            print(f"! overpass {host}: {e}", file=sys.stderr)
            time.sleep(20)
    if j is None:
        raise RuntimeError("Overpass alınmadı")
    out = []
    for e in j.get("elements", []):
        tg = e.get("tags", {})
        lat = e.get("lat") or (e.get("center") or {}).get("lat")
        lon = e.get("lon") or (e.get("center") or {}).get("lon")
        if not lat or not tg.get("name"):
            continue
        name = tg.get("name:az") or tg.get("name")
        cu = [c.strip().lower() for c in re.split(r"[;,]", tg.get("cuisine", "")) if c.strip()]
        tags = sorted({CUISINE[c] for c in cu if c in CUISINE} |
                      ({"coffee"} if tg["amenity"] == "cafe" and not cu else set()) |
                      ({"snacks"} if tg["amenity"] == "fast_food" and not cu else set()) |
                      ({"breakfast"} if tg.get("breakfast") == "yes" else set()))
        addr = " ".join(x for x in (tg.get("addr:street"), tg.get("addr:housenumber")) if x) or tg.get("addr:full", "")
        ig = tg.get("contact:instagram") or tg.get("instagram") or ""
        ig = re.sub(r"^https?://(www\.)?instagram\.com/|/.*$|^@", "", ig.strip())
        kids = tg.get("kids_area") or tg.get("playground") or ""
        out.append({"s": f"osm-{e['type'][0]}{e['id']}", "n": name, "a": addr, "l": [round(lat, 5), round(lon, 5)],
                    "r": 0, "v": 0, "p": 0, "t": tags, "o": 0, "src": "osm",
                    "ph": (tg.get("phone") or tg.get("contact:phone") or "").split(";")[0].strip(),
                    "w": tg.get("website") or tg.get("contact:website") or "", "ig": ig,
                    "oh": tg.get("opening_hours", ""), "k": {"yes": 1, "no": 0}.get(kids, None),
                    "am": tg["amenity"]})
    return out


def norm_name(s):
    s = s.lower().translate(str.maketrans("əıöüşçğ", "eiouscg"))
    return re.sub(r"[^a-z0-9а-яё]", "", s)


def main():
    old = {r["s"]: r for r in load(D / "restaurants.json", {}).get("list", [])}
    menus = {k: load(D / "menus" / f"{k:02d}.json", {}) for k in range(NM)}
    logos = {k: load(D / "logos" / f"{k:02d}.json", {}) for k in range(NL)}
    have_logo = {key for m in logos.values() for key in m}

    found = venue_list()
    if len(found) < 200:
        print("! siyahı alınmadı, köhnə məlumat saxlanılır", file=sys.stderr)
        return 1

    out, done = [], 0
    for slug, v in found.items():
        r = old.get(slug, {})
        loc = v.get("location") or [0, 0]
        rating = v.get("rating") or {}
        bi = (v.get("brand_image") or {}).get("url") or ""
        rec = {
            "s": slug, "n": v.get("name", ""), "a": v.get("address", ""),
            "l": [round(loc[1], 5), round(loc[0], 5)],
            "r": rating.get("score") or 0, "v": rating.get("volume") or 0,
            "p": v.get("price_range") or 0, "t": v.get("tags") or [],
            "e": v.get("estimate_range") or "", "o": 1 if v.get("online") else 0,
            "sd": (v.get("short_description") or "")[:120],
        }
        for k in ("ph", "w", "h", "c", "ft", "brand", "d", "dt", "lg"):
            if k in r:
                rec[k] = r[k]
        stale = not r.get("dt") or (TODAY - datetime.date.fromisoformat(r["dt"])).days >= MAX_AGE
        if stale and done < MAX_DETAIL:
            done += 1
            try:
                det = details(slug)
                if det:
                    rec.update({k: det[k] for k in ("ph", "w", "h", "c", "ft", "brand", "d")})
                    src = det["logo"] or bi
                    if src:
                        key = re.sub(r"[^a-z0-9]", "", src.split("/")[-1].lower())[:40]
                        if key not in have_logo:
                            try:
                                uri = logo(src)
                                if uri:
                                    logos[int(chunk(key, NL))][key] = uri; have_logo.add(key)
                            except Exception as e:
                                print(f"! loqo {slug}: {e}", file=sys.stderr)
                        if key in have_logo:
                            rec["lg"] = key
                m = menu(slug)
                if m is not None:
                    menus[int(chunk(slug, NM))][slug] = m
                rec["dt"] = TODAY.isoformat()
            except Exception as e:
                print(f"! {slug}: {e}", file=sys.stderr)
            time.sleep(0.25)
            if done % 100 == 0:
                print(f"  ətraflı: {done}")
        out.append(rec)

    # OSM: Wolt-da olmayanları əlavə et (eyni ad 300 m daxilində varsa, Wolt-dakını saxla, OSM-dən instagram/uşaq məkanı götür)
    try:
        extra = osm()
        print(f"OSM: {len(extra)} yer")
    except Exception as e:
        print(f"! OSM: {e}", file=sys.stderr)
        extra = [r for r in old.values() if r.get("src") == "osm"]
    import math
    def km(a, b):
        x = (b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2)); y = b[0] - a[0]
        return 111.2 * math.hypot(x, y)
    grid = {}
    for r in out:
        grid.setdefault((round(r["l"][0], 2), round(r["l"][1], 2)), []).append(r)
    added = 0
    for x in extra:
        nx = norm_name(x["n"]); dup = None
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for r in grid.get((round(x["l"][0] + dy / 100, 2), round(x["l"][1] + dx / 100, 2)), []):
                    nr = norm_name(r["n"])
                    if nx and nr and (nx in nr or nr in nx or nx[:6] == nr[:6]) and km(x["l"], r["l"]) < 0.35:
                        dup = r
        if dup:
            for k in ("ig", "k", "oh"):
                if x.get(k) not in (None, ""):
                    dup[k] = x[k]
            if not dup.get("ph") and x.get("ph"):
                dup["ph"] = x["ph"]
        else:
            out.append(x); added += 1
    print(f"OSM-dən əlavə: {added}")

    live = set(found)
    for k in range(NM):  # bağlanmış restoranların menyusunu sil
        menus[k] = {s: m for s, m in menus[k].items() if s in live}
        save(D / "menus" / f"{k:02d}.json", menus[k])
    used = {r.get("lg") for r in out}
    for k in range(NL):
        logos[k] = {key: u for key, u in logos[k].items() if key in used}
        save(D / "logos" / f"{k:02d}.json", logos[k])
    for r in out:
        r["m"] = int(chunk(r["s"], NM)) if r["s"] in menus[int(chunk(r["s"], NM))] else -1
        if r.get("lg"):
            r["lf"] = int(chunk(r["lg"], NL))
    out.sort(key=lambda r: (-r["v"], r["n"]))
    now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=4)
    save(D / "restaurants.json", {"updated": now.strftime("%Y-%m-%d"), "time": now.strftime("%H:%M"), "list": out})
    print(f"Restoran: {len(out)}, ətraflı yenilənən: {done}, menyulu: {sum(1 for r in out if r['m'] >= 0)}, loqolu: {sum(1 for r in out if r.get('lg'))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
