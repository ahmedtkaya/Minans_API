# Alım Gücü Karnesi — Flutter İmplementasyon Rehberi

Backend (Minans_API) tarafı **tamamlandı ve yayında**. Bu dosya, mobil tarafın
ihtiyaç duyduğu her şeyi içerir: yeni endpoint sözleşmeleri, davranış değişiklikleri
ve mimari.md Bölüm 6'daki mobil planın uygulanacak hali.

---

## 1. Backend'de ne değişti (mobili etkileyenler)

### 1.1 Varlık alımı artık gider işlemi yaratıyor

`POST /api/assets` çağrısı, varlık kaydıyla **aynı anda** otomatik bir işlem oluşturur:

- `category: "asset_purchase"`, `type: "expense"`, `amount = quantity × buyPrice`
- Satıştaki `asset_sale` gelirinin simetriği. Nakit azalır, varlık artar, net değer sabit kalır.

**Mobilde yapılacak:** işlem listesinde `asset_purchase` kategorisi görünecek —
kategori etiketi/ikonu tanımlanmalı (öneri: "Varlık Alımı"). Harcama grafiklerinde
bu kategorinin gösterilip gösterilmeyeceğine ürün kararı olarak bakın; backend filtrelemez.

### 1.2 Varlık listesi davranışı (API sözleşmesi AYNI)

`GET /api/assets` yanıt biçimi değişmedi, ancak backend artık alış lotlarını silmiyor;
satışlar `asset_lot_sales` defterine yazılıyor. Liste yine **kalan miktarları** gösterir,
tükenen lotlar gizlenir. Mobilde değişiklik gerekmez.

### 1.3 Yeni hata kodları

Hata formatı mevcut sözleşmeyle aynı: `{"error": {"code": "...", "message": "..."}}`

| Kod | HTTP | Anlamı |
|---|---|---|
| `OPENING_BALANCE_REQUIRED` | 400 | Açılış bakiyesi girilmemiş → kurulum kartı göster |
| `MARKET_DATA_UNAVAILABLE` | 502 | Kur verisi alınamadı → cache varsa cache göster |
| `NOT_ENOUGH_HISTORY` | 400 | Backfill için hiç hareket yok |

---

## 2. Yeni Endpoint'ler

Hepsi Bearer token ister (mevcut auth akışı).

### 2.1 `GET /api/net-worth/report?months=6&compareMonths=3`

Kartın **tüm** verisi tek yanıtta gelir — segment (₺/$/gr) değişimi ağ isteği atmaz.

```json
{
  "currentMonth": "2026-08",
  "isBackfilled": true,
  "units": {
    "try":  { "value": 142500.00, "changePct": 8.0,   "changeAbs": 10500.00, "symbol": "₺" },
    "usd":  { "value": 2940.29,   "changePct": -7.55, "changeAbs": -240.11,  "symbol": "$" },
    "gold": { "value": 29.81,     "changePct": -12.61,"changeAbs": -4.30,    "symbol": "gr" }
  },
  "breakdown": { "cashTry": 96400.00, "assetsTry": 46100.00 },
  "series": [
    { "monthKey": "2026-02", "try": 118000.00, "usd": 3050.12, "gold": 33.90,
      "rates": { "usdTry": 38.688, "eurTry": 41.902, "goldGramTry": 3480.83 } }
  ],
  "insight": {
    "text": "TL bakiyen büyüdü, ama alım gücün geriledi…",
    "texts": { "try": "…", "usd": "…", "gold": "…" },
    "generatedAt": "2026-08-01T06:12:44Z",
    "fromCache": true
  }
}
```

Dikkat edilecekler:

- **`changePct` ve `changeAbs` `null` olabilir** (2'den az snapshot varsa).
  Bu durumda kartta delta yerine "Karşılaştırma için 1 ay daha gerek" göster.
- **`insight` `null` olabilir** (AI erişilemedi). Kart yine de tam çalışır — AI notu
  alanını çizme, hata gösterme. `texts` aktif segmente göre seçilir (`try`/`usd`/`gold`);
  `text` TL için varsayılandır.
- `changePct` referansı **3 ay önceki** snapshot (yoksa mevcut en eski); kartta "3 ayda" yaz.
- Yüzdeler backend'de 2 haneye yuvarlanmış gelir — mobilde tekrar hesaplama/yuvarlama yapma.
- `series` kronolojik artan sıradadır; son eleman içinde bulunulan aydır (canlı değer).
- 400 `OPENING_BALANCE_REQUIRED` dönerse `OpeningBalancePrompt` durumuna geç.

### 2.2 `GET /api/net-worth/snapshots?limit=24`

Detay sayfası için ham snapshot listesi (yeniden eskiye sıralı):

```json
[
  {
    "id": "…", "monthKey": "2026-07", "capturedAt": "2026-07-31T20:59:59Z",
    "isFinal": true, "source": "backfill",
    "cashTry": 96400.00, "assetsTry": 46100.00, "netWorthTry": 142500.00,
    "netWorthUsd": 2940.29, "netWorthGold": 29.81,
    "rates": { "usdTry": 38.688, "eurTry": 41.902, "goldGramTry": 3480.83 }
  }
]
```

`source` değerleri: `live` (içinde bulunulan ay), `backfill`, `estimated`
(o ayın kur verisi yoktu, en yakın kur kullanıldı — istersen ⓘ ikonu ile belirt).

### 2.3 `POST /api/net-worth/backfill`

Tek seferlik geçmiş doldurma (en fazla 36 ay). Idempotent — tekrar çağrılırsa iş yapmaz.

- `200` → `{"status": "completed", "alreadyBackfilled": false}` (ilk kez) veya `true`
- `202` → `{"status": "processing"}` — işlem 3 sn'yi aştı; **2 sn arayla `GET /report`
  ile yokla**, rapor gelene kadar shimmer + "Geçmişin hazırlanıyor" göster.
- `400 NOT_ENOUGH_HISTORY` → kullanıcının hiç hareketi yok (açılış bakiyesi de girilmemiş).

Ne zaman tetiklenir: açılış bakiyesi kaydedildikten hemen sonra, `isBackfilled: false`
görüldüğünde bir kez.

### 2.4 `PATCH /api/auth/me/opening-balance`

```json
// istek
{ "openingBalance": 25000.00, "openingBalanceDate": "2026-01-01" }
// yanıt 200
{ "openingBalance": 25000.00, "openingBalanceDate": "2026-01-01" }
```

Yan etki: **tüm snapshot'lar silinir ve backfill damgası sıfırlanır** (tüm seri
yeniden hesaplanacak). Bu çağrıdan sonra mobil cache'i geçersiz kıl ve backfill'i
yeniden tetikle. Profil'den de düzenlenebilir olmalı.

---

## 3. Mobil dosya yerleşimi (mimari.md Bölüm 6.1)

```
lib/
├── models/
│   ├── net_worth_snapshot.dart          # fromMap/toMap, mevcut model deseni
│   ├── net_worth_report.dart
│   └── enums/purchasing_power_unit.dart # try | usd | gold
├── extensions/
│   └── purchasing_power_unit_extension.dart   # label, symbol, decimals, icon
├── services/
│   └── net_worth_service.dart           # API çağrısı + SharedPreferences cache
├── widgets/reports_page/
│   ├── purchasing_power_card.dart       # ana kart
│   ├── purchasing_power_sparkline.dart  # CustomPaint, paket yok
│   └── opening_balance_prompt.dart      # kurulum durumu
└── pages/
    └── purchasing_power_page.dart       # tam grafik + snapshot tablosu
```

Widget klasörü adı sayfa adıyla eşleşir — mevcut konvansiyon. Enum'un UI
etiketi/rengi/ikonu `lib/extensions/` altında, model dosyasında değil.

**ÖNEMLİ:** Birim dönüşümü backend'de yapılır — mobilde kur aritmetiği YAZMA.
Altın gram dönüşüm sabiti (31.1034768) mobilde varsa **kaldır**; `usd`/`gold`
değerleri yanıtta hazır gelir.

## 4. `net_worth_service.dart` (Bölüm 6.2)

```dart
class NetWorthService {
  Future<NetWorthReport> fetchReport({int months = 6, bool forceRefresh = false});
  Future<void> setOpeningBalance(double amount, DateTime date);
  Future<void> triggerBackfill();
}
```

- **Offline cache:** son başarılı yanıt `shared_preferences`'a
  `net_worth_report_cache` anahtarıyla JSON olarak yazılır (+ `cachedAt`).
  Ağ yoksa cache gösterilir, kartın üstünde "1 Ağu 09:14 itibarıyla" notu çıkar.
- **Cache geçerlilik:** aynı gün içinde tekrar istek atılmaz (`forceRefresh` hariç).
  Ay değişimi cache'i geçersiz kılar. `setOpeningBalance` sonrası cache silinir.
- HTTP timeout 8 sn; hata durumunda `NetWorthException` ile Türkçe mesaj
  (`'Alım gücü verisi alınamadı: $e'` — mevcut servis hata deseni).

## 5. Kart davranışı (Bölüm 6.3)

Reports sayfasında **en üstte**, mevcut kategori grafiklerinin üzerinde.

| Durum | Tetik | Görünüm |
|---|---|---|
| Açılış bakiyesi yok | report 400 `OPENING_BALANCE_REQUIRED` | `OpeningBalancePrompt` — tek alan + kaydet |
| Backfill sürüyor | backfill 202 / poll devam | Shimmer + "Geçmişin hazırlanıyor" |
| Veri var | report 200 | Segment seçici + değer + sparkline + AI notu |
| < 2 snapshot | `changePct == null` | Değer gösterilir, delta yerine "Karşılaştırma için 1 ay daha gerek" |
| Ağ hatası + cache | exception + cache dolu | Cache + zaman damgası notu |
| Ağ hatası, cache yok | exception + cache boş | Sessiz gizlenir (kart hiç çizilmez) — hata kutusu değil |

- **Renk semantiği birime göre değişir:** TL yükselirken yeşil; dolar/altın düşerken
  kırmızı. `AppColors` ThemeExtension'ına `gainColor` / `lossColor` eklenir
  (light + dark varyantı), widget'ta hardcoded `Color(...)` kullanılmaz.
- **Segment değişimi ağ isteği atmaz** — üç birimin verisi tek yanıtta, geçiş anlık.
- Gram altın piyasa/külçe makası nedeniyle "yaklaşık"tır — kartta "≈" ibaresi
  veya bilgi ikonu kullan (backend saf pariteden hesaplar).
- Format: gram **1 hane**, TL **0 hane**, USD **0 hane** (extension'da `decimals`).

## 6. Sparkline (Bölüm 6.4)

`fl_chart` ekleme — 6 noktalık çizgi için `CustomPaint` + `Path` yeterli.
Veri: `series[i][aktifBirim]`. Tam grafik sadece `purchasing_power_page.dart`
içinde gerekiyorsa paket orada değerlendirilir.

## 7. Test planı (Bölüm 7, mobil kısmı)

- `NetWorthReport.fromMap` — eksik `insight` (null), null `changePct`,
  tek elemanlı `series`.
- Birim format testleri (gram 1 hane, TL 0 hane, USD 0 hane).
- Widget testi: üç durumun (kurulum, veri, hata) doğru widget'ı çizmesi.

## 8. CLAUDE.md'ye eklenecek satırlar (Bölüm 10)

```markdown
- `lib/services/net_worth_service.dart` — backend'in /api/net-worth uçlarını sarar; net değeri
  TL/USD/gram altın cinsinden getirir. Yanıt SharedPreferences'ta `net_worth_report_cache`
  altında tutulur, offline'da oradan okunur. Birim dönüşümü backend'de yapılır — mobilde
  kur aritmetiği yazma.
- Kazanç/kayıp renkleri `AppColors.gainColor` / `lossColor` üzerinden alınır.
```

## 9. Kapsam dışı / sonraya

- **Aylık push bildirimi** ("Temmuz karnen hazır"): backend'de cron henüz kurulmadı.
  Mobilde şimdilik yapılacak bir şey yok; kurulunca mevcut OneSignal aboneliği kullanılacak.
- Hedefler (`goals`) net değere **dahil değildir** (çift sayım olur). İstenirse kartın
  altında ayrı bilgi satırı olarak gösterilebilir; backend'den ayrıca çekilir.

## 10. Önerilen akış (uçtan uca)

1. Reports açılır → `fetchReport()` çağrılır.
2. 400 `OPENING_BALANCE_REQUIRED` → `OpeningBalancePrompt` göster.
3. Kullanıcı bakiye + tarih girer → `setOpeningBalance()` → `triggerBackfill()`.
4. Backfill 202 ise 2 sn arayla `fetchReport(forceRefresh: true)` yokla;
   200 dönünce kartı çiz.
5. Sonraki açılışlar: aynı gün cache'ten, gün değişince tek istek.
