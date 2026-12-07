"""Тесты веб-пульта: PBKDF2-вход, rate-limit, CSRF, изоляция PartnerWorkspace, прокси /mcp/collab и правила UI."""
from __future__ import annotations

import json
import re
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from bridge.auth import LoginRateLimiter, hash_password_pbkdf2, hash_token_sha256
from bridge.core_server import create_core_handler
from bridge.mediator import MediatorEngine
from bridge.store import BridgeStore
from bridge.ui_template import render_app_html, render_login_html
from bridge.web_server import CoreHttpClient, create_web_handler

FORBIDDEN_TECH_RE = re.compile(
    r"\b(app-node|app-node|app-node|app-node|app-node|app-node|SSH|SQLite|JSON-RPC|PBKDF2)\b|\.py\b|wip/"
)
FONT_SIZE_RE = re.compile(r"font-size\s*:\s*(\d+(?:\.\d+)?)px", re.IGNORECASE)


def _strip_passport_modal(html_text: str) -> str:
    start = html_text.find('<div class="modal-backdrop" id="tech-passport-modal"')
    if start < 0:
        return html_text
    end = html_text.find('<div class="modal-backdrop" id="preview-modal"', start)
    if end < 0:
        return html_text[:start]
    return html_text[:start] + html_text[end:]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


class WebRolesAndUiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "bridge.sqlite3"
        self.store = BridgeStore(self.db_path)
        self.mediator = MediatorEngine(
            self.store,
            beacon_sender=lambda room, event, agr: {"ok": True, "room": room, "event": event, "agreement_id": agr},
            llm_responder=lambda ctx: "Согласовано: дизайн обновлён.",
        )
        self.core_internal_tok = "tok-core-internal-secret"
        self.owner_mcp_tok = "tok-owner-mcp-secret"
        self.natalya_mcp_tok = "tok-natalya-mcp-secret"
        tokens_cfg = {
            "entries": [
                {
                    "id": "web_core_client",
                    "sha256": hash_token_sha256(self.core_internal_tok),
                    "role": "tech_sec_ops",
                    "allowed_rooms": ["partner_room", "partner_room", "owner_hq"],
                },
                {
                    "id": "owner_mcp",
                    "sha256": hash_token_sha256(self.owner_mcp_tok),
                    "role": "tech_sec_ops",
                    "allowed_rooms": ["partner_room", "partner_room", "owner_hq"],
                },
                {
                    "id": "natalya_mcp",
                    "sha256": hash_token_sha256(self.natalya_mcp_tok),
                    "role": "product_design_data",
                    "allowed_rooms": ["partner_room", "partner_room"],
                },
            ]
        }
        self.users_cfg = {
            "users": {
                "owner": {
                    "password_hash": hash_password_pbkdf2("OwnerPass!2026", iterations=100_000),
                    "role": "tech_sec_ops",
                    "display_name": "PartnerWorkspace",
                },
                "natalya": {
                    "password_hash": hash_password_pbkdf2("NatalyaPass!2026", iterations=100_000),
                    "role": "product_design_data",
                    "display_name": "PartnerWorkspace",
                },
                "engineer": {
                    "password_hash": hash_password_pbkdf2("EngPass!2026", iterations=100_000),
                    "role": "alfa_engineer",
                    "display_name": "Илья (Команда)",
                    "allowed_rooms": ["team_hq", "partner_room"],
                },
                "istok_client": {
                    "password_hash": hash_password_pbkdf2("IstokPass!2026", iterations=100_000),
                    "role": "client_approver",
                    "display_name": "Директор ИСТОК",
                    "allowed_rooms": ["istok"],
                },
            }
        }
        self.core_srv = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            create_core_handler(self.store, self.mediator, tokens_cfg),
        )
        self.core_thread = threading.Thread(target=self.core_srv.serve_forever, daemon=True)
        self.core_thread.start()
        core_url = f"http://127.0.0.1:{self.core_srv.server_port}"

        self.web_srv = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            create_web_handler(
                CoreHttpClient(core_url, self.core_internal_tok),
                self.users_cfg,
                "test-session-secret-0123456789abcdef",
                LoginRateLimiter(max_failures=5, window_sec=60),
                secure_cookie=False,
            ),
        )
        self.web_thread = threading.Thread(target=self.web_srv.serve_forever, daemon=True)
        self.web_thread.start()
        self.web_base = f"http://127.0.0.1:{self.web_srv.server_port}"

    def tearDown(self) -> None:
        self.web_srv.shutdown()
        self.web_srv.server_close()
        self.core_srv.shutdown()
        self.core_srv.server_close()
        self.tmp.cleanup()

    def _opener(self) -> urllib.request.OpenerDirector:
        jar = CookieJar()
        return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), _NoRedirect())

    def _req(
        self,
        opener: urllib.request.OpenerDirector,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict | str, dict[str, str]]:
        hdrs = dict(headers or {})
        data = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(f"{self.web_base}{path}", data=data, headers=hdrs, method=method)
        try:
            with opener.open(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
                resp_hdrs = dict(resp.headers.items())
                try:
                    return resp.status, json.loads(raw), resp_hdrs
                except Exception:
                    return resp.status, raw, resp_hdrs
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            resp_hdrs = dict(exc.headers.items())
            try:
                return exc.code, json.loads(raw), resp_hdrs
            except Exception:
                return exc.code, raw, resp_hdrs

    def test_ui_templates_executive_luxury_and_isolation(self) -> None:
        login_html = render_login_html("Ошибка теста")
        owner_html = render_app_html(role="tech_sec_ops", display_name="PartnerWorkspace", csrf_token="c1")
        natalya_html = render_app_html(role="product_design_data", display_name="PartnerWorkspace", csrf_token="c2", initial_room="owner_hq")

        for name, content in (("login", login_html), ("owner", owner_html), ("natalya", natalya_html)):
            sizes = [float(m.group(1)) for m in FONT_SIZE_RE.finditer(content)]
            self.assertTrue(sizes, f"{name} must declare font-sizes")
            self.assertGreaterEqual(min(sizes), 12.0, f"{name} has font-size < 12px: {min(sizes)}")
            stripped = _strip_passport_modal(content)
            self.assertIsNone(
                FORBIDDEN_TECH_RE.search(stripped),
                f"{name} leaked tech term outside modal: {FORBIDDEN_TECH_RE.search(stripped)}",
            )

        # В продакшн-версии переключатель ролей вырезан
        self.assertNotIn("btn-role-owner", owner_html)
        self.assertNotIn("btn-role-natalya", owner_html)

        # Для PartnerWorkspace полностью вырезаны техпаспорт, штаб и политика выпуска
        for forbidden_id in ("tech-passport-modal", "btn-open-passport", "tab-owner-hq", "release-gate-panel", "hq-workspace", "owner_hq"):
            self.assertNotIn(forbidden_id, natalya_html)

        # Для владельца техпаспорт и штаб присутствуют, включая обновлённую карточку про маячки в Telegram
        self.assertIn("tech-passport-modal", owner_html)
        self.assertIn("tab-owner-hq", owner_html)
        self.assertIn("bridge-relay-strip", owner_html)
        self.assertNotIn("<span>Codex</span>", owner_html)
        self.assertIn("Короткие маячки в Telegram PartnerWorkspace", owner_html)

        # Палитра Geneva Onyx & Brushed Champagne / Geneva Cotton + тактильные клавиши (0% фиолетового)
        for name, content in (("login", login_html), ("owner", owner_html), ("natalya", natalya_html)):
            self.assertIn("#0E1012", content, f"{name} must declare Geneva Onyx canvas")
            self.assertIn("#D4B982", content, f"{name} must declare Brushed Champagne gold")
            self.assertIn("#F4F2EC", content, f"{name} must declare Geneva Cotton light canvas")
            self.assertIn("--btn-gold-shadow", content, f"{name} must declare milled crown key shadow")
            self.assertIsNone(
                re.search(r"#(a855f7|c084fc|8b5cf6|7e22ce|7c3aed|6d28d9|1a1030|2d1e54)", content, re.I),
                f"{name} contains forbidden purple hex",
            )

    def test_auth_csrf_role_isolation_and_rate_limit(self) -> None:
        anon = self._opener()
        code, _, hdrs = self._req(anon, "GET", "/")
        self.assertEqual(code, 302)
        self.assertEqual(hdrs.get("Location"), "/login")

        code, data, _ = self._req(anon, "GET", "/api/state")
        self.assertEqual(code, 401)
        self.assertEqual(data["error"], "unauthorized")

        code, health, _ = self._req(anon, "GET", "/health")
        self.assertEqual(code, 200)
        self.assertTrue(health["ok"])

        # Вход PartnerWorkspace
        nat = self._opener()
        code, login_res, hdrs = self._req(nat, "POST", "/login", json_body={"username": "natalya", "password": "NatalyaPass!2026"})
        self.assertEqual(code, 200)
        self.assertEqual(login_res["role"], "product_design_data")
        self.assertIn("HttpOnly", hdrs.get("Set-Cookie", ""))
        nat_csrf = login_res["csrf_token"]

        code, nat_page, _ = self._req(nat, "GET", "/")
        self.assertEqual(code, 200)
        self.assertNotIn("owner_hq", nat_page)
        self.assertNotIn("tech-passport-modal", nat_page)

        code, state_res, _ = self._req(nat, "GET", "/api/state")
        self.assertEqual(code, 200)
        self.assertEqual(sorted(state_res["snapshots"].keys()), ["partner_room", "partner_room"])
        for agr in state_res["snapshots"]["partner_room"]["agreements"]:
            self.assertNotIn("changed_paths", agr)
            self.assertNotIn("preview_branch", agr)

        for method, path, body in (
            ("GET", "/api/state?room_id=owner_hq", None),
            ("GET", "/api/export?room_id=owner_hq&mode=owner", None),
            ("POST", "/api/policy", {"room_id": "partner_room", "policy": "auto_safe_design"}),
            ("POST", "/api/blackboard", {"goal": "x", "decisions": [], "handoff": "y"}),
            ("POST", "/api/claims", {"action": "claim", "file_path": "a.py", "agent_name": "x"}),
            ("POST", "/api/propose", {"room_id": "owner_hq", "title": "x", "description": "y"}),
        ):
            c, _, _ = self._req(nat, method, path, json_body=body, headers={"X-CSRF-Token": nat_csrf})
            self.assertEqual(c, 403, f"Natalya must get 403 for {method} {path}")

        # Без CSRF-заголовка изменяющий запрос PartnerWorkspace в её комнате блокируется
        c, _, _ = self._req(nat, "POST", "/api/propose", json_body={"room_id": "partner_room", "title": "Тест", "description": "Без токена"})
        self.assertEqual(c, 403)

        # С CSRF-заголовком работает
        c, prop, _ = self._req(
            nat,
            "POST",
            "/api/propose",
            json_body={"room_id": "partner_room", "title": "Новое меню", "description": "Проверить отступы"},
            headers={"X-CSRF-Token": nat_csrf},
        )
        self.assertEqual(c, 200)
        self.assertTrue(prop["ok"])

        # Неудачные попытки входа -> 429 rate limit
        brute = self._opener()
        for _ in range(5):
            c, _, _ = self._req(brute, "POST", "/login", json_body={"username": "owner", "password": "wrong"})
            self.assertEqual(c, 401)
        c, blk, _ = self._req(brute, "POST", "/login", json_body={"username": "owner", "password": "OwnerPass!2026"})
        self.assertEqual(c, 429)
        self.assertEqual(blk["error"], "rate_limited")

    def test_web_public_mcp_proxy_enforces_edge_barrier_and_owner_flows(self) -> None:
        # Токен владельца через /mcp/collab веб-пульта жёстко режется (X-Bridge-Public-Edge: 1)
        anon = self._opener()
        c, res, _ = self._req(
            anon,
            "POST",
            "/mcp/collab",
            json_body={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers={"Authorization": f"Bearer {self.owner_mcp_tok}"},
        )
        self.assertEqual(c, 403)
        self.assertIn("owner_token_forbidden", json.dumps(res))

        # Токен PartnerWorkspace через /mcp/collab читает partner_room, но получает 403 на owner_hq
        c, res, _ = self._req(
            anon,
            "POST",
            "/mcp/collab",
            json_body={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "collab_room_state", "arguments": {"room_id": "partner_room"}},
            },
            headers={"Authorization": f"Bearer {self.natalya_mcp_tok}"},
        )
        self.assertEqual(c, 200)
        self.assertIn("hyd-1", json.dumps(res))

        c, res, _ = self._req(
            anon,
            "POST",
            "/mcp/collab",
            json_body={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "collab_room_state", "arguments": {"room_id": "owner_hq"}},
            },
            headers={"Authorization": f"Bearer {self.natalya_mcp_tok}"},
        )
        self.assertEqual(c, 403)

        # Полный вход владельца (с другого X-Real-IP, т.к. 127.0.0.1 в доверенной группе proxy)
        own = self._opener()
        c, lres, _ = self._req(
            own,
            "POST",
            "/login",
            json_body={"username": "owner", "password": "OwnerPass!2026"},
            headers={"X-Real-IP": "10.99.0.1"},
        )
        self.assertEqual(c, 200)
        own_csrf = lres["csrf_token"]

        c, bb_res, _ = self._req(
            own,
            "POST",
            "/api/blackboard",
            json_body={"goal": "Проверка штаба", "decisions": ["Пункт 1"], "handoff": "Готово"},
            headers={"X-CSRF-Token": own_csrf},
        )
        self.assertEqual(c, 200)
        self.assertEqual(bb_res["blackboard"]["goal"], "Проверка штаба")

        c, exp_res, _ = self._req(own, "GET", "/api/export?room_id=owner_hq&mode=owner")
        self.assertEqual(c, 200)
        self.assertIn("Проверка штаба", exp_res["markdown"])

    def test_executive_view_engineer_client_approver_and_web_signoff(self) -> None:
        eng_html = render_app_html(
            role="alfa_engineer",
            display_name="Илья",
            csrf_token="c3",
            initial_room="team_hq",
            allowed_rooms=("team_hq", "partner_room"),
        )
        cli_html = render_app_html(
            role="client_approver",
            display_name="Заказчик ИСТОК",
            csrf_token="c4",
            initial_room="istok",
            rooms=[{"id": "istok", "title": "ИСТОК · Портал", "kind": "shared", "description": "Портал клиента"}],
            allowed_rooms=("istok",),
        )
        for name, content in (("engineer", eng_html), ("client_approver", cli_html)):
            sizes = [float(m.group(1)) for m in FONT_SIZE_RE.finditer(content)]
            self.assertTrue(sizes)
            self.assertGreaterEqual(min(sizes), 12.0)
            stripped = _strip_passport_modal(content)
            self.assertIsNone(FORBIDDEN_TECH_RE.search(stripped), f"{name} leaked tech term")

        for forbidden_eng in ("owner_hq", "tab-owner-hq", "tech-passport-modal", "release-gate-panel", "btn-export-owner"):
            self.assertNotIn(forbidden_eng, eng_html)
        self.assertIn("tab-team-hq", eng_html)
        self.assertIn("hq-workspace", eng_html)

        for forbidden_cli in ("hq-workspace", "team_hq", "tab-team-hq", "owner_hq", "tab-owner-hq", "tech-passport-modal", "PartnerWorkspace", "PartnerWorkspace"):
            self.assertNotIn(forbidden_cli, cli_html)
        self.assertIn("exec-mode", cli_html)
        self.assertIn("Режим руководителя: Вкл", cli_html)
        self.assertIn("tab-istok", cli_html)

        # Создаём комнату istok для сквозной веб-проверки
        self.store.upsert_room(
            room_id="istok",
            title="ИСТОК · Портал",
            kind="shared",
            description="Приёмка работ",
            default_pdn_contour="local_only",
            actor_role="tech_sec_ops",
        )
        self.store.create_proposal(
            room_id="istok",
            title="Акт сверки в кабинете",
            description="Согласовать новый блок сверки",
            author_role="tech_sec_ops",
            author_name="PartnerWorkspace",
            deadline_note="До среды",
            budget_note="Базовый пакет",
        )

        # PartnerWorkspace в веб-интерфейсе может задать deadline_note и budget_note, а также нажать accept_design;
        # но её MCP-токен на /mcp/collab получает 403 при попытке accept_design.
        nat = self._opener()
        c, lnat, _ = self._req(
            nat,
            "POST",
            "/login",
            json_body={"username": "natalya", "password": "NatalyaPass!2026"},
            headers={"X-Real-IP": "10.99.0.2"},
        )
        self.assertEqual(c, 200)
        nat_csrf = lnat["csrf_token"]

        c, prop_res, _ = self._req(
            nat,
            "POST",
            "/api/propose",
            json_body={
                "room_id": "partner_room",
                "title": "Таблица зарядок",
                "description": "Добавить фильтр по статусу",
                "deadline_note": "До 20.11",
                "budget_note": "Этап 1",
            },
            headers={"X-CSRF-Token": nat_csrf},
        )
        self.assertEqual(c, 200)
        self.assertEqual(prop_res["agreement"]["deadline_note"], "До 20.11")
        self.assertEqual(prop_res["agreement"]["budget_note"], "Этап 1")

        anon = self._opener()
        c_mcp, res_mcp, _ = self._req(
            anon,
            "POST",
            "/mcp/collab",
            json_body={
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {"name": "collab_update_stage", "arguments": {"room_id": "partner_room", "agreement_id": "hyd-1", "action": "accept_design"}},
            },
            headers={"Authorization": f"Bearer {self.natalya_mcp_tok}"},
        )
        self.assertEqual(c_mcp, 403)
        self.assertIn("human_approval_required", json.dumps(res_mcp))

        c_web_acc, web_acc_res, _ = self._req(
            nat,
            "POST",
            "/api/stage",
            json_body={"room_id": "partner_room", "agreement_id": "hyd-1", "action": "accept_design"},
            headers={"X-CSRF-Token": nat_csrf},
        )
        self.assertEqual(c_web_acc, 200)
        self.assertEqual(web_acc_res["status"], "design_accepted")

        # Вход alfa_engineer
        eng = self._opener()
        c, leng, _ = self._req(
            eng,
            "POST",
            "/login",
            json_body={"username": "engineer", "password": "EngPass!2026"},
            headers={"X-Real-IP": "10.99.0.3"},
        )
        self.assertEqual(c, 200)
        eng_csrf = leng["csrf_token"]
        self.assertEqual(leng["allowed_rooms"], ["team_hq", "partner_room"])

        c, st_eng, _ = self._req(eng, "GET", "/api/state")
        self.assertEqual(c, 200)
        self.assertEqual(sorted(st_eng["snapshots"].keys()), ["partner_room", "team_hq"])

        c, bb_eng, _ = self._req(
            eng,
            "POST",
            "/api/blackboard",
            json_body={"room_id": "team_hq", "goal": "Командная задача", "decisions": [], "handoff": "Готово"},
            headers={"X-CSRF-Token": eng_csrf},
        )
        self.assertEqual(c, 200)
        self.assertEqual(bb_eng["blackboard"]["room_id"], "team_hq")

        for method, path, body in (
            ("GET", "/api/state?room_id=owner_hq", None),
            ("GET", "/api/state?room_id=partner_room", None),
            ("POST", "/api/blackboard", {"room_id": "owner_hq", "goal": "fail"}),
            ("POST", "/api/policy", {"room_id": "partner_room", "policy": "manual"}),
        ):
            cf, _, _ = self._req(eng, method, path, json_body=body, headers={"X-CSRF-Token": eng_csrf})
            self.assertEqual(cf, 403, f"engineer must get 403 on {method} {path}")

        # Вход client_approver (видит только istok)
        cli = self._opener()
        c, lcli, _ = self._req(
            cli,
            "POST",
            "/login",
            json_body={"username": "istok_client", "password": "IstokPass!2026"},
            headers={"X-Real-IP": "10.99.0.4"},
        )
        self.assertEqual(c, 200)
        cli_csrf = lcli["csrf_token"]
        c, st_cli, _ = self._req(cli, "GET", "/api/state")
        self.assertEqual(c, 200)
        self.assertEqual(list(st_cli["snapshots"].keys()), ["istok"])
        istok_agr_id = st_cli["snapshots"]["istok"]["agreements"][0]["id"]

        for forbidden_p in ("/api/state?room_id=partner_room", "/api/state?room_id=team_hq", "/api/state?room_id=owner_hq"):
            cf, _, _ = self._req(cli, "GET", forbidden_p)
            self.assertEqual(cf, 403)

        c, cli_acc, _ = self._req(
            cli,
            "POST",
            "/api/stage",
            json_body={"room_id": "istok", "agreement_id": istok_agr_id, "action": "accept_design"},
            headers={"X-CSRF-Token": cli_csrf},
        )
        self.assertEqual(c, 200)
        self.assertEqual(cli_acc["status"], "design_accepted")

        # Проверка защищённого предпросмотра /preview/partner_room/...
        code_prev_anon, _, prev_hdrs = self._req(anon, "GET", "/preview/partner_room/hyd-1")
        self.assertEqual(code_prev_anon, 302)
        self.assertEqual(prev_hdrs.get("Location"), "/login")

        code_prev_forb, _, _ = self._req(nat, "GET", "/preview/team_hq/tm-1")
        self.assertEqual(code_prev_forb, 403)

        # Создаём пилотную карточку ЭЗС ТЕСТ и проверяем интерактивный предпросмотр для PartnerWorkspace
        c_ezs, ezs_res, _ = self._req(
            nat,
            "POST",
            "/api/propose",
            json_body={
                "room_id": "partner_room",
                "title": "Тестовый контур пульта ЭЗС (роли + 1 тестовая станция)",
                "description": "Проверка стенда",
                "deadline_note": "2 дня",
                "budget_note": "Этап 1",
            },
            headers={"X-CSRF-Token": nat_csrf},
        )
        self.assertEqual(c_ezs, 200)
        ezs_id = ezs_res["agreement"]["id"]
        c_prev_ok, prev_html, _ = self._req(nat, "GET", f"/preview/partner_room/{ezs_id}")
        self.assertEqual(c_prev_ok, 200)
        self.assertIsInstance(prev_html, str)
        for token in (
            "ЭЗС ТЕСТ-001",
            "⚠ расходится",
            "Аналитик (утверждённый вариант Б)",
            "Возникла · План · Выполнена",
            "п. 4.6.2",
            "п. 4.6.1",
            "Волгоградская, Волгоград, ш. Авиаторов, 12",
        ):
            self.assertIn(token, prev_html)
        self.assertNotIn("нет данных", prev_html.lower())
        self.assertNotIn("Аналитик · Вариант А", prev_html)
        self.assertIsNone(FORBIDDEN_TECH_RE.search(prev_html), f"Preview leaked tech term: {FORBIDDEN_TECH_RE.search(prev_html)}")
        sizes = [float(m.group(1)) for m in FONT_SIZE_RE.finditer(prev_html)]
        self.assertGreaterEqual(min(sizes), 12.0)

    def test_alfa_sso_endpoint_auth_and_fail_closed(self) -> None:
        anon = self._opener()
        c_login, login_html, _ = self._req(anon, "GET", "/login")
        self.assertEqual(c_login, 200)
        self.assertIn('id="btn-alfa-sso"', login_html)
        self.assertIn('href="/auth/sso"', login_html)

        c_login_go, login_go_html, _ = self._req(anon, "GET", "/login?next=/go")
        self.assertEqual(c_login_go, 200)
        self.assertIn('href="/auth/sso?next=/go"', login_go_html)

        # Владелец по подтверждённому заголовку Alfa SSO входит в 1 клик
        sso_owner = self._opener()
        c_sso, _, sso_hdrs = self._req(
            sso_owner,
            "GET",
            "/auth/sso",
            headers={"X-Remote-Email": "owner@example.com", "X-Remote-User": "owner_user"},
        )
        self.assertEqual(c_sso, 302)
        self.assertEqual(sso_hdrs.get("Location"), "/")
        self.assertIn("alfa_bridge_session=", sso_hdrs.get("Set-Cookie", ""))

        c_state, st, _ = self._req(sso_owner, "GET", "/api/state")
        self.assertEqual(c_state, 200)
        self.assertIn("owner_hq", st.get("snapshots", {}))

        # С параметром ?next=/go перенаправляет на мобильное приложение /go
        sso_go = self._opener()
        c_go, _, go_hdrs = self._req(
            sso_go,
            "GET",
            "/auth/sso?next=/go",
            headers={"X-Remote-Email": "owner@example.com"},
        )
        self.assertEqual(c_go, 302)
        self.assertEqual(go_hdrs.get("Location"), "/go")

        # Неизвестный email и пустой заголовок строго отклоняются (fail-closed)
        for hdrs in ({"X-Remote-Email": "stranger@example.com"}, {}):
            c_fail, _, _ = self._req(self._opener(), "GET", "/auth/sso", headers=hdrs)
            self.assertEqual(c_fail, 403)


if __name__ == "__main__":
    unittest.main()
