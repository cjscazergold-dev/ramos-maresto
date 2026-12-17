#!/usr/bin/env python3
"""AbRam Cinema: "Çox yaxında" məlumatı -> data/upcoming.json + data/posters/pop.json

- Siyahıdakı seriallar: TVMaze-dən növbəti/son epizod (yeni sezon tarixi)
- Siyahıda olmayan populyar 8+ film və seriallar: Cinemeta top kataloqu
"""
import datetime as dt, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from enrich import jget, poster, DATA  # noqa: E402

today = dt.date.today()


def tvmaze(tt):
    s = jget(f"https://api.tvmaze.com/lookup/shows?imdb={tt}", tries=1)
    if not s or not s.get("id"):
        return None
    s = jget(f"https://api.tvmaze.com/shows/{s['id']}?embed[]=nextepisode&embed[]=previousepisode") or s
    return s


def main():
    films = json.load(open(os.path.join(DATA, "films.json")))["films"]
    have = {f.get("imdb") for f in films if f.get("imdb")}
    seasons = []
    for f in films:
        if f.get("kind") != "s" or not f.get("imdb"):
            continue
        s = tvmaze(f["imdb"])
        time.sleep(0.6)
        if not s:
            continue
        emb = s.get("_embedded") or {}
        nx, pv = emb.get("nextepisode"), emb.get("previousepisode")
        if nx and nx.get("airdate"):
            seasons.append({"id": f["id"], "kind": "next", "date": nx["airdate"], "season": nx.get("season"),
                            "ep": nx.get("number"), "name": nx.get("name")})
        elif pv and pv.get("airdate"):
            d = dt.date.fromisoformat(pv["airdate"])
            if (today - d).days <= 45:
                seasons.append({"id": f["id"], "kind": "new", "date": pv["airdate"], "season": pv.get("season"),
                                "ep": pv.get("number"), "name": pv.get("name")})
        if s.get("status") == "To Be Determined" and not nx:
            seasons.append({"id": f["id"], "kind": "tbd", "date": None, "season": None})
    seasons.sort(key=lambda x: (x["date"] is None, x["date"] or ""))

    pop, posters = [], {}
    for t in ("series", "movie"):
        seen = 0
        for skip in (0, 100, 200):
            r = jget(f"https://v3-cinemeta.strem.io/catalog/{t}/top/skip={skip}.json") or {}
            for m in r.get("metas", []):
                tt = m.get("imdb_id") or m.get("id")
                try:
                    rating = float(m.get("imdbRating") or 0)
                except ValueError:
                    rating = 0
                if not tt or tt in have or rating < 8 or seen >= 24:
                    continue
                seen += 1
                pid = "p" + tt
                img = poster(m.get("poster"))
                if img:
                    posters[pid] = img
                pop.append({"id": pid, "imdb": tt, "title": m.get("name"), "kind": "s" if t == "series" else "m",
                            "year": (m.get("releaseInfo") or "")[:4], "years": m.get("releaseInfo"),
                            "rating": rating, "genres": m.get("genres") or m.get("genre") or [],
                            "plot": m.get("description"), "cast": (m.get("cast") or [])[:4],
                            "director": (m.get("director") or [])[:2], "trailer": next((x.get("source") for x in m.get("trailers") or [] if x.get("source")), None),
                            "poster": bool(img), "pc": "pop", "pop": 1, "found": True, "reg": ""})
            if seen >= 24:
                break
    json.dump(posters, open(os.path.join(DATA, "posters", "pop.json"), "w"), separators=(",", ":"))
    json.dump({"updated": today.isoformat(), "seasons": seasons, "popular": pop},
              open(os.path.join(DATA, "upcoming.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    print(f"OK: {len(seasons)} sezon xəbəri, {len(pop)} populyar 8+")


if __name__ == "__main__":
    main()
