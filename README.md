# Lulus Personel (PDKS)

React + Supabase personel devam kontrol paneli ve Windows üzerinde çalışan cihaz sync ajanı.

## Ne kurulu nerede?

| Parça | Nerede |
|--------|--------|
| Web paneli | Vercel / tarayıcı (`npm start` / `npm run build`) |
| Cihaz sync | Şube PC → Windows hizmeti (`setup_sync.bat`) |

Şube bilgisayarlarına React kurulmaz; sadece sync ajanı kurulur.

## Web paneli (geliştirme)

```bash
npm install
# .env: REACT_APP_SUPABASE_URL, REACT_APP_SUPABASE_ANON_KEY
npm start
```

Üretim derlemesi: `npm run build` (Vercel: `vercel.json`).

Örnek env: `.env.example`

## Sync ajanı (şube PC — Python yok)

1. Geliştirici PC’de: `build_setup.bat` → `dist\installer\pdks_setup.exe`
2. Şubede: klasik Windows sihirbazı (**yönetici**) → URL / key / cihaz IP
3. Masaüstündeki **PDKS** kısayolu: hizmet, ayarlar, log, cihaz testi

Ayrıntı: **[SERVIS_KURULUM.md](./SERVIS_KURULUM.md)**

## Opsiyonel yedek

```bash
python backup_database.py backup
python backup_database.py list
```

## Referans şablonlar

İzin dilekçesi Word örnekleri (uygulama PDF üretir; bunlar sadece referans):

- `docs/templates/yillik-izin-dilekcesi.docx`
- `docs/templates/ücretsiz-izin-dilekcesi.docx`

## Teknolojiler

- React 18, Supabase (Auth + PostgreSQL)
- Python sync: `pyzk`, Windows servisi (NSSM veya pywin32)
- Belge: jsPDF (yıllık / ücretsiz izin)
