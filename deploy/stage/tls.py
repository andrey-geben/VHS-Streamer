"""TLS для VHS-Streamer: самоподписанный сертификат и запуск HTTPS."""
import shutil
import socket
import subprocess
from pathlib import Path
from typing import List, Optional, Set, Tuple, Union

OPENSSL_CANDIDATES = [
    "openssl",
    r"C:\Program Files\Git\usr\bin\openssl.exe",
    r"C:\Program Files\OpenSSL-Win64\bin\openssl.exe",
]


def _openssl() -> Optional[str]:
    for candidate in OPENSSL_CANDIDATES:
        found = shutil.which(candidate) if not candidate.endswith(".exe") else (
            candidate if Path(candidate).exists() else None
        )
        if found:
            return found
    return None


def _local_ips() -> List[str]:
    ips = {"127.0.0.1"}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ips)


def ensure_certificate(cert_path: Path, key_path: Path) -> Tuple[Path, Path]:
    """Создать самоподписанный сертификат, если его ещё нет."""
    cert_path.parent.mkdir(parents=True, exist_ok=True)
    if cert_path.exists() and key_path.exists():
        return cert_path, key_path

    openssl = _openssl()
    if not openssl:
        raise RuntimeError("openssl не найден — HTTPS включить нельзя")

    host = socket.gethostname()
    san = ",".join([f"DNS:{host}", "DNS:localhost"] + [f"IP:{ip}" for ip in _local_ips()])
    command = [
        openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-keyout", str(key_path), "-out", str(cert_path),
        "-days", "825", "-subj", f"/CN={host}",
        "-addext", f"subjectAltName={san}",
    ]
    subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    return cert_path, key_path
