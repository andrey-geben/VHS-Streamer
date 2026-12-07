"""TOTP (RFC 6238) без внешних сервисов: секрет, коды, otpauth-ссылка."""
import base64
import hashlib
import hmac
import os
import struct
import time
from urllib.parse import quote
from typing import List, Optional, Set, Union

STEP = 30
DIGITS = 6


def new_secret(size: int = 20) -> str:
    return base64.b32encode(os.urandom(size)).decode("ascii").rstrip("=")


def _code(secret: str, counter: int) -> str:
    padded = secret + "=" * (-len(secret) % 8)
    key = base64.b32decode(padded, casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 10 ** DIGITS:0{DIGITS}d}"


def code(secret: str, timestamp: Optional[float] = None) -> str:
    return _code(secret, int((timestamp or time.time()) // STEP))


def verify(secret: str, value: str, window: int = 1) -> bool:
    value = (value or "").strip().replace(" ", "")
    if not value.isdigit():
        return False
    now = int(time.time() // STEP)
    return any(
        hmac.compare_digest(_code(secret, now + shift), value)
        for shift in range(-window, window + 1)
    )


def provisioning_uri(secret: str, account: str, issuer: str = "VHS-Streamer") -> str:
    label = quote(f"{issuer}:{account}")
    return (
        f"otpauth://totp/{label}?secret={secret}"
        f"&issuer={quote(issuer)}&algorithm=SHA1&digits={DIGITS}&period={STEP}"
    )


def new_recovery_codes(count: int = 10) -> List[str]:
    return [base64.b32encode(os.urandom(5)).decode("ascii").rstrip("=") for _ in range(count)]


def hash_code(value: str) -> str:
    return hashlib.sha256(value.strip().upper().encode("utf-8")).hexdigest()
