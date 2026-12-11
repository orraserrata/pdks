from zk import ZK
from supabase import create_client, Client
from datetime import datetime, timedelta
import logging
import os

from src.app_paths import load_env

load_env()

logger = logging.getLogger(__name__)

# Supabase bilgileri (Service Role anahtarı ile RLS baypas edilir)
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://adpopdmavlseifoxpobo.supabase.co")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

def _env_int(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


DEVICE_IP = os.getenv("DEVICE_IP", "192.168.0.139")
DEVICE_PORT = _env_int("DEVICE_PORT", 4370)

_supabase: Client | None = None


def get_supabase() -> Client:
    global _supabase
    if _supabase is None:
        key = os.getenv("SUPABASE_SERVICE_KEY") or SUPABASE_SERVICE_KEY
        url = os.getenv("SUPABASE_URL") or SUPABASE_URL
        if not key:
            raise RuntimeError(
                "SUPABASE_SERVICE_KEY tanımlı değil. Setup ile .env oluşturun."
            )
        _supabase = create_client(url, key)
    return _supabase


# Geriye uyumluluk: mevcut kod `supabase.` kullanıyor
class _SupabaseProxy:
    def __getattr__(self, name):
        return getattr(get_supabase(), name)


supabase = _SupabaseProxy()  # type: ignore[assignment]


def record_exists(table, user_id, timestamp):
    """Belirli kayıt var mı kontrol et"""
    result = (
        supabase.table(table)
        .select("*")
        .eq("kullanici_id", user_id)
        .eq("giris_tarihi", timestamp)
        .execute()
    )
    return bool(result.data)


def save_to_supabase(records):
    """Ham veriyi supabase'e kaydet"""
    added = 0
    skipped = 0
    for rec in records:
        user_id = rec["user_id"]
        name = rec["name"]
        ts_val = rec["timestamp"]
        if isinstance(ts_val, datetime):
            timestamp = ts_val.strftime("%Y-%m-%d %H:%M:%S")
        else:
            timestamp = str(ts_val)

        if record_exists("personel_giris_cikis", user_id, timestamp):
            skipped += 1
            logger.debug("Zaten var, eklenmedi: %s - %s", user_id, timestamp)
            continue

        record = {
            "kullanici_id": user_id,
            "isim": name,
            "giris_tarihi": timestamp,
            "device_uid": rec.get("device_uid"),
            "status_code": rec.get("status_code"),
            "verify_method": rec.get("verify_method"),
        }

        try:
            response = supabase.table("personel_giris_cikis").insert(record).execute()
            err = getattr(response, "error", None)
            if err:
                if "duplicate key" in str(err).lower():
                    skipped += 1
                    logger.debug(
                        "Duplicate key, kayıt zaten var: %s - %s", user_id, timestamp
                    )
                else:
                    logger.error("Hata supabase insert: %s", err)
            else:
                added += 1
                logger.info("Ham kayıt eklendi: %s - %s", user_id, timestamp)
        except Exception as e:
            if "duplicate key" in str(e).lower():
                skipped += 1
                logger.debug(
                    "Duplicate key, kayıt zaten var: %s - %s", user_id, timestamp
                )
            else:
                logger.error("Beklenmeyen hata: %s", e)

    logger.info("Supabase kayıt özeti: eklenen=%s, atlanan=%s", added, skipped)


def get_raw_attendance():
    """Ham tabloyu al"""
    result = (
        supabase.table("personel_giris_cikis")
        .select("kullanici_id,giris_tarihi")
        .order("giris_tarihi", desc=False)
        .execute()
    )
    err = getattr(result, "error", None)
    if err:
        logger.error("Hata supabase select: %s", err)
        return []
    return result.data


def get_all_raw_attendance():
    """Tüm ham kayıtları al"""
    logger.info("Tüm ham kayıtlar alınıyor...")
    return get_raw_attendance()


def get_new_raw_attendance():
    """Sadece henüz işlenmemiş ham kayıtları al"""
    logger.info("Yeni ham kayıtlar kontrol ediliyor...")

    last_processed = (
        supabase.table("personel_giris_cikis_duzenli")
        .select("giris_tarihi")
        .order("giris_tarihi", desc=True)
        .limit(1)
        .execute()
    )

    last_date = None
    if not getattr(last_processed, "error", None) and getattr(
        last_processed, "data", []
    ):
        last_date = getattr(last_processed, "data", [])[0]["giris_tarihi"]
        logger.info("Son işlenen kayıt tarihi: %s", last_date)

    query = (
        supabase.table("personel_giris_cikis")
        .select("kullanici_id,giris_tarihi")
        .order("giris_tarihi", desc=False)
    )

    if last_date:
        query = query.gt("giris_tarihi", last_date)

    result = query.execute()
    err = getattr(result, "error", None)
    if err:
        logger.error("Hata supabase select: %s", err)
        return []

    data = getattr(result, "data", [])
    logger.info("Yeni kayıt sayısı: %s", len(data))
    return data


def generate_pairs(attendance):
    """Ham kayıtları giriş-çıkış çiftlerine dönüştür"""
    pairs = []
    attendance_by_user_and_day = {}

    for row in attendance:
        user = row["kullanici_id"]
        time_str = row["giris_tarihi"]
        try:
            time_dt = datetime.fromisoformat(time_str)
        except Exception:
            time_dt = time_str if isinstance(time_str, datetime) else None
        if time_dt is None:
            continue

        day_start_hour = int(os.getenv("SYNC_DAY_START_HOUR", "5"))
        hour = time_dt.hour

        if hour < day_start_hour:
            workday_dt = time_dt - timedelta(days=1)
        else:
            workday_dt = time_dt

        workday_date = workday_dt.date().isoformat()
        attendance_by_user_and_day.setdefault(user, {}).setdefault(
            workday_date, []
        ).append(time_dt)

    for user, days_data in attendance_by_user_and_day.items():
        for workday_date, times in days_data.items():
            times.sort()

            min_interval_seconds = int(os.getenv("SYNC_MIN_INTERVAL_SECONDS", "300"))
            min_interval = timedelta(seconds=min_interval_seconds)

            filtered_times = []
            for i, time in enumerate(times):
                if i == 0:
                    filtered_times.append(time)
                    logger.debug("İlk kayıt alındı: %s - %s", user, time)
                else:
                    time_diff = time - filtered_times[-1]
                    if time_diff >= min_interval:
                        filtered_times.append(time)
                        logger.debug(
                            "Yeni kayıt alındı: %s - %s (fark: %.0fs)",
                            user,
                            time,
                            time_diff.total_seconds(),
                        )
                    else:
                        logger.debug(
                            "Çok yakın kayıt filtrelendi: %s - %s (fark: %.0fs)",
                            user,
                            time,
                            time_diff.total_seconds(),
                        )

            for i in range(0, len(filtered_times), 2):
                giris = filtered_times[i]
                if i + 1 < len(filtered_times):
                    cikis = filtered_times[i + 1]
                    logger.debug(
                        "Çift oluşturuldu: %s - Giriş: %s, Çıkış: %s",
                        user,
                        giris,
                        cikis,
                    )
                else:
                    cikis = None
                    logger.debug("Tek giriş: %s - Giriş: %s", user, giris)

                pairs.append(
                    {
                        "kullanici_id": user,
                        "giris_tarihi": giris.isoformat(sep=" "),
                        "cikis_tarihi": cikis.isoformat(sep=" ") if cikis else None,
                        "workday_date": workday_date,
                        "admin_locked": False,
                    }
                )

    return pairs


def _split_name(full_name: str):
    if not full_name:
        return "", ""
    parts = str(full_name).strip().split(" ", 1)
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[1]


def ensure_maas_ayari(kullanici_id, aktif=True):
    """Personel için maaş ayarı yoksa varsayılan kayıt oluşturur."""
    existing = (
        supabase.table("maas_ayarlari")
        .select("kullanici_id")
        .eq("kullanici_id", kullanici_id)
        .execute()
    )
    if getattr(existing, "data", []):
        return

    payload = {
        "kullanici_id": kullanici_id,
        "aylik_maas": 0,
        "hedef_saat": 240,
        "aktif": aktif,
    }
    res = supabase.table("maas_ayarlari").insert(payload).execute()
    if getattr(res, "error", None):
        logger.error("Hata maas_ayarlari insert: %s", getattr(res, "error", None))
    else:
        logger.info("Maaş ayarı eklendi: kullanici_id=%s", kullanici_id)


def ensure_personel(users_map, attendance_list):
    """Cihazdaki kullanıcıları personel tablosuna (eksikleri) ekle."""
    earliest_by_user = {}
    for a in attendance_list:
        uid_str = getattr(a, "user_id", None)
        ts = getattr(a, "timestamp", None)
        if not uid_str or not isinstance(ts, datetime):
            continue
        try:
            uid_int = int(uid_str)
        except Exception:
            continue
        day = ts.date().isoformat()
        cur = earliest_by_user.get(uid_int)
        if cur is None or day < cur:
            earliest_by_user[uid_int] = day

    for user_id, name in users_map.items():
        try:
            user_id_int = int(user_id)
        except Exception:
            continue

        existing = (
            supabase.table("personel")
            .select("kullanici_id, aktif")
            .eq("kullanici_id", user_id_int)
            .execute()
        )
        if getattr(existing, "data", []):
            existing_data = existing.data[0]
            if not existing_data.get("aktif", True):
                continue
            continue

        first_day = earliest_by_user.get(
            user_id_int, datetime.now().date().isoformat()
        )
        name_parts = _split_name(name)

        payload = {
            "kullanici_id": user_id_int,
            "isim": name_parts[0],
            "soyisim": name_parts[1],
            "ise_giris_tarihi": first_day,
            "aktif": True,
            "maas_tipi": "saatli",
            "calisma_tipi": "full_time",
        }

        res = supabase.table("personel").insert(payload).execute()
        if getattr(res, "error", None):
            logger.error("Hata personel insert: %s", getattr(res, "error", None))
        else:
            logger.info("Personel eklendi: %s", payload)
            ensure_maas_ayari(user_id_int, aktif=True)


def save_pairs(pairs):
    """Giriş-çıkış çiftlerini düzenli tabloya kaydet."""
    for p in pairs:
        workday = p.get("workday_date")
        if not workday:
            logger.warning("Workday date eksik, atlandı: %s", p)
            continue

        existing = (
            supabase.table("personel_giris_cikis_duzenli")
            .select("id, admin_locked")
            .eq("kullanici_id", p["kullanici_id"])
            .eq("workday_date", workday)
            .execute()
        )
        err = getattr(existing, "error", None)
        rows = getattr(existing, "data", []) if not err else []

        if rows:
            row = rows[0]
            if row.get("admin_locked"):
                logger.info("Düzenli kayıt admin kilitli, atlandı: %s", p)
                continue
            upd = (
                supabase.table("personel_giris_cikis_duzenli")
                .update(
                    {
                        "giris_tarihi": p["giris_tarihi"],
                        "cikis_tarihi": p["cikis_tarihi"],
                        "admin_locked": False,
                    }
                )
                .eq("id", row["id"])
                .execute()
            )
            if getattr(upd, "error", None):
                logger.error(
                    "Hata düzenli tablo update: %s", getattr(upd, "error", None)
                )
            else:
                logger.debug("Düzenli kayıt güncellendi: %s", p)
        else:
            insert_payload = dict(p)
            res = (
                supabase.table("personel_giris_cikis_duzenli")
                .insert(insert_payload)
                .execute()
            )
            if getattr(res, "error", None):
                logger.error(
                    "Hata düzenli tablo insert: %s", getattr(res, "error", None)
                )
            else:
                logger.debug("Düzenli kayıt eklendi: %s", insert_payload)


def main() -> bool:
    device_ip = os.getenv("DEVICE_IP", DEVICE_IP)
    device_port = _env_int("DEVICE_PORT", DEVICE_PORT)
    logger.info("Cihaza bağlanılıyor: %s:%s", device_ip, device_port)

    zk = ZK(device_ip, port=device_port, timeout=8, ommit_ping=True)
    try:
        conn = zk.connect()

        users = {user.user_id: user.name for user in conn.get_users()}
        attendance = conn.get_attendance()
        logger.info(
            "Cihazdan alındı: %s kullanıcı, %s attendance kaydı",
            len(users),
            len(attendance),
        )

        attendance_records = []
        for a in attendance:
            punch_info = getattr(a, "punch", None)
            status_info = getattr(a, "status", None)
            logger.debug(
                "Ham veri: UserID=%s, Time=%s, Status=%s, Punch=%s, UID=%s",
                a.user_id,
                a.timestamp,
                status_info,
                punch_info,
                getattr(a, "uid", "N/A"),
            )

            is_entry = True
            if punch_info is not None:
                if punch_info == 1:
                    is_entry = False
                elif punch_info == 0:
                    is_entry = True
            else:
                hour = a.timestamp.hour
                if 6 <= hour <= 12:
                    is_entry = True
                elif 16 <= hour <= 23:
                    is_entry = False
                else:
                    is_entry = True

            attendance_records.append(
                {
                    "user_id": a.user_id,
                    "name": users.get(a.user_id, "Bilinmiyor"),
                    "timestamp": a.timestamp,
                    "device_uid": getattr(a, "uid", None),
                    "status_code": status_info,
                    "verify_method": punch_info,
                    "is_entry": is_entry,
                }
            )

        if os.getenv("SYNC_AUTO_CREATE_PERSONEL", "false").lower() == "true":
            ensure_personel(users, attendance)

        save_to_supabase(attendance_records)

        if os.getenv("SYNC_CLEAR_DEVICE_DATA", "false").lower() == "true":
            try:
                logger.info("Cihazdaki veriler temizleniyor...")
                conn.clear_attendance()
                logger.info("Cihazdaki veriler başarıyla temizlendi")
            except Exception as clear_error:
                logger.warning(
                    "Cihaz temizleme hatası: %s (Supabase'de veriler güvende)",
                    clear_error,
                )
        else:
            logger.info("Cihaz temizleme kapalı (SYNC_CLEAR_DEVICE_DATA=false)")

        conn.disconnect()
        logger.info(
            "Ham veriler kaydedildi. Trigger otomatik olarak giriş-çıkış çiftlerini oluşturacak."
        )
        return True

    except Exception as e:
        logger.exception("Sync tamamlanamadı: cihaza bağlanılamadı (%s)", e)
        for handler in logging.getLogger().handlers:
            try:
                handler.flush()
            except Exception:
                pass
        return False


if __name__ == "__main__":
    try:
        from src.sync_logging import setup_logging
    except ImportError:
        from sync_logging import setup_logging

    setup_logging("sync.log")
    main()
