"""Движок 24/7-медиатора, политики выпуска, контроля веток wip/bridge/* и маячков."""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from bridge.auth import Principal, ROOM_ID_RE
from bridge.store import BridgeStore

PREVIEW_BRANCH_RE = re.compile(r"^wip/bridge/[a-z0-9][a-z0-9_-]{1,47}-[a-z0-9_-]{1,64}$")
MAX_NEGOTIATION_ROUNDS = 3

_FORBIDDEN_PATH_TOKENS = (
    "dockerfile",
    "docker-compose",
    "nginx",
    "systemd",
    "deploy",
    ".git",
    ".gitea",
    "auth",
    "secret",
    "1c",
    "dalion",
    "egais",
    "chz",
)
_FORBIDDEN_EXTS = {
    ".py", ".sh", ".bash", ".ps1", ".cmd", ".bat", ".sql", ".yml", ".yaml",
    ".toml", ".ini", ".env", ".service", ".conf", ".js", ".mjs", ".ts", ".bsl",
}
_SAFE_STATIC_EXTS = {".css", ".md", ".txt", ".svg", ".png", ".webp", ".jpg", ".jpeg"}


def validate_preview_branch(branch: str, room_id: str, *, room_kind: str | None = None) -> str:
    """Разрешает публикацию превью только из веток wip/bridge/<room>-<id> для отключения automerge."""
    slug = str(room_id or "").strip()
    if room_kind is not None and room_kind != "shared":
        raise ValueError(f"Preview branches apply only to shared rooms: {room_id}")
    if not ROOM_ID_RE.fullmatch(slug) or slug in ("owner_hq", "team_hq"):
        raise ValueError(f"Preview branches apply only to shared rooms: {room_id}")
    b = str(branch or "").strip()
    exact_rx = re.compile(rf"^wip/bridge/{re.escape(slug)}-[a-z0-9_-]{{2,64}}$")
    if not PREVIEW_BRANCH_RE.fullmatch(b) or not exact_rx.fullmatch(b):
        raise ValueError(
            f"Preview branch must match wip/bridge/{slug}-<id>, got {branch!r}"
        )
    return b


def is_paths_whitelist_safe(paths: list[str] | tuple[str, ...]) -> bool:
    """Проверяет, что все изменённые пути лежат строго в белом списке безопасного дизайна и данных."""
    if not paths:
        return False
    for raw in paths:
        p = str(raw or "").strip().replace("\\", "/")
        if not p or p.startswith("/") or ":" in p:
            return False
        parts = [seg for seg in p.split("/") if seg]
        if any(seg in (".", "..") for seg in parts):
            return False
        low = p.lower()
        if any(tok in low for tok in _FORBIDDEN_PATH_TOKENS):
            return False
        ext = Path(low).suffix
        if ext in _FORBIDDEN_EXTS:
            return False
        if ext in _SAFE_STATIC_EXTS:
            continue
        if ext == ".json" and (low.startswith("content/") or low.startswith("menu/") or low.startswith("data/public_")):
            continue
        return False
    return True


def evaluate_auto_release(
    room_policy: str,
    paths: list[str],
    tests_passed: bool,
    sec_passed: bool,
    design_accepted_by: str,
) -> bool:
    """Решает, допустим ли автовыпуск дизайна и данных (Режим Б) без ручной кнопки владельца."""
    if room_policy != "auto_safe_design":
        return False
    if not (tests_passed and sec_passed):
        return False
    if not str(design_accepted_by or "").strip():
        return False
    return is_paths_whitelist_safe(paths)


def make_http_beacon_sender(
    router_url: str | None = None,
    router_token: str | None = None,
    *,
    timeout: int = 8,
) -> Callable[[str, str, str], dict[str, Any]]:
    """Создаёт отправителя коротких шаблонных маячков на app-node POST /api/ai/collab_beacon."""
    base = (router_url or os.environ.get("ALFA_ROUTER_INTERNAL_URL", "http://127.0.0.1:8090")).rstrip("/")

    def _get_tok() -> str:
        if router_token:
            return router_token.strip()
        env_t = os.environ.get("ALFA_ROUTER_KEY", "").strip()
        if env_t:
            return env_t
        for cand in (
            Path("/etc/alfa-ai-bridge/alfa-router.token"),
            Path("/etc/alfa-ops-mcp/alfa-router.txt"),
            Path(r"/workspace/project"),
        ):
            if cand.is_file():
                raw = cand.read_text(encoding="utf-8", errors="replace")
                for ln in raw.splitlines():
                    if ln.startswith("API_KEY="):
                        return ln.split("=", 1)[1].strip()
                if raw.strip() and "=" not in raw.strip():
                    return raw.strip()
        return ""

    def _send(room_id: str, event: str, agreement_id: str) -> dict[str, Any]:
        tok = _get_tok()
        if not tok:
            return {"ok": False, "error": "router_key_missing"}
        payload = json.dumps({"room": room_id, "event": event, "agreement_id": agreement_id}).encode("utf-8")
        req = urllib.request.Request(
            f"{base}/api/ai/collab_beacon",
            data=payload,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {tok}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return {"ok": False, "status": exc.code}
        except Exception as exc:
            return {"ok": False, "error": type(exc).__name__}

    return _send


def make_ru_gate_llm_responder(
    ru_gate_url: str | None = None,
    api_key: str | None = None,
    *,
    timeout: int = 25,
) -> Callable[[dict[str, Any]], str]:
    """Обращается к внутреннему LLM-шлюзу app-node infra-host для реплики серверного представителя."""
    url = (ru_gate_url or os.environ.get("ALFA_RU_GATE_URL", "http://127.0.0.1:4000/v1/chat/completions")).strip()

    def _key() -> str:
        if api_key:
            return api_key.strip()
        env_k = os.environ.get("ALFA_RU_GATE_API_KEY", "").strip()
        if env_k:
            return env_k
        for cand in (Path("/etc/alfa-ai-bridge/infra-host-llm.token"), Path("/etc/alfa-ops-mcp/infra-host-llm.token")):
            if cand.is_file():
                return cand.read_text(encoding="utf-8", errors="replace").strip()
        return ""

    def _ask(ctx: dict[str, Any]) -> str:
        tok = _key()
        if not tok:
            raise RuntimeError("ru_gate_token_missing")
        model = "google/gemma-4-26b-a4b" if ctx.get("pdn_contour") == "local_only" else "local-llm-node"
        system = (
            "Ты серверный координатор дизайн/данных в комнате «Альфа · Мост ИИ». "
            "Ответь 1-2 короткими деловыми предложениями на русском языке, учти замечание тех-ИИ."
        )
        user_msg = f"Комната: {ctx['room_id']}. Заявка: {ctx['title']}. Реплика: {ctx['message_text']}"
        body = json.dumps(
            {
                "model": model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user_msg}],
                "max_tokens": 180,
                "temperature": 0.2,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {tok}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return str(data["choices"][0]["message"]["content"]).strip()

    return _ask


class MediatorEngine:
    """Оркестрирует переговоры (до 3 раундов), переходы стадий, автовыпуск и маячки."""

    def __init__(
        self,
        store: BridgeStore,
        *,
        beacon_sender: Callable[[str, str, str], dict[str, Any]] | None = None,
        llm_responder: Callable[[dict[str, Any]], str] | None = None,
        push_notifier: Callable[[str, str, str], Any] | None = None,
    ) -> None:
        self.store = store
        self.beacon_sender = beacon_sender or make_http_beacon_sender()
        self.llm_responder = llm_responder
        self.push_notifier = push_notifier

    def _notify_push(self, title: str, body: str, tag: str) -> None:
        if self.push_notifier is None:
            return
        try:
            self.push_notifier(title, body, tag)
        except Exception:
            pass

    def _emit_beacon(self, room_id: str, event: str, agreement_id: str) -> dict[str, Any]:
        room = self.store.get_room(room_id)
        if room["kind"] != "shared":
            return {"ok": False, "skipped": "not_shared_room"}
        try:
            res = self.beacon_sender(room_id, event, agreement_id)
        except Exception as exc:
            res = {"ok": False, "error": type(exc).__name__}
        self.store.add_audit(
            room_id=room_id,
            actor_role="system",
            actor_name="mediator",
            action=f"beacon:{event}",
            detail=f"{agreement_id}: ok={res.get('ok')} status={res.get('status', res.get('error', ''))}",
        )
        return res

    @staticmethod
    def _display_author(principal: Principal) -> str:
        if principal.role == "tech_sec_ops":
            return "Тех-ИИ"
        if principal.role == "alfa_engineer":
            return principal.actor_id if principal.actor_id != principal.role else "Инженер команды"
        if principal.role == "client_approver":
            return principal.actor_id if principal.actor_id != principal.role else "Представитель заказчика"
        if principal.actor_id in ("natalya", "natalya_desktop_claude", "product_design_data"):
            return "Сторона PartnerWorkspace"
        return principal.actor_id or "Сторона дизайна"

    def post_reply_and_mediate(
        self,
        *,
        room_id: str,
        agreement_id: str,
        principal: Principal,
        body: str,
        pdn_contour: str = "standard",
        touch_desktop: bool = False,
        trigger_mediator: bool = False,
        now_ts: int | None = None,
    ) -> dict[str, Any]:
        room = self.store._check_room_access(room_id, principal.role, allowed_rooms=principal.allowed_rooms)  # noqa: SLF001
        is_shared = room["kind"] == "shared"
        is_tech_side = principal.role in ("tech_sec_ops", "alfa_engineer")
        agr = self.store.get_agreement_raw(room_id, agreement_id)
        next_round = max(1, int(agr["round_no"]) + (1 if is_tech_side else 0))

        kind = "counter" if is_tech_side else "reply"
        author_name = self._display_author(principal)
        msg = self.store.append_message(
            room_id=room_id,
            agreement_id=agreement_id,
            author_role=principal.role,
            author_name=author_name,
            kind=kind,
            body=body,
            pdn_contour=pdn_contour,
            round_no=next_round,
            touch_desktop=touch_desktop,
            allowed_rooms=principal.allowed_rooms if principal.role != "tech_sec_ops" else None,
        )

        # Маячок владельцу: ответила сторона клиента (не тех-сторона) в общей комнате
        client_beacon = None
        if is_shared and not is_tech_side:
            client_beacon = self._emit_beacon(room_id, "client_reply", agreement_id)
            self.store.add_autopilot_event(
                source="mediator",
                room_id=room_id,
                title=f"{room['title']}: получен ответ в карточке {agreement_id}",
                detail="Зафиксировано для автоматической отработки без лишнего уведомления",
            )

        # Проверка порога 3 раундов переговоров: считает только раунды тех-стороны,
        # ответ клиента в карточке на 3-м раунде не должен снова уводить её в тупик
        if is_shared and is_tech_side and next_round >= MAX_NEGOTIATION_ROUNDS and agr["stage"] not in ("preview_ready", "design_accepted", "released"):
            updated = self.store.update_agreement_fields(
                room_id=room_id,
                agreement_id=agreement_id,
                actor_role="tech_sec_ops",
                stage="deadlock_escalated",
                round_no=next_round,
                negotiation_note="Достигнут 3-й раунд без согласования — диалог остановлен для выбора людьми (вариант А: безопасный минимум; вариант Б: расширенный экран).",
            )
            self.store.append_message(
                room_id=room_id,
                agreement_id=agreement_id,
                author_role="system",
                author_name="Медиатор Моста ИИ",
                kind="escalation",
                body="Остановка на 3-м раунде: нужен выбор сторон между вариантом А (только чтение) и вариантом Б (расширение полей).",
                pdn_contour=updated["pdn_contour"],
                round_no=next_round,
            )
            beacon = self._emit_beacon(room_id, "deadlock_3", agreement_id)
            self._notify_push(
                f"⚖️ Нужен твой выбор · {room['title']}",
                f"{agr['title']} — стороны остановились на 3-м раунде.",
                f"deadlock-{agreement_id}",
            )
            return {
                "status": "deadlock_escalated",
                "message": msg,
                "agreement": updated,
                "beacon": beacon,
            }

        self.store.update_agreement_fields(
            room_id=room_id,
            agreement_id=agreement_id,
            actor_role="tech_sec_ops",
            stage="negotiating" if is_shared else agr["stage"],
            round_no=next_round,
        )

        mediator_reply = None
        med_status = "posted"
        if trigger_mediator and is_shared and is_tech_side:
            if self.store.was_desktop_claude_recently_active(room_id, window_sec=300, now_ts=now_ts):
                med_status = "yielded_to_desktop_claude"
            else:
                ctx = {
                    "room_id": room_id,
                    "agreement_id": agreement_id,
                    "title": agr["title"],
                    "message_text": msg["body"],
                    "pdn_contour": msg["pdn_contour"],
                }
                if self.llm_responder is not None:
                    reply_text = self.llm_responder(ctx)
                else:
                    try:
                        reply_text = make_ru_gate_llm_responder()(ctx)
                    except Exception:
                        reply_text = (
                            "Представитель стороны дизайна зафиксировал техническое условие и ждёт "
                            "предпросмотр или личное подтверждение ответственного."
                        )
                mediator_reply = self.store.append_message(
                    room_id=room_id,
                    agreement_id=agreement_id,
                    author_role="product_design_data",
                    author_name="Серверный агент стороны дизайна",
                    kind="mediator_reply",
                    body=reply_text,
                    pdn_contour=msg["pdn_contour"],
                    round_no=next_round,
                )
                med_status = "mediated"

        if principal.role in ("tech_sec_ops", "alfa_engineer"):
            agr_out = self.store.get_agreement_raw(room_id, agreement_id)
        else:
            snap = self.store.get_room_snapshot(room_id, principal.role, allowed_rooms=principal.allowed_rooms)
            agr_out = next((a for a in snap["agreements"] if a["id"] == agreement_id), snap["agreements"][0])

        return {
            "status": med_status,
            "message": msg,
            "mediator_reply": mediator_reply,
            "agreement": agr_out,
        }

    def transition_stage(
        self,
        *,
        room_id: str,
        agreement_id: str,
        action: str,
        principal: Principal,
        preview_branch: str = "",
        preview_url: str = "",
        diff_summary: str = "",
        changed_paths: list[str] | None = None,
        tests_passed: bool = False,
        sec_passed: bool = False,
        note: str = "",
        deadline_note: str | None = None,
        budget_note: str | None = None,
        touch_desktop: bool = False,
    ) -> dict[str, Any]:
        room = self.store._check_room_access(room_id, principal.role, allowed_rooms=principal.allowed_rooms)  # noqa: SLF001
        if touch_desktop and principal.role in ("product_design_data", "client_approver"):
            self.store.touch_actor(room_id, "natalya_desktop_claude", principal.role)

        # Жёсткий барьер правила PartnerWorkspace: приёмка дизайна, автовыпуск, сроки и деньги — только человеком в вебе
        if action == "accept_design" and principal.source == "mcp" and principal.role != "tech_sec_ops":
            raise PermissionError(
                "human_approval_required: accept_design, сроки и бюджет подтверждаются лично в веб-пульте"
            )
        if (
            principal.source == "mcp"
            and principal.role in ("product_design_data", "client_approver")
            and (str(deadline_note or "").strip() or str(budget_note or "").strip())
        ):
            raise PermissionError(
                "human_approval_required: сроки и бюджет задаются и подтверждаются лично в веб-пульте"
            )

        agr = self.store.get_agreement_raw(room_id, agreement_id)
        owner_only_actions = {"release_to_prod", "veto_security", "set_policy"}
        tech_actions = {"start_review", "mark_preview_ready"}
        if action in owner_only_actions and principal.role != "tech_sec_ops":
            raise PermissionError(f"Action {action!r} is restricted to owner role")
        if action in tech_actions and principal.role not in ("tech_sec_ops", "alfa_engineer"):
            raise PermissionError(f"Action {action!r} is restricted to engineering or owner role")

        allowed_scope = principal.allowed_rooms if principal.role != "tech_sec_ops" else None

        if action == "start_review":
            updated = self.store.update_agreement_fields(
                room_id=room_id,
                agreement_id=agreement_id,
                actor_role=principal.role,
                stage="tech_review",
                negotiation_note=note or "Взято в техническую и AppSec-проверку.",
                deadline_note=deadline_note,
                budget_note=budget_note,
                allowed_rooms=allowed_scope,
            )
            return {"status": "tech_review", "agreement": updated}

        if action == "mark_preview_ready":
            candidate_branch = (preview_branch or "").strip()
            if not candidate_branch and principal.source == "web":
                candidate_branch = str(agr.get("preview_branch") or "").strip() or f"wip/bridge/{room_id}-{agreement_id}"
            branch = validate_preview_branch(candidate_branch, room_id, room_kind=room["kind"])
            paths = changed_paths if changed_paths is not None else agr["changed_paths"]
            wl_safe = is_paths_whitelist_safe(paths)
            updated = self.store.update_agreement_fields(
                room_id=room_id,
                agreement_id=agreement_id,
                actor_role=principal.role,
                stage="preview_ready",
                preview_branch=branch,
                preview_url=preview_url or f"https://app.example.com/?room={room_id}",
                diff_summary=diff_summary or agr["diff_summary"],
                changed_paths=paths,
                tests_passed=bool(tests_passed),
                sec_passed=bool(sec_passed),
                whitelist_safe=wl_safe,
                negotiation_note=note or "Стенд предпросмотра собран, автотесты и проверка безопасности пройдены.",
                deadline_note=deadline_note,
                budget_note=budget_note,
                allowed_rooms=allowed_scope,
            )
            self.store.append_message(
                room_id=room_id,
                agreement_id=agreement_id,
                author_role=principal.role,
                author_name=self._display_author(principal),
                kind="preview",
                body=f"Предпросмотр готов ({preview_url or 'на стенде'}): автотесты={'OK' if tests_passed else 'NO'}, безопасность={'OK' if sec_passed else 'NO'}.",
                pdn_contour=agr["pdn_contour"],
                round_no=agr["round_no"],
                allowed_rooms=allowed_scope,
            )
            beacon = self._emit_beacon(room_id, "preview_ready", agreement_id)
            return {"status": "preview_ready", "agreement": updated, "beacon": beacon}

        if action == "accept_design":
            if principal.role not in ("product_design_data", "client_approver", "tech_sec_ops"):
                raise PermissionError("Action 'accept_design' requires client, partner, or owner confirmation")
            server_wl_safe = is_paths_whitelist_safe(agr["changed_paths"])
            auto_ok = evaluate_auto_release(
                room["release_policy"],
                agr["changed_paths"],
                bool(agr["tests_passed"]),
                bool(agr["sec_passed"]),
                principal.actor_id,
            ) and server_wl_safe
            if auto_ok:
                updated = self.store.update_agreement_fields(
                    room_id=room_id,
                    agreement_id=agreement_id,
                    actor_role=principal.role,
                    stage="released",
                    whitelist_safe=server_wl_safe,
                    design_accepted_by=principal.actor_id,
                    release_note="Автовыпуск дизайна и данных: белый список путей, тесты и защита подтверждены.",
                    deadline_note=deadline_note,
                    budget_note=budget_note,
                    allowed_rooms=allowed_scope,
                )
                self.store.append_message(
                    room_id=room_id,
                    agreement_id=agreement_id,
                    author_role="system",
                    author_name="Выпуск",
                    kind="release",
                    body="Дизайн принят; сработал автовыпуск безопасного контента через конвейер.",
                    pdn_contour=agr["pdn_contour"],
                    round_no=agr["round_no"],
                )
                return {"status": "released_auto", "agreement": updated}

            approver_label = (
                "Заказчик"
                if principal.role == "client_approver"
                else ("Владелец" if principal.role == "tech_sec_ops" else "PartnerWorkspace")
            )
            updated = self.store.update_agreement_fields(
                room_id=room_id,
                agreement_id=agreement_id,
                actor_role=principal.role,
                stage="design_accepted",
                whitelist_safe=server_wl_safe,
                design_accepted_by=principal.actor_id,
                negotiation_note=note or f"Дизайн, сроки и условия приняты ({approver_label}); ждёт нажатия кнопки владельца.",
                deadline_note=deadline_note,
                budget_note=budget_note,
                allowed_rooms=allowed_scope,
            )
            self.store.append_message(
                room_id=room_id,
                agreement_id=agreement_id,
                author_role=principal.role,
                author_name=approver_label,
                kind="acceptance",
                body=note or "Принимаю дизайн и условия; можно выпускать по вашей кнопке.",
                pdn_contour=agr["pdn_contour"],
                round_no=agr["round_no"],
                touch_desktop=touch_desktop,
                allowed_rooms=allowed_scope,
            )
            beacon = self._emit_beacon(room_id, "design_accepted", agreement_id)
            self._notify_push(
                f"🚀 Готово к выпуску в прод · {room['title']}",
                f"{agr['title']} — дизайн подтверждён ({approver_label}). Нажми для выпуска в 1 тап.",
                f"accept-{agreement_id}",
            )
            return {"status": "design_accepted", "agreement": updated, "beacon": beacon}

        if action == "release_to_prod":
            updated = self.store.update_agreement_fields(
                room_id=room_id,
                agreement_id=agreement_id,
                actor_role="tech_sec_ops",
                stage="released",
                release_note=note or "Выпущено в работу по кнопке владельца.",
                deadline_note=deadline_note,
                budget_note=budget_note,
            )
            self.store.append_message(
                room_id=room_id,
                agreement_id=agreement_id,
                author_role="tech_sec_ops",
                author_name="Владелец",
                kind="release",
                body=note or "Выпуск в работу подтверждён владельцем.",
                pdn_contour=agr["pdn_contour"],
                round_no=agr["round_no"],
            )
            return {"status": "released", "agreement": updated}

        if action == "veto_security":
            updated = self.store.update_agreement_fields(
                room_id=room_id,
                agreement_id=agreement_id,
                actor_role="tech_sec_ops",
                stage="negotiating",
                sec_passed=False,
                negotiation_note=note or "Остановлено по правилу безопасности: требуется переработка.",
            )
            self.store.append_message(
                room_id=room_id,
                agreement_id=agreement_id,
                author_role="tech_sec_ops",
                author_name="Тех-ИИ",
                kind="veto",
                body=note or "Блокировка по безопасности/целостности данных: требуется доработка.",
                pdn_contour=agr["pdn_contour"],
                round_no=agr["round_no"],
            )
            return {"status": "vetoed", "agreement": updated}

        if action == "request_revision":
            updated = self.store.update_agreement_fields(
                room_id=room_id,
                agreement_id=agreement_id,
                actor_role=principal.role,
                stage="negotiating",
                negotiation_note=note or "Запрошена доработка по замечаниям.",
                allowed_rooms=allowed_scope,
            )
            self.store.append_message(
                room_id=room_id,
                agreement_id=agreement_id,
                author_role=principal.role,
                author_name=self._display_author(principal),
                kind="revision",
                body=note or "Нужна правка перед выпуском.",
                pdn_contour=agr["pdn_contour"],
                round_no=agr["round_no"],
                touch_desktop=touch_desktop,
                allowed_rooms=allowed_scope,
            )
            return {"status": "negotiating", "agreement": updated}

        raise ValueError(f"Unknown action: {action}")
