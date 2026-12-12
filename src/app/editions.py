"""Orbit editions: Orbit, Orbit Beta (free) and Orbit Alpha (needs an acceptance code).

An Alpha code is an Ed25519 signature of this computer's ID, made by the owner's copy of Orbit (the one with
app/data/owner.json). Every Orbit can check a code with the public key below, but only the owner's copy can make
one. A code only works on the computer it was made for, so it can't be passed on and used again elsewhere.
"""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

ALPHA_PUBLIC = bytes.fromhex("2a51307ff349fb93d75396a87cbad7977449b0cd150a396e37e6b751add3ad1a")
EDITIONS = ("standard", "beta", "alpha")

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


def _msg(computer_id: str) -> bytes:
    return b"orbit-alpha-v1|" + format_id(computer_id).encode()


def make_code(secret_hex: str, computer_id: str) -> str:
    sig = sign(bytes.fromhex(secret_hex), _msg(computer_id))
    b = base64.b32encode(sig).decode().rstrip("=")
    return "ALPHA-" + "-".join(b[i:i + 8] for i in range(0, len(b), 8))


def check_code(code: str, computer_id: str) -> bool:
    c = re.sub(r"[^A-Z2-7]", "", (code or "").upper().replace("ALPHA", "", 1))
    if len(c) < 100:
        return False
    try:
        sig = base64.b32decode(c + "=" * (-len(c) % 8))
    except Exception:
        return False
    return verify(ALPHA_PUBLIC, _msg(computer_id), sig)


def owner_secret(data_dir: Path) -> str | None:
    """The owner's key, only on the owner's own Orbit."""
    try:
        d = json.loads((data_dir / "owner.json").read_text(encoding="utf-8"))
        sec = str(d.get("alpha_secret") or "")
        if secret_to_public(bytes.fromhex(sec)) == ALPHA_PUBLIC:
            return sec
    except Exception:
        pass
    return None
