"""
PDKS Sync Setup — hedef PC'de Python gerektirmez (PyInstaller → PDKSSyncSetup.exe).

- Gömülü PDKSSync ajanını Program Files'a kopyalar
- NSSM ile Windows hizmeti kurar / günceller
- Supabase + cihaz IP yapılandırmasını .env'e yazar
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import time

SERVICE_NAME = "PDKSSyncService"
SERVICE_DISPLAY = "PDKS Sync Service"
DEFAULT_INSTALL_DIR = r"C:\Program Files\PDKSSync"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_dir() -> str:
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS  # type: ignore[attr-defined]
    # Geliştirme: proje kökü
    return os.path.dirname(os.path.abspath(__file__))


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> None:
    params = " ".join(f'"{a}"' for a in sys.argv)
    ctypes.windll.shell32.ShellExecuteW(
        None, "runas", sys.executable, params, None, 1
    )


def ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if not value and default is not None:
        return default
    return value


def valid_ip(value: str) -> bool:
    parts = value.split(".")
    if len(parts) != 4:
        return False
    try:
        return all(0 <= int(p) <= 255 for p in parts)
    except ValueError:
        return False


def mask_secret(value: str) -> str:
    if not value:
        return "(boş)"
    if len(value) <= 12:
        return "***"
    return f"{value[:6]}...{value[-4:]}"


def read_env_file(path: str) -> dict[str, str]:
    values: dict[str, str] = {}
    if not os.path.isfile(path):
        return values
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            values[key.strip()] = val.strip()
    return values


def write_env_file(path: str, updates: dict[str, str]) -> None:
    existing = read_env_file(path)
    existing.update(updates)
    order = [
        "SUPABASE_URL",
        "SUPABASE_SERVICE_KEY",
        "DEVICE_IP",
        "DEVICE_PORT",
        "SYNC_INTERVAL_SECONDS",
        "SYNC_CLEAR_DEVICE_DATA",
        "SYNC_AUTO_CREATE_PERSONEL",
        "SYNC_DAY_START_HOUR",
        "SYNC_MIN_INTERVAL_SECONDS",
        "LOG_RETENTION_DAYS",
    ]
    lines = ["# PDKS Sync — setup tarafından yazıldı", ""]
    seen = set()
    for key in order:
        if key in existing:
            lines.append(f"{key}={existing[key]}")
            seen.add(key)
    for key, val in existing.items():
        if key not in seen:
            lines.append(f"{key}={val}")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines).rstrip() + "\n")


def service_exists(name: str = SERVICE_NAME) -> bool:
    r = subprocess.run(["sc", "query", name], capture_output=True, text=True)
    return r.returncode == 0


def service_stop(name: str = SERVICE_NAME) -> None:
    if not service_exists(name):
        return
    print(f"Servis durduruluyor: {name}")
    subprocess.run(["sc", "stop", name], capture_output=True, text=True)
    for _ in range(30):
        r = subprocess.run(["sc", "query", name], capture_output=True, text=True)
        if "STOPPED" in (r.stdout or ""):
            break
        time.sleep(0.5)


def find_payload() -> tuple[str, str]:
    """
    Returns (agent_dir_or_exe_parent, nssm_path)
    Beklenen bundle yapısı:
      _MEIPASS/PDKSSync/PDKSSync.exe  (+ _internal)
      _MEIPASS/nssm.exe
    """
    base = bundle_dir()
    candidates = [
        os.path.join(base, "PDKSSync", "PDKSSync.exe"),
        os.path.join(base, "PDKSSync.exe"),
        os.path.join(os.path.dirname(base), "PDKSSync", "PDKSSync.exe"),
    ]
    agent_exe = next((p for p in candidates if os.path.isfile(p)), None)
    if not agent_exe:
        raise FileNotFoundError(
            "PDKSSync.exe paket içinde bulunamadı. Önce build_setup.bat çalıştırın."
        )
    agent_dir = os.path.dirname(agent_exe)

    nssm_candidates = [
        os.path.join(base, "nssm.exe"),
        os.path.join(base, "tools", "nssm.exe"),
        os.path.join(os.path.dirname(base), "tools", "nssm.exe"),
    ]
    nssm = next((p for p in nssm_candidates if os.path.isfile(p)), None)
    if not nssm:
        raise FileNotFoundError("nssm.exe paket içinde bulunamadı.")
    return agent_dir, nssm


def copy_tree(src: str, dst: str) -> None:
    if os.path.isdir(dst):
        # Güncelleme: dosyaları üzerine yaz
        for root, dirs, files in os.walk(src):
            rel = os.path.relpath(root, src)
            target_root = dst if rel == "." else os.path.join(dst, rel)
            os.makedirs(target_root, exist_ok=True)
            for name in files:
                shutil.copy2(os.path.join(root, name), os.path.join(target_root, name))
    else:
        shutil.copytree(src, dst)


def install_files(install_dir: str, agent_dir: str, nssm_src: str) -> str:
    os.makedirs(install_dir, exist_ok=True)
    print(f"Dosyalar kopyalanıyor → {install_dir}")
    copy_tree(agent_dir, install_dir)
    nssm_dst = os.path.join(install_dir, "nssm.exe")
    shutil.copy2(nssm_src, nssm_dst)
    agent_exe = os.path.join(install_dir, "PDKSSync.exe")
    if not os.path.isfile(agent_exe):
        raise FileNotFoundError(f"Kurulum sonrası PDKSSync.exe yok: {agent_exe}")
    return agent_exe


def configure_service(nssm: str, agent_exe: str, install_dir: str) -> None:
    exists = service_exists()
    if exists:
        print("Mevcut hizmet güncelleniyor...")
        service_stop()
        subprocess.run([nssm, "set", SERVICE_NAME, "Application", agent_exe], check=False)
        subprocess.run([nssm, "set", SERVICE_NAME, "AppDirectory", install_dir], check=False)
    else:
        print("Windows hizmeti oluşturuluyor...")
        subprocess.run([nssm, "install", SERVICE_NAME, agent_exe], check=True)
        subprocess.run([nssm, "set", SERVICE_NAME, "AppDirectory", install_dir], check=False)
        subprocess.run(
            [nssm, "set", SERVICE_NAME, "DisplayName", SERVICE_DISPLAY], check=False
        )
        subprocess.run(
            [
                nssm,
                "set",
                SERVICE_NAME,
                "Description",
                "PDKS cihaz sync ajanı (Python gerekmez)",
            ],
            check=False,
        )
        subprocess.run(
            [nssm, "set", SERVICE_NAME, "Start", "SERVICE_AUTO_START"], check=False
        )

    logs = os.path.join(install_dir, "logs")
    os.makedirs(logs, exist_ok=True)
    subprocess.run(
        [nssm, "set", SERVICE_NAME, "AppStdout", os.path.join(logs, "nssm-stdout.log")],
        check=False,
    )
    subprocess.run(
        [nssm, "set", SERVICE_NAME, "AppStderr", os.path.join(logs, "nssm-stderr.log")],
        check=False,
    )
    subprocess.run([nssm, "set", SERVICE_NAME, "AppRotateFiles", "1"], check=False)
    subprocess.run([nssm, "set", SERVICE_NAME, "AppRotateBytes", "2097152"], check=False)

    print("Servis başlatılıyor...")
    subprocess.run(["sc", "start", SERVICE_NAME], check=False)


def prompt_config(install_dir: str) -> dict[str, str]:
    env_file = os.path.join(install_dir, ".env")
    current = read_env_file(env_file)

    print("\n=== Yapılandırma ===")
    default_url = current.get("SUPABASE_URL", "")
    while True:
        url = ask("Supabase URL", default_url or None)
        if url and url.startswith("https://"):
            break
        print("https:// ile başlayan URL girin.")

    default_key = current.get("SUPABASE_SERVICE_KEY", "")
    while True:
        if default_key:
            print(f"Mevcut Service Role key: {mask_secret(default_key)}")
            key = ask("Supabase Service Role key (Enter = mevcut)", default_key)
        else:
            key = ask("Supabase Service Role key")
        if key and len(key) > 20:
            break
        print("Service Role key zorunlu.")

    while True:
        ip = ask("Cihaz IP", current.get("DEVICE_IP", "192.168.0.139"))
        if valid_ip(ip):
            break
        print("Geçersiz IP.")

    port = ask("Cihaz portu", current.get("DEVICE_PORT", "4370"))
    if not port.isdigit():
        port = "4370"

    retention = ask("Log saklama (gün)", current.get("LOG_RETENTION_DAYS", "14"))
    if not retention.isdigit() or int(retention) < 1:
        retention = "14"

    interval = ask("Sync aralığı (sn)", current.get("SYNC_INTERVAL_SECONDS", "300"))
    if not interval.isdigit() or int(interval) < 30:
        interval = "300"

    clear_data = ask(
        "Sync sonrası cihaz verisini sil? (true/false)",
        current.get("SYNC_CLEAR_DEVICE_DATA", "true"),
    ).lower()
    if clear_data not in ("true", "false"):
        clear_data = "true"

    updates = {
        "SUPABASE_URL": url,
        "SUPABASE_SERVICE_KEY": key,
        "DEVICE_IP": ip,
        "DEVICE_PORT": port,
        "LOG_RETENTION_DAYS": retention,
        "SYNC_INTERVAL_SECONDS": interval,
        "SYNC_CLEAR_DEVICE_DATA": clear_data,
        "SYNC_AUTO_CREATE_PERSONEL": current.get("SYNC_AUTO_CREATE_PERSONEL", "false"),
        "SYNC_DAY_START_HOUR": current.get("SYNC_DAY_START_HOUR", "5"),
        "SYNC_MIN_INTERVAL_SECONDS": current.get("SYNC_MIN_INTERVAL_SECONDS", "300"),
    }
    write_env_file(env_file, updates)
    print(f".env yazıldı: {env_file}")
    return updates


def uninstall(install_dir: str | None = None) -> None:
    install_dir = install_dir or DEFAULT_INSTALL_DIR
    nssm = os.path.join(install_dir, "nssm.exe")
    if service_exists():
        service_stop()
        if os.path.isfile(nssm):
            subprocess.run([nssm, "remove", SERVICE_NAME, "confirm"], check=False)
        else:
            subprocess.run(["sc", "delete", SERVICE_NAME], check=False)
        print("Servis kaldırıldı.")
    if os.path.isdir(install_dir):
        ans = ask(f"Klasör silinsin mi? {install_dir} (evet/hayır)", "hayır")
        if ans.lower() in ("evet", "e", "yes", "y"):
            shutil.rmtree(install_dir, ignore_errors=True)
            print("Klasör silindi.")


def main() -> int:
    print("========================================")
    print(" PDKS Sync Setup (exe — Python yok)")
    print("========================================")

    if os.name != "nt":
        print("Yalnızca Windows.")
        return 1

    if not is_admin():
        print("Yönetici izni isteniyor...")
        try:
            relaunch_as_admin()
            return 0
        except Exception:
            print("Yönetici olarak çalıştırın.")
            return 1

    if len(sys.argv) > 1 and sys.argv[1] in ("uninstall", "remove", "/uninstall"):
        uninstall()
        input("\nEnter...")
        return 0

    try:
        agent_dir, nssm_src = find_payload()
    except FileNotFoundError as e:
        print(str(e))
        print("Geliştirici makinede: build_setup.bat")
        input("\nEnter...")
        return 1

    install_dir = ask("Kurulum klasörü", DEFAULT_INSTALL_DIR)
    if service_exists():
        print("Not: PDKSSyncService zaten var → güncelleme yapılacak.")

    try:
        agent_exe = install_files(install_dir, agent_dir, nssm_src)
        cfg = prompt_config(install_dir)
        nssm = os.path.join(install_dir, "nssm.exe")
        configure_service(nssm, agent_exe, install_dir)
    except Exception as e:
        print(f"Kurulum hatası: {e}")
        input("\nEnter...")
        return 1

    print("\n=== Tamam ===")
    print(f"  Klasör   : {install_dir}")
    print(f"  Supabase : {cfg['SUPABASE_URL']}")
    print(f"  Key      : {mask_secret(cfg['SUPABASE_SERVICE_KEY'])}")
    print(f"  Cihaz    : {cfg['DEVICE_IP']}:{cfg['DEVICE_PORT']}")
    print(f"  Servis   : {SERVICE_NAME}")
    print(f"  Log      : {os.path.join(install_dir, 'logs', 'sync.log')}")
    print("\nKaldırmak için: PDKSSyncSetup.exe uninstall")
    input("\nEnter ile kapat...")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nİptal.")
        raise SystemExit(1)
