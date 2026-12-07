"""CLI-онбординг новых проектных комнат, пользователей и изолированных контуров «Альфа · Мост ИИ»."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
import sys
from pathlib import Path
from typing import Any

from bridge.auth import PBKDF2_ITERATIONS, ROOM_ID_RE, hash_password_pbkdf2, hash_token_sha256
from bridge.store import BridgeStore

ONBOARD_ROLES = ("client_approver", "product_design_data", "alfa_engineer")
FORBIDDEN_TECH_RE = re.compile(
    r"\b(app-node|app-node|app-node|app-node|app-node|app-node|SSH|SQLite|JSON-RPC|PBKDF2|owner_hq|team_hq)\b|\.py\b|wip/",
    re.IGNORECASE,
)
FORBIDDEN_TEAM_RE = re.compile(
    r"\b(app-node|app-node|app-node|app-node|app-node|app-node|SSH|SQLite|JSON-RPC|PBKDF2|owner_hq)\b|\.py\b|wip/",
    re.IGNORECASE,
)


def parse_notify_peers(raw: str | None) -> tuple[list[int], list[str]]:
    """Разбирает Telegram peer IDs из JSON-списка или CSV (поддерживает peer_id:label)."""
    if not raw or not raw.strip():
        return [], []
    text = raw.strip()
    peer_ids: list[int] = []
    labels: list[str] = []
    if text.startswith("["):
        items = json.loads(text)
        if not isinstance(items, list):
            raise ValueError("notify_peers JSON must be a list")
        raw_items = [str(x) for x in items]
    else:
        raw_items = [part.strip() for part in text.split(",") if part.strip()]

    for item in raw_items:
        pid_part, _, label_part = item.partition(":")
        pid = int(pid_part.strip())
        if pid <= 0:
            raise ValueError(f"Invalid peer ID: {pid}")
        if pid not in peer_ids:
            peer_ids.append(pid)
        labels.append(f"{pid}:{label_part.strip()}" if label_part.strip() else str(pid))
    return peer_ids, labels


def lookup_registry_client(registry_db: str | Path, query: str) -> list[dict[str, Any]]:
    """Выполняет read-only поиск клиента/проекта в registry.sqlite3."""
    p = Path(registry_db)
    if not p.is_file():
        return []
    q = query.strip().lower()
    if not q:
        return []
    uri = f"{p.resolve().as_uri()}?mode=ro"
    matches: list[dict[str, Any]] = []
    conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    try:
        conn.row_factory = sqlite3.Row
        pattern = f"%{q}%"
        for table in ("entities", "workspaces"):
            try:
                rows = conn.execute(
                    f"""
                    SELECT kind, name, relative_path, goal, status
                    FROM {table}
                    WHERE lower(name) LIKE ? OR lower(normalized_name) LIKE ? OR lower(relative_path) LIKE ?
                    ORDER BY id LIMIT 10
                    """,
                    (pattern, pattern, pattern),
                ).fetchall()
            except sqlite3.OperationalError:
                continue
            for r in rows:
                matches.append(
                    {
                        "source": table,
                        "kind": str(r["kind"] or ""),
                        "name": str(r["name"] or ""),
                        "relative_path": str(r["relative_path"] or ""),
                        "status": str(r["status"] or ""),
                    }
                )
    finally:
        conn.close()
    return matches


def build_isolated_agents_md(
    *,
    slug: str,
    title: str,
    role: str,
    contour: str,
) -> str:
    """Генерирует изолированный AGENTS.md без упоминания внутренних узлов и закрытых комнат."""
    if role == "alfa_engineer":
        md = (
            f"# Инструкция команды Альфа — проект «{title}» (`{slug}`)\n\n"
            f"- Ваша роль: `{role}` (разработка, предпросмотры и автотесты).\n"
            f"- Командный штаб для табло и броней участков: комната `team_hq`.\n"
            f"- Проектная комната согласования: `{slug}` (режим защиты данных: `{contour}`).\n"
            "- Допустимые переходы: перевод в техпроверку и фиксация готовности предпросмотра после тестов.\n"
            "- Финальный выпуск в работу и политику безопасности подтверждает владелец.\n"
        )
        if FORBIDDEN_TEAM_RE.search(md):
            raise ValueError("Generated team AGENTS.md contains forbidden internal markers")
        return md

    if role == "client_approver":
        md = (
            f"# Кабинет согласования — «{title}»\n\n"
            f"- Ваша выделенная комната проекта: `{slug}`.\n"
            "- В веб-кабинете в режиме руководителя доступны текущий статус, сроки, условия и подтверждение предпросмотра в 1 клик.\n"
            "- Утверждение дизайна, сроков и условий выполняется человеком в веб-интерфейсе.\n"
            "- Персональные данные и документы обрабатываются в защищённом контуре.\n"
        )
    else:
        md = (
            f"# Инструкция партнёрского контура — «{title}»\n\n"
            f"- Ваша проектная комната: `{slug}` (контур данных: `{contour}`).\n"
            "- ИИ-помощник может читать состояние комнаты, предлагать идеи и вести уточнения в диалоге.\n"
            "- Финальное подтверждение дизайна, сроков, условий, автовыпуска и бюджета выполняет только человек в веб-кабинете.\n"
        )

    if FORBIDDEN_TECH_RE.search(md):
        raise ValueError("Generated client/partner AGENTS.md contains forbidden internal markers")
    return md


def run_onboard(args: argparse.Namespace) -> dict[str, Any]:
    """Создаёт комнату (если не dry-run) и подготавливает артефакты доступа без вывода секретов."""
    slug = str(args.slug or "").strip().lower()
    if not ROOM_ID_RE.match(slug) or slug == "owner_hq":
        raise ValueError(f"Invalid or reserved room slug: {slug!r}")
    kind = str(args.kind or "shared").strip()
    if kind not in ("shared", "team"):
        raise ValueError("kind must be 'shared' or 'team'")
    if kind == "shared" and slug == "team_hq":
        raise ValueError("team_hq must use kind='team'")

    role = str(args.role or "client_approver").strip()
    if role not in ONBOARD_ROLES:
        raise ValueError(f"Unsupported onboard role: {role!r}")

    title = str(args.title or "").strip()
    if not title:
        raise ValueError("title is required")

    contour = str(args.contour or ("local_only" if role == "client_approver" else "standard")).strip()
    if contour not in ("standard", "local_only"):
        raise ValueError("contour must be 'standard' or 'local_only'")

    description = str(args.description or f"Согласование и приёмка проекта «{title}»").strip()
    username = str(args.username or slug).strip().lower()
    if not username or not ROOM_ID_RE.match(username.replace(".", "-")):
        raise ValueError(f"Invalid username: {username!r}")
    display_name = str(args.display_name or title).strip()
    notify_peers, notify_labels = parse_notify_peers(args.notify_peers)

    allowed_rooms = ["team_hq", slug] if role == "alfa_engineer" else [slug]

    registry_matches: list[dict[str, Any]] = []
    if args.registry_db:
        query_term = str(args.client_query or title or slug)
        registry_matches = lookup_registry_client(args.registry_db, query_term)

    room_record: dict[str, Any] | None = None
    if args.db_path and not args.dry_run:
        store = BridgeStore(args.db_path)
        room_record = store.upsert_room(
            room_id=slug,
            title=title,
            kind=kind,
            description=description,
            release_policy="manual",
            default_pdn_contour=contour,
            client_slug=slug,
            notify_peers=notify_peers,
            actor_role="tech_sec_ops",
        )

    raw_password = secrets.token_urlsafe(18)
    password_hash = hash_password_pbkdf2(raw_password, iterations=PBKDF2_ITERATIONS)
    users_entry = {
        username: {
            "password_hash": password_hash,
            "role": role,
            "display_name": display_name,
            "allowed_rooms": allowed_rooms,
        }
    }

    with_mcp = bool(args.with_mcp_token)
    raw_token = f"albridge_{slug}_{secrets.token_urlsafe(24)}" if with_mcp else ""
    token_entry: dict[str, Any] | None = None
    if with_mcp:
        token_entry = {
            "token_id": f"{slug}_{role}",
            "sha256": hash_token_sha256(raw_token),
            "actor_id": username,
            "role": role,
            "allowed_rooms": allowed_rooms,
            "enabled": True,
        }

    agents_md = build_isolated_agents_md(
        slug=slug,
        title=title,
        role=role,
        contour=contour,
    )

    written_files: list[str] = []
    if args.output_dir and not args.dry_run:
        out_dir = Path(args.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        users_path = out_dir / "users_entry.json"
        users_path.write_text(json.dumps(users_entry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written_files.append(str(users_path))

        if token_entry is not None:
            tok_path = out_dir / "token_entry.json"
            tok_path.write_text(json.dumps(token_entry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            written_files.append(str(tok_path))

        agents_path = out_dir / "AGENTS.md"
        agents_path.write_text(agents_md, encoding="utf-8")
        written_files.append(str(agents_path))

        web_url = (
            "https://app.example.com/?view=executive"
            if role == "client_approver"
            else "https://app.example.com/"
        )
        creds_lines = [
            f"Проект: {title} ({slug})",
            f"Роль: {role}",
            f"URL: {web_url}",
            f"Логин: {username}",
            f"Пароль: {raw_password}",
        ]
        if with_mcp:
            creds_lines.append(f"MCP Bearer Token: {raw_token}")
        creds_path = out_dir / "credentials.txt"
        creds_path.write_text("\n".join(creds_lines) + "\n", encoding="utf-8")
        try:
            os.chmod(creds_path, 0o600)
        except OSError:
            pass
        written_files.append(str(creds_path))

    return {
        "ok": True,
        "dry_run": bool(args.dry_run),
        "room": {
            "id": slug,
            "title": title,
            "kind": kind,
            "default_pdn_contour": contour,
            "notify_peers": notify_peers,
            "notify_labels": notify_labels,
            "persisted": room_record is not None,
        },
        "user": {
            "username": username,
            "display_name": display_name,
            "role": role,
            "allowed_rooms": allowed_rooms,
            "password_preview": "***",
        },
        "mcp_token": {
            "enabled": with_mcp,
            "token_id": token_entry["token_id"] if token_entry else None,
            "token_preview": "***" if with_mcp else None,
        },
        "registry_matches": registry_matches,
        "written_files": written_files,
    }


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Онбординг комнаты и учётных данных «Альфа · Мост ИИ».")
    ap.add_argument("--slug", required=True, help="Идентификатор комнаты (латиница/цифры/дефис/подчёркивание)")
    ap.add_argument("--title", required=True, help="Отображаемое название комнаты/проекта")
    ap.add_argument("--kind", choices=("shared", "team"), default="shared", help="Тип комнаты")
    ap.add_argument("--description", default="", help="Описание комнаты")
    ap.add_argument("--client-query", default="", help="Строка поиска в registry.sqlite3")
    ap.add_argument("--registry-db", default="", help="Путь к registry.sqlite3 (read-only)")
    ap.add_argument("--username", default="", help="Логин веб-пользователя (по умолчанию slug)")
    ap.add_argument("--display-name", default="", help="Отображаемое имя пользователя")
    ap.add_argument("--role", choices=ONBOARD_ROLES, default="client_approver", help="Роль пользователя")
    ap.add_argument("--contour", choices=("standard", "local_only"), default="", help="Контур защиты ПДн")
    ap.add_argument("--notify-peers", default="", help="Telegram peer_id через запятую или JSON-массив")
    ap.add_argument("--with-mcp-token", action="store_true", help="Сгенерировать MCP bearer token")
    ap.add_argument("--db-path", default="", help="Путь к bridge.sqlite3 для создания комнаты")
    ap.add_argument("--output-dir", default="", help="Каталог для users_entry.json, AGENTS.md и credentials.txt")
    ap.add_argument("--dry-run", action="store_true", help="Проверить и показать план без записи на диск и в БД")
    return ap


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    result = run_onboard(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
