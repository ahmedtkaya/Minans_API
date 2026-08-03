# Alım Gücü Karnesi — Mimari Planı

Kullanıcının net değerini her ay dondurup aynı serveti **TL / USD / gram altın** cinsinden
gösteren özellik. Amaç: "bu ay 5.000 ₺ biriktirdim" cümlesinin gerçekte ne anlama geldiğini
ölçmek.

- **Backend:** FastAPI + PostgreSQL (`Minans_API`)
- **Mobil:** Flutter (`Minans`), Reports sekmesinde yeni kart + detay sayfası

---

## 1. Kapsam

| Dahil | Hariç (v1) |
|---|---|
| Aylık net değer snapshot'ı | Gün/hafta bazlı snapshot |
| TL / USD / gram altın gösterimi | Diğer para birimleri, BIST, kripto |
| Geriye dönük doldurma (backfill) | Kullanıcının elle snapshot düzenlemesi |
| Snapshot bazlı AI yorumu | Tahmin/projeksiyon |
| Açılış bakiyesi girişi | Banka entegrasyonu (open banking) |

---

## 2. Hesaplama modeli

```
netWorthTry(t) = cashTry(t) + assetsTry(t)

cashTry(t)   = openingBalance + Σ(gelir ≤ t) − Σ(gider ≤ t)
assetsTry(t) = Σ_lot ( kalanMiktar_lot(t) × birimFiyat(lot.assetType, t) )

netWorthUsd(t)      = netWorthTry(t) / usdTry(t)
netWorthGoldGram(t) = netWorthTry(t) / goldGramTry(t)
```

### 2.1 Kararlar

- **Hedefler (`goals`) net değere dahil edilmez.** Hedef birikimi zaten nakitten veya
  varlıklardan geliyor; toplarsan çift sayarsın. Kartın altında ayrı satır olarak gösterilebilir.
- **Altın gram dönüşümü:** fawazahmed0 API'si `xau` değerini **troy ons** üzerinden verir.
  `goldGramTry = xauTry / 31.1034768`. Bu sabit `app/services/market_service.py` içinde tek
  yerde tanımlanmalı — şu an mobilde hesaplanıyorsa oradan kaldırılıp backend'e taşınsın.
- **Gram altın ≠ külçe paritesi.** Piyasadaki gram altın, işçilik/makas farkıyla saf pariteden
  %2–5 sapar. Kart üzerinde "yaklaşık" ibaresi veya bilgi ikonu kullanılmalı.
- **Snapshot dondurma:** kapanmış aylar `is_final = true` ile bir daha hesaplanmaz. İçinde
  bulunulan ay her istekte canlı hesaplanır (`is_final = false`, üzerine yazılır).
- **Ay sınırı** `DEFAULT_TIMEZONE` (Europe/Istanbul) bazında; mevcut `utils.py` zaman filtresi
  yardımcıları yeniden kullanılır.

### 2.2 ⚠️ Uygulamadan önce doğrulanacak iki nokta

**(a) Varlık alımı bir gider işlemi yaratıyor mu?**
`POST /api/assets/sell` bir `asset_sale` **gelir** işlemi yaratıyor (README, "Önemli Davranışlar").
Simetrik olarak alım da bir gider işlemi yaratıyorsa formül doğru çalışır: nakit azalır, varlık
artar, net değer sabit kalır. Yaratmıyorsa **satış anında net değer yapay olarak şişer** (varlık
düşer ama nakit de gelir olarak eklenir → aynı para iki kez sayılmaz, ancak alımda nakit hiç
düşmediği için baştan eksik sayılmıştır).

- Alım gider işlemi yaratmıyorsa: ya `POST /api/assets` içine `asset_purchase` gider işlemi
  eklenecek, ya da `cashTry` hesabından `asset_sale` tipli gelirler çıkarılacak. İlki tercih edilir.

**(b) Varlık satışı geçmişi geri döndürülebilir mi?**
FIFO satış mevcut `assets` satırının miktarını yerinde azaltıyorsa, "3 ay önce kaç gram altınım
vardı" sorusu **cevaplanamaz** ve backfill imkânsız hale gelir. Gereken: lot bazlı hareket defteri.

```sql
-- Mevcut assets tablosu lot olarak kalır, satışlar ayrı tabloya yazılır
CREATE TABLE asset_lot_sales (
    id            BIGSERIAL PRIMARY KEY,
    user_id       UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    asset_id      BIGINT      NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    amount        NUMERIC(18,6) NOT NULL CHECK (amount > 0),
    unit_price    NUMERIC(18,6) NOT NULL,
    sold_at       TIMESTAMPTZ NOT NULL,
    transaction_id BIGINT REFERENCES transactions(id) ON DELETE SET NULL
);
CREATE INDEX ix_asset_lot_sales_user_date ON asset_lot_sales (user_id, sold_at);
```

Böylece `kalanMiktar_lot(t) = lot.amount − Σ(satışlar ≤ t)` ve geçmiş yeniden kurulabilir.
`asset_service.py` FIFO mantığı bu tabloya yazacak şekilde güncellenir (aynı transaction içinde).

---

## 3. Veri modeli

### 3.1 `users` tablosuna eklenecek alanlar

```sql
ALTER TABLE users
  ADD COLUMN opening_balance      NUMERIC(18,2) NOT NULL DEFAULT 0,
  ADD COLUMN opening_balance_date DATE,
  ADD COLUMN net_worth_backfilled_at TIMESTAMPTZ;
```

`opening_balance_date` null ise kullanıcı henüz açılış bakiyesi girmemiştir; mobil taraf
kartı "kurulum gerekli" durumunda gösterir.

### 3.2 `net_worth_snapshots`

```sql
CREATE TABLE net_worth_snapshots (
    id             BIGSERIAL PRIMARY KEY,
    user_id        UUID          NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    month_key      CHAR(7)       NOT NULL,          -- '2026-07'
    captured_at    TIMESTAMPTZ   NOT NULL,          -- ayın son günü (veya bugün)
    is_final       BOOLEAN       NOT NULL DEFAULT FALSE,
    source         VARCHAR(16)   NOT NULL DEFAULT 'live',  -- live | backfill

    cash_try       NUMERIC(18,2) NOT NULL,
    assets_try     NUMERIC(18,2) NOT NULL,
    net_worth_try  NUMERIC(18,2) NOT NULL,

    usd_try        NUMERIC(18,6) NOT NULL CHECK (usd_try > 0),
    eur_try        NUMERIC(18,6) NOT NULL CHECK (eur_try > 0),
    gold_gram_try  NUMERIC(18,6) NOT NULL CHECK (gold_gram_try > 0),

    created_at     TIMESTAMPTZ   NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT uq_net_worth_user_month UNIQUE (user_id, month_key)
);
CREATE INDEX ix_net_worth_user_month ON net_worth_snapshots (user_id, month_key DESC);
```

**USD/altın karşılıkları saklanmaz, türetilir.** Sadece TL değeri + o günkü kurlar saklanır;
`serializers.py` bölmeyi yapar. Böylece altın dönüşüm katsayısını sonradan düzeltirsen geçmiş
veri kendiliğinden düzelir — kolonda dondurulmuş olsaydı migration gerekirdi.

### 3.3 `market_rate_history` (global cache)

```sql
CREATE TABLE market_rate_history (
    rate_date     DATE PRIMARY KEY,
    usd_try       NUMERIC(18,6) NOT NULL,
    eur_try       NUMERIC(18,6) NOT NULL,
    gold_gram_try NUMERIC(18,6) NOT NULL,
    fetched_at    TIMESTAMPTZ   NOT NULL DEFAULT now()
);
```

Kullanıcıdan bağımsız — 1.000 kullanıcının backfill'i aynı 36 satırı paylaşır. Dış API'ye
atılan istek sayısını iki basamak düşürür.

---

## 4. Backend implementasyonu

### 4.1 Dosya yerleşimi

```
app/
├── models/net_worth_snapshot.py       # + market_rate_history.py, asset_lot_sale.py
├── schemas/net_worth.py               # Snapshot, Report, Series, OpeningBalance
├── routers/net_worth.py               # /api/net-worth/*
├── services/
│   ├── net_worth_service.py           # snapshot üretimi + rapor derleme
│   └── market_service.py              # + tarihsel kur çekimi (mevcut dosyaya eklenir)
└── main.py                            # router kaydı
```

### 4.2 `market_service.py` eklentisi

```python
GOLD_GRAMS_PER_TROY_OUNCE = Decimal("31.1034768")

async def get_rates_for_date(session, day: date) -> RateSet:
    """Önce market_rate_history, yoksa dış API + kaydet."""
```

- Endpoint deseni: `.../{YYYY-MM-DD}/v1/currencies/try.json` (CDN birincil, Cloudflare yedek).
- `httpx` timeout **5 sn**, 2 deneme, exponential backoff.
- Hafta sonu/tatil: API o güne veri döndürmezse **en yakın önceki iş günü** kullanılır; en fazla
  7 gün geriye bakılır, bulunamazsa `MarketDataUnavailable` hatası fırlatılır.
- Bugünün kuru için mevcut `GET /api/market/prices` yolu korunur, sadece cache'e de yazar.

### 4.3 `net_worth_service.py` sözleşmesi

```python
async def ensure_snapshots(session, user_id: UUID) -> None:
    """Kullanıcının ilk hareketinden bu yana eksik kapanmış ayları doldurur. Idempotent."""

async def compute_snapshot(session, user_id: UUID, as_of: datetime,
                           rates: RateSet) -> SnapshotValues:
    """Tek bir an için cash + assets hesabı. DB'ye yazmaz — saf fonksiyon, test edilebilir."""

async def build_report(session, user_id: UUID, months: int = 6) -> NetWorthReport:
    """ensure_snapshots + içinde bulunulan ayın canlı hesabı + delta'lar."""
```

**Idempotency:** yazma `INSERT ... ON CONFLICT (user_id, month_key) DO UPDATE WHERE
NOT net_worth_snapshots.is_final` ile yapılır. Dondurulmuş ay asla üzerine yazılmaz.

**Eşzamanlılık:** aynı kullanıcı iki cihazdan aynı anda istek atarsa `ensure_snapshots`
başında `SELECT ... FOR UPDATE` ile `users` satırı kilitlenir; unique constraint zaten
ikinci yazmayı engeller.

**Performans:** `compute_snapshot` her ay için ayrı sorgu atmak yerine tek seferde
kümülatif toplam alır:

```sql
SELECT date_trunc('month', occurred_at AT TIME ZONE 'Europe/Istanbul') AS m,
       SUM(CASE WHEN type = 'income' THEN amount ELSE -amount END) AS delta
FROM transactions WHERE user_id = :uid GROUP BY 1 ORDER BY 1;
```
Python tarafında kümülatif toplanır → 36 ay için 1 sorgu, N sorgu değil.

### 4.4 Endpoint'ler

| Metot | Yol | Açıklama |
|---|---|---|
| `GET` | `/api/net-worth/report?months=6` | Kartın tüm verisi (üç birim birden) |
| `GET` | `/api/net-worth/snapshots?limit=24` | Ham snapshot listesi (detay sayfası) |
| `POST` | `/api/net-worth/backfill` | Tek seferlik geçmiş doldurma, idempotent |
| `PATCH` | `/api/auth/me/opening-balance` | Açılış bakiyesi + tarihi |

Mevcut `stats` router'ına eklemek yerine ayrı router: bu grup yazma da yapıyor ve kendi
domain servisi var. Router prefix'i `/api/net-worth`, tag `net-worth`.

### 4.5 Yanıt sözleşmesi

`GET /api/net-worth/report?months=6` → `200`

```json
{
  "currentMonth": "2026-07",
  "isBackfilled": true,
  "units": {
    "try":  { "value": 142500.00, "changePct": 8.0,   "changeAbs": 10500.00,  "symbol": "₺" },
    "usd":  { "value": 2940.29,   "changePct": -7.55, "changeAbs": -240.11,   "symbol": "$" },
    "gold": { "value": 29.81,     "changePct": -12.61,"changeAbs": -4.30,     "symbol": "gr" }
  },
  "breakdown": { "cashTry": 96400.00, "assetsTry": 46100.00 },
  "series": [
    { "monthKey": "2026-02", "try": 118000.00, "usd": 3050.12, "gold": 33.90,
      "rates": { "usdTry": 38.688, "eurTry": 41.902, "goldGramTry": 3480.83 } }
  ],
  "insight": {
    "text": "TL bakiyen büyüdü, ama alım gücün geriledi…",
    "generatedAt": "2026-08-01T06:12:44Z",
    "fromCache": true
  }
}
```

- `changePct` referansı: **3 ay önceki** snapshot (yoksa mevcut en eski). Kartta "3 ayda" yazdığı
  için sabitlenmeli; `?compareMonths=3` ile parametrik yapılabilir.
- Yüzdeler backend'de yuvarlanır (2 hane) — mobil tarafta float artefaktı görünmesin.
- Hata formatı mevcut `errors.py` sözleşmesine uyar: `{"error": {"code", "message"}}`.
  Yeni kodlar: `OPENING_BALANCE_REQUIRED`, `MARKET_DATA_UNAVAILABLE`, `NOT_ENOUGH_HISTORY`.

### 4.6 AI yorumu

Mevcut `groq_service.py` ve `ai_insights` tablosu yeniden kullanılır:

- `ai_insights` tablosuna `kind VARCHAR(24) NOT NULL DEFAULT 'spending'` kolonu eklenir;
  yeni kayıtlar `kind = 'net_worth'`.
- Cache anahtarı **günlük değil aylık**: `date_key = month_key`. Ay içinde tek analiz.
- Unique index: `(user_id, kind, date_key)`.
- Prompt girdisi ham işlem listesi değil, **snapshot serisi** (6 satır) + breakdown. Token
  maliyeti neredeyse sıfır, halüsinasyon riski düşük.
- Prompt üç birim için üç ayrı cümle ister, JSON döner:
  `{"try": "...", "usd": "...", "gold": "..."}`. Mobil taraf aktif sekmeye göre gösterir.
- Groq erişilemezse yorum `null` döner; **kart yine de çalışır** — AI zorunlu bağımlılık değil.

---

## 5. Backfill stratejisi

Feature'ın ilk açılışta boş görünmesi benimsenmesini öldürür. Bu yüzden geçmiş doldurulur.

1. Kullanıcının en eski hareketi bulunur (`transactions.occurred_at`, `assets.purchased_at`,
   `opening_balance_date` içinden en küçüğü).
2. O aydan bugüne kadar her ay için ayın **son günü** hedeflenir.
3. `market_rate_history` toplu doldurulur (eksik günler için dış API, sıralı, 200 ms aralıklı).
4. Her ay için `compute_snapshot` çalışır, `source = 'backfill'` ile yazılır.
5. `users.net_worth_backfilled_at` damgalanır; ikinci kez çalıştırılmaz.

**Sınırlar:** en fazla 36 ay geriye gidilir. İşlem 3 saniyeyi aşarsa `202 Accepted` +
`{"status": "processing"}` döner, mobil taraf 2 sn arayla `GET /report` ile yoklar.
Kur API'si tarihsel veriyi vermezse o ay `source = 'estimated'` ile en yakın mevcut kur
kullanılır ve yanıtta işaretlenir.

---

## 6. Mobil implementasyonu

### 6.1 Dosyalar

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

Widget klasörü adı sayfa adıyla eşleşir — mevcut konvansiyon. Enum'un UI etiketi/rengi/ikonu
`lib/extensions/` altında, model dosyasında değil.

### 6.2 `net_worth_service.dart`

```dart
class NetWorthService {
  Future<NetWorthReport> fetchReport({int months = 6, bool forceRefresh = false});
  Future<void> setOpeningBalance(double amount, DateTime date);
  Future<void> triggerBackfill();
}
```

- **Offline cache:** son başarılı yanıt `shared_preferences`'a `net_worth_report_cache`
  anahtarıyla JSON olarak yazılır (+ `cachedAt`). Ağ yoksa cache gösterilir, kartın üstünde
  "1 Ağu 09:14 itibarıyla" notu çıkar.
- **Cache geçerlilik:** aynı gün içinde tekrar istek atılmaz (`forceRefresh` hariç). Ay değişimi
  cache'i geçersiz kılar.
- HTTP timeout 8 sn; hata durumunda `NetWorthException` ile Türkçe mesaj
  (`'Alım gücü verisi alınamadı: $e'` — mevcut servis hata deseni).

### 6.3 Kart davranışı

Reports sayfasında **en üstte**, mevcut kategori grafiklerinin üzerinde. Gerekçe: alttaki
grafikler "nereye harcadın", bu kart "harcamadığın kısma ne oldu" sorusunu cevaplıyor.

Durumlar:

| Durum | Görünüm |
|---|---|
| Açılış bakiyesi yok | `OpeningBalancePrompt` — tek alan + kaydet |
| Backfill sürüyor | Shimmer + "Geçmişin hazırlanıyor" |
| Veri var | Segment seçici + değer + sparkline + AI notu |
| < 2 snapshot | Değer gösterilir, delta yerine "Karşılaştırma için 1 ay daha gerek" |
| Ağ hatası + cache | Cache + zaman damgası notu |
| Ağ hatası, cache yok | Sessiz gizlenir (kart hiç çizilmez) — hata kutusu değil |

**Renk semantiği birime göre değişir:** TL yükselirken yeşil, dolar/altın düşerken kırmızı.
`AppColors` ThemeExtension'ına `gainColor` / `lossColor` eklenir (light + dark varyantı),
widget'ta hardcoded `Color(...)` kullanılmaz.

Segment değişimi **ağ isteği atmaz** — üç birimin verisi tek yanıtta gelir, geçiş anlıktır.

### 6.4 Sparkline

`fl_chart` eklemeye değmez; 6 noktalık çizgi için `CustomPaint` + `Path` yeterli. Tam grafik
sadece `purchasing_power_page.dart` içinde gerekiyorsa paket orada değerlendirilir.

### 6.5 Bildirim kancası

Ayın 1'i sabah 09:00 → OneSignal panel kampanyası yerine backend tetikli push:
`"Temmuz karnen hazır"`. Mevcut `push_subscriptions` tablosu ve `POST /api/push/*`
altyapısı kullanılır. Aylık cron (APScheduler veya harici scheduler) snapshot'ı üretip
push atar — kullanıcının uygulamayı açmasına gerek kalmadan veri hazır olur.

---

## 7. Test planı

**Backend (pytest + async fixtures):**

- `compute_snapshot` saf fonksiyon testleri: sadece nakit, sadece varlık, karışık, sıfır bakiye.
- FIFO + `asset_lot_sales` ile "3 ay önce kaç gram" reconstruction doğruluğu.
- Ay sınırı: 31 Temmuz 23:59 Europe/Istanbul işlemi Temmuz'a, 1 Ağustos 00:01 Ağustos'a düşmeli.
- `ensure_snapshots` idempotency: iki kez çağır, snapshot sayısı değişmemeli.
- `is_final = true` snapshot üzerine yazılmadığının doğrulanması.
- Kur API'si 500 dönerse `MARKET_DATA_UNAVAILABLE`, cache varsa cache'ten okuma.
- Kullanıcı izolasyonu: B kullanıcısının snapshot'ına A ile erişim → `404`.

**Mobil:**

- `NetWorthReport.fromMap` — eksik `insight`, null `changePct`, tek elemanlı `series`.
- Birim dönüşüm/format testleri (gram 1 hane, TL 0 hane, USD 0 hane).
- Widget testi: üç durumun (kurulum, veri, hata) doğru widget'ı çizmesi.

---

## 8. Aşamalı teslim

| Faz | İçerik | Bağımlılık |
|---|---|---|
| **0** | Bölüm 2.2'deki iki belirsizliğin doğrulanması, gerekirse `asset_lot_sales` + alım gider işlemi | — |
| **1** | Şema migration'ları, `market_rate_history`, tarihsel kur çekimi | Faz 0 |
| **2** | `net_worth_service` + `GET /report` + `PATCH /opening-balance` | Faz 1 |
| **3** | Mobil kart, segment seçici, sparkline, offline cache | Faz 2 |
| **4** | Backfill endpoint + mobil tetikleme | Faz 2 |
| **5** | AI yorumu (`kind = 'net_worth'`) | Faz 2 |
| **6** | Aylık cron + push bildirimi, detay sayfası | Faz 3 |

Faz 3'ten sonra özellik kullanılabilir durumda; 4–6 iyileştirme.

---

## 9. Riskler

| Risk | Etki | Önlem |
|---|---|---|
| Varlık geçmişi yeniden kurulamıyor (2.2b) | Backfill imkânsız, feature boş açılır | Faz 0'da netleştir, gerekirse lot ledger'ı ekle |
| Kur API'si tarihsel veri vermiyor | Geçmiş eksik | `estimated` işaretiyle en yakın kur, yanıtta belirt |
| Açılış bakiyesi yanlış girilir | Tüm net değer kayar | Profil'den düzenlenebilir + düzenleme sonrası `is_final` sıfırlanıp yeniden hesap |
| Kullanıcı serveti düşünce moral bozukluğu | Kullanım düşer | Yorum dili suçlayıcı değil açıklayıcı olmalı — "kötü yönettin" değil "kur böyle hareket etti" |
| Backfill kur API'sini yorar | Rate limit | Global `market_rate_history` cache + istekler arası 200 ms |

---

## 10. CLAUDE.md'ye eklenecek satırlar

```markdown
- `lib/services/net_worth_service.dart` — backend'in /api/net-worth uçlarını sarar; net değeri
  TL/USD/gram altın cinsinden getirir. Yanıt SharedPreferences'ta `net_worth_report_cache`
  altında tutulur, offline'da oradan okunur. Birim dönüşümü backend'de yapılır — mobilde
  kur aritmetiği yazma.
- Kazanç/kayıp renkleri `AppColors.gainColor` / `lossColor` üzerinden alınır.
```
