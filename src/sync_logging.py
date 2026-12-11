"""Sync ajanı için ortak log yapılandırması."""
from __future__ import annotations

import io
import logging
import os
import sys
import time
from logging.handlers import TimedRotatingFileHandler

from src.app_paths import get_base_dir


def _force_utf8_stdio() -> None:
    """Konsol cp1252 olduğu için ş/ğ/ı orada yok. NSSM dosyasına UTF-8 yaz."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None:
            continue
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if encoding == "utf8":
            continue
        buffer = getattr(stream, "buffer", None)
        if buffer is not None:
            try:
                stream.detach()
            except Exception:
                pass
            try:
                setattr(
                    sys,
                    name,
                    io.TextIOWrapper(
                        buffer,
                        encoding="utf-8",
                        errors="replace",
                        line_buffering=True,
                        write_through=True,
                    ),
                )
                continue
            except Exception:
                pass
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _prime_stderr_bom() -> None:
    """Boş NSSM logunun başına UTF-8 işareti koy. Notepad dosyayı Türkçe açsın."""
    path = os.path.join(get_base_dir(), "logs", "nssm-stderr.log")
    try:
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return
    except OSError:
        return
    try:
        buffer = getattr(sys.stderr, "buffer", None)
        if buffer is not None:
            buffer.write(b"\xef\xbb\xbf")
            buffer.flush()
        else:
            sys.stderr.write("\ufeff")
            sys.stderr.flush()
    except Exception:
        pass


_force_utf8_stdio()
_prime_stderr_bom()


def project_root() -> str:
    return get_base_dir()


def ensure_log_dir(root: str | None = None) -> str:
    root = root or get_base_dir()
    log_dir = os.path.join(root, "logs")
    os.makedirs(log_dir, exist_ok=True)
    return log_dir


def get_retention_days() -> int:
    try:
        return max(1, int(os.getenv("LOG_RETENTION_DAYS", "14")))
    except ValueError:
        return 14


def cleanup_old_logs(log_dir: str, retention_days: int | None = None) -> int:
    """logs/ altındaki retention süresinden eski dosyaları siler."""
    days = retention_days if retention_days is not None else get_retention_days()
    cutoff = time.time() - (days * 86400)
    removed = 0
    try:
        for name in os.listdir(log_dir):
            path = os.path.join(log_dir, name)
            if not os.path.isfile(path):
                continue
            if not (name.endswith(".log") or ".log." in name):
                continue
            try:
                if os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
            except OSError:
                pass
    except OSError:
        pass
    return removed


def setup_logging(
    log_filename: str = "sync.log",
    logger_name: str | None = None,
    also_console: bool = True,
) -> logging.Logger:
    """
    Günlük rotate eden dosya logu + konsol.
    LOG_RETENTION_DAYS (varsayılan 14) kadar yedek tutulur; eskiler silinir.
    """
    root = get_base_dir()
    log_dir = ensure_log_dir(root)
    retention = get_retention_days()
    removed = cleanup_old_logs(log_dir, retention)
    log_path = os.path.join(log_dir, log_filename)

    logger = logging.getLogger(logger_name) if logger_name else logging.getLogger()
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    logger.propagate = False if logger_name else True

    fmt = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

    file_handler = TimedRotatingFileHandler(
        log_path,
        when="midnight",
        interval=1,
        backupCount=retention,
        encoding="utf-8",
        utc=False,
    )
    file_handler.setFormatter(fmt)
    file_handler.setLevel(logging.INFO)
    logger.addHandler(file_handler)

    if also_console:
        console = logging.StreamHandler()
        console.setFormatter(fmt)
        console.setLevel(logging.INFO)
        logger.addHandler(console)

    # Root logger'a da bağla ki sync.py logging.getLogger(__name__) çalışsın
    if logger_name is None:
        logging.root.handlers = logger.handlers
        logging.root.setLevel(logging.INFO)

    logging.info(
        "Log hazır: %s (saklama: %s gün%s)",
        log_path,
        retention,
        f", {removed} eski dosya silindi" if removed else "",
    )
    return logger
