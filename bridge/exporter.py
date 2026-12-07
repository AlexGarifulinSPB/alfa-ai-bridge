"""Раздельный экспорт итогов комнат в Markdown: публичный для проектов и полный для портфеля владельца."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _fmt_ts(ts: int) -> str:
    if not ts:
        return "-"
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def export_shared_markdown(snapshot: dict[str, Any]) -> str:
    """Формирует чистую проектную сводку для репозиториев partner_room-gk и partner_room-tasks без техзаметок владельца."""
    room = snapshot["room"]
    lines = [
        f"# Итоги координации комнаты «{room['title']}» (`{room['id']}`)",
        "",
        f"- Актуализировано: {_fmt_ts(room.get('updated_at', 0))}",
        "",
        "## Договорённости",
        "",
    ]
    for agr in snapshot.get("agreements") or []:
        lines.append(f"### {agr['title']} (`{agr['id']}`)")
        lines.append(f"- **Стадия:** `{agr['stage']}` (раунд {agr.get('round_no', 0)})")
        if agr.get("deadline_note"):
            lines.append(f"- **Срок:** {agr['deadline_note']}")
        if agr.get("budget_note"):
            lines.append(f"- **Условия / бюджет:** {agr['budget_note']}")
        if agr.get("negotiation_note"):
            lines.append(f"- **Комментарий:** {agr['negotiation_note']}")
        if agr.get("design_accepted_by"):
            lines.append(f"- **Приёмка дизайна:** {agr['design_accepted_by']}")
        if agr.get("release_note"):
            lines.append(f"- **Выпуск:** {agr['release_note']}")
        lines.append("")

    lines.extend(["## Последние реплики (после DLP)", ""])
    for m in snapshot.get("messages") or []:
        lines.append(f"- **[{m['author_name']}]** ({_fmt_ts(m.get('created_at', 0))}): {m['body']}")
    return "\n".join(lines).rstrip() + "\n"


def export_owner_markdown(snapshot: dict[str, Any]) -> str:
    """Формирует полный отчёт для приватного портфеля владельца (включая ветки, пути и Табло)."""
    room = snapshot["room"]
    lines = [
        f"# Владелец · Срез комнаты «{room['title']}» (`{room['id']}`)",
        "",
        f"- Политика выпуска: `{room.get('release_policy', 'manual')}`",
        f"- Актуализировано: {_fmt_ts(room.get('updated_at', 0))}",
        "",
    ]
    if snapshot.get("blackboard"):
        bb = snapshot["blackboard"]
        lines.extend(
            [
                "## Табло задачи (`Task Blackboard`)",
                f"- **Цель:** {bb['goal']}",
                "- **Решения:**",
            ]
        )
        for d in bb.get("decisions") or []:
            lines.append(f"  - {d}")
        lines.extend([f"- **Эстафета:** {bb['handoff']}", ""])

    if snapshot.get("file_claims") is not None:
        lines.append("## Активные блокировки файлов")
        claims = snapshot.get("file_claims") or []
        if not claims:
            lines.append("- Активных блокировок нет.")
        for c in claims:
            lines.append(
                f"- `{c['norm_path']}` — занят `{c['agent_name']}` (осталось {c.get('remaining_sec', 0)} с): {c['reason']}"
            )
        lines.append("")

    lines.append("## Карточки")
    for agr in snapshot.get("agreements") or []:
        lines.append(f"### {agr['title']} (`{agr['id']}`)")
        lines.append(f"- Стадия: `{agr['stage']}`, контур ПДн: `{agr.get('pdn_contour', 'standard')}`")
        if agr.get("deadline_note"):
            lines.append(f"- Срок: {agr['deadline_note']}")
        if agr.get("budget_note"):
            lines.append(f"- Условия / бюджет: {agr['budget_note']}")
        if agr.get("preview_branch"):
            lines.append(f"- Ветка превью: `{agr['preview_branch']}`")
        if agr.get("changed_paths"):
            lines.append(f"- Затронутые пути: {', '.join(f'`{p}`' for p in agr['changed_paths'])}")
        lines.append(f"- Проверки: автотесты={bool(agr.get('tests_passed'))}, AppSec={bool(agr.get('sec_passed'))}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
