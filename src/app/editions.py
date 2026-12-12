"""Nyvorra access levels.

  standard   Nyvorra
  beta       free, adds pictures and videos
  alpha      adds Fix my PC          (needs a code)
  admin-     Alpha plus the ADMIN- badge   (needs a code)
  admin      Alpha plus the ADMIN badge    (needs a code)
  admin+     the owner: everything, makes codes, keeps the member list, sends invites

A code is a small signed note: {level, computer ID or "invite", when access ends, when an invite must be used by,
an id, a name}. It's signed with the owner's key (app/data/owner.json, only on the owner's computer); every
Nyvorra checks it with the public key below. A code made for a Computer ID only works on that computer. An invite
code (sent by email before the person has Nyvorra) works on the first computer it's entered on, until its
"use by" date. The owner can take access away by publishing a signed list of withdrawn code ids on GitHub, which
every Nyvorra reads with its update check.
"""
from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path

ALPHA_PUBLIC = bytes.fromhex("2a51307ff349fb93d75396a87cbad7977449b0cd150a396e37e6b751add3ad1a")
EDITIONS = ("standard", "beta", "alpha", "admin-", "admin", "admin+", "c0z")
RANK = {e: i for i, e in enumerate(EDITIONS)}
CODE_LEVELS = ("alpha", "admin", "admin+", "c0z")    # what a new code can give
READ_LEVELS = CODE_LEVELS + ("admin-",)               # old Admin- codes still work: they count as Admin
NAMES = {"standard": "Nyvorra", "beta": "Nyvorra Beta", "alpha": "Nyvorra Alpha", "admin-": "Nyvorra Admin",
         "admin": "Nyvorra Admin", "admin+": "Nyvorra Admin+", "c0z": "Nyvorra C-0Z"}
B32 = re.compile(r"[^A-Z2-7]")

import hashlib  # noqa: E402
p = 2**255 - 19
q = 2**252 + 27742317777372353535851937790883648493
def sha512(s): return hashlib.sha512(s).digest()
def modp_inv(x): return pow(x, p - 2, p)
d = -121665 * modp_inv(121666) % p
def point_add(P, Q):
    A, B = (P[1] - P[0]) * (Q[1] - Q[0]) % p, (P[1] + P[0]) * (Q[1] + Q[0]) % p
    C, D = 2 * P[3] * Q[3] * d % p, 2 * P[2] * Q[2] % p
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F, G * H, F * G, E * H)
def point_mul(s, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1: Q = point_add(Q, P)
        P = point_add(P, P); s >>= 1
    return Q
modp_sqrt_m1 = pow(2, (p - 1) // 4, p)
def recover_x(y, sign):
    if y >= p: return None
    x2 = (y * y - 1) * modp_inv(d * y * y + 1)
    if x2 == 0: return None if sign else 0
    x = pow(x2, (p + 3) // 8, p)
    if (x * x - x2) % p != 0: x = x * modp_sqrt_m1 % p
    if (x * x - x2) % p != 0: return None
    if (x & 1) != sign: x = p - x
    return x
g_y = 4 * modp_inv(5) % p
g_x = recover_x(g_y, 0)
G = (g_x, g_y, 1, g_x * g_y % p)
def point_compress(P):
    zinv = modp_inv(P[2]); x = P[0] * zinv % p; y = P[1] * zinv % p
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")
def secret_expand(secret):
    h = sha512(secret); a = int.from_bytes(h[:32], "little"); a &= (1 << 254) - 8; a |= (1 << 254)
    return a, h[32:]
def secret_to_public(secret):
    a, _ = secret_expand(secret); return point_compress(point_mul(a, G))
def sha512_modq(s): return int.from_bytes(sha512(s), "little") % q
def sign(secret, msg):
    a, prefix = secret_expand(secret); A = point_compress(point_mul(a, G))
    r = sha512_modq(prefix + msg); Rs = point_compress(point_mul(r, G))
    h = sha512_modq(Rs + A + msg); s = (r + h * a) % q
    return Rs + int.to_bytes(s, 32, "little")


def verify(pub: bytes, msg: bytes, sig: bytes) -> bool:
    """Ed25519 check (RFC 8032)."""
    if len(sig) != 64 or len(pub) != 32:
        return False
    def decompress(s):
        y = int.from_bytes(s, "little"); sign = y >> 255; y &= (1 << 255) - 1
        x = recover_x(y, sign)
        return None if x is None else (x, y, 1, x * y % p)
    A = decompress(pub)
    if not A:
        return False
    Rs = sig[:32]
    R = decompress(Rs)
    if not R:
        return False
    s = int.from_bytes(sig[32:], "little")
    if s >= q:
        return False
    h = sha512_modq(Rs + pub + msg)
    sB = point_mul(s, G)
    hA = point_mul(h, A)
    def eq(P, Q):
        return (P[0] * Q[2] - Q[0] * P[2]) % p == 0 and (P[1] * Q[2] - Q[1] * P[2]) % p == 0
    return eq(sB, point_add(R, hA))



def format_id(node_id: str) -> str:
    h = re.sub(r"[^0-9a-fA-F]", "", node_id or "").upper()[:12].ljust(12, "0")
    return f"{h[:4]}-{h[4:8]}-{h[8:12]}"


def _b32(b: bytes) -> str:
    return base64.b32encode(b).decode().rstrip("=")


def _unb32(t: str) -> bytes:
    t = B32.sub("", t.upper())
    return base64.b32decode(t + "=" * (-len(t) % 8))


# ------------------------------------------------------------------ v2 codes (NYV-...)
def make_code(secret_hex: str, level: str, computer_id: str | None = None, days: float | None = None,
              invite_days: float = 14, name: str = "", code_id: str | None = None) -> tuple[str, dict]:
    """Returns (code, info). computer_id None = an invite code."""
    if level not in CODE_LEVELS:
        raise ValueError("level")
    now = int(time.time())
    import os
    info = {"l": level, "i": code_id or os.urandom(4).hex(), "t": now,
            "c": re.sub(r"[^0-9A-F]", "", format_id(computer_id)) if computer_id else None,
            "e": now + int(days * 86400) if days else None,
            "r": None if computer_id else now + int(invite_days * 86400),
            "n": (name or "")[:24]}
    payload = json.dumps(info, separators=(",", ":"), sort_keys=True).encode()
    sig = sign(bytes.fromhex(secret_hex), b"nyv-v2|" + payload)
    blob = bytes([len(payload)]) + payload + sig
    b = _b32(blob)
    return "NYV-" + "-".join(b[k:k + 8] for k in range(0, len(b), 8)), info


def read_code(code: str) -> dict | None:
    """The signed note inside a code, or None if it isn't a real code."""
    try:
        t = B32.sub("", (code or "").upper())      # forgiving: spaces, line breaks, missing or extra dashes
        t = t[3:] if t.startswith("NYV") else t
        blob = _unb32(t)
        n = blob[0]
        payload, sig = blob[1:1 + n], blob[1 + n:1 + n + 64]
        if not verify(ALPHA_PUBLIC, b"nyv-v2|" + payload, sig):
            return None
        info = json.loads(payload.decode())
        return info if info.get("l") in READ_LEVELS else None
    except Exception:
        return None


def check_v1(code: str, computer_id: str) -> bool:
    """Alpha codes from Nyvorra v1.1 (ALPHA-...): computer-bound, never expire."""
    c = B32.sub("", (code or "").upper().replace("ALPHA", "", 1))
    if len(c) < 100:
        return False
    try:
        sig = base64.b32decode(c + "=" * (-len(c) % 8))
    except Exception:
        return False
    return verify(ALPHA_PUBLIC, b"orbit-alpha-v1|" + format_id(computer_id).encode(), sig)


def code_status(code: str, computer_id: str, redeemed_at: float | None, revoked: set[str],
                now: float | None = None) -> tuple[str | None, str]:
    """(level or None, reason). redeemed_at: when this computer first accepted the code (for invites)."""
    now = now or time.time()
    if (code or "").upper().strip().startswith("ALPHA-"):
        return ("alpha", "ok") if check_v1(code, computer_id) else (None, "This code isn't for this computer.")
    info = read_code(code)
    if not info:
        return None, "That isn't a real Nyvorra code. Copy the whole code, including NYV-."
    if info["i"] in revoked:
        return None, "This code was withdrawn by the owner."
    if info.get("c") and info["c"] != re.sub(r"[^0-9A-F]", "", format_id(computer_id)):
        return None, "This code was made for a different computer. Each code only works on one computer."
    if not info.get("c"):
        used = redeemed_at or now
        if info.get("r") and used > info["r"]:
            return None, "This invite code has run out. Ask for a new one."
    if info.get("e") and now > info["e"]:
        return None, "Your access with this code has ended."
    return info["l"], "ok"


# ------------------------------------------------------------------ the owner's withdrawn list (access.json)
def sign_access(secret_hex: str, revoked: list[str]) -> dict:
    body = {"revoked": sorted(set(revoked)), "issued": int(time.time())}
    raw = json.dumps(body, separators=(",", ":"), sort_keys=True).encode()
    return {**body, "sig": sign(bytes.fromhex(secret_hex), b"nyv-access|" + raw).hex()}


def read_access(doc: dict) -> set[str] | None:
    try:
        body = {"revoked": doc["revoked"], "issued": doc["issued"]}
        raw = json.dumps(body, separators=(",", ":"), sort_keys=True).encode()
        if verify(ALPHA_PUBLIC, b"nyv-access|" + raw, bytes.fromhex(doc["sig"])):
            return set(doc["revoked"])
    except Exception:
        pass
    return None


def owner_secret(data_dir: Path) -> str | None:
    """The owner's key, only on the owner's own computer."""
    try:
        d = json.loads((data_dir / "owner.json").read_text(encoding="utf-8"))
        sec = str(d.get("alpha_secret") or "")
        if secret_to_public(bytes.fromhex(sec)) == ALPHA_PUBLIC:
            return sec
    except Exception:
        pass
    return None
