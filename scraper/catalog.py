#!/usr/bin/env python3
"""
Ramo's Maresto: 6 marketin BÜTÜN kataloqunu yığır -> data/catalog.json

Mənbələr:
  araz        arazmarket.az API (bütün məhsullar, səhifə-səhifə)
  bazarstore  bazarstore.az "Bütün məhsullar" kateqoriyası
  oba         oba.az məhsullar siyahısı (30-30 yüklənir)
  bravo       Bravo Online (Bravo-nun öz onlayn mağazası, Wolt platforması)
  neptun      neptun.az xarici serverlərə cavab vermir -> Neptun-un Wolt mağazası ("Wolt qiyməti")
  tamstore    saytında qiymət yoxdur -> Wolt ("Wolt qiyməti")

Çıxış formatı (yığcam):
  {"updated": "...", "stores": {id: {"src": "...", "n": say}},
   "cats": ["kateqoriya", ...],
   "items": [[store, ad, qiymət, köhnə_qiymət|0, kateqoriya_index], ...]}
Bir mənbə alınmasa, onun köhnə məhsulları saxlanılır.
"""
import json, re, sys, time, html, datetime, pathlib, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "catalog.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "az,en;q=0.8"}
WOLT = "https://consumer-api.wolt.com/consumer-api/consumer-assortment/v1/venues/slug/"
LIMIT = int(__import__("os").environ.get("LIMIT", "0"))  # test üçün: hər mağazadan maksimum sorğu


def get(url, tries=3, ua=None):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=ua or UA), timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            if i == tries - 1:
                raise
            # Wolt sürətli sorğuda 429 qaytarır: daha uzun gözlə
            time.sleep(30 * (i + 1) if "429" in str(e) else 2 + 3 * i)


num = lambda x: round(float(str(x).replace(",", ".").replace(" ", "")), 2)
clean = lambda s: re.sub(r"\s+", " ", html.unescape(s or "")).strip()


def araz():
    out, page = [], 1
    while True:
        j = json.loads(get(f"https://b7x9kq.arazmarket.az/api/products/category?per_page=100&search_term=&page={page}"))
        ps = j["data"]["products"]
        if not ps:
            break
        for p in ps:
            new, old = num(p["discount_price"]), num(p["sales_price"])
            out.append((clean(p["title"]), new, old if old > new else 0, clean(p.get("category_title", "")).capitalize()))
        page += 1
        if LIMIT and page > LIMIT:
            break
        time.sleep(0.3)
    return out


def bazarstore():
    out, seen, page = [], set(), 1
    while True:
        t = get(f"https://bazarstore.az/b%C3%BCt%C3%BCn-m%C9%99hsullar?pagesize=20&pagenumber={page}", ua={"User-Agent": "Mozilla/5.0 (RamosMaresto price helper)"})
        cards = t.split('<article class="pcard')[1:]
        new_ids = 0
        for c in cards:
            pid = re.search(r'data-productid="(\d+)"', c)
            name = re.search(r'class="pname[^"]*">\s*<a[^>]*>(.*?)</a>', c, re.S)
            nw = re.search(r'class="new[^"]*"[^>]*>\s*([\d.,]+)', c)
            od = re.search(r'class="old[^"]*"[^>]*>\s*([\d.,]+)', c)
            cat = re.search(r'class="pcat[^"]*">(.*?)</span>', c, re.S)
            if not (pid and name and nw) or pid.group(1) in seen:
                continue
            seen.add(pid.group(1)); new_ids += 1
            n, o = num(nw.group(1)), num(od.group(1)) if od else 0
            out.append((clean(name.group(1)), n, o if o > n else 0, clean(cat.group(1)) if cat else ""))
        if not new_ids:
            break
        page += 1
        if LIMIT and page > LIMIT:
            break
        time.sleep(0.5)
    return out


def oba():
    out, start = [], 0
    while True:
        t = get(f"https://oba.az/products/?type=&sort=&start={start}&brand=&filter=")
        blks = t.split('<h3 class="fs-14')[1:]
        if not blks:
            break
        for b in blks:
            m = re.search(r">(.*?)</h3>", b, re.S)
            cat = re.search(r'</h3>\s*<p[^>]*>(.*?)</p>', b, re.S)
            pr = [num(x) for x in re.findall(r">\s*(\d+,\d{2})\s*</", b[:1500])]
            if m and pr and min(pr) > 0:
                n, o = min(pr), max(pr)
                out.append((clean(m.group(1)), n, o if o > n else 0, clean(cat.group(1)) if cat else ""))
        start += 30
        if LIMIT and start > 30 * LIMIT:
            break
        time.sleep(0.4)
    return out


def wolt(slug):
    def run():
        j = json.loads(get(WOLT + slug + "/assortment?language=az", tries=6))
        leaves = []
        def walk(cs):
            for c in cs:
                if c.get("subcategories"):
                    walk(c["subcategories"])
                else:
                    leaves.append((c["slug"], c["name"]))
        walk(j.get("categories", []))
        out, seen, calls = [], set(), 0
        def add(items, cat):
            for i in items:
                if i["id"] in seen or not i.get("price") or i.get("disabled_info") or re.fullmatch(r"[\d\s]+", i.get("name", "")):
                    continue
                seen.add(i["id"])
                n, o = i["price"] / 100, (i.get("original_price") or 0) / 100
                out.append((clean(i["name"]), round(n, 2), round(o, 2) if o > n else 0, clean(cat)))
        if j.get("items"):  # kiçik mağaza: menyu birdəfəlik yüklənir
            cat_of = {}
            def walk2(cs):
                for c in cs:
                    for iid in c.get("item_ids", []):
                        cat_of.setdefault(iid, c["name"])
                    walk2(c.get("subcategories") or [])
            walk2(j["categories"])
            for i in j["items"]:
                add([i], cat_of.get(i["id"], ""))
            return out
        for cslug, cname in leaves:
            tok = None
            while True:
                u = WOLT + slug + f"/assortment/categories/slug/{cslug}?language=az"
                if tok:
                    u += "&page_token=" + urllib.parse.quote(tok)
                c = json.loads(get(u, tries=6)); calls += 1
                add(c.get("items", []), cname)
                tok = (c.get("metadata") or {}).get("next_page_token")
                time.sleep(0.6)
                if not tok:
                    break
            if LIMIT and calls > LIMIT:
                break
        return out
    return run


SOURCES = {
    "araz": (araz, "arazmarket.az (rəsmi sayt)"),
    "bazarstore": (bazarstore, "bazarstore.az (rəsmi sayt)"),
    "oba": (oba, "oba.az (rəsmi sayt)"),
    "bravo": (wolt("bravo-online-hypermarket-koroglu-1002"), "Bravo Online (rəsmi onlayn mağaza)"),
    "neptun": (wolt("neptun-supermarket-28"), "Wolt qiyməti (neptun.az xaricdən açılmır)"),
    "tamstore": (wolt("tamstore-xetai"), "Wolt qiyməti (rəsmi saytda qiymət yoxdur)"),
}


def main():
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"items": [], "cats": [], "stores": {}}
    only = sys.argv[1:] or list(SOURCES)
    rows, stores = {}, dict(old.get("stores", {}))
    for sid, (fn, src) in SOURCES.items():
        if sid not in only:
            continue
        t0 = time.time()
        try:
            items = fn()
        except Exception as e:
            print(f"! {sid}: {e}", file=sys.stderr); items = []
        print(f"{sid}: {len(items)} məhsul, {time.time() - t0:.0f} san")
        if len(items) >= 50 or (LIMIT and items):
            rows[sid] = items
            stores[sid] = {"src": src, "n": len(items), "at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")}
        else:
            print(f"! {sid}: az məhsul gəldi, köhnə kataloq saxlanılır", file=sys.stderr)
    cats_old = old.get("cats", [])
    for r in old.get("items", []):  # alınmayan mağazaların köhnə məhsulları
        if r[0] not in rows:
            rows.setdefault("_old_" + r[0], []).append((r[1], r[2], r[3], cats_old[r[4]] if r[4] < len(cats_old) else ""))
    cats, ci, items = [], {}, []
    for sid, lst in rows.items():
        s = sid.replace("_old_", "")
        for name, p, o, cat in lst:
            if cat not in ci:
                ci[cat] = len(cats); cats.append(cat)
            items.append([s, name, p, o, ci[cat]])
    items.sort(key=lambda r: (r[0], r[1].lower()))
    now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=4)
    data = {"updated": now.strftime("%Y-%m-%d"), "time": now.strftime("%H:%M"), "stores": stores, "cats": cats, "items": items}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Cəmi {len(items)} məhsul, {sum(1 for r in items if r[3])} endirimli.")


if __name__ == "__main__":
    main()
