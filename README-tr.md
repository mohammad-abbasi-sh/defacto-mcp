# defacto-mcp

Türkiye'nin büyük moda perakendecisi **DeFacto** (defacto.com.tr — 100 ülkede 500+ mağaza, 2004'ten beri) için resmi olmayan, salt okunur MCP sunucusu: ürün arama, tam ürün detayı, kategori dizini, bir kategorinin ürünleri, fiyat istatistikleri ve mağaza bulucu.

mcp-name: io.github.mohammad-abbasi-sh/defacto-mcp

## Araçlar

| Araç | Ne yapar |
| --- | --- |
| `defacto_search_products` | Türkçe anahtar kelimeyle ürün arama, örn. `elbise`, `kot pantolon`, `mont`. Sayfalama (sayfa başına 24 ürün). |
| `defacto_get_product` | Bir ürünün tam detayı (`-<id>` ile biten URL veya yol): ad, kod, kategori, renk, sezon, liste / indirimli / kampanya fiyatları (TL), bedenler ve beden başına stok, renk seçenekleri, açıklama, Ürün Bilgileri özellikleri, değerlendirme sayısı ve kalıp yüzdeleri, görseller. |
| `defacto_list_categories` | Herkese açık site haritasından tam kategori dizini: 240 kategori, departmanlara göre gruplu (Kadın, Erkek, Kız Çocuk, Erkek Çocuk, Kız Bebek, Erkek Bebek, Bebek, Ev, …). |
| `defacto_category_products` | Bir kategorinin ürünleri (örn. `/kadin-tesettur-elbise`), sayfalamalı. `/kadin-elbise` gibi üst düzey açılış sayfaları da çalışır. |
| `defacto_price_stats` | Bir arama için fiyat istatistikleri (ilk 24 sonuç): TL olarak min / medyan / ortalama / maks, kampanyalı ürün payı, ortalama indirim, en sık kategoriler. |
| `defacto_list_stores` | Mağaza bulucudan DeFacto mağazaları (300+ mağaza): ad, şehir, adres, telefon, çalışma saatleri, koordinatlar. İsteğe bağlı şehir filtresi, örn. `İstanbul`. |
| `defacto_health` | Erişilebilirlik kontrolü (ana sayfa + bir arama). |

## Kurulum

Python 3.10+ gerekir. Paket PyPI'da yayımlanır (bekleyen yayıncı kurulumu — aşağıya bakın); yayına girince:

```bash
uvx defacto-mcp
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "defacto": {
      "command": "uvx",
      "args": ["defacto-mcp"]
    }
  }
}
```

Giriş yok, API anahtarı yok. Salt okunur: sunucu yalnızca herkese açık sayfaları çeker.

## Yapay zekâ ajanları için

- Arama Türkçedir: Türkçe anahtar kelimeler kullanın (`elbise`, `dress` değil). Sonuçlar `exact_match` taşır — anlamsız bir sorgu HTTP 200 ile genel yedek ürünler döndürür, yani `exact_match: false` sitenin hiçbir şey bulamadığı anlamına gelir; sonuçları eşleşme saymadan önce bu bayrağı kontrol edin.
- Fiyatlar canlıdır ve kampanyalarla değişir; `price_try` geçerli fiyattır (kampanya fiyatı varsa o), `list_price_try` sitenin liste fiyatıdır, `discount_pct` bunlardan hesaplanır. Satın almadan önce fiyatı ve bulunabilirliği defacto.com.tr'de doğrulayın.
- Ürün URL'si her zaman `-<id>` ile biter (örn. `...-midi-elbise-3511234`) — `defacto_get_product` bu kimliği ister.
- Kategori kısaltmaları `defacto_list_categories` çıktısından alınır (örn. `kadin-tesettur-elbise`).
- Her yanıt `fetched_at` (UTC) ve `source` içerir.

## Nasıl çalışır

- Arama ve kategori listeleri sunucuda oluşturulan sayfalardan ayrıştırılır (sayfa başına 24 ürün; her kart `data-documents` JSON'u taşır: fiyatlar, kampanya fiyatı, bedenler ve stok). Sayfa başına bir kart boş "freeItem" tanıtım kartıdır ve atlanır.
- Detay sayfaları gömülü JS nesnesinden ayrıştırılır (liste / indirimli / kampanya fiyatları, beden başına adetler, renk seçenekleri, görseller, açıklama ve Ürün Bilgileri özellikleri) artı değerlendirme özeti (sayı + kalıp yüzdeleri).
- Kategoriler herkese açık site haritasından gelir (`/sharedxml/tr-tr/category.xml`, 240 URL); site haritası ince taneli kategorileri listeler — `/kadin-elbise` gibi üst düzey açılış sayfaları haritada yoktur ama kategori sayfası olarak çalışır.
- Mağazalar `/magazalar` sayfasındaki `window.STORES` JSON'undan gelir (şehirler + adres, telefon, saat ve koordinatlı mağazalar).
- Aktarım Chrome TLS taklidi kullanır (curl-cffi): düz istekler HTTP 403 ile reddedilir. İstekler ~0,8 sn arayla yapılır; 403/429'da başka parmak iziyle bir kez yeniden denenir.

## Uyarılar

- DeFacto sık kampanya yapar: sabah görülen fiyat aynı gün değişebilir. Sunucu her zaman çekildiği andaki değeri döner.
- Ortalama yıldız puanı ve yorum metinleri istemci tarafında yüklenir, sunucu HTML'inde yoktur — detay yalnızca değerlendirme sayısını ve kalıp yüzdelerini döner.
- Kaydedilen sayfalardaki sitenin kendi Google Maps / Firebase anahtarları test verilerine hiç eklenmedi.
- `defacto_list_categories` içindeki kategori adları kısaltmalardan türetilir (site haritası görünen ad taşımaz).

## Lisans

[PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/) — kişisel ve ticari olmayan kullanım için ücretsizdir; ticari kullanım ayrı lisans gerektirir.

Built by [Mohammad Abbasi](https://github.com/mohammad-abbasi-sh) — [Almanibama](https://almanibama.ir) · [mabbasi.ir](https://mabbasi.ir)
