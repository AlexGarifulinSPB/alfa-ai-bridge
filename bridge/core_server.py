"""HTTP-сервер координационного ядра «Альфа · Мост ИИ» (app-node, порт 8795)."""
from __future__ import annotations

import json
import os
import signal
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from bridge import __version__
from bridge.auth import (
    Principal,
    ROLES,
    authenticate_bearer,
    authenticate_mcp_request,
    load_json_config,
    normalize_allowed_rooms,
)
from bridge.decisions import (
    _get_router_credentials,
    broadcast_owner_push,
    build_decisions_snapshot,
    execute_decision,
    verify_telegram_webapp,
)
from bridge.exporter import export_owner_markdown, export_shared_markdown
from bridge.mcp_collab import dispatch_collab_jsonrpc
from bridge.mediator import MediatorEngine
from bridge.store import BridgeStore
from bridge.webpush import is_allowed_push_endpoint

MAX_BODY_BYTES = 1024 * 1024


def create_core_handler(
    store: BridgeStore,
    mediator: MediatorEngine,
    tokens_cfg: dict[str, Any],
    *,
    vapid_keys_path: str | Path | None = None,
) -> type[BaseHTTPRequestHandler]:
    """Создаёт класс обработчика HTTP-запросов ядра без глобального разделяемого состояния."""
    resolved_vapid = Path(
        vapid_keys_path
        or os.environ.get("BRIDGE_VAPID_KEYS_PATH")
        or (store.db_path.parent / "vapid_keys.json")
    )
    if mediator.push_notifier is None:
        mediator.push_notifier = lambda title, msg, tag: broadcast_owner_push(
            store, resolved_vapid, title=title, body=msg, url="/go", tag=tag
        )

    class CoreHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: Any) -> None:
            if payload is None:
                self.send_response(code)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            cl_raw = self.headers.get("Content-Length") or "0"
            cl = int(cl_raw)
            if cl <= 0:
                return {}
            if cl > MAX_BODY_BYTES:
                raise ValueError("payload_too_large")
            raw = self.rfile.read(cl)
            obj = json.loads(raw.decode("utf-8"))
            if not isinstance(obj, dict):
                raise ValueError("json_object_required")
            return obj

        def _bearer_token(self) -> str:
            auth = self.headers.get("Authorization") or ""
            return auth[7:].strip() if auth.startswith("Bearer ") else ""

        def _auth_internal(self) -> Principal | None:
            is_edge = bool(
                self.headers.get("X-Bridge-Public-Edge") == "1"
                or self.headers.get("X-Forwarded-For")
                or self.headers.get("Origin")
            )
            if is_edge:
                self._send_json(403, {"ok": False, "error": "internal_endpoint_forbidden_on_edge"})
                return None
            tok_val = self._bearer_token()
            try:
                p = authenticate_bearer(tok_val, tokens_cfg, public_edge=False)
            except PermissionError as exc:
                import hmac as _hmac

                _, shared_router_key = _get_router_credentials()
                if tok_val and shared_router_key and _hmac.compare_digest(tok_val, shared_router_key):
                    return Principal(
                        actor_id="router_node",
                        role="tech_sec_ops",
                        allowed_rooms=tuple(r["id"] for r in store.list_rooms_for_role("tech_sec_ops")),
                        source="internal",
                    )
                code = 401 if "missing" in str(exc) or "invalid" in str(exc) else 403
                self._send_json(code, {"ok": False, "error": str(exc)})
                return None
            if p.role != "tech_sec_ops":
                self._send_json(403, {"ok": False, "error": "owner_core_token_required"})
                return None
            return p

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/health":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "service": "alfa-ai-bridge-core",
                        "version": __version__,
                        "rooms": store.count_rooms(),
                    },
                )
                return

            principal = self._auth_internal()
            if principal is None:
                return

            qs = urllib.parse.parse_qs(parsed.query)
            if parsed.path == "/internal/api/state":
                role = (qs.get("role") or ["tech_sec_ops"])[0]
                if role not in ROLES:
                    self._send_json(400, {"ok": False, "error": "invalid_role"})
                    return
                allowed_rooms: tuple[str, ...] | None = None
                if "allowed_rooms" in qs:
                    raw_ar = (qs.get("allowed_rooms") or [""])[0].strip()
                    if raw_ar in ("", "__none__"):
                        allowed_rooms = ()
                    else:
                        parsed_ar = [x.strip() for x in raw_ar.split(",") if x.strip()]
                        allowed_rooms = normalize_allowed_rooms(parsed_ar, role=role)
                room_id = (qs.get("room_id") or [""])[0].strip()
                rooms = store.list_rooms_for_role(role, allowed_rooms=allowed_rooms)
                if room_id:
                    try:
                        snap = store.get_room_snapshot(room_id, role, allowed_rooms=allowed_rooms)
                    except PermissionError as exc:
                        self._send_json(403, {"ok": False, "error": str(exc)})
                        return
                    except KeyError as exc:
                        self._send_json(404, {"ok": False, "error": str(exc)})
                        return
                    self._send_json(200, {"ok": True, "rooms": rooms, **snap})
                    return
                snapshots = {r["id"]: store.get_room_snapshot(r["id"], role, allowed_rooms=allowed_rooms) for r in rooms}
                self._send_json(200, {"ok": True, "rooms": rooms, "snapshots": snapshots})
                return

            if parsed.path == "/internal/api/export":
                room_id = (qs.get("room_id") or ["partner_room"])[0]
                mode = (qs.get("mode") or ["shared"])[0]
                try:
                    snap = store.get_room_snapshot(room_id, "tech_sec_ops")
                except KeyError as exc:
                    self._send_json(404, {"ok": False, "error": str(exc)})
                    return
                md = export_owner_markdown(snap) if mode == "owner" else export_shared_markdown(snap)
                self._send_json(200, {"ok": True, "room_id": room_id, "mode": mode, "markdown": md})
                return

            if parsed.path == "/internal/api/decisions":
                uname = (qs.get("username") or ["owner"])[0].strip() or "owner"
                skip_ext = (qs.get("skip_external") or ["0"])[0] == "1"
                snap = build_decisions_snapshot(
                    store,
                    username=uname,
                    vapid_keys_path=resolved_vapid,
                    skip_external=skip_ext,
                )
                self._send_json(200, snap)
                return

            self._send_json(404, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/mcp/collab":
                is_edge = bool(
                    self.headers.get("X-Bridge-Public-Edge") == "1"
                    or self.headers.get("X-Forwarded-For")
                    or self.headers.get("Origin")
                )
                try:
                    peer_ip = self.client_address[0] if self.client_address else ""
                    principal = authenticate_mcp_request(self._bearer_token(), peer_ip, tokens_cfg, public_edge=is_edge)
                except PermissionError as exc:
                    code = 403 if "forbidden" in str(exc) else 401
                    self._send_json(code, {"jsonrpc": "2.0", "id": None, "error": {"code": -32003, "message": str(exc)}})
                    return
                try:
                    req_obj = self._read_json()
                except Exception as exc:
                    self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}})
                    return
                code, resp_obj = dispatch_collab_jsonrpc(req_obj, principal, store, mediator)
                self._send_json(code, resp_obj)
                return

            if self._auth_internal() is None:
                return

            try:
                body = self._read_json()
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return

            def _resolve_actor_rooms(payload_body: dict[str, Any], role_name: str) -> tuple[str, ...]:
                raw_ar = payload_body.get("allowed_rooms")
                if raw_ar is None:
                    if role_name == "tech_sec_ops":
                        return tuple(r["id"] for r in store.list_rooms_for_role("tech_sec_ops"))
                    return normalize_allowed_rooms(None, role=role_name)
                if isinstance(raw_ar, (list, tuple)) and len(raw_ar) == 0:
                    return ()
                return normalize_allowed_rooms(raw_ar, role=role_name)

            try:
                if parsed.path == "/internal/api/rooms":
                    act_role = str(body.get("actor_role") or "")
                    if act_role != "tech_sec_ops":
                        self._send_json(403, {"ok": False, "error": "owner_role_required"})
                        return
                    room = store.upsert_room(
                        room_id=str(body["room_id"]),
                        title=str(body["title"]),
                        kind=str(body.get("kind") or "shared"),
                        description=str(body.get("description") or ""),
                        release_policy=str(body.get("release_policy") or "manual"),
                        default_pdn_contour=str(body.get("default_pdn_contour") or "standard"),
                        client_slug=str(body.get("client_slug") or ""),
                        notify_peers=body.get("notify_peers"),
                        actor_role=act_role,
                    )
                    self._send_json(200, {"ok": True, "room": room})
                    return

                if parsed.path == "/internal/api/propose":
                    act_role = str(body.get("actor_role") or "tech_sec_ops")
                    if act_role not in ROLES:
                        raise ValueError("invalid_role")
                    actor_rooms = _resolve_actor_rooms(body, act_role)
                    agr = store.create_proposal(
                        room_id=str(body["room_id"]),
                        title=str(body.get("title") or ""),
                        description=str(body["description"]),
                        author_role=act_role,
                        author_name=str(body.get("author_name") or act_role),
                        changed_paths=body.get("changed_paths"),
                        pdn_contour=str(body.get("pdn_contour") or "standard"),
                        deadline_note=str(body.get("deadline_note") or ""),
                        budget_note=str(body.get("budget_note") or ""),
                        allowed_rooms=actor_rooms,
                    )
                    self._send_json(200, {"ok": True, "agreement": agr})
                    return

                if parsed.path == "/internal/api/negotiate":
                    act_role = str(body.get("actor_role") or "tech_sec_ops")
                    if act_role not in ROLES:
                        raise ValueError("invalid_role")
                    actor_rooms = _resolve_actor_rooms(body, act_role)
                    actor_source = str(body.get("source") or "web")
                    actor = Principal(
                        actor_id=str(body.get("author_name") or act_role),
                        role=act_role,
                        allowed_rooms=actor_rooms,
                        source=actor_source,
                    )
                    dl_note = body.get("deadline_note")
                    bg_note = body.get("budget_note")
                    if (dl_note is not None or bg_note is not None) and actor_source == "mcp" and act_role in ("product_design_data", "client_approver"):
                        raise PermissionError("human_approval_required:deadline_and_budget_web_only")
                    res = mediator.post_reply_and_mediate(
                        room_id=str(body["room_id"]),
                        agreement_id=str(body["agreement_id"]),
                        principal=actor,
                        body=str(body["body"]),
                        pdn_contour=str(body.get("pdn_contour") or "standard"),
                        trigger_mediator=bool(body.get("trigger_mediator", True)),
                    )
                    if dl_note is not None or bg_note is not None:
                        updated_agr = store.update_agreement_fields(
                            str(body["room_id"]),
                            str(body["agreement_id"]),
                            deadline_note=None if dl_note is None else str(dl_note),
                            budget_note=None if bg_note is None else str(bg_note),
                        )
                        res["agreement"] = updated_agr
                    self._send_json(200, {"ok": True, **res})
                    return

                if parsed.path == "/internal/api/stage":
                    act_role = str(body.get("actor_role") or "tech_sec_ops")
                    if act_role not in ROLES:
                        raise ValueError("invalid_role")
                    actor_rooms = _resolve_actor_rooms(body, act_role)
                    actor_source = str(body.get("source") or "web")
                    actor = Principal(
                        actor_id=str(body.get("actor_id") or act_role),
                        role=act_role,
                        allowed_rooms=actor_rooms,
                        source=actor_source,
                    )
                    res = mediator.transition_stage(
                        room_id=str(body["room_id"]),
                        agreement_id=str(body["agreement_id"]),
                        action=str(body["action"]),
                        principal=actor,
                        preview_branch=str(body.get("preview_branch") or ""),
                        preview_url=str(body.get("preview_url") or ""),
                        diff_summary=str(body.get("diff_summary") or ""),
                        changed_paths=body.get("changed_paths"),
                        tests_passed=bool(body.get("tests_passed", False)),
                        sec_passed=bool(body.get("sec_passed", False)),
                        note=str(body.get("note") or ""),
                        deadline_note=None if body.get("deadline_note") is None else str(body.get("deadline_note")),
                        budget_note=None if body.get("budget_note") is None else str(body.get("budget_note")),
                    )
                    self._send_json(200, {"ok": True, **res})
                    return

                if parsed.path == "/internal/api/policy":
                    room = store.set_release_policy(
                        str(body["room_id"]),
                        str(body["policy"]),
                        str(body.get("actor_role") or ""),
                    )
                    self._send_json(200, {"ok": True, "room": room})
                    return

                if parsed.path == "/internal/api/blackboard":
                    bb = store.upsert_blackboard(
                        goal=str(body.get("goal") or ""),
                        decisions=list(body.get("decisions") or []),
                        handoff=str(body.get("handoff") or ""),
                        updated_by=str(body.get("updated_by") or "owner"),
                        role=str(body.get("actor_role") or ""),
                        pdn_contour=str(body.get("pdn_contour") or "standard"),
                        room_id=str(body.get("room_id") or "owner_hq"),
                    )
                    self._send_json(200, {"ok": True, "blackboard": bb})
                    return

                if parsed.path == "/internal/api/claims":
                    act_role = str(body.get("actor_role") or "tech_sec_ops")
                    op = str(body.get("action") or "claim")
                    claim_room = str(body.get("room_id") or "owner_hq")
                    if op == "release":
                        res = store.release_file(
                            file_path=str(body["file_path"]),
                            agent_name=str(body.get("agent_name") or ""),
                            role=act_role,
                            force=bool(body.get("force", False)),
                            room_id=claim_room,
                        )
                    else:
                        res = store.claim_file(
                            file_path=str(body["file_path"]),
                            agent_name=str(body["agent_name"]),
                            reason=str(body.get("reason") or ""),
                            ttl_sec=int(body.get("ttl_sec") or 1800),
                            role=act_role,
                            room_id=claim_room,
                        )
                    self._send_json(200, res)
                    return

                if parsed.path == "/internal/api/claims/check":
                    res = store.check_file_claim(
                        str(body.get("file_path") or ""),
                        requester_agent=str(body.get("requester_agent") or ""),
                        room_id=str(body.get("room_id") or "owner_hq"),
                    )
                    self._send_json(200, res)
                    return

                if parsed.path == "/internal/api/decisions/act":
                    act_role = str(body.get("actor_role") or "tech_sec_ops")
                    if act_role != "tech_sec_ops":
                        self._send_json(403, {"ok": False, "error": "owner_role_required"})
                        return
                    res = execute_decision(
                        store,
                        mediator,
                        body,
                        username=str(body.get("actor_id") or "owner"),
                    )
                    self._send_json(200 if res.get("ok") else 502, res)
                    return

                if parsed.path == "/internal/api/push/subscribe":
                    act_role = str(body.get("actor_role") or "tech_sec_ops")
                    if act_role != "tech_sec_ops":
                        self._send_json(403, {"ok": False, "error": "owner_role_required"})
                        return
                    endpoint = str(body.get("endpoint") or "").strip()
                    if not is_allowed_push_endpoint(endpoint):
                        raise ValueError("disallowed_push_endpoint")
                    keys_obj = body.get("keys") if isinstance(body.get("keys"), dict) else {}
                    res = store.upsert_push_subscription(
                        endpoint=endpoint,
                        username=str(body.get("actor_id") or "owner"),
                        p256dh=str(keys_obj.get("p256dh") or body.get("p256dh") or ""),
                        auth=str(keys_obj.get("auth") or body.get("auth") or ""),
                        user_agent=str(body.get("user_agent") or ""),
                        label=str(body.get("label") or ""),
                    )
                    self._send_json(200, res)
                    return

                if parsed.path == "/internal/api/push/notify":
                    res = broadcast_owner_push(
                        store,
                        resolved_vapid,
                        title=str(body.get("title") or "Альфа · Решения"),
                        body=str(body.get("body") or "Новый запрос ждёт решения в 1 тап"),
                        url=str(body.get("url") or "/go"),
                        tag=str(body.get("tag") or "alfa-decision"),
                        badge_count=None if body.get("badge_count") is None else int(body["badge_count"]),
                    )
                    self._send_json(200, res)
                    return

                if parsed.path == "/internal/api/auth/magic_create":
                    tok_info = store.create_one_time_token(
                        username=str(body.get("username") or "owner"),
                        role="tech_sec_ops",
                        ttl_sec=int(body.get("ttl_sec") or 900),
                    )
                    self._send_json(200, {"ok": True, **tok_info})
                    return

                if parsed.path == "/internal/api/auth/magic_consume":
                    consumed = store.consume_one_time_token(str(body.get("token") or ""))
                    if not consumed:
                        self._send_json(401, {"ok": False, "error": "invalid_or_expired_token"})
                        return
                    self._send_json(200, {"ok": True, **consumed})
                    return

                if parsed.path == "/internal/api/auth/tg_webapp":
                    vres = verify_telegram_webapp(str(body.get("init_data") or ""))
                    self._send_json(200 if vres.get("ok") else 401, vres)
                    return

                self._send_json(404, {"ok": False, "error": "not_found"})
            except PermissionError as exc:
                self._send_json(403, {"ok": False, "error": str(exc)})
            except KeyError as exc:
                self._send_json(404, {"ok": False, "error": str(exc)})
            except ValueError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})

    return CoreHandler


def main() -> None:
    host = os.environ.get("BRIDGE_CORE_HOST", "0.0.0.0")
    port = int(os.environ.get("BRIDGE_CORE_PORT", "8795"))
    db_path = Path(os.environ.get("BRIDGE_DB_PATH", "/var/lib/alfa-ai-bridge/bridge.sqlite3"))
    tokens_path = Path(os.environ.get("BRIDGE_TOKENS_PATH", "/etc/alfa-ai-bridge/tokens.json"))

    store = BridgeStore(db_path)
    mediator = MediatorEngine(store)
    tokens_cfg = load_json_config(tokens_path, {"entries": []})

    server = ThreadingHTTPServer((host, port), create_core_handler(store, mediator, tokens_cfg))

    def _shutdown(signum: int, _frame: Any) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)
    print(f"alfa-ai-bridge-core listening on {host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
