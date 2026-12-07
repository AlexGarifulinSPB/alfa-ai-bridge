"""Единый центр решений в 1 тап, интеграция с Telegram-шлюзом, Личным помощником и рассылкой iOS Web Push."""
from __future__ import annotations

import hmac
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from bridge.auth import Principal
from bridge.mediator import MediatorEngine
from bridge.store import BridgeStore
from bridge.webpush import load_or_create_vapid_keys, send_webpush

CP_ID_IN_TEXT_RE = re.compile(r"\bcp_[0-9a-f]{8}\b")


def _get_router_credentials(
    router_url: str | None = None,
    router_token: str | None = None,
) -> tuple[str, str]:
    base = (router_url or os.environ.get("ALFA_ROUTER_INTERNAL_URL", "http://127.0.0.1:8090")).rstrip("/")
    if router_token:
        return base, router_token.strip()
    env_t = os.environ.get("ALFA_ROUTER_KEY", "").strip()
    if env_t:
        return base, env_t
    for cand in (
        Path("/etc/alfa-ai-bridge/alfa-router.token"),
        Path("/etc/alfa-ops-mcp/alfa-router.txt"),
        Path(r"/workspace/project"),
    ):
        if cand.is_file():
            raw = cand.read_text(encoding="utf-8", errors="replace")
            for ln in raw.splitlines():
                if ln.startswith("API_KEY="):
                    return base, ln.split("=", 1)[1].strip()
            if raw.strip() and "=" not in raw.strip():
                return base, raw.strip()
    return base, ""


def _router_request(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    *,
    router_url: str | None = None,
    router_token: str | None = None,
    timeout: float = 6.0,
) -> dict[str, Any]:
    base, tok = _get_router_credentials(router_url, router_token)
    if not tok:
        return {"ok": False, "error": "router_token_missing"}
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Authorization": f"Bearer {tok}", "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {"ok": True}
    except urllib.error.HTTPError as exc:
        try:
            err_raw = exc.read().decode("utf-8", errors="replace")
            parsed = json.loads(err_raw)
            if isinstance(parsed, dict):
                return {"ok": False, "status": exc.code, **parsed}
        except Exception:
            pass
        return {"ok": False, "status": exc.code, "error": f"http_{exc.code}"}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__}


def _cos_request(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    *,
    cos_url: str | None = None,
    timeout: float = 4.0,
) -> dict[str, Any]:
    base = (cos_url or os.environ.get("COS_INTERNAL_URL", "http://127.0.0.1:8788")).rstrip("/")
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {"ok": True}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__}


def verify_telegram_webapp_init_data_local(init_data: str, bot_token: str, owner_id: int = 1000000001, max_age_sec: int = 86400) -> dict[str, Any]:
    """Локальная криптографическая проверка Telegram.WebApp.initData (HMAC-SHA256 WebAppData)."""
    raw = str(init_data or "").strip()
    tok = str(bot_token or "").strip()
    if not raw or not tok:
        return {"ok": False, "error": "missing_init_data_or_token"}
    parsed = urllib.parse.parse_qsl(raw, keep_blank_values=True)
    kv = dict(parsed)
    provided_hash = kv.pop("hash", "")
    if not provided_hash:
        return {"ok": False, "error": "missing_hash"}
    auth_date = int(kv.get("auth_date") or 0)
    if auth_date <= 0 or abs(int(time.time()) - auth_date) > max_age_sec:
        return {"ok": False, "error": "expired_auth_date"}

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(kv.items()))
    secret_key = hmac.new(b"WebAppData", tok.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(provided_hash, expected_hash):
        return {"ok": False, "error": "invalid_signature"}

    try:
        user_obj = json.loads(kv.get("user") or "{}")
    except Exception:
        return {"ok": False, "error": "bad_user_json"}
    uid = int(user_obj.get("id") or 0)
    if uid != int(owner_id):
        return {"ok": False, "error": "not_owner"}
    return {"ok": True, "user_id": uid, "first_name": str(user_obj.get("first_name") or "Александр")}


def verify_telegram_webapp(
    init_data: str,
    *,
    router_url: str | None = None,
    router_token: str | None = None,
) -> dict[str, Any]:
    """Проверяет подпись Telegram Mini App без хранения токена бота на веб-узле (через app-node или env в тестах)."""
    env_bot = os.environ.get("BRIDGE_TG_BOT_TOKEN", "").strip()
    if env_bot:
        return verify_telegram_webapp_init_data_local(init_data, env_bot)
    return _router_request(
        "POST",
        "/api/ai/verify_webapp_init",
        {"init_data": str(init_data or "")},
        router_url=router_url,
        router_token=router_token,
        timeout=5.0,
    )


def _channel_human(ch: str) -> str:
    return {
        "tg_personal": "Личный Telegram",
        "tg_project": "Группа проекта в Telegram",
        "1c_connect": "1С:Коннект",
    }.get(ch, ch or "Сообщение")


def build_decisions_snapshot(
    store: BridgeStore,
    *,
    username: str = "owner",
    vapid_keys_path: str | Path | None = None,
    router_url: str | None = None,
    router_token: str | None = None,
    cos_url: str | None = None,
    skip_external: bool = False,
) -> dict[str, Any]:
    """Собирает единую очередь карточек решений в 1 тап и ленту автопилота."""
    pending_cards: list[dict[str, Any]] = []
    seen_cp_ids: set[str] = set()

    # 1. Клиентские отправки из alfa-router (cp_*)
    if not skip_external:
        r_props = _router_request("GET", "/api/ai/pending_proposals", router_url=router_url, router_token=router_token)
        for p in r_props.get("proposals") or []:
            if not isinstance(p, dict):
                continue
            pid = str(p.get("id") or "").strip()
            if not pid:
                continue
            seen_cp_ids.add(pid)
            target_lbl = str(p.get("target_label") or p.get("target") or "Клиент")
            proj = str(p.get("project") or "Клиент")
            ch_lbl = _channel_human(str(p.get("channel") or ""))
            txt = str(p.get("text") or "").strip()
            fname = str(p.get("filename") or "").strip()
            pending_cards.append(
                {
                    "id": f"cp:{pid}",
                    "kind": "client_proposal",
                    "raw_id": pid,
                    "badge": f"💬 {ch_lbl} · {proj}",
                    "project": proj,
                    "title": f"Отправить: {target_lbl}" + (f" (+ файл {fname})" if fname else ""),
                    "body": txt or f"Вложение: {fname}",
                    "edit_mode": "message_text" if txt else "none",
                    "initial_text": txt,
                    "preview_url": "",
                    "approve_label": "✅ Отправить в 1 тап",
                    "reject_label": "Отменить",
                    "created_at": int(p.get("created_ts") or time.time()),
                }
            )

    # 2. Боевые релизы и развилки 3-го раунда из «Моста ИИ»
    rooms = store.list_rooms_for_role("tech_sec_ops")
    recent_bridge_auto: list[dict[str, Any]] = []
    for r in rooms:
        rid = str(r["id"])
        if rid in ("owner_hq", "team_hq"):
            continue
        rtitle = str(r.get("title") or rid)
        snap = store.get_room_snapshot(rid, "tech_sec_ops")
        for agr in snap.get("agreements") or []:
            stg = str(agr.get("stage") or "")
            aid = str(agr.get("id") or "")
            prev_url = str(agr.get("preview_url") or "")
            if prev_url.startswith("#"):
                prev_url = f"/preview/{rid}/{aid}"
            if stg == "design_accepted":
                pending_cards.append(
                    {
                        "id": f"brg:{rid}:{aid}",
                        "kind": "bridge_release",
                        "room_id": rid,
                        "agreement_id": aid,
                        "badge": f"🚀 Боевой выпуск · {rtitle}",
                        "project": rtitle,
                        "title": str(agr.get("title") or aid),
                        "body": str(agr.get("negotiation_note") or agr.get("diff_summary") or "Дизайн принят второй стороной, автотесты и безопасность пройдены."),
                        "edit_mode": "note",
                        "initial_text": "",
                        "preview_url": prev_url,
                        "approve_label": "✅ Одобрить к выпуску",
                        "reject_label": "На доработку",
                        "created_at": int(agr.get("updated_at") or time.time()),
                    }
                )
            elif stg == "deadlock_escalated":
                pending_cards.append(
                    {
                        "id": f"brg:{rid}:{aid}",
                        "kind": "bridge_deadlock",
                        "room_id": rid,
                        "agreement_id": aid,
                        "badge": f"⚖️ Нужен выбор · {rtitle}",
                        "project": rtitle,
                        "title": str(agr.get("title") or aid),
                        "body": str(agr.get("negotiation_note") or "Стороны дошли до 3-го раунда — выберите направление."),
                        "edit_mode": "note",
                        "initial_text": "",
                        "preview_url": prev_url,
                        "approve_label": "✅ Одобрить к выпуску",
                        "reject_label": "Вернуть с указанием",
                        "created_at": int(agr.get("updated_at") or time.time()),
                    }
                )
            elif stg in ("preview_ready", "released"):
                recent_bridge_auto.append(
                    {
                        "title": f"{rtitle}: {agr.get('title')}",
                        "detail": (
                            "Выпущено в работу"
                            if stg == "released"
                            else "Собран стенд предпросмотра и пройдены проверки без твоего участия"
                        ),
                        "created_at": int(agr.get("updated_at") or 0),
                    }
                )

    # 3. Открытые вопросы сессий ИИ из Личного Помощника (без дублей cp_* и без вопроса про сам этот экран)
    if not skip_external:
        cos_snap = _cos_request("GET", "/api/state?contour=work", cos_url=cos_url)
        ai_items = ((cos_snap.get("ai_sessions") or {}).get("items") or []) if isinstance(cos_snap, dict) else []
        for it in ai_items:
            if not isinstance(it, dict):
                continue
            if it.get("resolved") or it.get("paused_by_owner") or it.get("kind") != "waiting_for_answer":
                continue
            iid = str(it.get("id") or "").strip()
            summary = str(it.get("summary") or it.get("tail_excerpt") or "").strip()
            stitle = str(it.get("session_title") or "Вопрос от ИИ").strip()
            if not iid or not summary:
                continue
            # Пропускаем карточку, если она уже представлена живой cp_* отправкой в очереди выше
            cp_matches = set(CP_ID_IN_TEXT_RE.findall(summary))
            if cp_matches and (cp_matches & seen_cp_ids):
                continue
            proj = str(it.get("project") or "Портфель")
            pending_cards.append(
                {
                    "id": f"cos:{iid}",
                    "kind": "ai_question",
                    "raw_id": iid,
                    "badge": f"🤖 Решение для ИИ · {proj}",
                    "project": proj,
                    "title": stitle,
                    "body": summary,
                    "edit_mode": "note",
                    "initial_text": "",
                    "preview_url": "",
                    "approve_label": "✅ Да, делай",
                    "reject_label": "Скрыть",
                    "created_at": int(float(it.get("timestamp_epoch") or time.time())),
                }
            )

    pending_cards.sort(key=lambda x: int(x.get("created_at") or 0), reverse=True)

    # Лента «Сделано без тебя»
    auto_events = store.list_autopilot_events(limit=25)
    merged_auto = [
        {
            "title": str(ev.get("title") or ""),
            "detail": str(ev.get("detail") or ""),
            "created_at": int(ev.get("created_at") or 0),
        }
        for ev in auto_events
    ] + recent_bridge_auto
    merged_auto.sort(key=lambda x: int(x.get("created_at") or 0), reverse=True)

    vapid_pub = ""
    if vapid_keys_path:
        try:
            vapid_pub = load_or_create_vapid_keys(vapid_keys_path)["public_key"]
        except Exception:
            vapid_pub = ""
    subs = store.list_push_subscriptions(username=username)

    return {
        "ok": True,
        "pending_count": len(pending_cards),
        "cards": pending_cards,
        "autopilot_count": len(merged_auto[:25]),
        "autopilot": merged_auto[:25],
        "push": {
            "vapid_public_key": vapid_pub,
            "subscribed_devices": len(subs),
        },
        "server_ts": int(time.time()),
    }


def execute_decision(
    store: BridgeStore,
    mediator: MediatorEngine,
    payload: dict[str, Any],
    *,
    username: str = "owner",
    router_url: str | None = None,
    router_token: str | None = None,
    cos_url: str | None = None,
) -> dict[str, Any]:
    """Выполняет решение владельца в 1 тап (одобрение, правка, отмена или голосовое поручение)."""
    kind = str(payload.get("kind") or "").strip()
    decision = str(payload.get("decision") or "approve").strip()
    note = str(payload.get("note") or "").strip()

    if kind == "quick_command":
        if not note:
            raise ValueError("empty_command")
        _cos_request(
            "POST",
            "/api/mobile-action",
            {
                "action": "dispatch_task",
                "title": note[:120],
                "description": note,
                "project": str(payload.get("project") or "Группа Альфа"),
                "assignee_id": "owner",
                "priority": "high",
                "send_telegram": False,
            },
            cos_url=cos_url,
        )
        _router_request(
            "POST",
            "/api/ai/owner_direct_reply",
            {"project": str(payload.get("project") or ""), "text": note},
            router_url=router_url,
            router_token=router_token,
        )
        ev = store.add_autopilot_event(
            source="owner_voice",
            title="Принято быстрое поручение с iPhone",
            detail=note[:240],
        )
        return {"ok": True, "message": "Поручение передано в работу ИИ", "event": ev}

    if kind == "client_proposal":
        prop_id = str(payload.get("raw_id") or "").strip()
        if not re.fullmatch(r"cp_[0-9a-f]{8}", prop_id):
            raise ValueError("invalid_proposal_id")
        act = "send" if decision == "approve" else "cancel"
        req_body: dict[str, Any] = {"proposal_id": prop_id, "action": act}
        if act == "send" and note:
            req_body["edited_text"] = note
        res = _router_request(
            "POST",
            "/api/ai/decide_proposal",
            req_body,
            router_url=router_url,
            router_token=router_token,
            timeout=15.0,
        )
        if not res.get("ok"):
            return {"ok": False, "error": str(res.get("error") or "router_decide_failed")}
        store.add_autopilot_event(
            source="iphone_1tap",
            title="Отправлено клиенту в 1 тап" if act == "send" else "Отправка клиенту отменена",
            detail=f"Заявка {prop_id}" + (" (с твоей правкой текста)" if (act == "send" and note) else ""),
        )
        return {
            "ok": True,
            "message": "Отправлено клиенту" if act == "send" else "Отправка отменена",
            "result": res,
        }

    if kind in ("bridge_release", "bridge_deadlock"):
        room_id = str(payload.get("room_id") or "").strip()
        agreement_id = str(payload.get("agreement_id") or "").strip()
        owner_p = Principal(
            actor_id=username,
            role="tech_sec_ops",
            allowed_rooms=tuple(r["id"] for r in store.list_rooms_for_role("tech_sec_ops")),
            source="web",
        )
        stage_action = "release_to_prod" if decision == "approve" else "request_revision"
        res = mediator.transition_stage(
            room_id=room_id,
            agreement_id=agreement_id,
            action=stage_action,
            principal=owner_p,
            note=note or ("Согласование подтверждено владельцем в 1 тап (готово к слиянию в ветку выпуска)." if decision == "approve" else "Возвращено на доработку владельцем."),
        )
        store.add_autopilot_event(
            source="iphone_1tap",
            room_id=room_id,
            title=f"Мост ИИ ({room_id}): {'выпущено в прод' if decision == 'approve' else 'возвращено на доработку'}",
            detail=f"Карточка {agreement_id}" + (f" · {note}" if note else ""),
        )
        return {
            "ok": True,
            "message": "Выпущено в прод" if decision == "approve" else "Возвращено на доработку",
            "result": res,
        }

    if kind == "ai_question":
        item_id = str(payload.get("raw_id") or "").strip()
        proj = str(payload.get("project") or "").strip()
        if not item_id:
            raise ValueError("missing_item_id")
        if decision == "approve":
            ans = note or "Одобрено с iPhone в 1 тап: делай."
            _cos_request(
                "POST",
                "/api/mobile-action",
                {"action": "reply_ai_item", "item_id": item_id, "decision_text": ans, "contour": "work"},
                cos_url=cos_url,
            )
            _router_request(
                "POST",
                "/api/ai/owner_direct_reply",
                {"project": proj, "text": ans},
                router_url=router_url,
                router_token=router_token,
            )
            store.add_autopilot_event(
                source="iphone_1tap",
                title=f"Ответ ИИ ({proj or 'Портфель'})",
                detail=ans[:240],
            )
            return {"ok": True, "message": "Решение передано ИИ"}
        else:
            _cos_request(
                "POST",
                "/api/mobile-action",
                {"action": "resolve_ai_item", "item_id": item_id, "contour": "work"},
                cos_url=cos_url,
            )
            return {"ok": True, "message": "Скрыто из очереди"}

    raise ValueError(f"unsupported_decision_kind:{kind}")


def broadcast_owner_push(
    store: BridgeStore,
    vapid_keys_path: str | Path,
    *,
    title: str,
    body: str,
    url: str = "/go",
    tag: str = "alfa-decision",
    badge_count: int | None = None,
    opener: Any = None,
) -> dict[str, Any]:
    """Рассылает зашифрованный iOS / Web Push на все подписанные устройства владельца и чистит протухшие."""
    subs = store.list_push_subscriptions()
    if not subs:
        return {"ok": True, "sent": 0, "total": 0}
    try:
        vapid_keys = load_or_create_vapid_keys(vapid_keys_path)
    except Exception as exc:
        return {"ok": False, "error": f"vapid_unavailable:{type(exc).__name__}", "sent": 0, "total": len(subs)}

    payload = {
        "title": str(title or "Альфа · Решения")[:120],
        "body": str(body or "Ждёт твоего подтверждения в 1 тап")[:280],
        "url": str(url or "/go"),
        "tag": str(tag or "alfa-decision")[:64],
        "badge_count": int(badge_count if badge_count is not None else 1),
        "ts": int(time.time()),
    }
    sent_ok = 0
    pruned = 0
    for sub in subs:
        res = send_webpush(sub, payload, vapid_keys, opener=opener)
        if res.get("ok"):
            sent_ok += 1
        elif res.get("gone"):
            store.delete_push_subscription(sub["endpoint"])
            pruned += 1
    return {"ok": True, "sent": sent_ok, "total": len(subs), "pruned": pruned}
