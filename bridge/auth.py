"""Ролевая PBKDF2-аутентификация, CSRF-защита, защита от перебора и изоляция токенов MCP."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PBKDF2_ITERATIONS = 310_000
DEFAULT_SESSION_TTL_SEC = 86400 * 7
ROLES = ("tech_sec_ops", "alfa_engineer", "product_design_data", "client_approver")
ROOM_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,47}$")


def default_rooms_for_role(role: str) -> tuple[str, ...]:
    """Возвращает совместимый список комнат по умолчанию, если в users.json не задан allowed_rooms."""
    if role == "tech_sec_ops":
        return ("partner_room", "partner_room", "team_hq", "owner_hq")
    if role == "alfa_engineer":
        return ("team_hq",)
    if role == "product_design_data":
        return ("partner_room", "partner_room")
    return ()


def normalize_allowed_rooms(raw: Any, role: str | None = None) -> tuple[str, ...]:
    """Нормализует и проверяет список slug-идентификаторов комнат субъекта."""
    if raw is None:
        return default_rooms_for_role(role or "")
    out: list[str] = []
    items = raw if isinstance(raw, (list, tuple)) else str(raw).split(",")
    for item in items:
        slug = str(item or "").strip()
        if not slug:
            continue
        if not ROOM_ID_RE.fullmatch(slug):
            raise ValueError(f"Invalid room slug: {slug!r}")
        if slug not in out:
            out.append(slug)
    return tuple(out)


@dataclass(frozen=True)
class Principal:
    """Аутентифицированный субъект (человек в веб-пульте или клиент MCP)."""

    actor_id: str
    role: str
    allowed_rooms: tuple[str, ...]
    source: str = "web"


def hash_password_pbkdf2(password: str, salt_hex: str | None = None, iterations: int = PBKDF2_ITERATIONS) -> str:
    """Хеширует пароль алгоритмом PBKDF2-HMAC-SHA256."""
    if not password:
        raise ValueError("password cannot be empty")
    salt = salt_hex or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${dk.hex()}"


def verify_password_pbkdf2(password: str, stored: str) -> bool:
    """Сверяет пароль с сохранённым PBKDF2-хешем в постоянное время."""
    try:
        alg, iters_s, salt_hex, expected_hex = stored.strip().split("$", 3)
        if alg != "pbkdf2_sha256":
            return False
        iters = int(iters_s)
        if iters < 100_000:
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), iters)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def hash_token_sha256(token: str) -> str:
    """Возвращает SHA-256 hex-дайджест Bearer-токена для хранения на сервере."""
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def make_csrf_token(session_id: str, secret: str) -> str:
    """Вычисляет детерминированный CSRF-токен, привязанный к сессии и секрету."""
    return hmac.new(secret.encode("utf-8"), f"csrf:{session_id}".encode("utf-8"), hashlib.sha256).hexdigest()


def verify_csrf_token(provided: str, session_id: str, secret: str) -> bool:
    expected = make_csrf_token(session_id, secret)
    return bool(provided) and hmac.compare_digest(provided.strip(), expected)


def sign_session(
    username: str,
    role: str,
    secret: str,
    *,
    allowed_rooms: tuple[str, ...] | list[str] | None = None,
    ttl_sec: int = DEFAULT_SESSION_TTL_SEC,
    now_ts: int | None = None,
) -> dict[str, Any]:
    """Подписывает cookie-токен веб-сессии через HMAC-SHA256."""
    if role not in ROLES:
        raise ValueError(f"Unsupported role: {role}")
    now = int(now_ts if now_ts is not None else time.time())
    session_id = secrets.token_urlsafe(18)
    rooms = list(normalize_allowed_rooms(allowed_rooms, role=role))
    payload = {
        "u": username,
        "r": role,
        "rooms": rooms,
        "sid": session_id,
        "exp": now + int(ttl_sec),
    }
    raw_b64 = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii").rstrip("=")
    sig = hmac.new(secret.encode("utf-8"), raw_b64.encode("ascii"), hashlib.sha256).hexdigest()
    return {
        "cookie": f"{raw_b64}.{sig}",
        "csrf_token": make_csrf_token(session_id, secret),
        "session_id": session_id,
        "allowed_rooms": tuple(rooms),
        "exp": payload["exp"],
    }


def verify_session(cookie_val: str, secret: str, *, now_ts: int | None = None) -> dict[str, Any] | None:
    """Проверяет подпись и срок действия cookie-сессии."""
    if not cookie_val or "." not in cookie_val or not secret:
        return None
    try:
        raw_b64, provided_sig = cookie_val.strip().split(".", 1)
        expected_sig = hmac.new(secret.encode("utf-8"), raw_b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            return None
        padded = raw_b64 + "=" * (-len(raw_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        now = int(now_ts if now_ts is not None else time.time())
        if int(payload.get("exp") or 0) <= now:
            return None
        role = str(payload.get("r") or "")
        if role not in ROLES:
            return None
        raw_rooms = payload.get("rooms")
        allowed_rooms = normalize_allowed_rooms(raw_rooms, role=role)
        sid = str(payload.get("sid") or "")
        return {
            "username": str(payload.get("u") or ""),
            "role": role,
            "allowed_rooms": allowed_rooms,
            "session_id": sid,
            "csrf_token": make_csrf_token(sid, secret),
            "exp": int(payload["exp"]),
        }
    except Exception:
        return None


class LoginRateLimiter:
    """Ограничивает частоту неудачных попыток входа по IP (защита от перебора)."""

    def __init__(self, max_failures: int = 5, window_sec: int = 60) -> None:
        self.max_failures = int(max_failures)
        self.window_sec = int(window_sec)
        self._lock = threading.Lock()
        self._failures: dict[str, list[float]] = {}

    def _prune(self, ip: str, now: float) -> list[float]:
        cutoff = now - self.window_sec
        arr = [ts for ts in self._failures.get(ip, []) if ts >= cutoff]
        if arr:
            self._failures[ip] = arr
        else:
            self._failures.pop(ip, None)
        return arr

    def is_blocked(self, ip: str, *, now_ts: float | None = None) -> bool:
        now = float(now_ts if now_ts is not None else time.monotonic())
        with self._lock:
            arr = self._prune(ip, now)
            return len(arr) >= self.max_failures

    def record_failure(self, ip: str, *, now_ts: float | None = None) -> int:
        now = float(now_ts if now_ts is not None else time.monotonic())
        with self._lock:
            arr = self._prune(ip, now)
            arr.append(now)
            self._failures[ip] = arr
            return len(arr)

    def record_success(self, ip: str) -> None:
        with self._lock:
            self._failures.pop(ip, None)


def authenticate_bearer(token: str, tokens_cfg: dict[str, Any], *, public_edge: bool) -> Principal:
    """Проверяет Bearer-токен по SHA-256 и применяет барьер для публичного края."""
    tok = (token or "").strip()
    if not tok:
        raise PermissionError("missing_bearer_token")
    digest = hash_token_sha256(tok)
    matched_entry: dict[str, Any] | None = None
    for entry in tokens_cfg.get("entries") or []:
        expected_hash = str(entry.get("sha256") or "").strip().lower()
        if expected_hash and hmac.compare_digest(digest, expected_hash):
            matched_entry = entry

    if matched_entry is None:
        raise PermissionError("invalid_bearer_token")

    role = str(matched_entry.get("role") or "")
    if role not in ROLES:
        raise PermissionError("invalid_token_role")
    try:
        rooms = normalize_allowed_rooms(matched_entry.get("allowed_rooms") or [])
    except ValueError as exc:
        raise PermissionError("token_scope_forbidden_on_public_edge") from exc
    actor_id = str(matched_entry.get("id") or role)

    if public_edge:
        if role == "tech_sec_ops":
            raise PermissionError("owner_token_forbidden_on_public_edge")
        if not rooms or "owner_hq" in rooms:
            raise PermissionError("token_scope_forbidden_on_public_edge")

    return Principal(actor_id=actor_id, role=role, allowed_rooms=rooms, source="mcp")


def authenticate_mcp_request(
    token: str,
    client_ip: str,
    tokens_cfg: dict[str, Any],
    *,
    public_edge: bool,
) -> Principal:
    """Аутентифицирует запрос /mcp/collab: по Bearer-токену либо (строго во внутреннем контуре) по trusted_peer_ips."""
    tok = (token or "").strip()
    if tok:
        return authenticate_bearer(tok, tokens_cfg, public_edge=public_edge)
    if public_edge:
        raise PermissionError("missing_bearer_token")

    peer_map = tokens_cfg.get("trusted_peer_ips")
    if isinstance(peer_map, dict):
        entry = peer_map.get((client_ip or "").strip())
        if isinstance(entry, dict):
            role = str(entry.get("role") or "")
            if role not in ROLES:
                raise PermissionError("invalid_token_role")
            try:
                rooms = normalize_allowed_rooms(entry.get("allowed_rooms"), role=role)
            except ValueError as exc:
                raise PermissionError("invalid_room_scope") from exc
            actor_id = str(entry.get("actor_id") or entry.get("id") or role)
            return Principal(actor_id=actor_id, role=role, allowed_rooms=rooms, source="mcp")
    raise PermissionError("missing_bearer_token")


def load_json_config(path: str | Path, default: dict[str, Any] | None = None) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        return dict(default or {})
    return json.loads(p.read_text(encoding="utf-8"))
