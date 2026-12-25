"""GitHub Releases üzerinden yeni sürüm denetimi."""
from __future__ import annotations

import json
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
