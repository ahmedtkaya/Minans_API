# Hesap Silme — Flutter Entegrasyon Talimatı

Backend'e hesap silme endpoint'i eklendi. Bu doküman, Flutter tarafında hesap silme
akışını uygulamak için gereken her şeyi içerir.

## Senaryo (UX Akışı)

1. Kullanıcı ayarlar/profil ekranındaki **"Hesabı Sil"** butonuna basar.
2. Bir **onay modal'i** açılır. Modal'de:
   - Bu işlemin geri alınamaz olduğunu, tüm verilerin (işlemler, hedefler, varlıklar,
     kartlar vb.) kalıcı olarak silineceğini anlatan kısa bir uyarı metni,
   - Bir **text input** (kullanıcıdan buraya `delete` yazması istenir),
   - **"Sil"** ve **"Vazgeç"** butonları bulunur.
3. **"Sil" butonu, input'a `delete` yazılmadığı sürece pasif (disabled) olmalıdır.**
   (Karşılaştırma yaparken `trim()` + `toLowerCase()` kullanılabilir; backend de aynı
   toleransa sahiptir.)
4. Kullanıcı `delete` yazıp **Sil**'e basınca endpoint çağrılır.
5. `204` dönerse: lokal token'lar temizlenir (`TokenStorage.clear()`), varsa OneSignal
   aboneliği çözülür ve kullanıcı **login ekranına yönlendirilir** (otomatik çıkış).
6. Hata dönerse modal kapanmaz, hata mesajı gösterilir.

## Endpoint Sözleşmesi

### DELETE `/api/auth/account` → `204 No Content`

- **Auth:** Zorunlu (Bearer access token). Kullanıcı kendi hesabını siler.
- **İstek gövdesi:**

```json
{ "confirmation": "delete" }
```

- `confirmation` alanına modal'deki input değeri **olduğu gibi** gönderilir.
  Backend büyük/küçük harfe ve baş/son boşluklara toleranslıdır
  (`"Delete"`, `" delete "` vb. kabul edilir).
- **Başarılı yanıt:** `204`, gövde yok.
- **Sunucu tarafında olanlar:** Kullanıcı satırı silinir; tüm ilişkili veriler
  (transactions, goals, assets, cards, push_subscriptions, refresh_tokens vb.)
  `ON DELETE CASCADE` ile birlikte silinir. Refresh token'lar da silindiği için
  oturum sunucu tarafında zaten sonlanmış olur — ayrıca `/api/auth/logout`
  çağırmaya **gerek yoktur**.

### Hatalar

| Kod | `code` | Anlamı | UI davranışı |
|-----|--------|--------|--------------|
| 400 | `invalid-confirmation` | Onay metni `delete` değil | Mesajı input altında göster (normalde buton disabled olduğu için görülmemeli) |
| 401 | `unauthorized` / `token-expired` | Oturum geçersiz/süresi dolmuş | ApiClient'ın mevcut refresh mekanizması devreye girer; yine 401 ise login'e yönlendir |

Hata gövdesi projedeki standart formattadır: `{ "code": "...", "message": "..." }`
(`message` Türkçedir, doğrudan gösterilebilir).

## Servis Katmanı

`ApiClient.delete` body destekler. `AuthService`'e eklenecek metod:

```dart
/// Hesabı kalıcı olarak siler. [confirmation] modal'deki input değeridir ("delete").
Future<void> deleteAccount(String confirmation) async {
  await _api.delete('/api/auth/account', body: {'confirmation': confirmation});
  await _tokens.clear(); // otomatik çıkış
}
```

## Örnek Modal Akışı (özet)

```dart
final controller = TextEditingController();
bool get canDelete => controller.text.trim().toLowerCase() == 'delete';

// "Sil" butonu: onPressed: canDelete ? _onDelete : null

Future<void> _onDelete() async {
  try {
    await AuthService().deleteAccount(controller.text);
    // Token'lar temizlendi; login ekranına dön ve tüm stack'i temizle:
    // Navigator.pushNamedAndRemoveUntil(context, '/login', (_) => false);
  } on ApiException catch (e) {
    // e.message'ı modal içinde göster
  }
}
```

## Dikkat Edilecekler

- Silme başarılıysa **başka hiçbir API çağrısı yapılmamalıdır** (kullanıcı artık yok,
  her istek 401 döner). Önce token temizliği, sonra yönlendirme.
- OneSignal (push) aboneliği kullanılıyorsa logout akışındaki gibi silme sonrası
  cihaz aboneliğini de çöz.
- İşlem sırasında "Sil" butonunu loading durumuna al; çift tıklamayı engelle.
