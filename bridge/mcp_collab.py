"""Доменный MCP-модуль Моста ИИ по правилу 5 × 3 × 2 (ровно 5 инструментов)."""
from __future__ import annotations

import json
from typing import Any

from bridge import __version__
from bridge.auth import Principal
from bridge.mediator import MediatorEngine
from bridge.store import BridgeStore

PROTOCOLS = ("2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL = "2025-03-26"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "collab_room_state",
        "description": "Получить список доступных комнат, карточки договорённостей, ленту сообщений и (для команды/владельца) Табло и блокировки.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "room_id": {"type": "string", "description": "ID комнаты (например, partner_room, partner_room, team_hq, owner_hq или клиентский slug)."},
                "msg_limit": {"type": "integer", "default": 20},
            },
        },
    },
    {
        "name": "collab_propose_or_reply",
        "description": "Создать новую заявку или добавить реплику в комнату (с автоочисткой секретов, DLP ПДн РФ и шагом медиатора до 3 раундов).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "room_id": {"type": "string"},
                "agreement_id": {"type": "string"},
                "title": {"type": "string"},
                "body": {"type": "string"},
                "changed_paths": {"type": "array", "items": {"type": "string"}},
                "deadline_note": {"type": "string"},
                "budget_note": {"type": "string"},
                "pdn_contour": {"type": "string", "enum": ["standard", "local_only"], "default": "standard"},
                "trigger_mediator": {"type": "boolean", "default": False},
            },
            "required": ["room_id", "body"],
        },
    },
    {
        "name": "collab_update_stage",
        "description": (
            "Обновить стадию карточки (request_revision для партнёра/заказчика; "
            "accept_design, сроки и бюджет выполняются лично в веб-пульте; "
            "start_review/mark_preview_ready для инженера/владельца; release_to_prod/veto_security/set_policy для владельца)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "room_id": {"type": "string"},
                "agreement_id": {"type": "string"},
                "action": {"type": "string"},
                "policy": {"type": "string", "enum": ["manual", "auto_safe_design"]},
                "preview_branch": {"type": "string"},
                "preview_url": {"type": "string"},
                "diff_summary": {"type": "string"},
                "changed_paths": {"type": "array", "items": {"type": "string"}},
                "tests_passed": {"type": "boolean"},
                "sec_passed": {"type": "boolean"},
                "note": {"type": "string"},
                "deadline_note": {"type": "string"},
                "budget_note": {"type": "string"},
            },
            "required": ["room_id", "action"],
        },
    },
    {
        "name": "collab_blackboard_sync",
        "description": "Прочитать или обновить компактное Табло задачи (<= 2 КБ) в owner_hq или командной комнате team_hq.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "room_id": {"type": "string", "description": "owner_hq или team_hq."},
                "goal": {"type": "string"},
                "decisions": {"type": "array", "items": {"type": "string"}},
                "handoff": {"type": "string"},
                "updated_by": {"type": "string"},
                "pdn_contour": {"type": "string", "enum": ["standard", "local_only"], "default": "standard"},
            },
        },
    },
    {
        "name": "collab_file_claim",
        "description": "Управление координационными блокировками файлов в owner_hq или team_hq: claim, release или check (TTL 30 минут).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "room_id": {"type": "string", "description": "owner_hq или team_hq."},
                "action": {"type": "string", "enum": ["claim", "release", "check"]},
                "file_path": {"type": "string"},
                "agent_name": {"type": "string"},
                "reason": {"type": "string"},
                "ttl_sec": {"type": "integer", "default": 1800},
            },
            "required": ["action", "file_path"],
        },
    },
]


def _desktop_actor_id(principal: Principal) -> str:
    if principal.actor_id in ("natalya", "natalya_mcp", "natalya_desktop_claude", "product_design_data"):
        return "natalya_desktop_claude"
    return f"{principal.actor_id}_desktop"


def _resolve_hq_room(args: dict[str, Any], principal: Principal) -> str:
    default_room = "owner_hq" if principal.role == "tech_sec_ops" else "team_hq"
    room_id = str(args.get("room_id") or default_room).strip()
    if principal.role != "tech_sec_ops" and room_id not in principal.allowed_rooms:
        raise PermissionError(f"Room {room_id!r} is outside token scope")
    return room_id


def handle_tool_call(
    tool_name: str,
    args: dict[str, Any],
    principal: Principal,
    store: BridgeStore,
    mediator: MediatorEngine,
) -> dict[str, Any]:
    is_partner_side = principal.role in ("product_design_data", "client_approver")
    allowed_scope = None if principal.role == "tech_sec_ops" else principal.allowed_rooms

    if tool_name == "collab_room_state":
        room_id = str(args.get("room_id") or "").strip()
        if not room_id:
            return {
                "ok": True,
                "role": principal.role,
                "rooms": store.list_rooms_for_role(principal.role, allowed_rooms=allowed_scope),
            }
        if room_id not in principal.allowed_rooms and principal.role != "tech_sec_ops":
            raise PermissionError(f"Room {room_id!r} is outside token scope")
        if is_partner_side:
            room_meta = store.get_room(room_id)
            if room_meta["kind"] == "shared":
                store.touch_actor(room_id, _desktop_actor_id(principal), principal.role)
        snap = store.get_room_snapshot(
            room_id,
            principal.role,
            msg_limit=int(args.get("msg_limit") or 20),
            allowed_rooms=allowed_scope,
        )
        return {"ok": True, **snap}

    if tool_name == "collab_propose_or_reply":
        room_id = str(args.get("room_id") or "").strip()
        if room_id not in principal.allowed_rooms and principal.role != "tech_sec_ops":
            raise PermissionError(f"Room {room_id!r} is outside token scope")
        deadline_note = str(args.get("deadline_note") or "").strip()
        budget_note = str(args.get("budget_note") or "").strip()
        if is_partner_side and principal.source == "mcp" and (deadline_note or budget_note):
            raise PermissionError(
                "human_approval_required: сроки и бюджет согласовываются и меняются лично в веб-пульте"
            )
        body = str(args.get("body") or args.get("description") or "").strip()
        if not body:
            raise ValueError("body is required")
        agr_id = str(args.get("agreement_id") or "").strip()
        if agr_id:
            return {
                "ok": True,
                **mediator.post_reply_and_mediate(
                    room_id=room_id,
                    agreement_id=agr_id,
                    principal=principal,
                    body=body,
                    pdn_contour=str(args.get("pdn_contour") or "standard"),
                    touch_desktop=is_partner_side,
                    trigger_mediator=bool(args.get("trigger_mediator", False)),
                ),
            }
        created = store.create_proposal(
            room_id=room_id,
            title=str(args.get("title") or body[:72]),
            description=body,
            author_role=principal.role,
            author_name=principal.actor_id,
            changed_paths=args.get("changed_paths"),
            pdn_contour=str(args.get("pdn_contour") or "standard"),
            deadline_note=deadline_note,
            budget_note=budget_note,
            touch_desktop=is_partner_side,
            allowed_rooms=allowed_scope,
        )
        return {"ok": True, "agreement": created}

    if tool_name == "collab_update_stage":
        room_id = str(args.get("room_id") or "").strip()
        if room_id not in principal.allowed_rooms and principal.role != "tech_sec_ops":
            raise PermissionError(f"Room {room_id!r} is outside token scope")
        action = str(args.get("action") or "").strip()
        if action == "set_policy":
            room = store.set_release_policy(room_id, str(args.get("policy") or ""), principal.role)
            return {"ok": True, "room": room}
        agr_id = str(args.get("agreement_id") or "").strip()
        if not agr_id:
            raise ValueError("agreement_id is required")
        dl_arg = str(args["deadline_note"]).strip() if args.get("deadline_note") is not None else None
        bg_arg = str(args["budget_note"]).strip() if args.get("budget_note") is not None else None
        return {
            "ok": True,
            **mediator.transition_stage(
                room_id=room_id,
                agreement_id=agr_id,
                action=action,
                principal=principal,
                preview_branch=str(args.get("preview_branch") or ""),
                preview_url=str(args.get("preview_url") or ""),
                diff_summary=str(args.get("diff_summary") or ""),
                changed_paths=args.get("changed_paths"),
                tests_passed=bool(args.get("tests_passed", False)),
                sec_passed=bool(args.get("sec_passed", False)),
                note=str(args.get("note") or ""),
                deadline_note=dl_arg,
                budget_note=bg_arg,
                touch_desktop=is_partner_side,
            ),
        }

    if tool_name == "collab_blackboard_sync":
        if principal.role not in ("tech_sec_ops", "alfa_engineer"):
            raise PermissionError("collab_blackboard_sync is restricted to team or owner role")
        hq_room = _resolve_hq_room(args, principal)
        if not args.get("goal") and not args.get("handoff"):
            snap = store.get_room_snapshot(hq_room, principal.role, allowed_rooms=allowed_scope)
            return {"ok": True, "blackboard": snap.get("blackboard")}
        bb = store.upsert_blackboard(
            room_id=hq_room,
            goal=str(args.get("goal") or ""),
            decisions=list(args.get("decisions") or []),
            handoff=str(args.get("handoff") or ""),
            updated_by=str(args.get("updated_by") or principal.actor_id),
            role=principal.role,
            pdn_contour=str(args.get("pdn_contour") or "standard"),
            allowed_rooms=allowed_scope,
        )
        return {"ok": True, "blackboard": bb}

    if tool_name == "collab_file_claim":
        if principal.role not in ("tech_sec_ops", "alfa_engineer"):
            raise PermissionError("collab_file_claim is restricted to team or owner role")
        hq_room = _resolve_hq_room(args, principal)
        action = str(args.get("action") or "").strip()
        file_path = str(args.get("file_path") or "").strip()
        agent = str(args.get("agent_name") or principal.actor_id or "owner").strip()
        if action == "check":
            store._check_room_access(hq_room, principal.role, allowed_rooms=allowed_scope)  # noqa: SLF001
            return store.check_file_claim(file_path, requester_agent=agent, room_id=hq_room)
        if action == "claim":
            return store.claim_file(
                file_path=file_path,
                agent_name=agent,
                reason=str(args.get("reason") or ""),
                ttl_sec=int(args.get("ttl_sec") or 1800),
                room_id=hq_room,
                role=principal.role,
                allowed_rooms=allowed_scope,
            )
        if action == "release":
            return store.release_file(
                file_path=file_path,
                agent_name=agent,
                room_id=hq_room,
                role=principal.role,
                allowed_rooms=allowed_scope,
            )
        raise ValueError(f"Unknown file claim action: {action}")

    raise KeyError(f"Unknown tool: {tool_name}")


def dispatch_collab_jsonrpc(
    req: dict[str, Any],
    principal: Principal,
    store: BridgeStore,
    mediator: MediatorEngine,
) -> tuple[int, dict[str, Any] | None]:
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    if req_id is None:
        return 202, None

    if method == "initialize":
        req_proto = params.get("protocolVersion", DEFAULT_PROTOCOL)
        proto = req_proto if req_proto in PROTOCOLS else DEFAULT_PROTOCOL
        return 200, {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "alfa-collab", "version": __version__},
            },
        }
    if method == "ping":
        return 200, {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        visible_tools = (
            TOOLS
            if principal.role in ("tech_sec_ops", "alfa_engineer")
            else [t for t in TOOLS if t["name"] not in ("collab_blackboard_sync", "collab_file_claim")]
        )
        return 200, {"jsonrpc": "2.0", "id": req_id, "result": {"tools": visible_tools}}
    if method in ("resources/list", "prompts/list"):
        key = str(method).split("/")[0]
        return 200, {"jsonrpc": "2.0", "id": req_id, "result": {key: []}}
    if method == "tools/call":
        tool_name = str(params.get("name") or "")
        args = params.get("arguments") or {}
        try:
            res = handle_tool_call(tool_name, args, principal, store, mediator)
            return 200, {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": False},
            }
        except PermissionError as exc:
            return 403, {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32003, "message": str(exc)},
            }
        except KeyError as exc:
            return 200, {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": str(exc)},
            }
        except ValueError as exc:
            return 400, {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": str(exc)}], "isError": True},
            }

    return 200, {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not supported: {method}"}}
