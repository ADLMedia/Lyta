"""GitHub Releases üzerinden yeni sürüm denetimi."""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request

REPO_URL = "https://github.com/ADLMedia/Lyta"
RELEASES_URL = REPO_URL + "/releases/latest"
_API_URL = "https://api.github.com/repos/ADLMedia/Lyta/releases/latest"


def parse_version(ver: str) -> tuple[int, int, int]:
    m = re.match(r"\s*[vV]?(\d+)(?:\.(\d+))?(?:\.(\d+))?", ver or "")
    return tuple(int(g or 0) for g in m.groups()) if m else (0, 0, 0)


def is_newer(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def fetch_latest_version(timeout: float = 8.0) -> str:
    """Yayındaki son sürüm numarası; ulaşılamazsa OSError / ValueError fırlatır."""
    req = urllib.request.Request(
        _API_URL, headers={"Accept": "application/vnd.github+json", "User-Agent": "Lyta"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        tag = str(json.load(resp).get("tag_name") or "")
    if parse_version(tag) == (0, 0, 0):
        raise ValueError("tag_name")
    return tag.strip().lstrip("vV")


def _open(url: str, timeout: float):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Lyta"}), timeout=timeout)


def download_update(version: str, dest: str, on_progress=None, timeout: float = 30.0) -> str:
    """Yeni Lyta.exe'yi indirir ve yayındaki SHA-256 ile doğrular; tutmazsa dosyayı silip hata verir."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(version)
    base = f"{REPO_URL}/releases/download/v{version}/"
    with _open(base + "Lyta.exe.sha256", timeout) as resp:
        m = re.search(r"\b[0-9a-f]{64}\b", resp.read(4096).decode("ascii", "replace").lower())
    if not m:
        raise ValueError("Lyta.exe.sha256")
    digest = hashlib.sha256()
    try:
        with _open(base + "Lyta.exe", timeout) as resp, open(dest, "wb") as f:
            total, got = int(resp.headers.get("Content-Length") or 0), 0
            while chunk := resp.read(1 << 18):
                f.write(chunk)
                digest.update(chunk)
                got += len(chunk)
                if on_progress and total:
                    on_progress(got * 100 // total)
        if digest.hexdigest() != m.group():
            raise ValueError("SHA-256")
    except BaseException:
        if os.path.exists(dest):
            os.remove(dest)
        raise
    return dest


def swap_executable(new: str, exe: str) -> None:
    """Çalışan exe'yi kenara alıp yenisini yerine koyar; olmazsa eskisini geri getirir."""
    old = exe + ".old"
    if os.path.exists(old):
        os.remove(old)
    os.replace(exe, old)
    try:
        os.replace(new, exe)
    except OSError:
        os.replace(old, exe)
        raise


def remove_leftovers(exe: str) -> None:
    """Önceki güncellemeden kalan dosyaları siler; hâlâ kullanımdaysa sonraki açılışa bırakır."""
    for path in (exe + ".old", exe + ".new"):
        try:
            os.remove(path)
        except OSError:
            pass
