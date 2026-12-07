"""Веб-сервер и публичный MCP-край «Альфа · Мост ИИ» (app-node, порт 8107)."""
from __future__ import annotations

import json
import os
import re
import signal
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from bridge import __version__
from bridge.auth import (
    DEFAULT_SESSION_TTL_SEC,
    LoginRateLimiter,
    ROLES,
    ROOM_ID_RE,
    load_json_config,
    normalize_allowed_rooms,
    sign_session,
    verify_csrf_token,
    verify_password_pbkdf2,
    verify_session,
)
from bridge.decisions_ui import (
    DECISIONS_ICON_SVG,
    DECISIONS_MANIFEST_JSON,
    DECISIONS_SW_JS,
    render_decisions_app_html,
)
from bridge.previews import render_preview_html
from bridge.ui_template import render_app_html, render_login_html

MAX_BODY_BYTES = 1024 * 1024
OWNER_APP_TTL_SEC = 86400 * 90
SESSION_COOKIE_NAME = "alfa_bridge_session"
TRUSTED_PROXY_IPS = {"127.0.0.1", "::1", "127.0.0.1", "127.0.0.1", "127.0.0.1", "127.0.0.1", "127.0.0.1", "127.0.0.1"}
DEFAULT_SSO_OWNER_EMAILS = ("owner@example.com", "owner@example.com")


def _resolve_sso_user(
    sso_email: str,
    sso_user: str,
    sso_groups: str,
    users_map: dict[str, Any],
) -> tuple[str, str, tuple[str, ...]] | None:
    """Сопоставляет подтверждённые заголовки Alfa SSO с ролью и комнатами Моста ИИ (fail-closed)."""
    email = str(sso_email or "").strip().lower()
    if not email:
        return None

    for uname, rec in users_map.items():
        if not isinstance(rec, dict):
            continue
        rec_email = str(rec.get("sso_email") or rec.get("email") or "").strip().lower()
        if rec_email and rec_email == email:
            role = str(rec.get("role") or "")
            if role not in ROLES:
                return None
            raw_allowed = rec.get("allowed_rooms") if "allowed_rooms" in rec else None
            if isinstance(raw_allowed, (list, tuple)) and len(raw_allowed) == 0:
                allowed_rooms: tuple[str, ...] = ()
            else:
                allowed_rooms = normalize_allowed_rooms(raw_allowed, role=role)
            return uname, role, allowed_rooms

    extra_owners = {
        e.strip().lower()
        for e in os.environ.get("BRIDGE_SSO_OWNER_EMAILS", "").split(",")
        if e.strip()
    }
    owner_emails = set(DEFAULT_SSO_OWNER_EMAILS) | extra_owners
    if email in owner_emails:
        owner_username = next(
            (u for u, ucfg in users_map.items() if isinstance(ucfg, dict) and ucfg.get("role") == "tech_sec_ops"),
            "owner",
        )
        return owner_username, "tech_sec_ops", normalize_allowed_rooms(None, role="tech_sec_ops")

    if email.endswith("@example.com"):
        groups_low = str(sso_groups or "").lower()
        if "alfa_engineer" in groups_low or "engineers" in groups_low or "team" in groups_low:
            local_part = str(sso_user or "").strip() or email.split("@", 1)[0]
            return local_part, "alfa_engineer", ("team_hq",)

    return None


class CoreHttpClient:
    """HTTP-клиент обращения веб-пульта app-node к координационному ядру app-node."""

    def __init__(self, base_url: str, core_token: str, *, timeout: float = 8.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.core_token = core_token.strip()
        self.timeout = float(timeout)

    def _do_request(
        self,
        method: str,
        path: str,
        *,
        raw_body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, Any] | bytes]:
        url = f"{self.base_url}{path}"
        hdrs = dict(headers or {})
        req = urllib.request.Request(url, data=raw_body, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = resp.read()
                try:
                    return resp.status, json.loads(data.decode("utf-8"))
                except Exception:
                    return resp.status, data
        except urllib.error.HTTPError as exc:
            data = exc.read()
            try:
                return exc.code, json.loads(data.decode("utf-8"))
            except Exception:
                return exc.code, {"ok": False, "error": f"http_{exc.code}"}

    def health(self) -> tuple[int, dict[str, Any]]:
        code, body = self._do_request("GET", "/health")
        return code, body if isinstance(body, dict) else {"ok": False}

    def internal_get(self, path: str) -> tuple[int, dict[str, Any]]:
        code, body = self._do_request(
            "GET",
            path,
            headers={"Authorization": f"Bearer {self.core_token}"},
        )
        return code, body if isinstance(body, dict) else {"ok": False, "error": "invalid_core_response"}

    def internal_post(self, path: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        code, body = self._do_request(
            "POST",
            path,
            raw_body=raw,
            headers={
                "Authorization": f"Bearer {self.core_token}",
                "Content-Type": "application/json; charset=utf-8",
            },
        )
        return code, body if isinstance(body, dict) else {"ok": False, "error": "invalid_core_response"}

    def proxy_public_mcp(self, raw_body: bytes, auth_header: str) -> tuple[int, dict[str, Any]]:
        hdrs = {
            "Content-Type": "application/json; charset=utf-8",
            "X-Bridge-Public-Edge": "1",
        }
        if auth_header:
            hdrs["Authorization"] = auth_header
        code, body = self._do_request("POST", "/mcp/collab", raw_body=raw_body, headers=hdrs)
        return code, body if isinstance(body, dict) else {"jsonrpc": "2.0", "id": None, "error": {"code": -32603, "message": "upstream_error"}}


def sanitize_state_for_role(
    payload: dict[str, Any],
    role: str,
    allowed_rooms: tuple[str, ...] | list[str] | None = None,
) -> dict[str, Any]:
    """Гарантирует на стороне веб-сервера изоляцию комнат и фильтрацию техполей для не-владельцев."""
    if role == "tech_sec_ops":
        return payload

    if allowed_rooms is None:
        allowed_set = set(normalize_allowed_rooms(None, role=role))
    else:
        allowed_set = {str(r) for r in allowed_rooms if r}
    allowed_set.discard("owner_hq")

    out = dict(payload)
    if isinstance(out.get("rooms"), list):
        out["rooms"] = [
            r
            for r in out["rooms"]
            if isinstance(r, dict) and r.get("id") in allowed_set and r.get("id") != "owner_hq"
        ]

    keep_tech_fields = role == "alfa_engineer"

    def _clean_snap(snap: dict[str, Any], room_key: str = "") -> dict[str, Any]:
        allow_hq_data = role == "alfa_engineer" and room_key == "team_hq"
        if allow_hq_data:
            clean = dict(snap)
        else:
            clean = {k: v for k, v in snap.items() if k not in ("blackboard", "file_claims")}
        if isinstance(clean.get("agreements"), list):
            cleaned_agrs = []
            for agr in clean["agreements"]:
                if isinstance(agr, dict):
                    a = dict(agr)
                    if not keep_tech_fields:
                        a.pop("changed_paths", None)
                        a.pop("preview_branch", None)
                    cleaned_agrs.append(a)
            clean["agreements"] = cleaned_agrs
        return clean

    if isinstance(out.get("snapshots"), dict):
        out["snapshots"] = {
            k: _clean_snap(v, k)
            for k, v in out["snapshots"].items()
            if k in allowed_set and k != "owner_hq" and isinstance(v, dict)
        }
    if isinstance(out.get("agreements"), list):
        snap_room = out.get("room")
        room_key = str(snap_room.get("id") or "") if isinstance(snap_room, dict) else ""
        out = _clean_snap(out, room_key)
    if isinstance(out.get("agreement"), dict) and not keep_tech_fields:
        agr_copy = dict(out["agreement"])
        agr_copy.pop("changed_paths", None)
        agr_copy.pop("preview_branch", None)
        out["agreement"] = agr_copy
    return out


def _read_secret_file(path: str | Path) -> str:
    p = Path(path)
    if p.is_file():
        return p.read_text(encoding="utf-8", errors="replace").strip()
    return ""


def create_web_handler(
    core_client: CoreHttpClient,
    users_cfg: dict[str, Any],
    session_secret: str,
    rate_limiter: LoginRateLimiter | None = None,
    *,
    secure_cookie: bool = False,
) -> type[BaseHTTPRequestHandler]:
    """Создаёт класс HTTP-обработчика веб-пульта без глобальных синглтонов."""
    limiter = rate_limiter or LoginRateLimiter(max_failures=5, window_sec=60)
    users_map: dict[str, Any] = dict(users_cfg.get("users") or {})

    class WebHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _security_headers(self, *, allow_tg_webapp: bool = False) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            if not allow_tg_webapp:
                self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Cache-Control", "no-store")
            if allow_tg_webapp:
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; script-src 'self' 'unsafe-inline' https://telegram.org; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'self' https://web.telegram.org https://*.telegram.org; base-uri 'self'; form-action 'self'",
                )
            else:
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
                )

        def _send_bytes(
            self,
            code: int,
            content_type: str,
            body: bytes,
            extra_headers: list[tuple[str, str]] | None = None,
            *,
            allow_tg_webapp: bool = False,
        ) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self._security_headers(allow_tg_webapp=allow_tg_webapp)
            for k, v in extra_headers or []:
                self.send_header(k, v)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _send_html(
            self,
            code: int,
            html_text: str,
            extra_headers: list[tuple[str, str]] | None = None,
            *,
            allow_tg_webapp: bool = False,
        ) -> None:
            self._send_bytes(
                code,
                "text/html; charset=utf-8",
                html_text.encode("utf-8"),
                extra_headers=extra_headers,
                allow_tg_webapp=allow_tg_webapp,
            )

        def _send_json(self, code: int, payload: dict[str, Any], extra_headers: list[tuple[str, str]] | None = None) -> None:
            self._send_bytes(
                code,
                "application/json; charset=utf-8",
                json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                extra_headers=extra_headers,
            )

        def _redirect(self, location: str, code: int = 302, extra_headers: list[tuple[str, str]] | None = None) -> None:
            self.send_response(code)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self._security_headers()
            for k, v in extra_headers or []:
                self.send_header(k, v)
            self.end_headers()

        def _client_ip(self) -> str:
            peer_ip = self.client_address[0] if self.client_address else "unknown"
            if peer_ip in TRUSTED_PROXY_IPS:
                real_ip = (self.headers.get("X-Real-IP") or "").strip()
                if real_ip:
                    return real_ip
            return peer_ip

        def _is_https_request(self) -> bool:
            return secure_cookie or (self.headers.get("X-Forwarded-Proto") == "https")

        def _cookie_attrs(self, max_age: int) -> str:
            attrs = [f"HttpOnly", "SameSite=Lax", "Path=/", f"Max-Age={max_age}"]
            if self._is_https_request():
                attrs.append("Secure")
            return "; ".join(attrs)

        def _read_body(self) -> bytes:
            cl = int(self.headers.get("Content-Length") or "0")
            if cl < 0 or cl > MAX_BODY_BYTES:
                raise ValueError("payload_too_large")
            return self.rfile.read(cl) if cl > 0 else b""

        def _parse_session(self) -> dict[str, Any] | None:
            raw_cookie = self.headers.get("Cookie") or ""
            if raw_cookie:
                jar = SimpleCookie()
                try:
                    jar.load(raw_cookie)
                    morsel = jar.get(SESSION_COOKIE_NAME)
                    if morsel:
                        verified = verify_session(morsel.value, session_secret)
                        if verified:
                            return verified
                except Exception:
                    pass
            hdr_tok = (self.headers.get("X-Bridge-Session") or "").strip()
            if hdr_tok:
                return verify_session(hdr_tok, session_secret)
            return None

        def _require_api_session(self, *, require_csrf: bool = False) -> dict[str, Any] | None:
            sess = self._parse_session()
            if not sess:
                self._send_json(401, {"ok": False, "error": "unauthorized"})
                return None
            if require_csrf:
                provided = self.headers.get("X-CSRF-Token") or ""
                if not verify_csrf_token(provided, sess["session_id"], session_secret):
                    self._send_json(403, {"ok": False, "error": "invalid_csrf_token"})
                    return None
            return sess

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)

            if parsed.path == "/health":
                try:
                    c_code, c_data = core_client.health()
                    ok = c_code == 200 and bool(c_data.get("ok"))
                except Exception:
                    ok = False
                    c_data = {"ok": False, "error": "core_unreachable"}
                self._send_json(
                    200 if ok else 503,
                    {"ok": ok, "service": "alfa-ai-bridge-web", "version": __version__, "core": c_data},
                )
                return

            if parsed.path == "/login":
                next_target = "/go" if (qs.get("next") or [""])[0] == "/go" else "/"
                if self._parse_session():
                    self._redirect(next_target, code=302)
                    return
                login_html = render_login_html(next_url=next_target)
                if next_target == "/go":
                    login_html = login_html.replace("</form>", '<input type="hidden" name="next" value="/go"></form>', 1)
                self._send_html(200, login_html)
                return

            if parsed.path == "/auth/sso":
                peer_ip = self.client_address[0] if self.client_address else ""
                if peer_ip not in TRUSTED_PROXY_IPS:
                    self._send_json(403, {"ok": False, "error": "untrusted_sso_proxy"})
                    return
                sso_email = self.headers.get("X-Remote-Email") or ""
                sso_user = self.headers.get("X-Remote-User") or ""
                sso_groups = self.headers.get("X-Remote-Groups") or ""
                resolved = _resolve_sso_user(sso_email, sso_user, sso_groups, users_map)
                if resolved is None:
                    self._send_html(
                        403,
                        render_login_html(
                            "Учётная запись Единого центра авторизации не подключена к Мосту ИИ. "
                            "Войдите по логину и паролю или обратитесь к администратору."
                        ),
                    )
                    return
                sso_uname, sso_role, sso_rooms = resolved
                eff_ttl = OWNER_APP_TTL_SEC if sso_role == "tech_sec_ops" else DEFAULT_SESSION_TTL_SEC
                sess = sign_session(
                    sso_uname,
                    sso_role,
                    session_secret,
                    ttl_sec=eff_ttl,
                    allowed_rooms=sso_rooms,
                )
                cookie_hdr = f"{SESSION_COOKIE_NAME}={sess['cookie']}; {self._cookie_attrs(eff_ttl)}"
                dest = "/go" if ((qs.get("next") or [""])[0] == "/go" and sso_role == "tech_sec_ops") else "/"
                self._redirect(dest, code=302, extra_headers=[("Set-Cookie", cookie_hdr)])
                return

            if parsed.path == "/manifest-decisions.json":
                self._send_bytes(200, "application/manifest+json; charset=utf-8", DECISIONS_MANIFEST_JSON.encode("utf-8"))
                return

            if parsed.path == "/decisions-icon.svg":
                self._send_bytes(200, "image/svg+xml; charset=utf-8", DECISIONS_ICON_SVG.encode("utf-8"))
                return

            if parsed.path == "/sw-decisions.js":
                self._send_bytes(
                    200,
                    "application/javascript; charset=utf-8",
                    DECISIONS_SW_JS.encode("utf-8"),
                    extra_headers=[("Service-Worker-Allowed", "/")],
                )
                return

            if parsed.path == "/go/auth":
                tok = (qs.get("t") or [""])[0].strip()
                if not tok:
                    self._send_json(400, {"ok": False, "error": "missing_token"})
                    return
                try:
                    c_code, c_data = core_client.internal_post("/internal/api/auth/magic_consume", {"token": tok})
                except Exception:
                    self._send_json(503, {"ok": False, "error": "core_unavailable"})
                    return
                if c_code != 200 or not c_data.get("ok"):
                    self._send_json(401, {"ok": False, "error": "invalid_or_expired_token"})
                    return
                uname = str(c_data.get("username") or "owner")
                sess = sign_session(uname, "tech_sec_ops", session_secret, ttl_sec=OWNER_APP_TTL_SEC)
                cookie_hdr = f"{SESSION_COOKIE_NAME}={sess['cookie']}; {self._cookie_attrs(OWNER_APP_TTL_SEC)}"
                self._redirect("/go", code=302, extra_headers=[("Set-Cookie", cookie_hdr)])
                return

            if parsed.path == "/go":
                sess = self._parse_session()
                if sess and sess["role"] != "tech_sec_ops":
                    self._send_json(403, {"ok": False, "error": "owner_role_required"})
                    return
                is_owner = bool(sess and sess["role"] == "tech_sec_ops")
                user_rec = (users_map.get(sess["username"]) if sess else None) or {}
                dname = str(user_rec.get("display_name") or "Александр")
                self._send_html(
                    200,
                    render_decisions_app_html(
                        csrf_token=sess["csrf_token"] if is_owner and sess else "",
                        authenticated=is_owner,
                        display_name=dname,
                    ),
                    allow_tg_webapp=True,
                )
                return

            def _sess_rooms(session_obj: dict[str, Any]) -> tuple[str, ...]:
                raw = session_obj.get("allowed_rooms")
                if raw is None:
                    return normalize_allowed_rooms(None, role=str(session_obj.get("role") or ""))
                return tuple(str(r) for r in raw if r)

            if parsed.path == "/":
                sess = self._parse_session()
                if not sess:
                    self._redirect("/login", code=302)
                    return
                role = sess["role"]
                sess_rooms = _sess_rooms(sess)
                user_rec = users_map.get(sess["username"]) or {}
                display_name = str(user_rec.get("display_name") or sess["username"])
                req_room = (qs.get("room") or [""])[0].strip()
                if role != "tech_sec_ops":
                    if req_room and req_room in sess_rooms and req_room != "owner_hq":
                        initial_room = req_room
                    elif sess_rooms:
                        initial_room = sess_rooms[0]
                    else:
                        initial_room = "partner_room"
                else:
                    initial_room = req_room or "partner_room"

                q = f"/internal/api/state?role={urllib.parse.quote(role)}"
                if role != "tech_sec_ops":
                    enc_rooms = ",".join(sess_rooms) if sess_rooms else "__none__"
                    q += f"&allowed_rooms={urllib.parse.quote(enc_rooms)}"
                rooms_list: list[dict[str, Any]] | None = None
                try:
                    s_code, s_data = core_client.internal_get(q)
                    if s_code == 200 and isinstance(s_data.get("rooms"), list):
                        clean_data = sanitize_state_for_role(s_data, role, sess_rooms)
                        if isinstance(clean_data.get("rooms"), list):
                            rooms_list = clean_data["rooms"]
                except Exception:
                    rooms_list = None

                page = render_app_html(
                    role=role,
                    display_name=display_name,
                    csrf_token=sess["csrf_token"],
                    initial_room=initial_room,
                    rooms=rooms_list,
                    allowed_rooms=sess_rooms,
                )
                self._send_html(200, page)
                return

            m_preview = re.fullmatch(r"/preview/([a-z0-9][a-z0-9_-]{1,47})/([a-zA-Z0-9_-]{2,80})/?", parsed.path)
            if m_preview:
                sess = self._parse_session()
                if not sess:
                    self._redirect("/login", code=302)
                    return
                room_id, agr_id = m_preview.group(1), m_preview.group(2)
                role = sess["role"]
                sess_rooms = _sess_rooms(sess)
                if not ROOM_ID_RE.fullmatch(room_id):
                    self._send_json(400, {"ok": False, "error": "invalid_room_id"})
                    return
                if role != "tech_sec_ops":
                    if room_id == "owner_hq" or room_id not in sess_rooms:
                        self._send_json(403, {"ok": False, "error": "room_forbidden"})
                        return
                q = f"/internal/api/state?role={urllib.parse.quote(role)}&room_id={urllib.parse.quote(room_id)}"
                if role != "tech_sec_ops":
                    enc_rooms = ",".join(sess_rooms) if sess_rooms else "__none__"
                    q += f"&allowed_rooms={urllib.parse.quote(enc_rooms)}"
                try:
                    code, data = core_client.internal_get(q)
                except Exception as exc:
                    self._send_json(503, {"ok": False, "error": f"core_unavailable:{type(exc).__name__}"})
                    return
                if code != 200 or not isinstance(data, dict):
                    self._send_json(code, data if isinstance(data, dict) else {"ok": False, "error": "state_error"})
                    return
                clean = sanitize_state_for_role(data, role, sess_rooms)
                agr_obj = next((a for a in clean.get("agreements") or [] if isinstance(a, dict) and a.get("id") == agr_id), None)
                room_obj = clean.get("room")
                if not isinstance(agr_obj, dict) or not isinstance(room_obj, dict):
                    self._send_json(404, {"ok": False, "error": "agreement_not_found"})
                    return
                user_rec = users_map.get(sess["username"]) or {}
                display_name = str(user_rec.get("display_name") or sess["username"])
                self._send_html(200, render_preview_html(room_obj, agr_obj, role=role, display_name=display_name))
                return

            if parsed.path == "/api/state":
                sess = self._require_api_session(require_csrf=False)
                if not sess:
                    return
                role = sess["role"]
                sess_rooms = _sess_rooms(sess)
                room_id = (qs.get("room_id") or [""])[0].strip()
                if role != "tech_sec_ops":
                    if room_id == "owner_hq" or (room_id and room_id not in sess_rooms):
                        self._send_json(403, {"ok": False, "error": "room_forbidden"})
                        return
                q = f"/internal/api/state?role={urllib.parse.quote(role)}"
                if role != "tech_sec_ops":
                    enc_rooms = ",".join(sess_rooms) if sess_rooms else "__none__"
                    q += f"&allowed_rooms={urllib.parse.quote(enc_rooms)}"
                if room_id:
                    q += f"&room_id={urllib.parse.quote(room_id)}"
                try:
                    code, data = core_client.internal_get(q)
                except Exception as exc:
                    self._send_json(503, {"ok": False, "error": f"core_unavailable:{type(exc).__name__}"})
                    return
                self._send_json(code, sanitize_state_for_role(data, role, sess_rooms))
                return

            if parsed.path == "/api/export":
                sess = self._require_api_session(require_csrf=False)
                if not sess:
                    return
                if sess["role"] != "tech_sec_ops":
                    self._send_json(403, {"ok": False, "error": "export_forbidden"})
                    return
                room_id = urllib.parse.quote((qs.get("room_id") or ["owner_hq"])[0])
                mode = urllib.parse.quote((qs.get("mode") or ["owner"])[0])
                try:
                    code, data = core_client.internal_get(f"/internal/api/export?room_id={room_id}&mode={mode}")
                except Exception as exc:
                    self._send_json(503, {"ok": False, "error": f"core_unavailable:{type(exc).__name__}"})
                    return
                self._send_json(code, data)
                return

            if parsed.path == "/api/decisions":
                sess = self._require_api_session(require_csrf=False)
                if not sess:
                    return
                if sess["role"] != "tech_sec_ops":
                    self._send_json(403, {"ok": False, "error": "owner_role_required"})
                    return
                uname = urllib.parse.quote(str(sess.get("username") or "owner"))
                skip_ext = "1" if (qs.get("skip_external") or ["0"])[0] == "1" else "0"
                try:
                    code, data = core_client.internal_get(f"/internal/api/decisions?username={uname}&skip_external={skip_ext}")
                except Exception as exc:
                    self._send_json(503, {"ok": False, "error": f"core_unavailable:{type(exc).__name__}"})
                    return
                self._send_json(code, data)
                return

            self._send_json(404, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)

            if parsed.path == "/mcp/collab":
                try:
                    raw_body = self._read_body()
                except Exception as exc:
                    self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}})
                    return
                try:
                    code, data = core_client.proxy_public_mcp(raw_body, self.headers.get("Authorization") or "")
                except Exception:
                    self._send_json(503, {"jsonrpc": "2.0", "id": None, "error": {"code": -32000, "message": "core_unreachable"}})
                    return
                self._send_json(code, data)
                return

            if parsed.path == "/login":
                ip = self._client_ip()
                ctype = (self.headers.get("Content-Type") or "").lower()
                is_json = "application/json" in ctype

                if limiter.is_blocked(ip):
                    if is_json:
                        self._send_json(429, {"ok": False, "error": "rate_limited"})
                    else:
                        self._send_html(429, render_login_html("Слишком много неудачных попыток входа. Попробуйте через минуту."))
                    return

                try:
                    raw_body = self._read_body()
                    next_after_login = "/"
                    if is_json:
                        obj = json.loads(raw_body.decode("utf-8"))
                        username = str(obj.get("username") or "").strip()
                        password = str(obj.get("password") or "")
                        if obj.get("next") == "/go":
                            next_after_login = "/go"
                    else:
                        form = urllib.parse.parse_qs(raw_body.decode("utf-8"), keep_blank_values=True)
                        username = (form.get("username") or [""])[0].strip()
                        password = (form.get("password") or [""])[0]
                        if (form.get("next") or [""])[0] == "/go":
                            next_after_login = "/go"
                except Exception:
                    self._send_json(400, {"ok": False, "error": "bad_login_payload"})
                    return

                rec = users_map.get(username)
                valid = isinstance(rec, dict) and verify_password_pbkdf2(password, str(rec.get("password_hash") or ""))
                if not valid:
                    limiter.record_failure(ip)
                    if is_json:
                        self._send_json(401, {"ok": False, "error": "invalid_credentials"})
                    else:
                        self._send_html(401, render_login_html("Неверный логин или пароль."))
                    return

                limiter.record_success(ip)
                role = str(rec.get("role") or "")
                if role not in ROLES:
                    self._send_json(403, {"ok": False, "error": "invalid_role"})
                    return
                raw_allowed = rec.get("allowed_rooms") if "allowed_rooms" in rec else None
                if isinstance(raw_allowed, (list, tuple)) and len(raw_allowed) == 0:
                    allowed_rooms: tuple[str, ...] = ()
                else:
                    allowed_rooms = normalize_allowed_rooms(raw_allowed, role=role)
                eff_ttl = OWNER_APP_TTL_SEC if (role == "tech_sec_ops" and next_after_login == "/go") else DEFAULT_SESSION_TTL_SEC
                sess = sign_session(
                    username,
                    role,
                    session_secret,
                    ttl_sec=eff_ttl,
                    allowed_rooms=allowed_rooms,
                )
                cookie_hdr = f"{SESSION_COOKIE_NAME}={sess['cookie']}; {self._cookie_attrs(eff_ttl)}"
                if is_json:
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "role": role,
                            "allowed_rooms": list(allowed_rooms),
                            "csrf_token": sess["csrf_token"],
                        },
                        extra_headers=[("Set-Cookie", cookie_hdr)],
                    )
                else:
                    dest = "/go" if (next_after_login == "/go" and role == "tech_sec_ops") else "/"
                    self._redirect(dest, code=303, extra_headers=[("Set-Cookie", cookie_hdr)])
                return

            if parsed.path == "/api/tg_webapp_auth":
                ip = self._client_ip()
                if limiter.is_blocked(ip):
                    self._send_json(429, {"ok": False, "error": "rate_limited"})
                    return
                try:
                    raw_body = self._read_body()
                    obj = json.loads(raw_body.decode("utf-8") or "{}")
                    init_data = str(obj.get("init_data") or "").strip()
                except Exception:
                    self._send_json(400, {"ok": False, "error": "bad_payload"})
                    return
                if not init_data:
                    self._send_json(400, {"ok": False, "error": "missing_init_data"})
                    return
                try:
                    c_code, c_data = core_client.internal_post("/internal/api/auth/tg_webapp", {"init_data": init_data})
                except Exception:
                    self._send_json(503, {"ok": False, "error": "core_unavailable"})
                    return
                if c_code != 200 or not c_data.get("ok"):
                    limiter.record_failure(ip)
                    self._send_json(401, {"ok": False, "error": str(c_data.get("error") or "invalid_webapp_auth")})
                    return
                limiter.record_success(ip)
                owner_username = next(
                    (u for u, ucfg in users_map.items() if isinstance(ucfg, dict) and ucfg.get("role") == "tech_sec_ops"),
                    "owner",
                )
                sess = sign_session(owner_username, "tech_sec_ops", session_secret, ttl_sec=OWNER_APP_TTL_SEC)
                cookie_hdr = f"{SESSION_COOKIE_NAME}={sess['cookie']}; {self._cookie_attrs(OWNER_APP_TTL_SEC)}"
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "role": "tech_sec_ops",
                        "csrf_token": sess["csrf_token"],
                        "session_token": sess["cookie"],
                    },
                    extra_headers=[("Set-Cookie", cookie_hdr)],
                )
                return

            if parsed.path == "/logout":
                sess = self._parse_session()
                raw_body = b""
                try:
                    raw_body = self._read_body()
                except Exception:
                    pass
                csrf_hdr = self.headers.get("X-CSRF-Token") or ""
                if not csrf_hdr and raw_body:
                    form = urllib.parse.parse_qs(raw_body.decode("utf-8", errors="replace"))
                    csrf_hdr = (form.get("csrf_token") or [""])[0]
                if sess and not verify_csrf_token(csrf_hdr, sess["session_id"], session_secret):
                    self._send_json(403, {"ok": False, "error": "invalid_csrf_token"})
                    return
                clear_cookie = f"{SESSION_COOKIE_NAME}=; {self._cookie_attrs(0)}"
                self._redirect("/login", code=303, extra_headers=[("Set-Cookie", clear_cookie)])
                return

            sess = self._require_api_session(require_csrf=True)
            if not sess:
                return

            try:
                raw_body = self._read_body()
                body = json.loads(raw_body.decode("utf-8") or "{}")
                if not isinstance(body, dict):
                    raise ValueError("json_object_required")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return

            role = sess["role"]
            raw_sess_rooms = sess.get("allowed_rooms")
            if raw_sess_rooms is None:
                sess_rooms = normalize_allowed_rooms(None, role=role)
            else:
                sess_rooms = tuple(str(r) for r in raw_sess_rooms if r)
            user_rec = users_map.get(sess["username"]) or {}
            display_name = str(user_rec.get("display_name") or sess["username"])
            room_id = str(body.get("room_id") or "")

            if parsed.path in ("/api/policy", "/api/rooms", "/api/decisions/act", "/api/decisions/magic_link", "/api/push/subscribe", "/api/push/test") and role != "tech_sec_ops":
                self._send_json(403, {"ok": False, "error": "owner_role_required"})
                return

            if parsed.path == "/api/decisions/magic_link":
                try:
                    c_code, c_data = core_client.internal_post(
                        "/internal/api/auth/magic_create",
                        {"username": sess["username"], "ttl_sec": 900},
                    )
                except Exception as exc:
                    self._send_json(503, {"ok": False, "error": f"core_unavailable:{type(exc).__name__}"})
                    return
                if c_code != 200 or not c_data.get("ok"):
                    self._send_json(502, {"ok": False, "error": "magic_create_failed"})
                    return
                pub_base = os.environ.get("BRIDGE_PUBLIC_BASE_URL", "https://app.example.com").rstrip("/")
                self._send_json(200, {"ok": True, "url": f"{pub_base}/go/auth?t={c_data['token']}", "expires_at": c_data.get("expires_at")})
                return

            if parsed.path == "/api/push/subscribe":
                forwarded_sub = dict(body)
                forwarded_sub["actor_role"] = role
                forwarded_sub["actor_id"] = sess["username"]
                forwarded_sub["user_agent"] = self.headers.get("User-Agent") or ""
                try:
                    c_code, c_data = core_client.internal_post("/internal/api/push/subscribe", forwarded_sub)
                except Exception as exc:
                    self._send_json(503, {"ok": False, "error": f"core_unavailable:{type(exc).__name__}"})
                    return
                self._send_json(c_code, c_data)
                return

            if parsed.path == "/api/push/test":
                try:
                    c_code, c_data = core_client.internal_post(
                        "/internal/api/push/notify",
                        {
                            "title": "Альфа · Решения",
                            "body": "Уведомления на твой iPhone работают 24/7. Нажми, чтобы открыть очередь.",
                            "url": "/go",
                            "tag": "alfa-push-test",
                        },
                    )
                except Exception as exc:
                    self._send_json(503, {"ok": False, "error": f"core_unavailable:{type(exc).__name__}"})
                    return
                self._send_json(c_code, c_data)
                return

            if parsed.path == "/api/decisions/act":
                forwarded_act = dict(body)
                forwarded_act["actor_role"] = role
                forwarded_act["actor_id"] = sess["username"]
                try:
                    c_code, c_data = core_client.internal_post("/internal/api/decisions/act", forwarded_act)
                except Exception as exc:
                    self._send_json(503, {"ok": False, "error": f"core_unavailable:{type(exc).__name__}"})
                    return
                self._send_json(c_code, c_data)
                return

            if parsed.path in ("/api/blackboard", "/api/claims"):
                if role == "tech_sec_ops":
                    pass
                elif role == "alfa_engineer":
                    hq_room = str(body.get("room_id") or "team_hq")
                    if hq_room != "team_hq" or "team_hq" not in sess_rooms:
                        self._send_json(403, {"ok": False, "error": "room_forbidden"})
                        return
                    body["room_id"] = "team_hq"
                else:
                    self._send_json(403, {"ok": False, "error": "owner_role_required"})
                    return

            if parsed.path in ("/api/propose", "/api/negotiate", "/api/stage"):
                if role != "tech_sec_ops":
                    if room_id == "owner_hq" or room_id not in sess_rooms:
                        self._send_json(403, {"ok": False, "error": "room_forbidden"})
                        return

            # Принудительно подставляем доверенные роль, источник и имя субъекта из серверной сессии
            forwarded = dict(body)
            forwarded["actor_role"] = role
            forwarded["actor_id"] = sess["username"]
            forwarded["author_name"] = display_name
            forwarded["source"] = "web"
            if role != "tech_sec_ops" or ("allowed_rooms" in user_rec and isinstance(user_rec.get("allowed_rooms"), (list, tuple))):
                forwarded["allowed_rooms"] = list(sess_rooms)

            route_map = {
                "/api/rooms": "/internal/api/rooms",
                "/api/propose": "/internal/api/propose",
                "/api/negotiate": "/internal/api/negotiate",
                "/api/stage": "/internal/api/stage",
                "/api/policy": "/internal/api/policy",
                "/api/blackboard": "/internal/api/blackboard",
                "/api/claims": "/internal/api/claims",
            }
            target = route_map.get(parsed.path)
            if not target:
                self._send_json(404, {"ok": False, "error": "not_found"})
                return

            try:
                code, data = core_client.internal_post(target, forwarded)
            except Exception as exc:
                self._send_json(503, {"ok": False, "error": f"core_unavailable:{type(exc).__name__}"})
                return
            self._send_json(code, sanitize_state_for_role(data, role, sess_rooms))

    return WebHandler


def main() -> None:
    host = os.environ.get("BRIDGE_WEB_HOST", "0.0.0.0")
    port = int(os.environ.get("BRIDGE_WEB_PORT", "8107"))
    core_url = os.environ.get("BRIDGE_CORE_URL", "http://127.0.0.1:8795")

    core_token = os.environ.get("BRIDGE_CORE_TOKEN", "").strip() or _read_secret_file(
        os.environ.get("BRIDGE_CORE_TOKEN_PATH", "/etc/alfa-ai-bridge/core-client.token")
    )
    session_secret = os.environ.get("BRIDGE_SESSION_SECRET", "").strip() or _read_secret_file(
        os.environ.get("BRIDGE_SESSION_SECRET_PATH", "/etc/alfa-ai-bridge/session.secret")
    )
    if not core_token or not session_secret:
        raise RuntimeError("BRIDGE_CORE_TOKEN and BRIDGE_SESSION_SECRET must be configured")

    users_path = Path(os.environ.get("BRIDGE_USERS_PATH", "/etc/alfa-ai-bridge/users.json"))
    users_cfg = load_json_config(users_path, {"users": {}})
    secure_cookie = os.environ.get("BRIDGE_SECURE_COOKIE", "0") == "1"

    core_client = CoreHttpClient(core_url, core_token)
    handler_cls = create_web_handler(core_client, users_cfg, session_secret, secure_cookie=secure_cookie)
    server = ThreadingHTTPServer((host, port), handler_cls)

    def _shutdown(signum: int, _frame: Any) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)
    print(f"alfa-ai-bridge-web listening on {host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
