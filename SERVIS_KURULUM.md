# PDKS Sync — Klasik Windows kurulumu

Şube bilgisayarında **Python kurulmaz**. Dağıtılacak dosya:

`dist\installer\PDKSSync-Setup.exe`

## Son kullanıcı (şube)

1. `pdks_setup.exe` → **Yönetici olarak çalıştır**
2. Klasik sihirbaz: İleri → klasör → **Supabase URL / Service Key** → **Cihaz IP** → seçenekler → Bitir
3. `PDKSSyncService` Windows hizmeti otomatik kurulur ve başlar. Masaüstüne **PDKS** kısayolu gelir.

### Kontrol
```bat
sc query PDKSSyncService
type "C:\Program Files\PDKSSync\logs\sync.log"
```

### Kaldırma
Windows **Ayarlar → Uygulamalar** veya Başlat menüsünden “Kaldır PDKS Sync”.

### Güncelleme
Aynı Setup’ı tekrar çalıştırın (üzerine kurulum). Servis yenilenir; sihirbazda ayarları tekrar girersiniz.

## Geliştirici: Setup üretme

Bu PC’de (bir kez):

```bat
build_setup.bat
```

Gereksinimler:
- Python 3.10+
- Inno Setup 6 (`winget install JRSoftware.InnoSetup`)
- `tools\nssm.exe`

Adımlar: PyInstaller ile ajan → Inno ile GUI setup.

## Dosyalar

| Dosya | Rol |
|--------|-----|
| `installer\PDKSSync.iss` | Inno sihirbaz tanımı |
| `dist\PDKSSync\` | Ara çıktı (ajan); Setup’a gömülür |
| `dist\installer\PDKSSync-Setup.exe` | **Dağıtım** |

Şube için yalnızca `PDKSSync-Setup.exe` kullanın (klasik Inno sihirbazı).

## .env

Kurulum dizini: `C:\Program Files\PDKSSync\.env`

| Anahtar | Açıklama |
|---------|----------|
| `SUPABASE_URL` | Proje URL |
| `SUPABASE_SERVICE_KEY` | Service Role |
| `DEVICE_IP` / `DEVICE_PORT` | PDKS cihazı |
| `SYNC_INTERVAL_SECONDS` | Varsayılan 300 |
| `SYNC_CLEAR_DEVICE_DATA` | true/false |
| `LOG_RETENTION_DAYS` | Varsayılan 14 |
