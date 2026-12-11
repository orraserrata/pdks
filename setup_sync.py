"""
PDKS Sync kurulum / güncelleme sihirbazı.

- Python bağımlılıklarını yükler
- Cihaz IP ve log saklama süresini sorar (.env)
- Windows hizmetini kurar veya günceller (yeniden çalıştırmada güvenli)

Yönetici olarak çalıştırın:
  python setup_sync.py
  veya setup_sync.bat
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
ROOT = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(ROOT, ".env")
ENV_EXAMPLE = os.path.join(ROOT, ".env.example")
REQUIREMENTS = os.path.join(ROOT, "requirements-sync.txt")


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def run(cmd, check=True, capture=False):
    print(f"> {' '.join(cmd)}")
    return subprocess.run(
        cmd,
        cwd=ROOT,
        check=check,
        text=True,
        capture_output=capture,
    )


def read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    if not os.path.exists(ENV_PATH):
        return values
    with open(ENV_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            values[key.strip()] = val.strip()
    return values


def upsert_env(updates: dict[str, str]) -> None:
    """Mevcut .env anahtarlarını koruyarak verilenleri yazar/günceller."""
    if not os.path.exists(ENV_PATH) and os.path.exists(ENV_EXAMPLE):
        shutil.copyfile(ENV_EXAMPLE, ENV_PATH)

    lines: list[str] = []
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()

    remaining = dict(updates)
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                new_lines.append(f"{key}={remaining.pop(key)}")
                continue
        new_lines.append(line)

    if remaining:
        if new_lines and new_lines[-1].strip():
            new_lines.append("")
        new_lines.append("# --- setup_sync.py ---")
        for key, val in remaining.items():
            new_lines.append(f"{key}={val}")

    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(new_lines).rstrip() + "\n")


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


def find_nssm() -> str | None:
    local = os.path.join(ROOT, "tools", "nssm.exe")
    if os.path.isfile(local):
        return local
    found = shutil.which("nssm")
    return found


def find_python() -> str:
    return sys.executable


def service_exists(name: str = SERVICE_NAME) -> bool:
    r = subprocess.run(
        ["sc", "query", name],
        capture_output=True,
        text=True,
    )
    return r.returncode == 0


def service_stop(name: str = SERVICE_NAME) -> None:
    if not service_exists(name):
        return
    print(f"Servis durduruluyor: {name}")
    subprocess.run(["sc", "stop", name], capture_output=True, text=True)
    for _ in range(20):
        r = subprocess.run(["sc", "query", name], capture_output=True, text=True)
        out = (r.stdout or "") + (r.stderr or "")
        if "STOPPED" in out or "exists" in out.lower():
            break
        if "FAILED 1060" in out:
            break
        time.sleep(0.5)


def install_with_nssm(nssm: str, python_exe: str) -> None:
    loop_script = os.path.join(ROOT, "sync_loop.py")
    exists = service_exists()

    if exists:
        print("Mevcut hizmet bulundu → güncelleniyor (stop → configure → start)")
        service_stop()
        run([nssm, "set", SERVICE_NAME, "Application", python_exe], check=False)
        run([nssm, "set", SERVICE_NAME, "AppDirectory", ROOT], check=False)
        run([nssm, "set", SERVICE_NAME, "AppParameters", f'"{loop_script}"'], check=False)
    else:
        print("Yeni hizmet oluşturuluyor (NSSM)...")
        run([nssm, "install", SERVICE_NAME, python_exe, loop_script])
        run([nssm, "set", SERVICE_NAME, "AppDirectory", ROOT])
        run([nssm, "set", SERVICE_NAME, "DisplayName", SERVICE_DISPLAY])
        run(
            [
                nssm,
                "set",
                SERVICE_NAME,
                "Description",
                "PDKS cihazından veri senkronizasyonu (5 dk)",
            ]
        )
        run([nssm, "set", SERVICE_NAME, "Start", "SERVICE_AUTO_START"])

    # NSSM stdout'u ayrı tutmayalım; uygulama kendi rotate logunu yazıyor
    logs = os.path.join(ROOT, "logs")
    os.makedirs(logs, exist_ok=True)
    run([nssm, "set", SERVICE_NAME, "AppStdout", os.path.join(logs, "nssm-stdout.log")], check=False)
    run([nssm, "set", SERVICE_NAME, "AppStderr", os.path.join(logs, "nssm-stderr.log")], check=False)
    run([nssm, "set", SERVICE_NAME, "AppRotateFiles", "1"], check=False)
    run([nssm, "set", SERVICE_NAME, "AppRotateBytes", "2097152"], check=False)
    run([nssm, "reset", SERVICE_NAME, "AppEnvironmentExtra"], check=False)

    run(["sc", "start", SERVICE_NAME], check=False)


def install_with_pywin32() -> None:
    """NSSM yoksa pywin32 service kullan."""
    install_script = os.path.join(ROOT, "install_service.py")
    if service_exists():
        print("Mevcut pywin32 hizmeti → stop / update / start")
        run([sys.executable, install_script, "stop"], check=False)
        run([sys.executable, install_script, "update"], check=False)
        run([sys.executable, install_script, "start"], check=False)
    else:
        print("Yeni pywin32 hizmeti kuruluyor...")
        run([sys.executable, install_script, "install"])
        run([sys.executable, install_script, "start"], check=False)


def install_deps() -> None:
    print("\n=== Bağımlılıklar yükleniyor ===")
    run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"], check=False)
    if os.path.isfile(REQUIREMENTS):
        run([sys.executable, "-m", "pip", "install", "-r", REQUIREMENTS])
    else:
        run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "pyzk",
                "supabase",
                "python-dotenv",
                "pywin32",
            ]
        )


def mask_secret(value: str) -> str:
    if not value:
        return "(boş)"
    if len(value) <= 12:
        return "***"
    return f"{value[:6]}...{value[-4:]}"


def configure_env() -> dict[str, str]:
    print("\n=== Yapılandırma ===")
    current = read_env()

    default_url = current.get(
        "SUPABASE_URL",
        current.get("REACT_APP_SUPABASE_URL", ""),
    )
    while True:
        supabase_url = ask("Supabase URL", default_url or None)
        if supabase_url and supabase_url.startswith("https://"):
            break
        print("Geçerli bir https:// URL girin.")

    default_key = current.get("SUPABASE_SERVICE_KEY", "")
    while True:
        # Mevcut key varsa Enter ile koru; göstermeden varsayılan kullan
        if default_key:
            print(f"Mevcut Service Role key: {mask_secret(default_key)}")
            supabase_key = ask(
                "Supabase Service Role key (Enter = mevcut kalsın)",
                default_key,
            )
        else:
            supabase_key = ask("Supabase Service Role key")
        if supabase_key and len(supabase_key) > 20:
            break
        print("Service Role key zorunlu (anon key değil).")

    while True:
        ip = ask("Cihaz IP adresi", current.get("DEVICE_IP", "192.168.0.139"))
        if valid_ip(ip):
            break
        print("Geçersiz IP. Örnek: 192.168.0.139")

    port = ask("Cihaz portu", current.get("DEVICE_PORT", "4370"))
    if not port.isdigit():
        port = "4370"

    retention = ask(
        "Log saklama süresi (gün)", current.get("LOG_RETENTION_DAYS", "14")
    )
    if not retention.isdigit() or int(retention) < 1:
        retention = "14"

    interval = ask(
        "Sync aralığı (saniye)", current.get("SYNC_INTERVAL_SECONDS", "300")
    )
    if not interval.isdigit() or int(interval) < 30:
        interval = "300"

    clear_data = ask(
        "Her sync sonrası cihaz verisini sil? (true/false)",
        current.get("SYNC_CLEAR_DEVICE_DATA", "true"),
    ).lower()
    if clear_data not in ("true", "false"):
        clear_data = "true"

    updates = {
        "SUPABASE_URL": supabase_url,
        "SUPABASE_SERVICE_KEY": supabase_key,
        "DEVICE_IP": ip,
        "DEVICE_PORT": port,
        "LOG_RETENTION_DAYS": retention,
        "SYNC_INTERVAL_SECONDS": interval,
        "SYNC_CLEAR_DEVICE_DATA": clear_data,
    }
    upsert_env(updates)
    print(f".env güncellendi: {ENV_PATH}")
    return updates


def main() -> int:
    os.chdir(ROOT)
    print("========================================")
    print(" PDKS Sync Kurulum / Güncelleme")
    print("========================================")

    if os.name != "nt":
        print("Bu kurulum yalnızca Windows içindir.")
        return 1

    if not is_admin():
        print(
            "Yönetici yetkisi gerekli.\n"
            "PowerShell'i 'Yönetici olarak çalıştır' ile açıp tekrar deneyin:\n"
            f"  cd \"{ROOT}\"\n"
            "  python setup_sync.py"
        )
        return 1

    install_deps()
    cfg = configure_env()

    print("\n=== Windows hizmeti ===")
    nssm = find_nssm()
    python_exe = find_python()

    if nssm:
        print(f"NSSM bulundu: {nssm}")
        install_with_nssm(nssm, python_exe)
    else:
        print(
            "NSSM bulunamadı. pywin32 servisi kullanılacak.\n"
            "  İpucu: tools\\nssm.exe koyarsanız bir sonraki kurulumda NSSM tercih edilir."
        )
        try:
            install_with_pywin32()
        except subprocess.CalledProcessError as e:
            print(f"pywin32 servis kurulumu başarısız: {e}")
            print("pywin32 kurulu mu?  pip install pywin32  ve  python install_service.py --help")
            return 1

    print("\n=== Tamam ===")
    print(f"  Supabase  : {cfg['SUPABASE_URL']}")
    print(f"  Service key: {mask_secret(cfg['SUPABASE_SERVICE_KEY'])}")
    print(f"  Cihaz     : {cfg['DEVICE_IP']}:{cfg['DEVICE_PORT']}")
    print(f"  Aralık    : {cfg['SYNC_INTERVAL_SECONDS']} sn")
    print(f"  Log sakla : {cfg['LOG_RETENTION_DAYS']} gün → {os.path.join(ROOT, 'logs')}")
    print(f"  Servis    : {SERVICE_NAME}")
    print("\nDurum:  sc query PDKSSyncService")
    print("Log:    type logs\\sync.log")
    print(
        "\nTekrar setup çalıştırırsanız: servis güncellenir; "
        "URL/key/IP yeniden sorulur (mevcut değerler varsayılan gelir)."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nİptal edildi.")
        raise SystemExit(1)
