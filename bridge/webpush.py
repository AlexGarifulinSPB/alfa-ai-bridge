"""Реализация Web Push (RFC 8291 aes128gcm + RFC 8292 VAPID ES256) для Apple iOS 16.4+, Android и Desktop."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ALLOWED_PUSH_HOST_SUFFIXES = (
    ".push.apple.com",
    ".googleapis.com",
    ".google.com",
    ".mozilla.com",
    ".mozaws.net",
    ".notify.windows.com",
    ".push.services.mozilla.com",
)


class WebPushUnavailableError(RuntimeError):
    """Возникает, если библиотека cryptography недоступна в минимальном окружении."""


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(s: str) -> bytes:
    clean = str(s or "").strip().replace("+", "-").replace("/", "_")
    pad = "=" * (-len(clean) % 4)
    return base64.urlsafe_b64decode(clean + pad)


def is_allowed_push_endpoint(endpoint: str) -> bool:
    """Строгий SSRF-фильтр: разрешает только HTTPS-эндпоинты официальных браузерных Push-служб."""
    try:
        parsed = urllib.parse.urlparse(str(endpoint or "").strip())
    except Exception:
        return False
    if parsed.scheme != "https" or not parsed.hostname or not parsed.path or parsed.path == "/":
        return False
    host = parsed.hostname.lower().rstrip(".")
    if parsed.port not in (None, 443):
        return False
    return any(host == suf.lstrip(".") or host.endswith(suf) for suf in ALLOWED_PUSH_HOST_SUFFIXES)


def _require_crypto() -> tuple[Any, Any, Any, Any]:
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        return ec, hashes, decode_dss_signature, AESGCM
    except ImportError as exc:
        raise WebPushUnavailableError("cryptography package is required for Web Push") from exc


def generate_vapid_keypair() -> dict[str, str]:
    """Генерирует пару ключей P-256 для VAPID (RFC 8292): приватный скаляр d (32B) и публичную точку 0x04||X||Y (65B)."""
    ec, _, _, _ = _require_crypto()
    priv = ec.generate_private_key(ec.SECP256R1())
    nums = priv.private_numbers()
    pub_nums = nums.public_numbers
    d_bytes = nums.private_value.to_bytes(32, "big")
    pub_uncompressed = b"\x04" + pub_nums.x.to_bytes(32, "big") + pub_nums.y.to_bytes(32, "big")
    return {
        "private_key": _b64url_encode(d_bytes),
        "public_key": _b64url_encode(pub_uncompressed),
    }


def load_or_create_vapid_keys(keys_path: str | Path) -> dict[str, str]:
    """Читает или атомарно создаёт ключи VAPID с правами 0600 вне репозитория."""
    p = Path(keys_path)
    if p.is_file():
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("private_key") and data.get("public_key"):
            return {"private_key": str(data["private_key"]), "public_key": str(data["public_key"])}

    p.parent.mkdir(parents=True, exist_ok=True)
    pair = generate_vapid_keypair()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(pair, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(p)
    return pair


def _load_ec_private_key(private_key_b64: str) -> Any:
    ec, _, _, _ = _require_crypto()
    d_bytes = _b64url_decode(private_key_b64)
    if len(d_bytes) != 32:
        raise ValueError("invalid_vapid_private_key_length")
    d_int = int.from_bytes(d_bytes, "big")
    return ec.derive_private_key(d_int, ec.SECP256R1())


def build_vapid_authorization(
    endpoint: str,
    vapid_keys: dict[str, str],
    *,
    subject: str = "mailto:admin@example.com",
    ttl_sec: int = 43200,
    now_ts: int | None = None,
) -> str:
    """Формирует заголовок Authorization: vapid t=<jwt>, k=<public_key> по RFC 8292 (Apple iOS & W3C)."""
    ec, hashes, decode_dss_signature, _ = _require_crypto()
    parsed = urllib.parse.urlparse(endpoint)
    aud = f"{parsed.scheme}://{parsed.netloc}"
    now = int(now_ts if now_ts is not None else time.time())
    exp = now + max(300, min(int(ttl_sec), 86400))

    header_b64 = _b64url_encode(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode("utf-8"))
    claims_b64 = _b64url_encode(
        json.dumps({"aud": aud, "exp": exp, "sub": subject}, separators=(",", ":")).encode("utf-8")
    )
    signing_input = f"{header_b64}.{claims_b64}".encode("ascii")

    priv = _load_ec_private_key(vapid_keys["private_key"])
    der_sig = priv.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r_int, s_int = decode_dss_signature(der_sig)
    raw_sig = r_int.to_bytes(32, "big") + s_int.to_bytes(32, "big")
    jwt_token = f"{header_b64}.{claims_b64}.{_b64url_encode(raw_sig)}"
    return f"vapid t={jwt_token}, k={vapid_keys['public_key']}"


def _hkdf_sha256(salt: bytes, ikm: bytes, info: bytes, length: int) -> bytes:
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    out = b""
    prev = b""
    counter = 1
    while len(out) < length:
        prev = hmac.new(prk, prev + info + bytes([counter]), hashlib.sha256).digest()
        out += prev
        counter += 1
    return out[:length]


def encrypt_webpush_aes128gcm(
    plaintext: bytes,
    p256dh_b64: str,
    auth_b64: str,
    *,
    salt: bytes | None = None,
) -> bytes:
    """Шифрует полезную нагрузку Web Push по стандарту RFC 8291 / RFC 8188 (aes128gcm)."""
    ec, _, _, AESGCM = _require_crypto()
    ua_public_bytes = _b64url_decode(p256dh_b64)
    if len(ua_public_bytes) != 65 or ua_public_bytes[0] != 0x04:
        raise ValueError("invalid_p256dh_public_key")
    auth_secret = _b64url_decode(auth_b64)
    if len(auth_secret) < 16:
        raise ValueError("invalid_auth_secret")

    ua_pub_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public_bytes)
    as_priv_key = ec.generate_private_key(ec.SECP256R1())
    as_pub_nums = as_priv_key.public_key().public_numbers()
    as_public_bytes = b"\x04" + as_pub_nums.x.to_bytes(32, "big") + as_pub_nums.y.to_bytes(32, "big")

    ecdh_secret = as_priv_key.exchange(ec.ECDH(), ua_pub_key)
    key_info = b"WebPush: info\x00" + ua_public_bytes + as_public_bytes
    ikm = _hkdf_sha256(auth_secret, ecdh_secret, key_info, 32)

    msg_salt = salt if (salt is not None and len(salt) == 16) else secrets.token_bytes(16)
    cek = _hkdf_sha256(msg_salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf_sha256(msg_salt, ikm, b"Content-Encoding: nonce\x00", 12)

    padded_plaintext = plaintext + b"\x02"
    ciphertext = AESGCM(cek).encrypt(nonce, padded_plaintext, None)

    header = msg_salt + struct.pack(">I", 4096) + bytes([len(as_public_bytes)]) + as_public_bytes
    return header + ciphertext


def send_webpush(
    subscription: dict[str, Any],
    payload: dict[str, Any],
    vapid_keys: dict[str, str],
    *,
    subject: str = "mailto:admin@example.com",
    ttl: int = 86400,
    urgency: str = "high",
    timeout: float = 8.0,
    opener: Any = None,
) -> dict[str, Any]:
    """Отправляет зашифрованный Web Push на Apple APNs / FCM / Mozilla с защитой от SSRF."""
    endpoint = str(subscription.get("endpoint") or "").strip()
    if not is_allowed_push_endpoint(endpoint):
        return {"ok": False, "error": "disallowed_push_endpoint", "gone": False}

    raw_json = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if len(raw_json) > 3500:
        # Гарантируем попадание в лимит 4 КБ Apple Web Push
        trimmed = dict(payload)
        body_txt = str(trimmed.get("body") or "")
        trimmed["body"] = body_txt[:400] + ("…" if len(body_txt) > 400 else "")
        raw_json = json.dumps(trimmed, ensure_ascii=False).encode("utf-8")

    encrypted = encrypt_webpush_aes128gcm(
        raw_json,
        str(subscription.get("p256dh") or ""),
        str(subscription.get("auth") or ""),
    )
    auth_hdr = build_vapid_authorization(endpoint, vapid_keys, subject=subject)

    headers = {
        "Authorization": auth_hdr,
        "Content-Type": "application/octet-stream",
        "Content-Encoding": "aes128gcm",
        "TTL": str(int(ttl)),
        "Urgency": urgency if urgency in ("very-low", "low", "normal", "high") else "high",
    }
    req = urllib.request.Request(endpoint, data=encrypted, headers=headers, method="POST")
    open_fn = (opener.open if opener is not None else urllib.request.urlopen)
    try:
        with open_fn(req, timeout=timeout) as resp:
            code = int(getattr(resp, "status", 201) or 201)
            return {"ok": 200 <= code < 300, "status": code, "gone": False}
    except urllib.error.HTTPError as exc:
        gone = exc.code in (404, 410)
        return {"ok": False, "status": exc.code, "gone": gone, "error": f"http_{exc.code}"}
    except Exception as exc:
        return {"ok": False, "gone": False, "error": type(exc).__name__}
