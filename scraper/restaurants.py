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
import base64, io, json, os, re, sys, time, zlib, datetime, pathlib, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
D = ROOT / "data"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "az,en;q=0.8"}
MAX_DETAIL = int(os.environ.get("MAX_DETAIL", "3500"))
MAX_AGE = 7
NM, NL = 32, 24
TODAY = datetime.datetime.now(datetime.timezone.utc).date()


def get(url, tries=3, raw=False):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                b = r.read()
                return b if raw else b.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return None
            if i == tries - 1:
                raise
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
    for lat in (40.34, 40.38, 40.42, 40.46, 40.50):
        for lon in (49.74, 49.80, 49.86, 49.92, 49.98, 50.04):
            try:
                j = json.loads(get(f"https://restaurant-api.wolt.com/v1/pages/restaurants?lat={lat}&lon={lon}"))
            except Exception as e:
                print(f"! siyahı {lat},{lon}: {e}", file=sys.stderr); continue
            for s in j.get("sections", []):
                for it in s.get("items", []) or []:
                    v = it.get("venue")
                    if v and v.get("product_line", "restaurant") == "restaurant" and v.get("slug"):
                        found[v["slug"]] = v
            print(f"  {lat},{lon}: cəmi {len(found)}")
            time.sleep(1)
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
            hours[DAYS[d["day"]]] = (d.get("formatted_times") or "").replace("Closed", "Bağlı")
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
