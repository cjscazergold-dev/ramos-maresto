# Ramo's Maresto

Bakı marketlərinin qiymət müqayisəsi və restoran bələdçisi.

- `template.html`: tətbiq; `build.py` onu `prices.json` ilə birləşdirib `index.html` yaradır.
- `scraper/update_prices.py`: qiymətləri marketlərin rəsmi saytlarından yığır (Tamstore: Wolt).
- `.github/workflows/update-prices.yml`: hər gün 08:00 (Bakı) işləyir və `prices.json`-u yeniləyir.
- `DESIGN.md`: dizayn sistemi (qara + turkuaz).
