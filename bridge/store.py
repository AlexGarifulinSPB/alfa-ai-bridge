"""Потокобезопасное хранилище SQLite WAL для комнат «Альфа · Мост ИИ»."""
from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from bridge.auth import ROLES, ROOM_ID_RE, normalize_allowed_rooms
from bridge.dlp import sanitize_text_bundle

VALID_ROOM_KINDS = ("shared", "team", "owner_only")
VALID_PDN_CONTOURS = ("standard", "local_only")
SHARED_ROOMS = ("partner_room", "partner_room")
VALID_STAGES = (
    "proposal",
    "tech_review",
    "negotiating",
    "preview_ready",
    "design_accepted",
    "released",
    "deadlock_escalated",
)
VALID_POLICIES = ("manual", "auto_safe_design")
BLACKBOARD_MAX_BYTES = 2048
DEFAULT_CLAIM_TTL_SEC = 1800
MAX_CLAIM_TTL_SEC = 7200

_AGREEMENT_SEQ = 0
_AGREEMENT_SEQ_LOCK = threading.Lock()


def normalize_claim_path(raw_path: str) -> str:
    """Нормализует путь файла для единого сопоставления между Windows, WSL и Linux."""
    s = str(raw_path or "").strip().replace("\\", "/")
    if not s:
        return ""
    s = re.sub(r"/+", "/", s)
    if s.startswith("./"):
        s = s[2:]
    s = posixpath.normpath(s)
    return s.lower()


def _new_agreement_id(room_id: str) -> str:
    global _AGREEMENT_SEQ
    preset = {"partner_room": "hyd", "partner_room": "igr", "owner_hq": "hq", "team_hq": "tm"}.get(room_id)
    if preset:
        prefix = preset
    else:
        slug_chars = re.sub(r"[^a-z0-9]", "", room_id.lower())
        prefix = (slug_chars[:4] or "agr")
    with _AGREEMENT_SEQ_LOCK:
        _AGREEMENT_SEQ += 1
        return f"{prefix}-{int(time.time()) % 100000}-{_AGREEMENT_SEQ}"


class BridgeStore:
    """Хранилище комнат, договорённостей, Табло задачи и блокировок файлов на SQLite WAL."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.RLock()
        self._init_schema()
        self.ensure_seed()

    @contextmanager
    def _conn(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        if write:
            self._write_lock.acquire()
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA busy_timeout=5000;")
            conn.execute("PRAGMA foreign_keys=ON;")
            if write:
                conn.execute("BEGIN IMMEDIATE;")
            yield conn
            if write and conn.in_transaction:
                conn.execute("COMMIT;")
        except Exception:
            if write and conn.in_transaction:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
            raise
        finally:
            conn.close()
            if write:
                self._write_lock.release()

    @staticmethod
    def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
        cols = {str(r["name"]) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

    def _init_schema(self) -> None:
        with self._conn(write=False) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS rooms (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    description TEXT NOT NULL,
                    release_policy TEXT NOT NULL DEFAULT 'manual',
                    default_pdn_contour TEXT NOT NULL DEFAULT 'standard',
                    client_slug TEXT NOT NULL DEFAULT '',
                    notify_peers_json TEXT NOT NULL DEFAULT '[]',
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agreements (
                    id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    author_role TEXT NOT NULL,
                    author_name TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    round_no INTEGER NOT NULL DEFAULT 0,
                    preview_branch TEXT NOT NULL DEFAULT '',
                    preview_url TEXT NOT NULL DEFAULT '',
                    diff_summary TEXT NOT NULL DEFAULT '',
                    changed_paths_json TEXT NOT NULL DEFAULT '[]',
                    tests_passed INTEGER NOT NULL DEFAULT 0,
                    sec_passed INTEGER NOT NULL DEFAULT 0,
                    whitelist_safe INTEGER NOT NULL DEFAULT 0,
                    pdn_contour TEXT NOT NULL DEFAULT 'standard',
                    negotiation_note TEXT NOT NULL DEFAULT '',
                    design_accepted_by TEXT NOT NULL DEFAULT '',
                    release_note TEXT NOT NULL DEFAULT '',
                    deadline_note TEXT NOT NULL DEFAULT '',
                    budget_note TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL,
                    FOREIGN KEY(room_id) REFERENCES rooms(id)
                );

                CREATE INDEX IF NOT EXISTS idx_agreements_room ON agreements(room_id, updated_at DESC);

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    room_id TEXT NOT NULL,
                    agreement_id TEXT,
                    author_role TEXT NOT NULL,
                    author_name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    body TEXT NOT NULL,
                    pdn_contour TEXT NOT NULL DEFAULT 'standard',
                    round_no INTEGER NOT NULL DEFAULT 0,
                    redactions_json TEXT NOT NULL DEFAULT '[]',
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY(room_id) REFERENCES rooms(id)
                );

                CREATE INDEX IF NOT EXISTS idx_messages_room ON messages(room_id, id DESC);

                CREATE TABLE IF NOT EXISTS task_blackboard (
                    room_id TEXT PRIMARY KEY,
                    goal TEXT NOT NULL,
                    decisions_json TEXT NOT NULL,
                    handoff TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    pdn_contour TEXT NOT NULL DEFAULT 'standard',
                    updated_at INTEGER NOT NULL,
                    FOREIGN KEY(room_id) REFERENCES rooms(id)
                );

                CREATE TABLE IF NOT EXISTS file_claims (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    room_id TEXT NOT NULL,
                    norm_path TEXT NOT NULL,
                    raw_path TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    claimed_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    UNIQUE(room_id, norm_path)
                );

                CREATE TABLE IF NOT EXISTS actor_activity (
                    room_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    last_seen_at INTEGER NOT NULL,
                    PRIMARY KEY(room_id, actor_id)
                );

                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    room_id TEXT NOT NULL DEFAULT '',
                    actor_role TEXT NOT NULL DEFAULT '',
                    actor_name TEXT NOT NULL DEFAULT '',
                    action TEXT NOT NULL,
                    detail TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS push_subscriptions (
                    endpoint TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    p256dh TEXT NOT NULL,
                    auth TEXT NOT NULL,
                    user_agent TEXT NOT NULL DEFAULT '',
                    label TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL,
                    last_ok_at INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS one_time_login_tokens (
                    token_hash TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    role TEXT NOT NULL,
                    expires_at INTEGER NOT NULL,
                    used_at INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS autopilot_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    room_id TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL,
                    detail TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                );
                """
            )
            self._ensure_column(conn, "rooms", "default_pdn_contour", "TEXT NOT NULL DEFAULT 'standard'")
            self._ensure_column(conn, "rooms", "client_slug", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "rooms", "notify_peers_json", "TEXT NOT NULL DEFAULT '[]'")
            self._ensure_column(conn, "agreements", "deadline_note", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column(conn, "agreements", "budget_note", "TEXT NOT NULL DEFAULT ''")

    def _ensure_team_hq(self, conn: sqlite3.Connection, now: int) -> None:
        """Идемпотентно добавляет командный контур team_hq на новых и существующих БД."""
        conn.execute(
            """
            INSERT OR IGNORE INTO rooms (
                id, title, kind, description, release_policy, default_pdn_contour, client_slug, notify_peers_json, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "team_hq",
                "Команда Альфа · Инженерный контур",
                "team",
                "Координация инженеров и ИИ команды: общие задачи, эстафета и 30-минутная бронь файлов без пересечений",
                "manual",
                "standard",
                "alfa-team",
                "[]",
                now,
            ),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO task_blackboard (room_id, goal, decisions_json, handoff, updated_by, pdn_contour, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "team_hq",
                "Совместная инженерная координация команды «Группы Альфа» без конфликтов в коде и релизах.",
                json.dumps(
                    [
                        "Бронирование редактируемых файлов на 30 минут обязательно перед правкой.",
                        "Финальный выпуск в бой и смена политики остаются за владельцем.",
                    ],
                    ensure_ascii=False,
                ),
                "Инженерный контур готов к подключению участников команды.",
                "Antigravity",
                "standard",
                now,
            ),
        )

    def ensure_seed(self) -> None:
        """Заполняет начальные комнаты, стартовые кейсы PartnerWorkspace/PartnerWorkspace и Табло штаба (идемпотентно)."""
        now = int(time.time())
        with self._conn(write=True) as conn:
            cnt = conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
            if cnt > 0:
                self._ensure_team_hq(conn, now)
                return
            conn.executemany(
                "INSERT INTO rooms (id, title, kind, description, release_policy, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (
                        "partner_room",
                        "PartnerWorkspace",
                        "shared",
                        "PartnerWorkspace отвечает за таблицы, экран и работу с PartnerWorkspaceом · PartnerWorkspace отвечает за безопасность, защиту загрузок и стабильность сервиса",
                        "manual",
                        now,
                    ),
                    (
                        "partner_room",
                        "PartnerWorkspace",
                        "shared",
                        "PartnerWorkspace отвечает за дизайн сайта, меню, события и общение с баром · PartnerWorkspace отвечает за кассу, приёмку ТТН и защиту клиентских данных",
                        "manual",
                        now,
                    ),
                    (
                        "owner_hq",
                        "Мои ИИ · Внутренний штаб",
                        "owner_only",
                        "Синхронизация всех ваших ИИ: короткое Табло задачи и защита редактируемых файлов от конфликтов",
                        "manual",
                        now,
                    ),
                ],
            )
            conn.executemany(
                """
                INSERT INTO agreements (
                    id, room_id, title, description, author_role, author_name, stage, round_no,
                    preview_branch, preview_url, diff_summary, changed_paths_json,
                    tests_passed, sec_passed, whitelist_safe, pdn_contour, negotiation_note,
                    design_accepted_by, release_note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        "hyd-1",
                        "partner_room",
                        "Добавить колонки поверки счётчиков и свежести данных в пульт ЭЗС",
                        "Сторона PartnerWorkspace просит вывести дату последней поверки и индикатор актуальности показаний прямо в таблицу станций для PartnerWorkspace.",
                        "product_design_data",
                        "ИИ PartnerWorkspace",
                        "preview_ready",
                        1,
                        "wip/bridge/partner_room-hyd-1",
                        "#preview-partner_room-1",
                        "Добавлены 2 колонки с индикатором актуальности, таблица укладывается на экран 1440px и смартфон.",
                        json.dumps(["frontend/pult_columns.css", "content/stations_labels.json"]),
                        1,
                        1,
                        1,
                        "standard",
                        "Согласовано: данные читаются только в режиме чтения без нагрузки на основной сборщик.",
                        "",
                        "",
                        now - 3600,
                        now - 1200,
                    ),
                    (
                        "hyd-2",
                        "partner_room",
                        "Усилить защиту загрузок и очистку очереди перед обновлением сервиса",
                        "Подготовка планового обновления сервиса без потери активных отчётов разбора.",
                        "tech_sec_ops",
                        "Тех-ИИ",
                        "tech_review",
                        1,
                        "",
                        "",
                        "Автоматическая проверка безопасности готова; сервис ждёт удобного окна перезапуска после согласования.",
                        json.dumps(["scripts/check_upload_guard.py"]),
                        1,
                        1,
                        0,
                        "standard",
                        "Требует финального нажатия владельца после завершения рабочей смены.",
                        "",
                        "",
                        now - 7200,
                        now - 1800,
                    ),
                    (
                        "igr-1",
                        "partner_room",
                        "Обновить афишу дегустаций и карту игристых на витрине",
                        "PartnerWorkspace согласовала новые описания позиций и даты ближайших ужинов для гостей бара.",
                        "product_design_data",
                        "ИИ PartnerWorkspace",
                        "preview_ready",
                        1,
                        "wip/bridge/partner_room-igr-1",
                        "#preview-partner_room-1",
                        "Обновлены карточки дегустаций и фильтр по регионам без затрагивания кассы.",
                        json.dumps(["content/events.json", "content/sparkling_menu.json"]),
                        1,
                        1,
                        1,
                        "standard",
                        "Все изменённые файлы лежат в белом списке контента, 152-ФЗ не затронут.",
                        "",
                        "",
                        now - 5400,
                        now - 900,
                    ),
                    (
                        "igr-2",
                        "partner_room",
                        "Понятная подсказка при расхождении приёмки 85 позиций (винотека ↔ бар)",
                        "Для персонала бара подготовлена пошаговая подсказка при переходе остатков по акту 59.",
                        "product_design_data",
                        "ИИ PartnerWorkspace",
                        "negotiating",
                        2,
                        "wip/bridge/partner_room-igr-2",
                        "",
                        "Идёт 2-й раунд: уточняем текст предупреждения при расхождении остатков перед проведением документа.",
                        json.dumps(["content/ttn_hints.json"]),
                        1,
                        1,
                        0,
                        "standard",
                        "Уточнение формулировки на экране приёмки для сотрудников бара.",
                        "",
                        "",
                        now - 9000,
                        now - 600,
                    ),
                ],
            )
            conn.executemany(
                """
                INSERT INTO messages (room_id, agreement_id, author_role, author_name, kind, body, pdn_contour, round_no, redactions_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    ("partner_room", "hyd-1", "product_design_data", "ИИ PartnerWorkspace", "proposal", "Нужно показать дату поверки счётчиков и возраст показаний прямо в основной таблице для PartnerWorkspace.", "standard", 1, "[]", now - 3500),
                    ("partner_room", "hyd-1", "tech_sec_ops", "Тех-ИИ", "counter", "Согласую только чтение из готового поля актуальности без дополнительных запросов к датчикам; собрал превью-стенд.", "standard", 1, "[]", now - 1200),
                    ("partner_room", "igr-1", "product_design_data", "ИИ PartnerWorkspace", "proposal", "Обновляем расписание дегустаций и описания в винной карте к выходным.", "standard", 1, "[]", now - 5300),
                    ("partner_room", "igr-1", "tech_sec_ops", "Тех-ИИ", "counter", "Проверено: изменения только в витринном контенте, учётные модули и данные гостей не затронуты.", "standard", 1, "[]", now - 900),
                    ("partner_room", "igr-2", "product_design_data", "ИИ PartnerWorkspace", "proposal", "При пересчёте 85 позиций по акту 59 сотруднику нужна заметная подсказка о причине расхождения.", "standard", 1, "[]", now - 8800),
                    ("partner_room", "igr-2", "tech_sec_ops", "Тех-ИИ", "counter", "Важно не подменять остатки автоматически без проверки документа; предлагаю вывести подсказку со статусом сверки.", "standard", 2, "[]", now - 600),
                ],
            )
            conn.execute(
                """
                INSERT INTO task_blackboard (room_id, goal, decisions_json, handoff, updated_by, pdn_contour, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "owner_hq",
                    "Запустить промышленный центр координации ИИ «Альфа · Мост ИИ» для «PartnerWorkspace», «Бара PartnerWorkspace» и внутреннего штаба владельца.",
                    json.dumps(
                        [
                            "По умолчанию выпуск в бой — по кнопке владельца.",
                            "Ветки предпросмотра используют префикс wip/bridge/*.",
                            "Для PartnerWorkspace включены короткие сервисные маячки в Telegram.",
                        ],
                        ensure_ascii=False,
                    ),
                    "Следующий шаг: проверить живой превью-стенд PartnerWorkspace и прогнать сквозную приёмку обеих ролей.",
                    "Antigravity",
                    "standard",
                    now,
                ),
            )
            self._ensure_team_hq(conn, now)

    @staticmethod
    def _serialize_room(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d.setdefault("default_pdn_contour", "standard")
        d.setdefault("client_slug", "")
        raw_peers = d.pop("notify_peers_json", "[]") or "[]"
        try:
            d["notify_peers"] = json.loads(raw_peers)
        except Exception:
            d["notify_peers"] = []
        return d

    def count_rooms(self) -> int:
        with self._conn() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0])

    def get_room(self, room_id: str) -> dict[str, Any]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
            if not row:
                raise KeyError(f"Unknown room: {room_id}")
            return self._serialize_room(row)

    def upsert_room(
        self,
        *,
        room_id: str,
        title: str,
        kind: str = "shared",
        description: str = "",
        release_policy: str = "manual",
        default_pdn_contour: str = "standard",
        client_slug: str = "",
        notify_peers: list[int] | tuple[int, ...] | None = None,
        actor_role: str = "tech_sec_ops",
    ) -> dict[str, Any]:
        """Создаёт или обновляет динамическую комнату в SQLite с проверкой схемы и прав."""
        if actor_role != "tech_sec_ops":
            raise PermissionError("only owner role can create or modify rooms")
        slug = str(room_id or "").strip()
        if not ROOM_ID_RE.fullmatch(slug):
            raise ValueError(f"Invalid room_id slug: {room_id!r}")
        if kind not in VALID_ROOM_KINDS:
            raise ValueError(f"Invalid room kind: {kind!r}")
        if release_policy not in VALID_POLICIES:
            raise ValueError(f"Invalid release_policy: {release_policy!r}")
        if default_pdn_contour not in VALID_PDN_CONTOURS:
            raise ValueError(f"Invalid default_pdn_contour: {default_pdn_contour!r}")

        clean, _, contour, _ = sanitize_text_bundle(
            {
                "title": str(title or "").strip() or slug,
                "description": str(description or "").strip() or f"Согласование задач проекта «{str(title or slug).strip()}»",
                "client_slug": str(client_slug or slug).strip(),
            },
            pdn_contour=default_pdn_contour,
        )
        peers = [int(p) for p in (notify_peers or []) if str(p).strip()]
        now = int(time.time())
        with self._conn(write=True) as conn:
            conn.execute(
                """
                INSERT INTO rooms (
                    id, title, kind, description, release_policy, default_pdn_contour, client_slug, notify_peers_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    kind = excluded.kind,
                    description = excluded.description,
                    release_policy = excluded.release_policy,
                    default_pdn_contour = excluded.default_pdn_contour,
                    client_slug = excluded.client_slug,
                    notify_peers_json = excluded.notify_peers_json,
                    updated_at = excluded.updated_at
                """,
                (
                    slug,
                    clean["title"],
                    kind,
                    clean["description"],
                    release_policy,
                    contour,
                    clean["client_slug"],
                    json.dumps(peers),
                    now,
                ),
            )
            if kind in ("team", "owner_only"):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO task_blackboard (room_id, goal, decisions_json, handoff, updated_by, pdn_contour, updated_at)
                    VALUES (?, ?, '[]', 'Готово к работе.', 'system', ?, ?)
                    """,
                    (slug, clean["title"], contour, now),
                )
            conn.execute(
                "INSERT INTO audit_log (room_id, actor_role, actor_name, action, detail, created_at) VALUES (?, ?, 'owner', 'upsert_room', ?, ?)",
                (slug, actor_role, f"kind={kind},contour={contour}", now),
            )
            row = conn.execute("SELECT * FROM rooms WHERE id = ?", (slug,)).fetchone()
            return self._serialize_room(row)

    def _check_room_access(
        self,
        room_id: str,
        role: str,
        *,
        allowed_rooms: tuple[str, ...] | list[str] | None = None,
    ) -> dict[str, Any]:
        if role not in ROLES:
            raise PermissionError(f"Unsupported role: {role}")
        room = self.get_room(room_id)
        if role == "tech_sec_ops":
            return room
        kind = room["kind"]
        if kind == "owner_only":
            raise PermissionError(f"room_forbidden: {room_id} is accessible only to owner role")
        if kind == "team" and role != "alfa_engineer":
            raise PermissionError(f"room_forbidden: {room_id} is restricted to team and owner roles")
        if allowed_rooms is not None and room_id not in allowed_rooms:
            raise PermissionError(f"Room {room_id!r} is outside actor scope")
        return room

    def list_rooms_for_role(
        self,
        role: str,
        *,
        allowed_rooms: tuple[str, ...] | list[str] | None = None,
    ) -> list[dict[str, Any]]:
        if role not in ROLES:
            return []
        with self._conn() as conn:
            if role == "tech_sec_ops":
                rows = conn.execute("SELECT * FROM rooms ORDER BY id").fetchall()
            elif role == "alfa_engineer":
                rows = conn.execute("SELECT * FROM rooms WHERE kind IN ('team', 'shared') ORDER BY id").fetchall()
            else:
                rows = conn.execute("SELECT * FROM rooms WHERE kind = 'shared' ORDER BY id").fetchall()
            rooms = [self._serialize_room(r) for r in rows]
        if role != "tech_sec_ops" and allowed_rooms is not None:
            allowed_set = set(allowed_rooms)
            rooms = [r for r in rooms if r["id"] in allowed_set]
        return rooms

    def _serialize_agreement(self, row: sqlite3.Row, role: str) -> dict[str, Any]:
        d = dict(row)
        d["tests_passed"] = bool(d["tests_passed"])
        d["sec_passed"] = bool(d["sec_passed"])
        d["whitelist_safe"] = bool(d["whitelist_safe"])
        d["changed_paths"] = json.loads(d.pop("changed_paths_json") or "[]")
        d.setdefault("deadline_note", "")
        d.setdefault("budget_note", "")
        if role not in ("tech_sec_ops", "alfa_engineer"):
            # Партнёру и заказчику отдаём бизнес-статус без внутренних списков файловых путей и служебных веток
            d.pop("changed_paths", None)
            d.pop("preview_branch", None)
        return d

    def get_room_snapshot(
        self,
        room_id: str,
        role: str,
        *,
        msg_limit: int = 30,
        allowed_rooms: tuple[str, ...] | list[str] | None = None,
    ) -> dict[str, Any]:
        room = self._check_room_access(room_id, role, allowed_rooms=allowed_rooms)
        now = int(time.time())
        with self._conn() as conn:
            agreements = [
                self._serialize_agreement(r, role)
                for r in conn.execute(
                    "SELECT * FROM agreements WHERE room_id = ? ORDER BY updated_at DESC",
                    (room_id,),
                ).fetchall()
            ]
            msg_rows = conn.execute(
                "SELECT * FROM messages WHERE room_id = ? ORDER BY id DESC LIMIT ?",
                (room_id, max(1, min(int(msg_limit), 100))),
            ).fetchall()
            messages = []
            for m in reversed(msg_rows):
                md = dict(m)
                md["redactions"] = json.loads(md.pop("redactions_json") or "[]")
                messages.append(md)

            out: dict[str, Any] = {
                "room": room,
                "agreements": agreements,
                "messages": messages,
            }
            if room["kind"] in ("owner_only", "team") and role in ("tech_sec_ops", "alfa_engineer"):
                bb = conn.execute("SELECT * FROM task_blackboard WHERE room_id = ?", (room_id,)).fetchone()
                if bb:
                    bbd = dict(bb)
                    bbd["decisions"] = json.loads(bbd.pop("decisions_json") or "[]")
                    out["blackboard"] = bbd
                claims = [
                    dict(c)
                    for c in conn.execute(
                        "SELECT *, (expires_at - ?) AS remaining_sec FROM file_claims WHERE room_id = ? AND expires_at > ? ORDER BY claimed_at DESC",
                        (now, room_id, now),
                    ).fetchall()
                ]
                out["file_claims"] = claims
            return out

    def create_proposal(
        self,
        *,
        room_id: str,
        title: str,
        description: str,
        author_role: str,
        author_name: str,
        changed_paths: list[str] | None = None,
        pdn_contour: str = "standard",
        deadline_note: str = "",
        budget_note: str = "",
        touch_desktop: bool = False,
        allowed_rooms: tuple[str, ...] | list[str] | None = None,
    ) -> dict[str, Any]:
        room = self._check_room_access(room_id, author_role, allowed_rooms=allowed_rooms)
        effective_contour = (
            "local_only"
            if (pdn_contour == "local_only" or room.get("default_pdn_contour") == "local_only")
            else "standard"
        )
        clean, redactions, contour, _ = sanitize_text_bundle(
            {
                "title": title.strip() or "Новая заявка",
                "description": description.strip() or title.strip(),
                "author_name": author_name.strip() or author_role,
                "deadline_note": str(deadline_note or "").strip(),
                "budget_note": str(budget_note or "").strip(),
            },
            pdn_contour=effective_contour,
        )
        paths = [str(p).strip() for p in (changed_paths or []) if str(p).strip()]
        agr_id = _new_agreement_id(room_id)
        now = int(time.time())
        with self._conn(write=True) as conn:
            conn.execute(
                """
                INSERT INTO agreements (
                    id, room_id, title, description, author_role, author_name, stage, round_no,
                    preview_branch, preview_url, diff_summary, changed_paths_json,
                    tests_passed, sec_passed, whitelist_safe, pdn_contour, negotiation_note,
                    design_accepted_by, release_note, deadline_note, budget_note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'proposal', 1, '', '', ?, ?, 0, 0, 0, ?, '', '', '', ?, ?, ?, ?)
                """,
                (
                    agr_id,
                    room_id,
                    clean["title"],
                    clean["description"],
                    author_role,
                    clean["author_name"],
                    "Заявка создана и ожидает технической проверки.",
                    json.dumps(paths),
                    contour,
                    clean["deadline_note"],
                    clean["budget_note"],
                    now,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO messages (room_id, agreement_id, author_role, author_name, kind, body, pdn_contour, round_no, redactions_json, created_at)
                VALUES (?, ?, ?, ?, 'proposal', ?, ?, 1, ?, ?)
                """,
                (
                    room_id,
                    agr_id,
                    author_role,
                    clean["author_name"],
                    clean["description"],
                    contour,
                    json.dumps(redactions),
                    now,
                ),
            )
            if touch_desktop:
                conn.execute(
                    """
                    INSERT INTO actor_activity (room_id, actor_id, role, last_seen_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(room_id, actor_id) DO UPDATE SET last_seen_at = excluded.last_seen_at
                    """,
                    (room_id, "natalya_desktop_claude", author_role, now),
                )
            conn.execute(
                "INSERT INTO audit_log (room_id, actor_role, actor_name, action, detail, created_at) VALUES (?, ?, ?, 'create_proposal', ?, ?)",
                (room_id, author_role, clean["author_name"], agr_id, now),
            )
            row = conn.execute("SELECT * FROM agreements WHERE id = ?", (agr_id,)).fetchone()
            res = self._serialize_agreement(row, author_role)
            res["dlp_redactions"] = redactions
            return res

    def append_message(
        self,
        *,
        room_id: str,
        agreement_id: str | None,
        author_role: str,
        author_name: str,
        kind: str,
        body: str,
        pdn_contour: str = "standard",
        round_no: int = 0,
        touch_desktop: bool = False,
        allowed_rooms: tuple[str, ...] | list[str] | None = None,
    ) -> dict[str, Any]:
        room = (
            self.get_room(room_id)
            if author_role == "system"
            else self._check_room_access(room_id, author_role, allowed_rooms=allowed_rooms)
        )
        effective_contour = (
            "local_only"
            if (pdn_contour == "local_only" or room.get("default_pdn_contour") == "local_only")
            else "standard"
        )
        clean, redactions, contour, _ = sanitize_text_bundle(
            {"body": body, "author_name": author_name or author_role},
            pdn_contour=effective_contour,
        )
        now = int(time.time())
        with self._conn(write=True) as conn:
            cur = conn.execute(
                """
                INSERT INTO messages (room_id, agreement_id, author_role, author_name, kind, body, pdn_contour, round_no, redactions_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    room_id,
                    agreement_id,
                    author_role,
                    clean["author_name"],
                    kind,
                    clean["body"],
                    contour,
                    int(round_no),
                    json.dumps(redactions),
                    now,
                ),
            )
            msg_id = cur.lastrowid
            if agreement_id:
                conn.execute(
                    "UPDATE agreements SET updated_at = ?, pdn_contour = CASE WHEN ? = 'local_only' THEN 'local_only' ELSE pdn_contour END WHERE id = ? AND room_id = ?",
                    (now, contour, agreement_id, room_id),
                )
            if touch_desktop:
                conn.execute(
                    """
                    INSERT INTO actor_activity (room_id, actor_id, role, last_seen_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(room_id, actor_id) DO UPDATE SET last_seen_at = excluded.last_seen_at
                    """,
                    (room_id, "natalya_desktop_claude", author_role, now),
                )
        return {
            "id": msg_id,
            "room_id": room_id,
            "agreement_id": agreement_id,
            "author_role": author_role,
            "author_name": clean["author_name"],
            "kind": kind,
            "body": clean["body"],
            "pdn_contour": contour,
            "redactions": redactions,
            "round_no": int(round_no),
            "created_at": now,
        }

    def update_agreement_fields(
        self,
        *,
        room_id: str,
        agreement_id: str,
        actor_role: str,
        stage: str | None = None,
        round_no: int | None = None,
        preview_branch: str | None = None,
        preview_url: str | None = None,
        diff_summary: str | None = None,
        changed_paths: list[str] | None = None,
        tests_passed: bool | None = None,
        sec_passed: bool | None = None,
        whitelist_safe: bool | None = None,
        negotiation_note: str | None = None,
        design_accepted_by: str | None = None,
        release_note: str | None = None,
        deadline_note: str | None = None,
        budget_note: str | None = None,
        allowed_rooms: tuple[str, ...] | list[str] | None = None,
    ) -> dict[str, Any]:
        self._check_room_access(room_id, actor_role, allowed_rooms=allowed_rooms)
        if stage is not None and stage not in VALID_STAGES:
            raise ValueError(f"Invalid stage: {stage}")
        raw_texts: dict[str, str] = {}
        if diff_summary is not None:
            raw_texts["diff_summary"] = diff_summary
        if negotiation_note is not None:
            raw_texts["negotiation_note"] = negotiation_note
        if design_accepted_by is not None:
            raw_texts["design_accepted_by"] = design_accepted_by
        if release_note is not None:
            raw_texts["release_note"] = release_note
        if deadline_note is not None:
            raw_texts["deadline_note"] = deadline_note
        if budget_note is not None:
            raw_texts["budget_note"] = budget_note
        clean, _, _, _ = sanitize_text_bundle(raw_texts)

        now = int(time.time())
        with self._conn(write=True) as conn:
            cur_row = conn.execute(
                "SELECT * FROM agreements WHERE id = ? AND room_id = ?",
                (agreement_id, room_id),
            ).fetchone()
            if not cur_row:
                raise KeyError(f"Agreement {agreement_id} not found in {room_id}")

            sets: list[str] = ["updated_at = ?"]
            vals: list[Any] = [now]
            if stage is not None:
                sets.append("stage = ?")
                vals.append(stage)
            if round_no is not None:
                sets.append("round_no = ?")
                vals.append(int(round_no))
            if preview_branch is not None:
                sets.append("preview_branch = ?")
                vals.append(preview_branch)
            if preview_url is not None:
                sets.append("preview_url = ?")
                vals.append(preview_url)
            if "diff_summary" in clean:
                sets.append("diff_summary = ?")
                vals.append(clean["diff_summary"])
            if changed_paths is not None:
                sets.append("changed_paths_json = ?")
                vals.append(json.dumps([str(p).strip() for p in changed_paths if str(p).strip()]))
            if tests_passed is not None:
                sets.append("tests_passed = ?")
                vals.append(1 if tests_passed else 0)
            if sec_passed is not None:
                sets.append("sec_passed = ?")
                vals.append(1 if sec_passed else 0)
            if whitelist_safe is not None:
                sets.append("whitelist_safe = ?")
                vals.append(1 if whitelist_safe else 0)
            if "negotiation_note" in clean:
                sets.append("negotiation_note = ?")
                vals.append(clean["negotiation_note"])
            if "design_accepted_by" in clean:
                sets.append("design_accepted_by = ?")
                vals.append(clean["design_accepted_by"])
            if "release_note" in clean:
                sets.append("release_note = ?")
                vals.append(clean["release_note"])
            if "deadline_note" in clean:
                sets.append("deadline_note = ?")
                vals.append(clean["deadline_note"])
            if "budget_note" in clean:
                sets.append("budget_note = ?")
                vals.append(clean["budget_note"])

            vals.extend([agreement_id, room_id])
            conn.execute(
                f"UPDATE agreements SET {', '.join(sets)} WHERE id = ? AND room_id = ?",
                tuple(vals),
            )
            row = conn.execute(
                "SELECT * FROM agreements WHERE id = ? AND room_id = ?",
                (agreement_id, room_id),
            ).fetchone()
            return self._serialize_agreement(row, actor_role)

    def get_agreement_raw(self, room_id: str, agreement_id: str) -> dict[str, Any]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM agreements WHERE id = ? AND room_id = ?",
                (agreement_id, room_id),
            ).fetchone()
            if not row:
                raise KeyError(f"Agreement {agreement_id} not found in {room_id}")
            return self._serialize_agreement(row, "tech_sec_ops")

    def set_release_policy(self, room_id: str, policy: str, actor_role: str) -> dict[str, Any]:
        if actor_role != "tech_sec_ops":
            raise PermissionError("only owner role can change release policy")
        room = self.get_room(room_id)
        if room["kind"] != "shared":
            raise ValueError(f"Release policy applies only to shared rooms: {room_id}")
        if policy not in VALID_POLICIES:
            raise ValueError(f"Invalid policy: {policy}")
        now = int(time.time())
        with self._conn(write=True) as conn:
            conn.execute("UPDATE rooms SET release_policy = ?, updated_at = ? WHERE id = ?", (policy, now, room_id))
            conn.execute(
                "INSERT INTO audit_log (room_id, actor_role, actor_name, action, detail, created_at) VALUES (?, ?, 'owner', 'set_release_policy', ?, ?)",
                (room_id, actor_role, policy, now),
            )
            row = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
            return self._serialize_room(row)

    def _require_hq_room(self, room_id: str, role: str, *, allowed_rooms: tuple[str, ...] | list[str] | None = None) -> dict[str, Any]:
        room = self._check_room_access(room_id, role, allowed_rooms=allowed_rooms)
        if room["kind"] not in ("owner_only", "team"):
            raise ValueError(f"Blackboard and file claims apply only to HQ/team rooms: {room_id}")
        return room

    def upsert_blackboard(
        self,
        *,
        room_id: str = "owner_hq",
        goal: str,
        decisions: list[str],
        handoff: str,
        updated_by: str,
        role: str,
        pdn_contour: str = "standard",
        allowed_rooms: tuple[str, ...] | list[str] | None = None,
    ) -> dict[str, Any]:
        self._require_hq_room(room_id, role, allowed_rooms=allowed_rooms)
        clean_fields, redactions, contour, _ = sanitize_text_bundle(
            {
                "goal": goal.strip(),
                "handoff": handoff.strip(),
                "updated_by": updated_by.strip() or "owner",
            },
            pdn_contour=pdn_contour,
        )
        clean_decisions: list[str] = []
        for idx, item in enumerate(decisions):
            c, dec_red, _, _ = sanitize_text_bundle({f"d{idx}": str(item).strip()}, pdn_contour=contour)
            for tag in dec_red:
                if tag not in redactions:
                    redactions.append(tag)
            if c[f"d{idx}"]:
                clean_decisions.append(c[f"d{idx}"])

        payload_check = json.dumps(
            {
                "goal": clean_fields["goal"],
                "decisions": clean_decisions,
                "handoff": clean_fields["handoff"],
            },
            ensure_ascii=False,
        ).encode("utf-8")
        if len(payload_check) > BLACKBOARD_MAX_BYTES:
            raise ValueError(
                f"Task Blackboard exceeds {BLACKBOARD_MAX_BYTES} bytes limit ({len(payload_check)} bytes)"
            )

        now = int(time.time())
        with self._conn(write=True) as conn:
            conn.execute(
                """
                INSERT INTO task_blackboard (room_id, goal, decisions_json, handoff, updated_by, pdn_contour, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(room_id) DO UPDATE SET
                    goal = excluded.goal,
                    decisions_json = excluded.decisions_json,
                    handoff = excluded.handoff,
                    updated_by = excluded.updated_by,
                    pdn_contour = excluded.pdn_contour,
                    updated_at = excluded.updated_at
                """,
                (
                    room_id,
                    clean_fields["goal"],
                    json.dumps(clean_decisions, ensure_ascii=False),
                    clean_fields["handoff"],
                    clean_fields["updated_by"],
                    contour,
                    now,
                ),
            )
        return {
            "room_id": room_id,
            "goal": clean_fields["goal"],
            "decisions": clean_decisions,
            "handoff": clean_fields["handoff"],
            "updated_by": clean_fields["updated_by"],
            "pdn_contour": contour,
            "size_bytes": len(payload_check),
            "redactions": redactions,
            "updated_at": now,
        }

    def claim_file(
        self,
        *,
        file_path: str,
        agent_name: str,
        reason: str = "",
        ttl_sec: int = DEFAULT_CLAIM_TTL_SEC,
        room_id: str = "owner_hq",
        role: str = "tech_sec_ops",
        allowed_rooms: tuple[str, ...] | list[str] | None = None,
    ) -> dict[str, Any]:
        self._require_hq_room(room_id, role, allowed_rooms=allowed_rooms)
        norm = normalize_claim_path(file_path)
        if not norm:
            raise ValueError("file_path is required")
        agent = agent_name.strip()
        if not agent:
            raise ValueError("agent_name is required")
        ttl = max(30, min(int(ttl_sec or DEFAULT_CLAIM_TTL_SEC), MAX_CLAIM_TTL_SEC))
        clean, _, _, _ = sanitize_text_bundle({"reason": reason.strip() or "editing"})
        now = int(time.time())
        exp = now + ttl
        with self._conn(write=True) as conn:
            conn.execute("DELETE FROM file_claims WHERE expires_at <= ?", (now,))
            rows = conn.execute(
                "SELECT * FROM file_claims WHERE room_id = ?",
                (room_id,),
            ).fetchall()
            for existing in rows:
                cn = existing["norm_path"]
                matched = (cn == norm) or norm.endswith("/" + cn) or cn.endswith("/" + norm)
                if matched and existing["agent_name"].lower() != agent.lower():
                    rem = max(1, int(existing["expires_at"]) - now)
                    return {
                        "ok": False,
                        "status": "conflict",
                        "locked": True,
                        "room_id": room_id,
                        "norm_path": cn,
                        "holder": existing["agent_name"],
                        "reason": existing["reason"],
                        "remaining_sec": rem,
                    }
            conn.execute(
                """
                INSERT INTO file_claims (room_id, norm_path, raw_path, agent_name, reason, claimed_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(room_id, norm_path) DO UPDATE SET
                    raw_path = excluded.raw_path,
                    agent_name = excluded.agent_name,
                    reason = excluded.reason,
                    claimed_at = excluded.claimed_at,
                    expires_at = excluded.expires_at
                """,
                (room_id, norm, file_path.strip(), agent, clean["reason"], now, exp),
            )
        return {
            "ok": True,
            "status": "claimed",
            "locked": False,
            "room_id": room_id,
            "norm_path": norm,
            "raw_path": file_path.strip(),
            "agent_name": agent,
            "reason": clean["reason"],
            "ttl_sec": ttl,
            "expires_at": exp,
        }

    def release_file(
        self,
        *,
        file_path: str,
        agent_name: str,
        room_id: str = "owner_hq",
        role: str = "tech_sec_ops",
        force: bool = False,
        allowed_rooms: tuple[str, ...] | list[str] | None = None,
    ) -> dict[str, Any]:
        self._require_hq_room(room_id, role, allowed_rooms=allowed_rooms)
        norm = normalize_claim_path(file_path)
        if not norm:
            raise ValueError("file_path is required")
        now = int(time.time())
        with self._conn(write=True) as conn:
            conn.execute("DELETE FROM file_claims WHERE expires_at <= ?", (now,))
            existing = conn.execute(
                "SELECT * FROM file_claims WHERE room_id = ? AND norm_path = ?",
                (room_id, norm),
            ).fetchone()
            if not existing:
                return {"ok": True, "status": "not_claimed", "room_id": room_id, "norm_path": norm}
            if not force and agent_name.strip() and existing["agent_name"].lower() != agent_name.strip().lower():
                return {
                    "ok": False,
                    "status": "conflict",
                    "room_id": room_id,
                    "norm_path": norm,
                    "holder": existing["agent_name"],
                }
            conn.execute("DELETE FROM file_claims WHERE id = ?", (existing["id"],))
        return {"ok": True, "status": "released", "room_id": room_id, "norm_path": norm}

    def check_file_claim(
        self,
        file_path: str,
        *,
        requester_agent: str = "",
        room_id: str = "owner_hq",
    ) -> dict[str, Any]:
        norm = normalize_claim_path(file_path)
        if not norm:
            return {"ok": True, "locked": False, "room_id": room_id, "norm_path": ""}
        now = int(time.time())
        req = requester_agent.strip().lower()
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM file_claims WHERE room_id = ? AND expires_at > ?",
                (room_id, now),
            ).fetchall()
            for r in rows:
                cn = r["norm_path"]
                # Совпадение точное или по относительному суффиксу пути (например C:/.../app/x.py == app/x.py)
                matched = (cn == norm) or norm.endswith("/" + cn) or cn.endswith("/" + norm)
                if matched:
                    if req and r["agent_name"].lower() == req:
                        return {
                            "ok": True,
                            "locked": False,
                            "owned_by_self": True,
                            "room_id": room_id,
                            "norm_path": cn,
                            "holder": r["agent_name"],
                            "remaining_sec": max(1, int(r["expires_at"]) - now),
                        }
                    return {
                        "ok": True,
                        "locked": True,
                        "room_id": room_id,
                        "norm_path": cn,
                        "holder": r["agent_name"],
                        "reason": r["reason"],
                        "remaining_sec": max(1, int(r["expires_at"]) - now),
                    }
        return {"ok": True, "locked": False, "room_id": room_id, "norm_path": norm}

    def touch_actor(self, room_id: str, actor_id: str, role: str, *, timestamp: int | None = None) -> None:
        ts = int(timestamp if timestamp is not None else time.time())
        with self._conn(write=True) as conn:
            conn.execute(
                """
                INSERT INTO actor_activity (room_id, actor_id, role, last_seen_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(room_id, actor_id) DO UPDATE SET
                    role = excluded.role,
                    last_seen_at = excluded.last_seen_at
                """,
                (room_id, actor_id, role, ts),
            )

    def was_desktop_claude_recently_active(
        self,
        room_id: str,
        window_sec: int = 300,
        *,
        now_ts: int | None = None,
    ) -> bool:
        now = int(now_ts if now_ts is not None else time.time())
        cutoff = now - int(window_sec)
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT MAX(last_seen_at) AS last_ts
                FROM actor_activity
                WHERE room_id = ?
                  AND (actor_id = 'natalya_desktop_claude' OR role IN ('product_design_data', 'client_approver'))
                """,
                (room_id,),
            ).fetchone()
            return bool(row and row["last_ts"] is not None and int(row["last_ts"]) >= cutoff)

    def add_audit(self, *, room_id: str, actor_role: str, actor_name: str, action: str, detail: str = "") -> None:
        clean, _, _, _ = sanitize_text_bundle({"detail": detail})
        with self._conn(write=True) as conn:
            conn.execute(
                "INSERT INTO audit_log (room_id, actor_role, actor_name, action, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (room_id, actor_role, actor_name, action, clean["detail"], int(time.time())),
            )

    def upsert_push_subscription(
        self,
        *,
        endpoint: str,
        username: str,
        p256dh: str,
        auth: str,
        user_agent: str = "",
        label: str = "",
    ) -> dict[str, Any]:
        ep = str(endpoint or "").strip()
        p256 = str(p256dh or "").strip()
        au = str(auth or "").strip()
        if not ep or not p256 or not au:
            raise ValueError("missing_push_subscription_fields")
        now = int(time.time())
        ua = str(user_agent or "")[:240]
        lbl = str(label or "")[:80]
        with self._conn(write=True) as conn:
            conn.execute(
                """
                INSERT INTO push_subscriptions (endpoint, username, p256dh, auth, user_agent, label, created_at, last_ok_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(endpoint) DO UPDATE SET
                    username = excluded.username,
                    p256dh = excluded.p256dh,
                    auth = excluded.auth,
                    user_agent = excluded.user_agent,
                    label = CASE WHEN excluded.label != '' THEN excluded.label ELSE push_subscriptions.label END,
                    last_ok_at = excluded.last_ok_at
                """,
                (ep, str(username), p256, au, ua, lbl, now, now),
            )
            cnt = conn.execute("SELECT COUNT(*) FROM push_subscriptions WHERE username = ?", (str(username),)).fetchone()[0]
        return {"ok": True, "count": int(cnt)}

    def list_push_subscriptions(self, username: str | None = None) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if username:
                rows = conn.execute(
                    "SELECT * FROM push_subscriptions WHERE username = ? ORDER BY created_at DESC",
                    (str(username),),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM push_subscriptions ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def delete_push_subscription(self, endpoint: str) -> bool:
        with self._conn(write=True) as conn:
            cur = conn.execute("DELETE FROM push_subscriptions WHERE endpoint = ?", (str(endpoint or "").strip(),))
            return cur.rowcount > 0

    def create_one_time_token(
        self,
        *,
        username: str = "owner",
        role: str = "tech_sec_ops",
        ttl_sec: int = 900,
        now_ts: int | None = None,
    ) -> dict[str, Any]:
        if role not in ROLES:
            raise ValueError("invalid_role")
        now = int(now_ts if now_ts is not None else time.time())
        exp = now + max(60, min(int(ttl_sec), 86400))
        raw_token = secrets.token_urlsafe(32)
        tok_hash = hashlib.sha256(raw_token.encode("ascii")).hexdigest()
        with self._conn(write=True) as conn:
            conn.execute("DELETE FROM one_time_login_tokens WHERE expires_at <= ? OR used_at > 0", (now - 3600,))
            conn.execute(
                """
                INSERT INTO one_time_login_tokens (token_hash, username, role, expires_at, used_at, created_at)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (tok_hash, str(username), role, exp, now),
            )
        return {"token": raw_token, "expires_at": exp}

    def consume_one_time_token(self, raw_token: str, *, now_ts: int | None = None) -> dict[str, Any] | None:
        tok = str(raw_token or "").strip()
        if len(tok) < 20 or len(tok) > 128:
            return None
        now = int(now_ts if now_ts is not None else time.time())
        tok_hash = hashlib.sha256(tok.encode("ascii")).hexdigest()
        with self._conn(write=True) as conn:
            row = conn.execute(
                "SELECT username, role, expires_at, used_at FROM one_time_login_tokens WHERE token_hash = ?",
                (tok_hash,),
            ).fetchone()
            if not row:
                return None
            if int(row["used_at"] or 0) > 0 or int(row["expires_at"] or 0) <= now:
                return None
            changed = conn.execute(
                "UPDATE one_time_login_tokens SET used_at = ? WHERE token_hash = ? AND used_at = 0 AND expires_at > ?",
                (now, tok_hash, now),
            ).rowcount
            if changed != 1:
                return None
            return {"username": str(row["username"]), "role": str(row["role"])}

    def add_autopilot_event(
        self,
        *,
        source: str,
        title: str,
        detail: str = "",
        room_id: str = "",
    ) -> dict[str, Any]:
        clean, _, _, _ = sanitize_text_bundle({"title": title[:240], "detail": detail[:600]})
        now = int(time.time())
        with self._conn(write=True) as conn:
            cur = conn.execute(
                "INSERT INTO autopilot_log (source, room_id, title, detail, created_at) VALUES (?, ?, ?, ?, ?)",
                (str(source)[:40], str(room_id)[:48], clean["title"], clean["detail"], now),
            )
            row_id = int(cur.lastrowid or 0)
            conn.execute("DELETE FROM autopilot_log WHERE id <= ?", (max(0, row_id - 200),))
        return {"id": row_id, "source": source, "room_id": room_id, "title": clean["title"], "detail": clean["detail"], "created_at": now}

    def list_autopilot_events(self, limit: int = 30) -> list[dict[str, Any]]:
        lim = max(1, min(int(limit), 100))
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM autopilot_log ORDER BY id DESC LIMIT ?", (lim,)).fetchall()
        return [dict(r) for r in rows]
