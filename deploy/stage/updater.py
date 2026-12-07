"""Обновление Streamer (git) и MediaMTX (GitHub releases)."""
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import List, Optional, Set, Tuple, Union

BASE_DIR = Path(__file__).resolve().parent
BIN_DIR = BASE_DIR / "bin"
MTX_VERSION_FILE = BIN_DIR / ".installed.json"
MTX_REPO = "bluenviron/mediamtx"


def _run(args: List[str], timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(
        args, cwd=BASE_DIR, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=timeout,
    )


def git_status() -> dict:
    result = {"branch": "", "current": "", "remote": "", "behind": 0, "ok": False, "error": ""}
    try:
        _run(["git", "fetch", "--quiet", "origin"], timeout=60)
        branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
        current = _run(["git", "rev-parse", "--short", "HEAD"]).stdout.strip()
        remote = _run(["git", "rev-parse", "--short", f"origin/{branch}"]).stdout.strip()
        behind = _run(["git", "rev-list", "--count", f"HEAD..origin/{branch}"]).stdout.strip()
        result.update(
            branch=branch, current=current, remote=remote,
            behind=int(behind or 0), ok=True,
        )
    except Exception as exc:  # noqa: BLE001
        result["error"] = str(exc)[:300]
    return result


def git_update() -> Tuple[bool, str]:
    try:
        proc = _run(["git", "pull", "--ff-only"], timeout=180)
        if proc.returncode == 0:
            return True, (proc.stdout or "Обновлено").strip()[-300:]
        return False, (proc.stderr or proc.stdout or "git pull failed").strip()[-300:]
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)[:300]


def restart_service() -> None:
    """Перезапуск: новый процесс и выход текущего."""
    subprocess.Popen(
        [sys.executable, str(BASE_DIR / "app.py")],
        cwd=str(BASE_DIR),
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        close_fds=True,
    )
    os._exit(0)


def mediamtx_local_version() -> str:
    try:
        data = json.loads(MTX_VERSION_FILE.read_text(encoding="utf-8"))
        return str(data.get("mediamtx", {}).get("version", ""))
    except Exception:  # noqa: BLE001
        return ""


def mediamtx_latest() -> dict:
    try:
        request = urllib.request.Request(
            f"https://api.github.com/repos/{MTX_REPO}/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "vhs-streamer"},
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            data = json.loads(response.read().decode("utf-8"))
        assets = [
            a for a in data.get("assets", [])
            if "windows_amd64" in a.get("name", "") and a["name"].endswith(".zip")
        ]
        return {
            "tag": data.get("tag_name", ""),
            "url": assets[0]["browser_download_url"] if assets else "",
            "asset": assets[0]["name"] if assets else "",
            "ok": bool(assets),
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)[:300]}


def mediamtx_update(url: str, version: str) -> Tuple[bool, str]:
    if not url:
        return False, "Нет ссылки на сборку MediaMTX"
    archive = BIN_DIR / "_mediamtx_update.zip"
    try:
        urllib.request.urlretrieve(url, archive)
        with zipfile.ZipFile(archive) as bundle:
            member = next((n for n in bundle.namelist() if n.endswith("mediamtx.exe")), None)
            if member is None:
                return False, "В архиве нет mediamtx.exe"
            target = BIN_DIR / "mediamtx.exe"
            temp = BIN_DIR / "mediamtx.new.exe"
            with bundle.open(member) as source, open(temp, "wb") as destination:
                destination.write(source.read())
        os.replace(temp, target)
        data = {}
        try:
            data = json.loads(MTX_VERSION_FILE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
        data.setdefault("mediamtx", {})["version"] = version.lstrip("v")
        MTX_VERSION_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return True, f"MediaMTX обновлён до {version}"
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)[:300]
    finally:
        archive.unlink(missing_ok=True)


def apk_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
