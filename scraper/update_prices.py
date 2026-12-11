#!/usr/bin/env python3
"""
Ramo's Maresto: gündəlik qiymət yeniləyicisi (rəsmi mənbələr birinci).

Mənbələr (2026-12-11 brauzerdə yoxlanılıb):
  araz       arazmarket.az   rəsmi sayt API-si (köhnə + endirimli qiymət)
  bazarstore bazarstore.az   rəsmi onlayn mağaza (axtarış səhifəsi)
  neptun     neptun.az       rəsmi onlayn mağaza (axtarış səhifəsi)
  oba        oba.az          rəsmi sayt, məhsullar səhifəsi
  bravo      Bravo Online    Bravo-nun öz onlayn mağazası (order.site, Wolt platforması)
  tamstore   Wolt            saytında qiymət yoxdur, "Wolt qiyməti" kimi işarələnir

İşə salmaq:  python3 scraper/update_prices.py          (prices.json-u yeniləyir)
             python3 scraper/update_prices.py --dry-run (yalnız göstərir)
Qeyd: HTML ayırıcıları saytlar dəyişəndə yenilənməlidir. Bir mənbə cavab verməsə, həmin marketin köhnə qiyməti saxlanılır;
cavab verən marketdə tapılmayan məhsulun qiyməti silinir (Wolt ilə əvəz olunmur).
"""
import json, re, sys, time, datetime, pathlib, urllib.parse, urllib.request, html

ROOT = pathlib.Path(__file__).resolve().parent.parent
PRICES = ROOT / "prices.json"
UA = {"User-Agent": "Mozilla/5.0 (RamosMaresto price helper)"}
SRC = {"araz": "arazmarket.az (rəsmi sayt)", "bazarstore": "bazarstore.az (rəsmi sayt)",
       "neptun": "neptun.az (rəsmi sayt)", "oba": "oba.az (rəsmi sayt)",
       "bravo": "Bravo Online (rəsmi onlayn mağaza)", "tamstore": "Wolt qiyməti (rəsmi saytda qiymət yoxdur)"}
WOLT = "https://consumer-api.wolt.com/consumer-api/consumer-assortment/v1/venues/slug/{}/assortment/items/search?language=az"
WOLT_SLUG = {"bravo": "bravo-online-hypermarket-koroglu-1002", "tamstore": "tamstore-xetai"}

AZ = str.maketrans({"ə": "e", "ı": "i", "ö": "o", "ü": "u", "ş": "s", "ç": "c", "ğ": "g",
                    "İ": "i", "I": "i", "Ə": "e", "Ö": "o", "Ü": "u", "Ş": "s", "Ç": "c", "Ğ": "g"})
def N(s): return re.sub(r"\s+", " ", html.unescape(s).translate(AZ).lower()).strip()

def get(url, data=None):
    h = dict(UA)
    if data is not None:
        h["Content-Type"] = "application/json"; data = json.dumps(data).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=25) as r:
        return r.read().decode("utf-8", "replace")

num = lambda x: float(str(x).replace(",", "."))

def f_araz(q):
    j = json.loads(get("https://b7x9kq.arazmarket.az/api/products/category?per_page=100&search_term=" + urllib.parse.quote(q)))
    out = []
    for p in j["data"]["products"]:
        new, old = num(p["discount_price"]), num(p["sales_price"])
        out.append((p["title"], new, old if old > new else None))
    return out

def _two(pr):
    return (min(pr), max(pr) if len(pr) > 1 and max(pr) > min(pr) else None)

def f_bazarstore(q):
    t = get("https://bazarstore.az/search?pagesize=60&q=" + urllib.parse.quote(q))
    out = []
    for art in re.findall(r'<article class="pcard.*?</article>', t, re.S):
        m = re.search(r'class="pname[^"]*">\s*<a[^>]*>(.*?)</a>', art, re.S)
        pr = [num(x) for x in re.findall(r'class="(?:new|old)[^"]*"[^>]*>\s*(\d+[.,]\d{2})', art)]
        if m and pr: out.append((m.group(1), *_two(pr)))
    return out

def f_neptun(q):
    t = get("https://neptun.az/index.php?route=product/search&limit=100&search=" + urllib.parse.quote(q))
    out = []
    for blk in t.split('class="product-layout')[1:]:
        m = re.search(r"<h4><a[^>]*>(.*?)</a>", blk, re.S)
        pr = [num(x) for x in re.findall(r"(\d+\.\d{2})\s*₼", blk)]
        if m and pr: out.append((m.group(1), *_two(pr)))
    return out

def f_oba(q):
    t = get("https://oba.az/products/?search=" + urllib.parse.quote(q))
    out = []
    for blk in t.split('<h3 class="fs-14')[1:]:
        m = re.search(r">(.*?)</h3>", blk, re.S)
        pr = [num(x) for x in re.findall(r">\s*(\d+,\d{2})\s*</", blk[:1500])]
        if m and pr: out.append((m.group(1), *_two(pr)))
    return out

def f_wolt(slug):
    def f(q):
        j = json.loads(get(WOLT.format(slug), {"q": q}))
        return [(i["name"], i["price"] / 100, (i.get("original_price") or 0) / 100 or None)
                for i in j.get("items", []) if i.get("price") and not i.get("disabled_info")]
    return f

# Rəsmi sayt GitHub serverlərindən açılmasa (Neptun xarici IP-lərə boş cavab verir), Wolt-a keçilir və "Wolt qiyməti" yazılır
FALLBACK = {"neptun": "neptun-supermarket-28"}
FETCH = {"araz": f_araz, "bazarstore": f_bazarstore, "neptun": f_neptun, "oba": f_oba,
         "bravo": f_wolt(WOLT_SLUG["bravo"]), "tamstore": f_wolt(WOLT_SLUG["tamstore"])}

# ---- Uyğunlaşdırma qaydaları (adlar N() ilə normallaşdırılır) ----
B = r"(?=$|[\s,.()\d%/-])"
K = lambda w: rf"(^|[\s(\"'])({w}){B}"
ST = lambda w: rf"^(teze |genc |yerli |ag |bas |qirmizi |sari |soyudulmus )?({w}){B}"
G = re.compile(r"(suxar|xrus|kreker|cips|pisik|yemi(\s|$)|edviyyat|konfet|vermisel|eriste|keks|(^|\s)kek(\s|$)|donut|pecenye|sabun|sampun|krem|maska|nektar|icki|qazli|canta|bulka|perashki|pogaca|pirojki|cubuq|dadli|etirli|sous|mayonez|ketcup|alet|boya|deser|beze|plyonka|ovma|(^|\s)ile(\s|$)|aromali|sudlu|kakaolu)")
KG, L1, L15, G50 = r"(kq|kg)", r"1 ?(l|lt|litr)\b", r"1[.,]5 ?(l|lt)\b", r"([5-9]\d|\d{3}) ?(qr|q|gr|g)\b"
# id: (axtarış sözü, [mütləq uyğun gələn regexlər], istisna regex)
RULES = {
 "sud": ("süd", [K("sud"), L1], r"alpro|kakos|duyu|kakao|sokolad|banan|ciyelek|kokos|badam|soya|qatil|quru|usaq|protein|kofe|laktoz|yulaf|ayran|tozu"),
 "qatiq": ("qatıq", [K("qatiq|qatigi")], r"icmeli|meyveli"),
 "pendir": ("ağ pendir", [K("pendir|pendiri|brinza|motal"), r"\b[1-9]\d{2} ?(qr|q|gr|g)\b|k(q|g)"], r"doritos|shots|flamin|yantar|qaymaq|eridilmis|tost|kesmik|holland|mozzarella|cheddar|parmezan|labne|sosis|joyzz|cheetos|chipsim|ball|poof|kreki"),
 "kere": ("kərə yağı", [K("kere yagi|kere yag")], r"spred"),
 "xama": ("xama", [K("xama")], r"^$"),
 "yumurta": ("yumurta", [K("yumurta|yumurtasi"), r"10"], r"bildircin|sokolad|1 ?ed|limit"),
 "corek": ("çörək", [K("corek|coreyi|baton")], r"burger|tost|lavas|qirinti|kruassan|doner|kepekli"),
 "lavash": ("lavaş", [K("lavas|lavasi|lavash")], r"tortilya"),
 "duyu": ("düyü", [K("duyu"), r"1 ?k"], r"usaq|yapon|sudsuz|nestle"),
 "qarabasaq": ("qarabaşaq", [K("qarabasaq")], r"corek|xleb"),
 "makaron": ("makaron", [K("makaron|spagetti")], r"^$"),
 "un": ("un", [K("un"), r"(^|\D)[12] ?k(q|g)"], r"qarisiq|xemir"),
 "seker": ("şəkər tozu", [K("seker|seker tozu|saxar"), r"1 ?k"], r"pudra|qamis|kub|diet|sladk"),
 "duz": ("duz", [K("duz")], r"ruhu|limon"),
 "yag": ("günəbaxan yağı", [K("gunebaxan yagi"), L1], r"^$"),
 "zeytunyagi": ("zeytun yağı", [K("zeytun yagi")], r"tumsuz|yagli|ton|yaginda|kosmet|gunebaxan"),
 "cay": ("qara çay", [K("cay|cayi"), r"qara|seylon|earl|hind", r"\d{2,3} ?(ed|eded|zerf|paket|qr|q|gr|g)\b"], r"soyuq|ice|yasil"),
 "qehve": ("qəhvə", [K("qehve|qehvesi|kofe"), G50], r"vafli|plom|3/1|3v1|3-u|3in1|3u|1-de|ice|latte|kapucino|cappuccino|makiato|sokolad|plombir|soyuq"),
 "su": ("su", [K("su"), L15], r"limon|qazli"),
 "sok": ("meyvə şirəsi", [K("siresi|sire|sok"), L1], r"^$"),
 "kola": ("coca-cola", [K("coca[- ]?cola|kola"), L15], r"zero"),
 "toyuq": ("toyuq", [K("toyuq"), r"butov|cemdek|broyler|tuska|kq|kg"], r"file|bud|qanad|ciyer|urek|dos|qiyme|kolbasa|fars|sosis"),
 "toyuqfile": ("toyuq filesi", [K("toyuq"), K("filesi|file|dos|dosu")], r"lapi|kolbasa|nuqget|snitsel|hazir|fars"),
 "mal": ("dana əti", [K("dana|mal eti|mal"), KG], r"qiyme|fars|kolbasa|sosis|ciyer|dil|sardelka|konserv"),
 "qoyun": ("quzu əti", [K("quzu|qoyun"), KG], r"servelat|qiyme|fars|kolbasa|yem"),
 "qiyme": ("qiymə", [K("qiyme|qiymesi|fars|farsi")], r"toyuq|hindus|edviyyat|pelmeni"),
 "kolbasa": ("kolbasa", [K("kolbasa|kolbasasi")], r"baliq|eded|sendvic"),
 "baliq": ("balıq", [r"forel|kutum|sudak|qizilbaliq|skumbriya|capaq|xesem|losos|dorado|levrek|baliq|baligi", KG], r"yem|kraker|cubu|koreya|kolbasa|konserv|burger"),
 "kartof": ("kartof", [ST("kartof")], r"^$"),
 "sogan": ("soğan", [ST("sogan")], r"yasil|deste"),
 "pomidor": ("pomidor", [ST("pomidor"), KG], r"pasta"),
 "xiyar": ("xiyar", [ST("xiyar")], r"duzlu|turs"),
 "kok": ("yerkökü", [ST("kok|yerkoku")], r"^$"),
 "kelem": ("kələm", [ST("kelem")], r"turs"),
 "sarimsaq": ("sarımsaq", [ST("sarimsaq")], r"uyudulmus|ezilmis"),
 "goyerti": ("göyərti", [ST("goyerti|kesnis|suyud|ceferi|reyhan")], r"qurudulmus"),
 "alma": ("alma", [ST("alma")], r"^$"),
 "banan": ("banan", [ST("banan")], r"^$"),
 "portagal": ("portağal", [ST("portagal")], r"^$"),
 "limon": ("limon", [ST("limon")], r"toz|duz|lime|eded"),
 "nar": ("nar", [ST("nar")], r"serab|denelenmis|armudu|sire"),
 "sabun": ("maye sabun", [K("maye sabun|maye sabunu")], r"^$"),
 "toz": ("paltar yuyucu toz", [r"persil|ariel|tide|bimax|losk|yuyucu toz|paltar yuyucu"], r"usaq|gel|kapsul|maye"),
 "qabyuyan": ("qabyuyan", [K("qabyuyan")], r"tel|masin|tablet|kapsul"),
 "tualet": ("tualet kağızı", [K("tualet kagizi")], r"^$"),
 "salfet": ("salfet", [K("salfet|salfeti|salfetka")], r"yas|nem|test"),
 "pamperss": ("uşaq bezi", [r"usaq bezi|pampers|huggies|molfix"], r"salfet"),
 "sokolad": ("şokolad", [K("sokolad|sokoladi"), r"([4-9]\d|\d{3}) ?(qr|q|gr|g)\b"], r"sirok|eskimo|dondurma|plombir|kdv|rulet|pudinq|krouassan|vanil|puding|pendir|isti|pasta|taxil|fitness|maccoffee|macchocolate|cornet|vafli|kruassan"),
 "pecenye": ("peçenye", [K("pecenye|pecenyesi|pecenya")], r"^$"),
 "bal": ("bal", [K("bal|bali"), G50], r"baton|bar|twin|albali|honey|dar|pretzel|xardal"),
}

def pick(rule, items):
    q, musts, bad = rule
    kw = N(q).split()[-1]
    ok = [(name, p, o) for name, p, o in items
          if p and p > 0 and all(re.search(m, N(name)) for m in musts) and not re.search(bad, N(name))
          and not G.search(N(name).replace(kw, ""))]
    return min(ok, key=lambda x: x[1]) if ok else None

def main(dry=False):
    data = json.loads(PRICES.read_text(encoding="utf-8"))
    byid = {p["id"]: p for p in data["products"]}
    promos, hits = list(data.get("promos", [])), 0
    stats = {}
    def collect(sid, fetch):
        found, ok_calls = {}, 0
        for pid, rule in RULES.items():
            if pid not in byid:
                continue
            try:
                best = pick(rule, fetch(rule[0])); ok_calls += 1
            except Exception as e:
                print(f"! {sid}/{pid}: {e}", file=sys.stderr); time.sleep(0.4)
                if ok_calls == 0 and pid == list(RULES)[4]: break  # ilk 5 sorğu alınmadısa, bu marketi burax
                continue
            if best:
                found[pid] = best
            time.sleep(0.4)
        print(f"{sid}: {ok_calls} sorğu uğurlu, {len(found)} məhsul tapıldı")
        return found, ok_calls
    src_used = {}
    for sid, fetch in FETCH.items():
        found, ok_calls = collect(sid, fetch)
        src_used[sid] = SRC[sid]
        if (ok_calls < len(RULES) // 2 or not found) and sid in FALLBACK:
            print(f"! {sid}: rəsmi sayt alınmadı, Wolt-a keçilir", file=sys.stderr)
            found, ok_calls = collect(sid, f_wolt(FALLBACK[sid]))
            src_used[sid] = "Wolt qiyməti (rəsmi sayt bu gün açılmadı)"
        stats[sid] = (ok_calls, len(found))
        if ok_calls < len(RULES) // 2 or not found:
            src_used.pop(sid)
            print(f"! {sid}: mənbə cavab vermədi, köhnə qiymətlər saxlanılır", file=sys.stderr); continue
        for pr in byid.values():  # bu market cavab verdi: tapılmayanları sil
            if pr["id"] not in found:
                pr["prices"].pop(sid, None); pr.get("items", {}).pop(sid, None)
        promos = [x for x in promos if x["store"] != sid]
        for pid, best in found.items():
                p, (name, new, old) = byid[pid], best
                hits += 1
                p["prices"][sid] = round(new, 2)
                p.setdefault("items", {})[sid] = html.unescape(name).strip()
                if old and old > new:
                    promos.append(dict(product=pid, store=sid, name=p["items"][sid], old=round(old, 2),
                                       new=round(new, 2), pct=round(100 * (old - new) / old)))
    if not hits:
        print("Heç bir qiymət alınmadı; fayl dəyişdirilmədi."); return 1
    for s in data["stores"]:
        if s["id"] in src_used: s["src"] = src_used[s["id"]]
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=4)
    data.update(updated=now.strftime("%Y-%m-%d"), time=now.strftime("%H:%M"),
                source="marketlərin rəsmi saytları (Tamstore: Wolt)",
                promos=sorted(promos, key=lambda x: -x["pct"])[:40])
    txt = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if dry: print(txt[:3000])
    else:
        PRICES.write_text(txt, encoding="utf-8"); print(f"Yeniləndi: {hits} qiymət, {len(promos)} endirim.")
    return 0

if __name__ == "__main__":
    sys.exit(main("--dry-run" in sys.argv))
