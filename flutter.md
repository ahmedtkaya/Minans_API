# Minans — Flutter İstemci Entegrasyon Rehberi

Bu doküman, Flutter istemcisini **Minans REST API** backend'ine bağlamak için gereken tüm
istek/yanıt detaylarını içerir. Backend, Firebase (Auth + Firestore) yerine **JWT + PostgreSQL**
kullanır. Amaç: `lib/services/` katmanını Firestore yerine bu API'ye bağlamak.

> Tüm request/response şekilleri backend'de implemente edilen halleriyle **birebir** aynıdır.

---

## 0. Hızlı Başlangıç

1. `API_BASE_URL`'i ayarla (Bölüm 1).
2. `flutter_secure_storage` ile access/refresh token sakla.
3. Korumalı her isteğe `Authorization: Bearer <accessToken>` ekle.
4. `401 token-expired` gelince `/api/auth/refresh` ile yenile, isteği bir kez tekrarla.
5. `StreamBuilder` → `FutureBuilder` / pull-to-refresh (Bölüm 15).

### Gerekli paketler (`pubspec.yaml`)
```yaml
dependencies:
  http: ^1.2.0                  # veya dio: ^5.4.0
  flutter_secure_storage: ^9.0.0
```

---

## 1. Base URL Yapılandırması

API `uvicorn` ile **8000** portunda çalışır (`uvicorn app.main:app --host 0.0.0.0 --port 8000`).

| Ortam | Base URL |
|-------|----------|
| Android emülatör | `http://10.0.2.2:8000` |
| iOS simülatör | `http://localhost:8000` |
| Fiziksel cihaz (aynı ağ) | `http://<bilgisayar-LAN-IP>:8000` |
| Uzak sunucu | `http://89.47.113.79:8000` |

```dart
// lib/config/api_config.dart
class ApiConfig {
  // flutter run --dart-define=API_BASE_URL=http://89.47.113.79:8000
  static const String baseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000',
  );
  static const Duration timeout = Duration(seconds: 30);
}
```

> **Not (HTTP cleartext):** Prod'da HTTPS (reverse proxy) önerilir. Geliştirmede düz HTTP kullanacaksan:
> - Android: `android/app/src/main/AndroidManifest.xml` → `<application android:usesCleartextTraffic="true" ...>`
> - iOS: `Info.plist` → `NSAppTransportSecurity` > `NSAllowsArbitraryLoads = true` (yalnızca geliştirme).

---

## 2. Ortak Konvansiyonlar

- **Content-Type:** `application/json` (gövdeli tüm isteklerde).
- **Tarih:** ISO 8601 UTC (`2026-07-07T12:00:00Z`). Dart'ta gönderirken:
  `dateTime.toUtc().toIso8601String()` → `"2026-07-07T12:00:00.000Z"` (backend kabul eder).
  Okurken: `DateTime.parse(json['date']).toLocal()`.
- **Para/miktar:** JSON'da **sayı** döner. Dart'ta `(json['amount'] as num).toDouble()`.
- **Kimlik:** korumalı endpoint'ler `Authorization: Bearer <accessToken>` ister; eksik/geçersizse `401`.
- **İzolasyon:** kullanıcı yalnızca kendi verisine erişir; başkasınınki `404`.

### Hata formatı (tüm hatalar)
```json
{ "error": { "code": "email-already-in-use", "message": "Bu e-posta zaten kullanımda." } }
```
- `code`: makine-okur (switch/case için).
- `message`: **Türkçe**, doğrudan kullanıcıya gösterilebilir.
- Validasyon hatası (422): `code = "validation-error"`.

```dart
// lib/services/api_exception.dart
class ApiException implements Exception {
  final int statusCode;
  final String code;
  final String message;
  ApiException(this.statusCode, this.code, this.message);

  factory ApiException.fromResponse(int status, Map<String, dynamic> body) {
    final err = body['error'] as Map<String, dynamic>?;
    return ApiException(
      status,
      err?['code']?.toString() ?? '$status',
      err?['message']?.toString() ?? 'Bilinmeyen hata',
    );
  }

  @override
  String toString() => message;
}
```

---

## 3. Enum / Sabit Değerler

İstemci bu string değerleri **birebir** göndermeli/beklemeli.

| Alan | Değerler |
|------|----------|
| `transaction.type` | `income` \| `expense` |
| `transaction.category` | `food`, `shopping`, `transport`, `entertainment`, `health`, `other`, `creditcard`, `savings`, `salary`, `bonus`, `asset_sale` (sistem) |
| `card.bank` | `garantiBbva`, `vakifbank`, `halkbank`, `isbank`, `yapikredi`, `akbank`, `ziraatbank`, `denizbank`, `finansbank`, `teb`, `sekerbank`, `ingbank`, `hsbc`, `kuveytturk`, `albaraka`, `other` |
| `card.cardType` | `debit` \| `credit` |
| `asset.type` | `gold` \| `usd` \| `eur` |
| `asset.transactionType` | `buy` \| `sell` |
| `aiInsight.type` | `warning` \| `suggestion` \| `positive` \| `trend` |
| Zaman filtresi (`filter=`) | `today` \| `week` \| `month` \| `year` |

---

## 4. Token Saklama + API Client (Dart)

Refresh mantığını içeren, yeniden kullanılabilir bir HTTP sarmalayıcı:

```dart
// lib/services/token_storage.dart
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class TokenStorage {
  static const _storage = FlutterSecureStorage();
  static const _kAccess = 'access_token';
  static const _kRefresh = 'refresh_token';

  Future<void> save(String access, String refresh) async {
    await _storage.write(key: _kAccess, value: access);
    await _storage.write(key: _kRefresh, value: refresh);
  }

  Future<String?> get accessToken => _storage.read(key: _kAccess);
  Future<String?> get refreshToken => _storage.read(key: _kRefresh);
  Future<void> clear() async => _storage.deleteAll();
}
```

```dart
// lib/services/api_client.dart
import 'dart:convert';
import 'package:http/http.dart' as http;
import '../config/api_config.dart';
import 'api_exception.dart';
import 'token_storage.dart';

class ApiClient {
  final _tokens = TokenStorage();
  final _http = http.Client();

  Uri _uri(String path, [Map<String, dynamic>? query]) {
    final q = query?.map((k, v) => MapEntry(k, v?.toString()))
      ..removeWhere((_, v) => v == null);
    return Uri.parse('${ApiConfig.baseUrl}$path')
        .replace(queryParameters: (q?.isEmpty ?? true) ? null : q);
  }

  Future<Map<String, String>> _headers({bool auth = true}) async {
    final h = {'Content-Type': 'application/json'};
    if (auth) {
      final t = await _tokens.accessToken;
      if (t != null) h['Authorization'] = 'Bearer $t';
    }
    return h;
  }

  /// Ana istek metodu. 401 token-expired olursa bir kez refresh + retry dener.
  Future<dynamic> request(
    String method,
    String path, {
    Map<String, dynamic>? query,
    Object? body,
    bool auth = true,
    bool _retried = false,
  }) async {
    final res = await _send(method, path, query: query, body: body, auth: auth);

    if (res.statusCode == 401 && auth && !_retried) {
      final refreshed = await _tryRefresh();
      if (refreshed) {
        return request(method, path,
            query: query, body: body, auth: auth, _retried: true);
      }
    }

    final decoded = res.body.isEmpty ? null : jsonDecode(res.body);
    if (res.statusCode >= 200 && res.statusCode < 300) return decoded;
    throw ApiException.fromResponse(
      res.statusCode, decoded is Map<String, dynamic> ? decoded : {},
    );
  }

  Future<http.Response> _send(String method, String path,
      {Map<String, dynamic>? query, Object? body, bool auth = true}) async {
    final uri = _uri(path, query);
    final headers = await _headers(auth: auth);
    final payload = body == null ? null : jsonEncode(body);
    switch (method) {
      case 'GET':
        return _http.get(uri, headers: headers).timeout(ApiConfig.timeout);
      case 'POST':
        return _http.post(uri, headers: headers, body: payload).timeout(ApiConfig.timeout);
      case 'PATCH':
        return _http.patch(uri, headers: headers, body: payload).timeout(ApiConfig.timeout);
      case 'DELETE':
        return _http.delete(uri, headers: headers, body: payload).timeout(ApiConfig.timeout);
      default:
        throw ArgumentError('Desteklenmeyen method: $method');
    }
  }

  Future<bool> _tryRefresh() async {
    final rt = await _tokens.refreshToken;
    if (rt == null) return false;
    final res = await _send('POST', '/api/auth/refresh',
        body: {'refreshToken': rt}, auth: false);
    if (res.statusCode != 200) {
      await _tokens.clear();
      return false;
    }
    final data = jsonDecode(res.body);
    await _tokens.save(data['accessToken'], data['refreshToken']);
    return true;
  }

  // Kısayollar
  Future<dynamic> get(String p, {Map<String, dynamic>? query}) =>
      request('GET', p, query: query);
  Future<dynamic> post(String p, {Object? body, bool auth = true}) =>
      request('POST', p, body: body, auth: auth);
  Future<dynamic> patch(String p, {Object? body}) =>
      request('PATCH', p, body: body);
  Future<dynamic> delete(String p, {Object? body}) =>
      request('DELETE', p, body: body);
}
```

---

## 5. Auth (Bölüm 3)

| Method | Path | Auth | Firestore karşılığı |
|--------|------|:----:|---------------------|
| POST | `/api/auth/register` | ✗ | AuthService.register |
| POST | `/api/auth/login` | ✗ | AuthService.login |
| POST | `/api/auth/refresh` | ✗ | — |
| POST | `/api/auth/logout` | ✗ | AuthService.signOut |
| GET | `/api/auth/me` | ✓ | getCurrentUserModel |
| POST | `/api/auth/change-password` | ✓ | AuthService.changePassword |
| DELETE | `/api/auth/account` | ✓ | AuthService.deleteAccount |

### POST `/api/auth/register` → `201`
**İstek**
```json
{ "firstName": "Ahmet", "lastName": "Kaya", "email": "atkaya03@gmail.com", "password": "en az 6 karakter" }
```
**Yanıt**
```json
{
  "user": { "id": "uuid", "firstName": "Ahmet", "lastName": "Kaya", "email": "atkaya03@gmail.com" },
  "accessToken": "jwt...",
  "refreshToken": "jwt..."
}
```
**Hatalar:** `409 email-already-in-use`, `400 invalid-email`, `400 weak-password`.

### POST `/api/auth/login` → `200`
```json
{ "email": "atkaya03@gmail.com", "password": "..." }
```
Yanıt register ile aynı. **Hatalar:** `401 invalid-credential`, `404 user-not-found`, `429 too-many-requests`.

### POST `/api/auth/refresh` → `200`
```json
{ "refreshToken": "jwt..." }   →   { "accessToken": "...", "refreshToken": "..." }
```
> Refresh **rotasyonludur**: eski refresh token geçersiz olur, yenisini sakla.

### POST `/api/auth/logout` → `204`
```json
{ "refreshToken": "jwt..." }
```
> Ek olarak OneSignal aboneliğini çöz (Bölüm 14) ve `TokenStorage.clear()` çağır.

### GET `/api/auth/me` → `200`
```json
{ "id": "uuid", "firstName": "Ahmet", "lastName": "Kaya", "email": "atkaya03@gmail.com" }
```

### POST `/api/auth/change-password` → `200`
```json
{ "currentPassword": "...", "newPassword": "en az 6 karakter" }   →   { "accessToken": "...", "refreshToken": "..." }
```
**Hatalar:** `400 invalid-current-password`, `400 weak-password`, `400 same-password`, `401 unauthorized`.
> Şifre değişince kullanıcının **tüm refresh token'ları iptal edilir** (diğer cihazlar oturumdan düşer).
> Yanıttaki yeni token çiftini `TokenStorage`'a yaz — eski refresh token artık geçersizdir.

### DELETE `/api/auth/account` → `204`
```json
{ "confirmation": "delete" }
```
Kullanıcı ve tüm verileri (işlemler, hedefler, varlıklar, kartlar, oturumlar vb.) **kalıcı olarak** silinir.
**Hatalar:** `400 invalid-confirmation` (onay metni "delete" değilse), `401 unauthorized`.
> Modal'de kullanıcıdan `delete` yazması istenir; input değeri `confirmation` alanında gönderilir
> (backend büyük/küçük harfe ve baştaki/sondaki boşluğa toleranslıdır). `204` dönünce
> `TokenStorage.clear()` çağır ve login ekranına yönlendir — hesap silindiği için tüm token'lar zaten geçersizdir.

### Dart — AuthService
```dart
// lib/services/auth_service.dart
import 'api_client.dart';
import 'token_storage.dart';

class AuthService {
  final _api = ApiClient();
  final _tokens = TokenStorage();

  Future<Map<String, dynamic>> register({
    required String firstName,
    required String lastName,
    required String email,
    required String password,
  }) async {
    final data = await _api.post('/api/auth/register', auth: false, body: {
      'firstName': firstName,
      'lastName': lastName,
      'email': email,
      'password': password,
    });
    await _tokens.save(data['accessToken'], data['refreshToken']);
    return data['user'];
  }

  Future<Map<String, dynamic>> login(String email, String password) async {
    final data = await _api.post('/api/auth/login',
        auth: false, body: {'email': email, 'password': password});
    await _tokens.save(data['accessToken'], data['refreshToken']);
    return data['user'];
  }

  Future<void> logout() async {
    final rt = await _tokens.refreshToken;
    if (rt != null) {
      try {
        await _api.post('/api/auth/logout', auth: false, body: {'refreshToken': rt});
      } catch (_) {}
    }
    await _tokens.clear();
  }

  /// Hesabı kalıcı olarak siler. [confirmation] modal'deki input değeridir ("delete").
  Future<void> deleteAccount(String confirmation) async {
    await _api.delete('/api/auth/account', body: {'confirmation': confirmation});
    await _tokens.clear(); // otomatik çıkış
  }

  Future<Map<String, dynamic>> me() async => await _api.get('/api/auth/me');
  Future<bool> get isLoggedIn async => (await _tokens.accessToken) != null;
}
```

> **Hata kodu → Türkçe mesaj:** `catch (ApiException e)` içinde `e.message` doğrudan gösterilebilir.
> Özel akış gerekiyorsa `e.code` ile switch yap (ör. `email-already-in-use` → kayıt ekranında alanı işaretle).

---

## 6. İşlemler / Transactions (Bölüm 6)

| Method | Path | Auth | Firestore |
|--------|------|:----:|-----------|
| GET | `/api/transactions` | ✓ | watchTransactions |
| POST | `/api/transactions` | ✓ | addTransaction |
| GET | `/api/transactions/:id` | ✓ | — |
| PATCH | `/api/transactions/:id` | ✓ | (yeni) |
| DELETE | `/api/transactions/:id` | ✓ | deleteTransaction |

### GET `/api/transactions` → `200`
**Query (opsiyonel):** `filter=today|week|month|year`, `from`/`to` (ISO), `type=income|expense`,
`limit` (varsayılan 50, maks 200), `offset`.
```json
[
  { "id": "uuid", "amount": 250.00, "type": "expense", "category": "food",
    "note": "Market", "cardId": "uuid | null",
    "date": "2026-07-07T12:00:00Z", "createdAt": "2026-07-07T12:00:05Z" }
]
```

### POST `/api/transactions` → `201`
```json
{ "amount": 250.00, "type": "expense", "category": "food",
  "note": "Market", "cardId": "uuid | null", "date": "2026-07-07T12:00:00Z" }
```
- `cardId` yoksa/`null` ise **nakit** kabul edilir.
- `cardId` verilirse o kartın kullanıcıya ait olması doğrulanır (aksi halde `400`).

### PATCH `/api/transactions/:id` → `200`
Yalnızca gönderilen alanlar güncellenir (hepsi opsiyonel): `amount`, `type`, `category`, `note`, `cardId`, `date`.

### DELETE `/api/transactions/:id` → `204`

### Dart — model + service
```dart
// lib/models/transaction_model.dart
class TransactionModel {
  final String id;
  final double amount;
  final String type;      // income | expense
  final String category;
  final String? note;
  final String? cardId;   // null => nakit
  final DateTime date;
  final DateTime? createdAt;

  TransactionModel({
    required this.id, required this.amount, required this.type,
    required this.category, this.note, this.cardId,
    required this.date, this.createdAt,
  });

  factory TransactionModel.fromJson(Map<String, dynamic> j) => TransactionModel(
        id: j['id'],
        amount: (j['amount'] as num).toDouble(),
        type: j['type'],
        category: j['category'],
        note: j['note'],
        cardId: j['cardId'],
        date: DateTime.parse(j['date']),
        createdAt: j['createdAt'] != null ? DateTime.parse(j['createdAt']) : null,
      );

  Map<String, dynamic> toCreateJson() => {
        'amount': amount,
        'type': type,
        'category': category,
        if (note != null) 'note': note,
        'cardId': cardId,
        'date': date.toUtc().toIso8601String(),
      };
}
```
```dart
// lib/services/transaction_service.dart
import 'api_client.dart';
import '../models/transaction_model.dart';

class TransactionService {
  final _api = ApiClient();

  Future<List<TransactionModel>> list({
    String? filter, String? type, int? limit, int? offset,
  }) async {
    final data = await _api.get('/api/transactions', query: {
      'filter': filter, 'type': type, 'limit': limit, 'offset': offset,
    });
    return (data as List).map((e) => TransactionModel.fromJson(e)).toList();
  }

  Future<TransactionModel> add(TransactionModel tx) async =>
      TransactionModel.fromJson(await _api.post('/api/transactions', body: tx.toCreateJson()));

  Future<void> delete(String id) async => _api.delete('/api/transactions/$id');
}
```

---

## 7. Dashboard / İstatistikler (Bölüm 7)

Tümü `✓ Auth`. Çoğu opsiyonel `?filter=today|week|month|year` alır. Başlangıç tarihi
**sunucuda** (Europe/Istanbul) hesaplanır — istemci sadece `filter` gönderir.

| Method | Path | Yanıt | Firestore |
|--------|------|-------|-----------|
| GET | `/api/stats/balance?filter=` | `{ "balance": 12500.50 }` | getTotalBalance / getFilteredBalance |
| GET | `/api/stats/monthly-change` | `{ "changePercent": 12.5 }` | getMonthlyChangePercent |
| GET | `/api/stats/income-expense?filter=` | `{ "income": 30000, "expense": 18450 }` | getIncomeExpense |
| GET | `/api/stats/expense-by-category?filter=` | `{ "food": 4200, "transport": 1500 }` | getExpenseByCategory / getTopCategories |
| GET | `/api/stats/expense-by-card?filter=` | `{ "<cardId>": 3200, "cash": 1500 }` | getExpenseByCard |
| GET | `/api/stats/total-expense?filter=` | `{ "totalExpense": 18450 }` | getTotalExpense |
| GET | `/api/stats/expense-trend?filter=` | `{ "buckets": [0, 120.5, 340, 900] }` | getExpenseTrend |
| GET | `/api/stats/summary?filter=` | birleşik (aşağıda) | (dashboard tek çağrı) |

**`/api/stats/summary?filter=month`** — dashboard için tek istek (önerilen):
```json
{
  "balance": 12500.50,
  "monthlyChangePercent": 12.5,
  "income": 30000.00,
  "expense": 18450.00,
  "expenseByCategory": { "food": 4200.00 },
  "expenseByCard": { "cash": 1500.00 },
  "expenseTrend": [0, 120.5, 340.0, 900.0]
}
```
- `expense-by-card`: `card_id` null olan giderler `"cash"` anahtarında toplanır.
- `expense-trend`: 4 elemanlı dizi; bugüne uzaklığa göre kova (`<=7g → index 3`, `<=14 → 2`, `<=21 → 1`, aksi `0`).

```dart
// lib/services/stats_service.dart
import 'api_client.dart';

class StatsService {
  final _api = ApiClient();

  Future<Map<String, dynamic>> summary({String filter = 'month'}) async =>
      await _api.get('/api/stats/summary', query: {'filter': filter});

  Future<double> balance({String? filter}) async {
    final d = await _api.get('/api/stats/balance', query: {'filter': filter});
    return (d['balance'] as num).toDouble();
  }

  Future<Map<String, double>> expenseByCategory({String filter = 'month'}) async {
    final d = await _api.get('/api/stats/expense-by-category', query: {'filter': filter});
    return (d as Map).map((k, v) => MapEntry(k as String, (v as num).toDouble()));
  }

  Future<List<double>> expenseTrend({String filter = 'month'}) async {
    final d = await _api.get('/api/stats/expense-trend', query: {'filter': filter});
    return (d['buckets'] as List).map((e) => (e as num).toDouble()).toList();
  }
}
```

---

## 8. Hedef Birikimler / Goals (Bölüm 8)

TL bazlı birikim hedefleri: her hedefin adı, ikonu, hedef tutarı ve biriken tutarı vardır;
`progress` yüzdesi sunucuda hesaplanır (ör. ₺60.000 / ₺100.000 → `60.0`).

| Method | Path | Auth |
|--------|------|:----:|
| GET | `/api/goals` | ✓ |
| POST | `/api/goals` | ✓ |
| GET | `/api/goals/:id` | ✓ |
| PATCH | `/api/goals/:id` | ✓ |
| DELETE | `/api/goals/:id` | ✓ |
| POST | `/api/goals/:id/contributions` | ✓ |
| GET | `/api/goals/:id/contributions` | ✓ |

### POST `/api/goals` → `201`
```json
{ "name": "Acil Durum Fonu", "icon": "shield", "targetAmount": 100000, "currentAmount": 60000 }
```
> `icon` opsiyoneldir (varsayılan `"savings"`); istemci etiketi ikona eşler (`shield`, `umbrella`, `laptop`, ...).
> `currentAmount` opsiyoneldir (varsayılan `0`); verilirse "Başlangıç birikimi" notuyla katkı olarak kaydedilir.

**Yanıt (`GoalOut` — GET/PATCH/contributions da aynı şekli döner)**
```json
{ "id": "uuid", "name": "Acil Durum Fonu", "icon": "shield",
  "targetAmount": 100000, "currentAmount": 60000, "progress": 60.0, "completed": false,
  "createdAt": "2026-07-13T12:00:00Z", "updatedAt": "2026-07-13T12:00:00Z" }
```

### PATCH `/api/goals/:id` → `200`
```json
{ "name": "Acil Fon", "icon": "shield", "targetAmount": 120000 }
```
> Alanların hepsi opsiyoneldir; yalnızca gönderilenler güncellenir.

### POST `/api/goals/:id/contributions` → `201` — para ekle / çek
```json
{ "amount": 5000, "note": "Maaş günü birikimi" }
```
> Pozitif `amount` ekler, negatif çeker. Birikim eksiye düşerse `400 insufficient-savings`.
> Yanıt güncellenmiş `GoalOut` nesnesidir.

### GET `/api/goals/:id/contributions` → `200`
```json
[ { "id": "uuid", "goalId": "uuid", "amount": 5000, "note": "Maaş günü birikimi",
    "createdAt": "2026-07-13T12:00:00Z" } ]
```
> `limit` (varsayılan 50, max 200) ve `offset` query parametreleri desteklenir.

---

## 9. Varlıklar / Assets (Bölüm 9) — FIFO satış

| Method | Path | Auth | Firestore |
|--------|------|:----:|-----------|
| GET | `/api/assets` | ✓ | getAssets |
| POST | `/api/assets` | ✓ | addAsset |
| POST | `/api/assets/sell` | ✓ | sellAsset |
| GET | `/api/assets/total-value` | ✓ | getTotalAssetValue |
| GET | `/api/assets/monthly-stats` | ✓ | getMonthlyAssetStats |

### GET `/api/assets` → `200`
```json
[ { "id": "uuid", "type": "gold", "quantity": 10.5, "buyPrice": 2450.00,
    "transactionType": "buy", "date": "2026-06-01T00:00:00Z" } ]
```

### POST `/api/assets` (alış) → `201`
```json
{ "type": "gold", "quantity": 10.5, "buyPrice": 2450.00, "date": "2026-06-01T00:00:00Z" }
```
> `transactionType` sunucuda `buy` olarak set edilir.

### POST `/api/assets/sell` → `200` — **kritik iş mantığı sunucuda**
```json
{ "type": "gold", "sellQuantity": 5.0, "sellPrice": 2600.00 }
```
**Yanıt**
```json
{ "soldQuantity": 5.0, "soldPrice": 2600.00, "incomeTransactionId": "uuid" }
```
Sunucu tek atomik transaction'da: en eski alıştan FIFO düşer, `sell` kaydı ekler ve
**otomatik `asset_sale` gelir işlemi** oluşturur (istemci ayrıca transaction eklemez).
**Hatalar:** `400 asset-not-found` ("Satılacak varlık bulunamadı"), `400 insufficient-quantity` ("Yetersiz miktar. Mevcut: X").

### GET `/api/assets/total-value` → `{ "totalValue": 51450.00 }`
### GET `/api/assets/monthly-stats` → `{ "monthlyProfit": 3200.00, "changePercent": 8.5 }`

```dart
// lib/services/asset_service.dart
import 'api_client.dart';

class AssetService {
  final _api = ApiClient();

  Future<List<Map<String, dynamic>>> list() async =>
      List<Map<String, dynamic>>.from(await _api.get('/api/assets'));

  Future<void> add({required String type, required double quantity,
      required double buyPrice, required DateTime date}) async {
    await _api.post('/api/assets', body: {
      'type': type, 'quantity': quantity, 'buyPrice': buyPrice,
      'date': date.toUtc().toIso8601String(),
    });
  }

  /// FIFO satış — gelir işlemini SUNUCU oluşturur.
  Future<Map<String, dynamic>> sell({
    required String type, required double sellQuantity, required double sellPrice,
  }) async =>
      await _api.post('/api/assets/sell', body: {
        'type': type, 'sellQuantity': sellQuantity, 'sellPrice': sellPrice,
      });

  Future<double> totalValue() async =>
      ((await _api.get('/api/assets/total-value'))['totalValue'] as num).toDouble();

  Future<Map<String, dynamic>> monthlyStats() async =>
      await _api.get('/api/assets/monthly-stats');
}
```

---

## 10. Kartlar / Cards (Bölüm 10)

| Method | Path | Auth |
|--------|------|:----:|
| GET | `/api/cards` | ✓ |
| POST | `/api/cards` | ✓ |
| DELETE | `/api/cards/:id` | ✓ |

### POST `/api/cards` → `201`
```json
{ "lastFourDigits": "1234", "bank": "garantiBbva", "cardType": "credit" }
```
- `lastFourDigits` **tam 4 hane** olmalı.
- Geçersiz `bank` değeri sunucuda `other`'a düşer.

**Yanıt**
```json
{ "id": "uuid", "lastFourDigits": "1234", "bank": "garantiBbva",
  "cardType": "credit", "createdAt": "2026-07-07T12:00:00Z" }
```
> **Not:** Kart silinince, ona bağlı işlemlerin `cardId`'si `null`'a düşer (nakit gibi görünür).

---

## 11. Sabit Ödemeler / Recurring Payments (Bölüm 11)

| Method | Path | Auth |
|--------|------|:----:|
| GET | `/api/recurring-payments` | ✓ |
| POST | `/api/recurring-payments` | ✓ |
| DELETE | `/api/recurring-payments/:id` | ✓ |

### POST `/api/recurring-payments` → `201`
```json
{ "title": "Kira", "amount": 15000.00, "type": "expense" }
```
**Yanıt**
```json
{ "id": "uuid", "title": "Kira", "amount": 15000.00, "type": "expense",
  "createdAt": "2026-07-07T12:00:00Z" }
```
> Sabit ödemeyi işleme dönüştürme **istemcide** yapılır: seçilen sabit ödemeden
> `POST /api/transactions` ile yeni bir işlem oluştur. Ekstra endpoint yok.

---

## 12. AI İçgörüleri (Bölüm 12)

| Method | Path | Auth |
|--------|------|:----:|
| GET | `/api/insights` | ✓ |
| POST | `/api/insights/analyze` | ✓ |

**Kural:** kullanıcı başına **günde 1 analiz**. Aynı gün tekrar istenirse cache'ten döner (`fromCache: true`).

### POST `/api/insights/analyze` → `200`
Gövde yok. Yanıt:
```json
{
  "fromCache": false,
  "dateKey": "2026-07-07",
  "insights": [
    { "type": "warning", "title": "Gıda harcaman arttı", "body": "Bu ay gıda harcaman ..." },
    { "type": "suggestion", "title": "...", "body": "..." }
  ]
}
```
- İşlem yoksa → `insights: []` (istemci "Henüz yeterli veri yok" gösterir).
- `fromCache`, "günlük limit" bilgilendirmesi için kullanılabilir (`lastResultFromCache`).

```dart
// lib/services/insights_service.dart
import 'api_client.dart';

class InsightsService {
  final _api = ApiClient();
  bool lastResultFromCache = false;

  Future<List<Map<String, dynamic>>> analyze() async {
    final d = await _api.post('/api/insights/analyze');
    lastResultFromCache = d['fromCache'] == true;
    return List<Map<String, dynamic>>.from(d['insights']);
  }

  Future<List<Map<String, dynamic>>> today() async {
    final d = await _api.get('/api/insights');
    lastResultFromCache = d['fromCache'] == true;
    return List<Map<String, dynamic>>.from(d['insights']);
  }
}
```

---

## 13. Piyasa Fiyatları (Bölüm 13)

| Method | Path | Auth |
|--------|------|:----:|
| GET | `/api/market/prices` | ✓ |

```json
{ "usdTry": 38.50, "eurTry": 41.80, "goldTry": 2450.75 }
```
> Sunucu sonucu ~15 dk cache'ler. Fiyatlar USD/EUR/gram-altın → TRY.

```dart
Future<Map<String, double>> fetchPrices() async {
  final d = await ApiClient().get('/api/market/prices');
  return {
    'usdTry': (d['usdTry'] as num).toDouble(),
    'eurTry': (d['eurTry'] as num).toDouble(),
    'goldTry': (d['goldTry'] as num).toDouble(),
  };
}
```

---

## 14. Bildirimler / OneSignal (Bölüm 14)

| Method | Path | Auth | Ne zaman |
|--------|------|:----:|----------|
| POST | `/api/push/subscribe` | ✓ | **login** olunca |
| POST | `/api/push/unsubscribe` | ✓ | **logout** olunca |

### POST `/api/push/subscribe` → `204`
```json
{ "onesignalPlayerId": "..." }
```
`/unsubscribe` de aynı gövdeyi alır, `204` döner.

```dart
class PushService {
  final _api = ApiClient();
  Future<void> subscribe(String playerId) async =>
      _api.post('/api/push/subscribe', body: {'onesignalPlayerId': playerId});
  Future<void> unsubscribe(String playerId) async =>
      _api.post('/api/push/unsubscribe', body: {'onesignalPlayerId': playerId});
}
```
> **Not:** "Bugün harcama yok" (22:00) hatırlatması tamamen cihazda (`flutter_local_notifications`)
> planlanır, backend gerektirmez. Yalnızca OneSignal push kampanyaları backend'i ilgilendirir.

---

## 15. Realtime → Future/Polling Geçişi (Bölüm 15)

Firestore `snapshots()` stream'leri REST'te yok. Geçiş:

- `StreamBuilder` → **`FutureBuilder`** + **pull-to-refresh** (`RefreshIndicator`).
- Ekran açılışında `GET`, kullanıcı aşağı çekince tekrar `GET`.
- Yeni kayıt eklendikten sonra ilgili listeyi/özeti yeniden çek (ör. `add` sonrası `list` + `stats/summary`).

```dart
// StreamBuilder yerine:
FutureBuilder<List<TransactionModel>>(
  future: TransactionService().list(filter: 'month'),
  builder: (context, snap) {
    if (snap.connectionState == ConnectionState.waiting) {
      return const Center(child: CircularProgressIndicator());
    }
    if (snap.hasError) {
      final msg = snap.error is ApiException ? '${snap.error}' : 'Bir hata oluştu';
      return Center(child: Text(msg));
    }
    final items = snap.data ?? [];
    return RefreshIndicator(
      onRefresh: () async => setState(() {}), // future'ı yeniden tetikle
      child: ListView(children: items.map((t) => TxTile(t)).toList()),
    );
  },
)
```

---

## 16. Endpoint Özeti (37)

| # | Method | Path | Auth |
|---|--------|------|:----:|
| 1 | POST | `/api/auth/register` | ✗ |
| 2 | POST | `/api/auth/login` | ✗ |
| 3 | POST | `/api/auth/refresh` | ✗ |
| 4 | POST | `/api/auth/logout` | ✗ |
| 5 | GET | `/api/auth/me` | ✓ |
| 6 | GET | `/api/transactions` | ✓ |
| 7 | POST | `/api/transactions` | ✓ |
| 8 | GET | `/api/transactions/:id` | ✓ |
| 9 | PATCH | `/api/transactions/:id` | ✓ |
| 10 | DELETE | `/api/transactions/:id` | ✓ |
| 11 | GET | `/api/stats/balance` | ✓ |
| 12 | GET | `/api/stats/monthly-change` | ✓ |
| 13 | GET | `/api/stats/income-expense` | ✓ |
| 14 | GET | `/api/stats/expense-by-category` | ✓ |
| 15 | GET | `/api/stats/expense-by-card` | ✓ |
| 16 | GET | `/api/stats/total-expense` | ✓ |
| 17 | GET | `/api/stats/expense-trend` | ✓ |
| 18 | GET | `/api/stats/summary` | ✓ |
| 19 | GET | `/api/goals` | ✓ |
| 20 | POST | `/api/goals` | ✓ |
| 21 | GET | `/api/goals/:id` | ✓ |
| 21a | PATCH | `/api/goals/:id` | ✓ |
| 21b | DELETE | `/api/goals/:id` | ✓ |
| 21c | POST | `/api/goals/:id/contributions` | ✓ |
| 21d | GET | `/api/goals/:id/contributions` | ✓ |
| 22 | GET | `/api/assets` | ✓ |
| 23 | POST | `/api/assets` | ✓ |
| 24 | POST | `/api/assets/sell` | ✓ |
| 25 | GET | `/api/assets/total-value` | ✓ |
| 26 | GET | `/api/assets/monthly-stats` | ✓ |
| 27 | GET | `/api/cards` | ✓ |
| 28 | POST | `/api/cards` | ✓ |
| 29 | DELETE | `/api/cards/:id` | ✓ |
| 30 | GET | `/api/recurring-payments` | ✓ |
| 31 | POST | `/api/recurring-payments` | ✓ |
| 32 | DELETE | `/api/recurring-payments/:id` | ✓ |
| 33 | GET | `/api/insights` | ✓ |
| 34 | POST | `/api/insights/analyze` | ✓ |
| 35 | GET | `/api/market/prices` | ✓ |
| 36 | POST | `/api/push/subscribe` | ✓ |
| 37 | POST | `/api/push/unsubscribe` | ✓ |

> Swagger arayüzü: `http://<baseUrl>/docs` — istekleri tarayıcıdan da deneyebilirsin.

---

## 17. Servis Katmanı Geçiş Haritası (`lib/services/`)

| Eski (Firebase) | Yeni (REST) |
|-----------------|-------------|
| `FirestoreService` (auth kısmı) | `AuthService` (Bölüm 5) |
| `FirestoreService` (transactions/goals/assets/cards/recurring) | ilgili `*Service` sınıfları |
| İstemci-tarafı toplamalar (`getTotalBalance`, `getExpenseByCategory` vb.) | `StatsService` (sunucu SQL agregasyonu) |
| `GroqService.analyzeExpenses` | `InsightsService` (anahtar backend'de) |
| `MarketPriceService.fetchPrices` | `GET /api/market/prices` |
| `NotificationService.login/logout` | `PushService.subscribe/unsubscribe` |

**Kritik davranış değişiklikleri:**
- Dashboard toplamları artık **sunucuda** hesaplanır — tüm işlemleri çekip client'ta toplama kodu kaldırılabilir.
- Varlık satışında gelir işlemini **sunucu** ekler — istemci `sell` sonrası ayrıca `addTransaction` **çağırmamalı**.
- Groq API anahtarı ve OneSignal REST anahtarı **istemci kodundan kaldırılmalı** (artık backend'de).
```
