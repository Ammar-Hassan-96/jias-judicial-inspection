"""Optional phone/tablet access over the local Wi-Fi. OFF by default.

Safety rules (decision 5):
- Only enabled when the owner sets JIAS_LAN=1. Otherwise the server listens on this computer only.
- HTTPS only (self-signed certificate made locally with openssl). No plain-HTTP fallback.
- A new device must be paired with a one-time 8-digit code that is shown ONLY on this computer
  (valid 5 minutes, one use). After pairing the device holds a secret token (stored hashed, 30 days).
- Every request from another device needs that token AND the normal vault password.
- Wrong pairing codes are rate limited (5 tries, then a 5 minute stop for everyone).
- The owner can revoke a device at any time from this computer.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import secrets
import socket
import subprocess
import time
from pathlib import Path

LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}
CODE_TTL = 300
DEVICE_TTL = 30 * 24 * 3600
MAX_BAD_CODES = 5
LOCK_SECONDS = 300


def enabled() -> bool:
    return os.environ.get("JIAS_LAN", "").strip() == "1"


def is_local_client(host: str | None) -> bool:
    return (host or "") in LOOPBACK


class Pairing:
    def __init__(self, folder: str | os.PathLike[str]):
        self.folder = Path(folder) / "lan"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.file = self.folder / "devices.json"
        self._code = None; self._code_until = 0.0
        self._bad = 0; self._locked_until = 0.0

    # ---- devices (tokens are stored only as hashes) ----
    def _load(self) -> dict:
        try:
            return json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self, data: dict) -> None:
        self.file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        try:
            os.chmod(self.file, 0o600)
        except OSError:
            pass

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def new_code(self) -> str:
        self._code = f"{secrets.randbelow(10**8):08d}"; self._code_until = time.time() + CODE_TTL
        return self._code

    def pair(self, code: str, device_name: str) -> str | None:
        """Returns a device token, or None. Raises PermissionError while locked."""
        now = time.time()
        if now < self._locked_until:
            raise PermissionError("locked")
        ok = bool(self._code) and now < self._code_until and secrets.compare_digest(str(code or ""), self._code)
        if not ok:
            self._bad += 1
            if self._bad >= MAX_BAD_CODES:
                self._bad = 0; self._locked_until = now + LOCK_SECONDS; self._code = None
            return None
        self._code = None; self._bad = 0
        token = secrets.token_urlsafe(32)
        data = self._load()
        data[self._hash(token)] = {"name": (device_name or "جهاز")[:40], "created": now, "expires": now + DEVICE_TTL}
        self._save(data)
        return token

    def valid(self, token: str) -> bool:
        if not token:
            return False
        entry = self._load().get(self._hash(token))
        return bool(entry) and entry["expires"] > time.time()

    def devices(self) -> list[dict]:
        return [{"id": k[:10], "name": v["name"], "created": v["created"]} for k, v in self._load().items()]

    def revoke(self, device_id: str) -> int:
        data = self._load(); keep = {k: v for k, v in data.items() if not k.startswith(device_id)}
        self._save(keep); return len(data) - len(keep)


def local_ips() -> list[str]:
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            ip = info[4][0]
            if ":" not in ip and not ip.startswith("127."):
                ips.add(ip)
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("10.255.255.255", 1)); ips.add(s.getsockname()[0]); s.close()
    except OSError:
        pass
    return sorted(i for i in ips if ipaddress.ip_address(i).is_private)


def ensure_certificate(folder: str | os.PathLike[str]) -> tuple[Path, Path]:
    """Create (once) a self-signed certificate for this computer's Wi-Fi address using openssl. Raises if impossible."""
    d = Path(folder) / "lan"; d.mkdir(parents=True, exist_ok=True)
    cert, key = d / "cert.pem", d / "key.pem"
    if cert.exists() and key.exists():
        return cert, key
    san = ",".join(["DNS:localhost", "IP:127.0.0.1"] + [f"IP:{ip}" for ip in local_ips()])
    cmd = ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "365", "-subj", "/CN=JIAS local",
           "-addext", f"subjectAltName={san}", "-keyout", str(key), "-out", str(cert)]
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("تعذر إنشاء شهادة HTTPS. ثبّت openssl المجاني (Mac/Linux مثبت عادة؛ Windows: Git for Windows يتضمنه). لن يعمل وصول الشبكة بدون HTTPS.") from exc
    try:
        os.chmod(key, 0o600)
    except OSError:
        pass
    return cert, key
