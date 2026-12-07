"""Тесты PBKDF2-аутентификации, изоляции /mcp/collab, 3-раундного медиатора, wip/bridge/* и автовыпуска."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from bridge.auth import (
    LoginRateLimiter,
    Principal,
    authenticate_bearer,
    authenticate_mcp_request,
    hash_password_pbkdf2,
    hash_token_sha256,
    sign_session,
    verify_csrf_token,
    verify_password_pbkdf2,
    verify_session,
)
from bridge import onboard
from bridge.core_server import create_core_handler
from bridge.exporter import export_owner_markdown, export_shared_markdown
from bridge.mcp_collab import dispatch_collab_jsonrpc
from bridge.mediator import MediatorEngine, evaluate_auto_release, is_paths_whitelist_safe, validate_preview_branch
from bridge.store import BridgeStore


class AuthMediatorMcpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = BridgeStore(Path(self.tmp.name) / "bridge.sqlite3")
        self.beacons: list[tuple[str, str, str]] = []
        self.mediator = MediatorEngine(
            self.store,
            beacon_sender=lambda r, e, a: self.beacons.append((r, e, a)) or {"ok": True, "status": "mock"},
            llm_responder=lambda ctx: f"Серверный ответ PartnerWorkspace по {ctx['agreement_id']}",
        )
        self.owner_tok = "tok_owner_test_" + "a" * 24
        self.natalya_tok = "tok_nat_test_" + "b" * 24
        self.tokens_cfg = {
            "entries": [
                {
                    "id": "owner_core",
                    "sha256": hash_token_sha256(self.owner_tok),
                    "role": "tech_sec_ops",
                    "allowed_rooms": ["partner_room", "partner_room", "owner_hq"],
                },
                {
                    "id": "natalya_mcp",
                    "sha256": hash_token_sha256(self.natalya_tok),
                    "role": "product_design_data",
                    "allowed_rooms": ["partner_room", "partner_room"],
                },
            ],
            "trusted_peer_ips": {
                "127.0.0.1": {
                    "actor_id": "orch_node_kimi",
                    "role": "tech_sec_ops",
                    "allowed_rooms": ["owner_hq", "team_hq", "partner_room", "partner_room"],
                }
            },
        }

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_pbkdf2_sessions_csrf_and_ratelimit(self) -> None:
        pw_hash = hash_password_pbkdf2("StrongPass!2026")
        self.assertTrue(verify_password_pbkdf2("StrongPass!2026", pw_hash))
        self.assertFalse(verify_password_pbkdf2("wrong", pw_hash))

        sess_secret = "sec_" + "z" * 32
        signed = sign_session("owner", "tech_sec_ops", sess_secret, ttl_sec=600)
        parsed = verify_session(signed["cookie"], sess_secret)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["role"], "tech_sec_ops")
        self.assertTrue(verify_csrf_token(signed["csrf_token"], parsed["session_id"], sess_secret))
        self.assertFalse(verify_csrf_token("bad", parsed["session_id"], sess_secret))

        limiter = LoginRateLimiter(max_failures=5, window_sec=60)
        for _ in range(4):
            limiter.record_failure("1.2.3.4", now_ts=100.0)
            self.assertFalse(limiter.is_blocked("1.2.3.4", now_ts=100.0))
        limiter.record_failure("1.2.3.4", now_ts=100.0)
        self.assertTrue(limiter.is_blocked("1.2.3.4", now_ts=110.0))
        self.assertFalse(limiter.is_blocked("1.2.3.4", now_ts=165.0))

    def test_public_edge_blocks_owner_token(self) -> None:
        with self.assertRaises(PermissionError) as ctx:
            authenticate_bearer(self.owner_tok, self.tokens_cfg, public_edge=True)
        self.assertIn("forbidden", str(ctx.exception))

        p_nat = authenticate_bearer(self.natalya_tok, self.tokens_cfg, public_edge=True)
        self.assertEqual(p_nat.role, "product_design_data")
        self.assertEqual(p_nat.allowed_rooms, ("partner_room", "partner_room"))

    def test_preview_branch_validation_and_whitelist(self) -> None:
        self.assertEqual(validate_preview_branch("wip/bridge/partner_room-hyd-3", "partner_room"), "wip/bridge/partner_room-hyd-3")
        with self.assertRaises(ValueError):
            validate_preview_branch("feature/test", "partner_room")
        with self.assertRaises(ValueError):
            validate_preview_branch("wip/bridge/partner_room-hyd-3", "partner_room")

        self.assertTrue(is_paths_whitelist_safe(["frontend/styles.css", "content/menu.json", "docs/info.md"]))
        self.assertFalse(is_paths_whitelist_safe(["content/menu.json", "../app/auth.py"]))
        self.assertFalse(is_paths_whitelist_safe(["app/routes.py"]))
        self.assertFalse(is_paths_whitelist_safe([]))

    def test_auto_release_vs_manual_and_path_security(self) -> None:
        # Даже в auto_safe_design наличие .py или path traversal блокирует автовыпуск
        self.assertFalse(evaluate_auto_release("auto_safe_design", ["content/menu.json", "../app/auth.py"], True, True, "natalya"))
        self.assertTrue(evaluate_auto_release("auto_safe_design", ["content/menu.json"], True, True, "natalya"))
        self.assertFalse(evaluate_auto_release("manual", ["content/menu.json"], True, True, "natalya"))

        owner = Principal("owner", "tech_sec_ops", ("partner_room", "partner_room", "owner_hq"))
        natalya = Principal("natalya", "product_design_data", ("partner_room", "partner_room"))

        # Попытка PartnerWorkspace перевести в preview_ready блокируется
        with self.assertRaises(PermissionError):
            self.mediator.transition_stage(
                room_id="partner_room",
                agreement_id="igr-1",
                action="mark_preview_ready",
                principal=natalya,
                preview_branch="wip/bridge/partner_room-igr-1",
            )

        # Режим auto_safe_design + белые пути: после приёмки PartnerWorkspace уходит в released автоматически
        self.store.set_release_policy("partner_room", "auto_safe_design", "tech_sec_ops")
        res_prev = self.mediator.transition_stage(
            room_id="partner_room",
            agreement_id="igr-1",
            action="mark_preview_ready",
            principal=owner,
            preview_branch="wip/bridge/partner_room-igr-1",
            changed_paths=["content/events.json"],
            tests_passed=True,
            sec_passed=True,
        )
        self.assertEqual(res_prev["status"], "preview_ready")
        self.assertIn(("partner_room", "preview_ready", "igr-1"), self.beacons)

        res_acc = self.mediator.transition_stage(
            room_id="partner_room",
            agreement_id="igr-1",
            action="accept_design",
            principal=natalya,
        )
        self.assertEqual(res_acc["status"], "released_auto")
        self.assertEqual(res_acc["agreement"]["stage"], "released")

    def test_mediator_three_rounds_deadlock_and_desktop_yield(self) -> None:
        owner = Principal("owner", "tech_sec_ops", ("partner_room", "partner_room", "owner_hq"))
        # Проверка уступки десктопному Claude при активности < 5 мин
        now = int(time.time())
        self.store.touch_actor("partner_room", "natalya_desktop_claude", "product_design_data", timestamp=now - 60)
        r_yield = self.mediator.post_reply_and_mediate(
            room_id="partner_room",
            agreement_id="hyd-1",
            principal=owner,
            body="Уточните формат даты.",
            trigger_mediator=True,
            now_ts=now,
        )
        self.assertEqual(r_yield["status"], "yielded_to_desktop_claude")
        self.assertIsNone(r_yield["mediator_reply"])

        # Раунд 3 приводит к deadlock_escalated и маячку
        r_dead = self.mediator.post_reply_and_mediate(
            room_id="partner_room",
            agreement_id="hyd-1",
            principal=owner,
            body="Последний вариант без расширения БД.",
            trigger_mediator=True,
            now_ts=now,
        )
        self.assertEqual(r_dead["status"], "deadlock_escalated")
        self.assertEqual(r_dead["agreement"]["stage"], "deadlock_escalated")
        self.assertIn(("partner_room", "deadlock_3", "hyd-1"), self.beacons)

    def test_client_reply_beacon_and_no_client_deadlock(self) -> None:
        owner = Principal("owner", "tech_sec_ops", ("partner_room", "partner_room", "owner_hq"))
        client = Principal("natalya_mcp", "product_design_data", ("partner_room", "partner_room"))
        for i in range(3):
            self.mediator.post_reply_and_mediate(
                room_id="partner_room", agreement_id="hyd-1", principal=owner, body=f"Сообщение тех-стороны {i}"
            )
        self.assertIn(("partner_room", "deadlock_3", "hyd-1"), self.beacons)
        self.mediator.transition_stage(room_id="partner_room", agreement_id="hyd-1", action="start_review", principal=owner)
        self.beacons.clear()
        r = self.mediator.post_reply_and_mediate(
            room_id="partner_room", agreement_id="hyd-1", principal=client, body="Ответ клиента по сверке."
        )
        self.assertNotEqual(r["status"], "deadlock_escalated")
        self.assertEqual(self.beacons, [("partner_room", "client_reply", "hyd-1")])
        # Сообщение тех-стороны не шлёт маячок client_reply
        self.beacons.clear()
        self.mediator.post_reply_and_mediate(room_id="partner_room", agreement_id="hyd-1", principal=owner, body="Принято.")
        self.assertNotIn(("partner_room", "client_reply", "hyd-1"), self.beacons)

    def test_core_http_mcp_endpoint_isolation_and_export(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), create_core_handler(self.store, self.mediator, self.tokens_cfg))
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            def _post_mcp(tok: str, payload: dict, extra_headers: dict[str, str] | None = None) -> tuple[int, dict]:
                hdrs = {"Content-Type": "application/json", "Authorization": f"Bearer {tok}"}
                if extra_headers:
                    hdrs.update(extra_headers)
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/mcp/collab",
                    data=json.dumps(payload).encode("utf-8"),
                    headers=hdrs,
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        return resp.status, json.loads(resp.read().decode("utf-8"))
                except urllib.error.HTTPError as e:
                    return e.code, json.loads(e.read().decode("utf-8"))

            # Токен владельца через X-Forwarded-For / public edge отклоняется 403
            c1, _ = _post_mcp(
                self.owner_tok,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                {"X-Forwarded-For": "203.0.113.10"},
            )
            self.assertEqual(c1, 403)

            # Токен PartnerWorkspace не может читать owner_hq -> 403
            c2, _ = _post_mcp(
                self.natalya_tok,
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "collab_room_state", "arguments": {"room_id": "owner_hq"}},
                },
                {"X-Bridge-Public-Edge": "1"},
            )
            self.assertEqual(c2, 403)

            # Токен PartnerWorkspace успешно читает partner_room -> 200 и помечает активность desktop Claude
            c3, body3 = _post_mcp(
                self.natalya_tok,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "collab_room_state", "arguments": {"room_id": "partner_room"}},
                },
                {"X-Bridge-Public-Edge": "1"},
            )
            self.assertEqual(c3, 200)
            self.assertIn("PartnerWorkspace", body3["result"]["content"][0]["text"])
            self.assertTrue(self.store.was_desktop_claude_recently_active("partner_room", window_sec=60))

            # Проверка раздельного экспорта Markdown
            shared_md = export_shared_markdown(self.store.get_room_snapshot("partner_room", "product_design_data"))
            owner_md = export_owner_markdown(self.store.get_room_snapshot("partner_room", "tech_sec_ops"))
            self.assertNotIn("wip/bridge/", shared_md)
            self.assertIn("wip/bridge/partner_room-hyd-1", owner_md)
        finally:
            server.shutdown()
            server.server_close()

    def test_natalya_human_signoff_web_vs_mcp_rule(self) -> None:
        # 1. MCP-клиент партнёра/клиента НЕ может подтверждать дизайн или менять сроки/бюджет
        nat_mcp = Principal("natalya_claude", "product_design_data", ("partner_room", "partner_room"), source="mcp")
        cli_mcp = Principal("istok_bot", "client_approver", ("partner_room",), source="mcp")
        for actor in (nat_mcp, cli_mcp):
            code_acc, res_acc = dispatch_collab_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {
                        "name": "collab_update_stage",
                        "arguments": {"room_id": "partner_room", "agreement_id": "hyd-1", "action": "accept_design"},
                    },
                },
                actor,
                self.store,
                self.mediator,
            )
            self.assertEqual(code_acc, 403)
            self.assertIn("human_approval_required", json.dumps(res_acc))

            code_prop, res_prop = dispatch_collab_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {
                        "name": "collab_propose_or_reply",
                        "arguments": {
                            "room_id": "partner_room",
                            "title": "Попытка сроков от ИИ",
                            "body": "Описание",
                            "deadline_note": "Завтра",
                        },
                    },
                },
                actor,
                self.store,
                self.mediator,
            )
            self.assertEqual(code_prop, 403)
            self.assertIn("human_approval_required", json.dumps(res_prop))

            code_stg, res_stg = dispatch_collab_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 12,
                    "method": "tools/call",
                    "params": {
                        "name": "collab_update_stage",
                        "arguments": {
                            "room_id": "partner_room",
                            "agreement_id": "hyd-1",
                            "action": "request_revision",
                            "budget_note": "100к",
                        },
                    },
                },
                actor,
                self.store,
                self.mediator,
            )
            self.assertEqual(code_stg, 403)
            self.assertIn("human_approval_required", json.dumps(res_stg))

        # 2. Живой человек в веб-кабинете (source="web") успешно подтверждает дизайн
        nat_web = Principal("natalya", "product_design_data", ("partner_room", "partner_room"), source="web")
        res_ok = self.mediator.transition_stage(
            room_id="partner_room",
            agreement_id="hyd-1",
            action="accept_design",
            principal=nat_web,
        )
        self.assertEqual(res_ok["status"], "design_accepted")

    def test_dynamic_room_preview_branch_and_onboard_cli(self) -> None:
        self.assertEqual(
            validate_preview_branch("wip/bridge/istok-erp-sync", "istok", room_kind="shared"),
            "wip/bridge/istok-erp-sync",
        )
        with self.assertRaises(ValueError):
            validate_preview_branch("wip/bridge/partner_room-erp-sync", "istok", room_kind="shared")

        db_path = Path(self.tmp.name) / "onboard_test.sqlite3"
        out_dir = Path(self.tmp.name) / "out_istok"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = onboard.main(
                [
                    "--slug",
                    "istok",
                    "--title",
                    "ИСТОК · Портал",
                    "--role",
                    "client_approver",
                    "--db-path",
                    str(db_path),
                    "--output-dir",
                    str(out_dir),
                ]
            )
        self.assertEqual(rc, 0)
        summary = json.loads(buf.getvalue())
        self.assertTrue(summary["ok"])
        self.assertEqual(summary["room"]["default_pdn_contour"], "local_only")
        self.assertEqual(summary["user"]["password_preview"], "***")
        self.assertFalse(summary["mcp_token"]["enabled"])

        created_store = BridgeStore(db_path)
        room = created_store.get_room("istok")
        self.assertEqual(room["default_pdn_contour"], "local_only")

        users_entry = json.loads((out_dir / "users_entry.json").read_text(encoding="utf-8"))
        self.assertEqual(users_entry["istok"]["allowed_rooms"], ["istok"])
        self.assertTrue(users_entry["istok"]["password_hash"].startswith("pbkdf2_sha256$"))

        agents_md = (out_dir / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIsNone(onboard.FORBIDDEN_TECH_RE.search(agents_md))
        creds_text = (out_dir / "credentials.txt").read_text(encoding="utf-8")
        self.assertIn("Пароль:", creds_text)
        # Вывод stdout не содержит реальный пароль из credentials.txt
        raw_pw = [ln.split("Пароль: ", 1)[1].strip() for ln in creds_text.splitlines() if ln.startswith("Пароль: ")][0]
        self.assertNotIn(raw_pw, buf.getvalue())

    def test_alfa_engineer_mcp_team_hq_and_stage_guards(self) -> None:
        eng = Principal("dev_ilya", "alfa_engineer", ("team_hq", "partner_room"), source="mcp")
        c_list, res_list = dispatch_collab_jsonrpc(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            eng,
            self.store,
            self.mediator,
        )
        self.assertEqual(c_list, 200)
        self.assertEqual(len(res_list["result"]["tools"]), 5)

        c_bb, _ = dispatch_collab_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "collab_blackboard_sync",
                    "arguments": {"room_id": "team_hq", "goal": "Тест роли", "decisions": ["Шаг 1"], "handoff": "Ок"},
                },
            },
            eng,
            self.store,
            self.mediator,
        )
        self.assertEqual(c_bb, 200)

        c_cl, _ = dispatch_collab_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "collab_file_claim",
                    "arguments": {"room_id": "team_hq", "action": "claim", "file_path": "app/ui.ts", "agent_name": "dev_ilya"},
                },
            },
            eng,
            self.store,
            self.mediator,
        )
        self.assertEqual(c_cl, 200)

        for forbidden_room in ("owner_hq", "partner_room"):
            cf, _ = dispatch_collab_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "collab_room_state", "arguments": {"room_id": forbidden_room}},
                },
                eng,
                self.store,
                self.mediator,
            )
            self.assertEqual(cf, 403)

        c_bb_own, _ = dispatch_collab_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "collab_blackboard_sync", "arguments": {"room_id": "owner_hq", "goal": "fail"}},
            },
            eng,
            self.store,
            self.mediator,
        )
        self.assertEqual(c_bb_own, 403)

        c_rev, _ = dispatch_collab_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "collab_update_stage", "arguments": {"room_id": "partner_room", "agreement_id": "hyd-1", "action": "start_review"}},
            },
            eng,
            self.store,
            self.mediator,
        )
        self.assertEqual(c_rev, 200)

        c_prev, _ = dispatch_collab_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "collab_update_stage",
                    "arguments": {
                        "room_id": "partner_room",
                        "agreement_id": "hyd-1",
                        "action": "mark_preview_ready",
                        "preview_branch": "wip/bridge/partner_room-eng-1",
                        "tests_passed": True,
                        "sec_passed": True,
                    },
                },
            },
            eng,
            self.store,
            self.mediator,
        )
        self.assertEqual(c_prev, 200)

        for blocked_action in ("release_to_prod", "veto_security", "set_policy", "accept_design"):
            cb, _ = dispatch_collab_jsonrpc(
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {
                        "name": "collab_update_stage",
                        "arguments": {"room_id": "partner_room", "agreement_id": "hyd-1", "action": blocked_action, "policy": "manual"},
                    },
                },
                eng,
                self.store,
                self.mediator,
            )
            self.assertEqual(cb, 403)

    def test_trusted_peer_ip_mcp_internal_only(self) -> None:
        p_int = authenticate_mcp_request("", "127.0.0.1", self.tokens_cfg, public_edge=False)
        self.assertEqual(p_int.actor_id, "orch_node_kimi")
        self.assertEqual(p_int.role, "tech_sec_ops")
        self.assertIn("owner_hq", p_int.allowed_rooms)

        with self.assertRaises(PermissionError):
            authenticate_mcp_request("", "127.0.0.1", self.tokens_cfg, public_edge=True)
        with self.assertRaises(PermissionError):
            authenticate_mcp_request("", "127.0.0.1", self.tokens_cfg, public_edge=False)

        server = ThreadingHTTPServer(("127.0.0.1", 0), create_core_handler(self.store, self.mediator, self.tokens_cfg))
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            def _post_no_auth(hdrs: dict[str, str]) -> int:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/mcp/collab",
                    data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", **hdrs},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        return resp.status
                except urllib.error.HTTPError as exc:
                    return exc.code

            self.assertEqual(_post_no_auth({}), 200)
            self.assertEqual(_post_no_auth({"X-Bridge-Public-Edge": "1"}), 401)
        finally:
            server.shutdown()
            server.server_close()
