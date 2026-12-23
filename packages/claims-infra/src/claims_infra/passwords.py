"""Password hashes: scrypt from the standard library, with parameters OWASP recommends.

The parameters are stored with each hash, so they can be raised later without locking anyone out.
"""

import base64
import hashlib
import hmac
import secrets

_N, _R, _P = 2**15, 8, 3  # 32 MiB and about a tenth of a second per check


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, _N, _R, _P)
    parts = ["scrypt", str(_N), str(_R), str(_P), _encode(salt), _encode(digest)]
    return "$".join(parts)


def verify_password(password: str, stored: str) -> bool:
    _, n, r, p, salt, digest = stored.split("$")
    found = _scrypt(password, base64.b64decode(salt), int(n), int(r), int(p))
    return hmac.compare_digest(found, base64.b64decode(digest))


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=256 * n * r)


def _encode(data: bytes) -> str:
    return base64.b64encode(data).decode()
