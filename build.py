#!/usr/bin/env python3
"""template.html + prices.json -> index.html (prices.json səhifəyə ehtiyat kimi yerləşdirilir)."""
import json, pathlib
R = pathlib.Path(__file__).resolve().parent
d = (R / "prices.json").read_text(encoding="utf-8"); json.loads(d)
(R / "index.html").write_text((R / "template.html").read_text(encoding="utf-8").replace("__DATA__", d.replace("</", "<\\/")), encoding="utf-8")
print("index.html hazırdır")
