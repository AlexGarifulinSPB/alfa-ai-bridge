"""Автотесты приложения «Альфа · Решения» (/go), RFC 8291/8292 Web Push, Telegram Mini App и одноразового входа."""
from __future__ import annotations

import hashlib
import hmac
import http.cookiejar
import json
import os
import struct
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

from bridge.auth import hash_password_pbkdf2, hash_token_sha256
from bridge.core_server import create_core_handler
from bridge.decisions import verify_telegram_webapp_init_data_local
from bridge.mediator import MediatorEngine
from bridge.store import BridgeStore
from bridge.web_server import CoreHttpClient, create_web_handler
from bridge.webpush import (
    _b64url_decode,
    _b64url_encode,
    _hkdf_sha256,
    build_vapid_authorization,
    encrypt_webpush_aes128gcm,
    generate_vapid_keypair,
    is_allowed_push_endpoint,
    load_or_create_vapid_keys,
    send_webpush,
)


def _make_tg_init_data(bot_token: str, user_id: int = 1000000001, auth_date: int | None = None) -> str:
    ts = int(auth_date if auth_date is not None else time.time())
    user_json = json.dumps({"id": user_id, "first_name": "Александр"}, separators=(",", ":"), ensure_ascii=False)
    pairs = {"auth_date": str(ts), "query_id": "AAHdF6IQAAAAAN0XohDhrOrc", "user": user_json}
    check_str = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    sig = hmac.new(secret_key, check_str.encode("utf-8"), hashlib.sha256).hexdigest()
    pairs["hash"] = sig
    return urllib.parse.urlencode(pairs)


class WebPushAndDecisionsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "bridge.sqlite3"
        self.vapid_path = Path(self.tmp.name) / "vapid.json"
        self.store = BridgeStore(self.db_path)
        self.beacons: list[tuple[str, str, str]] = []
        self.mediator = MediatorEngine(
            self.store,
            beacon_sender=lambda r, e, a: (self.beacons.append((r, e, a)) or {"ok": True}),
            llm_responder=lambda _ctx: "Автоответ стороны дизайна.",
        )
        self.core_tok = "core_secret_tok_decisions_test"
        self.session_secret = "session_secret_decisions_test_32b!"
        self.bot_token = "unit_webapp_hmac_key_for_testing_only"
        os.environ["BRIDGE_TG_BOT_TOKEN"] = self.bot_token

        tokens_cfg = {
            "entries": [
                {
                    "name": "web_to_core",
                    "role": "tech_sec_ops",
                    "allowed_rooms": ["partner_room", "partner_room", "team_hq", "owner_hq"],
                    "sha256": hash_token_sha256(self.core_tok),
                }
            ]
        }
        users_cfg = {
            "users": {
                "owner": {
                    "role": "tech_sec_ops",
                    "display_name": "Александр",
                    "password_hash": hash_password_pbkdf2("OwnerPass!2026", salt_hex="11" * 16),
                },
                "natalya": {
                    "role": "product_design_data",
                    "display_name": "PartnerWorkspace",
                    "password_hash": hash_password_pbkdf2("NatalyaPass!2026", salt_hex="22" * 16),
                },
            }
        }

        self.core_srv = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            create_core_handler(self.store, self.mediator, tokens_cfg, vapid_keys_path=self.vapid_path),
        )
        self.core_port = self.core_srv.server_address[1]
        threading.Thread(target=self.core_srv.serve_forever, daemon=True).start()

        core_client = CoreHttpClient(f"http://127.0.0.1:{self.core_port}", self.core_tok)
        self.web_srv = ThreadingHTTPServer(("127.0.0.1", 0), create_web_handler(core_client, users_cfg, self.session_secret))
        self.web_port = self.web_srv.server_address[1]
        threading.Thread(target=self.web_srv.serve_forever, daemon=True).start()

    def tearDown(self) -> None:
        os.environ.pop("BRIDGE_TG_BOT_TOKEN", None)
        self.web_srv.shutdown()
        self.web_srv.server_close()
        self.core_srv.shutdown()
        self.core_srv.server_close()
        self.tmp.cleanup()

    def _opener(self) -> urllib.request.OpenerDirector:
        jar = http.cookiejar.CookieJar()
        no_redir = type(
            "NoRedir",
            (urllib.request.HTTPRedirectHandler,),
            {"redirect_request": lambda self, req, fp, code, msg, headers, newurl: None},
        )
        return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), no_redir)

    def _req(
        self,
        opener: urllib.request.OpenerDirector,
        method: str,
        path: str,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, Any, dict[str, str]]:
        hdrs = dict(headers or {})
        data = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        req = urllib.request.Request(f"http://127.0.0.1:{self.web_port}{path}", data=data, headers=hdrs, method=method)
        try:
            with opener.open(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
                rh = dict(resp.headers.items())
                try:
                    return resp.status, json.loads(raw), rh
                except Exception:
                    return resp.status, raw, rh
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            rh = dict(exc.headers.items())
            try:
                return exc.code, json.loads(raw), rh
            except Exception:
                return exc.code, raw, rh

    def test_webpush_ssrf_guard_vapid_and_aes128gcm_roundtrip(self) -> None:
        # 1. SSRF защита блокирует внутренние IP, HTTP и чужие домены
        self.assertTrue(is_allowed_push_endpoint("https://web.push.apple.com/QH123456"))
        self.assertTrue(is_allowed_push_endpoint("https://fcm.googleapis.com/fcm/send/abc"))
        self.assertFalse(is_allowed_push_endpoint("http://web.push.apple.com/QH123"))
        self.assertFalse(is_allowed_push_endpoint("https://127.0.0.1/push"))
        self.assertFalse(is_allowed_push_endpoint("https://127.0.0.1:8795/internal"))
        self.assertFalse(is_allowed_push_endpoint("https://evil.example.com/push"))

        # 2. VAPID ES256 и полное обратимое шифрование RFC 8291 aes128gcm (выполняется на узлах с cryptography, напр. app-node)
        try:
            from cryptography.hazmat.primitives.asymmetric import ec
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError:
            return

        vapid = load_or_create_vapid_keys(self.vapid_path)
        self.assertEqual(len(_b64url_decode(vapid["public_key"])), 65)
        auth_hdr = build_vapid_authorization("https://web.push.apple.com/dev1", vapid)
        self.assertTrue(auth_hdr.startswith("vapid t="))
        self.assertIn(f", k={vapid['public_key']}", auth_hdr)

        ua_priv = ec.generate_private_key(ec.SECP256R1())
        ua_nums = ua_priv.public_key().public_numbers()
        ua_pub_bytes = b"\x04" + ua_nums.x.to_bytes(32, "big") + ua_nums.y.to_bytes(32, "big")
        ua_auth = os.urandom(16)

        msg = json.dumps({"title": "Альфа · Решения", "body": "Проверка iPhone Push", "badge_count": 2}, ensure_ascii=False).encode("utf-8")
        wire = encrypt_webpush_aes128gcm(msg, _b64url_encode(ua_pub_bytes), _b64url_encode(ua_auth))

        salt = wire[:16]
        rs = struct.unpack(">I", wire[16:20])[0]
        idlen = wire[20]
        self.assertEqual(rs, 4096)
        self.assertEqual(idlen, 65)
        as_pub_bytes = wire[21 : 21 + idlen]
        ct = wire[21 + idlen :]

        as_pub_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub_bytes)
        shared = ua_priv.exchange(ec.ECDH(), as_pub_key)
        ikm = _hkdf_sha256(ua_auth, shared, b"WebPush: info\x00" + ua_pub_bytes + as_pub_bytes, 32)
        cek = _hkdf_sha256(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
        nonce = _hkdf_sha256(salt, ikm, b"Content-Encoding: nonce\x00", 12)
        pt = AESGCM(cek).decrypt(nonce, ct, None)
        self.assertTrue(pt.endswith(b"\x02"))
        self.assertEqual(json.loads(pt[:-1].decode("utf-8"))["title"], "Альфа · Решения")

        # 3. Отправка через мок-транспорт
        captured: list[urllib.request.Request] = []

        class FakeResp:
            status = 201

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        class FakeOpener:
            def open(self, req, timeout=8):
                captured.append(req)
                return FakeResp()

        res = send_webpush(
            {
                "endpoint": "https://web.push.apple.com/QH999",
                "p256dh": _b64url_encode(ua_pub_bytes),
                "auth": _b64url_encode(ua_auth),
            },
            {"title": "Тест", "body": "Ок"},
            vapid,
            opener=FakeOpener(),
        )
        self.assertTrue(res["ok"])
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0].get_header("Content-encoding"), "aes128gcm")

    def test_telegram_mini_app_auth_magic_link_and_1tap_release(self) -> None:
        # 1. Публичные PWA-файлы доступны для iOS Safari / SpringBoard
        anon = self._opener()
        c_mf, mf, _ = self._req(anon, "GET", "/manifest-decisions.json")
        self.assertEqual(c_mf, 200)
        self.assertEqual(mf["start_url"], "/go")
        c_sw, sw_txt, sw_hdrs = self._req(anon, "GET", "/sw-decisions.js")
        self.assertEqual(c_sw, 200)
        self.assertIn("setAppBadge", sw_txt)
        self.assertEqual(sw_hdrs.get("Service-Worker-Allowed"), "/")

        # 2. PartnerWorkspace (не владелец) получает 403 на /go и /api/decisions
        nat = self._opener()
        self._req(nat, "POST", "/login", json_body={"username": "natalya", "password": "NatalyaPass!2026"})
        c_forb_go, _, _ = self._req(nat, "GET", "/go")
        self.assertEqual(c_forb_go, 403)
        c_forb_api, _, _ = self._req(nat, "GET", "/api/decisions")
        self.assertEqual(c_forb_api, 403)

        # 3. Чужой Telegram user_id отбивается, а владелец (1000000001) получает бесшовную сессию
        bad_init = _make_tg_init_data(self.bot_token, user_id=999999)
        self.assertFalse(verify_telegram_webapp_init_data_local(bad_init, self.bot_token)["ok"])

        good_init = _make_tg_init_data(self.bot_token, user_id=1000000001)
        tg_client = self._opener()
        c_tg, tg_res, _ = self._req(tg_client, "POST", "/api/tg_webapp_auth", json_body={"init_data": good_init})
        self.assertEqual(c_tg, 200)
        self.assertTrue(tg_res["ok"])
        csrf = tg_res["csrf_token"]
        sess_hdr = {"X-CSRF-Token": csrf, "X-Bridge-Session": tg_res["session_token"]}

        # 4. Выпуск одноразовой ссылки для Safari и её однократное сгорание
        c_ml, ml_res, _ = self._req(tg_client, "POST", "/api/decisions/magic_link", json_body={}, headers=sess_hdr)
        self.assertEqual(c_ml, 200)
        tok = urllib.parse.parse_qs(urllib.parse.urlparse(ml_res["url"]).query)["t"][0]

        safari = self._opener()
        c_m1, _, m1_hdrs = self._req(safari, "GET", f"/go/auth?t={tok}")
        self.assertEqual(c_m1, 302)
        self.assertEqual(m1_hdrs.get("Location"), "/go")
        # Повторное использование того же токена строго запрещено -> 401
        c_m2, _, _ = self._req(anon, "GET", f"/go/auth?t={tok}")
        self.assertEqual(c_m2, 401)

        # 5. Когда PartnerWorkspace принимает дизайн в partner_room (manual policy), карточка появляется в /api/decisions и выпускается в 1 тап
        _, nat_login, _ = self._req(nat, "POST", "/login", json_body={"username": "natalya", "password": "NatalyaPass!2026"})
        c_acc, acc_res, _ = self._req(
            nat,
            "POST",
            "/api/stage",
            json_body={"room_id": "partner_room", "agreement_id": "hyd-1", "action": "accept_design"},
            headers={"X-CSRF-Token": nat_login["csrf_token"]},
        )
        self.assertEqual(c_acc, 200)
        self.assertEqual(acc_res["status"], "design_accepted")
        self.assertIn(("partner_room", "design_accepted", "hyd-1"), self.beacons)

        c_dec, dec_snap, _ = self._req(tg_client, "GET", "/api/decisions?skip_external=1", headers=sess_hdr)
        self.assertEqual(c_dec, 200)
        self.assertEqual(dec_snap["pending_count"], 1)
        top_card = dec_snap["cards"][0]
        self.assertEqual(top_card["id"], "brg:partner_room:hyd-1")

        c_act, act_res, _ = self._req(
            tg_client,
            "POST",
            "/api/decisions/act",
            json_body={**top_card, "decision": "approve", "note": "Одобрено с iPhone"},
            headers=sess_hdr,
        )
        self.assertEqual(c_act, 200)
        self.assertTrue(act_res["ok"])

        c_dec2, dec_snap2, _ = self._req(tg_client, "GET", "/api/decisions?skip_external=1", headers=sess_hdr)
        self.assertEqual(c_dec2, 200)
        self.assertEqual(dec_snap2["pending_count"], 0)
        self.assertGreaterEqual(dec_snap2["autopilot_count"], 1)


if __name__ == "__main__":
    unittest.main()
