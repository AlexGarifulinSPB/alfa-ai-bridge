"""Тесты DLP-фильтра и SQLite WAL хранилища bridge/store.py и bridge/dlp.py."""
from __future__ import annotations

import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from bridge.dlp import enforce_pdn_dlp, scrub_secrets
from bridge.exporter import export_owner_markdown, export_shared_markdown
from bridge.store import BridgeStore


class DlpAndStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "bridge.sqlite3"
        self.store = BridgeStore(self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_room_isolation_in_store(self) -> None:
        natalya_rooms = [r["id"] for r in self.store.list_rooms_for_role("product_design_data")]
        self.assertEqual(sorted(natalya_rooms), ["partner_room", "partner_room"])

        owner_rooms = [r["id"] for r in self.store.list_rooms_for_role("tech_sec_ops")]
        self.assertEqual(sorted(owner_rooms), ["partner_room", "partner_room", "owner_hq", "team_hq"])

        with self.assertRaises(PermissionError):
            self.store.get_room_snapshot("owner_hq", "product_design_data")

        snap_n = self.store.get_room_snapshot("partner_room", "product_design_data")
        self.assertNotIn("file_claims", snap_n)
        self.assertNotIn("blackboard", snap_n)
        for agr in snap_n["agreements"]:
            self.assertNotIn("changed_paths", agr)
            self.assertNotIn("preview_branch", agr)

    def test_dlp_masks_secrets_and_pdn_before_sqlite_write(self) -> None:
        fake_sk = "sk-" + "proj-" + "1234567890abcdef123456"
        fake_phone = "+1 (555) 010-2078"
        fake_pass = "45 12 654321"
        fake_snils = "112-233-445 95"
        fake_email = "ivanov.p@example.ru"
        fake_fio = "Иванов Пётр Сергеевич"
        raw_msg = (
            f"Клиент {fake_fio}, тел {fake_phone}, паспорт {fake_pass}, "
            f"СНИЛС {fake_snils}, почта {fake_email}, ключ {fake_sk}"
        )

        msg = self.store.append_message(
            room_id="partner_room",
            agreement_id="igr-1",
            author_role="product_design_data",
            author_name="ИИ PartnerWorkspace",
            kind="comment",
            body=raw_msg,
            pdn_contour="local_only",
        )
        self.assertEqual(msg["pdn_contour"], "local_only")
        self.assertIn("[REDACTED_SECRET]", msg["body"])
        self.assertIn("[REDACTED_PHONE]", msg["body"])
        self.assertIn("[REDACTED_DOC]", msg["body"])
        self.assertIn("[REDACTED_EMAIL]", msg["body"])
        self.assertIn("[REDACTED_FIO]", msg["body"])

        # Убеждаемся напрямую в файле SQLite, что ни один исходный токен/ПДн не попал на диск
        raw_db_conn = sqlite3.connect(str(self.db_path))
        try:
            row = raw_db_conn.execute("SELECT body, pdn_contour FROM messages WHERE id = ?", (msg["id"],)).fetchone()
        finally:
            raw_db_conn.close()
        stored_body, stored_contour = row
        self.assertEqual(stored_contour, "local_only")
        for forbidden in (fake_sk, "758-20-78", "654321", "445 95", fake_email, "Сергеевич"):
            self.assertNotIn(forbidden, stored_body)

    def test_scrub_secrets_kv_and_bearer(self) -> None:
        fake_bearer = "Bearer " + "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload"
        cleaned, hits = scrub_secrets(f"TOKEN=super_secret_value_123 {fake_bearer}")
        self.assertNotIn("super_secret_value_123", cleaned)
        self.assertNotIn("eyJhbGciOi", cleaned)
        self.assertGreaterEqual(len(hits), 2)

        res = enforce_pdn_dlp("Простой дизайн-комментарий по кнопкам", pdn_contour="standard")
        self.assertFalse(res["had_pdn"])
        self.assertEqual(res["redactions"], [])
        self.assertEqual(res["pdn_contour"], "standard")

    def test_blackboard_size_limit_2kb(self) -> None:
        ok_res = self.store.upsert_blackboard(
            goal="Собрать модуль сверки",
            decisions=["Ветка wip/bridge/*", "Релиз по кнопке"],
            handoff="Запустить тесты",
            updated_by="Claude Code",
            role="tech_sec_ops",
        )
        self.assertLessEqual(ok_res["size_bytes"], 2048)

        with self.assertRaises(ValueError):
            self.store.upsert_blackboard(
                goal="Длинная цель " * 200,
                decisions=["Очень длинное решение " * 50],
                handoff="Много текста",
                updated_by="Claude Code",
                role="tech_sec_ops",
            )

    def test_file_claims_conflict_ttl_and_release(self) -> None:
        c1 = self.store.claim_file(
            file_path="app/ezs_table.py",
            agent_name="claude-code",
            reason="refactor column",
            ttl_sec=1800,
        )
        self.assertTrue(c1["ok"])

        c2 = self.store.claim_file(
            file_path=r"C:\Work\partner_room-gk\app\ezs_table.py",
            agent_name="studio-1235",
            reason="edit style",
            ttl_sec=600,
        )
        self.assertFalse(c2["ok"])
        self.assertEqual(c2["status"], "conflict")
        self.assertEqual(c2["holder"], "claude-code")

        chk = self.store.check_file_claim(r"C:\Projects\partner_room\app\ezs_table.py", requester_agent="studio-1235")
        self.assertTrue(chk["locked"])
        self.assertEqual(chk["holder"], "claude-code")
        self.assertGreater(chk["remaining_sec"], 1700)

        conflict_same = self.store.claim_file(
            file_path="app/ezs_table.py",
            agent_name="codex",
            reason="parallel edit",
        )
        self.assertFalse(conflict_same["ok"])
        self.assertEqual(conflict_same["status"], "conflict")
        self.assertEqual(conflict_same["holder"], "claude-code")

        # Истечение TTL снимает блокировку автоматически
        with self.store._conn(write=True) as conn:  # noqa: SLF001
            conn.execute("UPDATE file_claims SET expires_at = ? WHERE norm_path = 'app/ezs_table.py'", (int(time.time()) - 5,))
        chk_expired = self.store.check_file_claim("app/ezs_table.py", requester_agent="codex")
        self.assertFalse(chk_expired["locked"])

    def test_desktop_claude_recent_activity(self) -> None:
        now = int(time.time())
        self.store.touch_actor("partner_room", "natalya_desktop_claude", "product_design_data", timestamp=now - 120)
        self.assertTrue(self.store.was_desktop_claude_recently_active("partner_room", window_sec=300, now_ts=now))
        self.assertFalse(self.store.was_desktop_claude_recently_active("partner_room", window_sec=60, now_ts=now))

    def test_dynamic_rooms_local_llm_and_team_hq_isolation(self) -> None:
        # Создание динамической клиентской комнаты с принудительным local_only
        istok = self.store.upsert_room(
            room_id="istok",
            title="ИСТОК · Личный кабинет",
            kind="shared",
            description="Приёмка доработок",
            default_pdn_contour="local_only",
            client_slug="istok",
            notify_peers=[123456],
            actor_role="tech_sec_ops",
        )
        self.assertEqual(istok["default_pdn_contour"], "local_only")
        self.assertEqual(istok["notify_peers"], [123456])

        # Предложение и реплика в local_only комнате маскируют ПДн/паспорт/телефон/email даже при pdn_contour="standard"
        agr = self.store.create_proposal(
            room_id="istok",
            title="Сверка акта",
            description="Позвонить +1 (555) 010-2078 паспорт 45 12 654321 и ivanov@example.ru",
            author_role="client_approver",
            author_name="ИСТОК",
            pdn_contour="standard",
            deadline_note="До 25.11.2026",
            budget_note="В рамках договора №12",
            allowed_rooms=("istok",),
        )
        self.assertEqual(agr["pdn_contour"], "local_only")
        self.assertEqual(agr["deadline_note"], "До 25.11.2026")
        self.assertEqual(agr["budget_note"], "В рамках договора №12")
        self.assertNotIn("758-20-78", agr["description"])
        self.assertNotIn("654321", agr["description"])
        self.assertNotIn("ivanov@example.ru", agr["description"])

        msg = self.store.append_message(
            room_id="istok",
            agreement_id=agr["id"],
            author_role="client_approver",
            author_name="ИСТОК",
            kind="reply",
            body="Ответ: тел +7 999 111 22 33",
            pdn_contour="standard",
            allowed_rooms=("istok",),
        )
        self.assertEqual(msg["pdn_contour"], "local_only")
        self.assertNotIn("111 22 33", msg["body"])

        snap_c = self.store.get_room_snapshot("istok", "client_approver", allowed_rooms=("istok",))
        shared_md = export_shared_markdown(snap_c)
        owner_md = export_owner_markdown(self.store.get_room_snapshot("istok", "tech_sec_ops"))
        self.assertIn("До 25.11.2026", shared_md)
        self.assertIn("В рамках договора №12", owner_md)

        # Командная роль alfa_engineer видит team_hq и назначенную комнату, но не owner_hq или чужую комнату
        eng_rooms = [r["id"] for r in self.store.list_rooms_for_role("alfa_engineer", allowed_rooms=("team_hq", "partner_room"))]
        self.assertEqual(sorted(eng_rooms), ["partner_room", "team_hq"])

        with self.assertRaises(PermissionError):
            self.store.get_room_snapshot("owner_hq", "alfa_engineer", allowed_rooms=("team_hq", "partner_room"))
        with self.assertRaises(PermissionError):
            self.store.get_room_snapshot("partner_room", "alfa_engineer", allowed_rooms=("team_hq", "partner_room"))
        with self.assertRaises(PermissionError):
            self.store.upsert_blackboard(
                goal="hack",
                decisions=[],
                handoff="",
                updated_by="engineer",
                role="alfa_engineer",
                room_id="owner_hq",
            )

        bb = self.store.upsert_blackboard(
            goal="Выкатить фильтр станций",
            decisions=["Проверить роли"],
            handoff="Готов предпросмотр",
            updated_by="engineer",
            role="alfa_engineer",
            room_id="team_hq",
        )
        self.assertEqual(bb["room_id"], "team_hq")
        cl = self.store.claim_file(
            file_path="src/panel.ts",
            agent_name="engineer",
            reason="ui fix",
            role="alfa_engineer",
            room_id="team_hq",
        )
        self.assertTrue(cl["ok"])
        team_snap = self.store.get_room_snapshot("team_hq", "alfa_engineer", allowed_rooms=("team_hq", "partner_room"))
        self.assertEqual(team_snap["blackboard"]["goal"], "Выкатить фильтр станций")
        self.assertEqual(len(team_snap["file_claims"]), 1)
