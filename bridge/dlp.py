"""Двойной DLP-фильтр для секретов и персональных данных РФ (152-ФЗ).

Выполняется на входе координационного ядра ДО записи в SQLite и выдачи облачным ИИ.
"""
from __future__ import annotations

import re
from typing import Any

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "secret_pem",
        re.compile(r"-----BEGIN [A-Z0-9 ]+PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]+PRIVATE KEY-----"),
    ),
    ("secret_openai", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{16,}\b")),
    ("secret_ghp", re.compile(r"\bghp_[A-Za-z0-9]{20,}\b")),
    ("secret_agw", re.compile(r"\bagw_[A-Za-z0-9_-]{16,}\b")),
    ("secret_bearer", re.compile(r"\bBearer\s+[A-Za-z0-9._\-+/=]{16,}\b")),
    (
        "secret_kv",
        re.compile(r"\b(?:API_KEY|ACCESS_TOKEN|AUTH_TOKEN|TOKEN|PASSWORD|SECRET)\s*[:=]\s*['\"]?\S{6,}['\"]?", re.I),
    ),
)

_PDN_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "phone",
        "[REDACTED_PHONE]",
        re.compile(r"(?<!\w)(?:\+7|8)[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}(?!\w)"),
    ),
    (
        "email",
        "[REDACTED_EMAIL]",
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "snils",
        "[REDACTED_DOC]",
        re.compile(r"\b\d{3}-\d{3}-\d{3}[\s-]\d{2}\b"),
    ),
    (
        "passport_rf",
        "[REDACTED_DOC]",
        re.compile(r"\b\d{2}\s?\d{2}\s+\d{6}\b"),
    ),
    (
        "fio",
        "[REDACTED_FIO]",
        re.compile(r"\b[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?\s+[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+(?:ич|на|вна|чна)\b"),
    ),
)


def scrub_secrets(text: str) -> tuple[str, list[str]]:
    """Вырезает токены, ключи и пароли из текста до сохранения в комнату."""
    if not text:
        return "", []
    cleaned = str(text)
    found: list[str] = []
    for tag, pattern in _SECRET_PATTERNS:
        if pattern.search(cleaned):
            cleaned = pattern.sub("[REDACTED_SECRET]", cleaned)
            found.append(tag)
    return cleaned, found


def enforce_pdn_dlp(text: str, pdn_contour: str = "standard") -> dict[str, Any]:
    """Прогоняет очистку секретов и маскирование ПДн РФ (телефоны, почта, документы, ФИО)."""
    contour = "local_only" if str(pdn_contour or "").strip() == "local_only" else "standard"
    cleaned, secret_hits = scrub_secrets(text)
    redactions: list[str] = ["secret"] if secret_hits else []
    had_pdn = False

    for tag, placeholder, pattern in _PDN_PATTERNS:
        if pattern.search(cleaned):
            cleaned = pattern.sub(placeholder, cleaned)
            had_pdn = True
            label = "doc" if tag in ("snils", "passport_rf") else tag
            if label not in redactions:
                redactions.append(label)

    return {
        "clean_text": cleaned,
        "redactions": redactions,
        "pdn_contour": contour,
        "had_pdn": had_pdn,
    }


def sanitize_text_bundle(fields: dict[str, str], pdn_contour: str = "standard") -> tuple[dict[str, str], list[str], str, bool]:
    """Очищает словарь текстовых полей и агрегирует сработавшие правила DLP."""
    clean_fields: dict[str, str] = {}
    all_redactions: list[str] = []
    contour = "local_only" if str(pdn_contour or "").strip() == "local_only" else "standard"
    any_pdn = False

    for key, val in fields.items():
        res = enforce_pdn_dlp(str(val or ""), pdn_contour=contour)
        clean_fields[key] = res["clean_text"]
        any_pdn = any_pdn or bool(res["had_pdn"])
        for tag in res["redactions"]:
            if tag not in all_redactions:
                all_redactions.append(tag)

    return clean_fields, all_redactions, contour, any_pdn
