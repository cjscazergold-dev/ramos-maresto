# Ramo's Maresto — Dizayn sistemi

## İdeya

Gecə Bakısı: qara fon, turkuaz (Xəzər) vurğu. Bütün temalarda eyni palitra (yalnız tünd).

## Rənglər

| Token | Dəyər | İstifadə |
|---|---|---|
| `--bg` | #07090A | Səhifə fonu |
| `--paper` | #11181A | Kart, panel |
| `--ink` | #E9F7F5 | Mətn |
| `--mute` | #8AA3A1 | İkinci dərəcəli mətn |
| `--nar` / `--saf` / `--ok` | #1FD1C1 | Turkuaz: aktiv tab, düymə, ən ucuz xətt |
| `--dk` | #00211E | Turkuaz düymə üstündə mətn |
| `--line` | #22302F | Xətlər |
| `--chip` | #182325 | Çip, link düyməsi |
| `--bad` | #FF6B6B | "tapılmadı" |

Çek açıq rəngdədir (#F4FBFA) ki, kağız qəbz kimi oxunsun. Market və restoranların real loqoları ağ fonda 48px kvadratda göstərilir; loqo yoxdursa brend rəngində hərf.

## Şrift
- Başlıqlar: **Unbounded** 500/700, line-height 1.1
- Mətn: **Manrope** 400/600/800, 16px, line-height 1.55
- Ölçülər: 32px (bölmə başlığı, mobil 22px), 17–20px (kart başlığı, cəmi), 16px (mətn), 13px (qeyd)
- Qiymətlər `tabular-nums`, sətirə bölünmür.

## Komponentlər
- **Üst menyu**: sticky, logo + axtarış + üç ikonlu tab (Marketlər, Restoranlar, Digər). Aktiv tab fonla birləşən "qulaq" formasındadır.
- **Siyahı kartı**: böyük textarea, əsas zəfəran düymə, iki ghost düymə.
- **Çek**: yuxarı kənarı dişli (CSS mask), kəsik xətlər, sətirdə ad + qiymət, altında market nöqtəsi və alternativlər. Nişanlar: `düzəldildi` (zəfəran), `tapılmadı` (qırmızı).
- **Market qrupu**: yumşaq fon, market adı və cəmi, siyahı.
- **Bar müqayisəsi**: HTML sətirləri, ən ucuz yaşıl.
- **Endirim karuseli**: scroll-snap, ‹ › düymələri və ox düymələri.
- **Plitə (tile)**: rəngli avatar + ad + qısa məlumat, 44px+ toxunma sahəsi.
- **Alt pərdə (sheet)**: mobil aşağıdan açılır, desktopda mərkəzdə; Haqqında, Ünvan, Nömrə, Reytinq, linklər (Ən yaxın filial, Sayt, Instagram, Facebook).

## Qaydalar
- Mobil birinci: 360px-də heç nə üfüqi sürüşmür; 900px-dən yuxarı iki sütun.
- Toxunma hədəfləri ≥ 44px, input 16px (iOS zoom etməsin), görünən fokus halqası.
- Hərəkət yalnız pərdənin açılmasıdır və `prefers-reduced-motion`-da söndürülür.
- Təxmini və ya nümunə məlumat həmişə yanında bir sətirlə qeyd olunur.
